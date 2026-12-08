"""Resumen de la mañana con el tiempo y tu calendario (5 dic 2026).

Antes el primer saludo del día solo traía los recordatorios y de qué se habló la última vez. Ahora puede traer
también el tiempo de hoy (Open-Meteo, gratis y sin cuenta) y lo que tienes hoy en tu calendario (su enlace privado en
formato iCal, de solo lectura). Los dos son opcionales y no hacen nada hasta que pones una ciudad o un enlace en
Ajustes › Personaje › Resumen matutino. Se piden al saludar tras ≥8 h sin hablar (session._build_greeting), con
`WAIT_S` como mucho entre los dos, y se guardan un rato (el tiempo 30 min, el calendario 15).

Privacidad: a Open-Meteo solo va la posición de la ciudad (redondeada a dos decimales, ~1 km) y, al elegirla, su
nombre. El enlace del calendario es una llave (quien lo tenga lee tu calendario): va cifrado en settings.json
(secret.KEYS), nunca vuelve a la interfaz ni al registro, no viaja en la mochila, y por http solo se admite dentro de
tu red. Los títulos de los eventos van al cerebro en el saludo, como los recordatorios, y no se escriben en el registro.

El lector de iCal es propio (sin dependencias): eventos sueltos, de todo el día o de varios días, horas en UTC, con
zona (TZID) o flotantes, y repeticiones (RRULE diaria, semanal, mensual o anual con INTERVAL, BYDAY, BYMONTHDAY,
BYMONTH, UNTIL y COUNT), con EXDATE y las ocurrencias cambiadas (RECURRENCE-ID). Solo hace falta saber qué hay HOY.
"""
import asyncio
import ipaddress
import json
import logging
import re
import time
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx

from . import state

log = logging.getLogger("companion.briefing")

WAIT_S = 3.5                     # lo que puede esperar el saludo por el tiempo y el calendario, juntos
WEATHER_TTL = 30 * 60
CALENDAR_TTL = 15 * 60
ICS_MAX_BYTES = 8 * 1024 * 1024
MAX_EVENTS = 8
COUNT_SCAN_DAYS = 3700           # COUNT: se cuentan las ocurrencias desde el principio, como mucho ~10 años
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

# Códigos WMO de Open-Meteo, dichos como se dirían.
WMO = {0: "despejado", 1: "casi despejado", 2: "con algunas nubes", 3: "nublado", 45: "con niebla", 48: "con niebla",
       51: "con llovizna", 53: "con llovizna", 55: "con llovizna intensa", 56: "con llovizna helada",
       57: "con llovizna helada", 61: "con lluvia débil", 63: "con lluvia", 65: "con lluvia fuerte",
       66: "con lluvia helada", 67: "con lluvia helada", 71: "con nieve débil", 73: "con nieve", 75: "con nieve fuerte",
       77: "con granizo menudo", 80: "con chubascos débiles", 81: "con chubascos", 82: "con chubascos fuertes",
       85: "con chubascos de nieve", 86: "con chubascos de nieve", 95: "con tormenta", 96: "con tormenta y granizo",
       99: "con tormenta y granizo"}
_DAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}
_cache: dict[str, tuple[float, str]] = {}


# ---------------------------------------------------------------- ajustes
def _cfg() -> dict:
    raw = state.load().get("briefing")
    return raw if isinstance(raw, dict) else {}


def config() -> dict:
    """Para la interfaz: la ciudad elegida y si hay calendario (nunca su enlace)."""
    c = _cfg()
    city = c.get("city") if isinstance(c.get("city"), dict) else {}
    return {"city": city.get("label", ""), "has_calendar": bool(c.get("ics"))}


def calendar_url(url: str) -> str:
    """El enlace tal como se va a pedir, o ValueError: https (o webcal, que es lo mismo), y http solo dentro de tu red
    (allí nadie lo lee por el camino)."""
    url = (url or "").strip()
    if url.lower().startswith("webcal://"):
        url = "https://" + url[len("webcal://"):]
    parts = urlsplit(url)
    if parts.scheme not in ("https", "http") or not parts.hostname:
        raise ValueError("El enlace del calendario tiene que empezar por https:// (o webcal://).")
    if parts.scheme == "http":
        host = parts.hostname
        try:
            ip = ipaddress.ip_address(host)
            inside = ip.is_private or ip.is_loopback
        except ValueError:
            inside = host == "localhost" or host.endswith(".local")
        if not inside:
            raise ValueError("Por http el enlace iría a la vista de cualquiera: usa el de https://.")
    return url


async def _get(url: str, params: dict | None = None, *, max_bytes: int = 1024 * 1024, timeout: float = 4.0) -> bytes:
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        async with client.stream("GET", url, params=params, headers={"User-Agent": "Companion"}) as r:
            r.raise_for_status()
            data = bytearray()
            async for chunk in r.aiter_bytes():
                data += chunk
                if len(data) > max_bytes:
                    raise ValueError("demasiado grande")
            return bytes(data)


async def geocode(name: str) -> dict:
    """La ciudad que más se parece a `name` en Open-Meteo: {name, label, lat, lon}, o ValueError."""
    name = (name or "").strip()[:80]
    try:
        data = json.loads(await _get(GEOCODE_URL, {"name": name, "count": 1, "language": "es", "format": "json"}))
    except (httpx.HTTPError, ValueError) as e:
        raise ValueError("No pude buscar la ciudad ahora (¿hay internet?).") from e
    results = data.get("results") if isinstance(data, dict) else None
    if not results:
        raise ValueError(f"No encuentro «{name}». Prueba con el nombre de la ciudad y el país.")
    r = results[0]
    try:
        lat, lon = round(float(r["latitude"]), 2), round(float(r["longitude"]), 2)
    except (KeyError, TypeError, ValueError) as e:
        raise ValueError(f"No encuentro «{name}». Prueba con el nombre de la ciudad y el país.") from e
    label = ", ".join(dict.fromkeys(str(p) for p in (r.get("name"), r.get("admin1"), r.get("country")) if p))
    return {"name": str(r.get("name") or name)[:80], "label": label[:120], "lat": lat, "lon": lon}


async def changes_from(body: dict) -> dict:
    """Lo que guarda /api/setup con `briefing: {city, ics, remove_ics}`; lo que no viene se queda como estaba. La ciudad
    se busca al guardarla y el calendario se prueba antes de guardarlo: así el error sale en Ajustes y no al saludar."""
    current = dict(_cfg())
    if "city" in body:
        name = str(body.get("city") or "").strip()
        current["city"] = await geocode(name) if name else None
    if body.get("remove_ics"):
        current["ics"] = ""
    elif body.get("ics"):
        url = calendar_url(str(body["ics"]))
        try:
            parse_ics((await _get(url, max_bytes=ICS_MAX_BYTES, timeout=8.0)).decode("utf-8", "replace"))
        except (httpx.HTTPError, ValueError) as e:
            raise ValueError("No pude leer ese calendario: comprueba que es el enlace privado en formato iCal.") from e
        current["ics"] = url
    _cache.clear()
    return {k: v for k, v in current.items() if v}


# ---------------------------------------------------------------- el tiempo
def weather_text(data: dict, place: str) -> str:
    cur = data.get("current") or {}
    day = data.get("daily") or {}

    def first(key):
        values = day.get(key) or [None]
        return values[0]

    code = first("weather_code")
    sky = WMO.get(code if code is not None else cur.get("weather_code"), "")
    parts = [sky] if sky else []
    if cur.get("temperature_2m") is not None:
        parts.append(f"{round(cur['temperature_2m'])} °C ahora")
    high, low = first("temperature_2m_max"), first("temperature_2m_min")
    if high is not None and low is not None:
        parts.append(f"máxima de {round(high)} y mínima de {round(low)}")
    rain = first("precipitation_probability_max")
    if rain is not None and rain >= 30:
        parts.append(f"{round(rain)} % de probabilidad de lluvia")
    return f"El tiempo hoy en {place}: {', '.join(parts)}." if parts else ""


async def _weather() -> str:
    city = _cfg().get("city")
    if not isinstance(city, dict):
        return ""
    params = {"latitude": city["lat"], "longitude": city["lon"], "timezone": "auto", "forecast_days": 1,
              "current": "temperature_2m,weather_code",
              "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"}
    return weather_text(json.loads(await _get(FORECAST_URL, params)), city.get("name") or city.get("label", ""))


# ---------------------------------------------------------------- iCal
def _unescape(v: str) -> str:
    return re.sub(r"\\([\\;,nN])", lambda m: "\n" if m.group(1) in "nN" else m.group(1), v)


def _prop(line: str) -> tuple[str, dict, str]:
    """«NOMBRE;PARAM=X:valor» → (NOMBRE, {PARAM: X}, valor)."""
    head, _, value = line.partition(":")
    name, *params = head.split(";")
    return name.upper(), {k.upper(): v.strip('"') for k, _, v in (p.partition("=") for p in params)}, value


def _when(value: str, params: dict, local) -> tuple[date | datetime, bool]:
    """(datetime con zona o date, ¿es de todo el día?)."""
    value = value.strip()
    if params.get("VALUE", "").upper() == "DATE" or re.fullmatch(r"\d{8}", value):
        return datetime.strptime(value[:8], "%Y%m%d").date(), True
    dt = datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
    if value.endswith("Z"):
        return dt.replace(tzinfo=timezone.utc), False
    tzid = params.get("TZID")
    if tzid:
        try:
            return dt.replace(tzinfo=ZoneInfo(tzid)), False
        except (KeyError, ValueError):
            pass                                          # zonas con nombre de Windows («Romance Standard Time»)
    return dt.replace(tzinfo=local), False


def _local_date(when, local) -> date:
    return when.astimezone(local).date() if isinstance(when, datetime) else when


def parse_ics(text: str, local=None) -> list[dict]:
    """Los VEVENT de un calendario: {uid, title, start, all_day, end, rrule, exdates, rid, cancelled}."""
    local = local or datetime.now().astimezone().tzinfo
    if "BEGIN:VCALENDAR" not in text[:2000].upper():
        raise ValueError("no es un calendario iCal")
    lines = re.sub(r"\r?\n[ \t]", "", text).splitlines()    # las líneas largas siguen con un espacio delante
    events, ev, inner = [], None, 0
    for line in lines:
        upper = line.strip().upper()
        if upper == "BEGIN:VEVENT":
            ev, inner = {"uid": "", "title": "", "start": None, "all_day": False, "end": None, "rrule": None,
                         "exdates": set(), "rid": None, "cancelled": False}, 0
        elif ev is None:
            continue
        elif upper == "END:VEVENT":
            if ev["start"] is not None:
                events.append(ev)
            ev = None
        elif upper.startswith("BEGIN:"):
            inner += 1                                    # un VALARM dentro del evento: su SUMMARY no es el título
        elif upper.startswith("END:"):
            inner = max(0, inner - 1)
        elif not inner and ":" in line:
            name, params, value = _prop(line)
            try:
                if name == "UID":
                    ev["uid"] = value.strip()
                elif name == "SUMMARY":
                    ev["title"] = " ".join(_unescape(value).split())[:120]
                elif name == "DTSTART":
                    ev["start"], ev["all_day"] = _when(value, params, local)
                elif name == "DTEND":
                    ev["end"] = _when(value, params, local)[0]
                elif name == "RRULE":
                    ev["rrule"] = {k.strip().upper(): v.strip().upper()
                                   for k, _, v in (p.partition("=") for p in value.split(";")) if k.strip()}
                elif name == "EXDATE":
                    for v in value.split(","):
                        ev["exdates"].add(_local_date(_when(v, params, local)[0], local))
                elif name == "RECURRENCE-ID":
                    ev["rid"] = _local_date(_when(value, params, local)[0], local)
                elif name == "STATUS":
                    ev["cancelled"] = value.strip().upper() == "CANCELLED"
            except ValueError:
                continue                                  # una línea rara no tira el calendario entero
    return events


def _last_day(day: date) -> int:
    return (date(day.year + day.month // 12, day.month % 12 + 1, 1) - timedelta(days=1)).day


def _ints(text: str) -> set[int]:
    return {int(x) for x in text.split(",") if re.fullmatch(r"[+-]?\d+", x.strip())}


def _matches(rule: dict, d0: date, day: date) -> bool:
    """¿La regla, empezando el día `d0`, cae el día `day` (sin mirar UNTIL ni COUNT)?"""
    freq = rule.get("FREQ", "")
    try:
        interval = max(1, int(rule.get("INTERVAL") or 1))
    except ValueError:
        interval = 1
    byday = [b.strip() for b in rule.get("BYDAY", "").split(",") if b.strip()]
    weekdays = {_DAYS[b[-2:]] for b in byday if b[-2:] in _DAYS}
    months, monthdays = _ints(rule.get("BYMONTH", "")), _ints(rule.get("BYMONTHDAY", ""))
    if months and day.month not in months:
        return False

    def in_month(default_day: int) -> bool:
        """BYMONTHDAY y BYDAY dentro del mes (los dos a la vez se cruzan: «viernes 13»)."""
        if not monthdays and not byday:
            return day.day == default_day
        last = _last_day(day)
        if monthdays and day.day not in monthdays and day.day - last - 1 not in monthdays:
            return False
        if byday:
            first_n, last_n = (day.day - 1) // 7 + 1, -((last - day.day) // 7 + 1)
            for b in byday:
                m = re.fullmatch(r"([+-]?\d*)([A-Z]{2})", b)
                if not m or _DAYS.get(m.group(2)) != day.weekday():
                    continue
                n = int(m.group(1)) if m.group(1).lstrip("+-") else 0
                if n in (0, first_n, last_n):
                    return True
            return False
        return True

    if freq == "DAILY":
        return (day - d0).days % interval == 0 and (not weekdays or day.weekday() in weekdays) \
            and (not monthdays or in_month(d0.day))
    if freq == "WEEKLY":
        weeks = ((day - timedelta(days=day.weekday())) - (d0 - timedelta(days=d0.weekday()))).days // 7
        return weeks % interval == 0 and day.weekday() in (weekdays or {d0.weekday()})
    if freq == "MONTHLY":
        return ((day.year - d0.year) * 12 + day.month - d0.month) % interval == 0 and in_month(d0.day)
    if freq == "YEARLY":
        if (day.year - d0.year) % interval or (not months and day.month != d0.month):
            return False
        return in_month(d0.day)
    return False


def _shift(ev: dict, local) -> timedelta:
    """Días entre la fecha del evento en su propia zona y en la tuya (las 03:00 en UTC son la víspera en México): las
    repeticiones se cuentan en su zona, como dice el estándar («los lunes» son sus lunes)."""
    start = ev["start"]
    return start.date() - start.astimezone(local).date() if isinstance(start, datetime) else timedelta(0)


def occurs(ev: dict, day: date, local) -> bool:
    """¿El evento (o una de sus repeticiones) está el día `day`?"""
    d0 = _local_date(ev["start"], local)
    if day < d0 or ev["cancelled"]:
        return False
    rule = ev["rrule"]
    if not rule:
        end = ev["end"]
        if ev["all_day"]:
            last = (end - timedelta(days=1)) if isinstance(end, date) and not isinstance(end, datetime) else d0
            return d0 <= day <= max(last, d0)             # en los de todo el día, el día del final no cuenta
        # uno que acaba justo a medianoche no sigue al día siguiente
        last = _local_date(end - timedelta(seconds=1), local) if isinstance(end, datetime) else d0
        return d0 <= day <= max(last, d0)
    if day in ev["exdates"]:
        return False
    until = rule.get("UNTIL")
    if until:
        try:
            if day > _local_date(_when(until, {}, local)[0], local):
                return False
        except ValueError:
            pass
    shift = _shift(ev, local)
    own_d0, own_day = d0 + shift, day + shift
    if not _matches(rule, own_d0, own_day):
        return False
    count = rule.get("COUNT", "")
    if count.isdigit():
        span = (own_day - own_d0).days
        if span > COUNT_SCAN_DAYS:
            return False                                  # una serie con número de veces de hace >10 años ya acabó
        return sum(1 for i in range(span + 1) if _matches(rule, own_d0, own_d0 + timedelta(days=i))) <= int(count)
    return True


def events_on(events: list[dict], day: date, local=None) -> list[dict]:
    """Lo que hay `day`, en orden: [{time: "09:30", "hasta las 11:00" o "", title}], con las ocurrencias cambiadas en
    vez de las de siempre."""
    local = local or datetime.now().astimezone().tzinfo
    moved = {(e["uid"], e["rid"]) for e in events if e["rid"] is not None}
    out = []
    for ev in events:
        if not ev["title"]:
            continue
        if ev["rid"] is None and ev["rrule"] and (ev["uid"], day) in moved:
            continue                                      # esa vez se cambió: cuenta su versión cambiada
        if not occurs(ev, day, local):
            continue
        if ev["all_day"]:
            out.append({"time": "", "title": ev["title"], "sort": ""})
            continue
        start = ev["start"]
        if ev["rrule"]:
            start = datetime.combine(day + _shift(ev, local), start.timetz())
        start = start.astimezone(local)
        if start.date() < day:                            # empezó antes y sigue hoy
            end = ev["end"].astimezone(local) if isinstance(ev["end"], datetime) else None
            label = f"hasta las {end:%H:%M}" if end and end.date() == day else ""
            out.append({"time": label, "title": ev["title"], "sort": ""})
        else:
            out.append({"time": f"{start:%H:%M}", "title": ev["title"], "sort": f"{start:%H:%M}"})
    out.sort(key=lambda e: e["sort"])
    return [{"time": e["time"], "title": e["title"]} for e in out[:MAX_EVENTS]]


def calendar_text(items: list[dict]) -> str:
    if not items:
        return "En su calendario no tiene nada para hoy."
    return "En su calendario de hoy: " + "; ".join(f"{e['time'] or 'todo el día'}, {e['title']}" for e in items) + "."


async def _calendar() -> str:
    url = _cfg().get("ics")
    if not url:
        return ""
    text = (await _get(url, max_bytes=ICS_MAX_BYTES, timeout=WAIT_S)).decode("utf-8", "replace")
    return calendar_text(events_on(parse_ics(text), date.today()))


# ---------------------------------------------------------------- para el saludo
async def _cached(key: str, ttl: float, fn) -> str:
    key = f"{key}:{date.today()}"                         # lo de «hoy» no sirve pasada la medianoche
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    try:
        value = await fn()
    except Exception as e:  # noqa: BLE001 — sin internet o un calendario roto: el saludo sale igual, sin eso
        log.info("Resumen de la mañana: sin %s (%s)", "tiempo" if key.startswith("weather") else "calendario",
                 type(e).__name__)
        return ""
    _cache[key] = (time.time(), value)
    return value


async def notes() -> list[str]:
    """Las frases del tiempo y del calendario para el saludo, las que lleguen en WAIT_S ([] si no hay nada puesto)."""
    c = _cfg()
    jobs = []
    if isinstance(c.get("city"), dict):
        jobs.append(asyncio.ensure_future(_cached("weather", WEATHER_TTL, _weather)))
    if c.get("ics"):
        jobs.append(asyncio.ensure_future(_cached("calendar", CALENDAR_TTL, _calendar)))
    if not jobs:
        return []
    done, pending = await asyncio.wait(jobs, timeout=WAIT_S)
    for job in pending:
        job.cancel()
    if pending:
        log.info("Resumen de la mañana: el tiempo o el calendario tardaron demasiado")
    return [job.result() for job in jobs if job in done and not job.cancelled() and job.result()]
