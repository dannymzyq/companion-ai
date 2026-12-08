"""«Pensamientos en pantalla» ([pensar: …]): la etiqueta nunca se dice, va a la burbuja una vez por respuesta y como
mucho cada THOUGHT_GAP s, y solo con la opción encendida. El prompt lo explica solo entonces (nunca en vivo, donde lo
que escribe es lo que se oye), y al mirar la pantalla en silencio puede pensar sin hablar."""
import json
import unittest
from unittest import mock

from tests import ROOT  # noqa: F401  (prepara el entorno de prueba)

from companion import llm, personality, prompt, server, session, state
from companion.config import settings
from companion.tags import TagStream
from fastapi.testclient import TestClient


class FakeWS:
    def __init__(self):
        self.sent = []

    async def send_text(self, text):
        self.sent.append(json.loads(text))

    async def send_bytes(self, data):
        pass


class Etiqueta(unittest.TestCase):
    def test_no_se_dice_y_va_aparte(self):
        p = TagStream()
        out = [*p.feed("[emo:feliz] ¡Qué bien que viniste! [pensar: **ojalá** se quede un rato…]"), *p.flush()]
        self.assertEqual([s.text for s in out], ["¡Qué bien que viniste!"])
        self.assertEqual(p.take_thought(), "ojalá se quede un rato")
        self.assertIsNone(p.take_thought())                         # una sola vez por respuesta

    def test_a_trozos_y_sin_palabras(self):
        p = TagStream()
        said = []
        for piece in ("Hola, ¿qué tal todo? [pen", "sar: qué ", "nervios] Bueno, ", "[pensar:  …  ] cuéntame."):
            said += p.feed(piece)
        said += p.flush()
        self.assertEqual(p.thoughts, ["qué nervios"])
        self.assertNotIn("pensar", " ".join(s.text for s in said))
        self.assertNotIn("nervios", " ".join(s.text for s in said))

    def test_largo_se_recorta(self):
        p = TagStream()
        p.feed(f"[piensa: {'muy ' * 80}largo]")
        self.assertLessEqual(len(p.take_thought()), 140)


class Prompt(unittest.TestCase):
    def setUp(self):
        self.p = personality.apply(prompt.load_persona(settings.persona_path))

    def build(self, **kw):
        return prompt.build_system_prompt(self.p, user_name="Ana", memories=[], adult=False, **kw)

    def test_solo_con_la_opcion_y_nunca_en_vivo(self):
        self.assertIn("[pensar: …]", self.build(thoughts=True))
        self.assertNotIn("[pensar:", self.build())
        self.assertNotIn("[pensar:", self.build(thoughts=True, live=True))
        self.assertEqual(self.build(thoughts=True), self.build(thoughts=True))     # igual turno a turno (caché)

    def test_mirada(self):
        off = prompt.observe_prompt("Ana", ": («hola»)")
        self.assertEqual(off, prompt.OBSERVE.format(user="Ana", said=": («hola»)"))
        on = prompt.observe_prompt("Ana", "", True)
        self.assertIn("[silencio] [pensar:", on)
        self.assertTrue(on.startswith(prompt.OBSERVE.format(user="Ana", said="")[:-1]))
        self.assertTrue(on.endswith(".)"))


class Ajuste(unittest.TestCase):
    def test_se_guarda_y_sale_en_la_configuracion(self):
        pc = TestClient(server.app, base_url="http://127.0.0.1:8299", client=("127.0.0.1", 50000))
        self.addCleanup(state.save, thoughts=False)
        with mock.patch.object(server.transcriber, "set_engine", return_value=False):
            r = pc.post("/api/setup", json={"thoughts": True}, headers={"Origin": "http://127.0.0.1:8299"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["thoughts"])
        self.assertTrue(pc.get("/api/config").json()["thoughts"])


class EnLaSesion(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.ws = FakeWS()
        self.s = session.Session(self.ws, prompt.load_persona(settings.persona_path), transcriber=mock.MagicMock())
        state.save(thoughts=True)

    async def asyncTearDown(self):
        state.save(thoughts=False)
        await self.s.close()

    def thoughts(self):
        return [m["text"] for m in self.ws.sent if m.get("type") == "thought"]

    async def test_uno_cada_tanto_y_solo_encendido(self):
        self.assertEqual(await self.s._think("qué ganas de bailar"), "qué ganas de bailar")
        self.assertEqual(await self.s._think("otro"), "")                       # antes de THOUGHT_GAP
        self.s._last_thought -= session.THOUGHT_GAP
        state.save(thoughts=False)
        self.assertEqual(await self.s._think("otro"), "")                       # apagado
        self.assertEqual(await self.s._think(None), "")
        self.assertEqual(self.thoughts(), ["qué ganas de bailar"])

    async def test_mirando_en_silencio(self):
        clip = [(b"jpeg", 0.0, "screen", "Juego")]
        with mock.patch.object(llm, "observe", mock.AsyncMock(return_value="[silencio] [pensar: qué jugada tan buena]")) as obs:
            await self.s._observe({"screen": clip})
        self.assertIn("[silencio] [pensar:", obs.call_args.args[0][-1]["content"])
        self.assertEqual(self.thoughts(), ["qué jugada tan buena"])
        self.assertFalse([m for m in self.ws.sent if m.get("type") in ("sentence", "reply_end")])
        self.assertIn("qué jugada tan buena", self.s.comments)                  # no lo vuelve a pensar

    async def test_apagado_la_mirada_ni_lo_menciona(self):
        state.save(thoughts=False)
        clip = [(b"jpeg", 0.0, "screen", "Juego")]
        with mock.patch.object(llm, "observe", mock.AsyncMock(return_value="[silencio] [pensar: algo]")) as obs:
            await self.s._observe({"screen": clip})
        self.assertNotIn("[pensar:", obs.call_args.args[0][-1]["content"])
        self.assertEqual(self.thoughts(), [])
