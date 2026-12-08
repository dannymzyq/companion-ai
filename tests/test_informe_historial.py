"""«Copiar informe» (companion/diagnostics.py) y el historial de conversaciones con búsqueda (store.history), 5 dic 2026.

Del informe importa sobre todo lo que NO lleva: claves, tu nombre, direcciones IP o MAC, correos, la carpeta de
usuario de las rutas, enlaces con token y, con LOG_TEXT=1, ninguna línea del registro.
"""
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from tests import TMP  # noqa: F401  (fija el entorno de prueba)
from companion import diagnostics, server, store
from companion.config import settings

SECRET = "clave-secreta-de-prueba-0123456789"


class Limpiar(unittest.TestCase):
    def test_tapa_direcciones_pero_no_horas_ni_versiones(self):
        s = diagnostics.scrub
        self.assertEqual(s("conectado a 192.168.1.50:8200"), "conectado a <ip>:8200")
        self.assertEqual(s("escucha en 127.0.0.1:8200 y 0.0.0.0"), "escucha en 127.0.0.1:8200 y 0.0.0.0")
        self.assertEqual(s("Windows 10.0.26100.1 a las 00:56:34,707"), "Windows 10.0.26100.1 a las 00:56:34,707")
        self.assertEqual(s("desde fe80::1ff:fe23:4567:890a y ::1"), "desde <ip> y ::1")
        self.assertEqual(s("tarjeta a4:5e:60:12:34:56"), "tarjeta <mac>")

    def test_tapa_correos_rutas_tokens_y_claves(self):
        s = diagnostics.scrub
        self.assertEqual(s("de alguien@ejemplo.com"), "de <correo>")
        self.assertEqual(s(r"en C:\Users\Ana\AppData\x.log"), r"en C:\Users\…\AppData\x.log")
        self.assertEqual(s("en /Users/ana/Library/x"), "en /Users/…/Library/x")
        self.assertEqual(s("https://192.168.1.5:8200/?pair=abcDEF123&x=1"), "https://<ip>:8200/?pair=…&x=1")
        self.assertEqual(s("clave AIzaSyA1234567890abcdefghijklmnopqrs"), "clave <clave>")
        self.assertEqual(s("sha " + "ab12" * 10), "sha <clave>")
        self.assertEqual(s(f"puesta {SECRET} aquí", secrets=[SECRET]), "puesta <clave> aquí")
        self.assertEqual(s("Ana dijo «Analizar»", names=["Ana"]), "<nombre> dijo «Analizar»")


class Registro(unittest.TestCase):
    def test_solo_avisos_y_errores_recortados(self):
        log = TMP / "registro_prueba.log"
        lines = ["2026-12-05 00:00:01,000 INFO companion: arranca",
                 "2026-12-05 00:00:02,000 WARNING companion.tts: sin voz completa",
                 "Traceback (most recent call last):",
                 "ValueError: un dato que no debe salir",
                 "2026-12-05 00:00:03,000 ERROR companion.llm: " + "x" * 400]
        log.write_bytes("\n".join(lines).encode("cp1252"))
        tail = diagnostics.log_tail(log)
        self.assertEqual(len(tail), 2)
        self.assertIn("WARNING", tail[0])
        self.assertTrue(tail[1].endswith("…") and len(tail[1]) == diagnostics.LINE_MAX + 1)
        self.assertNotIn("un dato", "\n".join(tail))
        self.assertEqual(diagnostics.log_tail(TMP / "no_existe.log"), [])


class Informe(unittest.TestCase):
    def setUp(self):
        self.log = settings.data_dir / "companion.log"
        self.log.parent.mkdir(parents=True, exist_ok=True)
        self.log.write_text(
            "2026-12-05 00:00:02,000 WARNING companion.x: Ana desde 192.168.1.50 con " + SECRET + " y ana@correo.es\n",
            encoding="utf-8")
        self.addCleanup(self.log.unlink, True)
        self.pc = TestClient(server.app, base_url="http://127.0.0.1:8299", client=("127.0.0.1", 50000))

    def text(self) -> str:
        with mock.patch.object(diagnostics, "_secrets", return_value=[SECRET]):
            r = self.pc.get("/api/diagnostics")
        self.assertEqual(r.status_code, 200)
        return r.json()["text"]

    def test_lleva_lo_util_y_nada_tuyo(self):
        text = self.text()
        for part in ("Versión:", "Modo:", "Cerebro:", "Oído:", "Voz:", "Acciones:", "Memoria:", "WARNING companion.x"):
            self.assertIn(part, text)
        for private in ("Ana", "192.168.1.50", SECRET, "ana@correo.es"):
            self.assertNotIn(private, text)
        self.assertIn("<nombre> desde <ip> con <clave> y <correo>", text)

    def test_con_log_text_no_va_el_registro(self):
        with mock.patch.object(settings, "log_text", True):
            text = self.text()
        self.assertNotIn("companion.x", text)
        self.assertIn("LOG_TEXT=1", text)

    def test_solo_en_esta_pc(self):
        self.assertIn("/api/diagnostics", server.PAIRED_BLOCKED)


class Historial(unittest.TestCase):
    def setUp(self):
        store.forget_all()
        self.ids = [store.add_message("user", "¿Te acuerdas de la canción de ayer?"),
                    store.add_message("assistant", "[accion: abrir_app | Spotify] ¡Claro! La pongo.", "feliz"),
                    store.add_message("user", "Pon otra canción, por favor")]
        self.addCleanup(store.forget_all)

    def test_busca_sin_tildes_y_sin_etiquetas(self):
        found = store.history("cancion")
        self.assertEqual([m["id"] for m in found["items"]], [self.ids[2], self.ids[0]])     # del más nuevo al más viejo
        self.assertEqual(found["terms"], ["cancion"])
        self.assertEqual(store.history("abrir")["items"], [])        # solo estaba dentro de la etiqueta
        self.assertEqual(store.history("clar")["items"][0]["text"], "¡Claro! La pongo.")
        self.assertEqual(store.history("canción ayer")["items"][0]["id"], self.ids[0])     # todas las palabras
        self.assertEqual(store.history('"); DROP TABLE messages; --')["items"], [])
        self.assertEqual(len(store.history()["items"]), 3)

    def test_de_pagina_en_pagina(self):
        first = store.history(limit=2)
        self.assertTrue(first["more"])
        rest = store.history(before=first["items"][-1]["id"], limit=2)
        self.assertFalse(rest["more"])
        self.assertEqual([m["id"] for m in first["items"] + rest["items"]], self.ids[::-1])

    def test_alrededor_y_borrado(self):
        around = store.history_around(self.ids[1], span=1)
        self.assertEqual([m["id"] for m in around["items"]], self.ids)
        self.assertEqual(around["focus"], self.ids[1])
        store.delete_message(self.ids[0])
        self.assertEqual([m["id"] for m in store.history("cancion")["items"]], [self.ids[2]])

    def test_el_indice_se_rehace_si_no_cuadra(self):
        with store._lock:
            store._db.execute("DELETE FROM messages_fts")
            store._db.commit()
        self.assertEqual(store.history("cancion")["items"], [])
        store._sync_fts()
        self.assertEqual(len(store.history("cancion")["items"]), 2)

    def test_api(self):
        pc = TestClient(server.app, base_url="http://127.0.0.1:8299", client=("127.0.0.1", 50000))
        r = pc.get("/api/history", params={"q": "canción"}).json()
        self.assertEqual(len(r["items"]), 2)
        self.assertEqual(pc.get(f"/api/history/{self.ids[1]}").json()["focus"], self.ids[1])
        self.assertIn("/api/history", server.PAIRED_BLOCKED)
        self.assertEqual(store.counts()["messages"], 3)


if __name__ == "__main__":
    unittest.main()
