"""Lo que comparten companion/server.py y sus routers (api_memory.py, api_desktop.py): quién puede llamar (solo
la propia interfaz en esta PC, contra otras páginas web y el DNS rebinding) y las tareas de fondo que no frenan una
respuesta."""
import asyncio

from fastapi import Header, HTTPException, Request

from . import pairing
from .config import settings

_tasks: set = set()


def background(coro):
    """Tarea que no frena la respuesta (cargar o descargar el modelo local, bajar un modelo…)."""
    task = asyncio.create_task(coro)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


# ---------------------------------------------------------------- seguridad local
LOCAL_HOSTS = {"127.0.0.1", "localhost", *({settings.host} if settings.host not in ("127.0.0.1", "localhost", "0.0.0.0") else set())}


def host_name(host_header: str | None) -> str:
    raw = (host_header or "").strip().lower()
    if raw.startswith("["):                                     # IPv6: [::1]:8200
        return raw[1:].split("]")[0]
    return raw.split(":")[0]


def host_is_local(host_header: str | None) -> bool:
    return host_name(host_header) in LOCAL_HOSTS


def is_local(request: Request) -> bool:
    return pairing.is_loopback(request.client.host if request.client else None) and host_is_local(request.headers.get("host"))


def origin_ok(origin: str | None, *, paired: bool = False) -> bool:
    """Solo la propia interfaz puede hablar con el servidor; otras páginas web abiertas en el navegador, no."""
    if not origin:
        return True                       # clientes que no son navegador (scripts de prueba)
    allowed = {f"http://{h}:{settings.port}" for h in ("127.0.0.1", "localhost")}
    if paired:                                    # la página del teléfono, por https (o por http sin certificado)
        allowed |= {f"{scheme}://{ip}:{settings.port}" for scheme in ("https", "http") for ip in pairing.lan_hosts()}
    return origin in allowed


def same_origin(request: Request, origin: str | None = Header(default=None)):
    """Para lo que cambia algo: solo la propia interfaz en esta PC (un teléfono emparejado ya se frena antes)."""
    sfs = (request.headers.get("sec-fetch-site") or "").strip().lower()
    if sfs and sfs not in ("same-origin", "none"):
        raise HTTPException(403, "Origen no permitido")
    if not origin_ok(origin):
        raise HTTPException(403, "Origen no permitido")
