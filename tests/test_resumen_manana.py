"""Resumen de la mañana con el tiempo y tu calendario (companion/briefing.py): el lector de iCal (zonas, días enteros,
repeticiones y sus excepciones), el texto del tiempo, la espera corta, el enlace cifrado que nunca vuelve a la
interfaz y el saludo. Sin red: Open-Meteo y el calendario se simulan."""
import asyncio
import json
import sys
import time
import types
import unittest
from datetime import date
from unittest import mock
from zoneinfo import ZoneInfo

import httpx

from tests import ROOT  # noqa: F401  (prepara el entorno de prueba)

from companion import briefing, diagnostics, server, session, state, store
from fastapi.testclient import TestClient

LOCAL = ZoneInfo("America/Mexico_City")                  # UTC−6 todo el año
MONDAY = date(2026, 12, 7)
TZ = "TZID=America/Mexico_City"
ICS_URL = "https://calendario.ejemplo.com/privado/abc123/basic.ics"
ORIGIN = {"Origin": "http://127.0.0.1:8299"}


def cal(*events: str) -> str:
    body = "".join("BEGIN:VEVENT\r\n" + "\r\n".join(line.strip() for line in e.strip().splitlines()) + "\r\nEND:VEVENT\r\n"
                   for e in events)
    return f"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Prueba//ES\r\n{body}END:VCALENDAR\r\n"


def on(*events: str, day: date = MONDAY) -> list[dict]:
    return briefing.events_on(briefing.parse_ics(cal(*events), LOCAL), day, LOCAL)


def titles(*events: str, day: date = MONDAY) -> list[str]:
    return [e["title"] for e in on(*events, day=day)]


def weekly(start: str, extra: str = "", uid: str = "w", title: str = "Clase") -> str:
    return f"UID:{uid}\nDTSTART;{TZ}:{start}\nDTEND;{TZ}:{start[:9]}235900\nSUMMARY:{title}\n{extra}"


class Calendario(unittest.TestCase):
    def test_suelto_con_zona_y_su_alarma(self):
        ev = (f"UID:a\nDTSTART;{TZ}:20261207T093000\nDTEND;{TZ}:20261207T103000\nSUMMARY:Dentista\\, revisión\n"
              "BEGIN:VALARM\nACTION:EMAIL\nSUMMARY:Esto es la alarma\nTRIGGER:-PT15M\nEND:VALARM")
        self.assertEqual(on(ev), [{"time": "09:30", "title": "Dentista, revisión"}])
        self.assertEqual(on(ev, day=date(2026, 12, 8)), [])

    def test_en_utc_y_flotante(self):
        self.assertEqual(on("UID:u\nDTSTART:20261207T150000Z\nSUMMARY:Llamada"), [{"time": "09:00", "title": "Llamada"}])
        self.assertEqual(on("UID:f\nDTSTART:20261207T080000\nSUMMARY:Gimnasio"), [{"time": "08:00", "title": "Gimnasio"}])
        # una zona con nombre de Windows no se entiende: cuenta como hora de aquí
        self.assertEqual(on("UID:z\nDTSTART;TZID=Romance Standard Time:20261207T120000\nSUMMARY:Comida"),
                         [{"time": "12:00", "title": "Comida"}])

    def test_de_todo_el_dia(self):
        self.assertEqual(on("UID:b\nDTSTART;VALUE=DATE:20261207\nDTEND;VALUE=DATE:20261208\nSUMMARY:Cumpleaños de Leo"),
                         [{"time": "", "title": "Cumpleaños de Leo"}])
        self.assertEqual(titles("UID:v\nDTSTART;VALUE=DATE:20261205\nDTEND;VALUE=DATE:20261209\nSUMMARY:Viaje"), ["Viaje"])
        # el día del final no cuenta: acabó ayer
        self.assertEqual(titles("UID:p\nDTSTART;VALUE=DATE:20261205\nDTEND;VALUE=DATE:20261207\nSUMMARY:Puente"), [])

    def test_lo_que_viene_de_ayer(self):
        midnight = f"UID:m\nDTSTART;{TZ}:20261206T220000\nDTEND;{TZ}:20261207T000000\nSUMMARY:Cena"
        self.assertEqual(titles(midnight), [])                      # acabó justo a medianoche: no sigue hoy
        late = f"UID:l\nDTSTART;{TZ}:20261206T220000\nDTEND;{TZ}:20261207T020000\nSUMMARY:Fiesta"
        self.assertEqual(on(late), [{"time": "hasta las 02:00", "title": "Fiesta"}])

    def test_semanal_con_sus_excepciones(self):
        self.assertEqual(on(weekly("20261102T180000", "RRULE:FREQ=WEEKLY")), [{"time": "18:00", "title": "Clase"}])
        self.assertEqual(titles(weekly("20261102T180000", f"RRULE:FREQ=WEEKLY\nEXDATE;{TZ}:20261207T180000")), [])
        self.assertEqual(titles(weekly("20261102T180000", "RRULE:FREQ=WEEKLY;UNTIL=20261201T000000Z")), [])
        self.assertEqual(titles(weekly("20261130T180000", "RRULE:FREQ=WEEKLY;INTERVAL=2")), [])
        self.assertEqual(titles(weekly("20261123T180000", "RRULE:FREQ=WEEKLY;INTERVAL=2")), ["Clase"])
        self.assertEqual(titles(weekly("20261116T180000", "RRULE:FREQ=WEEKLY;COUNT=3")), [])      # 16, 23 y 30
        self.assertEqual(titles(weekly("20261116T180000", "RRULE:FREQ=WEEKLY;COUNT=4")), ["Clase"])
        self.assertEqual(titles(weekly("20261103T180000", "RRULE:FREQ=WEEKLY;BYDAY=MO,WE")), ["Clase"])  # empezó en martes
        self.assertEqual(titles(weekly("20261103T180000", "RRULE:FREQ=DAILY;BYDAY=TU,TH")), [])

    def test_una_vez_cambiada(self):
        master = weekly("20261102T180000", "RRULE:FREQ=WEEKLY", uid="s")
        moved = f"UID:s\nRECURRENCE-ID;{TZ}:20261207T180000\nDTSTART;{TZ}:20261207T193000\nSUMMARY:Clase (otra hora)"
        self.assertEqual(on(master, moved), [{"time": "19:30", "title": "Clase (otra hora)"}])
        self.assertEqual(on(master, moved, day=date(2026, 12, 14)), [{"time": "18:00", "title": "Clase"}])

    def test_en_utc_cuenta_en_su_zona(self):
        # los lunes a las 03:00 UTC son los domingos a las 21:00 en México
        ev = "UID:x\nDTSTART:20261102T030000Z\nRRULE:FREQ=WEEKLY;BYDAY=MO\nSUMMARY:Directo"
        self.assertEqual(on(ev, day=date(2026, 12, 6)), [{"time": "21:00", "title": "Directo"}])
        self.assertEqual(on(ev), [])

    def test_mensual_y_anual(self):
        def monthly(rule, start="20260105"):
            return f"UID:{rule}\nDTSTART;{TZ}:{start}T100000\nRRULE:{rule}\nSUMMARY:{rule}"
        self.assertEqual(titles(monthly("FREQ=MONTHLY;BYDAY=1MO")), ["FREQ=MONTHLY;BYDAY=1MO"])   # primer lunes
        self.assertEqual(titles(monthly("FREQ=MONTHLY;BYDAY=-1MO")), [])                         # el último es el 28
        self.assertEqual(len(titles(monthly("FREQ=MONTHLY;BYMONTHDAY=7"), monthly("FREQ=MONTHLY;BYMONTHDAY=-25"))), 2)
        self.assertEqual(titles(monthly("FREQ=MONTHLY", start="20260107")), ["FREQ=MONTHLY"])
        self.assertEqual(titles(monthly("FREQ=MONTHLY;INTERVAL=2", start="20260107")), [])        # enero, marzo…
        self.assertEqual(titles(monthly("FREQ=YEARLY;BYMONTH=12;BYDAY=1MO")), ["FREQ=YEARLY;BYMONTH=12;BYDAY=1MO"])
        birthday = "UID:c\nDTSTART;VALUE=DATE:19901207\nRRULE:FREQ=YEARLY\nSUMMARY:Cumpleaños de mamá"
        self.assertEqual(on(birthday), [{"time": "", "title": "Cumpleaños de mamá"}])
        friday13 = monthly("FREQ=MONTHLY;BYDAY=FR;BYMONTHDAY=13")
        self.assertEqual(len(titles(friday13, day=date(2026, 11, 13))), 1)
        self.assertEqual(titles(friday13, day=date(2026, 12, 13)), [])                            # domingo 13

    def test_cancelado_sin_titulo_y_orden(self):
        self.assertEqual(titles(f"UID:k\nDTSTART;{TZ}:20261207T090000\nSUMMARY:Junta\nSTATUS:CANCELLED"), [])
        self.assertEqual(titles(f"UID:n\nDTSTART;{TZ}:20261207T090000"), [])
        many = [f"UID:{i}\nDTSTART;{TZ}:20261207T{10 + i:02d}0000\nSUMMARY:Cosa {i}" for i in range(10)]
        items = on(*many, "UID:d\nDTSTART;VALUE=DATE:20261207\nSUMMARY:Todo el día")
        self.assertEqual(len(items), briefing.MAX_EVENTS)
        self.assertEqual(items[0], {"time": "", "title": "Todo el día"})
        self.assertEqual([e["time"] for e in items[1:3]], ["10:00", "11:00"])

    def test_lineas_dobladas_y_lo_que_no_es_un_calendario(self):
        text = ("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:f\r\nDTSTART;TZID=America/Mexico_City:20261207T110000\r\n"
                "SUMMARY:Reunión muy lar\r\n ga con el equipo\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
        self.assertEqual(briefing.events_on(briefing.parse_ics(text, LOCAL), MONDAY, LOCAL)[0]["title"],
                         "Reunión muy larga con el equipo")
        with self.assertRaises(ValueError):
            briefing.parse_ics("<html>Inicia sesión</html>")
        # una fecha rota no tira el resto
        self.assertEqual(titles("UID:r\nDTSTART:2026XX07\nSUMMARY:Rota", f"UID:o\nDTSTART;{TZ}:20261207T090000\nSUMMARY:Bien"),
                         ["Bien"])

    def test_texto(self):
        self.assertEqual(briefing.calendar_text([]), "En su calendario no tiene nada para hoy.")
        self.assertEqual(briefing.calendar_text([{"time": "", "title": "Viaje"}, {"time": "09:30", "title": "Dentista"}]),
                         "En su calendario de hoy: todo el día, Viaje; 09:30, Dentista.")


class Enlace(unittest.TestCase):
    def test_que_enlaces_valen(self):
        self.assertEqual(briefing.calendar_url(" webcal://p01.icloud.com/cal.ics "), "https://p01.icloud.com/cal.ics")
        self.assertEqual(briefing.calendar_url("http://192.168.1.20/cal.ics"), "http://192.168.1.20/cal.ics")
        self.assertEqual(briefing.calendar_url("http://nas.local/cal.ics"), "http://nas.local/cal.ics")
        for bad in ("http://calendario.ejemplo.com/cal.ics", "ftp://ejemplo.com/cal.ics", "calendario", "", "https://"):
            with self.assertRaises(ValueError, msg=bad):
                briefing.calendar_url(bad)


FORECAST = {"current": {"temperature_2m": 18.4, "weather_code": 61},
            "daily": {"weather_code": [63], "temperature_2m_max": [24.2], "temperature_2m_min": [11.6],
                      "precipitation_probability_max": [70]}}
GEOCODE = {"results": [{"name": "Guadalajara", "admin1": "Jalisco", "country": "México", "latitude": 20.6767,
                        "longitude": -103.3475}]}
CITY = {"name": "Guadalajara", "label": "Guadalajara, Jalisco, México", "lat": 20.68, "lon": -103.35}


def fake_get(responses: dict, delays: dict | None = None, calls: list | None = None):
    async def get(url, params=None, **_kw):
        if calls is not None:
            calls.append(url)
        await asyncio.sleep((delays or {}).get(url, 0))
        value = responses[url]
        if isinstance(value, Exception):
            raise value
        return value if isinstance(value, bytes) else json.dumps(value).encode() if isinstance(value, dict) \
            else value.encode()
    return get


class ElTiempo(unittest.TestCase):
    def test_como_se_dice(self):
        self.assertEqual(briefing.weather_text(FORECAST, "Guadalajara"),
                         "El tiempo hoy en Guadalajara: con lluvia, 18 °C ahora, máxima de 24 y mínima de 12, "
                         "70 % de probabilidad de lluvia.")
        dry = {"current": {"temperature_2m": 25}, "daily": {"weather_code": [0], "precipitation_probability_max": [10]}}
        self.assertEqual(briefing.weather_text(dry, "Mérida"), "El tiempo hoy en Mérida: despejado, 25 °C ahora.")
        self.assertEqual(briefing.weather_text({}, "Mérida"), "")


class Notas(unittest.TestCase):
    def setUp(self):
        briefing._cache.clear()
        self.addCleanup(briefing._cache.clear)
        state.save(briefing={"city": CITY, "ics": ICS_URL})
        self.addCleanup(state.save, briefing={})
        today = date.today().strftime("%Y%m%d")
        self.ics = cal(f"UID:h\nDTSTART;VALUE=DATE:{today}\nSUMMARY:Entregar el informe")

    def test_trae_las_dos_y_las_guarda_un_rato(self):
        calls = []
        get = fake_get({briefing.FORECAST_URL: FORECAST, ICS_URL: self.ics}, calls=calls)
        with mock.patch.object(briefing, "_get", get):
            first = asyncio.run(briefing.notes())
            again = asyncio.run(briefing.notes())
        self.assertEqual(first[0][:31], "El tiempo hoy en Guadalajara: c")
        self.assertEqual(first[1], "En su calendario de hoy: todo el día, Entregar el informe.")
        self.assertEqual(again, first)
        self.assertEqual(len(calls), 2)                                     # la segunda vez, de lo guardado

    def test_no_espera_de_mas(self):
        get = fake_get({briefing.FORECAST_URL: FORECAST, ICS_URL: self.ics}, delays={ICS_URL: 5})
        with mock.patch.object(briefing, "_get", get), mock.patch.object(briefing, "WAIT_S", 0.3):
            started = time.monotonic()
            found = asyncio.run(briefing.notes())
        self.assertLess(time.monotonic() - started, 2)
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith("El tiempo hoy"))              # el tiempo llegó; el calendario, no

    def test_sin_internet_sale_igual_y_el_registro_no_lleva_el_enlace(self):
        broken = httpx.ConnectError("sin red")
        get = fake_get({briefing.FORECAST_URL: broken, ICS_URL: broken})
        with mock.patch.object(briefing, "_get", get), self.assertLogs("companion.briefing", "INFO") as logs:
            self.assertEqual(asyncio.run(briefing.notes()), [])
        self.assertNotIn("abc123", "\n".join(logs.output))

    def test_sin_nada_puesto_no_pide_nada(self):
        state.save(briefing={})
        with mock.patch.object(briefing, "_get", side_effect=AssertionError("no debía pedir nada")):
            self.assertEqual(asyncio.run(briefing.notes()), [])


class Ajustes(unittest.TestCase):
    def setUp(self):
        briefing._cache.clear()
        # otras pruebas (la Mochila) pueden haberlo dejado apagado
        self.addCleanup(state.save, briefing={}, morning_briefing=state.load().get("morning_briefing"))
        state.save(briefing={}, morning_briefing=True)
        self.pc = TestClient(server.app, base_url="http://127.0.0.1:8299", client=("127.0.0.1", 50000))
        self.get = fake_get({briefing.GEOCODE_URL: GEOCODE, ICS_URL: cal(f"UID:a\nDTSTART;{TZ}:20261207T093000\nSUMMARY:x")})

    def post(self, body):
        # set_engine: que /api/setup no cargue Whisper en la tarjeta por esto
        with mock.patch.object(briefing, "_get", self.get), \
                mock.patch.object(server.transcriber, "set_engine", return_value=False):
            return self.pc.post("/api/setup", json={"briefing": body}, headers=ORIGIN)

    def test_guarda_la_ciudad_y_el_calendario_sin_devolver_el_enlace(self):
        r = self.post({"city": "guadalajara", "ics": ICS_URL})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["briefing"], {"city": "Guadalajara, Jalisco, México", "has_calendar": True})
        self.assertNotIn("abc123", r.text)
        self.assertNotIn("abc123", self.pc.get("/api/config").text)
        saved = state.load()["briefing"]
        self.assertEqual(saved["ics"], ICS_URL)
        self.assertEqual(saved["city"], CITY)
        raw = state.STATE_FILE.read_text(encoding="utf-8")
        if sys.platform == "win32":                                     # cifrado con DPAPI (en Linux queda tal cual)
            self.assertNotIn("abc123", raw)
        self.assertIn("Resumen matutino: encendido · el tiempo: sí · calendario: sí", diagnostics._features())
        self.assertNotIn("Guadalajara", "\n".join(diagnostics._features()))
        # cambiar la ciudad no toca el calendario; quitarlo no toca la ciudad
        self.assertEqual(self.post({"remove_ics": True}).json()["briefing"],
                         {"city": "Guadalajara, Jalisco, México", "has_calendar": False})
        self.assertEqual(self.post({"city": ""}).json()["briefing"], {"city": "", "has_calendar": False})
        self.assertEqual(state.load().get("briefing"), {})

    def test_errores_en_ajustes(self):
        r = self.post({"ics": "http://calendario.ejemplo.com/cal.ics"})
        self.assertEqual(r.status_code, 422)
        self.assertIn("https://", r.json()["detail"])
        self.get = fake_get({briefing.GEOCODE_URL: {"results": []}, ICS_URL: "<html>Inicia sesión</html>"})
        self.assertIn("No encuentro", self.post({"city": "Ningunaparte"}).json()["detail"])
        r = self.post({"ics": ICS_URL})
        self.assertEqual(r.status_code, 422)
        self.assertIn("iCal", r.json()["detail"])
        self.assertNotIn("abc123", r.text)
        self.assertEqual(state.load().get("briefing"), {})


class Saludo(unittest.TestCase):
    def greet(self, briefed=False, notes=()):
        fake = types.SimpleNamespace(_briefed=briefed)
        fetch = mock.AsyncMock(return_value=list(notes))
        with mock.patch.object(briefing, "notes", fetch), mock.patch.object(store, "previous_ts", return_value=None), \
                mock.patch.object(session.profile, "morning_briefing", return_value=True):
            return asyncio.run(session.Session._build_greeting(fake)), fetch, fake

    def test_trae_el_tiempo_y_el_calendario(self):
        text, _, fake = self.greet(notes=["El tiempo hoy en Mérida: despejado.", "En su calendario de hoy: 09:30, Dentista."])
        self.assertIn("despejado", text)
        self.assertIn("09:30, Dentista", text)
        self.assertIn("tres frases", text)
        self.assertTrue(fake._briefed)

    def test_el_segundo_saludo_no_espera_a_nada(self):
        text, fetch, _ = self.greet(briefed=True)
        self.assertEqual(text, session.GREETING)
        fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
