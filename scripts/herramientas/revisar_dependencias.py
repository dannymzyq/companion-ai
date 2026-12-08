"""Busca en OSV (https://osv.dev) vulnerabilidades conocidas en las versiones fijadas del proyecto.

    python scripts/herramientas/revisar_dependencias.py

Revisa requirements.lock, requirements-mac.lock, voz/requirements.lock, voz/requirements-mac.lock y
rust-live/Cargo.lock, y las librerías de JavaScript que no tienen lock porque su versión va fijada en el script que
las descarga: Electron (instalar_escritorio.ps1), three.js y three-vrm (setup.ps1 y movil/scripts/vendor.sh).
Falla (código 1) si aparece una que no esté aceptada, con su motivo, en
scripts/herramientas/dependencias_aceptadas.txt. Los avisos informativos de RustSec («sin mantenimiento») se enseñan
pero no hacen fallar.

Solo manda a OSV el nombre y la versión de cada paquete, lo mismo que ya está en el repositorio público. La CI la
pasa cada lunes y cuando cambia un lock (.github/workflows/dependencias.yml): si falla, GitHub avisa por correo.
Usa solo la biblioteca estándar, para correr sin instalar nada.
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ACCEPTED = Path(__file__).with_name("dependencias_aceptadas.txt")
LOCKS = {
    "requirements.lock": "PyPI",
    "requirements-mac.lock": "PyPI",
    "voz/requirements.lock": "PyPI",
    "voz/requirements-mac.lock": "PyPI",
    "rust-live/Cargo.lock": "crates.io",
}
# Las de JavaScript: (paquete de npm, expresión que saca la versión del script). Si una deja de encontrarse (alguien
# cambió el script), la revisión falla en vez de dejar de mirarla sin avisar.
NPM_PINS = {
    "scripts/instalacion/instalar_escritorio.ps1": [("electron", r'\$Version = "([0-9][0-9.]*)"')],
    "scripts/instalacion/setup.ps1": [("three", r'(?m)^\$three = "([0-9][0-9.]*)"'),
                                      ("@pixiv/three-vrm", r'(?m)^\$vrm = "([0-9][0-9.]*)"')],
    "movil/scripts/vendor.sh": [("three", r"(?m)^THREE=([0-9][0-9.]*)"), ("@pixiv/three-vrm", r"\bVRM=([0-9][0-9.]*)")],
}
API = "https://api.osv.dev/v1"


def pins(lock: str, ecosystem: str) -> list[tuple[str, str]]:
    path = ROOT / lock
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8")
    if ecosystem == "PyPI":
        found = re.findall(r"(?m)^([A-Za-z0-9_.\-]+)==([^\s;\\#]+)", text)
        return [(name.lower(), version) for name, version in found]
    out = []
    for block in text.split("[[package]]")[1:]:        # solo los de crates.io (no el propio companion-live)
        name = re.search(r'(?m)^name = "([^"]+)"', block)
        version = re.search(r'(?m)^version = "([^"]+)"', block)
        if name and version and re.search(r'(?m)^source = "registry\+', block):
            out.append((name.group(1), version.group(1)))
    return out


def npm_pins() -> tuple[list[tuple[str, str, str]], list[str]]:
    """(script, paquete, versión) de cada librería de JavaScript, y lo que no se encontró."""
    found, missing = [], []
    for script, specs in NPM_PINS.items():
        path = ROOT / script
        text = path.read_text(encoding="utf-8-sig") if path.is_file() else ""
        for name, pattern in specs:
            m = re.search(pattern, text)
            if m:
                found.append((script, name, m.group(1)))
            else:
                missing.append(f"{name} en {script}")
    return found, missing


def call(path: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{API}{path}", data=data, headers={"Content-Type": "application/json"},
                                 method="POST" if data else "GET")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except OSError:
            if attempt == 2:
                raise
    return {}


def accepted_entries() -> dict[str, str]:
    """Las aceptadas, una por línea con su motivo (# para comentarios): el id de OSV, o «paquete==versión» para todas
    las de esa versión (en cuanto cambia la versión, vuelven a salir y hay que pensarlo otra vez)."""
    out = {}
    if ACCEPTED.is_file():
        for line in ACCEPTED.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                key, _, why = line.partition(" ")
                out[key.lower() if "==" in key else key] = why.strip()
    return out


def informational(vuln: dict) -> bool:
    """Los avisos informativos de RustSec (sin mantenimiento, unsound): OSV los marca en `database_specific`."""
    marks = [vuln.get("database_specific") or {}, *((a.get("database_specific") or {}) for a in vuln.get("affected") or [])]
    return any(m.get("informational") for m in marks)


def fixed_in(vuln: dict, name: str) -> list[str]:
    out = set()
    for affected in vuln.get("affected") or []:
        if str((affected.get("package") or {}).get("name", "")).lower() != name.lower():
            continue
        for rng in affected.get("ranges") or []:
            for event in rng.get("events") or []:
                if "fixed" in event and re.match(r"^\d", event["fixed"]):
                    out.add(event["fixed"])
    return sorted(out)


def main() -> int:
    where: dict[tuple[str, str, str], list[str]] = {}
    for lock, ecosystem in LOCKS.items():
        for name, version in pins(lock, ecosystem):
            where.setdefault((ecosystem, name, version), []).append(lock)
    js, missing = npm_pins()
    for script, name, version in js:
        where.setdefault(("npm", name, version), []).append(script)
    if missing:
        print("No encontré la versión fijada de:", "; ".join(missing), "(¿cambió el script? actualiza NPM_PINS)")
        return 1
    keys = list(where)
    print(f"Paquetes revisados: {len(keys)} en {len(LOCKS)} locks y {len(NPM_PINS)} scripts de descarga")
    hits: dict[tuple[str, str, str], list[str]] = {}
    for i in range(0, len(keys), 500):
        chunk = keys[i:i + 500]
        res = call("/querybatch", {"queries": [{"package": {"ecosystem": e, "name": n}, "version": v} for e, n, v in chunk]})
        for key, result in zip(chunk, res.get("results") or []):
            ids = [v["id"] for v in result.get("vulns") or []]
            if ids:
                hits[key] = ids
    accepted = accepted_entries()
    new = notes = 0
    used = set()
    for (ecosystem, name, version), ids in sorted(hits.items()):
        vulns = [call(f"/vulns/{vid}") for vid in ids]
        # Un aviso informativo de RustSec y sus alias de GitHub cuentan igual: solo se enseñan.
        notice = {v["id"] for v in vulns if informational(v)}
        for v in vulns:
            if v["id"] in notice:
                notice |= set(v.get("aliases") or [])
            elif notice & set(v.get("aliases") or []):
                notice.add(v["id"])
        pin = f"{name}=={version}".lower()
        print(f"\n{name} {version} ({', '.join(where[(ecosystem, name, version)])})")
        for v in vulns:
            vid = v["id"]
            alias = ", ".join(a for a in v.get("aliases") or [] if a.startswith("CVE-"))
            text = (v.get("summary") or v.get("details") or "").strip()
            summary = text.splitlines()[0][:110] if text else ""
            fixed = ", ".join(fixed_in(v, name)) or "sin versión arreglada"
            if vid in accepted or pin in accepted:
                used.add(vid if vid in accepted else pin)
                state = "aceptada"
            elif vid in notice:
                notes += 1
                state = "aviso"
            else:
                new += 1
                state = "NUEVA"
            print(f"  [{state}] {vid}{f' ({alias})' if alias else ''}: {summary} · arreglada en: {fixed}")
    stale = sorted(set(accepted) - used)
    if stale:
        print("\nAceptadas que ya no aparecen (se pueden quitar de la lista):", ", ".join(stale))
    if new:
        print(f"\n{new} vulnerabilidad(es) nueva(s): actualiza el paquete o, si no afecta, acéptala con su motivo en "
              f"{ACCEPTED.relative_to(ROOT).as_posix()}.")
        return 1
    print(f"\nSin vulnerabilidades nuevas ({len(used)} aceptada(s), {notes} aviso(s) informativo(s)).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
