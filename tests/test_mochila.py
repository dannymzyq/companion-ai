"""La Mochila (28 nov 2026): importar añade sin pisar lo que ya hay y entiende las mochilas de todas las ediciones.

El perfil (con el año de nacimiento, que decide los temas +18) y la personalidad elegida solo cambian si la interfaz
lo pide después de preguntar (`use_profile`, `use_personality`).
"""
import unittest

from fastapi.testclient import TestClient

from tests import ROOT  # noqa: F401
from companion import pairing, personality, profile, server, state, store

ORIGIN = {"Origin": "http://127.0.0.1:8299"}
ANA = {"name": "Ana", "birth_year": 1990, "gender": "mujer"}


def propia(name, **extra):
    return {"name": name, "summary": "Una de prueba", "traits": {"warmth": 0.8}, **extra}


class Mochila(unittest.TestCase):
    def setUp(self):
        store.forget_all()
        state.save(profile=dict(ANA), morning_briefing=True, personality={}, char_presets=[])
        self.client = TestClient(server.app, base_url="http://127.0.0.1:8299", client=("127.0.0.1", 50000))

    def importar(self, pack, **permisos):
        r = self.client.post("/api/backpack", json={**pack, **permisos}, headers=ORIGIN)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    @staticmethod
    def de_otra_pc(**cambios):
        """La mochila de otra PC: otro perfil, otra personalidad elegida (una propia) y un perfil de personaje."""
        return {"format": pairing.BACKPACK_FORMAT,
                "profile": {"name": "Leo", "birth_year": 2001, "gender": "hombre"},
                "morning_briefing": False,
                "personality": {"selected": "c_otra1234", "custom": [propia("Bromista", id="c_otra1234")]},
                "memories": [{"fact": "A Leo le encanta el café de Colombia", "ts": 1.0, "pinned": True}],
                "summaries": [{"text": "Hablaron de un viaje largo a la costa en verano", "ts": 2.0}],
                "presets": [{"id": "pr_otro1234", "name": "Noche", "personality_id": "c_otra1234"}],
                **cambios}

    def test_sin_permiso_no_cambia_el_perfil_ni_la_personalidad(self):
        antes = personality.active_id()
        res = self.importar(self.de_otra_pc())
        self.assertEqual(profile.get(), ANA)
        self.assertTrue(profile.morning_briefing())
        self.assertEqual(personality.active_id(), antes)
        self.assertFalse(res["profile_changed"])
        self.assertFalse(res["personality_changed"])
        # Lo demás sí se añade
        self.assertEqual((res["imported_memories"], res["imported_summaries"], res["imported_personalities"],
                          res["imported_presets"]), (1, 1, 1, 1))
        self.assertTrue(store.memory_items()[0]["pinned"])

    def test_con_permiso_usa_su_perfil_y_su_personalidad(self):
        res = self.importar(self.de_otra_pc(), use_profile=True, use_personality=True)
        self.assertEqual(profile.get(), {"name": "Leo", "birth_year": 2001, "gender": "hombre"})
        self.assertFalse(profile.morning_briefing())
        # La elegida es la copia de aquí de su personalidad propia, que tiene otro id
        self.assertEqual(personality.active()["name"], "Bromista")
        self.assertNotEqual(personality.active_id(), "c_otra1234")
        # y su perfil de personaje apunta a esa copia
        noche = next(p for p in profile.list_presets() if p["name"] == "Noche")
        self.assertEqual(noche["personality_id"], personality.active_id())
        self.assertTrue(res["profile_changed"] and res["personality_changed"])

    def test_un_perfil_no_valido_no_se_usa(self):
        self.importar(self.de_otra_pc(profile={"name": "Leo", "birth_year": 1700, "gender": ""}), use_profile=True)
        self.assertEqual(profile.get(), ANA)

    def test_las_propias_que_trae_no_cambian_la_elegida(self):
        personality.select(personality.DEFAULT)
        self.importar(self.de_otra_pc(personality={"custom": [propia("Una"), propia("Dos")]}))
        self.assertEqual(personality.active_id(), personality.DEFAULT)
        self.assertEqual({p["name"] for p in personality.custom()}, {"Una", "Dos"})

    def test_importarla_dos_veces_no_duplica_nada(self):
        self.importar(self.de_otra_pc())
        res = self.importar(self.de_otra_pc())
        self.assertEqual((res["imported_memories"], res["imported_summaries"], res["imported_personalities"],
                          res["imported_presets"]), (0, 0, 0, 0))
        self.assertEqual(len(personality.custom()), 1)
        self.assertEqual(len(profile.list_presets()), 1)

    def test_no_sustituye_ni_deja_fuera_los_perfiles_de_personaje_de_aqui(self):
        mios = {profile.save_preset({"name": f"Mío {i}"})["id"] for i in range(profile.MAX_PRESETS - 1)}
        res = self.importar(self.de_otra_pc(presets=[{"name": "Mío 0"}, {"name": "Nuevo 1"}, {"name": "Nuevo 2"}]))
        ids = {p["id"] for p in profile.list_presets()}
        self.assertLessEqual(mios, ids)
        self.assertEqual(len(ids), profile.MAX_PRESETS)
        self.assertEqual(res["imported_presets"], 1)

    def test_entiende_la_mochila_del_telefono_y_de_companion_live(self):
        """Hasta la 0.11.1 el teléfono y Companion Live la marcan con `schema`, llaman `content` al recuerdo y
        guardan la elegida en `personality_id`. Un `merge: false` en el archivo no borra lo de aquí."""
        store.add_memory("Ana colecciona discos de vinilo")
        pack = {"schema": pairing.BACKPACK_FORMAT, "exported_at": "2026-11-28T10:00:00Z", "character": "Natsumi",
                "profile": {"name": "Leo", "birth_year": 2001, "gender": "hombre"},
                "personality_id": "c_tel12345", "custom_personalities": [propia("Del teléfono", id="c_tel12345")],
                "memories": [{"content": "Leo entrena para una maratón en marzo", "pinned": False, "ts": 3.0}],
                "summaries": [{"text": "Charlaron sobre el plan de entrenamiento de la semana", "ts": 4.0}],
                "merge": False}
        res = self.importar(pack, use_personality=True)
        facts = {m["fact"] for m in store.memory_items()}
        self.assertEqual(facts, {"Ana colecciona discos de vinilo", "Leo entrena para una maratón en marzo"})
        self.assertEqual(res["imported_summaries"], 1)
        self.assertEqual(personality.active()["name"], "Del teléfono")
        self.assertEqual(profile.get(), ANA)

    def test_exporta_las_dos_marcas_del_formato(self):
        pack = self.client.get("/api/backpack").json()
        self.assertEqual(pack["format"], pairing.BACKPACK_FORMAT)
        self.assertEqual(pack["schema"], pairing.BACKPACK_FORMAT)
        self.assertEqual(pack["personality"]["selected"], personality.active_id())
        self.assertTrue(pairing.is_backpack(pack))

    def test_rechaza_lo_que_no_es_una_mochila(self):
        for body in ({"format": "otra-cosa"}, {"memories": [{"fact": "Algo que no es de una mochila"}]}):
            r = self.client.post("/api/backpack", json=body, headers=ORIGIN)
            self.assertEqual(r.status_code, 400)
        self.assertEqual(store.memory_items(), [])


if __name__ == "__main__":
    unittest.main()
