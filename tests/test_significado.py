"""Memoria por significado (companion/meaning.py) con un modelo de juguete: cada palabra clave enciende una dimensión,
así que «la michi no para de maullar» se parece a «tiene una gata, Luna» sin compartir palabras. No carga el modelo
de verdad (que puede no estar: en la CI no se descarga) ni toca models/ ni data/ reales.
"""
import asyncio
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import httpx
import numpy as np
from fastapi.testclient import TestClient

from tests import ROOT  # (también fija el entorno de prueba)

from companion import meaning, server, session, state, store
from companion.config import settings

CONCEPTS = (
    ("gata", "michi", "maull", "luna"),
    ("ramen", "cenar", "ceno", "hambre"),
    ("guitarra", "acordes"),
    ("coche", "mecánico", "averí"),
    ("migraña", "cabeza"),
)


class Juguete:
    """Un «modelo» que da un vector por conceptos (y un poco de fondo común, como los de verdad)."""

    def __init__(self):
        self.calls = 0
        self.generic = self.encode(list(meaning.GENERIC)).mean(axis=0)

    def encode(self, texts):
        self.calls += 1
        out = np.zeros((len(texts), meaning.DIM), dtype=np.float32)
        for i, t in enumerate(texts):
            low = t.lower()
            for d, words in enumerate(CONCEPTS):
                if any(w in low for w in words):
                    out[i, d] = 1.0
            out[i, -1] = 0.3
        return out / np.linalg.norm(out, axis=1, keepdims=True)


OLD = [
    "Ana tiene una gata que se llama Luna",
    "A Ana le encanta el ramen picante",
    "Ana está aprendiendo a tocar la guitarra",
    "Ana tiene un coche viejo",
]
FILLER = [f"Ana visitó el museo número {i}" for i in range(35)]     # los recientes, que ya van en el prompt


class ConJuguete(unittest.TestCase):
    """Base: el modelo de juguete cargado, los recuerdos de OLD fuera de los 35 recientes y sus vectores hechos."""

    def setUp(self):
        store.forget_all()
        meaning.forget()
        for fact in OLD + FILLER:
            self.assertTrue(store.add_memory(fact))
        self.toy = Juguete()
        for target, value in (("_engine", self.toy), ("_failed", ""), ("BATCH", 64)):
            p = mock.patch.object(meaning, target, value)
            p.start()
            self.addCleanup(p.stop)
        for p in (mock.patch.dict(os.environ, {"COMPANION_MEANING": "1"}),
                  mock.patch.object(meaning, "files_present", return_value=True),
                  mock.patch.object(meaning, "runtime_ok", return_value=True)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(store.forget_all)
        self.addCleanup(meaning.forget)
        meaning._refresh()

    def ask(self, text):
        asyncio.run(meaning.prepare(text, "Ana Mika"))
        return meaning.related_memories(text, skip_recent=35, limit=5, ignore="Ana Mika")


class BuscaPorSignificado(ConJuguete):
    def test_encuentra_sin_compartir_palabras(self):
        text = "la michi no para de maullar"
        self.assertNotIn(OLD[0], store.relevant_memories(text, skip_recent=35, ignore="Ana Mika"))   # por palabras, no
        self.assertEqual(self.ask(text)[:1], [OLD[0]])

    def test_lo_que_no_se_parece_no_entra(self):
        self.assertEqual(self.ask("¿qué hora es?"), [])
        self.assertNotIn(OLD[3], self.ask("me muero de hambre, ¿qué ceno?"))

    def test_por_palabras_y_por_significado_a_la_vez(self):
        got = self.ask("tengo hambre y la gata no para de maullar")
        self.assertIn(OLD[0], got)                       # por las dos (comparten «gata»)
        self.assertIn(OLD[1], got)                       # solo por significado (hambre → ramen)
        self.assertEqual(got[0], OLD[0])                 # lo que sale por las dos va primero

    def test_como_mucho_los_que_tocan(self):
        got = self.ask("hambre, gata, acordes y el mecánico")
        meaning_only = [f for f in got if f not in store.relevant_memories(
            "hambre, gata, acordes y el mecánico", skip_recent=35, ignore="Ana Mika")]
        self.assertLessEqual(len(meaning_only), meaning.MEMORY_HITS)

    def test_los_recientes_y_los_fijados_no_se_buscan(self):
        store.add_memory("Ana tiene un gato gris", pinned=True)
        got = self.ask("el michi está raro")
        self.assertNotIn("Ana tiene un gato gris", got)  # fijado: ya va siempre en el prompt
        self.assertNotIn(FILLER[-1], got)

    def test_sin_vector_a_tiempo_va_solo_por_palabras(self):
        text = "la michi no para de maullar"
        self.assertEqual(meaning.related_memories(text, skip_recent=35, ignore="Ana Mika"),
                         store.relevant_memories(text, skip_recent=35, ignore="Ana Mika"))

    def test_apagado_va_solo_por_palabras(self):
        meaning.set_enabled(False)
        self.addCleanup(state.save, meaning=True)
        self.assertIsNone(meaning._engine)               # apagado: se suelta el modelo
        self.assertEqual(self.ask("la michi no para de maullar"), [])

    def test_resumenes_con_su_fecha(self):
        for i in range(8):
            store.add_summary(f"Hablaron del tiempo, día {i}", i * 10, i * 10 + 9, 1000.0 + i)
        self.assertEqual(store.older_summaries(8), [])     # los 8 recientes ya van en el prompt de sistema
        store.add_summary("Ana contó que su gata Luna se escapó y la encontró en el tejado", 100, 120, 2000.0)
        for i in range(8):
            store.add_summary(f"Hablaron de series, parte {i}", 200 + i * 10, 209 + i * 10, 3000.0 + i)
        meaning._refresh()
        text = "la michi no para de maullar"
        asyncio.run(meaning.prepare(text, "Ana Mika"))
        got = meaning.related_summaries(text, skip_recent=8, ignore="Ana Mika")
        self.assertEqual([t for t, _ in got], ["Ana contó que su gata Luna se escapó y la encontró en el tejado"])
        self.assertEqual(got[0][1], 2000.0)


class Vectores(ConJuguete):
    def test_se_guardan_y_no_se_recalculan(self):
        self.assertEqual(set(store.load_vectors()), {meaning.key(t) for t in store.passages()})
        calls = self.toy.calls
        meaning.forget()                                  # como al arrancar: se leen de companion.db
        meaning._refresh()
        self.assertEqual(self.toy.calls, calls)

    def test_los_de_recuerdos_borrados_se_quitan(self):
        with store._lock:
            store._db.execute("DELETE FROM memories WHERE fact = ?", (OLD[3],))
            store._db.commit()
        meaning._refresh()
        self.assertNotIn(meaning.key(OLD[3]), store.load_vectors())
        self.assertNotIn(meaning.key(OLD[3]), meaning._vecs)

    def test_olvidar_todo_los_borra(self):
        self.assertTrue(store.load_vectors())
        store.forget_all()
        meaning.forget()
        self.assertEqual(store.load_vectors(), {})
        self.assertEqual(meaning._vecs, {})
        self.assertEqual(len(meaning._queries), 0)

    def test_el_modelo_va_en_la_clave(self):
        self.assertEqual(meaning.key("hola"), meaning.key("hola"))
        with mock.patch.object(meaning, "MODEL_ID", "otro"):
            other = meaning.key("hola")
        self.assertNotEqual(other, meaning.key("hola"))

    def test_sin_modelo_no_espera_y_lo_carga_de_fondo(self):
        with mock.patch.object(meaning, "_engine", None), mock.patch.object(meaning, "_schedule") as sched:
            asyncio.run(meaning.prepare("la michi no para de maullar", "Ana Mika"))
        sched.assert_called_once()
        self.assertEqual(len(meaning._queries), 0)


class Mensaje(unittest.TestCase):
    def test_sin_nombres_y_solo_si_dice_algo(self):
        self.assertEqual(meaning._query_text("Mika, ¿te acuerdas de mi gata?", "Ana Mika"), ", ¿te acuerdas de mi gata?")
        self.assertEqual(meaning._query_text("Mika", "Ana Mika"), "")
        self.assertEqual(meaning._query_text("ok", "Ana Mika"), "")

    def test_mezcla_por_rangos(self):
        self.assertEqual(meaning._rrf(["a", "b", "c"], ["d", "a"]), ["a", "d", "b", "c"])
        self.assertEqual(meaning._rrf(["a"], []), ["a"])


class Descarga(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="significado_"))
        self.body = b"modelo de prueba"
        files = {"modelo.onnx": ("https://huggingface.co/x/modelo.onnx", len(self.body), hashlib.sha256(self.body).hexdigest())}
        for target, value in (("DIR", self.dir), ("FILES", files), ("progress", {})):
            p = mock.patch.object(meaning, target, value)
            p.start()
            self.addCleanup(p.stop)

    def client(self, body):
        real = httpx.AsyncClient

        def make(**kw):
            return real(transport=httpx.MockTransport(lambda req: httpx.Response(200, content=body)), **kw)
        return mock.patch.object(httpx, "AsyncClient", make)

    def test_comprueba_la_suma(self):
        with self.client(b"otra cosa distinta"):
            asyncio.run(meaning.install())
        self.assertIn("no es el esperado", meaning.progress["error"])
        self.assertEqual(list(self.dir.iterdir()), [])          # ni el archivo ni el .part

    def test_baja_lo_que_falta(self):
        with self.client(self.body):
            asyncio.run(meaning.install())
        self.assertEqual(meaning.progress["status"], "lista")
        self.assertEqual((self.dir / "modelo.onnx").read_bytes(), self.body)
        self.assertTrue(meaning.files_present())

    def test_un_archivo_de_otro_tamano_cuenta_como_que_falta(self):
        (self.dir / "modelo.onnx").write_bytes(b"x")              # el de un modelo anterior
        self.assertFalse(meaning.files_present())


class Endpoint(unittest.TestCase):
    def setUp(self):
        self.pc = TestClient(server.app, base_url="http://127.0.0.1:8299", client=("127.0.0.1", 50000))
        self.addCleanup(state.save, meaning=True)

    def test_estado_y_apagar(self):
        st = self.pc.get("/api/meaning").json()
        self.assertEqual(set(st), {"enabled", "installed", "ready", "failed", "size_mb", "progress"})
        self.assertEqual(st["size_mb"], meaning.SIZE_MB)
        r = self.pc.post("/api/meaning", json={"enabled": False})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["enabled"])
        self.assertFalse(meaning.enabled())
        web = self.pc.post("/api/meaning", json={"enabled": True}, headers={"Origin": "https://ejemplo.com"})
        self.assertEqual(web.status_code, 403)

    def test_el_telefono_no_lo_cambia(self):
        self.assertIn("/api/meaning", server.PAIRED_BLOCKED)


class EnElPrompt(unittest.TestCase):
    def test_los_recuerdos_mezclados_llegan_al_ultimo_mensaje(self):
        store.forget_all()
        self.addCleanup(store.forget_all)
        persona = json.loads((ROOT / "personas" / "mika.json").read_text(encoding="utf-8"))
        s = session.Session(mock.Mock(), persona, transcriber=None)
        store.add_message("user", "la michi no para de maullar")
        with mock.patch.object(meaning, "related_memories", return_value=["Ana tiene una gata que se llama Luna"]) as rm, \
                mock.patch.object(meaning, "related_summaries", return_value=[]):
            msgs = s._messages()
        rm.assert_called_once()
        self.assertEqual(rm.call_args.kwargs["ignore"], f"{settings.user_name} {persona['name']}")
        self.assertIn("Ana tiene una gata que se llama Luna", msgs[-1]["content"])
        self.assertNotIn("Luna", msgs[0]["content"])                   # nunca en el prompt de sistema


if __name__ == "__main__":
    unittest.main()
