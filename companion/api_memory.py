"""Ajustes › Memoria: recuerdos, diario, historial de conversaciones, avisos pendientes y la memoria por significado
(la usan web/js/extras.js, historial.js y significado.js). La monta companion/server.py; «olvidar todo» también vacía
lo que recuerda por significado y el ánimo."""
import asyncio
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from . import meaning, mood, store
from .server_common import background, same_origin

router = APIRouter()


@router.delete("/api/memory", dependencies=[Depends(same_origin)])
async def forget():
    await asyncio.to_thread(store.forget_all)
    meaning.forget()                      # y los vectores de los recuerdos que tenía en memoria
    mood.reset()                          # su ánimo también sale de lo que hablaron
    return {"ok": True}


@router.get("/api/memory")
async def memory():
    """Lo que recuerda a largo plazo: datos sobre el usuario, resúmenes y recordatorios pendientes."""
    return {
        "facts": store.memories(200),
        "items": store.memory_items(200),
        "can_undo": store.can_undo_tidy(),
        "summaries": [{"text": t, "date": time.strftime("%d/%m/%Y", time.localtime(ts))} for t, ts in store.summaries(50)],
        "reminders": store.pending_reminder_items(40),
    }


@router.get("/api/memory/diary")
async def memory_diary(q: str = ""):
    return await asyncio.to_thread(store.diary_search, q, 100)


@router.get("/api/history")
async def history(q: str = "", before: int = 0):
    """Ajustes › Memoria › Historial de conversaciones (web/js/historial.js): de 50 en 50, del más nuevo al más viejo,
    con búsqueda. Cerrado a los teléfonos emparejados (PAIRED_BLOCKED en server.py)."""
    return await asyncio.to_thread(store.history, q[:200], max(0, before))


@router.get("/api/history/{message_id}")
async def history_around(message_id: int):
    """Un resultado del historial en su conversación: lo de justo antes y después."""
    return await asyncio.to_thread(store.history_around, message_id)


class MemoryItemPatch(BaseModel):
    fact: str | None = None
    pinned: bool | None = None


@router.patch("/api/memory/item/{mid}", dependencies=[Depends(same_origin)])
async def patch_memory_item(mid: int, body: MemoryItemPatch):
    try:
        updated = await asyncio.to_thread(store.update_memory, mid, fact=body.fact, pinned=body.pinned)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    if updated is None:
        raise HTTPException(404, "Recuerdo no encontrado")
    return {"ok": True, "item": updated, **await memory()}


@router.get("/api/reminders")
async def get_reminders():
    return {"reminders": store.pending_reminder_items(50)}


@router.delete("/api/reminders/{rid}", dependencies=[Depends(same_origin)])
async def remove_reminder(rid: int):
    store.delete_reminder(rid)
    return {"ok": True, "reminders": store.pending_reminder_items(50)}


@router.post("/api/memory/undo", dependencies=[Depends(same_origin)])
async def undo_tidy():
    """Deshace el último orden automático de los recuerdos."""
    store.undo_tidy()
    return await memory()


class FactIn(BaseModel):
    fact: str


@router.post("/api/memory/forget", dependencies=[Depends(same_origin)])
async def forget_fact(body: FactIn):
    store.delete_memory(body.fact)
    return await memory()


@router.get("/api/meaning")
async def get_meaning():
    return meaning.status()


class MeaningIn(BaseModel):
    enabled: bool


@router.post("/api/meaning", dependencies=[Depends(same_origin)])
async def set_meaning(body: MeaningIn):
    """Ajustes › Memoria › «Recordar también por significado»."""
    await asyncio.to_thread(meaning.set_enabled, body.enabled)
    if body.enabled:
        meaning.warm()
    return meaning.status()


@router.post("/api/meaning/install", dependencies=[Depends(same_origin)])
async def install_meaning():
    """Baja el modelo (unos 122 MB, con su suma SHA-256) si falta. El progreso se ve en GET /api/meaning."""
    if not meaning.runtime_ok():
        raise HTTPException(409, "Falta onnxruntime en el entorno: vuelve a ejecutar el instalador.")
    if not meaning.files_present():
        async def job():
            await meaning.install()
            meaning.warm()
        background(job())
    return meaning.status()
