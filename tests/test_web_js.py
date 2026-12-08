"""Las pruebas de JavaScript de la interfaz (tests/js/pruebas_web.mjs) dentro de las rápidas (5 dic 2026): los textos
de las tarjetas de Ajustes, el modo que se ve y las tablas del personaje (cada emoción y gesto del modelo con su
animación, y cada animación sin fallos ni NaN). Con Node si lo hay y, si no, con el que lleva Electron
(desktop/electron, ELECTRON_RUN_AS_NODE=1), porque en la PC no hay Node. Sin ninguno de los dos, se saltan; la CI las
corre además con Node 22 en su propio paso.
"""
import os
import re
import shutil
import subprocess
import unittest

from tests import ROOT

SCRIPT = ROOT / "tests" / "js" / "pruebas_web.mjs"


def _loads_web_modules(major: int, minor: int) -> bool:
    """Los .js de web/js no tienen package.json: hace falta un Node que los reconozca como módulos por su sintaxis."""
    return major >= 23 or (major == 22 and minor >= 7) or (major == 20 and minor >= 19)


def js_runtime():
    """(orden, entorno extra) con el que correr un .mjs, o (None, None)."""
    candidates = []
    if node := shutil.which("node"):
        candidates.append(([node], {}))
    exe = ROOT / "desktop" / "electron" / ("electron.exe" if os.name == "nt" else "electron")
    if exe.is_file():
        candidates.append(([str(exe)], {"ELECTRON_RUN_AS_NODE": "1"}))
    for cmd, extra in candidates:
        try:
            out = subprocess.run([*cmd, "-p", "process.versions.node"], capture_output=True, text=True, timeout=60,
                                 env={**os.environ, **extra}).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            continue
        m = re.match(r"(\d+)\.(\d+)", out)
        if m and _loads_web_modules(int(m[1]), int(m[2])):
            return cmd, extra
    return None, None


class PruebasWeb(unittest.TestCase):
    def test_pruebas_web_js(self):
        cmd, extra = js_runtime()
        if not cmd:
            self.skipTest("sin Node (20.19+ o 22.7+) ni el Electron de desktop/electron")
        r = subprocess.run([*cmd, str(SCRIPT)], cwd=ROOT, env={**os.environ, **extra}, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-6000:])
        self.assertIn("Todas bien", r.stdout)


if __name__ == "__main__":
    unittest.main()
