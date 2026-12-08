"""La mitad «En vivo» de la sesión (companion/session.py): el proveedor en vivo oye, piensa, mira y habla a la vez
(Gemini Live, companion/gemini_live.py, o la API Realtime, companion/realtime.py). Session la hereda (LiveMixin) y
le pasa el micrófono, el sonido de la pantalla y las imágenes; aquí se abre la conexión con su contexto y se atiende
lo que devuelve: voz, subtítulos, emociones, recuerdos y acciones (que piden permiso como en el modo normal, con
tarjeta si la pantalla sonó hace poco: `_live_mixed`).
"""
import asyncio
import logging
import re
import time

from . import actions, gemini_live, mood, play, profile, realtime, store
from .config import settings, shown
from .prompt import local_time, sampling_for, turn_context
from .tags import SILENCE_ONLY, SILENCE_TAG
from .text_utils import PRIVATE_RE as _PRIVATE

log = logging.getLogger("companion.session")


class LiveMixin:
    """Métodos «En vivo» de Session. Usan su estado (`self.live`, `self._live_*`, `self.frames`…) y sus ayudas
    (`send_json`, `set_state`, `_ask`, `_spawn`, `_fresh_frames`…)."""

    def _is_live(self) -> bool:
        return profile.live_ready()

    async def _ensure_live(self):
        async with self._live_lock:
            if self.live and self.live.connected:
                return self.live
            lv = profile.live()
            v = profile.voice()
            speaks = self.persona.get("speaks", "f")
            voice_name = lv["voice"] or (gemini_live.voice_for(v["id"] if v else None, speaks) if lv["provider"] == "gemini"
                                         else realtime.voice_for(lv["provider"], speaks))
            samp = sampling_for(self.persona)
            await self.load_mcp()
            tools = [gemini_live.EXPRESS_TOOL, gemini_live.REMEMBER_TOOL,
                     *(gemini_live.ACTION_TOOLS if self.actions_on() else [])]
            recent_block = ""
            if not self._live_resume_handle:
                recent = store.since(self.anchor)[-8:]
                if recent:
                    lines = [f"{settings.user_name if r == 'user' else self.persona['name']}: {t[:200]}"
                             for _, r, t in recent]
                    recent_block = "\n\n# Últimos mensajes de esta charla\n" + "\n".join(lines)
            system = (self._system(live=True) + recent_block + "\n\n" + gemini_live.live_recap(self.persona, settings.user_name)
                      + "\n\n" + self._live_context())
            kw = {"model": lv["model"], "voice_name": voice_name, "temperature": samp.get("temperature"), "tools": tools}
            def _make_client():
                if self._live_factory:
                    return self._live_factory(lv["key"], system, **kw)
                if lv["provider"] == "gemini":
                    return gemini_live.GeminiLiveClient(lv["key"], system, resume_handle=self._live_resume_handle, **kw)
                return realtime.RealtimeClient(lv["key"], system, provider=lv["provider"], url=lv["url"], **kw)

            client = _make_client()
            try:
                await client.connect()
            except gemini_live.GeminiLiveError as e:
                if self._live_resume_handle and lv["provider"] == "gemini" and not self._live_factory:
                    log.info("Handle de reanudación expirado (%s); reconecto de cero", e)
                    self._live_resume_handle = None
                    client = _make_client()
                    try:
                        await client.connect()
                    except gemini_live.GeminiLiveError as e2:
                        log.warning("En vivo no disponible: %s", e2)
                        await self.send_json({"type": "error", "message": str(e2)})
                        await self.set_state("idle")
                        return None
                else:
                    log.warning("En vivo no disponible: %s", e)
                    await self.send_json({"type": "error", "message": str(e)})
                    await self.set_state("idle")
                    return None
            self.live = client
            self.live_task = asyncio.create_task(self._live_loop(client))
            return client

    def _live_context(self) -> str:
        """La hora, su ánimo y cuánto hace que no hablaban."""
        self._live_ctx_at = time.monotonic()
        gap = mood.since_last_talk(store.previous_ts(0))
        return turn_context(local_time(settings.timezone),
                            mood.describe(self.persona["personality"], speaks=self.persona.get("speaks", "f")), gap)

    def _live_screen_heard(self) -> bool:
        """Gemini recibe el micrófono y el sonido de la pantalla por el mismo canal y no los distingue: si la
        pantalla sonó hace poco, lo «oído» puede ser de un vídeo o un juego y no cuenta como orden del usuario."""
        return time.monotonic() - self._live_screen_at < 4.0

    async def _live_express(self, emotion: str | None, gesture: str | None = None, how: str = "tool"):
        """Cara y cuerpo en vivo: la emoción de `expresar` (o la deducida del texto) llega a la interfaz al momento."""
        from .prompt import EMOTIONS, GESTURES
        emotion = emotion if emotion in EMOTIONS else None
        gesture = gesture if gesture in GESTURES else None
        if not emotion and not gesture:
            return
        if emotion:
            self.emotion = emotion
            self._live_emo = how
        await self.send_json({"type": "express", "emotion": emotion, "gestures": [gesture] if gesture else []})

    async def _live_send_text(self, text: str, *, show_user: bool):
        # Saludo, mirada en vivo, toques y temporizadores no son turnos del usuario: ahí no se hace ninguna acción.
        self._live_discard_audio = False
        self._live_user = show_user
        self._live_mixed = False
        if show_user:
            self._live_in_buf = [text]
            self._live_gesture = play.guess(text)
            await self.send_json({"type": "user_text", "text": text})
            if await self._live_check_voice_cmd(text):
                return
        await self.set_state("thinking")
        client = await self._ensure_live()
        if not client:
            return
        fresh_images = [jpeg for jpeg, *_ in self._fresh_frames()]
        try:
            await client.send_text(text, images=fresh_images)
        except gemini_live.GeminiLiveError as e:
            log.warning("Gemini Live texto falló: %s", e)
            await self.send_json({"type": "error", "message": str(e)})
            await self.set_state("idle")

    async def _live_send_image(self, jpeg_b64: str):
        if not self.live or not self.live.connected:
            return
        try:
            await self.live.send_image(jpeg_b64)
        except gemini_live.GeminiLiveError:
            pass

    async def _live_open_sentence(self):
        if self._live_turn_open:
            return
        self._live_turn_open = True
        self._live_sentence_id += 1
        self._live_out_buf.clear()
        self.client_playing = True
        self.play_started = time.monotonic()
        self.audio_bytes = 0
        gestures = [self._live_gesture] if self._live_gesture else []
        self._live_gesture = None
        await self.set_state("speaking")
        await self.send_json({
            "type": "sentence",
            "id": self._live_sentence_id,
            "text": "",
            "emotion": self.emotion,
            "gestures": gestures,
        })

    async def _live_check_voice_cmd(self, text: str, *, heard: bool = False) -> bool:
        """Comandos cortos por voz/texto en modo Live: «para» detiene controlar; «sí»/«no» responde tarjetas.
        `heard` con la pantalla sonando: un «sí» de un vídeo no puede aprobar nada («para» sí vale)."""
        said = re.sub(r"[^\w\s]", " ", actions._plain(text)).strip()
        if not said:
            return False
        if self.controlling and actions.SAID_STOP.match(said) and len(said.split()) <= 4:
            self.control_stop = True
            return True
        if heard and self._live_mixed:
            return False
        if (self.pending or self.confirms) and len(said.split()) <= 4:
            verdict = "allow" if actions.SAID_YES.match(said) else "deny" if actions.SAID_NO.match(said) else None
            if verdict:
                for cid in list(self.confirms):
                    fut = self.confirms.pop(cid, None)
                    if fut and not fut.done():
                        fut.set_result(verdict == "allow")
                for req in list(self.pending.values()):
                    self.pending.pop(req.id, None)
                    await self._answer(req, verdict)
                return True
        return False

    async def _live_loop(self, client: gemini_live.GeminiLiveClient):
        called_this_turn = False
        called_actions: list[tuple[str, list[str]]] = []
        go_away_pending = False
        try:
            async for ev, payload in client.receive():
                if self.closed:
                    break
                if ev == "in_text":
                    self._live_discard_audio = False
                    self._live_user = True                     # habló alguien: el turno ya es del usuario
                    if self._live_screen_heard():
                        self._live_mixed = True
                    self._live_in_buf.append(payload)
                    said = "".join(self._live_in_buf).strip()
                    if said:
                        await self.send_json({"type": "user_text", "text": said})
                        if not self._live_gesture:
                            self._live_gesture = play.guess(said)
                        if self.controlling and actions.SAID_STOP.match(re.sub(r"[^\w\s]", " ", actions._plain(said)).strip()):
                            self.control_stop = True
                        if (self.pending or self.confirms) and await self._live_check_voice_cmd(said, heard=True):
                            self._live_discard_audio = True
                            self._live_out_buf.clear()
                            if self._live_turn_open or self.client_playing:
                                self._live_turn_open = False
                                self.client_playing = False
                                await self.send_json({"type": "interrupt"})
                            cancel_fn = getattr(client, "cancel_response", None)
                            if callable(cancel_fn):
                                try:
                                    await cancel_fn()
                                except Exception:  # noqa: BLE001
                                    pass
                            await self.set_state("idle")
                            continue
                    if not self._live_turn_open:
                        await self.set_state("listening")
                elif ev == "resume_handle":
                    if isinstance(payload, str) and payload:
                        self._live_resume_handle = payload
                elif ev == "go_away":
                    log.info("Gemini Live pidió rotación de conexión (%s); se reanudará con el handle guardado", payload)
                    if self._live_turn_open:
                        go_away_pending = True
                    else:
                        await client.close()
                        break
                elif ev == "error":
                    await self.send_json({"type": "error", "message": str(payload)})
                    await self.set_state("idle")
                elif ev == "tool_call":
                    fresh_ctx = None
                    if time.monotonic() - self._live_ctx_at > 300:
                        self._live_ctx_at = time.monotonic()
                        fresh_ctx = {
                            "hora": local_time(settings.timezone),
                            "animo": mood.describe(self.persona["personality"], speaks=self.persona.get("speaks", "f")),
                        }
                    silent = [fc for fc in payload if fc.get("name") in ("expresar", "recordar")]
                    payload = [fc for fc in payload if fc.get("name") not in ("expresar", "recordar")]
                    if silent:                      # no frenan la voz ni el micrófono
                        sres = []
                        for fc in silent:
                            cid = str(fc.get("id") or "")
                            fname = str(fc.get("name") or "")
                            args = fc.get("args") if isinstance(fc.get("args"), dict) else {}
                            if fname == "expresar":
                                await self._live_express(str(args.get("emocion") or ""), str(args.get("gesto") or ""))
                                resp_body = {"ok": True, **({"contexto": fresh_ctx} if fresh_ctx else {})}
                                sres.append({"id": cid, "name": fname, "response": resp_body})
                            elif fname == "recordar":
                                dato = str(args.get("dato") or "").strip().strip("«»\"' ")
                                ok = (self._live_user and not self._live_mixed and 8 <= len(dato) <= 200
                                      and not _PRIVATE.search(dato))
                                if ok:
                                    store.add_memory(dato)
                                    log.info("Gemini Live recordó: %s", shown(dato))
                                resp_body = {"ok": ok, **({"contexto": fresh_ctx} if fresh_ctx else {})}
                                sres.append({"id": cid, "name": fname, "response": resp_body})
                        try:
                            await client.send_tool_response(sres)
                        except gemini_live.GeminiLiveError:
                            pass
                    if not payload:
                        continue
                    called_this_turn = True
                    self._live_in_tool = True
                    responses = []
                    wanted = []
                    has_frames = bool(self._fresh_frames())
                    custom_exec = "_live_exec_actions" in self.__dict__
                    try:
                        for fc in payload:
                            cid = str(fc.get("id") or "")
                            fname = str(fc.get("name") or "")
                            args = fc.get("args") if isinstance(fc.get("args"), dict) else {}
                            if fname == "ejecutar_accion" and not self._live_user:
                                responses.append({"id": cid, "name": fname, "response": {
                                    "ok": False, "error": "solo cuando el usuario lo pide en este turno"}})
                            elif fname == "ejecutar_accion" and self.actions_on():
                                accion = str(args.get("accion") or "").strip()
                                norm_acc = actions._plain(accion).replace(" ", "_")
                                arg_list = [str(args[k]).strip() for k in ("arg1", "arg2") if args.get(k)]
                                if norm_acc == "portapapeles" and not arg_list:
                                    arg_list = ["leer"]
                                elif norm_acc == "controlar" and len(arg_list) == 1:
                                    said_now = "".join(self._live_in_buf).strip()
                                    if said_now:
                                        arg_list.append(said_now[:200])
                                if accion and arg_list:
                                    called_actions.append((norm_acc, arg_list))
                                    # Acciones de consulta rápida autorizadas sin tarjeta: devuelve el resultado en el acto
                                    can_inline = (
                                        not custom_exec
                                        and norm_acc in ("portapapeles", "buscar_archivo")
                                        and not self._live_mixed
                                        and (actions.config()["full"]
                                             or (not has_frames and not actions.config()["ask"])
                                             or norm_acc in actions.always())
                                    )
                                    if can_inline:
                                        try:
                                            req_in = await actions.prepare_async(norm_acc, arg_list)
                                            res_txt = await actions.run_async(req_in)
                                            actions.record(req_in, "en vivo", res_txt)
                                            await self.send_json({"type": "action_done", "id": req_in.id, "ok": True,
                                                                  "text": res_txt, "action": req_in.name})
                                            responses.append({"id": cid, "name": fname, "response": {
                                                "ok": True, "resultado": res_txt,
                                                **({"contexto": fresh_ctx} if fresh_ctx else {}),
                                            }})
                                        except Exception as exc:  # noqa: BLE001
                                            responses.append({"id": cid, "name": fname, "response": {
                                                "ok": False, "error": str(exc)[:180]}})
                                    else:
                                        wanted.append((accion, arg_list))
                                        responses.append({"id": cid, "name": fname, "response": {
                                            "ok": True, "status": "en_marcha",
                                            **({"contexto": fresh_ctx} if fresh_ctx else {}),
                                        }})
                                else:
                                    responses.append({"id": cid, "name": fname, "response": {"ok": False, "error": "faltan argumentos"}})
                            else:
                                responses.append({"id": cid, "name": fname, "response": {"ok": False, "error": "acciones desactivadas"}})
                        if responses:
                            await client.send_tool_response(responses)
                    finally:
                        self._live_in_tool = False
                    if wanted:
                        log.info("Gemini Live toolCall: %s", wanted)
                        trusted = set() if has_frames else {actions._plain(n).replace(" ", "_") for n, _ in wanted}
                        self._spawn(self._live_exec_actions(wanted[:actions.MAX_PER_REPLY], trusted,
                                                            card=self._live_mixed))
                elif ev == "audio":
                    if self._live_discard_audio:
                        continue
                    await self._live_open_sentence()
                    self.audio_bytes += len(payload)
                    await self.send_bytes(payload)
                elif ev == "out_text":
                    if self._live_discard_audio:
                        continue
                    self._live_out_buf.append(payload)
                    raw_out = "".join(self._live_out_buf)
                    if self._live_observing and (SILENCE_TAG.search(raw_out) or SILENCE_ONLY.fullmatch(raw_out)):
                        self._live_discard_audio = True
                        self._live_out_buf.clear()
                        continue
                    await self._live_open_sentence()
                    clean = gemini_live.clean_spoken_text(raw_out)
                    if not self._live_emo and len(clean) >= 12:
                        self._live_emo = "guess"           # se mira una vez por respuesta; `expresar` manda después
                        await self._live_express(gemini_live.guess_emotion(clean), None, "guess")
                    await self.send_json({"type": "caption_delta", "id": self._live_sentence_id, "text": clean})
                elif ev == "interrupted":
                    self._live_emo = ""
                    self._live_turn_open = False
                    self.client_playing = False
                    self._live_out_buf.clear()
                    await self.send_json({"type": "interrupt"})
                    await self.set_state("listening")
                elif ev == "turn_complete":
                    reply = gemini_live.clean_spoken_text("".join(self._live_out_buf))
                    user_said = "".join(self._live_in_buf).strip()
                    if user_said:
                        store.add_message("user", user_said)
                        handled_cmd = await self._live_check_voice_cmd(user_said, heard=True)
                        if not handled_cmd and self.actions_on() and self._live_user:
                            only_opened = (len(called_actions) == 1 and called_actions[0][0] == "abrir_app")
                            if not called_this_turn or only_opened:
                                guessed = await actions.guess_async(user_said)
                                if guessed and guessed[0] == "controlar":
                                    guessed = ("controlar", [guessed[1][0], user_said.strip()[:200]])
                                elif not guessed and self._recent_app() and actions.follow_up(user_said):
                                    guessed = ("controlar", [self._recent_app(), user_said.strip()[:200]])
                                if guessed and not called_this_turn:
                                    log.info("Gemini Live fallback acción: %s", guessed[0])
                                    seen = bool(self._fresh_frames())
                                    await self._ask([guessed], quiet=True, trusted=set() if seen else {guessed[0]},
                                                    card=self._live_mixed)
                                elif guessed and only_opened and guessed[0] == "controlar":
                                    # Gemini Live solo llamó a `abrir_app` cuando el usuario pidió «abre X y reproduce Y»:
                                    # esperamos a que aparezca la ventana recién abierta y encadenamos `controlar`.
                                    log.info("Gemini Live encadena controlar tras abrir_app")
                                    seen = bool(self._fresh_frames())
                                    self._spawn(self._live_chain_control_after_open(
                                        guessed[1][0], guessed[1][1], trusted=set() if seen else {"controlar"},
                                        card=self._live_mixed,
                                    ))
                    if reply:
                        store.add_message("assistant", reply)
                        if self._live_observing and not (SILENCE_TAG.search(reply) or SILENCE_ONLY.fullmatch(reply)):
                            self.comments.append(reply)
                        if self._live_emo:
                            mood.feel(self.emotion, self.persona["personality"])
                    if self._live_turn_open:
                        await self.send_json({"type": "sentence_end", "id": self._live_sentence_id})
                        await self.send_json({"type": "reply_end", "text": reply, "mood": self._rest()})
                        self._live_turn_open = False
                    called_this_turn = False
                    called_actions.clear()
                    self._live_user = self._live_mixed = False
                    self._live_discard_audio = False
                    self._live_observing = False
                    self._live_emo = ""
                    self._live_in_buf.clear()
                    self._live_out_buf.clear()
                    self.last_talk = time.monotonic()
                    if not self.client_playing:
                        await self.set_state("idle")
                    if go_away_pending:
                        await client.close()
                        break
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            log.exception("Conexión Gemini Live interrumpida")
            if not self.closed:
                await self.send_json({"type": "notice", "message": "La conexión con Gemini Live se cerró; se reconectará en el siguiente turno."})
                await self.set_state("idle")
        finally:
            if self._live_turn_open and not self.closed:
                await self.send_json({"type": "sentence_end", "id": self._live_sentence_id})
                await self.send_json({"type": "reply_end", "text": "", "mood": self._rest()})
            await client.close()
            if self.live is client:
                self.live = None
            self.client_playing = False
            self._live_turn_open = False
            self._live_in_tool = False
            self._live_discard_audio = False
            self._live_observing = False
            if not self.closed:
                await self.set_state("idle")

    async def _live_chain_control_after_open(self, app_query: str, task_txt: str, *, trusted: set[str], card: bool):
        for _ in range(24):
            if self.closed or self.control_stop:
                return
            try:
                await actions.prepare_async("controlar", [app_query, task_txt])
                break
            except actions.ActionError:
                await asyncio.sleep(0.5)
        await self._ask([("controlar", [app_query, task_txt])], trusted=trusted, card=card)

    async def _live_exec_actions(self, wanted: list[tuple[str, list[str]]], trusted: set[str], card: bool = False):
        """Ejecuta las acciones pedidas por Gemini Live delegando en `_ask` (que ya auto-abre apps cerradas en `controlar`)."""
        await self._ask(wanted, trusted=trusted, card=card)

    async def reset_live(self, *, keep_handle: bool = False):
        """Cierra la sesión actual de Gemini Live (al cambiar ajustes, personalidad o cerrar la ventana)."""
        was_speaking = self.client_playing or self._live_turn_open
        task, self.live_task = self.live_task, None
        client, self.live = self.live, None
        if task and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        if client is not None:
            await client.close()
        self.client_playing = False
        self._live_turn_open = False
        self._live_in_tool = False
        self._live_discard_audio = False
        self._live_observing = False
        self._live_user = self._live_mixed = False
        if not keep_handle:
            self._live_resume_handle = None
        self._live_pcm_buf.clear()
        self._live_in_buf.clear()
        self._live_out_buf.clear()
        if not self.closed:
            if was_speaking:
                await self.send_json({"type": "interrupt"})
            await self.set_state("idle")
