"""Reaccionar a tus partidas con los datos oficiales del juego (4 dic 2026).

- CS2 y Dota 2: la «Game State Integration» de Valve. Un archivo `gamestate_integration_companion.cfg` en la carpeta
  `cfg` del juego hace que el propio juego mande su estado por HTTP a `127.0.0.1:<puerto>/api/gamestate/<juego>`, con
  un token que solo está en ese archivo. No lee la memoria del juego ni lo modifica: es la vía que da Valve para esto
  (sin riesgo de VAC). Dota 2 necesita además `-gamestateintegration` en sus opciones de lanzamiento de Steam.
- League of Legends: la API local oficial de la partida («Live Client Data», https://127.0.0.1:2999), que solo existe
  mientras juegas; se le pregunta cada 2 s (cada 10 s fuera de partida). Su certificado lo firma Riot y no una
  autoridad pública: se acepta solo porque la dirección es la propia PC.

De lo que llega salen sucesos con un peso: 3 importante (ganar o perder la partida, triple o más, una racha larga),
2 normal (empieza la partida, rachas de rondas, MVP) y 1 menor (una baja, una muerte: no se comentan solas). La sesión
decide si lo comenta (`Session.game_event`): una frase, nunca mientras alguien habla y nunca con acciones.
A la conversación solo pasan datos del propio usuario (su equipo, su héroe o campeón, el mapa y números), nunca
nombres de otros jugadores: los escribe cualquiera y podrían llevar texto para engañar al modelo.
"""
import asyncio
import hmac
import logging
import os
import re
import secrets
import time
from dataclasses import dataclass
from pathlib import Path

from . import state

log = logging.getLogger("companion.gamestate")

GAMES = {
    "cs2": {"name": "Counter-Strike 2",
            "cfg": ("steamapps", "common", "Counter-Strike Global Offensive", "game", "csgo", "cfg")},
    "dota2": {"name": "Dota 2",
              "cfg": ("steamapps", "common", "dota 2 beta", "game", "dota", "cfg", "gamestate_integration")},
    "lol": {"name": "League of Legends"},
}
GSI_GAMES = ("cs2", "dota2")
CFG_NAME = "gamestate_integration_companion.cfg"
CFG_DATA = {"cs2": ("provider", "map", "round", "player_id", "player_state", "player_match_stats"),
            "dota2": ("provider", "map", "player", "hero")}
LEVELS = {"importante": 3, "normal": 2}
MAX_BODY = 512_000                     # lo que manda un juego cabe de sobra (unos 5-20 KB)
LOL_URL = "https://127.0.0.1:2999/liveclientdata/allgamedata"


@dataclass
class Event:
    game: str
    kind: str
    text: str            # para el prompt, detrás del nombre del usuario: «acaba de ganar la ronda (van 7-5)»
    weight: int


# ---------------------------------------------------------------- ajustes
def config() -> dict:
    raw = state.load().get("games") or {}
    return {**{g: bool(raw.get(g)) for g in GAMES},
            "level": raw.get("level") if raw.get("level") in LEVELS else "normal",
            "token": str(raw.get("token") or "")}


def _save(**changes):
    state.save(games={**(state.load().get("games") or {}), **changes})


def token() -> str:
    """El token que el juego manda con cada mensaje (está solo en el .cfg y en settings.json)."""
    tok = config()["token"]
    if len(tok) < 32:
        tok = secrets.token_urlsafe(32)
        _save(token=tok)
    return tok


def set_level(level: str):
    if level not in LEVELS:
        raise ValueError("Nivel desconocido.")
    _save(level=level)


# ---------------------------------------------------------------- Steam y el archivo .cfg
_libs: tuple[float, list[Path]] = (0.0, [])


def steam_roots() -> list[Path]:
    roots: list[Path] = []
    if os.name == "nt":
        try:
            import winreg
            for hive, key, value in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                                     (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
                                     (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath")):
                try:
                    with winreg.OpenKey(hive, key) as k:
                        roots.append(Path(winreg.QueryValueEx(k, value)[0]))
                except OSError:
                    pass
        except ImportError:
            pass
        roots.append(Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Steam")
    else:
        home = Path.home()
        roots += [home / "Library" / "Application Support" / "Steam", home / ".steam" / "steam",
                  home / ".local" / "share" / "Steam"]
    out: list[Path] = []
    for root in roots:
        if root.is_dir() and root.resolve() not in out:
            out.append(root.resolve())
    return out


def library_paths(vdf_text: str) -> list[Path]:
    """Las bibliotecas de Steam que lista libraryfolders.vdf («"path" "D:\\\\SteamLibrary"»)."""
    return [Path(m.replace("\\\\", "\\")) for m in re.findall(r'"path"\s+"([^"]+)"', vdf_text)]


def steam_libraries() -> list[Path]:
    global _libs
    if time.monotonic() - _libs[0] < 30:
        return _libs[1]
    found: list[Path] = []
    for root in steam_roots():
        extra = []
        try:
            extra = library_paths((root / "steamapps" / "libraryfolders.vdf").read_text(encoding="utf-8", errors="replace"))
        except OSError:
            pass
        for lib in (root, *extra):
            if lib.is_dir() and lib not in found:
                found.append(lib)
    _libs = (time.monotonic(), found)
    return found


def cfg_folder(game: str) -> Path | None:
    """Dónde va el .cfg del juego, si está instalado. En Dota 2 la última carpeta se crea al conectar."""
    parts = GAMES[game].get("cfg")
    if not parts:
        return None
    must_exist = parts[:-1] if game == "dota2" else parts
    for lib in steam_libraries():
        if lib.joinpath(*must_exist).is_dir():
            return lib.joinpath(*parts)
    return None


def cfg_text(game: str, port: int, tok: str) -> str:
    rows = ["// Lo escribió Companion para comentar tus partidas. Bórralo (o apágalo en sus Ajustes) y no recibe nada.",
            f'"Companion {GAMES[game]["name"]}"', "{",
            f'  "uri" "http://127.0.0.1:{port}/api/gamestate/{game}"',
            '  "timeout" "5.0"', '  "buffer" "0.5"', '  "throttle" "0.5"', '  "heartbeat" "30.0"',
            '  "auth"', "  {", f'    "token" "{tok}"', "  }",
            '  "data"', "  {", *[f'    "{k}" "1"' for k in CFG_DATA[game]], "  }", "}", ""]
    return "\n".join(rows)


def cfg_current(game: str, port: int) -> bool:
    folder = cfg_folder(game)
    try:
        return folder is not None and (folder / CFG_NAME).read_text(encoding="utf-8") == cfg_text(game, port, token())
    except OSError:
        return False


def connect(game: str, port: int) -> Path:
    folder = cfg_folder(game)
    if folder is None:
        raise FileNotFoundError(f"No encontré {GAMES[game]['name']} en tus bibliotecas de Steam.")
    folder.mkdir(exist_ok=True)
    path = folder / CFG_NAME
    path.write_text(cfg_text(game, port, token()), encoding="utf-8")
    return path


def disconnect(game: str):
    folder = cfg_folder(game)
    if folder is not None:
        (folder / CFG_NAME).unlink(missing_ok=True)


def enable(game: str, on: bool, port: int):
    """Encender un juego escribe su .cfg (CS2, Dota 2) o empieza a preguntar a la partida (LoL); apagarlo lo quita."""
    if game not in GAMES:
        raise ValueError("Juego desconocido.")
    if game in GSI_GAMES:
        connect(game, port) if on else disconnect(game)
    _save(**{game: bool(on)})
    _last.pop(game, None)


def refresh_cfgs(port: int):
    """Al arrancar: si cambió el puerto o el token, los .cfg de los juegos encendidos se reescriben."""
    c = config()
    for game in GSI_GAMES:
        if c[game] and cfg_folder(game) is not None and not cfg_current(game, port):
            try:
                connect(game, port)
            except OSError as e:
                log.warning("No pude actualizar el archivo de %s (%s)", GAMES[game]["name"], type(e).__name__)


# ---------------------------------------------------------------- lo que manda el juego
_last: dict[str, dict] = {}          # el último estado de cada juego (para ver qué cambió)
_seen: dict[str, float] = {}         # cuándo llegó lo último de cada juego (para Ajustes)
_cs2: dict = {"team": None, "streak": 0}


def _clean(text, limit: int = 24) -> str:
    """Un nombre de mapa, héroe o campeón para el prompt: letras, números y poco más, y corto."""
    return re.sub(r"[^\w .'-]+", "", str(text or ""))[:limit].strip()


def _num(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def ingest(game: str, data: dict) -> list[Event]:
    """Un mensaje de CS2 o Dota 2. Sin el token correcto: PermissionError (nadie más puede inventar sucesos)."""
    c = config()
    tok = str((data.get("auth") or {}).get("token") or "") if isinstance(data, dict) else ""
    if not c["token"] or not hmac.compare_digest(tok.encode(), c["token"].encode()):
        raise PermissionError("token")
    _seen[game] = time.time()
    if not c[game]:
        return []
    prev, _last[game] = _last.get(game), data
    if prev is None:
        return []                                # el primero solo enseña cómo está la partida
    return cs2_events(prev, data) if game == "cs2" else dota_events(prev, data)


def cs2_events(prev: dict, cur: dict) -> list[Event]:
    out: list[Event] = []
    me = str((cur.get("provider") or {}).get("steamid") or "")
    p, pp = cur.get("player") or {}, prev.get("player") or {}
    mine = bool(me) and str(p.get("steamid") or "") == me                # si es otro, está mirando a un compañero
    was_mine = bool(me) and str(pp.get("steamid") or "") == me
    if mine and p.get("team") in ("CT", "T"):
        _cs2["team"] = p["team"]
    team = _cs2["team"]
    m, pm = cur.get("map") or {}, prev.get("map") or {}
    r, pr = cur.get("round") or {}, prev.get("round") or {}
    place = _clean(m.get("name"))
    if pm.get("phase") == "warmup" and m.get("phase") == "live":
        _cs2["streak"] = 0
        out.append(Event("cs2", "empieza", f"empieza una partida{f' en {place}' if place else ''}", 2))
    ours = _num((m.get("team_ct" if team == "CT" else "team_t") or {}).get("score")) if team else 0
    theirs = _num((m.get("team_t" if team == "CT" else "team_ct") or {}).get("score")) if team else 0
    if r.get("phase") == "over" and pr.get("phase") != "over" and team and r.get("win_team") in ("CT", "T"):
        won = r["win_team"] == team
        s = _cs2["streak"]
        _cs2["streak"] = (s + 1 if s >= 0 else 1) if won else (s - 1 if s <= 0 else -1)
        n = abs(_cs2["streak"])
        if won and ours == 12 and theirs < 12 and m.get("phase") != "gameover":
            out.append(Event("cs2", "punto", f"gana la ronda y queda a una de ganar la partida (van {ours}-{theirs})", 2))
        elif n in (3, 5, 8):
            what = "ganadas" if won else "perdidas"
            out.append(Event("cs2", "racha", f"lleva {n} rondas {what} seguidas (van {ours}-{theirs})", 2))
        else:
            out.append(Event("cs2", "ronda", f"acaba de {'ganar' if won else 'perder'} la ronda (van {ours}-{theirs})", 1))
    if mine and was_mine:
        st, pst = p.get("state") or {}, pp.get("state") or {}
        k, pk = _num(st.get("round_kills")), _num(pst.get("round_kills"))
        for n, what in ((5, "¡un ace!: los cinco rivales en una sola ronda"), (4, "cuatro bajas en una sola ronda"),
                        (3, "un triple: tres bajas en esta ronda")):
            if pk < n <= k:
                out.append(Event("cs2", "multi", f"acaba de hacer {what}", 3))
                break
        ms, pms = p.get("match_stats") or {}, pp.get("match_stats") or {}
        if _num(ms.get("mvps")) > _num(pms.get("mvps")):
            out.append(Event("cs2", "mvp", "fue el MVP de la ronda", 2))
        if _num(pst.get("health")) > 0 and _num(st.get("health")) == 0 and r.get("phase") == "live":
            out.append(Event("cs2", "muere", "acaba de morir en la ronda", 1))
    if m.get("phase") == "gameover" and pm.get("phase") != "gameover" and team:
        result = "ganar" if ours > theirs else "perder" if ours < theirs else "empatar"
        out.append(Event("cs2", "final", f"acaba de {result} la partida {ours}-{theirs}", 3))
    return out


_DOTA_PLAYING = "DOTA_GAMERULES_STATE_GAME_IN_PROGRESS"


def dota_events(prev: dict, cur: dict) -> list[Event]:
    out: list[Event] = []
    m, pm = cur.get("map") or {}, prev.get("map") or {}
    p, pp = cur.get("player") or {}, prev.get("player") or {}
    h, ph = cur.get("hero") or {}, prev.get("hero") or {}
    if "kills" not in p:                         # espectador o fuera de partida: no hay jugador propio
        return out
    hero = _clean(re.sub(r"^npc_dota_hero_", "", str(h.get("name") or "")).replace("_", " "))
    team = p.get("team_name")
    if m.get("game_state") == _DOTA_PLAYING and pm.get("game_state") not in (None, _DOTA_PLAYING):
        out.append(Event("dota2", "empieza", f"empieza la partida{f' con {hero}' if hero else ''}", 2))
    streak, pstreak = _num(p.get("kill_streak")), _num(pp.get("kill_streak"))
    for n, weight in ((10, 3), (5, 3), (3, 2)):
        if pstreak < n <= streak:
            out.append(Event("dota2", "racha", f"lleva una racha de {n} bajas sin morir", weight))
            break
    if ph.get("alive") is True and h.get("alive") is False:
        if pstreak >= 3:
            out.append(Event("dota2", "corta", f"acaba de morir y le cortan una racha de {pstreak} bajas", 2))
        else:
            out.append(Event("dota2", "muere", "acaba de morir", 1))
    win = m.get("win_team")
    if win in ("radiant", "dire") and pm.get("win_team") not in ("radiant", "dire") and team in ("radiant", "dire"):
        out.append(Event("dota2", "final", f"acaba de {'ganar' if win == team else 'perder'} la partida", 3))
    return out


class Lol:
    """Lee la partida de League of Legends. `feed` (sin red) saca los sucesos nuevos de una lectura."""

    def __init__(self):
        self.seen: set = set()
        self.time: float | None = None
        self.task: asyncio.Task | None = None
        self.last_ok = 0.0

    def reset(self):
        self.seen.clear()
        self.time = None

    def feed(self, data: dict) -> list[Event]:
        evs = (data.get("events") or {}).get("Events") or []
        gt = float((data.get("gameData") or {}).get("gameTime") or 0)
        if self.time is not None and gt + 5 < self.time:          # empezó otra partida
            self.reset()
        first, self.time = self.time is None, gt
        ap = data.get("activePlayer") or {}
        mine = _names(ap)
        players = [p for p in data.get("allPlayers") or [] if isinstance(p, dict)]
        me = next((p for p in players if _names(p) & mine), None)
        team = me.get("team") if me else None
        champ = _clean(me.get("championName")) if me else ""
        team_of = {n: p.get("team") for p in players for n in _names(p)}
        out: list[Event] = []
        for e in evs:
            if not isinstance(e, dict) or e.get("EventID") in self.seen:
                continue
            self.seen.add(e.get("EventID"))
            if first and not (e.get("EventName") == "GameStart" and gt < 60):
                continue                                           # al llegar a mitad de partida, lo pasado no
            out += _lol_event(e, mine, team, champ, team_of)
        return out

    async def run(self, on_events):
        import httpx
        async with httpx.AsyncClient(verify=False, timeout=2.5) as client:      # solo 127.0.0.1 (ver arriba)
            while True:
                data = None
                try:
                    r = await client.get(LOL_URL)
                    data = r.json() if r.status_code == 200 else None
                except (httpx.HTTPError, ValueError):
                    data = None
                if isinstance(data, dict) and data.get("activePlayer"):
                    self.last_ok = time.time()
                    _seen["lol"] = self.last_ok
                    events = self.feed(data)
                    if events:
                        try:
                            await on_events(events)
                        except Exception:  # noqa: BLE001  (un fallo al comentar no para la lectura)
                            log.exception("No pude pasar los sucesos de la partida")
                else:
                    self.reset()
                await asyncio.sleep(2 if data else 10)


def _names(player: dict) -> set[str]:
    rid = str(player.get("riotId") or "")
    return {n for n in (player.get("summonerName"), player.get("riotIdGameName"), rid, rid.split("#")[0]) if n}


def _lol_event(e: dict, mine: set, team, champ: str, team_of: dict) -> list[Event]:
    name = e.get("EventName")
    if name == "GameStart":
        return [Event("lol", "empieza", f"empieza la partida{f' con {champ}' if champ else ''}", 2)]
    if name == "GameEnd":
        res = str(e.get("Result") or "")
        if res in ("Win", "Lose"):
            return [Event("lol", "final", f"acaba de {'ganar' if res == 'Win' else 'perder'} la partida", 3)]
    if name == "FirstBlood" and e.get("Recipient") in mine:
        return [Event("lol", "primera", "acaba de conseguir la primera sangre de la partida", 2)]
    if name == "Multikill" and e.get("KillerName") in mine:
        n = _num(e.get("KillStreak"))
        what = {2: "una doble", 3: "una triple", 4: "una cuádruple", 5: "¡una pentakill!"}.get(min(n, 5))
        if what:
            return [Event("lol", "multi", f"acaba de hacer {what}", 3 if n >= 3 else 1)]
    if name == "ChampionKill":
        if e.get("KillerName") in mine:
            return [Event("lol", "baja", "acaba de eliminar a un rival", 1)]
        if e.get("VictimName") in mine:
            return [Event("lol", "muere", "acaba de morir", 1)]
    if name == "Ace" and team and e.get("AcingTeam") == team:
        return [Event("lol", "ace", "su equipo acaba de eliminar a los cinco rivales", 2)]
    if name in ("BaronKill", "DragonKill", "HeraldKill") and team:
        killer = e.get("KillerName")
        what = {"BaronKill": "al Barón", "DragonKill": "un dragón", "HeraldKill": "al Heraldo"}[name]
        if killer in mine and str(e.get("Stolen")).lower() == "true":
            return [Event("lol", "robo", f"acaba de robar {what}", 3)]
        if team_of.get(killer) == team and name == "BaronKill":
            return [Event("lol", "baron", "su equipo acaba de matar al Barón", 2)]
    return []


lol = Lol()


# ---------------------------------------------------------------- qué se comenta
def pick(events: list[Event], level: str) -> Event | None:
    """El suceso que merece un comentario (con lo que pasó a la vez), o None si nada llega al nivel elegido."""
    need = LEVELS.get(level, 2)
    good = [e for e in events if e.weight >= need]
    if not good:
        return None
    top = max(good, key=lambda e: e.weight)
    rest = [e.text for e in good if e is not top and e.kind != top.kind][:2]       # lo que pasó a la vez
    return Event(top.game, top.kind, " y ".join([top.text, *rest]), top.weight)


_listener = None


def set_listener(fn):
    """Quién recibe los sucesos (el servidor los reparte a las sesiones abiertas en esta PC)."""
    global _listener
    _listener = fn


async def dispatch(events: list[Event]):
    if events and _listener is not None:
        await _listener(events)


def sync():
    """La lectura de LoL sigue a su interruptor."""
    on = config()["lol"]
    running = lol.task is not None and not lol.task.done()
    if on and not running:
        lol.reset()
        lol.task = asyncio.create_task(lol.run(dispatch))
    elif not on and running:
        lol.task.cancel()
        lol.task = None


async def stop():
    task, lol.task = lol.task, None
    if task is not None:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


def status(port: int) -> dict:
    """Para Ajustes: cada juego, si está encendido, si se encontró, si su archivo está al día y si llega algo."""
    c = config()
    now = time.time()
    rows = []
    for gid, g in GAMES.items():
        seen = _seen.get(gid)
        row = {"id": gid, "name": g["name"], "enabled": c[gid], "receiving": bool(seen and now - seen < 75)}
        if gid in GSI_GAMES:
            folder = cfg_folder(gid)
            row.update(found=folder is not None, connected=bool(folder and cfg_current(gid, port)))
        else:
            row.update(found=True, connected=c[gid])
        rows.append(row)
    return {"level": c["level"], "games": rows}
