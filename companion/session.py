"""Una conversación en vivo: micrófono → VAD → Whisper → LLM → voz → avatar. En el modo «En vivo» el proveedor hace
todo eso a la vez: esa mitad está en companion/session_live.py (LiveMixin, que Session hereda).

Protocolo del WebSocket (/ws):
  cliente → servidor   binario: PCM 16 bits mono 16 kHz del micrófono
                       {"type":"start"} · {"type":"text","text":"..."} · {"type":"interrupt"} · {"type":"playback_end"}
                       {"type":"screen_audio","pcm":"<base64 PCM 16 bits 16 kHz, ~1 s>"} · {"type":"screen_audio_stop"}
  servidor → cliente   {"type":"state","value":"idle|listening|thinking|speaking"}
                       {"type":"user_text","text":"..."}
                       {"type":"sentence","id":n,"text":"...","emotion":"feliz"|null,"gestures":[...]}
                       binario: PCM 16 bits mono 24 kHz de esa frase · {"type":"sentence_end","id":n}
                       {"type":"reply_end","text":"...","mood":"feliz"} · {"type":"interrupt"} · {"type":"error","message":"..."}
  acciones             servidor → {"type":"action_request","id","title","detail","note"} · {"type":"action_done","id","ok","text"}
                       cliente → {"type":"action_answer","id","answer":"allow|always|deny"}
"""
import asyncio
import base64
import json
import logging
import os
import re
import time
from collections import deque

import numpy as np

from . import (actions, briefing, byname, games, gamestate, gemini_live, llm, mcp_client, meaning, mood, personality, play,
               profile, screen_audio, store, tts, voicecheck, voiceprint, voz_proc)
from .config import settings, shown
from .prompt import (ACTION_FAILED, ACTION_RESULT, GAME, OBSERVE, PHOTO, POKE, REMINDER_DONE, SUMMARIZE, TIDY, TIMER_DONE,
                     adult_active, build_system_prompt, local_time, observe_prompt, poke_text, sampling_for,
                     turn_context)
from .session_live import LiveMixin
from .tags import SILENCE_ONLY, SILENCE_TAG, Sentence, TagStream
from .text_utils import PRIVATE_RE as _PRIVATE
from .vad import FRAME, FRAME_MS, StreamingVAD

log = logging.getLogger("companion.session")

START_THR, START_FRAMES = 0.5, 3          # empezar a escuchar: ~100 ms de voz
BARGE_THR, BARGE_FRAMES = 0.6, 8          # interrumpirla mientras habla: ~250 ms de voz clara
END_THR = 0.35
PREROLL_FRAMES = 50                       # se recuerdan los últimos ~1,6 s de micrófono
PREROLL_GAP, PREROLL_PAD = 12, 8          # hueco máximo entre palabras y margen antes de la primera
MIN_SPEECH_FRAMES = 6                     # menos de ~200 ms de voz es ruido
MAX_UTTERANCE_MS = 30_000
EARLY_STT_MS = 220                        # silencio tras el cual se adelanta la transcripción
ENROLL_TIMEOUT_S = 240.0                  # grabar tu voz: si no termina en 4 minutos, se deja
HISTORY_KEEP, HISTORY_MAX = 14, 28        # el historial crece hasta MAX mensajes y entonces se recorta a KEEP
FRAME_SOURCES = ("camera", "screen")
CLIP_STEP, CLIP_FRAMES = 1.8, 3           # mirada en vivo: una imagen cada ~2 s, las tres últimas
WATCH_QUIET = 5.0                         # silencio mínimo tras lo último que se dijo antes de mirar por su cuenta
WATCH_WINDOW = 9.0                        # solo cuentan imágenes de los últimos segundos
WATCH_MOTION = 0.018                      # cambio mínimo entre imágenes (0..1) para que valga la pena mirar
TIDY_AT, TIDY_EVERY = 30, 10   # se ordenan los recuerdos con 30 datos o más y 10 nuevos desde la última vez
SUMMARY_MIN, SUMMARY_QUIET = 8, 12.0      # se resume cuando hay al menos 8 mensajes viejos y 12 s de calma
POKE_GAP, POKE_GAP_CLOUD = 25.0, 60.0    # entre comentarios de toques o miradas (con la nube, cuota)
GAME_GAP, GAME_GAP_CLOUD = 20.0, 75.0    # entre comentarios de una partida (con la nube, solo lo importante)
GAME_GAP_BIG = 6.0                       # lo importante (ganar la partida, un triple) puede ir antes
GAME_WAIT = 25.0                         # lo importante espera hasta esto a que nadie hable
SYSTEM_SUMMARIES = 8                      # resúmenes más recientes que van siempre en el prompt de sistema
FRAME_MAX_AGE = 6.0                       # una imagen más vieja que esto ya no cuenta como «lo que ve ahora»
FRAME_MAX_B64 = 4_000_000
_TITLE_JUNK = re.compile(r"[^\w .,:;()\-–—/&+'!?@#%]+")   # el título de una ventana va al LLM: sin saltos ni corchetes

ACTION_TTL = 120.0                        # una tarjeta de permiso sin responder caduca a los 2 minutos
SHORT_SENTENCE, SHORT_WAIT = 22, 1.2      # una frase más corta se junta con la siguiente si llega en ese tiempo
# En modo rápido: se juntan las de menos de 60 letras, hasta 90 en total (la voz parte en sus comas lo que pase de
# 90 en ese modo, VOZ_LARGA: juntar más no ahorraría peticiones).
FAST_MERGE, FAST_MERGE_MAX = 60, 90
VOICE_RETRIES = 2                         # veces que se repite una frase si la voz se comió una palabra
CONFIRM_TTL = 60.0                       # un paso delicado sin confirmar en 1 minuto no se hace
THOUGHT_GAP = 40.0                        # pensamientos en pantalla: como mucho uno cada 40 s
# La pose de una foto que pidió sin que el modelo eligiera una (de prompt.PHOTO_POSES), según cómo se siente.
PHOTO_BY_EMOTION = {"feliz": "paz", "emocionada": "celebrar", "enamorada": "beso", "carinosa": "beso",
                    "sonrojada": "posar", "timida": "saludar", "pensativa": "pensar", "neutral": "saludar",
                    "sorprendida": "pulgar", "confundida": "pensar", "nerviosa": "saludar", "triste": "saludar",
                    "molesta": "posar", "asustada": "saludar"}

GREETING = ("(El usuario acaba de abrir la aplicación y todavía no ha dicho nada. Salúdale con naturalidad, "
            "en una sola frase corta, según la hora.)")
_FACT = re.compile(r"^\W*dato\s*:\s*(.+)$", re.I)
_PTT_VK = {"AltRight": 0xA5, "F9": 0x78, "CapsLock": 0x14}


# Temporizadores: viven en el servidor y también se persisten en SQLite (kind='timer') para sobrevivir reinicios.
_open: list["Session"] = []
_timers: set[asyncio.Task] = set()
_active_timer_rids: set[int] = set()
_missed: list[actions.Request] = []


def _start_timer(req: actions.Request, *, rid: int | None = None):
    if rid is None:
        due_ts = time.time() + float(req.target["seconds"])
        rid = store.add_reminder(due_ts, req.target.get("label") or req.detail, kind="timer")
    _active_timer_rids.add(rid)
    task = asyncio.create_task(_run_timer(req, rid))
    _timers.add(task)
    task.add_done_callback(_timers.discard)


async def _run_timer(req: actions.Request, rid: int | None = None):
    try:
        await asyncio.sleep(max(0.0, float(req.target["seconds"])))
        if rid is not None:
            store.mark_reminder_done(rid)
        s = next((x for x in reversed(_open) if not x.closed), None)
        if s is None:
            _missed.append(req)
        else:
            await s._timer_done(req)
    finally:
        if rid is not None:
            _active_timer_rids.discard(rid)


def tidy_facts(text: str, before: int) -> list[str] | None:
    """La lista ordenada que devolvió el modelo, o None si no es de fiar (vacía, demasiado corta o más larga)."""
    facts = []
    for line in re.sub(r"\[[^\]]*\]", "", text).splitlines():
        m = _FACT.match(line.strip())
        if m:
            fact = m.group(1).strip().strip("«»\"' ").rstrip(".")
            if 8 <= len(fact) <= 200 and not _PRIVATE.search(fact) and fact.lower() not in (f.lower() for f in facts):
                facts.append(fact)
    if not facts or len(facts) > before or len(facts) < max(3, before * 0.4):
        return None
    return facts


def split_summary(text: str) -> tuple[str, list[str]]:
    """El resumen de un tramo de conversación y los datos duraderos (líneas «DATO: …») que el modelo sacó de él.
    Un dato que parece privado (números largos, claves, documentos) no se guarda."""
    summary, facts = [], []
    for line in re.sub(r"\[[^\]]*\]", "", text).splitlines():
        m = _FACT.match(line.strip())
        if m:
            fact = m.group(1).strip().strip("«»\"' ")
            if 8 <= len(fact) <= 200 and not _PRIVATE.search(fact) and len(facts) < 3:
                facts.append(fact)
        elif line.strip():
            summary.append(line.strip())
    return " ".join(summary).strip(), facts


class Session(LiveMixin):
    remote = False                          # (también en las sesiones a medio construir de las pruebas)

    def __init__(self, ws, persona: dict, transcriber, *, remote: bool = False):
        self.ws, self.base_persona, self.stt = ws, persona, transcriber
        self.remote = remote                # un teléfono emparejado (Modo En Casa): conversa, sin acciones en la PC
        self.vad = StreamingVAD()
        self._screen_vad = StreamingVAD()
        self._pcm_buf = bytearray()
        self.pcm = np.zeros(0, dtype=np.int16)
        self.preroll: deque = deque(maxlen=PREROLL_FRAMES)
        self.in_speech = False
        self.run = self.silence = self.speech_frames = 0
        self.utter: list[np.ndarray] = []
        self.voiced: list[np.ndarray] = []             # de esa frase, solo las tramas con voz (para reconocerla)
        self.early_stt: asyncio.Future | None = None

        self.turn: asyncio.Task | None = None
        self.phase = "idle"               # idle | stt | llm | audio
        self.turn_audio: np.ndarray | None = None
        self.turn_text: str | None = None
        self.carry_audio: np.ndarray | None = None   # lo que dijo antes de una pausa, aún sin transcribir
        self.carry_text = ""                         # ídem, ya transcrito
        self.sent_sentences: list[str] = []
        self.frames: dict[str, tuple[str, float, str, str]] = {}   # origen → (JPEG base64, cuándo llegó, qué es, título)
        self.ear = screen_audio.ScreenEar(transcriber)            # el sonido de la pantalla compartida, transcrito

        self.anchor = store.anchor(HISTORY_KEEP)           # primer mensaje del historial que se envía al LLM
        self.watch = False                                 # mirada en vivo (la activa la interfaz)
        self.watcher: asyncio.Task | None = None
        self.clips: dict[str, deque] = {}                  # origen → últimas imágenes espaciadas (jpeg, cuándo, qué, título)
        self.motion: dict[str, float] = {}                 # origen → mayor cambio visto desde la última mirada
        self.comments: deque = deque(maxlen=3)             # lo último que comentó por su cuenta (para no repetirse)
        self.last_talk = time.monotonic()                  # última vez que alguien habló
        self.last_poke = -1e9                               # último comentario de un toque o una mirada
        self.last_game = -1e9                               # último comentario de una partida
        self._game_wait: asyncio.Task | None = None         # un suceso importante esperando a que nadie hable
        self.last_comment = 0.0
        self.summary_retry = 0.0

        self.client_playing = False
        self.play_started = 0.0
        self.audio_bytes = 0
        self.state = "idle"
        self.emotion = "neutral"
        self._send_lock = asyncio.Lock()
        self.closed = False
        self.pending: dict[str, actions.Request] = {}     # acciones esperando permiso (id → petición)
        self.side: set[asyncio.Task] = set()               # temporizadores y respuestas tras una acción
        # «Solo si la nombras» (companion/byname.py) y «Reconocer tu voz» (companion/voiceprint.py): hasta cuándo se le
        # responde sin nombrarla, si su última respuesta venía de ahí, si «por su nombre» estaba activo la última vez
        # que se miró (para avisar cuando empieza o acaba una llamada) y qué filtros hay (por su nombre, por tu voz).
        self.name_until, self.name_reply, self.name_was = 0.0, False, False
        self._gate_at, self._gate_on = -1e9, (False, False)
        self.enrolling: list[np.ndarray] | None = None     # grabando tu voz: las frases que ya dijiste
        self._enroll_id = 0
        self._later_lock = asyncio.Lock()                  # serializa avisos diferidos (temporizadores/recordatorios)
        self.outcomes: list[str] = []                      # cómo acabaron sus acciones; van con el siguiente mensaje
        self.confirms: dict[str, asyncio.Future] = {}      # pasos delicados del control esperando un «sí»
        self.controlling: dict | None = None               # la tarea de ratón y teclado en curso
        self.control_stop = False
        self._mcp_tools: list[dict] = []                   # herramientas MCP descubiertas en servidores locales
        # Gemini Live API (sesión bidireccional directa: oído + cerebro + visión + voz)
        self.live: gemini_live.GeminiLiveClient | None = None
        self.live_task: asyncio.Task | None = None
        self._live_lock = asyncio.Lock()
        self._live_factory = None                          # inyectable en pruebas
        self._live_frame_at = 0.0
        self._live_sentence_id = 0
        self._live_turn_open = False
        self._live_in_tool = False
        self._live_discard_audio = False
        self._live_observing = False
        self._live_gesture: str | None = None
        self._live_pcm_buf = bytearray()
        self._live_in_buf: list[str] = []
        self._live_out_buf: list[str] = []
        self._live_user = False                            # el turno lo empezó el usuario (texto o micrófono)
        self._live_screen_at = 0.0                         # último sonido de la pantalla enviado a Gemini
        self._live_mixed = False                           # en este turno pudo hablar la pantalla, no el usuario
        self._live_emo = ""                                # «tool»: la dio `expresar` · «guess»: deducida del texto
        self._live_ctx_at = 0.0                            # última vez que se le pasó la hora y el ánimo
        self._live_resume_handle: str | None = None        # token de reanudación de Gemini Live (rotación sin perder hilo)
        self._mem_task: asyncio.Task | None = None         # tarea de resumen/orden en nube sin bloquear ni cortar voz
        self._ptt_enabled = False
        self._ptt_key = "AltRight"
        self._ptt_task: asyncio.Task | None = None
        self._briefed = False
        self._last_thought = float("-inf")                 # último pensamiento enseñado en la burbuja

    # ------------------------------------------------------------ envío
    async def send_json(self, data: dict):
        if self.closed:
            return
        try:
            async with self._send_lock:
                await self.ws.send_text(json.dumps(data, ensure_ascii=False))
        except Exception:  # noqa: BLE001  (la ventana se cerró)
            self.closed = True

    async def send_bytes(self, data: bytes):
        if self.closed:
            return
        try:
            async with self._send_lock:
                await self.ws.send_bytes(data)
        except Exception:  # noqa: BLE001
            self.closed = True

    async def set_state(self, value: str):
        if value != self.state:
            self.state = value
            await self.send_json({"type": "state", "value": value})

    # ------------------------------------------------------------ entrada
    async def on_message(self, data: dict):
        kind = data.get("type")
        if kind == "text":
            text = str(data.get("text", "")).strip()[:2000]
            if text:
                if self._is_live():
                    await self._live_send_text(text, show_user=True)
                    return
                await self.interrupt()
                self.turn = asyncio.create_task(self._guard(self._run_turn(text)))
        elif kind == "start":
            # Aparte: el resumen de la mañana puede esperar un poco al tiempo y al calendario, y este bucle es también
            # el que recibe el audio. Con los de `side`, para que cerrar la ventana lo cancele.
            self._spawn(self._guard(self._greet()))
        elif kind == "ptt_config":
            self._set_ptt(bool(data.get("enabled")), str(data.get("key") or "AltRight"))
        elif kind == "game":
            await self._start_game(str(data.get("game") or ""), str(data.get("choice") or ""))
        elif kind in ("touch", "look"):
            await self._poke(kind, str(data.get("zone") or data.get("kind") or ""), int(data.get("level") or 0))
        elif kind == "interrupt":
            if self._is_live():
                self._live_discard_audio = True
                self._live_turn_open = False
                self.client_playing = False
                self._live_out_buf.clear()
                cancel_fn = getattr(self.live, "cancel_response", None) if self.live else None
                if callable(cancel_fn):
                    try:
                        await cancel_fn()
                    except Exception:  # noqa: BLE001
                        pass
                await self.send_json({"type": "interrupt"})
                await self.set_state("idle")
                return
            await self.interrupt()
            self.carry_text = ""
            self.carry_audio = None
            await self.set_state("idle")
        elif kind == "frame":
            # Última imagen de la cámara o de la pantalla. Solo se guarda la más reciente, en memoria.
            source, jpeg = data.get("source"), data.get("jpeg")
            if source in FRAME_SOURCES and isinstance(jpeg, str) and jpeg.startswith("/9j/") and len(jpeg) <= FRAME_MAX_B64:
                # De la pantalla se sabe además si es entera o una sola ventana (y su título, que es texto ajeno).
                window = source == "screen" and data.get("surface") == "window"
                name = _TITLE_JUNK.sub(" ", str(data.get("name") or "")).strip()[:80] if window else ""
                now = time.monotonic()
                frame = (jpeg, now, "window" if window else source, name)
                first = source not in self.frames
                self.frames[source] = frame
                clip = self.clips.setdefault(source, deque(maxlen=CLIP_FRAMES))
                if not clip or now - clip[-1][1] >= CLIP_STEP:
                    # Para la mirada en vivo se guarda la copia pequeña, si vino: se lee mucho más rápido.
                    thumb = data.get("thumb")
                    small = isinstance(thumb, str) and thumb.startswith("/9j/") and len(thumb) <= FRAME_MAX_B64
                    clip.append((thumb, *frame[1:]) if small else frame)
                try:
                    delta = 1.0 if first else min(1.0, max(0.0, float(data.get("delta") or 0)))
                except (TypeError, ValueError):
                    delta = 0.0
                self.motion[source] = max(self.motion.get(source, 0.0), delta)
                if self._is_live() and self.live and self.live.connected and now - self._live_frame_at >= 1.0:
                    self._live_frame_at = now
                    self._spawn(self._live_send_image(jpeg))
        elif kind == "frame_stop":
            for box in (self.frames, self.clips, self.motion):
                box.pop(data.get("source"), None)
            if data.get("source") == "screen":
                self.ear.clear()
        elif kind == "screen_audio":
            # Solo mientras se comparte la pantalla, y nunca mientras suena Mika (el sonido de la PC trae su voz).
            if "screen" not in self.frames:
                return
            if self._is_live():
                if self.client_playing or self._live_in_tool:
                    return
                b64 = data.get("pcm")
                if not isinstance(b64, str) or not b64:
                    return
                try:
                    raw_pcm = base64.b64decode(b64, validate=True)
                except Exception:  # noqa: BLE001
                    return
                if len(raw_pcm) % 2:
                    raw_pcm = raw_pcm[:-1]
                if not raw_pcm:
                    return
                # Silencio puro no se reenvía; la música/efectos sí llegan a Gemini Live para entender lo compartido,
                # pero solo el habla humana real (StreamingVAD) activa el freno `_live_screen_at` sobre `recordar`.
                samples = np.frombuffer(raw_pcm, dtype=np.int16).astype(np.float32) / 32768.0
                rms = float(np.sqrt(np.mean(samples * samples))) if len(samples) else 0.0
                if rms < 1e-4:
                    return
                voiced = sum(
                    1 for k in range(0, len(samples) - FRAME + 1, FRAME)
                    if self._screen_vad.prob(samples[k:k + FRAME]) >= 0.42
                )
                if voiced >= 2:
                    self._live_screen_at = time.monotonic()
                client = await self._ensure_live()
                if client:
                    try:
                        for i in range(0, len(raw_pcm), 3200):
                            await client.send_audio(raw_pcm[i:i + 3200])
                    except gemini_live.GeminiLiveError as e:
                        log.warning("Gemini Live screen_audio error: %s", e)
                return
            audio = screen_audio.decode(data.get("pcm"))
            if audio is None:
                return
            if getattr(self.stt, "device", None) != "cuda":
                # En el procesador, Whisper tarda más que el propio sonido y frenaría lo que dice el usuario.
                if not self.ear.told:
                    self.ear.told = True
                    await self.send_json({"type": "notice", "message": "Para escuchar el sonido de la pantalla hace falta "
                                          "que el oído use la tarjeta NVIDIA; en esta PC solo ve la imagen."})
                return
            if self.client_playing:
                self.ear.drop_buffer()
                return
            self.ear.feed(audio)
            self.ear.maybe_transcribe(can_wait=self.in_speech or self.phase == "stt")
        elif kind == "screen_audio_stop":
            self.ear.clear()
        elif kind == "watch":
            self.watch = bool(data.get("on"))
        elif kind == "action_answer":
            # Solo la interfaz (o la voz del usuario, en _run_turn) aprueba una acción; el modelo no puede.
            answer = data.get("answer")
            fut = self.confirms.pop(str(data.get("id", "")), None)
            if fut is not None:                     # un paso delicado del control de una ventana
                if not fut.done():
                    fut.set_result(answer in ("allow", "always"))
                return
            req = self.pending.pop(str(data.get("id", "")), None)
            if req and answer in ("allow", "always", "deny"):
                await self._answer(req, answer)
        elif kind == "control_stop":
            self.control_stop = True
        elif kind == "voice_enroll":
            await self._enroll_start(bool(data.get("on")))
        elif kind == "playback_end":
            self.last_talk = time.monotonic()
            self.client_playing = False
            if self.name_reply:                       # tras contestar a quien la nombró, un rato para seguir hablando
                self.name_until, self.name_reply = time.monotonic() + byname.FOLLOW_S, False
            if not self.turn_running and not self.in_speech:
                await self.set_state("idle")

    async def on_audio(self, data: bytes):
        if len(data) % 2:
            data = data[:-1]
        if self._is_live():
            if self.client_playing and self.play_started and time.monotonic() - self.play_started > 45.0:
                self.client_playing = False       # red de seguridad si la interfaz no avisó del fin del audio
            if self._live_in_tool or (self.client_playing and not settings.barge_in):
                self._live_pcm_buf.clear()
                return
            self._live_pcm_buf.extend(data)
            if len(self._live_pcm_buf) < 3072:       # ~96 ms a 16 kHz mono 16-bit (reduce 3x la carga de tramas WS)
                return
            chunk = bytes(self._live_pcm_buf)
            self._live_pcm_buf.clear()
            client = await self._ensure_live()
            if client:
                try:
                    await client.send_audio(chunk)
                except gemini_live.GeminiLiveError as e:
                    log.warning("Gemini Live audio error: %s", e)
            return
        self._pcm_buf.extend(data)
        frame_bytes = FRAME * 2
        while len(self._pcm_buf) >= frame_bytes:
            raw_frame = bytes(self._pcm_buf[:frame_bytes])
            del self._pcm_buf[:frame_bytes]
            frame = np.frombuffer(raw_frame, dtype=np.int16)
            await self._frame(frame.astype(np.float32) / 32768.0)

    async def _frame(self, frame: np.ndarray):
        p = self.vad.prob(frame)
        if self.client_playing and time.monotonic() > self.play_started + self.audio_bytes / 48000 + 1.5:
            self.client_playing = False       # red de seguridad si la interfaz no avisó del fin del audio

        if not self.in_speech:
            self.preroll.append((frame, p))
            # Con «solo si la nombras», una voz cualquiera no la corta. Con «reconocer tu voz» sí se escucha: si es la
            # tuya la corta (y su propia voz, que se cuela por los altavoces, no lo es).
            if self.client_playing and (not settings.barge_in or (await self._gates())[0]):
                self.run = 0
                return
            if self.client_playing:           # mientras ella habla se exige voz clara y sostenida
                self.run = self.run + 1 if p >= BARGE_THR else max(0, self.run - 1)
                need = BARGE_FRAMES
            else:
                self.run = self.run + 1 if p >= START_THR else 0
                need = START_FRAMES
            if self.run >= need:
                self.in_speech = True
                self.utter, self.voiced = self._speech_start()
                self.preroll.clear()
                self.speech_frames, self.silence, self.run = self.run, 0, 0
                if self.enrolling is not None:
                    await self.set_state("listening")
                elif not any(await self._gates()):   # con un filtro, nada cambia hasta saber si es para ella
                    await self.interrupt()
                    await self.set_state("listening")
            return

        self.utter.append(frame)
        if p >= END_THR:
            self.voiced.append(frame)
            self.silence = 0
            self.speech_frames += 1
            self.early_stt = None             # siguió hablando: la transcripción adelantada ya no sirve
        else:
            self.silence += 1
            # Adelanto: solo con Whisper local cargado (en la nube cada pausa de 220 ms gastaría cuota HTTP).
            if (self.early_stt is None and self.silence * FRAME_MS >= EARLY_STT_MS and self.carry_audio is None
                    and self.speech_frames >= MIN_SPEECH_FRAMES and self.enrolling is None
                    and getattr(self.stt, "engine", "local") == "local"
                    and getattr(self.stt, "model", None) is not None):
                self.early_stt = asyncio.get_running_loop().run_in_executor(
                    None, self.stt.transcribe, np.concatenate(self.utter))
        if self.silence * FRAME_MS >= settings.end_silence_ms or len(self.utter) * FRAME_MS > MAX_UTTERANCE_MS:
            self.in_speech = False
            self.last_talk = time.monotonic()
            audio, frames, self.utter = np.concatenate(self.utter), self.speech_frames, []
            voiced, self.voiced = (np.concatenate(self.voiced) if self.voiced else audio[:0]), []
            early, self.early_stt = self.early_stt, None
            if self.enrolling is not None:        # grabando tu voz: lo que lees no es para contestar
                self._spawn(self._enroll_take(voiced))
                return
            gate = any(await self._gates())
            if frames < MIN_SPEECH_FRAMES and self.carry_audio is None and not self.carry_text:
                if not (gate and self.busy):
                    await self.set_state("idle")
                return
            if gate:                              # se mira aparte: lo que esté haciendo sigue si no es para ella
                self._spawn(self._guard(self._gated_turn(audio, early, voiced)))
                return
            self.turn = asyncio.create_task(self._guard(self._voice_turn(audio, early)))

    def _speech_start(self) -> tuple[list[np.ndarray], list[np.ndarray]]:
        """Tramas guardadas desde donde de verdad empezó a hablar (no solo desde que se confirmó la voz),
        para no perder las primeras palabras, sobre todo al interrumpir; y de ellas, las que tienen voz."""
        items = list(self.preroll)
        start, gap = len(items) - 1, 0
        for i in range(len(items) - 1, -1, -1):
            if items[i][1] >= END_THR:
                start, gap = i, 0
            else:
                gap += 1
                if gap > PREROLL_GAP:
                    break
        return [f for f, _ in items[max(0, start - PREROLL_PAD):]], [f for f, p in items[start:] if p >= END_THR]

    # ------------------------------------------------------------ turnos
    @property
    def turn_running(self) -> bool:
        return self.turn is not None and not self.turn.done()

    @property
    def busy(self) -> bool:
        return self.turn_running or self.client_playing

    async def interrupt(self):
        """Corta lo que esté pensando o diciendo. Si aún no había empezado a hablar, lo que dijo el
        usuario no se pierde: se une a lo siguiente que diga (pausas a mitad de una idea)."""
        if not self.busy:
            return
        task, self.turn = self.turn, None
        if task and not task.done():
            early = self.phase in ("stt", "llm")
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            if early:
                if self.turn_text:
                    self.carry_text = self.turn_text
                elif self.turn_audio is not None:
                    self.carry_audio = self.turn_audio
        self.phase, self.turn_text, self.turn_audio = "idle", None, None
        self.client_playing = False
        await self.send_json({"type": "interrupt"})

    async def _guard(self, coro):
        try:
            await coro
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            log.exception("Error en el turno")
            self.phase = "idle"
            await self.send_json({"type": "error", "message": "Algo falló al responder. Mira la consola del companion."})
            await self.set_state("idle")

    async def _voice_turn(self, audio: np.ndarray, early: asyncio.Future | None = None):
        if self.carry_audio is not None:
            audio = np.concatenate([self.carry_audio, np.zeros(4800, dtype=np.float32), audio])
            self.carry_audio, early = None, None
        self.phase, self.turn_audio, self.turn_text = "stt", audio, None
        await self.set_state("thinking")
        t0 = time.perf_counter()
        if early is not None:
            text = await early
        else:
            text = await asyncio.get_running_loop().run_in_executor(None, self.stt.transcribe, audio)
        log.info("STT %.2fs de espera%s (%.1fs de audio): %s", time.perf_counter() - t0,
                 " (adelantado)" if early is not None else "", len(audio) / 16000, shown(text))
        if not text and not self.carry_text:
            self.phase, self.turn_audio = "idle", None
            await self.set_state("speaking" if self.client_playing else "idle")
            return
        await self._run_turn(text, t0=t0)

    async def _gates(self) -> tuple[bool, bool]:
        """(por su nombre, por tu voz): si antes de hacer nada hay que mirar si lo que oye es para ella, con «Solo si la
        nombras» (companion/byname.py) o «Reconocer tu voz» (companion/voiceprint.py). Solo con el micrófono de esta
        PC y fuera de «En vivo» (ahí el audio va directo al proveedor). Como mucho una vez por segundo: se mira en cada
        trama de voz. En el modo «durante una llamada», avisa cuando empieza o acaba la llamada."""
        now = time.monotonic()
        if now - self._gate_at < 1.0:
            return self._gate_on
        self._gate_at = now
        if self.remote or self._is_live():
            self._gate_on = (False, False)
        else:
            self._gate_on = await asyncio.to_thread(lambda: (byname.active(), voiceprint.enabled()))
        by_name = self._gate_on[0]
        if by_name != self.name_was:
            self.name_was = by_name
            if byname.mode() == "call":
                name = self.persona["name"]
                await self.send_json({"type": "notice", "message": (
                    f"Estás en una llamada: solo contesto si me dices «{name}»." if by_name
                    else "Ya no hay llamada: vuelvo a contestar a todo.")})
        return self._gate_on

    async def _gated_turn(self, audio: np.ndarray, early: asyncio.Future | None = None,
                          voiced: np.ndarray | None = None):
        """Con un filtro encendido, antes de hacer nada se mira si la frase es para ella. Con «reconocer tu voz»,
        primero si es tu voz (unos milisegundos en el procesador: la tele no gasta Whisper); con «solo si la nombras»,
        si lleva su nombre. Justo después de hablar con ella, o mientras te contesta, no hace falta nombrarla, y las
        frases demasiado cortas para reconocer la voz valen solo entonces (o si la nombras). Si es para ella, corta lo
        que estuviera haciendo (como al interrumpirla) y responde; si no, ni se guarda."""
        t0 = time.perf_counter()
        loop = asyncio.get_running_loop()
        by_name, by_voice = await self._gates()
        following = time.monotonic() < self.name_until or (self.name_reply and self.busy)
        voiced = audio if voiced is None else voiced
        score = await loop.run_in_executor(None, voiceprint.score, voiced) if by_voice else None
        if score is not None and score < voiceprint.MATCH:
            if early is not None:                 # la transcripción adelantada ya no hace falta
                early.add_done_callback(lambda f: f.cancelled() or f.exception())
            await self._not_for_her(f"no era tu voz ({score:.2f})", len(voiced))
            return
        if early is not None:
            text = await early
        else:
            text = await loop.run_in_executor(None, self.stt.transcribe, audio)
        named = bool(text) and byname.mentions(text, self.persona["name"])
        why = ("sin palabras" if not text
               else "no la nombraste" if by_name and not (named or following)
               else "muy corta para reconocer tu voz" if by_voice and score is None and not (named or following)
               else "")
        if why:
            await self._not_for_her(why, len(audio))
            return
        how = ", ".join(x for x in ("la nombra" if named else "sigue la charla" if following else "",
                                    f"tu voz {score:.2f}" if score is not None else "") if x)
        log.info("STT %.2fs (para ella: %s; %.1fs de audio): %s", time.perf_counter() - t0, how or "sí",
                 len(audio) / 16000, shown(text))
        self.name_until, self.name_reply = time.monotonic() + byname.FOLLOW_S, True
        if self.busy:
            await self.interrupt()
        if self.carry_audio is not None:            # lo que dijo justo antes, cortado sin transcribir
            carry, self.carry_audio = self.carry_audio, None
            before = await asyncio.get_running_loop().run_in_executor(None, self.stt.transcribe, carry)
            text = f"{before} {text}".strip() if before else text
        self.turn = asyncio.current_task()         # desde aquí es el turno: interrumpirla lo corta
        await self._run_turn(text, t0=t0)

    async def _not_for_her(self, why: str, samples: int):
        """Lo que oyó no era para ella: ni se guarda ni se contesta (en el registro, solo el motivo y cuánto duró)."""
        log.info("No era para ella: %s (%.1fs)", why, samples / 16000)
        if not self.busy and not self.in_speech:
            await self.set_state("idle")

    # ------------------------------------------------------------ grabar tu voz (companion/voiceprint.py)
    async def _enroll_start(self, on: bool):
        """Ajustes › Micrófono › Reconocer tu voz › «Grabar mi voz»: las siguientes frases que digas (las que enseña la
        interfaz) son para tu huella, no para contestar. Solo con el micrófono de esta PC y fuera de «En vivo»."""
        self._enroll_id += 1
        if not on:
            self.enrolling = None
            return
        why = ("Tu voz se graba en la PC, no desde el teléfono." if self.remote
               else "Sal del modo «En vivo» para grabar tu voz." if self._is_live()
               else "Primero descarga el modelo." if not (voiceprint.files_present() and voiceprint.runtime_ok())
               else "")
        if why:
            self.enrolling = None
            await self.send_json({"type": "voice_enroll", "error": why})
            return
        await self.interrupt()
        self.carry_text, self.carry_audio, self.enrolling = "", None, []
        await self.set_state("idle")
        await self.send_json({"type": "voice_enroll", "step": 0, "of": voiceprint.ENROLL_PHRASES})
        self._spawn(self._enroll_expire(self._enroll_id))

    async def _enroll_expire(self, ident: int):
        """Si a los pocos minutos no ha terminado (se cerró Ajustes, se fue), deja de grabar: lo siguiente que digas
        vuelve a ser para ella."""
        await asyncio.sleep(ENROLL_TIMEOUT_S)
        if self.enrolling is not None and self._enroll_id == ident:
            self.enrolling = None
            await self.send_json({"type": "voice_enroll", "error": "Se acabó el tiempo: vuelve a pulsar «Grabar mi voz»."})

    async def _enroll_take(self, voiced: np.ndarray):
        """Una frase leída al grabar tu voz. Con las cuatro, se calcula tu huella (en otro hilo) y se guarda cifrada."""
        if self.enrolling is None:
            return
        total = voiceprint.ENROLL_PHRASES
        if len(voiced) < voiceprint.MIN_ENROLL_S * voiceprint.SR:
            await self.send_json({"type": "voice_enroll", "step": len(self.enrolling), "of": total, "short": True})
            await self.set_state("idle")
            return
        self.enrolling.append(voiced)
        if len(self.enrolling) < total:
            await self.send_json({"type": "voice_enroll", "step": len(self.enrolling), "of": total})
            await self.set_state("idle")
            return
        samples, self.enrolling = self.enrolling, None
        await self.send_json({"type": "voice_enroll", "step": total, "of": total})     # «guardando tu voz…»
        await self.set_state("thinking")
        try:
            await asyncio.get_running_loop().run_in_executor(None, voiceprint.enroll, samples)
        except ValueError as e:
            await self.send_json({"type": "voice_enroll", "error": str(e)})
        except Exception as e:  # noqa: BLE001  (el modelo no cargó, falta memoria…)
            log.warning("No pude calcular la huella de voz: %s", type(e).__name__)
            await self.send_json({"type": "voice_enroll", "error": "No pude guardar tu voz. Mira la consola del companion."})
        else:
            self._gate_at = -1e9                  # el filtro vale desde la siguiente frase
            await self.send_json({"type": "voice_enroll", "done": True})
        await self.set_state("idle")

    async def _run_turn(self, text: str | None, instruction: str | None = None, t0: float | None = None):
        t0 = t0 or time.perf_counter()
        msg_id = None
        said = re.sub(r"[^\w\s]", " ", actions._plain(text)).strip() if text is not None else ""
        if self.controlling and said and actions.SAID_STOP.match(said) and len(said.split()) <= 4:
            self.control_stop = True                         # «para» detiene el control de la ventana
            await self.send_json({"type": "user_text", "text": text})
            self.phase, self.turn_text, self.turn_audio = "idle", None, None
            if not self.client_playing:
                await self.set_state("idle")
            return
        if text is not None and (self.pending or self.confirms):
            verdict = "allow" if actions.SAID_YES.match(said) else "deny" if actions.SAID_NO.match(said) else None
            if verdict and len(said.split()) <= 4:          # «sí» o «no» responde a la tarjeta, no va al modelo
                await self.send_json({"type": "user_text", "text": text})
                for cid, fut in list(self.confirms.items()):
                    self.confirms.pop(cid, None)
                    if not fut.done():
                        fut.set_result(verdict == "allow")
                for req in list(self.pending.values()):
                    self.pending.pop(req.id, None)
                    await self._answer(req, verdict)
                self.phase, self.turn_text, self.turn_audio = "idle", None, None
                if not self.client_playing:
                    await self.set_state("idle")
                return
        meaning_prep = None
        if text is not None:
            if self.carry_text:
                text, self.carry_text = f"{self.carry_text} {text}".strip(), ""
            msg_id = store.add_message("user", text)
            await self.send_json({"type": "user_text", "text": text})
            # Memoria por significado: su mensaje se convierte en vector (otro hilo, unos ms) mientras se decide lo demás.
            meaning_prep = asyncio.create_task(meaning.prepare(text, self._ignore_names()))
        self.turn_text, self.phase, self.sent_sentences = text, "llm", []
        await self.set_state("thinking")

        # Lo que el usuario comparte en este momento (cámara, pantalla): solo imágenes recientes.
        now = time.monotonic()
        images = [llm.Image(kind, jpeg, name) for jpeg, at, kind, name in
                  (self.frames[src] for src in FRAME_SOURCES if src in self.frames)
                  if now - at <= FRAME_MAX_AGE] if text is not None else []
        heard = self._heard() if text is not None else ""
        guessed = await actions.guess_async(text) if text is not None else None
        # «¿Puedes bailar?», «salta», «duérmete» o minijuegos («piedra papel o tijera»):
        self.asked_gesture = play.guess(text) if text is not None else None
        photo_asked = play.guess_photo(text) if text is not None and not guessed else False   # «mándame una foto tuya»
        game_req = play.guess_game(text) if text is not None and not guessed else None
        if game_req == "rps":
            pick, uchoice, outcome, g_instr = games.play_rps(None, user_name=settings.user_name)
            await self.send_json({"type": "rps", "pick": pick, "user": uchoice, "outcome": outcome})
            instruction = g_instr
        elif game_req:
            instruction = games.game_instruction(game_req, user_name=settings.user_name, has_vision=bool(images)) or instruction
        if guessed and guessed[0] == "controlar":
            # La tarea va con tus palabras tal cual (con acentos y entera): el reconocedor la simplifica.
            guessed = ("controlar", [guessed[1][0], text.strip()[:200]])
        elif not guessed and text is not None and self._recent_app() and actions.follow_up(text):
            # «Abre Apple Music» y luego «pon La Barca»: es para la aplicación que acaba de abrir.
            guessed = ("controlar", [self._recent_app(), text.strip()[:200]])
        if meaning_prep is not None:
            try:
                await asyncio.wait_for(meaning_prep, 0.5)
            except asyncio.TimeoutError:
                pass                                # sin vector a tiempo: este turno busca solo por palabras
        if guessed and not self.actions_on():                 # orden clara pero sin acciones: que no diga que lo hará
            off = ("desde el teléfono no puede hacer acciones en la PC" if self.remote
                   else "las acciones en la PC están apagadas en Ajustes" if not actions.config()["enabled"]
                   else "el modelo local que usa ahora es demasiado pequeño para hacer acciones")
            messages, guessed = self._messages(instruction, refuse=off, photo=photo_asked), None
        else:
            messages = self._messages(instruction, hint=guessed, photo=photo_asked)
        self.last_talk = time.monotonic()

        parser = TagStream()
        queue: asyncio.Queue = asyncio.Queue()
        speaker = asyncio.create_task(self._speak(queue, t0))
        failure: str | None = None
        thought = ""
        try:
            async for piece in llm.stream_chat(messages, sampling_for(self.persona), images):
                for sentence in parser.feed(piece):
                    await queue.put(sentence)
                thought = await self._think(parser.take_thought()) or thought
            for sentence in parser.flush():
                await queue.put(sentence)
            thought = await self._think(parser.take_thought()) or thought
            await queue.put(None)
            await speaker
        except asyncio.CancelledError:
            speaker.cancel()
            await asyncio.gather(speaker, return_exceptions=True)
            self._save_partial(msg_id)
            raise
        except llm.LLMError as e:
            speaker.cancel()
            await asyncio.gather(speaker, return_exceptions=True)
            failure = str(e)

        for notice in llm.pop_notices():              # p. ej. cambio de modelo por cuota agotada
            await self.send_json({"type": "notice", "message": notice})
        if failure:
            self._save_partial(msg_id)
            await self.send_json({"type": "error", "message": failure})
        else:
            full = " ".join(parser.spoken)
            photo = self._photo(parser) if photo_asked else None
            if photo:                                  # la interfaz la hace cuando termine de hablar (web/js/fotos.js)
                await self.send_json({"type": "photo", **photo})
            if full:
                # Las acciones pedidas se guardan con la respuesta: si no, el historial le enseña al modelo
                # (sobre todo a uno pequeño) que nunca escribe esas etiquetas, y deja de pedirlas.
                said = [guessed, *[a for a in parser.actions if guessed is None or a[0] != guessed[0]]] if guessed else parser.actions
                asked = "".join(f"[accion: {' | '.join([n, *a])}] " for n, a in said[:actions.MAX_PER_REPLY])
                # El pensamiento enseñado y la foto, también: es lo que le recuerda al modelo que puede hacerlo.
                kept = (f" [pensar: {thought}]" if thought else "") + \
                    (f" [foto: {photo['pose']} | {photo['scene']}]" if photo else "")
                store.add_message("assistant", (asked if text is not None and self.actions_on() else "") + full + kept,
                                  self.emotion)
            for fact in parser.memories:
                store.add_memory(fact)
            await self.send_json({"type": "reply_end", "text": full, "mood": self._rest()})
            # Acciones: solo las que pide en respuesta a un mensaje del usuario (no al saludar, ni al mirar la
            # pantalla por su cuenta, ni al contar el resultado de otra acción).
            # Una orden clara del usuario manda sobre lo que interprete el modelo (que a veces olvida la etiqueta o
            # pide otra cosa); el modelo solo añade acciones de otro tipo. Los fallos de una suposición no se avisan.
            wanted = parser.actions
            if guessed:
                wanted = [guessed, *[a for a in parser.actions if actions._plain(a[0]).replace(" ", "_") != guessed[0]]]
            if text is not None and wanted and self.actions_on():
                # Tu orden basta como autorización. Excepción: si compartías la pantalla o la cámara, una acción que
                # no sale claramente de tus palabras (la eligió el modelo) pregunta, porque podría venir de un texto
                # que se veía en la imagen.
                trusted = {guessed[0]} if guessed else set()
                if not images and not heard:          # lo oído en la pantalla tampoco es una orden suya
                    trusted |= {actions._plain(n).replace(" ", "_") for n, _ in wanted}
                await self._ask(wanted[:actions.MAX_PER_REPLY], quiet=not parser.actions, trusted=trusted)
        self.phase, self.turn_text, self.turn_audio = "idle", None, None
        if not self.client_playing:
            await self.set_state("idle")

    # ------------------------------------------------------------ acciones en la PC (con permiso)
    def actions_on(self) -> bool:
        return not self.remote and actions.config()["enabled"] and llm.can_act()

    async def load_mcp(self):
        """Las herramientas MCP van en el prompt (también fuera de En vivo, que antes nunca las veía)."""
        if self.remote or not mcp_client.config()["enabled"]:
            self._mcp_tools = []
            return
        try:
            self._mcp_tools = await mcp_client.list_tools()
        except Exception:  # noqa: BLE001  (un servidor MCP caído no frena la conversación)
            self._mcp_tools = []

    async def _ask(self, wanted: list[tuple[str, list[str]]], quiet: bool = False, trusted: set[str] | None = None,
                   card: bool = False):
        """`card`: siempre con tarjeta (la orden pudo venir del sonido de la pantalla, no del usuario)."""
        # Si el modelo pidió `abrir_app` y enseguida `controlar` sobre la misma aplicación, basta `controlar`
        # (que ya la abre primero y espera a que cargue su ventana, sin lanzarla dos veces ni fallar por carrera).
        ctrl_apps = {actions._plain(a[0]) for n, a in wanted if actions._plain(n).replace(" ", "_") == "controlar" and a}
        deduped = [
            (n, a) for n, a in wanted
            if not (actions._plain(n).replace(" ", "_") == "abrir_app" and a and actions._plain(a[0]) in ctrl_apps)
        ]
        failed = []
        for name, args in deduped:
            norm_name = actions._plain(name).replace(" ", "_")
            req = None
            try:
                req = await actions.prepare_async(name, args)
            except actions.ActionError as e:
                if norm_name == "controlar" and len(args) >= 2:
                    try:
                        app_req = await actions.prepare_async("abrir_app", [args[0]])
                        task_txt = re.sub(r"[\r\n\t]+", " ", args[1]).strip()[:200]
                        app_label = app_req.target["app"]["name"]
                        req = actions.Request(
                            "controlar", [args[0], task_txt], actions.CATALOG["controlar"]["title"],
                            f"Abrir {app_label} y usarla para: {task_txt}",
                            {"open_first": app_req, "app_query": args[0], "task": task_txt},
                        )
                    except actions.ActionError:
                        pass
                if req is None:
                    failed.append((name, str(e)))
                    log.info("Acción %s %s no se puede hacer: %s", name, args, e)
                    continue
            except Exception as e:  # noqa: BLE001
                failed.append((name, "no pude prepararla"))
                log.warning("Acción %s %s falló al prepararla: %s", name, args, e)
                continue
            if req.name == "controlar" and not llm.can_control():
                failed.append((name, f"el modelo local {llm.local_model()} es demasiado pequeño para manejar ventanas; "
                                     "con Gemma 4 E4B o el cerebro en la nube sí puedo"))
                continue
            if req.name == "controlar" and self.controlling:
                failed.append((name, "ya estoy usando otra ventana; espera a que termine o dile «para»"))
                continue
            force_card = card or (req.name == "mcp" and not req.target.get("read_only"))
            if force_card:
                self.pending[req.id] = req
                await self.send_json({"type": "action_request", **req.public(is_cloud=settings.is_cloud,
                                                                              provider=profile.public_cloud()["name"])})
            elif actions.config()["full"]:
                await self._execute(req, "acceso total")
            elif not actions.config()["ask"] and req.name in (trusted or set()):
                await self._execute(req, "por tu orden")
            elif req.name in actions.always():
                await self._execute(req, "siempre")
            else:
                self.pending[req.id] = req
                await self.send_json({"type": "action_request", **req.public(is_cloud=settings.is_cloud,
                                                                              provider=profile.public_cloud()["name"])})
        if failed and not quiet:
            why = "; ".join(f"{n}: {e}" for n, e in failed)
            self._later(ACTION_FAILED.format(user=settings.user_name, what=why))

    async def _answer(self, req: actions.Request, answer: str):
        if answer == "deny":
            actions.record(req, "negada", "")
            self.outcomes.append(f"{settings.user_name} no aprobó «{req.detail}»: no se hizo")
            await self.send_json({"type": "action_done", "id": req.id, "ok": False, "text": f"No se hizo: {req.detail}"})
            return
        if answer == "always":
            actions.save(add_always=req.name)
        await self._execute(req, "siempre" if answer == "always" else "permitida")

    async def _execute(self, req: actions.Request, decision: str):
        if req.name == "controlar":                        # tarea de varios pasos: va aparte, sin frenar la charla
            actions.record(req, decision, "empieza")
            await self.send_json({"type": "action_done", "id": req.id, "ok": True, "text": "Empieza: lo verás en el aviso de arriba."})
            if "open_first" in req.target:
                self._spawn(self._open_and_control(req, decision))
            else:
                self._spawn(self._control(req))
            return
        try:
            result = await actions.run_async(req)
        except Exception as e:  # noqa: BLE001
            result = f"falló ({type(e).__name__}: {str(e)[:120]})"
            actions.record(req, decision, result)
            self.outcomes.append(f"«{req.detail}» falló")
            await self.send_json({"type": "action_done", "id": req.id, "ok": False, "text": f"{req.detail}: {result}"})
            self._later(ACTION_FAILED.format(user=settings.user_name, what=f"{req.detail}: {result}"))
            return
        actions.record(req, decision, result)
        if req.name == "abrir_app" and isinstance(req.target.get("app"), dict):
            self.last_app = (req.target["app"].get("name", ""), time.monotonic())
        self.outcomes.append(f"se hizo «{req.detail}»")
        await self.send_json({"type": "action_done", "id": req.id, "ok": True, "text": result, "action": req.name})
        if req.name == "temporizador":
            _start_timer(req)
        elif req.name == "enfoque":
            from . import focus
            self._spawn(focus.control(req.target["op"], work_min=req.target.get("work_min", 25), task=req.target.get("task", "")))
        if actions.CATALOG[req.name]["report"] or req.target.get("report"):
            self._later(ACTION_RESULT.format(user=settings.user_name, title=req.detail, result=result))

    # ------------------------------------------------------------ usar una ventana con ratón y teclado
    async def _confirm(self, detail: str) -> bool:
        """Un paso delicado (Enviar, Comprar, Eliminar…, o Enter en un chat): se pregunta otra vez."""
        cid = actions.uuid.uuid4().hex[:12]
        fut = asyncio.get_running_loop().create_future()
        self.confirms[cid] = fut
        await self.send_json({"type": "action_request", "id": cid, "action": "confirmar", "confirm": True, "no_always": True,
                              "title": "Confirmar un paso", "detail": detail,
                              "note": "Este paso puede enviar, comprar, borrar o publicar algo. Solo se hace si dices que sí."})
        try:
            ok = await asyncio.wait_for(fut, CONFIRM_TTL)
        except asyncio.TimeoutError:
            ok = False
        finally:
            self.confirms.pop(cid, None)
        await self.send_json({"type": "action_done", "id": cid, "ok": ok, "text": "Confirmado." if ok else "No se hizo."})
        return ok

    def _fresh_frames(self) -> list[tuple[str, float, str, str]]:
        """Las imágenes de la cámara o la pantalla que aún cuentan como «lo que ve ahora» (FRAME_MAX_AGE)."""
        now = time.monotonic()
        return [f for f in self.frames.values() if now - f[1] <= FRAME_MAX_AGE]

    def _heard(self) -> str:
        """Lo que se oyó hace poco en el sonido de la pantalla compartida ('' si no se comparte o no se oye nada)."""
        return self.ear.recent() if "screen" in self.frames else ""

    def _sharing_screen(self) -> bool:
        """¿El usuario está compartiendo la pantalla ahora? Entonces el control puede mirar la ventana que maneja."""
        f = self.frames.get("screen")
        return bool(f) and time.monotonic() - f[1] < 15

    async def _open_and_control(self, req: actions.Request, decision: str):
        """Abre primero la aplicación pedida, espera hasta 12 s a que aparezca su ventana y ejecuta `controlar`."""
        app_req = req.target["open_first"]
        app_query = req.target["app_query"]
        task_txt = req.target["task"]
        self.control_stop = False
        self.controlling = {"app": app_query, "task": task_txt, "opening": True}
        handed_off = False
        try:
            try:
                res_open = await actions.run_async(app_req)
                actions.record(app_req, decision, res_open)
            except Exception as e:  # noqa: BLE001
                why = f"no pude abrir {app_query} ({e})"
                await self.send_json({"type": "control_end", "ok": False, "text": why})
                self._later(ACTION_FAILED.format(user=settings.user_name, what=why))
                return
            ready_req = None
            for _ in range(24):
                if self.closed or self.control_stop:
                    return
                await asyncio.sleep(0.5)
                try:
                    ready_req = await actions.prepare_async("controlar", [app_query, task_txt])
                    break
                except actions.ActionError:
                    continue
            if ready_req is None:
                why = f"abrí {app_req.target['app']['name']}, pero su ventana tardó demasiado en cargar"
                actions.log_entry("controlar", req.detail, "sin terminar", why)
                await self.send_json({"type": "control_end", "ok": False, "text": why})
                self._later(ACTION_FAILED.format(user=settings.user_name, what=why))
                return
            req.target["window"] = ready_req.target["window"]
            req.detail = ready_req.detail
            handed_off = True
            await self._control(req)
        finally:
            if not handed_off:
                self.controlling = None

    async def _control(self, req: actions.Request):
        from . import control_task                  # el bucle de pasos vive en control_task.py
        await control_task.run(self, req)

    async def _timer_done(self, req: actions.Request, late: bool = False):
        if late:
            await asyncio.sleep(1.5)          # que la interfaz reciba antes su saludo («hello»)
        label = req.target["label"]
        await self.send_json({"type": "notice", "message": ("Mientras la ventana estaba cerrada se acabó el temporizador" if late
                                                            else "Se acabó el temporizador") + (f": {label}." if label else ".")})
        self._later(TIMER_DONE.format(user=settings.user_name, what=req.detail))

    async def _check_reminders(self, late: bool = False):
        # Restaura temporizadores persistidos en SQLite tras un reinicio si aún les queda tiempo o avisa si vencieron
        if late:
            now_s = time.time()
            for item in store.pending_reminder_items(50):
                if item["kind"] == "timer" and item["id"] not in _active_timer_rids:
                    left = item["due_ts"] - now_s
                    if left > 1.0:
                        req = actions.Request("temporizador", [f"{int(left)}s", item["text"]], "Poner un temporizador",
                                              item["text"], {"seconds": int(left), "label": item["text"]})
                        _start_timer(req, rid=item["id"])
                    else:
                        store.mark_reminder_done(item["id"])
                        await asyncio.sleep(1.5)
                        await self.send_json({"type": "notice", "message": f"Mientras estaba cerrado se acabó el temporizador: {item['text']}."})
                        self._later(TIMER_DONE.format(user=settings.user_name, what=item["text"]))
        due = store.due_reminders()
        if not due:
            return
        if late:
            await asyncio.sleep(1.8)
        for rid, _due_ts, text in due:
            store.mark_reminder_done(rid)
            prefix = "Tenías un recordatorio pendiente" if late else "Recordatorio"
            await self.send_json({"type": "notice", "message": f"{prefix}: {text}."})
            self._later(REMINDER_DONE.format(user=settings.user_name, what=text))

    def _spawn(self, coro):
        task = asyncio.create_task(coro)
        self.side.add(task)
        task.add_done_callback(self.side.discard)

    def _later(self, instruction: str):
        """Un turno del personaje (contar un resultado, avisar del temporizador) en cuanto termine de hablar."""
        async def wait_and_say():
            async with self._later_lock:
                limit = time.monotonic() + 90
                while (
                    self.busy or self.in_speech or self.state != "idle"
                    or (self._is_live() and (self._live_turn_open or self._live_in_tool))
                ) and time.monotonic() < limit:
                    await asyncio.sleep(0.3)
                if (
                    not self.closed and not self.busy and not self.in_speech and self.state == "idle"
                    and not (self._is_live() and (self._live_turn_open or self._live_in_tool))
                ):
                    if self._is_live():
                        await self._live_send_text(instruction, show_user=False)
                    else:
                        self.turn = asyncio.create_task(self._guard(self._run_turn(None, instruction=instruction)))
                        await asyncio.gather(self.turn, return_exceptions=True)
        self._spawn(wait_and_say())

    async def _expire_actions(self):
        now = time.monotonic()
        for req in [r for r in self.pending.values() if now - r.created > ACTION_TTL]:
            self.pending.pop(req.id, None)
            actions.record(req, "caducada", "")
            self.outcomes.append(f"«{req.detail}» no se hizo: nadie la aprobó")
            await self.send_json({"type": "action_done", "id": req.id, "ok": False, "text": f"Caducó sin respuesta: {req.detail}"})

    @property
    def persona(self) -> dict:
        """La ficha con el nombre de la voz elegida y la personalidad elegida: si se cambian en Ajustes, cambian en
        el siguiente turno."""
        return personality.apply(profile.character(self.base_persona))

    async def prime(self) -> bool:
        """Tras cambiar de personalidad: el modelo local lee ya el prompt nuevo, si no hay nadie hablando (Ollama tiene
        una sola cola: no debe retrasar un turno)."""
        if self.closed or self.busy or self.in_speech or self.controlling:
            return False
        return await llm.prime_local(self._messages())

    def _system(self, *, live: bool = False) -> str:
        adult = adult_active(self.persona, is_cloud=settings.is_cloud, user_adult=profile.is_adult())
        past = [f"{time.strftime('%d/%m/%Y', time.localtime(ts))}: {text}" for text, ts in store.summaries(SYSTEM_SUMMARIES)]
        return build_system_prompt(self.persona, user_name=settings.user_name, memories=store.memories(), adult=adult,
                                   about=profile.describe(settings.user_name), summaries=past,
                                   actions=self.actions_on(), control=llm.can_control(), live=live,
                                   mcp_tools=self._mcp_tools, thoughts=profile.thoughts())

    # ------------------------------------------------------------ toques y miradas
    async def _poke(self, kind: str, zone: str, level: int):
        """La tocan o la miran de cerca con la cámara: a veces lo comenta en una frase (con su personalidad). Como
        mucho una cada POKE_GAP (con la nube, más espaciadas: cada una es una petición), y solo si nadie habla."""
        what = poke_text(kind, zone, level)
        now = time.monotonic()
        gap = POKE_GAP_CLOUD if settings.is_cloud else POKE_GAP
        if (not what or self.busy or self.in_speech or self.controlling or now - self.last_poke < gap
                or now - self.last_talk < 3):
            return
        self.last_poke = now
        instruction = POKE.format(user=settings.user_name, what=what)
        if getattr(self, "_is_live", lambda: False)():
            await self._live_send_text(instruction, show_user=False)
            return
        self.turn = asyncio.create_task(self._guard(self._run_turn(None, instruction=instruction)))

    # ------------------------------------------------------------ partidas (lo que cuenta el propio juego)
    def _game_free(self) -> bool:
        return not (self.busy or self.in_speech or self.controlling or self.pending or self.confirms
                    or time.monotonic() - self.last_talk < 3
                    or (self._is_live() and (self._live_turn_open or self._live_in_tool)))

    async def game_event(self, events: list):
        """Sucesos de una partida (companion/gamestate.py): a veces lo comenta en una frase. Nunca encima de nadie,
        como mucho uno cada GAME_GAP (con la nube fuera de En vivo, solo lo importante y más espaciado: cada comentario
        es una petición) y nunca con acciones: es un turno sin mensaje del usuario."""
        if self.remote or self.closed:
            return
        cloud = settings.is_cloud and not self._is_live()
        ev = gamestate.pick(events, "importante" if cloud else gamestate.config()["level"])
        if ev is None:
            return
        gap = GAME_GAP_BIG if ev.weight >= 3 else GAME_GAP_CLOUD if cloud else GAME_GAP
        if time.monotonic() - self.last_game < gap:
            return
        if self._game_free():
            await self._say_game(ev)
        elif ev.weight >= 3:
            if self._game_wait and not self._game_wait.done():
                self._game_wait.cancel()                    # solo espera el último
            self._game_wait = asyncio.create_task(self._game_later(ev))
            self.side.add(self._game_wait)
            self._game_wait.add_done_callback(self.side.discard)

    async def _game_later(self, ev):
        limit = time.monotonic() + GAME_WAIT
        while time.monotonic() < limit and not self.closed:
            await asyncio.sleep(0.5)
            if self._game_free():
                await self._say_game(ev)
                return

    async def _say_game(self, ev):
        self.last_game = time.monotonic()
        log.info("Partida (%s): %s", ev.game, ev.kind)
        instruction = GAME.format(user=settings.user_name, game=gamestate.GAMES[ev.game]["name"], what=ev.text)
        if self._is_live():
            await self._live_send_text(instruction, show_user=False)
            return
        self.turn = asyncio.create_task(self._guard(self._run_turn(None, instruction=instruction)))

    def _recent_app(self) -> str:
        """La aplicación que abrió en los últimos 10 minutos ('' si ninguna)."""
        name, at = getattr(self, "last_app", ("", 0.0))
        return name if name and time.monotonic() - at < 600 else ""

    def _rest(self) -> str:
        """La cara de reposo tras hablar: la emoción más cercana a su ánimo de ahora (companion/mood.py)."""
        return mood.public(self.persona["personality"])["emotion"]

    # ------------------------------------------------------------ memoria a largo plazo
    async def _summarize(self, *, bg_only: bool = False):
        """Resume el tramo de conversación que ya quedó fuera de la ventana de corto plazo y lo guarda como
        recuerdo. Se hace en un rato de calma; si el usuario habla, se cancela y se reintenta después."""
        rows = store.unsummarized(self.anchor)
        if len(rows) < SUMMARY_MIN:
            return
        if not bg_only:
            self.phase, self.turn_text, self.turn_audio, self.sent_sentences = "llm", None, None, []
        name = self.persona["name"]
        dialog = "\n".join(f"{settings.user_name if role == 'user' else name}: {text}" for _, role, text, _ in rows)
        known = "; ".join(store.memories(40)) or "nada todavía"
        try:
            text = await llm.complete([{"role": "user", "content": SUMMARIZE.format(
                user=settings.user_name, name=name, dialog=dialog[:12000], known=known[:2000])}], max_tokens=320)
        except llm.LLMError as e:
            log.warning("No pude resumir la conversación: %s", e)
            self.summary_retry = time.monotonic() + 300
            return
        finally:
            if not bg_only:
                self.phase = "idle"
        summary, facts = split_summary(text)
        for fact in facts:
            store.add_memory(fact)
        if len(summary) > 20:
            store.add_summary(summary[:900], rows[0][0], rows[-1][0], rows[-1][3])
            log.info("Recuerdo guardado (%d mensajes, %d datos nuevos): %s", len(rows), len(facts), shown(summary[:120]))

    async def _tidy(self, *, bg_only: bool = False):
        """Junta los recuerdos repetidos o que se contradicen en una lista limpia (se puede deshacer)."""
        facts = [it["fact"] for it in store.memory_items(400) if not it["pinned"]]
        if len(facts) < TIDY_AT:
            return
        if not bg_only:
            self.phase, self.turn_text, self.turn_audio, self.sent_sentences = "llm", None, None, []
        try:
            text = await llm.complete([{"role": "user", "content": TIDY.format(
                user=settings.user_name, name=self.persona["name"], facts="\n".join(f"- {f}" for f in facts)[:12000])}],
                max_tokens=900)
        except llm.LLMError as e:
            log.warning("No pude ordenar los recuerdos: %s", e)
            self.summary_retry = time.monotonic() + 300
            return
        finally:
            if not bg_only:
                self.phase = "idle"
        new = tidy_facts(text, len(facts))
        if new is None:
            log.info("Orden de recuerdos descartado (%d datos)", len(facts))
            self.summary_retry = time.monotonic() + 1800
            return
        store.replace_memories(new)
        log.info("Recuerdos ordenados: %d → %d datos", len(facts), len(new))

    def _ignore_names(self) -> str:
        """Los nombres que no cuentan al buscar recuerdos (el suyo sale en casi todos)."""
        return f"{settings.user_name} {self.persona['name']}"

    def _messages(self, instruction: str | None = None, hint: tuple[str, list[str]] | None = None,
                  refuse: str = "", photo: bool = False) -> list[dict]:
        """Prompt de sistema + historial + (instrucción). Todo lo que va delante del último mensaje se mantiene
        idéntico de un turno a otro —el sistema no lleva la hora y el historial no se desliza mensaje a mensaje,
        sino a saltos— para que el modelo reutilice lo que ya procesó y solo lea lo nuevo."""
        system = self._system()
        rows = store.since(self.anchor)
        if len(rows) > HISTORY_MAX:
            rows = rows[-HISTORY_KEEP:]
            while rows and rows[0][1] != "user":
                rows.pop(0)
            self.anchor = rows[0][0] if rows else store.anchor(1)
        messages = [{"role": "system", "content": system}, *({"role": r, "content": t} for _, r, t in rows)]
        if instruction:
            messages.append({"role": "user", "content": instruction})
        last = next((m for m in reversed(messages) if m["role"] == "user"), None)
        if last is not None:
            done = ""
            if not instruction:
                ignore_names = self._ignore_names()
                # Conversaciones antiguas (las 8 últimas ya van en el prompt de sistema) que tratan de lo mismo que lo
                # que acaba de decir, por palabras y por significado (companion/meaning.py). Van aquí, no en el
                # sistema, para que el modelo local reutilice su caché.
                old = meaning.related_summaries(last["content"], skip_recent=SYSTEM_SUMMARIES, ignore=ignore_names)
                if old:
                    done += "".join(f"\n(Recuerdas de una conversación del {time.strftime('%d/%m/%Y', time.localtime(ts))}: {t})"
                                    for t, ts in old)
                old_facts = meaning.related_memories(last["content"], skip_recent=35, limit=5, ignore=ignore_names)
                if old_facts:
                    done += f"\n(Otros detalles que recuerdas sobre {settings.user_name}: {'; '.join(old_facts)}.)"
            if self.outcomes and not instruction:          # cómo acabaron sus acciones, una sola vez
                done += f"\n(Tus acciones anteriores: {'; '.join(self.outcomes[-4:])}.)"
                self.outcomes = []
            if hint:                                        # orden clara: se le recuerda la etiqueta exacta
                done += (f"\n(Esto es una petición de tu lista. Empieza tu respuesta con "
                         f"[accion: {' | '.join([hint[0], *hint[1]])}] y di en una frase que lo haces.)")
            if refuse:
                done += (f"\n(Te pide algo en su PC, pero ahora no puedes hacerlo: {refuse}. Díselo con claridad en "
                         "una frase; no digas que lo vas a hacer.)")
            if photo:                                       # «mándame una foto tuya»: la pose y el fondo los elige ella
                done += PHOTO
            heard = self._heard()
            if heard:                                       # lo que se oye en lo que comparte (vídeo, juego, llamada)
                done += screen_audio.note(heard, settings.user_name)
                self.ear.new_text = False
            # Tras unos días sin hablar, que lo note (al saludar, el último guardado; si no, el anterior a este mensaje).
            gap = (mood.since_last_talk(store.previous_ts(0 if instruction and instruction.startswith(GREETING[:30]) else 1))
                   if not instruction or instruction.startswith(GREETING[:30]) else "")
            ctx = turn_context(local_time(settings.timezone),
                               mood.describe(self.persona["personality"], speaks=self.persona.get("speaks", "f")), gap)
            last["content"] = f"{ctx}{done}\n{last['content']}"
        return messages

    # ------------------------------------------------------------ mirada en vivo
    async def _watch_loop(self):
        """Mientras se comparte la cámara o la pantalla, cada pocos segundos Mika mira por su cuenta. Solo lo
        hace si hubo movimiento, nadie está hablando y ha pasado un rato desde lo último que se dijo."""
        try:
            while not self.closed:
                await asyncio.sleep(settings.watch_interval)
                await self._expire_actions()
                await self._check_reminders()
                now = time.monotonic()
                # Memoria: en un rato de calma, resume lo que ya salió de la ventana de corto plazo.
                mem_busy = self._mem_task is not None and not self._mem_task.done()
                if (not self.busy and not mem_busy and not self.in_speech and self.state == "idle"
                        and now - self.last_talk > SUMMARY_QUIET and now > self.summary_retry
                        and len(store.unsummarized(self.anchor, SUMMARY_MIN)) >= SUMMARY_MIN):
                    if settings.is_cloud:
                        self._mem_task = asyncio.create_task(self._summarize(bg_only=True))
                    else:
                        self.turn = asyncio.create_task(self._guard(self._summarize()))
                    continue
                if (not self.busy and not mem_busy and not self.in_speech and self.state == "idle"
                        and now - self.last_talk > SUMMARY_QUIET and now > self.summary_retry
                        and store.memory_count() >= max(TIDY_AT, store.last_tidy_count() + TIDY_EVERY)):
                    if settings.is_cloud:
                        self._mem_task = asyncio.create_task(self._tidy(bg_only=True))
                    else:
                        self.turn = asyncio.create_task(self._guard(self._tidy()))
                    continue
                if (not self.watch or self.busy or self.in_speech or self.run or self.state != "idle" or self.controlling
                        or now - self.last_talk < WATCH_QUIET or now - self.last_comment < settings.watch_gap):
                    continue
                if self._user_busy_for_watch():
                    continue
                clips = {src: [f for f in clip if now - f[1] <= WATCH_WINDOW] for src, clip in self.clips.items()}
                # Algo que se dijo en el sonido de la pantalla también cuenta como novedad, aunque la imagen no cambie.
                min_motion = WATCH_MOTION * 1.5 if self._is_live() else WATCH_MOTION
                moved = [src for src in FRAME_SOURCES if clips.get(src) and (self.motion.get(src, 0) >= min_motion
                                                                             or (src == "screen" and self.ear.new_text))]
                if not moved:
                    continue
                for src in moved:
                    self.motion[src] = 0.0
                if self._is_live():
                    self.last_comment = now
                    self._live_observing = True
                    said = "".join(f" («{c}»)" for c in self.comments)
                    prompt = OBSERVE.format(user=settings.user_name, said=(":" + said) if said else "")
                    self._spawn(self._live_send_text(prompt, show_user=False))
                    continue
                self.turn = asyncio.create_task(self._guard(self._observe({src: clips[src] for src in moved})))
        except asyncio.CancelledError:
            pass

    @staticmethod
    def _user_busy_for_watch() -> bool:
        """Evita interrumpir con mirada en vivo si el usuario está a pantalla completa o tecleando en otra app."""
        if os.name != "nt":
            return False
        try:
            from . import control, desktop_scene
            fg = control.user32.GetForegroundWindow() if control.user32 else 0
            if fg and control.fullscreen(fg):
                return True
            if fg and not desktop_scene._is_own(fg) and control.user_idle_ms() < 4000:
                return True
        except Exception:  # noqa: BLE001
            return False
        return False

    async def _observe(self, clips: dict):
        images = []
        for src, clip in clips.items():
            # La más antigua y la más reciente bastan para notar un cambio; cada imagen de más alarga la mirada,
            # y mientras Ollama la lee no puede atender un turno del usuario (tiene una sola cola).
            for jpeg, _, kind, name in dict.fromkeys([clip[0], clip[-1]]):
                images.append(llm.Image(kind, jpeg, name))
        said = "".join(f" («{c}»)" for c in self.comments)
        messages = self._messages(observe_prompt(settings.user_name, (":" + said) if said else "", profile.thoughts()))
        self.phase, self.turn_text, self.turn_audio, self.sent_sentences = "llm", None, None, []
        t0 = time.perf_counter()
        try:
            reply = await llm.observe(messages, {**sampling_for(self.persona), "max_tokens": 70}, images)
        except llm.LLMError as e:
            self.watch = False                 # sin cuota o sin modelo: se apaga la mirada, no la conversación
            self.phase = "idle"
            await self.send_json({"type": "notice", "message": str(e)})
            await self.send_json({"type": "watch", "on": False})
            return
        for notice in llm.pop_notices():
            await self.send_json({"type": "notice", "message": notice})
        parser = TagStream()
        quiet = SILENCE_TAG.search(reply) or SILENCE_ONLY.fullmatch(reply)
        sentences = [*parser.feed(reply), *parser.flush()][:2]
        if quiet:
            sentences = []                     # calla, pero un [pensar: …] sí puede ir a la burbuja
        log.info("Mirada en vivo (%s, %d imágenes, %.2fs): %s", "+".join(clips), len(images), time.perf_counter() - t0, shown(reply[:120]))
        if self.in_speech:
            self.phase = "idle"
            return
        thought = await self._think(parser.take_thought())
        if thought and not sentences:
            self.comments.append(thought)      # para no pensar lo mismo en la mirada siguiente
        if not sentences:
            self.phase = "idle"
            return
        self.last_comment = time.monotonic()
        queue: asyncio.Queue = asyncio.Queue()
        for s in sentences:
            queue.put_nowait(s)
        queue.put_nowait(None)
        try:
            await self._speak(queue, t0)
        except asyncio.CancelledError:
            self._save_partial(None)
            raise
        full = " ".join(s.text for s in sentences)
        store.add_message("assistant", full, self.emotion)
        self.comments.append(full)
        await self.send_json({"type": "reply_end", "text": full, "mood": self._rest()})
        self.phase, self.last_talk = "idle", time.monotonic()
        if not self.client_playing:
            await self.set_state("idle")

    def _photo(self, parser: TagStream) -> dict:
        """La foto que manda cuando se la piden: la pose y el fondo que eligió ([foto: pose | fondo]) o, si el modelo
        olvidó la etiqueta o puso algo fuera de la lista, una pose según cómo se siente y el fondo según la hora."""
        pose, scene = parser.photos[0] if parser.photos else (None, None)
        emotion = self.emotion or "feliz"
        if not pose:
            pose = PHOTO_BY_EMOTION.get(emotion, "paz")
        if not scene:                                  # como el ambiente «Automático» de web/js/photo.js
            h = time.localtime().tm_hour
            scene = ("manana" if 6 <= h < 11 else "estudio" if 11 <= h < 17 else "atardecer" if 17 <= h < 20
                     else "neon")
        return {"pose": pose, "scene": scene, "emotion": emotion}

    async def _think(self, thought: str | None) -> str:
        """«Pensamientos en pantalla»: el [pensar: …] de una respuesta va a la burbuja (nunca a la voz). Solo con la
        opción encendida y uno cada THOUGHT_GAP s: un modelo pequeño los pondría en cada frase. Devuelve el que se
        enseñó ('' si ninguno)."""
        now = time.monotonic()
        if not thought or not profile.thoughts() or now - self._last_thought < THOUGHT_GAP:
            return ""
        self._last_thought = now
        await self.send_json({"type": "thought", "text": thought})
        return thought

    def _save_partial(self, msg_id: int | None):
        """Turno cortado: se guarda lo que alcanzó a decir; si no dijo nada, el mensaje del usuario se retira
        (vuelve unido a lo siguiente que diga, o se descarta si el LLM falló)."""
        if self.sent_sentences:
            store.add_message("assistant", " ".join(self.sent_sentences) + "…", self.emotion)
        elif msg_id is not None:
            store.delete_message(msg_id)

    def _checks_voice(self, engine: str | None) -> bool:
        """¿Se escucha la frase con Whisper antes de que suene? Solo con la voz completa y el oído en CUDA: en el
        procesador o en la GPU del Mac, escucharla otra vez tarda casi lo que la frase."""
        # En una tarjeta lenta (modo rápido de la voz, 18 nov 2026) cada repetición costaba otros 3-5 s y esperar a la
        # frase entera retrasaba el primer audio: allí suena según llega, como en el Mac.
        from . import voz_proc
        return ((engine or settings.voice_engine) == "completa" and self.stt.ready
                and getattr(self.stt, "device", None) == "cuda" and not voz_proc.fast())

    async def _say(self, text: str, voice: str, speed: float, engine: str | None = None):
        """El audio de la frase en trozos. Sin comprobación, cada trozo sale según lo manda la voz: voz/servidor.py
        va cláusula a cláusula, y esperar a la frase entera retrasaba el primer audio unos 6 s en el Mac (16 nov
        2026). Con comprobación, la frase entera ya comprobada."""
        if not self._checks_voice(engine):
            async for chunk in tts.stream_speech(text, voice, speed, engine):
                yield chunk
            return
        yield await self._say_checked(text, voice, speed, engine)

    async def _send_audio(self, pcm: bytes, t0: float) -> bool:
        for k in range(0, len(pcm), 9600):
            chunk = pcm[k:k + 9600]
            if not self.client_playing:
                self.client_playing, self.play_started, self.audio_bytes = True, time.monotonic(), 0
                log.info("Primer audio a los %.2fs", time.perf_counter() - t0)
                await self.set_state("speaking")
            self.audio_bytes += len(chunk)
            await self.send_bytes(chunk)
        return bool(pcm)

    async def _say_checked(self, text: str, voice: str, speed: float, engine: str | None = None) -> bytes:
        """La frase en audio, comprobada: con la voz completa se escucha con Whisper y, si se comió una palabra, se
        genera otra vez (hasta VOICE_RETRIES) y se queda la mejor. La voz ligera (Piper) no lo necesita."""
        pcm = b"".join([c async for c in tts.stream_speech(text, voice, speed, engine)])
        if (engine or settings.voice_engine) != "completa" or not self.stt.ready or not pcm:
            return pcm
        if getattr(self.stt, "device", None) != "cuda":
            return pcm                    # en el procesador, escucharla otra vez tarda casi lo que la frase
        from . import voz_proc
        if voz_proc.fast():               # la primera frase se pidió antes de que la voz midiera la tarjeta
            return pcm
        loop = asyncio.get_running_loop()
        best, best_lost = pcm, None
        # Si no está sonando nada (la primera frase), cada repetición se nota como espera: como mucho una.
        retries = VOICE_RETRIES if self.client_playing else 1
        for attempt in range(retries + 1):
            verify_fn = getattr(self.stt, "verify_tts", None)
            if callable(verify_fn):
                got = await loop.run_in_executor(None, verify_fn, pcm)
            else:
                got = await loop.run_in_executor(None, voicecheck.heard, self.stt.model, pcm)
            lost = voicecheck.missing(text, got)
            if best_lost is None or len(lost) < len(best_lost):
                best, best_lost = pcm, lost
            if not voicecheck.bad(lost):
                break
            log.info("Voz: faltó %s en %s (oído %s); repito", shown(" ".join(lost)), shown(text[:60]), shown(got[:60]))
            if attempt < retries:
                pcm = b"".join([c async for c in tts.stream_speech(text, voice, speed)])
        if best_lost and voicecheck.bad(best_lost):
            log.info("Voz: tras %d intentos sigue faltando %s en %s", retries + 1, shown(" ".join(best_lost)), shown(text[:60]))
        return best

    async def _speak(self, queue: asyncio.Queue, t0: float):
        voice = settings.tts_voice or self.persona["voice"].get("tts_voice")      # la elegida en la bienvenida
        speed = float(self.persona["voice"].get("speed", 1.0))
        tts_ok, idx, finish = True, 0, False
        asked, self.asked_gesture = getattr(self, "asked_gesture", None), None
        engine = None                     # "ligera" si la completa falló a mitad de respuesta
        pending = None                    # una frase que ya se sacó de la cola pero no cupo con la anterior
        prefetch_task: asyncio.Task | None = None
        prefetch_for: str | None = None

        async def _collect_say(txt: str, eng: str | None) -> list[bytes]:
            return [c async for c in self._say(txt, voice, speed, eng)]

        try:
            while not finish:
                sentence, pending = (pending, None) if pending else (await queue.get(), None)
                if sentence is None:
                    return
                fast = settings.voice_engine == "completa" and engine is None and voz_proc.fast()
                limit = FAST_MERGE if fast else SHORT_SENTENCE
                while len(sentence.text) < limit and settings.voice_engine == "completa":
                    try:
                        nxt = await asyncio.wait_for(queue.get(), SHORT_WAIT)
                    except asyncio.TimeoutError:
                        break
                    if nxt is None:
                        finish = True
                        break
                    if fast and len(sentence.text) + len(nxt.text) + 1 > FAST_MERGE_MAX:
                        pending = nxt
                        break
                    sentence = Sentence(f"{sentence.text} {nxt.text}", sentence.emotion or nxt.emotion,
                                        [*sentence.gestures, *nxt.gestures])
                    if not fast:
                        break
                idx += 1
                if asked and idx == 1 and asked not in sentence.gestures:
                    sentence.gestures.append(asked)
                if sentence.emotion:
                    self.emotion = sentence.emotion
                    mood.feel(sentence.emotion, self.persona["personality"])
                await self.send_json({"type": "sentence", "id": idx, "text": sentence.text,
                                      "emotion": sentence.emotion, "gestures": sentence.gestures})
                if idx == 1:
                    self.phase = "audio"
                    log.info("Primera frase a los %.2fs", time.perf_counter() - t0)
                if tts_ok:
                    # Si ya hay una siguiente frase larga lista en `pending` o en la cola, adelanta su síntesis en paralelo
                    next_ready = pending if (pending is not None and len(pending.text) >= limit) else None
                    if next_ready is None and pending is None and not queue.empty():
                        peek = queue._queue[0] if getattr(queue, "_queue", None) else None
                        if isinstance(peek, Sentence) and len(peek.text) >= limit:
                            next_ready = peek
                    sent = False
                    try:
                        try:
                            if prefetch_task is not None and prefetch_for == sentence.text:
                                chunks = await prefetch_task
                                prefetch_task, prefetch_for = None, None
                                for pcm in chunks:
                                    sent = await self._send_audio(pcm, t0) or sent
                            else:
                                if prefetch_task is not None:
                                    prefetch_task.cancel()
                                    prefetch_task, prefetch_for = None, None
                                if next_ready is not None and settings.voice_engine != "completa":
                                    prefetch_for = next_ready.text
                                    prefetch_task = asyncio.create_task(_collect_say(next_ready.text, engine))
                                async for pcm in self._say(sentence.text, voice, speed, engine):
                                    sent = await self._send_audio(pcm, t0) or sent
                        except tts.TTSError as e:
                            if sent or engine or settings.voice_engine != "completa" or not self._light_fallback():
                                raise
                            log.warning("Voz completa sin respuesta (%s): sigo con la ligera", e)
                            engine = "ligera"
                            await self.send_json({"type": "notice", "message": "La voz completa no responde ahora: "
                                                  "sigo con la voz ligera en esta respuesta."})
                            async for pcm in self._say(sentence.text, voice, speed, engine):
                                await self._send_audio(pcm, t0)
                    except tts.TTSError as e:
                        tts_ok = False
                        log.warning("Sin voz: %s", e)
                        await self.send_json({"type": "error", "message": f"La voz no está disponible ahora (mira data{os.sep}voz.log, "
                                                                          "o pasa a la voz ligera en Ajustes). Sigo en texto."})
                self.sent_sentences.append(sentence.text)
                await self.send_json({"type": "sentence_end", "id": idx})
        finally:
            if prefetch_task is not None and not prefetch_task.done():
                prefetch_task.cancel()

    @staticmethod
    def _light_fallback() -> bool:
        from . import tts_light
        return profile.voice_auto() and tts_light.installed()

    # ------------------------------------------------------------ saludo matutino, PTT global y minijuegos
    async def _greet(self):
        greeting = await self._build_greeting()
        if self.closed:
            return
        if self._is_live():
            await self._live_send_text(greeting, show_user=False)
            return
        if not self.busy:          # si empezó a hablar mientras llegaba el tiempo, se queda sin saludo
            self.turn = asyncio.create_task(self._guard(self._run_turn(None, instruction=greeting)))

    async def _build_greeting(self) -> str:
        """Saludo inicial. Si `morning_briefing` está encendido y hace ≥8 h que no hablaban, trae los recordatorios de
        hoy, el tiempo y el calendario de hoy (si los puso en Ajustes: briefing.py, que espera como mucho
        briefing.WAIT_S) y de qué hablaron la última vez."""
        if self._briefed or not profile.morning_briefing():
            return GREETING
        self._briefed = True
        last_ts = store.previous_ts(0)
        now_s = time.time()
        gap_ok = last_ts is None or (now_s - last_ts) >= 8 * 3600
        if not gap_ok:
            return GREETING
        upcoming = [
            f"{time.strftime('%H:%M', time.localtime(due))}: {txt}"
            for _, due, txt in store.pending_reminders(8)
            if 0 <= due - now_s <= 20 * 3600
        ]
        sums = store.summaries(1)
        notes = []
        if upcoming:
            notes.append(f"Recordatorios pendientes para hoy: {'; '.join(upcoming)}.")
        day = await briefing.notes()
        notes += day
        if sums and last_ts is not None:
            notes.append(f"En su última charla hablaron de: {sums[-1][0][:180]}")
        if not notes:
            return GREETING
        return (
            f"{GREETING[:-1]} Además, es el primer saludo tras varias horas: menciona de pasada y con tu personalidad "
            f"{' '.join(notes)} En {'tres' if day else 'dos'} frases cortas como mucho, sin leerlo como una lista.)"
        )

    def _set_ptt(self, enabled: bool, key: str):
        self._ptt_enabled = bool(enabled)
        self._ptt_key = key if key in _PTT_VK else "AltRight"
        if self._ptt_task and not self._ptt_task.done():
            self._ptt_task.cancel()
        self._ptt_task = None
        if self._ptt_enabled and not self.closed:
            self._ptt_task = asyncio.create_task(self._ptt_loop())

    async def _ptt_loop(self):
        """Sondea en segundo plano únicamente la tecla PTT elegida para poder hablar jugando o con la ventana sin foco."""
        import sys
        vk = _PTT_VK.get(self._ptt_key, 0xA5)
        last_down = None
        try:
            while not self.closed and self._ptt_enabled:
                down = None
                if sys.platform == "win32":
                    import ctypes
                    state_bits = ctypes.windll.user32.GetAsyncKeyState(vk)
                    down = bool(state_bits & 0x8000)
                if down is not None and down != last_down:
                    last_down = down
                    await self.send_json({"type": "ptt_state", "down": down})
                await asyncio.sleep(0.03)
        except asyncio.CancelledError:
            pass

    async def _start_game(self, game: str, choice: str = ""):
        if self.busy:
            await self.interrupt()
        has_vis = bool(self._fresh_frames())
        if game == "rps":
            pick, uchoice, outcome, instr = games.play_rps(choice or None, user_name=settings.user_name)
            await self.send_json({"type": "rps", "pick": pick, "user": uchoice, "outcome": outcome})
        else:
            instr = games.game_instruction(game, user_name=settings.user_name, has_vision=has_vis)
        if not instr:
            return
        if self._is_live():
            await self._live_send_text(instr, show_user=False)
        else:
            self.turn = asyncio.create_task(self._guard(self._run_turn(None, instruction=instr)))

    def start(self):
        self.watcher = asyncio.create_task(self._watch_loop())
        _open.append(self)
        if not self.remote and mcp_client.config()["enabled"]:
            self._spawn(self.load_mcp())
        while _missed:                        # temporizadores que acabaron sin ninguna ventana abierta
            self._spawn(self._timer_done(_missed.pop(0), late=True))
        self._spawn(self._check_reminders(late=True))

    async def close(self):
        self.closed = True
        self._ptt_enabled = False
        if self._ptt_task and not self._ptt_task.done():
            self._ptt_task.cancel()
        if self._mem_task and not self._mem_task.done():
            self._mem_task.cancel()
        if self in _open:
            _open.remove(self)
        self.control_stop = True              # una tarea con ratón y teclado se para al cerrar la ventana
        self.ear.clear()
        await self.reset_live()
        if self.watcher:
            self.watcher.cancel()
        for task in list(self.side):          # respuestas pendientes de esta conexión (los temporizadores siguen)
            task.cancel()
        for req in self.pending.values():
            actions.record(req, "sin respuesta (se cerró la ventana)", "")
        if self.turn_running:
            self.turn.cancel()
            await asyncio.gather(self.turn, return_exceptions=True)
