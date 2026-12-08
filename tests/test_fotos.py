"""Fotos que te manda (5 dic 2026): cuándo se entiende que le pides una foto suya (play.guess_photo), la etiqueta
[foto: pose | fondo], la foto por defecto si el modelo la olvida, y el turno entero con un cerebro de mentira: el
recordatorio va en tu mensaje, la foto sale hacia la interfaz y queda en el historial. Sin modelos ni voz."""
import json
import time
import unittest
from unittest import mock

from tests import ROOT  # noqa: F401  (prepara el entorno de prueba)

from companion import llm, play, prompt, session, store
from companion.config import settings
from companion.tags import TagStream


class FakeWS:
    def __init__(self):
        self.sent = []

    async def send_text(self, text):
        self.sent.append(json.loads(text))

    async def send_bytes(self, data):
        pass


class Peticion(unittest.TestCase):
    def test_se_la_pides(self):
        for text in ("Mándame una foto tuya", "¿me pasas una foto?", "hazte un selfie", "Quiero una foto de ti",
                     "envíame otra foto porfa", "sácate una foto con ese vestido", "¿me enseñas una foto?",
                     "un selfi, anda", "¿te tomas una foto para mí?"):
            self.assertTrue(play.guess_photo(text), text)

    def test_no_es_para_ella(self):
        for text in ("mira esta foto", "te mandé una foto de mi perro", "envíame la foto que te pasé",
                     "no me mandes fotos", "toma una foto de la pantalla", "me encantan las fotos de paisajes",
                     "hazme una foto", "", None):
            self.assertFalse(play.guess_photo(text), text)


class Etiqueta(unittest.TestCase):
    def test_pose_y_fondo(self):
        p = TagStream()
        out = [*p.feed("[emo:feliz] ¡Ahí va, recién salida! [foto: Paz | Mañana]"), *p.flush()]
        self.assertEqual([s.text for s in out], ["¡Ahí va, recién salida!"])
        self.assertEqual(p.photos, [("paz", "manana")])

    def test_fuera_de_la_lista(self):
        p = TagStream()
        p.feed("[foto: haciendo el pino | playa]")
        p.feed("[foto:]")
        self.assertEqual(p.photos, [(None, None), (None, None)])


class LaFoto(unittest.TestCase):
    def setUp(self):
        self.s = session.Session(FakeWS(), prompt.load_persona(settings.persona_path), transcriber=mock.MagicMock())

    def photo(self, reply, emotion=None, hour=12):
        p = TagStream()
        p.feed(reply)
        p.flush()
        self.s.emotion = emotion
        local = time.struct_time((2026, 12, 5, hour, 0, 0, 5, 339, 0))
        with mock.patch.object(session.time, "localtime", return_value=local):
            return self.s._photo(p)

    def test_la_que_elige(self):
        self.assertEqual(self.photo("[foto: beso | neon]", "enamorada"),
                         {"pose": "beso", "scene": "neon", "emotion": "enamorada"})

    def test_si_la_olvida_segun_como_se_siente_y_la_hora(self):
        self.assertEqual(self.photo("¡Ahí va!", "emocionada", hour=8),
                         {"pose": "celebrar", "scene": "manana", "emotion": "emocionada"})
        self.assertEqual(self.photo("Toma.", None, hour=3), {"pose": "paz", "scene": "neon", "emotion": "feliz"})
        self.assertEqual(self.photo("[foto: posar | playa]", "feliz", hour=18)["scene"], "atardecer")
        for emotion, pose in session.PHOTO_BY_EMOTION.items():
            self.assertIn(pose, prompt.PHOTO_POSES, emotion)
        self.assertEqual(set(session.PHOTO_BY_EMOTION), set(prompt.EMOTIONS))
        self.assertTrue(set(prompt.PHOTO_POSES) <= set(prompt.GESTURES))     # cada pose es un gesto del 3D


class ElTurno(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.ws = FakeWS()
        self.s = session.Session(self.ws, prompt.load_persona(settings.persona_path), transcriber=mock.MagicMock())
        self.seen = []

    async def asyncTearDown(self):
        await self.s.close()

    async def turn(self, text, reply):
        async def stream_chat(messages, sampling, images=None, background=False):
            self.seen.append(messages)
            for i in range(0, len(reply), 7):
                yield reply[i:i + 7]

        async def speak(sess, queue, t0):                       # sin voz: solo se apuntan las frases
            while (sentence := await queue.get()) is not None:
                sess.sent_sentences.append(sentence.text)
                sess.emotion = sentence.emotion or sess.emotion

        with mock.patch.object(llm, "stream_chat", stream_chat), mock.patch.object(session.Session, "_speak", speak):
            await self.s._run_turn(text)
        return [m for m in self.ws.sent if m.get("type") == "photo"]

    async def test_se_la_pides_y_te_la_manda(self):
        photos = await self.turn("Mándame una foto tuya", "[emo:feliz] ¡Ahí va, con esta luz! [foto: paz | atardecer]")
        self.assertEqual(photos, [{"type": "photo", "pose": "paz", "scene": "atardecer", "emotion": "feliz"}])
        self.assertIn("[foto: pose | fondo]", self.seen[0][-1]["content"])          # el recordatorio, en tu mensaje
        self.assertNotIn("[foto:", self.seen[0][0]["content"])                       # y nunca en el prompt de sistema
        last = store.since(0)[-1]
        self.assertEqual(last[1], "assistant")
        self.assertTrue(last[2].endswith("[foto: paz | atardecer]"))
        self.assertEqual(store.plain_message(last[2]), "¡Ahí va, con esta luz!")

    async def test_sin_pedirla_no_hay_foto(self):
        photos = await self.turn("¿Qué tal tu día?", "[emo:feliz] Muy bien, gracias. [foto: paz | neon]")
        self.assertEqual(photos, [])
        self.assertNotIn("[foto: pose | fondo]", self.seen[0][-1]["content"])
        self.assertNotIn("[foto:", store.since(0)[-1][2])


if __name__ == "__main__":
    unittest.main()
