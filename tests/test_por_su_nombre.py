"""«Solo si la nombras» (companion/byname.py y Session._gated_turn): qué cuenta como nombrarla, cuándo hay una llamada
(con un registro de Windows de mentira) y qué hace la sesión con lo que oye. Con un Whisper falso: nada suena."""
import asyncio
import json
import sys
import unittest
from unittest import mock

import numpy as np

from tests import ROOT

from companion import byname, server, session, state, store
from fastapi.testclient import TestClient


class Nombrarla(unittest.TestCase):
    def test_con_lo_que_escribe_whisper(self):
        for text in ("Mika, ¿qué hora es?", "oye mica, mira esto", "Mikka ven", "¿Míka?", "MIKA"):
            self.assertTrue(byname.mentions(text, "Mika"), text)
        for text in ("mira esto", "me lo dijo Mikasa", "", "mi casa", "1234"):
            self.assertFalse(byname.mentions(text, "Mika"), text)

    def test_nombres_largos_perdonan_una_letra(self):
        self.assertTrue(byname.mentions("natsume, ven", "Natsumi"))
        self.assertTrue(byname.mentions("Nazumi", "Natsumi"))
        self.assertFalse(byname.mentions("natación", "Natsumi"))

    def test_nombres_cortos_solo_iguales(self):
        self.assertTrue(byname.mentions("Anna, ¿estás?", "Ana"))
        self.assertFalse(byname.mentions("una cosa", "Ana"))
        self.assertTrue(byname.mentions("hola Ana Rosa", "Ana Rosa"))        # se mira el primer nombre


class Registro:
    """winreg de mentira: {ruta: {subclave: (inicio, fin)}}."""
    HKEY_CURRENT_USER = object()

    def __init__(self, tree):
        self.tree = tree

    class Key:
        def __init__(self, path, data):
            self.path, self.data = path, data

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def OpenKey(self, parent, path):
        if isinstance(parent, Registro.Key):
            start, stop = parent.data[path]
            return Registro.Key(path, {"LastUsedTimeStart": start, "LastUsedTimeStop": stop})
        if path not in self.tree:
            raise OSError("no está")
        return Registro.Key(path, self.tree[path])

    def EnumKey(self, key, i):
        names = list(key.data)
        if i >= len(names):
            raise OSError("fin")
        return names[i]

    def QueryValueEx(self, key, name):
        return key.data[name], 4


class Llamada(unittest.TestCase):
    def setUp(self):
        byname._call.update(at=-1e9, on=False)
        self.addCleanup(byname._call.update, at=-1e9, on=False)

    def apps(self, nonpackaged, packaged=None):
        tree = {byname._MIC_KEY + r"\NonPackaged": nonpackaged, byname._MIC_KEY: {"NonPackaged": (0, 0), **(packaged or {})}}
        return mock.patch.dict(sys.modules, {"winreg": Registro(tree)})

    def test_otra_app_con_el_microfono(self):
        own = str(ROOT).replace("\\", "#") + "#desktop#electron#electron.exe"
        with self.apps({"C:#Users#x#AppData#Local#Discord#app-1.0#Discord.exe": (133, 0), own: (133, 0)}):
            self.assertEqual(byname._apps_on_mic(), 1)
        with self.apps({"C:#Users#x#AppData#Local#Discord#app-1.0#Discord.exe": (133, 140), own: (133, 0)}):
            self.assertEqual(byname._apps_on_mic(), 0)                       # Discord ya lo soltó

    def test_no_cuentan_el_companion_ni_los_navegadores(self):
        self.assertTrue(byname._own(str(ROOT).replace("\\", "#") + "#runtime#python#python.exe"))
        self.assertTrue(byname._own("C:#Program Files#Google#Chrome#Application#chrome.exe"))
        self.assertFalse(byname._own("C:#Program Files#Microsoft Teams#ms-teams.exe"))
        with self.apps({"C:#Program Files#Google#Chrome#Application#chrome.exe": (5, 0)}):
            self.assertEqual(byname._apps_on_mic(), 0)

    def test_las_de_la_tienda_tambien(self):
        with self.apps({}, {"MSTeams_8wekyb3d8bbwe": (9, 0)}):
            self.assertEqual(byname._apps_on_mic(), 1)

    @unittest.skipUnless(sys.platform == "win32", "solo Windows sabe si hay una llamada")
    def test_se_guarda_unos_segundos(self):
        with mock.patch.object(byname, "_apps_on_mic", return_value=1) as apps:
            self.assertTrue(byname.in_call())
            self.assertTrue(byname.in_call())
        apps.assert_called_once()


class Ajustes(unittest.TestCase):
    def tearDown(self):
        state.save(by_name="off")

    def test_modos(self):
        self.assertEqual(byname.mode(), "off")
        byname.set_mode("always")
        self.assertTrue(byname.active())
        with self.assertRaises(ValueError):
            byname.set_mode("a veces")

    def test_sin_llamadas_en_el_mac(self):
        with mock.patch.object(byname, "call_supported", return_value=False):
            with self.assertRaises(ValueError):
                byname.set_mode("call")
            state.save(by_name="call")
            self.assertEqual(byname.mode(), "off")             # un ajuste traído de Windows no se queda a medias

    def test_api(self):
        pc = TestClient(server.app, base_url="http://127.0.0.1:8299", client=("127.0.0.1", 50000))
        self.assertEqual(pc.get("/api/byname").json()["mode"], "off")
        r = pc.post("/api/byname", json={"mode": "always"})
        self.assertEqual((r.status_code, r.json()["active"]), (200, True))
        self.assertEqual(pc.post("/api/byname", json={"mode": "x"}).status_code, 400)
        self.assertEqual(pc.post("/api/byname", json={"mode": "off"}, headers={"Origin": "https://ejemplo.com"}).status_code, 403)
        self.assertIn("/api/byname", server.PAIRED_BLOCKED)


class WhisperFalso:
    ready = True
    engine = "local"
    model = None

    def __init__(self, text):
        self.text = text

    def transcribe(self, audio):
        return self.text


class FakeWS:
    def __init__(self):
        self.sent = []


class EnLaSesion(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        store.forget_all()
        persona = json.loads((ROOT / "personas" / "mika.json").read_text(encoding="utf-8"))
        self.name = persona["name"]
        self.s = session.Session(FakeWS(), persona, transcriber=WhisperFalso(""))
        self.sent = []

        async def send_json(data):
            self.sent.append(data)
        self.s.send_json = send_json
        self.s._run_turn = mock.AsyncMock()
        state.save(by_name="always")
        self.audio = np.zeros(16000, dtype=np.float32)

    async def asyncTearDown(self):
        state.save(by_name="off")
        await self.s.close()

    async def oye(self, text):
        self.s.stt.text = text
        await asyncio.create_task(self.s._gated_turn(self.audio))     # en su propia tarea, como en la sesión

    async def test_sin_su_nombre_ni_se_guarda_ni_contesta(self):
        await self.oye("pásame la munición que voy por B")
        self.s._run_turn.assert_not_awaited()
        self.assertEqual(store.recent(5), [])

    async def test_con_su_nombre_contesta_y_sigue_la_charla(self):
        await self.oye(f"{self.name}, ¿qué opinas de esta partida?")
        self.s._run_turn.assert_awaited_once()
        self.assertGreater(self.s.name_until, 0)
        await self.oye("¿y de la anterior?")                            # justo después: sin nombrarla
        self.assertEqual(self.s._run_turn.await_count, 2)
        self.s.name_until = 0.0                                          # pasado el rato
        await self.oye("¿y de la siguiente?")
        self.assertEqual(self.s._run_turn.await_count, 2)

    async def test_tras_su_respuesta_hay_un_rato_mas(self):
        await self.oye(f"{self.name}, cuéntame algo")
        self.s.name_until = 0.0
        await self.s.on_message({"type": "playback_end"})
        self.assertGreater(self.s.name_until, 0)                         # terminó de hablar: se le puede seguir
        self.assertFalse(self.s.name_reply)

    async def test_una_voz_no_la_interrumpe_mientras_habla(self):
        self.s.client_playing = True
        self.s.play_started = asyncio.get_running_loop().time() + 1e6    # que no caduque
        self.s.audio_bytes = 10 ** 9
        self.s.vad = mock.Mock(prob=mock.Mock(return_value=0.99))
        for _ in range(60):
            await self.s._frame(np.zeros(session.FRAME, dtype=np.float32))
        self.assertFalse(self.s.in_speech)

    async def test_avisa_cuando_empieza_una_llamada(self):
        state.save(by_name="call")
        with mock.patch.object(byname, "call_supported", return_value=True), \
                mock.patch.object(byname, "in_call", return_value=True):
            self.assertEqual(await self.s._gates(), (True, False))
        self.assertTrue(any(m.get("type") == "notice" and self.name in m.get("message", "") for m in self.sent))

    async def test_en_vivo_y_desde_el_telefono_no_se_usa(self):
        self.s.remote = True
        self.assertEqual(await self.s._gates(), (False, False))


if __name__ == "__main__":
    unittest.main()
