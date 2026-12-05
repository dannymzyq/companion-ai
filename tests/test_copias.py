"""Copias de seguridad de los recuerdos (28 nov 2026): una al día en data/copias, se quedan las 7 últimas."""
import sqlite3
import time
import unittest

from tests import ROOT  # noqa: F401  (fija el entorno de prueba)
from companion import store

DAY = 24 * 3600


class Copias(unittest.TestCase):
    def setUp(self):
        store.forget_all()               # también borra las copias
        store.add_memory("A Ana le encanta el café de Colombia", pinned=True)
        store.add_summary("Hablaron de un viaje largo a la costa en verano", 0, 0, time.time())

    def tearDown(self):
        store.forget_all()

    def test_la_copia_es_una_base_entera_con_los_recuerdos(self):
        copia = store.backup(now=time.time())
        self.assertTrue(copia and copia.is_file())
        db = sqlite3.connect(copia)
        try:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("SELECT fact, pinned FROM memories").fetchall(),
                             [("A Ana le encanta el café de Colombia", 1)])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM summaries").fetchone()[0], 1)
        finally:
            db.close()
        self.assertEqual(list(store.BACKUP_DIR.glob("*.tmp")), [])

    def test_una_al_dia(self):
        t = time.time()
        self.assertIsNotNone(store.backup(now=t))
        self.assertIsNone(store.backup(now=t + 3600))                       # una hora después: no toca
        self.assertIsNotNone(store.backup(now=t + store.BACKUP_EVERY + 1))  # al día siguiente, sí
        self.assertEqual(len(store._backups()), 2)

    def test_se_quedan_las_siete_ultimas(self):
        t = time.time() - 30 * DAY
        for day in range(10):
            store.backup(now=t + day * DAY)
        nombres = [p.name for p in store._backups()]
        self.assertEqual(len(nombres), store.BACKUP_KEEP)
        self.assertEqual(nombres[-1], time.strftime("companion-%Y%m%d-%H%M%S.db", time.localtime(t + 9 * DAY)))

    def test_borrar_todo_borra_tambien_las_copias(self):
        store.backup(now=time.time())
        store.forget_all()
        self.assertEqual(store._backups(), [])


if __name__ == "__main__":
    unittest.main()
