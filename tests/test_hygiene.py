"""Batch 10 of the audit (finished in 3.42.36): docs and repository hygiene. Synthetic data only."""
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from shared_fixtures import ROOT, read_repo as _read


# ------------------------------------------------------------------ LOW-130 (TEST-47): fleet.csv left alone
def test_fleet_csv_not_rewritten_and_keeps_columns(tmp_path, monkeypatch):
    """An unchanged copy of the built-in fleet table is not saved again on every first load (the default's own
    "Unknown" no longer counts as a cell to fill), nor is one with a built-in class the user removed, which stays
    removed (5.0.36); a class new in a version still arrives, and the user's extra column survives that."""
    import csv
    import json
    from rstools.statspack import fleet
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    path = tmp_path / "TrainPlanningTools" / "fleet.csv"
    path.parent.mkdir(parents=True, exist_ok=True)

    def load():
        monkeypatch.setattr(fleet, "_CHECKED", [])
        monkeypatch.setattr(fleet, "_LOADED", {})
        fleet.FleetTable.load()
    load()                                                   # the first run writes the built-in table
    assert path.exists()
    os.utime(path, (1_000_000, 1_000_000))
    load()
    assert os.path.getmtime(path) == 1_000_000               # nothing to change: not written again

    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    hdr = [*rows[0].keys(), "My notes"]
    for r in rows:
        r["My notes"] = "mine" if r["Class Name"] == "377/4" else ""
    gone = rows.pop()["Class Name"]                          # a built-in class the user removes
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, hdr)
        w.writeheader()
        w.writerows(rows)
    os.utime(path, (1_000_000, 1_000_000))
    load()
    assert os.path.getmtime(path) == 1_000_000               # (not put back, and the file not written again)
    seen = path.with_name("fleet_seen.json")                 # the same class as one new in this version: not given yet
    given = json.loads(seen.read_text(encoding="utf-8"))
    given["rows"].remove(gone)
    seen.write_text(json.dumps(given), encoding="utf-8")
    load()
    with open(path, encoding="utf-8-sig", newline="") as fh:
        after = list(csv.DictReader(fh))
    assert [r["Class Name"] for r in after] == [*(r["Class Name"] for r in rows), gone]
    assert next(r for r in after if r["Class Name"] == "377/4")["My notes"] == "mine"


# ------------------------------------------------------------------ IMP-28: an exe on a network share
def test_exe_on_a_share_keeps_its_data_in_downloads(tmp_path, monkeypatch):
    """Owner decision: an exe run from a network share keeps TrainPlanningTools-data in the local Downloads
    folder, never on the share; with Downloads on a share too, %LOCALAPPDATA% is used."""
    from rstools import branding, fsutil
    share, downloads, appdata = tmp_path / "share", tmp_path / "Downloads", tmp_path / "appdata"
    for d in (share, downloads, appdata):
        d.mkdir()
    monkeypatch.setenv("LOCALAPPDATA", str(appdata))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(share / "TrainPlanningTools.exe"))
    monkeypatch.setattr(fsutil, "downloads_dir", lambda: str(downloads))
    networked = {str(share)}
    monkeypatch.setattr(fsutil, "is_network_path", lambda p: os.path.abspath(p) in networked)

    branding._chosen.clear()
    assert branding.settings_dir() == str(downloads / branding.PORTABLE_FOLDER)
    assert not (share / branding.PORTABLE_FOLDER).exists()

    networked.add(str(downloads))
    branding._chosen.clear()
    assert branding.settings_dir() == str(appdata / branding.FOLDER)

    networked.clear()                                        # a local exe keeps its data beside itself
    branding._chosen.clear()
    assert branding.settings_dir() == str(share / branding.PORTABLE_FOLDER)
    branding._chosen.clear()


# ------------------------------------------------------------------ LOW-83, LOW-128 (TEST-47): version history
def test_changelog_has_no_pointer_line():
    """The CHANGELOG no longer links to itself; the README points to it before its first entry and keeps the
    number of versions it says it keeps."""
    changelog, readme = _read("CHANGELOG.md"), _read("README.md")
    older = _read("CHANGELOG-3.md")
    assert "](CHANGELOG.md)" not in changelog and "](CHANGELOG-3.md)" in changelog and "](CHANGELOG-3.md)" not in older
    history = readme.split("\n## Version history\n", 1)[1].split("\n## ", 1)[0]
    pointer, first = history.index("CHANGELOG.md"), history.index("\n**")
    assert pointer < first
    assert "last four versions" in history[:first]
    assert len(re.findall(r"^\*\*\d+\.\d+\.\d+\*\*", history, re.M)) == 4
    # no version is in both, and the CHANGELOG starts where the README stops
    def versions(t):
        return re.findall(r"^\*\*(\d+\.\d+\.\d+)\*\*", t, re.M)
    assert not set(versions(history)) & set(versions(changelog))
    # versions before 4.0.0 are in a file of their own, and only there
    assert versions(older) and all(int(v.split(".")[0]) < 4 for v in versions(older))
    assert not [v for v in versions(changelog) if int(v.split(".")[0]) < 4]
    last = tuple(int(x) for x in versions(history)[-1].split("."))
    assert tuple(int(x) for x in versions(changelog)[0].split(".")) < last
    # the newest entry is the version being released (a bump without its entry, or the reverse, is caught here)
    from cwn_compare import __version__
    assert versions(history)[0] == __version__


# ------------------------------------------------------------------ LOW-84, LOW-85: links that work
def _headings_anchors(text: str) -> set:
    return {re.sub(r"[^\w\- ]", "", h.strip().lower()).replace(" ", "-") for h in re.findall(r"^#+ (.*)$", text, re.M)}


def test_readme_links_work_in_the_portable_zip():
    """The README is shipped in the portable zip without the repository's files (LICENSE goes in as
    LICENSE.txt), so it links to them by their full address; links within the README still use anchors that
    exist."""
    readme = _read("README.md")
    targets = re.findall(r"\]\(([^)\s]+)\)", readme) + re.findall(r'<img src="([^"]+)"', readme)
    relative = [t for t in targets if not t.startswith(("http://", "https://", "#", "mailto:"))]
    assert relative == []
    anchors = _headings_anchors(readme)
    assert [a for a in re.findall(r"\]\(#([^)]+)\)", readme) if a not in anchors] == []


def test_changelog_links_point_at_the_readme_and_headings_stand_alone():
    """The CHANGELOG's section links name README.md (they are README sections), and every version heading
    starts its own paragraph (the 3.28.2 heading had run into the list above it)."""
    anchors = _headings_anchors(_read("README.md"))
    for changelog in (_read("CHANGELOG.md"), _read("CHANGELOG-3.md"), _read("COMMANDS.md")):
        assert "](#" not in changelog
        assert [a for a in re.findall(r"\]\(README\.md#([^)]+)\)", changelog) if a not in anchors] == []
        assert re.findall(r"[^\n]\n\*\*\d+\.\d+\.\d+\*\*", changelog) == []


# ------------------------------------------------------------------ LOW-87, LOW-95: text that matches the build
def test_contributing_and_comments_match_the_workflow():
    contributing = _read("CONTRIBUTING.md")
    assert "green `claude/**` branch" not in contributing          # promote merges any branch but main
    assert "bypass" in contributing                                  # protecting main must not stop promote


def test_mypy_checks_every_function_body_window_modules_too():
    """LOW-99: mypy's check_untyped_defs is on for the whole app, the window modules included: no module is let
    off it, or off mypy's errors, in pyproject.toml."""
    import tomllib
    from pathlib import Path
    cfg = tomllib.loads(Path(ROOT, "pyproject.toml").read_text(encoding="utf-8"))["tool"]["mypy"]
    assert cfg["check_untyped_defs"] is True
    for o in cfg.get("overrides", []):
        assert o.get("check_untyped_defs") is not False and not o.get("ignore_errors"), o.get("module")


def test_the_readme_points_to_the_guide_in_the_app():
    """IMP-27: the README keeps the setup, the command line and the version history; each tab's walkthrough is in
    the app (rstools.guide), whose chapters the README lists (tests/test_overhaul_words.py)."""
    from rstools import guide
    readme = _read("README.md")
    assert len(readme.encode("utf-8")) < 70_000
    for heading in ("## Running it (no admin rights needed)", "## Version history", "## Command line (optional)"):
        assert heading in readme
    assert set(guide.TAB_CHAPTERS.values()) <= {c for c, _s in guide.GUIDE}
    assert all(paras for _c, sections in guide.GUIDE for _s, paras in sections)


def test_app_code_imports_modules_by_name_so_the_exe_bundles_them():
    """PyInstaller puts in the exe only the modules it sees imported. One loaded through importlib.import_module or
    __import__ is left out: the window of a 3.42.128 build failed to open (No module named
    'rstools.timetable.gui_tab'), though every test, run from source, passed."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    found = []
    seen = 0
    for folder in ("cwn_compare", "rstools"):
        for base, _dirs, files in os.walk(os.path.join(root, folder)):
            for f in files:
                if f.endswith(".py"):
                    path = os.path.join(base, f)
                    with open(path, encoding="utf-8") as fh:
                        for n, line in enumerate(fh, 1):
                            if re.search(r"\bimport_module\(|\b__import__\(", line.split("#")[0]):
                                found.append(f"{os.path.relpath(path, root)}:{n}")
                    seen += 1
    assert seen > 50 and not found, found                       # (finds the modules)


# ------------------------------------------------------------------ the Qt window (tpt_qt) and the backend
def _imports_of(folder: str) -> dict:
    """{module: the modules it imports} for every module under a top-level package folder (relative imports
    resolved)."""
    import ast
    out = {}
    for base, _dirs, files in os.walk(os.path.join(ROOT, folder)):
        for f in files:
            if not f.endswith(".py"):
                continue
            path = os.path.join(base, f)
            name = os.path.relpath(path, ROOT)[:-3].replace(os.sep, ".").removesuffix(".__init__")
            here = name if f == "__init__.py" else name.rsplit(".", 1)[0]
            found = set()
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for n in ast.walk(tree):
                if isinstance(n, ast.Import):
                    found |= {a.name for a in n.names}
                elif isinstance(n, ast.ImportFrom):
                    parts = here.split(".")
                    mod = ".".join(parts[:len(parts) - n.level + 1] + [n.module or ""]).rstrip(".") if n.level \
                        else n.module or ""
                    found |= {mod} | {f"{mod}.{a.name}" for a in n.names}
            out[name] = found
    return out


QT_TOP = ("tpt_qt", "PySide6", "shiboken6")


TK_TOP = ("tkinter", "_tkinter", "tkinterdnd2")


def test_no_module_loads_tk():
    """Since 4.0 the window is Qt's only (Train Planning Tools Classic, the tk-classic branch, keeps the Tk one):
    nothing in the app imports tkinter or tkinterdnd2, not even inside a function."""
    found = {m: sorted(i for i in imports if i.split(".")[0] in TK_TOP)
             for pkg in ("cwn_compare", "rstools", "tpt_qt") for m, imports in _imports_of(pkg).items()}
    assert {m: v for m, v in found.items() if v} == {}
    assert not re.search(r"^\s*(from|import)\s+(tkinter|_tkinter|tkinterdnd2)\b", _read("TrainPlanningTools.py"), re.M)


def test_the_backend_never_imports_the_window():
    """cwn_compare and rstools never import tpt_qt, PySide6 or shiboken6, not even inside a function: the window
    calls the backend, never the other way round (CLAUDE.md, Architecture)."""
    found = {m: sorted(i for i in imports if i.split(".")[0] in QT_TOP)
             for pkg in ("cwn_compare", "rstools") for m, imports in _imports_of(pkg).items()}
    assert {m: v for m, v in found.items() if v} == {}


def test_the_command_line_loads_qt_only_to_open_the_window():
    """TrainPlanningTools.py imports the window only inside the two functions that need it (opening it, and the
    selftest's window check), so TrainPlanningTools-cli.exe and every command run without loading Qt."""
    import ast
    tree = ast.parse(_read("TrainPlanningTools.py"))
    where = {}
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        for n in ast.walk(fn):
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""]
                if any(x.split(".")[0] in QT_TOP for x in names):
                    where.setdefault(fn.name, set()).update(names)
    top = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    assert not [n for n in top if any((a.name if isinstance(n, ast.Import) else (n.module or "")).split(".")[0]
                                      in QT_TOP for a in n.names)]
    assert set(where) == {"_open_window", "selftest_cli"}, where
    code, out, err = _qt_probe("import runpy; sys.argv = ['TrainPlanningTools.py', '--version']\n"
                               "try:\n"
                               "    runpy.run_path('TrainPlanningTools.py', run_name='__main__')\n"
                               "except SystemExit:\n"
                               "    pass\n"
                               "print(sorted({m.split('.')[0] for m in sys.modules} & {'PySide6', 'shiboken6', "
                               "'tpt_qt'}))\n")
    assert code == 0, err
    assert out.strip().splitlines()[-1] == "[]", out


def _qt_probe(code: str):
    """code run in a fresh Python with the Qt window's start-up environment; (exit code, stdout, stderr)."""
    import subprocess
    pytest = __import__("pytest")
    pytest.importorskip("PySide6")
    out = subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {ROOT!r})\n{code}"],
                         capture_output=True, text=True, timeout=180, cwd=ROOT, check=False)
    return out.returncode, out.stdout, out.stderr


def test_every_qt_module_imports_and_none_loads_tkinter():
    """Every tpt_qt module imports on its own (so the exe bundles it), and importing them all loads no Tk."""
    names = sorted(_imports_of("tpt_qt"))
    code, out, err = _qt_probe(
        "import importlib\n"
        f"for m in {names!r}:\n"
        "    importlib.import_module(m)\n"
        "print(sorted(m for m in sys.modules if m.split('.')[0] in ('tkinter', '_tkinter', 'tkinterdnd2')))\n")
    assert code == 0, err
    assert out.strip().splitlines()[-1] == "[]", out


def test_the_qt_window_opens_without_readers_web_code_or_traceback(tmp_path):
    """Building and showing the window loads none of the tools' readers (station book, Stats
    Pack, berthing, XML, zipfile), no web code and no traceback (only an error to log needs it). PySide6 loads
    zipfile and traceback itself when it is imported (its own start-up code), so only what the window adds to
    PySide6's own modules is checked. The other pages are built in the background a moment after the window opens
    (MainWindow.start_prebuild): that build is held here, as on a busy PC the window can take longer to open than
    that moment, and the one processEvents then built them (a full run beside other work failed so, 4.37.26)."""
    heavy = ["rstools.stationbook", "rstools.statspack.model", "rstools.statspack.trent", "rstools.berthing.auto",
             "rstools.berthing.layout", "rstools.attune_xml", "xml.etree.ElementTree", "openpyxl", "zipfile",
             "urllib.request", "http.client", "email.parser", "xml.sax.saxutils", "traceback", "tkinter"]
    code, out, err = _qt_probe(
        f"import os; os.environ.update(LOCALAPPDATA={str(tmp_path)!r}, APPDATA={str(tmp_path)!r})\n"
        "import PySide6.QtCore, PySide6.QtGui, PySide6.QtWidgets, PySide6.QtQuick\n"
        "before = set(sys.modules)\n"
        "from tpt_qt import app\n"
        "from tpt_qt.shell import MainWindow\n"
        "qapp = app.make_app()\n"
        "w = MainWindow(); w.show()\n"
        "assert w._prebuild_timer is not None and w._prebuild_timer.isActive()\n"     # (held, not left out)
        "w._prebuild_timer.stop(); qapp.processEvents()\n"
        f"print(sorted(m for m in {heavy!r} if m in sys.modules and m not in before))\n"
        "w.close()\n")
    assert code == 0, err
    assert out.strip().splitlines()[-1] == "[]", out


def test_no_app_module_loads_what_the_build_leaves_out():
    """Every module of the app imports without loading a module the built app leaves out (the spec's EXCLUDES):
    one that does fails only in the built app (4.3.0 to 4.9.0: the network view needed sqlite3, which the
    build leaves out, so Network and Live failed with an error there while every test passed)."""
    import ast
    import pathlib
    import subprocess
    root = pathlib.Path(__file__).resolve().parent.parent
    spec = (root / "packaging" / "TrainPlanningTools.spec").read_text(encoding="utf-8")
    tree = ast.parse(spec)
    excludes = next(ast.literal_eval(n.value) for n in ast.walk(tree) if isinstance(n, ast.Assign)
                    and any(getattr(t, "id", "") == "EXCLUDES" for t in n.targets))
    optional = ("bz2", "_bz2", "lzma", "_lzma", "compression.zstd", "_zstd")   # (zipfile and shutil load these
    #                                                                           only if they are there)
    left_out = sorted(m for m in excludes if m not in optional
                      and not m.startswith(("unittest", "pytest", "pytestqt", "doctest", "pdb")))
    mods = []
    for folder in ("rstools", "cwn_compare", "tpt_qt"):
        for f in sorted((root / folder).rglob("*.py")):
            rel = f.relative_to(root).with_suffix("")
            if rel.name == "__main__":
                continue
            mods.append(".".join(rel.parts[:-1] if rel.name == "__init__" else rel.parts))
    code = "\n".join(["import importlib, sys",
                      f"for m in {mods!r}:",
                      "    importlib.import_module(m)",
                      f"print(sorted(m for m in {left_out!r} if m in sys.modules))"])
    out = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, timeout=240,
                         check=False)
    assert out.returncode == 0, out.stderr[-2000:]
    assert out.stdout.strip().splitlines()[-1] == "[]", out.stdout


def test_no_dead_code():
    """vulture finds no unused function, class, method, attribute, variable or import in the app (and its packaging
    scripts): what it cannot see being used is listed, with why, in packaging/vulture_whitelist.py. Code only a test
    calls counts as dead: remove it with its test."""
    pytest.importorskip("vulture")
    import subprocess
    got = subprocess.run([sys.executable, "-m", "vulture", "cwn_compare", "rstools", "tpt_qt", "TrainPlanningTools.py",
                          "packaging", "--min-confidence", "60"], cwd=ROOT, capture_output=True, text=True,
                         timeout=300, check=False)
    assert got.returncode == 0 and not got.stdout.strip(), got.stdout + got.stderr


def test_lazy_imports_are_only_the_app_s_own_and_never_qt():
    """4.37.25: TrainPlanningTools.py makes the app's own imports lazy (rstools.lazyload); Qt is always loaded at
    once (a lazy PySide6 ends the process in shiboken) and other packages' own imports are left alone."""
    from rstools import lazyload
    assert lazyload._lazy("rstools.network.model", "json", None)
    assert lazyload._lazy("__main__", "rstools.naming", ("plural",))
    assert lazyload._lazy("tpt_qt.shell", "rstools.guide", None)
    assert not lazyload._lazy("tpt_qt.shell", "PySide6.QtWidgets", ("QWidget",))
    assert not lazyload._lazy("tpt_qt.app", "shiboken6", None)
    assert not lazyload._lazy("openpyxl.workbook", "json", None)
    assert not lazyload._lazy(None, "json", None)
    with open(os.path.join(ROOT, "TrainPlanningTools.py"), encoding="utf-8") as fh:
        head = fh.read().split("def ", 1)[0]
    assert head.index("lazyload.switch_on()") < head.index("from rstools.naming import plural")


# ------------------------------------------------------------------ stage 1 of the plan to 5.0: steadier window tests
def test_a_window_test_waits_for_its_condition_or_says_why_not():
    """A fixed wait in a window test (qtbot.wait(N), QTest.qWait, time.sleep) passes on a fast PC and fails on
    GitHub's slower runner: wait for the condition itself (qtbot.waitUntil, waitSignal, workers.wait). Where there is
    none to wait for (a check that nothing happens, a fake helper's own work), the line says why in a comment."""
    pattern = re.compile(r"qtbot\.wait\(\s*\d|QTest\.qWait\(|time\.sleep\(")
    bare = []
    for name in sorted(os.listdir(os.path.join(ROOT, "tests"))):
        if not (name.startswith("test_qt_") and name.endswith(".py")):
            continue
        for n, line in enumerate(_read(os.path.join("tests", name)).splitlines(), 1):
            if pattern.search(line) and "#" not in line:
                bare.append(f"{name}:{n}")
    assert len([n for n in os.listdir(os.path.join(ROOT, "tests")) if n.startswith("test_qt_")]) >= 5
    assert bare == []
