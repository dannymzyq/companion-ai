"""Ajustes › Escritorio: Pomodoro, tus partidas (los juegos mandan su estado a /api/gamestate), «Solo si la
nombras», «Reconocer tu voz» y los servidores MCP. La monta companion/server.py; un teléfono emparejado no puede
tocar nada de esto (PAIRED_BLOCKED en server.py)."""
import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from . import byname, focus, gamestate, mcp_client, voiceprint
from .config import settings
from .server_common import background, is_local, same_origin
from .session import _open as open_sessions

router = APIRouter()


@router.get("/api/focus")
async def get_focus():
    return focus.status()


class FocusIn(BaseModel):
    action: str = "start"      # start | stop | skip
    work_min: int = 25
    break_min: int = 5
    task: str = ""


@router.post("/api/focus", dependencies=[Depends(same_origin)])
async def set_focus(body: FocusIn):
    return await focus.control(body.action, work_min=body.work_min, break_min=body.break_min, task=body.task)


# ---------------------------------------------------------------- partidas (companion/gamestate.py)
async def dispatch_game(events: list):
    for s in list(open_sessions):
        if not getattr(s, "remote", False) and not s.closed:
            background(s.game_event(events))


@router.post("/api/gamestate/{game}")
async def gamestate_in(game: str, request: Request):
    """Lo manda el propio juego (CS2, Dota 2) desde esta PC, con el token de su .cfg. Un navegador manda Origin: no."""
    if game not in gamestate.GSI_GAMES:
        raise HTTPException(404, "Juego desconocido.")
    if not is_local(request) or request.headers.get("origin"):
        raise HTTPException(403, "Solo el juego, en esta PC.")
    body = await request.body()
    if len(body) > gamestate.MAX_BODY:
        raise HTTPException(413, "Demasiado grande.")
    try:
        data = json.loads(body)
        events = gamestate.ingest(game, data if isinstance(data, dict) else {})
    except ValueError:
        raise HTTPException(400, "No es JSON.") from None
    except PermissionError:
        raise HTTPException(403, "Token incorrecto.") from None
    if events:
        await gamestate.dispatch(events)
    return {"ok": True}


@router.get("/api/games")
async def get_games():
    return await asyncio.to_thread(gamestate.status, settings.port)


class GamesIn(BaseModel):
    game: str | None = None
    enabled: bool | None = None
    level: str | None = None


@router.post("/api/games", dependencies=[Depends(same_origin)])
async def set_games(body: GamesIn):
    try:
        if body.level is not None:
            gamestate.set_level(body.level)
        if body.game is not None and body.enabled is not None:
            await asyncio.to_thread(gamestate.enable, body.game, body.enabled, settings.port)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from None
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    except OSError as e:
        raise HTTPException(500, f"No pude escribir en la carpeta del juego ({type(e).__name__}).") from None
    gamestate.sync()
    return await asyncio.to_thread(gamestate.status, settings.port)


@router.get("/api/byname")
async def get_byname():
    return await asyncio.to_thread(byname.status)


class ByNameIn(BaseModel):
    mode: str


@router.post("/api/byname", dependencies=[Depends(same_origin)])
async def set_byname(body: ByNameIn):
    """Ajustes › Escritorio › Micrófono › «Solo si la nombras»: off, call (durante una llamada) o always."""
    try:
        await asyncio.to_thread(byname.set_mode, body.mode)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    return await asyncio.to_thread(byname.status)


@router.get("/api/voiceprint")
async def get_voiceprint():
    """Ajustes › Escritorio › Micrófono › «Reconocer tu voz». Nunca devuelve la huella: solo si la hay."""
    return await asyncio.to_thread(voiceprint.status)


class VoicePrintIn(BaseModel):
    on: bool


@router.post("/api/voiceprint", dependencies=[Depends(same_origin)])
async def set_voiceprint(body: VoicePrintIn):
    try:
        await asyncio.to_thread(voiceprint.set_enabled, body.on)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    return await asyncio.to_thread(voiceprint.status)


@router.delete("/api/voiceprint", dependencies=[Depends(same_origin)])
async def forget_voiceprint():
    """Borra tu huella de voz (y apaga el filtro). Grabarla es por el WebSocket: {"type": "voice_enroll"}."""
    await asyncio.to_thread(voiceprint.forget)
    return await asyncio.to_thread(voiceprint.status)


@router.post("/api/voiceprint/install", dependencies=[Depends(same_origin)])
async def install_voiceprint():
    """Baja el modelo (unos 25 MB, con su suma SHA-256) si falta. El progreso se ve en GET /api/voiceprint."""
    if not voiceprint.runtime_ok():
        raise HTTPException(409, "Falta onnxruntime en el entorno: vuelve a ejecutar el instalador.")
    if not voiceprint.files_present():
        background(voiceprint.install())
    return await asyncio.to_thread(voiceprint.status)


@router.get("/api/mcp")
async def get_mcp():
    cfg = mcp_client.config()
    errors: dict = {}
    tools = await mcp_client.list_tools(errors) if cfg["enabled"] else []
    return {**cfg, "tools": tools, "errors": errors}


class McpIn(BaseModel):
    enabled: bool | None = None
    add: dict | None = None
    remove_id: str | None = None


@router.post("/api/mcp", dependencies=[Depends(same_origin)])
async def set_mcp(body: McpIn):
    try:
        cfg = await asyncio.to_thread(mcp_client.save, enabled=body.enabled, add=body.add, remove_id=body.remove_id)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    errors: dict = {}
    tools = await mcp_client.list_tools(errors) if cfg["enabled"] else []
    for s in list(open_sessions):                # el siguiente turno ya conoce las herramientas nuevas
        s._mcp_tools = tools if s.actions_on() else []
    return {**cfg, "tools": tools, "errors": errors}
