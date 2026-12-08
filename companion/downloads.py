"""Descargas de modelos con su suma SHA-256 (memoria por significado, reconocer tu voz).

Cada archivo va a `<nombre>.part` y solo pasa a su nombre si su SHA-256 coincide: una descarga cortada o cambiada no
se usa. Lo que ya está y mide lo que debe no se vuelve a bajar. El progreso queda en el diccionario `progress` que
lee la interfaz (status «descargando» / «lista», percent, error).
"""
import hashlib
import logging
from pathlib import Path

import httpx

log = logging.getLogger("companion.downloads")


def complete(folder: Path, name: str, size: int) -> bool:
    """El archivo está y mide lo que debe (si un día cambia el modelo, el de antes cuenta como que falta)."""
    try:
        return (folder / name).stat().st_size == size
    except OSError:
        return False


async def fetch(files: dict[str, tuple[str, int, str]], folder: Path, progress: dict, what: str):
    """Baja a `folder` lo que falte de `files` ({nombre: (dirección, bytes, SHA-256)})."""
    if progress.get("status") == "descargando":
        return
    progress.update(status="descargando", percent=0, error="")
    todo = [name for name, (_, size, _) in files.items() if not complete(folder, name, size)]
    total = sum(files[n][1] for n in todo) or 1
    done = 0
    folder.mkdir(parents=True, exist_ok=True)
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(90, connect=10), follow_redirects=True,
                                     headers={"User-Agent": "companion-instalador"}) as client:
            for name in todo:
                url, _, want = files[name]
                part = folder / f"{name}.part"
                digest = hashlib.sha256()
                async with client.stream("GET", url) as r:
                    r.raise_for_status()
                    with open(part, "wb") as f:
                        async for chunk in r.aiter_bytes(1 << 16):
                            f.write(chunk)
                            digest.update(chunk)
                            done += len(chunk)
                            progress["percent"] = min(99, round(100 * done / total))
                if digest.hexdigest() != want:
                    part.unlink(missing_ok=True)
                    raise ValueError(f"{name} no coincide con su suma SHA-256")
                part.replace(folder / name)
        progress.update(status="lista", percent=100, error="")
    except ValueError as e:
        log.warning("Descarga de %s descartada: %s", what, e)
        progress.update(status="", error="El archivo descargado no es el esperado; no se usó. Vuelve a intentarlo.")
    except (httpx.HTTPError, OSError) as e:
        log.warning("No pude descargar %s: %s", what, type(e).__name__)
        progress.update(status="", error=f"Se cortó la descarga ({type(e).__name__}). Vuelve a intentarlo.")
