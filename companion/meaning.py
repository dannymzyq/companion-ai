"""Memoria por significado (Ajustes › Memoria): encuentra recuerdos y resúmenes antiguos que tratan de lo mismo que lo
que acaba de decir aunque no compartan palabras («se me murió el gato» encuentra «tiene una gata que se llama Luna»).

- Modelo: paraphrase-multilingual-MiniLM-L12-v2 (sentence-transformers, Apache 2.0), en su versión ONNX cuantizada
  para AVX2 (la que va bien en procesadores sin AVX-512, como el Ryzen 5800X), más su tokenizador: unos 122 MB en
  models/significado. Corre en el procesador con onnxruntime y 2 hilos: no ocupa la tarjeta ni pasa por la cola de
  Ollama. Lo baja el instalador (o el botón de Ajustes), con la revisión fijada y su suma SHA-256 comprobada.
  Se eligió el 4 dic 2026 frente a multilingual-e5-small y granite-embedding-97m-multilingual-r2 con las frases de
  scripts/herramientas/calibrar_significado.py: es un modelo de paráfrasis y separa mejor frases cortas como los
  recuerdos (con e5 casi todo se parece entre 0,78 y 0,87 y un umbral no distingue).
- Cada texto se convierte en un vector de 384 números. Los de los recuerdos se guardan en companion.db (tabla
  vectors: entran en la copia diaria y se borran con «olvidar todo»); en cada turno solo se calcula el de su mensaje,
  en otro hilo (unos 5 ms).
- Al vector de su mensaje se le resta el de la charla genérica (GENERIC): así no puntúan alto los recuerdos que se
  parecen a cualquier cosa. Por significado solo cuenta lo que pasa del mínimo (MIN_MEMORY, MIN_SUMMARY) y, como mucho,
  MEMORY_HITS recuerdos y SUMMARY_HITS resúmenes; se mezcla con la búsqueda por palabras de siempre (store.relevant_*)
  por rangos recíprocos (RRF): lo que sale por las dos va primero.
- Nunca frena un turno: si el modelo no está, está apagado o aún carga, queda la búsqueda por palabras.
- Solo se carga si hay algo que buscar: recuerdos más allá de los 35 que siempre van en el prompt o resúmenes más allá
  de los recientes. Los textos nunca van al registro.
Solo PC y Mac: el teléfono y Companion Live no lo llevan.
"""
import asyncio
import functools
import hashlib
import importlib.util
import logging
import os
import re
import threading
import time
from collections import OrderedDict

import numpy as np

from . import downloads, state, store
from .config import ROOT

log = logging.getLogger("companion.meaning")

DIR = ROOT / "models" / "significado"
MODEL_FILE = DIR / "model_quint8_avx2.onnx"
TOKENIZER_FILE = DIR / "tokenizer.json"
MODEL_ID = "paraphrase-multilingual-MiniLM-L12-v2-quint8"   # va en la clave de cada vector: otro modelo, otros vectores
REVISION = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
_BASE = f"https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/resolve/{REVISION}/"
# (dirección, bytes, SHA-256). Las sumas son las de Hugging Face para esa revisión (4 dic 2026): si el archivo llega
# distinto (cortado o cambiado), no se usa.
FILES = {
    "model_quint8_avx2.onnx": (_BASE + "onnx/model_quint8_avx2.onnx", 118_453_870,
                               "98a01d88b7de996cdea58c32ca71208c09968d143798814b2ea09d3439dc334f"),
    "tokenizer.json": (_BASE + "tokenizer.json", 9_081_518,
                       "2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8"),
}
SIZE_MB = round(sum(size for _, size, _ in FILES.values()) / 2**20)
MAX_TOKENS = 128            # con lo que se entrenó el modelo; un resumen largo se lee hasta aquí
DIM = 384
THREADS = 2
BATCH = 16
# Parecido mínimo (coseno, con la charla genérica restada) para que cuente solo por significado, y cuántos como mucho.
# Con las frases de calibrar_significado.py: 0,25 encuentra la mitad de los recuerdos que tocan y casi no cuela otros.
MIN_MEMORY = 0.25
MIN_SUMMARY = 0.22
MEMORY_HITS = 2
SUMMARY_HITS = 1
RRF_K = 60
QUERY_CACHE = 16
# Charla que no habla de nada suyo: su vector medio se resta al de cada mensaje (ninguna frase coincide con las de
# la calibración, que miden si se cuelan recuerdos en la charla).
GENERIC = (
    "hola, ¿qué tal?", "¿cómo estás?", "buenos días", "jaja", "vale", "sí, claro", "no sé", "¿qué haces?",
    "cuéntame algo", "gracias", "me aburro un poco", "¿qué opinas?", "un momento", "perdona", "¿me oyes?",
    "qué bien", "genial", "ya veo", "bueno, ¿y tú?", "hasta luego", "¿qué te parece?", "tengo una pregunta",
    "dime", "venga", "mira esto", "no pasa nada", "de acuerdo", "otra vez lo mismo", "¿sigues ahí?", "hoy es lunes",
)

progress: dict = {}
_engine = None
_failed = ""                # por qué no se pudo cargar (archivo dañado): no se reintenta en cada turno
_load_lock = threading.Lock()
_run_lock = threading.Lock()
_vecs: dict[str, np.ndarray] = {}           # clave → vector (de companion.db o recién calculado)
_queries: "OrderedDict[str, np.ndarray]" = OrderedDict()   # sus últimos mensajes ya convertidos
_db_loaded = False
_worker: threading.Thread | None = None
_again = False


# ---------------------------------------------------------------- ajustes y estado
@functools.cache
def runtime_ok() -> bool:
    return all(importlib.util.find_spec(m) is not None for m in ("onnxruntime", "tokenizers"))


def files_present() -> bool:
    return all(downloads.complete(DIR, name, size) for name, (_, size, _) in FILES.items())


def enabled() -> bool:
    return state.load().get("meaning", True) is not False


def usable() -> bool:
    # COMPANION_MEANING=0: las pruebas rápidas (tests/__init__.py) no cargan el modelo de verdad
    return (os.getenv("COMPANION_MEANING", "1") != "0" and enabled() and not _failed and files_present()
            and runtime_ok())


def set_enabled(on: bool):
    global _engine
    state.save(meaning=bool(on))
    if not on:
        with _load_lock:            # apagado: se libera la memoria que ocupa el modelo
            _engine = None
        _queries.clear()


def status() -> dict:
    return {"enabled": enabled(), "installed": files_present() and runtime_ok(), "ready": _engine is not None,
            "failed": bool(_failed), "size_mb": SIZE_MB, "progress": progress or None}


def forget():
    """«Olvidar todo»: fuera de la memoria los vectores y los últimos mensajes convertidos (la tabla ya la vacía
    store.forget_all)."""
    global _db_loaded
    _vecs.clear()
    _queries.clear()
    _db_loaded = False


# ---------------------------------------------------------------- descarga
async def install():
    """Baja el modelo y el tokenizador a models/significado comprobando su SHA-256 (el instalador o Ajustes)."""
    await downloads.fetch(FILES, DIR, progress, "el modelo de significado")
    if progress.get("status") == "lista":
        _reset_failure()


def _reset_failure():
    global _failed
    _failed = ""


# ---------------------------------------------------------------- el modelo
class _Engine:
    def __init__(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = THREADS
        opts.inter_op_num_threads = 1
        opts.log_severity_level = 3
        self.session = ort.InferenceSession(str(MODEL_FILE), opts, providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.session.get_inputs()}
        self.tok = Tokenizer.from_file(str(TOKENIZER_FILE))
        self.tok.enable_truncation(max_length=MAX_TOKENS)
        pad = self.tok.token_to_id("<pad>")
        self.tok.enable_padding(pad_id=1 if pad is None else pad, pad_token="<pad>")
        self.generic = self.encode(list(GENERIC)).mean(axis=0)

    def encode(self, texts: list[str]) -> np.ndarray:
        """Vectores normalizados (n × 384): media de la última capa sobre los tokens de verdad."""
        encs = self.tok.encode_batch(texts)
        ids = np.array([e.ids for e in encs], dtype=np.int64)
        mask = np.array([e.attention_mask for e in encs], dtype=np.int64)
        feed = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in self.inputs:
            feed["token_type_ids"] = np.zeros_like(ids)
        with _run_lock:
            hidden = self.session.run(None, feed)[0]
        m = mask[..., None].astype(np.float32)
        vec = (hidden * m).sum(axis=1) / np.maximum(m.sum(axis=1), 1e-9)
        vec /= np.maximum(np.linalg.norm(vec, axis=1, keepdims=True), 1e-12)
        return vec.astype(np.float32)


def _load() -> "_Engine | None":
    global _engine, _failed
    with _load_lock:
        if _engine is None and usable():
            t = time.monotonic()
            try:
                _engine = _Engine()
                log.info("Memoria por significado lista (%.1f s)", time.monotonic() - t)
            except Exception as e:          # archivo dañado, onnxruntime roto: se queda la búsqueda por palabras
                _failed = type(e).__name__
                log.warning("No pude cargar el modelo de significado (%s): sigo solo con palabras", _failed)
        return _engine


def encode(texts: list[str]) -> np.ndarray:
    """Vectores de `texts`. Carga el modelo si hace falta (bloquea: desde un turno, solo en otro hilo)."""
    eng = _load()
    if eng is None:
        raise RuntimeError("modelo de significado no disponible")
    return eng.encode(texts)


def query_vector(text: str) -> np.ndarray:
    """El vector de su mensaje con la charla genérica restada: lo que se compara con cada recuerdo."""
    eng = _load()
    if eng is None:
        raise RuntimeError("modelo de significado no disponible")
    return eng.encode([text])[0] - eng.generic


def key(text: str) -> str:
    return hashlib.sha256(f"{MODEL_ID}\n{text}".encode("utf-8")).hexdigest()[:32]


# ---------------------------------------------------------------- vectores de los recuerdos (en segundo plano)
def _refresh():
    """Calcula los vectores que faltan de los recuerdos y resúmenes, los guarda y quita los que ya no sirven."""
    global _db_loaded, _again
    while True:
        _again = False
        try:
            if _load() is None:
                return
            if not _db_loaded:
                for k, blob in store.load_vectors().items():
                    v = np.frombuffer(blob, dtype=np.float32)
                    if v.shape == (DIM,):
                        _vecs[k] = v
                _db_loaded = True
            texts = {key(t): t for t in store.passages()}
            todo = sorted((k for k in texts if k not in _vecs), key=lambda k: len(texts[k]))
            t0, made = time.monotonic(), 0
            for i in range(0, len(todo), BATCH):
                if not usable():
                    return
                chunk = todo[i:i + BATCH]
                vecs = encode([texts[k] for k in chunk])
                store.save_vectors([(k, v.tobytes()) for k, v in zip(chunk, vecs)])
                _vecs.update(zip(chunk, vecs))
                made += len(chunk)
                time.sleep(0.05)            # de fondo y ligero: suele haber un juego abierto
            gone = store.prune_vectors(set(texts))
            for k in [k for k in _vecs if k not in texts]:
                _vecs.pop(k, None)
            if made or gone:
                log.info("Memoria por significado: %d vectores nuevos, %d quitados (%.1f s)",
                         made, gone, time.monotonic() - t0)
        except Exception as e:
            log.warning("No pude preparar la memoria por significado (%s)", type(e).__name__)
            return
        if not _again:
            return


def _schedule():
    global _worker, _again
    if not usable():
        return
    if _worker is not None and _worker.is_alive():
        _again = True
        return
    _worker = threading.Thread(target=_refresh, name="significado", daemon=True)
    _worker.start()


def warm(skip_memories: int = 35, skip_summaries: int = 8):
    """Al arrancar: si hay recuerdos que buscar, carga el modelo y prepara lo que falte (en otro hilo)."""
    if usable() and (store.older_memories(skip_memories) or store.older_summaries(skip_summaries)):
        _schedule()


# ---------------------------------------------------------------- en cada turno
def _query_text(query: str, ignore: str = "") -> str:
    """Lo que se compara: su mensaje sin los nombres (todos los recuerdos llevan el suyo) y solo si dice algo."""
    text = query or ""
    for name in set((ignore or "").split()):
        if len(name) >= 2:
            text = re.sub(rf"(?i)\b{re.escape(name)}\b", " ", text)
    text = re.sub(r"\s+", " ", text).strip()[:600]
    return text if store._keys(text) else ""


async def prepare(query: str, ignore: str = ""):
    """Convierte su mensaje en vector en otro hilo, para que related_* lo encuentre hecho. Si el modelo aún no está
    cargado no espera: lo carga de fondo y este turno va solo con palabras."""
    q = _query_text(query, ignore)
    if not q or not usable():
        return
    if _engine is None:
        _schedule()
        return
    if q in _queries:
        _queries.move_to_end(q)
        return
    try:
        vec = await asyncio.to_thread(query_vector, q)
    except Exception as e:
        log.warning("No pude convertir el mensaje para la memoria por significado (%s)", type(e).__name__)
        return
    _queries[q] = vec
    while len(_queries) > QUERY_CACHE:
        _queries.popitem(last=False)


def _similar(query: str, ignore: str, texts: list[str], minimum: float, limit: int) -> list[str]:
    """Los textos que más se parecen a su mensaje (solo los que pasan del mínimo), del más parecido al menos."""
    if not texts or not usable():
        return []
    qv = _queries.get(_query_text(query, ignore))
    if qv is None:
        return []
    found, missing = [], False
    for t in texts:
        v = _vecs.get(key(t))
        if v is None:
            missing = True
        else:
            found.append((t, v))
    if missing:
        _schedule()                         # se calculan de fondo: valdrán para el turno siguiente
    if not found:
        return []
    sims = np.stack([v for _, v in found]) @ qv
    order = np.argsort(-sims)
    return [found[i][0] for i in order[:limit] if sims[i] >= minimum]


def _rrf(*lists: list) -> list:
    """Mezcla listas ordenadas por rangos recíprocos: lo que sale en varias sube; a igual puntuación, la primera."""
    score: dict = {}
    for items in lists:
        for rank, item in enumerate(items):
            score[item] = score.get(item, 0.0) + 1.0 / (RRF_K + rank + 1)
    return sorted(score, key=lambda item: -score[item])


def related_memories(query: str, skip_recent: int = 35, limit: int = 5, ignore: str = "") -> list[str]:
    """Recuerdos antiguos no fijados que tratan de lo mismo que `query`: por palabras y por significado."""
    words = store.relevant_memories(query, skip_recent=skip_recent, limit=limit, ignore=ignore)
    if not usable():
        return words
    meaning = _similar(query, ignore, [f for _, f in store.older_memories(skip_recent)], MIN_MEMORY,
                       min(limit, MEMORY_HITS))
    return _rrf(words, meaning)[:limit]


def related_summaries(query: str, skip_recent: int = 8, limit: int = 2, ignore: str = "") -> list[tuple[str, float]]:
    """Resúmenes antiguos que tratan de lo mismo que `query`, con su fecha: por palabras y por significado."""
    words = store.relevant_summaries(query, skip_recent=skip_recent, limit=limit, ignore=ignore)
    if not usable():
        return words
    older = store.older_summaries(skip_recent)
    when = {t: ts for _, t, ts in older}
    when.update(dict(words))
    meaning = _similar(query, ignore, [t for _, t, _ in older], MIN_SUMMARY, min(limit, SUMMARY_HITS))
    return [(t, when[t]) for t in _rrf([t for t, _ in words], meaning)[:limit]]
