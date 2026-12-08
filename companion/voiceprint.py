"""Reconocer tu voz (Ajustes › Escritorio › Micrófono): que solo conteste a tu voz y no a la tele, a un vídeo o a
otras personas de la habitación. Complementa a «Solo si la nombras» (companion/byname.py), que sirve cuando hablas
con tus amigos; esto sirve cuando lo que se oye no eres tú.

- Modelo: WeSpeaker ResNet34 entrenado con VoxCeleb (`Wespeaker/wespeaker-voxceleb-resnet34`, licencia Apache 2.0),
  26 MB en models/reconocer_voz, revisión fijada y SHA-256 comprobado. Se baja al pedirlo en Ajustes (no lo trae el
  instalador). onnxruntime en el procesador con dos hilos: unos 75 ms por frase en un Ryzen 7 5800X (solo se miran
  sus primeros MAX_CHECK_S de voz; con más no se reconoce mejor y tardaría unos 35 ms más por segundo).
- Entrada: el fbank de Kaldi (80 bandas, ventanas de 25 ms cada 10 ms, Hamming, preénfasis 0,97, sin la media), como
  lo calcula WeSpeaker con torchaudio, aquí con numpy. Salida: un vector de 256 números; se comparan por coseno.
- Tu huella: la media de 4 frases que lees en voz alta (ENROLL_PHRASES). Es un dato biométrico: se guarda cifrada en
  settings.json como las claves (companion/secret.py: DPAPI en Windows, el Llavero en el Mac), nunca sale de esta
  PC, no va en la Mochila y se borra con un botón. Las grabaciones no se guardan: solo la huella.
- Cada frase que oye (con el filtro encendido) se compara con la huella, solo con sus tramas con voz (las que marca
  el detector de voz de la sesión): por debajo de MATCH no se transcribe ni se contesta. Las que tienen menos de
  MIN_CHECK_S de voz no se pueden comprobar bien: valen solo justo después de hablar con ella o si la nombras
  (Session._gated_turn). Solo con el micrófono de la PC y fuera de «En vivo».
"""
import base64
import functools
import importlib.util
import logging
import threading

import numpy as np

from . import downloads, state
from .config import ROOT

log = logging.getLogger("companion.voiceprint")

DIR = ROOT / "models" / "reconocer_voz"
MODEL_NAME = "voxceleb_resnet34.onnx"
REVISION = "ff1ac5bca8ef11e90662b879aa923979e0bd277b"
FILES = {
    MODEL_NAME: (f"https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34/resolve/{REVISION}/{MODEL_NAME}",
                 26_534_127, "9fea6516d7ad6bf0a76c7689f5a49b65d330fad6dde96c91bb4435ffbfe056a1"),
}
SIZE_MB = round(sum(size for _, size, _ in FILES.values()) / 2**20)
SR = 16000
DIM = 256
ENROLL_PHRASES = 4
MIN_ENROLL_S = 1.5          # de voz, cada frase al grabar
MIN_CHECK_S = 0.6           # de voz. Con Piper, «Para.» o «Sí, vale.» aún dan 0,39–0,7 con la misma voz y como mucho
                            # 0,24 con otra; con menos voz que esto ya no se fía
MAX_CHECK_S = 3.0           # de voz: lo que se mira de cada frase
THREADS = 2
MATCH = 0.40                # parecido mínimo con tu huella (coseno). Con voces de Piper (calibrar_voz.py) la misma voz da
                            # 0,74–0,95 y otra como mucho 0,30; con un micrófono de verdad y ruido la tuya baja algo, y
                            # no contestarte molesta más que contestar alguna vez a la tele
SELF_MATCH = 0.5            # al grabar: las frases tienen que parecerse entre sí (si no, ¿eran de la misma persona?)
PHRASES = (
    "El sol de la mañana entra por la ventana y calienta toda la habitación.",
    "Ayer jugué tres partidas seguidas y gané la última por muy poco.",
    "¿Te acuerdas de aquella canción que sonaba en el coche de mi padre?",
    "Avísame cuando empiece la película, que voy a por algo de beber.",
)

progress: dict = {}
_session = None
_load_lock = threading.Lock()
_run_lock = threading.Lock()
_mel = None


# ---------------------------------------------------------------- ajustes
@functools.cache
def runtime_ok() -> bool:
    return importlib.util.find_spec("onnxruntime") is not None


def files_present() -> bool:
    return all(downloads.complete(DIR, name, size) for name, (_, size, _) in FILES.items())


def _box() -> dict:
    box = state.load().get("voiceprint")
    return box if isinstance(box, dict) else {}


def stored() -> np.ndarray | None:
    """Tu huella (o None si no hay, o si no se puede descifrar en esta PC)."""
    raw = _box().get("print")
    if not raw:
        return None
    try:
        vec = np.frombuffer(base64.b64decode(raw), dtype=np.float32)
    except ValueError:
        return None
    return vec if vec.shape == (DIM,) else None


def enabled() -> bool:
    """¿Se filtra por tu voz? Hace falta el interruptor, tu huella y el modelo."""
    return bool(_box().get("on")) and stored() is not None and files_present() and runtime_ok()


def set_enabled(on: bool):
    if on and stored() is None:
        raise ValueError("Primero graba tu voz.")
    state.save(voiceprint={**_box(), "on": bool(on)})


def forget():
    """Borra tu huella (y apaga el filtro)."""
    state.save(voiceprint={})


def status() -> dict:
    return {"on": enabled(), "has_print": stored() is not None, "installed": files_present() and runtime_ok(),
            "size_mb": SIZE_MB, "progress": progress or None, "phrases": list(PHRASES)}


async def install():
    await downloads.fetch(FILES, DIR, progress, "el modelo de reconocer la voz")


# ---------------------------------------------------------------- fbank de Kaldi
def _mel_banks(n_mels: int = 80, n_fft: int = 512, low: float = 20.0, high: float = SR / 2) -> np.ndarray:
    """Los filtros triangulares de Kaldi en la escala mel (1127·ln(1 + f/700)), como torchaudio: (n_mels, n_fft/2 + 1)."""
    def mel(f):
        return 1127.0 * np.log(1.0 + np.asarray(f, dtype=np.float64) / 700.0)
    bins = n_fft // 2
    mel_low, mel_high = mel(low), mel(high)
    delta = (mel_high - mel_low) / (n_mels + 1)
    b = np.arange(n_mels)[:, None]
    left, center, right = mel_low + b * delta, mel_low + (b + 1) * delta, mel_low + (b + 2) * delta
    m = mel(SR / n_fft * np.arange(bins))[None, :]
    up, down = (m - left) / (center - left), (right - m) / (right - center)
    banks = np.maximum(0.0, np.minimum(up, down))
    return np.concatenate([banks, np.zeros((n_mels, 1))], axis=1)


def fbank(audio: np.ndarray) -> np.ndarray:
    """(tramas, 80) del audio a 16 kHz en [-1, 1], sin la media de cada banda (CMN)."""
    global _mel
    if _mel is None:
        _mel = _mel_banks()
    x = np.asarray(audio, dtype=np.float64) * 32768.0          # WeSpeaker lee el audio sin normalizar
    frame, shift, n_fft = 400, 160, 512
    if len(x) < frame:
        return np.zeros((0, 80), dtype=np.float32)
    n = 1 + (len(x) - frame) // shift
    frames = x[np.arange(frame)[None, :] + shift * np.arange(n)[:, None]]
    frames = frames - frames.mean(axis=1, keepdims=True)
    frames = np.concatenate([frames[:, :1] * (1 - 0.97), frames[:, 1:] - 0.97 * frames[:, :-1]], axis=1)
    frames = frames * np.hamming(frame)
    power = np.abs(np.fft.rfft(frames, n=n_fft)) ** 2
    feats = np.log(np.maximum(power @ _mel.T, np.finfo(np.float32).eps))
    return (feats - feats.mean(axis=0)).astype(np.float32)


# ---------------------------------------------------------------- huellas
def _load():
    global _session
    with _load_lock:
        if _session is None:
            import onnxruntime as ort
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = THREADS
            opts.inter_op_num_threads = 1
            opts.log_severity_level = 3
            _session = ort.InferenceSession(str(DIR / MODEL_NAME), opts, providers=["CPUExecutionProvider"])
        return _session


def embed(audio: np.ndarray) -> np.ndarray:
    """La huella de una frase: vector de 256 normalizado. Bloquea (desde la sesión, en otro hilo)."""
    sess = _load()
    feats = fbank(audio)[None]
    with _run_lock:
        out = sess.run(None, {sess.get_inputs()[0].name: feats})[0][0]
    return (out / max(float(np.linalg.norm(out)), 1e-9)).astype(np.float32)


def enroll(samples: list[np.ndarray]) -> float:
    """Guarda tu huella con las frases grabadas. Devuelve lo que se parecen entre sí (la peor pareja); si no se parecen
    lo bastante (dos personas, mucho ruido), no guarda nada y da ValueError."""
    good = [s for s in samples if len(s) >= MIN_ENROLL_S * SR]
    if len(good) < ENROLL_PHRASES:
        raise ValueError("Faltan frases (cada una de al menos un segundo y medio).")
    vecs = np.stack([embed(s) for s in good])
    sims = vecs @ vecs.T
    worst = float(sims[~np.eye(len(vecs), dtype=bool)].min())
    if worst < SELF_MATCH:
        raise ValueError("Las frases no se parecen entre sí: graba otra vez en un sitio tranquilo y solo con tu voz.")
    mean = vecs.mean(axis=0)
    mean /= np.linalg.norm(mean)
    state.save(voiceprint={**_box(), "print": base64.b64encode(mean.astype(np.float32).tobytes()).decode("ascii"),
                           "on": True})
    log.info("Huella de voz guardada (%d frases)", len(good))
    return worst


def score(audio: np.ndarray) -> float | None:
    """Cuánto se parece esta frase a tu huella (None si es demasiado corta para saberlo o si no hay huella)."""
    ref = stored()
    if ref is None or len(audio) < MIN_CHECK_S * SR:
        return None
    return float(embed(audio[:int(MAX_CHECK_S * SR)]) @ ref)
