"""«Reconocer tu voz» (companion/voiceprint.py, Session._gated_turn y grabar tu voz): el fbank, la huella cifrada, la
API y qué hace la sesión con una voz que no es la tuya. Con huellas de mentira: no hace falta el modelo ni el
micrófono, y nada suena."""
import asyncio
import base64
import json
import sys
import time
import unittest
from unittest import mock

import numpy as np

from tests import ROOT

from companion import secret, server, session, state, store, voiceprint
from companion.config import settings
from fastapi.testclient import TestClient

SECONDS = voiceprint.SR


def unit(*xs):
    v = np.zeros(voiceprint.DIM, dtype=np.float32)
    v[:len(xs)] = xs
    return v / np.linalg.norm(v)


def record(vecs):
    """Graba una huella con frases cuyas huellas son `vecs` (sin el modelo)."""
    it = iter(vecs)
    with mock.patch.object(voiceprint, "embed", side_effect=lambda audio: next(it)):
        return voiceprint.enroll([np.zeros(2 * SECONDS, dtype=np.float32) for _ in vecs])


class Fbank(unittest.TestCase):
    def test_forma(self):
        self.assertEqual(voiceprint.fbank(np.zeros(SECONDS, dtype=np.float32)).shape, (98, 80))
        self.assertEqual(voiceprint.fbank(np.zeros(100, dtype=np.float32)).shape, (0, 80))

    def test_sin_la_media_de_cada_banda(self):
        noise = 0.1 * np.random.default_rng(0).standard_normal(SECONDS).astype(np.float32)
        feats = voiceprint.fbank(noise)
        self.assertTrue(np.isfinite(feats).all())
        self.assertLess(float(np.abs(feats.mean(axis=0)).max()), 1e-3)

    def test_bandas_como_kaldi(self):
        banks = voiceprint._mel_banks()
        self.assertEqual(banks.shape, (80, 257))
        self.assertTrue((banks >= 0).all())
        self.assertTrue((banks.sum(axis=1) > 0).all())                   # ninguna banda vacía
        self.assertEqual(float(banks[:, -1].max()), 0.0)                 # la de Nyquist no entra
        peaks = banks.argmax(axis=1)
        self.assertTrue((np.diff(peaks) >= 0).all())                     # de grave a agudo


class Huella(unittest.TestCase):
    def setUp(self):
        voiceprint.forget()
        self.addCleanup(voiceprint.forget)

    def test_se_guarda_y_se_compara(self):
        worst = record([unit(1, 0.1), unit(1, 0.2), unit(1, 0.15), unit(1, 0.05)])
        self.assertGreater(worst, voiceprint.SELF_MATCH)
        ref = voiceprint.stored()
        self.assertAlmostEqual(float(np.linalg.norm(ref)), 1.0, places=5)
        with mock.patch.object(voiceprint, "embed", return_value=unit(1, 0.1)):
            self.assertGreater(voiceprint.score(np.zeros(SECONDS, dtype=np.float32)), 0.99)
        with mock.patch.object(voiceprint, "embed", return_value=unit(0, 1)):
            self.assertLess(voiceprint.score(np.zeros(SECONDS, dtype=np.float32)), voiceprint.MATCH)
        self.assertIsNone(voiceprint.score(np.zeros(SECONDS // 4, dtype=np.float32)))    # muy corta para saberlo

    def test_es_un_secreto_como_las_claves(self):
        self.assertIn(("voiceprint", "print"), secret.KEYS)
        record([unit(1, 0.1)] * 4)
        st = voiceprint.status()
        self.assertTrue(st["has_print"])                                 # a la interfaz, solo si la hay
        self.assertNotIn("print", st)
        self.assertNotIn(base64.b64encode(voiceprint.stored().tobytes()).decode("ascii"), json.dumps(st))

    @unittest.skipUnless(sys.platform == "win32", "DPAPI solo en Windows (en el Mac, el Llavero)")
    def test_cifrada_en_el_archivo(self):
        record([unit(1, 0.1)] * 4)
        clear = base64.b64encode(voiceprint.stored().tobytes()).decode("ascii")
        text = state.STATE_FILE.read_text(encoding="utf-8")
        self.assertNotIn(clear, text)
        self.assertTrue(json.loads(text)["voiceprint"]["print"].startswith("dpapi:"))

    def test_frases_de_dos_personas_no_valen(self):
        with self.assertRaises(ValueError):
            record([unit(1, 0), unit(0, 1), unit(1, 0), unit(0, 1)])
        self.assertIsNone(voiceprint.stored())

    def test_frases_cortas_no_cuentan(self):
        with self.assertRaises(ValueError):
            voiceprint.enroll([np.zeros(SECONDS, dtype=np.float32)] * voiceprint.ENROLL_PHRASES)

    def test_interruptor(self):
        with self.assertRaises(ValueError):
            voiceprint.set_enabled(True)                                 # sin huella no hay nada que encender
        record([unit(1, 0.1)] * 4)
        with mock.patch.object(voiceprint, "files_present", return_value=True):
            self.assertTrue(voiceprint.enabled())                        # grabarla la enciende
            voiceprint.set_enabled(False)
            self.assertFalse(voiceprint.enabled())
            self.assertIsNotNone(voiceprint.stored())                    # apagar no la borra
        with mock.patch.object(voiceprint, "files_present", return_value=False):
            voiceprint.set_enabled(True)
            self.assertFalse(voiceprint.enabled())                       # sin el modelo no filtra


class Api(unittest.TestCase):
    def setUp(self):
        voiceprint.forget()
        self.addCleanup(voiceprint.forget)
        self.pc = TestClient(server.app, base_url="http://127.0.0.1:8299", client=("127.0.0.1", 50000))

    def test_api(self):
        st = self.pc.get("/api/voiceprint").json()
        self.assertFalse(st["has_print"])
        self.assertEqual(len(st["phrases"]), voiceprint.ENROLL_PHRASES)
        self.assertEqual(self.pc.post("/api/voiceprint", json={"on": True}).status_code, 400)
        record([unit(1, 0.1)] * 4)
        with mock.patch.object(voiceprint, "files_present", return_value=True):
            self.assertFalse(self.pc.post("/api/voiceprint", json={"on": False}).json()["on"])
            self.assertTrue(self.pc.post("/api/voiceprint", json={"on": True}).json()["on"])
        self.assertEqual(self.pc.delete("/api/voiceprint", headers={"Origin": "https://ejemplo.com"}).status_code, 403)
        self.assertFalse(self.pc.delete("/api/voiceprint").json()["has_print"])
        self.assertIsNone(voiceprint.stored())
        self.assertIn("/api/voiceprint", server.PAIRED_BLOCKED)

    def test_descarga(self):
        with mock.patch.object(voiceprint, "runtime_ok", return_value=False):
            self.assertEqual(self.pc.post("/api/voiceprint/install").status_code, 409)
        with mock.patch.object(voiceprint, "files_present", return_value=True), \
                mock.patch.object(voiceprint, "install") as install:
            self.assertEqual(self.pc.post("/api/voiceprint/install").status_code, 200)
        install.assert_not_called()                                      # ya estaba: no se baja otra vez


class WhisperFalso:
    ready = True
    engine = "local"
    model = None

    def __init__(self):
        self.text, self.calls = "", 0

    def transcribe(self, audio):
        self.calls += 1
        return self.text


class FakeWS:
    def __init__(self):
        self.sent = []


class EnLaSesion(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        store.forget_all()
        persona = json.loads((ROOT / "personas" / "mika.json").read_text(encoding="utf-8"))
        self.name = persona["name"]
        self.stt = WhisperFalso()
        self.s = session.Session(FakeWS(), persona, transcriber=self.stt)
        self.sent = []

        async def send_json(data):
            self.sent.append(data)
        self.s.send_json = send_json
        self.s._run_turn = mock.AsyncMock()
        patch = mock.patch.object(voiceprint, "enabled", return_value=True)
        patch.start()
        self.addCleanup(patch.stop)
        self.audio = np.zeros(3 * SECONDS, dtype=np.float32)

    async def asyncTearDown(self):
        state.save(by_name="off")
        await self.s.close()

    async def oye(self, score, text="pon algo de música"):
        self.stt.text = text
        with mock.patch.object(voiceprint, "score", return_value=score):
            await asyncio.create_task(self.s._gated_turn(self.audio, None, self.audio))   # como en la sesión

    def enrolls(self):
        return [m for m in self.sent if m.get("type") == "voice_enroll"]

    async def test_otra_voz_ni_se_transcribe(self):
        await self.oye(0.1)
        self.s._run_turn.assert_not_awaited()
        self.assertEqual(self.stt.calls, 0)
        self.assertEqual(store.recent(5), [])

    async def test_tu_voz_contesta_sin_nombrarla(self):
        await self.oye(0.8)
        self.s._run_turn.assert_awaited_once()

    async def test_frase_corta_solo_si_la_nombras_o_seguis_hablando(self):
        await self.oye(None, "vale")
        self.s._run_turn.assert_not_awaited()
        await self.oye(None, self.name)
        self.assertEqual(self.s._run_turn.await_count, 1)
        await self.oye(None, "vale")                                     # justo después
        self.assertEqual(self.s._run_turn.await_count, 2)

    async def test_con_los_dos_filtros_hacen_falta_tu_voz_y_su_nombre(self):
        state.save(by_name="always")
        await self.oye(0.8)                                              # tu voz, sin nombrarla
        await self.oye(0.1, f"{self.name}, mira esto")                   # la nombran, pero no eres tú
        self.s._run_turn.assert_not_awaited()
        await self.oye(0.8, f"{self.name}, mira esto")
        self.s._run_turn.assert_awaited_once()

    async def test_mientras_habla_te_escucha_pero_no_la_corta_hasta_saber(self):
        self.s.client_playing = True
        self.s.play_started = time.monotonic() + 1e6                     # que no caduque
        self.s.audio_bytes = 10 ** 9
        self.s.vad = mock.Mock(prob=mock.Mock(return_value=0.99))
        with mock.patch.object(settings, "barge_in", True):
            for _ in range(session.BARGE_FRAMES + 2):
                await self.s._frame(np.zeros(session.FRAME, dtype=np.float32))
        self.assertTrue(self.s.in_speech)
        self.assertTrue(self.s.client_playing)                           # aún no la cortó

    async def test_grabar_tu_voz(self):
        with mock.patch.object(voiceprint, "files_present", return_value=True), \
                mock.patch.object(voiceprint, "enroll", return_value=0.8) as enroll:
            await self.s.on_message({"type": "voice_enroll", "on": True})
            await self.s._enroll_take(np.zeros(SECONDS, dtype=np.float32))          # corta: se repite
            for _ in range(voiceprint.ENROLL_PHRASES):
                await self.s._enroll_take(np.zeros(2 * SECONDS, dtype=np.float32))
        enroll.assert_called_once()
        steps = self.enrolls()
        self.assertEqual(steps[0], {"type": "voice_enroll", "step": 0, "of": voiceprint.ENROLL_PHRASES})
        self.assertTrue(steps[1].get("short"))
        self.assertEqual(steps[-1], {"type": "voice_enroll", "done": True})
        self.assertIsNone(self.s.enrolling)
        self.s._run_turn.assert_not_awaited()

    async def test_lo_que_lees_al_grabar_no_es_para_contestar(self):
        self.s.vad = mock.Mock(prob=mock.Mock(side_effect=[0.99] * 60 + [0.0] * 60))
        with mock.patch.object(voiceprint, "files_present", return_value=True):
            await self.s.on_message({"type": "voice_enroll", "on": True})
            for _ in range(120):
                await self.s._frame(np.zeros(session.FRAME, dtype=np.float32))
            await asyncio.gather(*[t for t in self.s.side if "expire" not in repr(t.get_coro())])
        self.assertEqual(len(self.s.enrolling), 1)                       # una frase de ~1,9 s de voz
        self.assertEqual(self.enrolls()[-1]["step"], 1)
        self.s._run_turn.assert_not_awaited()
        self.assertEqual(self.stt.calls, 0)

    async def test_grabar_falla_con_razon(self):
        with mock.patch.object(voiceprint, "files_present", return_value=False):
            await self.s.on_message({"type": "voice_enroll", "on": True})
        self.assertIn("descarga", self.enrolls()[-1]["error"])
        self.s.remote = True
        await self.s.on_message({"type": "voice_enroll", "on": True})
        self.assertIn("teléfono", self.enrolls()[-1]["error"])
        self.assertIsNone(self.s.enrolling)

    async def test_si_las_frases_no_se_parecen_lo_dice(self):
        with mock.patch.object(voiceprint, "files_present", return_value=True), \
                mock.patch.object(voiceprint, "enroll", side_effect=ValueError("Las frases no se parecen entre sí.")):
            await self.s.on_message({"type": "voice_enroll", "on": True})
            for _ in range(voiceprint.ENROLL_PHRASES):
                await self.s._enroll_take(np.zeros(2 * SECONDS, dtype=np.float32))
        self.assertEqual(self.enrolls()[-1]["error"], "Las frases no se parecen entre sí.")

    async def test_cancelar(self):
        with mock.patch.object(voiceprint, "files_present", return_value=True):
            await self.s.on_message({"type": "voice_enroll", "on": True})
        await self.s.on_message({"type": "voice_enroll", "on": False})
        self.assertIsNone(self.s.enrolling)

    async def test_en_vivo_y_desde_el_telefono_no_se_filtra(self):
        self.s.remote = True
        self.assertEqual(await self.s._gates(), (False, False))


if __name__ == "__main__":
    unittest.main()
