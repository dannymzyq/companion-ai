"""Lo que vigilan juntas la CI y las pruebas rápidas sobre el propio repositorio (4 dic 2026):
- las acciones de GitHub van fijadas por commit, y Dependabot las mantiene al día;
- la comprobación semanal de vulnerabilidades encuentra la versión de Electron y de three.js en sus scripts;
- no hay nombres sin definir ni imports sobrantes en el código de Python (scripts/herramientas/revisar_python.py).
"""
import importlib.util
import re
import unittest

from tests import ROOT


def herramienta(nombre: str):
    path = ROOT / "scripts" / "herramientas" / f"{nombre}.py"
    spec = importlib.util.spec_from_file_location(f"herramienta_{nombre}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# La copia instalada (la app del Mac corre aquí sus pruebas rápidas) no lleva .github/ ni movil/.
SIN_GITHUB = not (ROOT / ".github").is_dir()
SIN_MOVIL = not (ROOT / "movil").is_dir()


@unittest.skipIf(SIN_GITHUB, "la copia instalada no lleva .github/")
class Acciones(unittest.TestCase):
    def test_fijadas_por_commit_con_su_version(self):
        sueltas = []
        for wf in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
            for n, line in enumerate(wf.read_text(encoding="utf-8").splitlines(), 1):
                m = re.match(r"^\s*(?:- )?uses:\s*(\S+)(.*)$", line)
                if not m or m.group(1).startswith("./"):
                    continue
                if not re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", m.group(1)) or not re.match(r"\s+#\s*\S", m.group(2)):
                    sueltas.append(f"{wf.name}:{n}: {line.strip()}")
        self.assertEqual(sueltas, [], "cada acción va como dueño/acción@<sha de 40> # versión")

    def test_dependabot_vigila_las_acciones(self):
        text = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
        self.assertIn("package-ecosystem: github-actions", text)


@unittest.skipIf(SIN_MOVIL, "la copia instalada no lleva movil/")
class VersionesDeJavaScript(unittest.TestCase):
    def test_la_revision_semanal_encuentra_electron_y_three(self):
        found, missing = herramienta("revisar_dependencias").npm_pins()
        self.assertEqual(missing, [])
        paquetes = {name for _, name, _ in found}
        self.assertEqual(paquetes, {"electron", "three", "@pixiv/three-vrm"})
        for _, name, version in found:
            self.assertRegex(version, r"^\d+\.\d+\.\d+$", name)


class ErroresDePython(unittest.TestCase):
    def test_sin_nombres_sin_definir_ni_imports_sobrantes(self):
        rp = herramienta("revisar_python")
        problemas = [p for path in rp.files() for p in rp.check_file(path)]
        self.assertEqual(problemas, [])

    def test_la_revision_encuentra_lo_que_debe(self):
        rp = herramienta("revisar_python")
        src = ("import os\nimport json  # noqa: F401\nfrom x import y as y\n"
               "try:\n    import torch\nexcept ImportError:\n    torch = None\n"
               "def f(n: 'Path'):\n    import re\n    return sin_definir + n\n")
        tree = rp.ast.parse(src)
        self.assertEqual(rp.unused_imports(tree, src.splitlines()), [(1, "os"), (9, "re")])
        names = [name for _, _, name in rp.undefined_names(rp.symtable.symtable(src, "x.py", "exec"))]
        self.assertEqual(names, ["sin_definir"])          # «'Path'» es texto: no se evalúa al importar


if __name__ == "__main__":
    unittest.main()
