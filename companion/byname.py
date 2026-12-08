"""«Solo si la nombras» (Ajustes › Escritorio › Micrófono): para jugar con amigos en Discord u otra llamada sin que
conteste a todo lo que oye. Mientras está activo, lo que transcribe Whisper solo se responde si lleva su nombre o si
llega poco después de hablar con ella (FOLLOW_S); lo demás no se guarda ni se contesta, y una voz no la interrumpe
mientras habla (la interrupción va con su nombre o con el botón). Solo el modo normal: en «En vivo» el audio va
directo al proveedor y no hay texto que mirar.

Modos: "off" (contesta a todo, lo de siempre), "call" (solo durante una llamada) y "always".
Una llamada es otra aplicación usando el micrófono, lo mismo que enseña Windows en la barra de tareas: el registro de
privacidad del micrófono (CapabilityAccessManager) marca con LastUsedTimeStop = 0 a quien lo tiene abierto. No cuentan
el propio companion ni los navegadores (la interfaz puede ir en uno). Solo Windows: en el Mac no hay modo "call".
Nada de esto va al registro del companion: ni lo que se dijo ni qué aplicaciones usan el micrófono.
"""
import ntpath
import re
import sys
import time
import unicodedata

from . import state
from .config import ROOT

MODES = ("off", "call", "always")
FOLLOW_S = 12.0             # tras hablar con ella, lo siguiente se le responde aunque no la nombre
CALL_CACHE_S = 3.0
_MIC_KEY = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"
BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "opera_gx.exe", "vivaldi.exe",
            "arc.exe", "iexplore.exe"}
_call = {"at": -1e9, "on": False}


def call_supported() -> bool:
    return sys.platform == "win32"


def mode() -> str:
    m = state.load().get("by_name", "off")
    return m if m in MODES and (m != "call" or call_supported()) else "off"


def set_mode(value: str):
    if value not in MODES:
        raise ValueError("Modo desconocido.")
    if value == "call" and not call_supported():
        raise ValueError("En este equipo no se puede saber si hay una llamada.")
    state.save(by_name=value)


# ---------------------------------------------------------------- ¿hay una llamada?
def _own(exe_path: str) -> bool:
    """El propio companion (su Electron, su Python) o un navegador: no cuentan como llamada."""
    path = exe_path.replace("#", "\\").lower()
    if path.startswith(str(ROOT).lower() + "\\"):
        return True
    return ntpath.basename(path) in BROWSERS            # rutas de Windows también fuera de Windows (CI)


def _apps_on_mic() -> int:
    """Cuántas aplicaciones (aparte del companion y los navegadores) tienen ahora el micrófono abierto."""
    import winreg
    count = 0
    for path, packaged in ((_MIC_KEY + r"\NonPackaged", False), (_MIC_KEY, True)):
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, path)
        except OSError:
            continue
        with key:
            i = 0
            while True:
                try:
                    name = winreg.EnumKey(key, i)
                except OSError:
                    break
                i += 1
                if packaged and name == "NonPackaged":
                    continue
                try:
                    with winreg.OpenKey(key, name) as sub:
                        start = winreg.QueryValueEx(sub, "LastUsedTimeStart")[0]
                        stop = winreg.QueryValueEx(sub, "LastUsedTimeStop")[0]
                except OSError:
                    continue
                if start and not stop and (packaged or not _own(name)):
                    count += 1
    return count


def in_call() -> bool:
    if not call_supported():
        return False
    now = time.monotonic()
    if now - _call["at"] > CALL_CACHE_S:
        try:
            _call["on"] = _apps_on_mic() > 0
        except OSError:
            _call["on"] = False
        _call["at"] = now
    return _call["on"]


def active() -> bool:
    m = mode()
    return m == "always" or (m == "call" and in_call())


def status() -> dict:
    m = mode()
    call = in_call() if m == "call" else None
    return {"mode": m, "active": m == "always" or bool(call), "in_call": call, "call_supported": call_supported(),
            "follow_s": FOLLOW_S}


# ---------------------------------------------------------------- ¿la nombra?
def _sound(word: str) -> str:
    """Cómo suena, más o menos, en español: «Mica», «Mikka» y «Mika» quedan iguales."""
    w = unicodedata.normalize("NFD", word.lower())
    w = "".join(c for c in w if unicodedata.category(c) != "Mn")
    w = re.sub(r"[^a-zñ]", "", w)
    for a, b in (("qu", "k"), ("c([aou])", r"k\1"), ("c([ei])", r"s\1"), ("z", "s"), ("ck", "k"), ("q", "k"),
                 ("v", "b"), ("ll", "y"), ("h", ""), ("w", "u")):
        w = re.sub(a, b, w)
    return re.sub(r"(.)\1+", r"\1", w)


def _close(a: str, b: str) -> bool:
    """A una letra de distancia (cambiar, quitar o poner una)."""
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    i = j = edits = 0
    while i < len(a) and j < len(b):
        if a[i] != b[j]:
            edits += 1
            if edits > 1:
                return False
            if len(a) == len(b):
                i += 1
            j += 1
        else:
            i += 1
            j += 1
    return edits + (len(b) - j) <= 1


def mentions(text: str, name: str) -> bool:
    """¿Lleva su nombre? Con su sonido (lo que Whisper escribe de un nombre varía) y, en nombres de 5 letras o más,
    perdonando una letra. Con nombres cortos, solo igual: «Ana» no puede confundirse con «una»."""
    target = _sound((name or "").split()[0] if (name or "").split() else "")
    if len(target) < 2:
        return False
    for word in re.findall(r"[^\W\d_]+", text or ""):
        w = _sound(word)
        if w == target or (len(target) >= 5 and len(w) >= 4 and _close(w, target)):
            return True
    return False
