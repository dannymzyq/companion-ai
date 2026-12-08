"""El núcleo del teléfono (movil/core) dentro de las pruebas rápidas (7 dic 2026).

- Sus propias pruebas (movil/core/pruebas.mjs), con el mismo Node que las de la web (tests/test_web_js.py).
- La interfaz es la misma web/index.html en un WebView, y el teléfono busca, oculta o recoloca elementos por su id. Si la
  PC quita o renombra uno, en el teléfono deja de funcionar algo sin que nada falle (así se perdió «Abrir PC» en 0.11.0
  al renombrar #tab-memoria). Esta prueba exige que cada id que nombra movil/core exista en index.html o lo cree el
  propio teléfono.
"""
import os
import re
import subprocess
import unittest

from tests import ROOT
from tests.test_web_js import js_runtime

CORE = ROOT / "movil" / "core"
INDEX = ROOT / "web" / "index.html"

# `$('id')` / getElementById('id') y los selectores con #id (en CSS o querySelector). Un color (#fff, #a78bfa) o una
# parte de un enlace (#fp=…) no son ids.
LOOKUP = re.compile(r"""(?:\$|getElementById)\(\s*['"]([A-Za-z][\w-]*)['"]""")
SELECTOR = re.compile(r"#([A-Za-z][\w-]*)\b(?!=)")
HEX = re.compile(r"[0-9a-fA-F]{3,8}")
# Alternativas a propósito: el teléfono prueba primero el nombre nuevo y luego el de antes («0.11.0 renombró la pestaña»).
FALLBACK = re.compile(r"""\|\|\s*\$\(\s*['"]([A-Za-z][\w-]*)['"]""")


def phone_ids():
    """{id: [archivos]} de lo que nombra movil/core, sin las alternativas para versiones anteriores."""
    found = {}
    for f in sorted(CORE.glob("*.js")):
        if f.name == "pruebas.mjs":
            continue
        text = f.read_text(encoding="utf-8")
        old = set(FALLBACK.findall(text))
        for m in [*LOOKUP.findall(text), *SELECTOR.findall(text)]:
            if HEX.fullmatch(m) or m in old:
                continue
            found.setdefault(m, []).append(f.name)
    return found


def own_ids():
    """Los ids que el teléfono crea él mismo (id="…" o id: '…' en sus plantillas)."""
    ids = set()
    for f in CORE.glob("*.js"):
        ids |= set(re.findall(r"""\bid\s*=\s*["']([\w-]+)["']""", f.read_text(encoding="utf-8")))
        ids |= set(re.findall(r"""\.id\s*=\s*["']([\w-]+)["']""", f.read_text(encoding="utf-8")))
    return ids


@unittest.skipUnless(CORE.is_dir(), "la copia instalada (la del Mac) no lleva movil/")
class Movil(unittest.TestCase):
    def test_ids_que_usa_el_telefono(self):
        html = INDEX.read_text(encoding="utf-8")
        web = set(re.findall(r"""\bid=["']([\w-]+)["']""", html))
        web |= set(re.findall(r"""\.id\s*=\s*["']([\w-]+)["']""",
                              "".join(p.read_text(encoding="utf-8") for p in (ROOT / "web" / "js").rglob("*.js"))))
        mine = own_ids()
        missing = {i: fs for i, fs in phone_ids().items() if i not in web and i not in mine}
        self.assertEqual(missing, {}, "movil/core nombra ids que ya no están en web/index.html: si la PC los quitó o "
                                      "renombró, cambia también el teléfono")

    def test_pruebas_del_nucleo_movil(self):
        cmd, extra = js_runtime()
        if not cmd:
            self.skipTest("sin Node (20.19+ o 22.7+) ni el Electron de desktop/electron")
        r = subprocess.run([*cmd, str(CORE / "pruebas.mjs")], cwd=ROOT, env={**os.environ, **extra},
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-6000:])
        self.assertIn("Todas bien", r.stdout)


if __name__ == "__main__":
    unittest.main()
