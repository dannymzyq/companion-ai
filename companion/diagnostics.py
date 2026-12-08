"""«Copiar informe» (Ajustes › Estado, 5 dic 2026): un texto para pegar al pedir ayuda, sin nada tuyo.

Lleva la versión, el sistema, la tarjeta gráfica, el modo y cada pieza (nombre y estado, nunca claves), qué funciones
están encendidas, cuántos recuerdos y mensajes hay (no cuáles) y los últimos avisos y errores del registro. No lleva
claves, recuerdos, conversación, tu nombre ni direcciones IP: todo texto que no escribe este módulo (el registro, los
errores de cada pieza) pasa por `scrub`, que tapa las claves guardadas, enlaces con token, cosas con forma de clave,
correos, la carpeta de usuario de las rutas y direcciones IP y MAC. Del registro solo entran las líneas de aviso y de
error (los tracebacks no: su última línea puede llevar datos), y con LOG_TEXT=1, que guarda lo que se dice, ninguna.
"""
import ipaddress
import platform
import re
import subprocess
import sys
import time
from pathlib import Path

from .config import settings

LOG_LINES = 25                   # avisos y errores del registro que entran, los últimos
LINE_MAX = 240                   # cada uno, como mucho
TAIL_BYTES = 512 * 1024          # del final del registro se leen como mucho estos bytes
MODE_NAMES = {"live": "En vivo", "hybrid": "Nube + voz en tu PC", "cloud": "Solo nube", "local": "100 % en tu PC"}

_URL_SECRET = re.compile(r"([?&#](?:pair|token|key|code|auth|sig|access_token|api_key)[\w-]*=)[^&\s\"'<>]+", re.I)
_KEY_SHAPES = re.compile(r"\b(?:AIza[0-9A-Za-z_-]{20,}|gsk_[0-9A-Za-z]{16,}|sk-[0-9A-Za-z_-]{16,}|xai-[0-9A-Za-z]{16,}"
                         r"|[A-Za-z0-9]{32,})\b")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_HOME_WIN = re.compile(r"([A-Za-z]:[\\/]+Users[\\/]+)[^\\/\s\"']+", re.I)
_HOME_NIX = re.compile(r"(/(?:Users|home)/)[^/\s\"']+")
_IPV4 = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])")
_IPV6 = re.compile(r"(?<![\w:.])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![\w:.])")
_MAC = re.compile(r"(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}")
_RECORD = re.compile(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d+ (?:WARNING|ERROR|CRITICAL) ")


def _ip(m: re.Match) -> str:
    text = m.group(0)
    if text.count(":") == 2 and "::" not in text:
        return text                                       # una hora (12:34:56), no una dirección
    try:
        ip = ipaddress.ip_address(text)
    except ValueError:
        return text                                       # una versión (10.0.26100.1) o algo que solo se le parece
    return text if ip.is_loopback or ip.is_unspecified else "<ip>"


def scrub(text: str, secrets=(), names=()) -> str:
    """El texto sin nada que identifique a nadie: `secrets` son valores exactos que tapar (claves, tokens) y `names`,
    palabras sueltas (tu nombre)."""
    out = str(text)
    for s in sorted({s for s in secrets if isinstance(s, str) and len(s) >= 8}, key=len, reverse=True):
        out = out.replace(s, "<clave>")
    out = _URL_SECRET.sub(r"\1…", out)
    out = _KEY_SHAPES.sub("<clave>", out)
    out = _EMAIL.sub("<correo>", out)
    out = _HOME_WIN.sub(r"\1…", out)
    out = _HOME_NIX.sub(r"\1…", out)
    out = _MAC.sub("<mac>", out)
    out = _IPV4.sub(_ip, out)
    out = _IPV6.sub(_ip, out)
    for n in {n.strip() for n in names if isinstance(n, str) and len(n.strip()) >= 2}:
        out = re.sub(rf"(?<!\w){re.escape(n)}(?!\w)", "<nombre>", out, flags=re.I)
    return out


def log_tail(path: Path, keep: int = LOG_LINES) -> list[str]:
    """Las últimas líneas de aviso o error del registro (sin limpiar: eso lo hace `report`)."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - TAIL_BYTES))
            raw = f.read()
    except OSError:
        return []
    if size > TAIL_BYTES:
        raw = raw[raw.find(b"\n") + 1:]                   # la primera línea puede venir cortada
    try:
        data = raw.decode("utf-8")
    except UnicodeDecodeError:
        data = raw.decode("cp1252", "replace")           # stderr redirigido en Windows sin modo UTF-8
    lines = [line.rstrip() for line in data.splitlines() if _RECORD.match(line)]
    return [line if len(line) <= LINE_MAX else line[:LINE_MAX] + "…" for line in lines[-keep:]]


def _secrets() -> list[str]:
    """Todas las claves y tokens que conoce el companion, para taparlos si aparecieran en el texto."""
    found = []
    try:
        from . import secret, state
        st = secret.reveal(state.load())
        for section, field in secret.KEYS:
            found += [st[section][k] for k in secret.fields(st.get(section), field)]
    except Exception:  # noqa: BLE001 — sin el Llavero o sin settings.json: quedan los patrones
        pass
    getters = [lambda: settings.gemini_api_key, lambda: settings.tts_token]
    try:
        from . import pairing, stt_cloud
        getters += [lambda: pairing._cfg().get("token"), stt_cloud.groq_key, stt_cloud.gemini_key]
    except Exception:  # noqa: BLE001
        pass
    for get in getters:
        try:
            found.append(get())
        except Exception:  # noqa: BLE001
            pass
    return [s for s in found if isinstance(s, str) and len(s) >= 8]


def _gpu_name() -> str:
    try:
        if sys.platform == "darwin":
            out = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True, timeout=4)
            return out.stdout.strip()
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version", "--format=csv,noheader"],
                             capture_output=True, text=True, timeout=4,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        name, driver = (x.strip() for x in out.stdout.strip().splitlines()[0].split(","))
        return f"{name} (controlador {driver})"
    except Exception:  # noqa: BLE001 — sin tarjeta NVIDIA
        return ""


def _system() -> str:
    if sys.platform == "win32":
        build = int((platform.version().split(".") + ["0", "0", "0"])[2] or 0)
        os_name = f"Windows {'11' if build >= 22000 else platform.release()} ({platform.version()})"
    elif sys.platform == "darwin":
        os_name = f"macOS {platform.mac_ver()[0]}"
    else:
        os_name = f"{platform.system()} {platform.release()}"
    return f"{os_name} · {platform.machine()} · Python {platform.python_version()}"


def _ago(seconds: float) -> str:
    m = int(seconds // 60)
    return f"{m // 60} h {m % 60} min" if m >= 60 else f"{m} min"


def _yes(v) -> str:
    return "sí" if v else "no"


def _features() -> list[str]:
    """Una línea por función de Ajustes: encendida o no y en qué estado (nunca qué contiene)."""
    out = []
    from . import actions, byname, gamestate, meaning, mcp_client, pairing, voiceprint

    def act():
        c = actions.config()
        return "Acciones: " + ("apagadas" if not c.get("enabled") else "acceso total" if c.get("full")
                               else "piden permiso" if c.get("ask") else "activadas")

    def mean():
        s = meaning.status()
        return (f"Memoria por significado: {'encendida' if s['enabled'] else 'apagada'} · modelo "
                f"{'listo' if s['ready'] else 'instalado' if s['installed'] else 'sin instalar'}"
                + (" · no se pudo cargar" if s["failed"] else ""))

    def name():
        when = {"off": "no", "call": "durante llamadas", "always": "siempre"}
        return f"Solo si la nombras: {when.get(byname.mode(), '?')}"

    def voice():
        s = voiceprint.status()
        return (f"Reconocer tu voz: {'encendido' if s['on'] else 'apagado'} · voz guardada: {_yes(s['has_print'])} · "
                f"modelo {'instalado' if s['installed'] else 'sin instalar'}")

    def games():
        s = gamestate.status(settings.port)
        on = [f"{g['name']}{' (recibe datos)' if g['receiving'] else ''}" for g in s["games"] if g["enabled"]]
        return f"Tus partidas: {', '.join(on) if on else 'ninguna'}"

    def home():
        return f"Modo En Casa: {'encendido' if pairing.enabled() else 'apagado'}"

    def mcp():
        c = mcp_client.config()
        return f"Herramientas MCP: {'encendidas' if c['enabled'] else 'apagadas'} · {len(c['servers'])} servidores"

    def brief():                       # sin la ciudad: es dónde vives
        from . import briefing, profile
        c = briefing.config()
        return (f"Resumen matutino: {'encendido' if profile.morning_briefing() else 'apagado'} · el tiempo: "
                f"{_yes(c['city'])} · calendario: {_yes(c['has_calendar'])}")

    probes = [act, mean, name, voice, games, home, mcp, brief]
    for probe in probes:
        try:
            out.append(probe())
        except Exception as e:  # noqa: BLE001 — una pieza rota no tapa el resto del informe
            out.append(f"{probe.__name__}: no se pudo leer ({type(e).__name__})")
    return out


def mode(cfg: dict) -> str:
    return ("live" if cfg.get("gemini_live") else "cloud" if cfg.get("cloud_only")
            else "local" if (cfg.get("llm") or {}).get("provider") == "local" else "hybrid")


def report(cfg: dict) -> str:
    """El informe entero, ya limpio. `cfg` es lo que devuelve /api/config (sin claves)."""
    from . import store, update
    secrets = _secrets()
    names = [settings.user_name, ((cfg.get("profile") or {}).get("name") or "")]

    def clean(text) -> str:                            # y en una sola línea: el informe va por bloques
        return re.sub(r"\s+", " ", scrub(text, secrets, names)).strip()

    llm = cfg.get("llm") or {}
    stt = cfg.get("stt") or {}
    live = cfg.get("live") or {}
    gpu = cfg.get("gpu")
    lines = [f"Informe de Companion · {time.strftime('%Y-%m-%d %H:%M')} (hora de la PC)",
             "Sin claves, recuerdos, conversación, tu nombre ni direcciones IP.", ""]
    try:
        version = update.current()
    except Exception:  # noqa: BLE001
        version = "?"
    lines.append(f"Versión: {version} · {_system()}")
    if isinstance(cfg.get("started"), (int, float)):
        lines.append(f"Abierto desde hace: {_ago(time.time() - cfg['started'])} · puerto {settings.port}")
    parts = [_gpu_name()]
    if gpu:
        parts.append(f"{gpu['used'] / 1024:.1f} de {gpu['total'] / 1024:.1f} GB en uso".replace(".", ","))
    lines.append(f"Tarjeta gráfica: {' · '.join(p for p in parts if p) or 'sin datos'}")
    lines.append(f"Modo: {MODE_NAMES[mode(cfg)]}")
    brain = (f"{'nube' if llm.get('provider') == 'gemini' else 'Ollama'} · {llm.get('model', '?')} · "
             f"{'listo' if llm.get('ready') else 'no listo'}")
    if llm.get("detail"):
        brain += f" · {clean(llm['detail'])}"
    lines.append(f"Cerebro: {brain} · modelo local elegido: {cfg.get('local_model', '?')}")
    if (cfg.get("cloud") or {}).get("name"):
        lines.append(f"Nube: {cfg['cloud']['name']} · clave guardada: {_yes(cfg['cloud'].get('has_key'))}")
    if stt.get("engine") == "nube":
        cloud_ear = stt.get("cloud") or {}
        who = [n for n, on in (("Groq", cloud_ear.get("groq")), ("Gemini", cloud_ear.get("gemini"))) if on]
        ear = f"en la nube ({', '.join(who) or 'sin clave'})"
    else:
        ear = f"Whisper {stt.get('model', '?')} · {stt.get('device', '?')} · {'listo' if stt.get('ready') else 'no listo'}"
    if stt.get("error"):
        ear += f" · error: {clean(stt['error'])}"
    lines.append(f"Oído: {ear}")
    lines.append(f"Voz: {cfg.get('voice_engine_name') or cfg.get('voice_engine', '?')} · "
                 f"{'disponible' if cfg.get('tts') else 'no disponible'}"
                 + (f" · {clean(cfg['voice_reason'])}" if cfg.get("voice_reason") else ""))
    lines.append(f"En vivo: {live.get('name') or live.get('provider') or '?'} · clave guardada: {_yes(live.get('has_key'))}")
    if cfg.get("model_kind") == "orb" or not cfg.get("model"):
        figure = "esfera"
    else:
        figure = "modelo incluido" if re.fullmatch(r"avatar\d", str(cfg.get("model_id"))) else "modelo propio"
    lines.append(f"Personaje: {figure} · personalidad: {(cfg.get('personality') or {}).get('id', '?')}")
    lines += _features()
    try:
        counts = store.counts()
        lines.append(f"Memoria: {counts['memories']} recuerdos · {counts['summaries']} resúmenes · {counts['messages']} mensajes")
    except Exception:  # noqa: BLE001
        pass

    lines.append("")
    if settings.log_text:
        lines.append("Registro: no se incluye (LOG_TEXT=1 guarda lo que se dice).")
    else:
        tail = log_tail(settings.data_dir / "companion.log")
        lines.append("Últimos avisos y errores del registro:" if tail else "Registro: sin avisos ni errores recientes.")
        lines += [clean(line) for line in tail]
    return "\n".join(lines)
