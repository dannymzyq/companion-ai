"""Errores de Python que hoy solo saldrían al ejecutar: nombres sin definir e imports que sobran.

    python scripts/herramientas/revisar_python.py

Hace lo mismo que las reglas F821 (nombre sin definir) y F401 (import sin usar) de pyflakes y Ruff, pero con la
biblioteca estándar (`symtable` y `ast`), para correr dentro de las pruebas rápidas (tests/test_repositorio.py) sin
instalar nada, aquí y en la CI. Revisa companion/, voz/, scripts/ y tests/. No cuenta:
- los `__init__.py`, los nombres de `__all__` ni los `import x as x` (reexportan a propósito);
- los imports dentro de un `try` que captura ImportError (comprueban si algo está instalado);
- las líneas con `# noqa`;
- los archivos con `from x import *` (no se sabe qué nombres traen).
"""
import ast
import builtins
import os
import symtable
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FOLDERS = ("companion", "voz", "scripts", "tests")
SKIP_PARTS = {"__pycache__", "vendor", "node_modules"}
# Lo que existe sin definirlo: los nombres propios de todo módulo y los integrados (WindowsError solo existe en Windows,
# y la CI de Linux también revisa el código de Windows).
KNOWN = set(dir(builtins)) | {"__file__", "__name__", "__doc__", "__spec__", "__loader__", "__package__",
                              "__builtins__", "__path__", "__annotations__", "__dict__", "__cached__", "__debug__",
                              "WindowsError"}
IMPORT_ERRORS = {"ImportError", "ModuleNotFoundError", "Exception", "BaseException", "OSError"}


def files(folders=FOLDERS):
    """Los .py de esas carpetas, sin entrar en entornos (`voz/.venv`), cachés ni librerías descargadas."""
    for folder in folders:
        for here, dirs, names in os.walk(ROOT / folder):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_PARTS and not d.startswith("."))
            yield from (Path(here) / n for n in sorted(names) if n.endswith(".py"))


def _scopes(table):
    yield table
    for child in table.get_children():
        yield from _scopes(child)


def undefined_names(table) -> list[tuple[int, str, str]]:
    """(línea del ámbito, ámbito, nombre) de cada nombre que se lee y no está definido en ninguna parte."""
    defined = {s.get_name() for s in table.get_symbols() if s.is_assigned() or s.is_imported() or s.is_parameter()}
    for scope in _scopes(table):
        for s in scope.get_symbols():
            if s.is_declared_global() and (s.is_assigned() or s.is_imported()):
                defined.add(s.get_name())         # `global x` en una función que la asigna: también es del módulo
    out = []
    for scope in _scopes(table):
        for s in scope.get_symbols():
            name = s.get_name()
            if not s.is_referenced() or name in defined or name in KNOWN:
                continue
            if scope is table or (s.is_global() and not s.is_free()):
                where = "el módulo" if scope is table else scope.get_name()
                out.append((scope.get_lineno(), where, name))
    return out


def _annotation_names(node) -> set[str]:
    """Nombres dentro de anotaciones escritas como texto («"Session"»), que un import puede estar usando."""
    out = set()
    for sub in ast.walk(node):
        anns = []
        if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
            anns = [a.annotation for a in (*sub.args.posonlyargs, *sub.args.args, *sub.args.kwonlyargs,
                                           sub.args.vararg, sub.args.kwarg) if a is not None] + [sub.returns]
        elif isinstance(sub, ast.AnnAssign):
            anns = [sub.annotation]
        for ann in anns:
            for const in ast.walk(ann) if ann is not None else ():
                if isinstance(const, ast.Constant) and isinstance(const.value, str):
                    try:
                        out |= {n.id for n in ast.walk(ast.parse(const.value, mode="eval")) if isinstance(n, ast.Name)}
                    except SyntaxError:
                        pass
    return out


def _loaded(node) -> set[str]:
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Store)} \
        | _annotation_names(node)


def _exported(tree) -> set[str]:
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
            if isinstance(node.value, (ast.List, ast.Tuple)):
                return {e.value for e in node.value.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)}
    return set()


def _guarded(handlers) -> bool:
    for h in handlers:
        names = h.type.elts if isinstance(h.type, ast.Tuple) else [h.type]
        if h.type is None or any(isinstance(n, ast.Name) and n.id in IMPORT_ERRORS for n in names):
            return True
    return False


def unused_imports(tree, lines) -> list[tuple[int, str]]:
    """(línea, nombre) de cada import que no se usa en su ámbito (el módulo o la función donde está)."""
    out = []
    exported = _exported(tree)
    module_used = _loaded(tree)

    def visit(node, scope, used, guarded):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                visit(child, child, _loaded(child), False)
            elif isinstance(child, ast.Try) or getattr(ast, "TryStar", None) and isinstance(child, ast.TryStar):
                inner = guarded or _guarded(child.handlers)
                for part in child.body:
                    visit_stmt(part, scope, used, inner)
                for part in (*child.handlers, *child.orelse, *child.finalbody):
                    visit(part, scope, used, guarded) if not isinstance(part, ast.stmt) else \
                        visit_stmt(part, scope, used, guarded)
            elif isinstance(child, (ast.Import, ast.ImportFrom)):
                check(child, scope, used, guarded)
            else:
                visit(child, scope, used, guarded)

    def visit_stmt(stmt, scope, used, guarded):
        if isinstance(stmt, (ast.Import, ast.ImportFrom)):
            check(stmt, scope, used, guarded)
        else:
            wrapper = ast.Module(body=[stmt], type_ignores=[])
            visit(wrapper, scope, used, guarded)

    def check(node, scope, used, guarded):
        if guarded or (isinstance(node, ast.ImportFrom) and node.module == "__future__"):
            return
        text = " ".join(lines[node.lineno - 1:(node.end_lineno or node.lineno)])
        if "# noqa" in text:
            return
        for alias in node.names:
            if alias.asname and alias.asname == alias.name.split(".")[-1] and alias.asname == alias.name:
                continue                                     # `import x as x`: reexporta a propósito
            local = alias.asname or alias.name.split(".")[0]
            if local in used or (scope is tree and local in exported):
                continue
            out.append((node.lineno, alias.asname or alias.name))

    visit(tree, tree, module_used, False)
    return out


def check_file(path: Path) -> list[str]:
    rel = path.relative_to(ROOT).as_posix()
    source = path.read_text(encoding="utf-8-sig")
    try:
        tree = ast.parse(source, rel)
        table = symtable.symtable(source, rel, "exec")
    except SyntaxError as e:
        return [f"{rel}:{e.lineno}: no compila: {e.msg}"]
    if any(isinstance(n, ast.ImportFrom) and any(a.name == "*" for a in n.names) for n in ast.walk(tree)):
        return []
    lines = source.splitlines()
    problems = [f"{rel}:{line}: nombre sin definir «{name}» (en {where})" for line, where, name in undefined_names(table)
                if "# noqa" not in (lines[line - 1] if 0 < line <= len(lines) else "")]
    if path.name != "__init__.py":
        problems += [f"{rel}:{line}: import sin usar «{name}»" for line, name in unused_imports(tree, lines)]
    return problems


def main() -> int:
    problems = [p for path in files() for p in check_file(path)]
    for p in problems:
        print(p)
    print(f"{len(problems)} problema(s)" if problems else "Sin nombres sin definir ni imports sobrantes.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
