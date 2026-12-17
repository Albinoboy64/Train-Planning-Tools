"""The test files that cover a set of changed files (stage 2 of the plan to 5.0): `run_tests.py --changed` while
working, and `prepush.py` when the PC is busy and the full suite is left to GitHub.

A test file is picked when it changed itself, when it imports (directly, or through the app's own modules, imports
inside functions included) a changed module of the app (`cwn_compare`, `rstools`, `tpt_qt`, `TrainPlanningTools.py`
or a `packaging` script), or when it names a changed file (a data file, or a script it runs by its path). A changed
file outside any package's code (the test set-up, `conftest.py`, `pyproject.toml`, the pinned packages) picks every
test file: `None` is returned, meaning the whole suite. Prose (the README, notes) picks nothing.

It reads the code's imports, it does not run them: an import made from a string at run time (importlib) is found
only through the file's name being in the test. The full suite before a push stays the rule."""
from __future__ import annotations

import ast
import os
from typing import Dict, Iterable, List, Optional, Set

import ci_scope

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PACKAGES = ("cwn_compare", "rstools", "tpt_qt")
PROSE = (".md", ".txt", ".rst")
# changes that can move any test: the run's own set-up and the packages it runs on
EVERYTHING = ("tests/conftest.py", "tests/stuck_report.py", "pyproject.toml", "requirements.txt",
              "packaging/build-requirements.txt", "packaging/run_tests.py")


def module_of(path: str) -> Optional[str]:
    """The dotted module name of an app or packaging file ('rstools/days.py' -> 'rstools.days', a package's
    __init__.py -> the package), None for anything else."""
    p = path.replace("\\", "/")
    if not p.endswith(".py"):
        return None
    if p == "TrainPlanningTools.py":
        return "TrainPlanningTools"
    if p.startswith("packaging/") and p.count("/") == 1:
        return p[len("packaging/"):-3]
    if p.split("/", 1)[0] in PACKAGES:
        parts = p[:-3].split("/")
        if parts[-1] == "__init__":
            parts = parts[:-1]
        return ".".join(parts)
    return None


def _module_level(tree: ast.AST):
    """The nodes run when a module is imported: its body, and the bodies of its top-level if, try and with blocks,
    not functions or classes' methods (an import inside a function runs only when it is called)."""
    todo = list(getattr(tree, "body", []))
    while todo:
        node = todo.pop()
        yield node
        if isinstance(node, (ast.If, ast.Try, ast.With)):
            for field in ("body", "orelse", "finalbody", "handlers"):
                for child in getattr(node, field, []) or []:
                    todo.extend(child.body if isinstance(child, ast.ExceptHandler) else [child])
        elif isinstance(node, ast.ClassDef):
            todo.extend(n for n in node.body if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)))


def imports_of(path: str, own: Set[str], anywhere: bool = True) -> Set[str]:
    """The app's own modules a file imports, as dotted names in `own`: anywhere in it (inside functions too), or
    with anywhere=False only those run when it is imported."""
    try:
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), path)
    except (OSError, SyntaxError, ValueError):
        return set()
    here = module_of(os.path.relpath(path, ROOT)) or ""
    found: Set[str] = set()

    def add(name: str) -> None:
        while name:                                  # 'rstools.timetable.daymerge' -> it and its packages
            if name in own:
                found.add(name)
            name = name.rpartition(".")[0]
    for node in (ast.walk(tree) if anywhere else _module_level(tree)):
        if isinstance(node, ast.Import):
            for a in node.names:
                add(a.name)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:                           # a relative import, from the file's own package
                pkg = here.split(".")
                pkg = pkg[:len(pkg) - node.level] if here else []
                base = ".".join(pkg + ([base] if base else []))
            add(base)
            for a in node.names:
                add(f"{base}.{a.name}" if base else a.name)
    return found


def _code_files() -> Dict[str, str]:
    """Every app and packaging module: dotted name -> its path."""
    files = {"TrainPlanningTools": os.path.join(ROOT, "TrainPlanningTools.py")}
    for pkg in PACKAGES:
        for folder, _dirs, names in os.walk(os.path.join(ROOT, pkg)):
            for n in names:
                if n.endswith(".py"):
                    full = os.path.join(folder, n)
                    name = module_of(os.path.relpath(full, ROOT))
                    if name:
                        files[name] = full
    for n in os.listdir(os.path.join(ROOT, "packaging")):
        if n.endswith(".py"):
            files[n[:-3]] = os.path.join(ROOT, "packaging", n)
    return files


def _test_files() -> List[str]:
    folder = os.path.join(ROOT, "tests")
    return sorted(f"tests/{n}" for n in os.listdir(folder) if n.startswith("test_") and n.endswith(".py"))


def tests_for(changed: Iterable[str]) -> Optional[List[str]]:
    """The test files (as 'tests/test_x.py') that cover the changed files, [] when none do (prose only), None when
    the whole suite should run."""
    changed = [c.replace("\\", "/") for c in changed if c]
    if any(c in EVERYTHING for c in changed):
        return None
    code = _code_files()
    own = set(code)
    # between the app's modules only the imports made on import count: imports inside functions (made lazily, to keep
    # start-up quick) join nearly every module to every other, so --changed would pick the whole suite every time
    graph = {name: imports_of(path, own, anywhere=False) for name, path in code.items()}
    tests = _test_files()
    picked: Set[str] = set()
    hit_modules: Set[str] = set()
    named: List[str] = []                             # files a test may name rather than import
    for c in changed:
        if c.startswith("tests/"):
            if c in tests:
                picked.add(c)
            elif c.endswith(".py"):                  # a helper module of the tests' own
                named.append(os.path.splitext(os.path.basename(c))[0])
            else:                                    # a fixture file
                named.append(os.path.basename(c))
            continue
        mod = module_of(c)
        if mod:
            hit_modules.add(mod)
            if not c.endswith("__init__.py"):
                named.append(os.path.basename(c))
        elif c in ci_scope.PROSE:                    # (the top-level prose the CI's own scope calls prose)
            continue
        elif c.lower().endswith(PROSE) or c.startswith((".github/", "docs/")):
            named.append(os.path.basename(c))        # the tests that read it (the workflows, the notices, the pins;
                                                     # audit 5: these picked no test at all)
        elif c.split("/", 1)[0] in PACKAGES or c.startswith("packaging/"):
            named.append(os.path.basename(c))        # a data file shipped with the code: the tests that name it,
            folder = c.rsplit("/", 1)[0]             # and those that import the code beside it
            hit_modules |= {m for m, p in code.items()
                            if os.path.dirname(os.path.relpath(p, ROOT)).replace("\\", "/") == folder}
        else:
            return None                              # something else the tests may rest on
    # every module that reaches a changed one through the app's imports: those that import it directly, even inside a
    # function (the Stats Pack's engine imports each task's module when it runs), then their importers on import
    reaches = set(hit_modules) | {m for m, p in code.items() if imports_of(p, own) & hit_modules}
    grew = True
    while grew:
        grew = False
        for m, deps in graph.items():
            if m not in reaches and deps & reaches:
                reaches.add(m)
                grew = True
    for t in tests:
        full = os.path.join(ROOT, t)
        if imports_of(full, own) & reaches:
            picked.add(t)
            continue
        if named:
            try:
                with open(full, encoding="utf-8") as fh:
                    text = fh.read()
            except OSError:
                continue
            if any(n in text for n in named):
                picked.add(t)
    return sorted(picked)
