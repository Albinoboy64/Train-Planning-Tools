"""Batch 10 of the audit (finished in 3.42.36): docs and repository hygiene. Synthetic data only."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(name: str) -> str:
    with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
        return fh.read()


# ------------------------------------------------------------------ LOW-130 (TEST-47): fleet.csv left alone
def test_fleet_csv_not_rewritten_and_keeps_columns(tmp_path, monkeypatch):
    """An unchanged copy of the built-in fleet table is not saved again on every first load (the default's own
    "Unknown" no longer counts as a cell to fill), and a user's extra column survives an upgrade."""
    import csv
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
    del rows[-1]                                             # a missing class makes the upgrade write the file
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, hdr)
        w.writeheader()
        w.writerows(rows)
    load()
    with open(path, encoding="utf-8-sig", newline="") as fh:
        after = list(csv.DictReader(fh))
    assert len(after) == len(rows) + 1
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
    assert "](CHANGELOG.md)" not in changelog
    history = readme.split("\n## Version history\n", 1)[1].split("\n## ", 1)[0]
    pointer, first = history.index("CHANGELOG.md"), history.index("\n**")
    assert pointer < first
    assert "last ten versions" in history[:first]
    assert len(re.findall(r"^\*\*\d+\.\d+\.\d+\*\*", history, re.M)) == 10
    # no version is in both, and the CHANGELOG starts where the README stops
    def versions(t):
        return re.findall(r"^\*\*(\d+\.\d+\.\d+)\*\*", t, re.M)
    assert not set(versions(history)) & set(versions(changelog))
    last = tuple(int(x) for x in versions(history)[-1].split("."))
    assert tuple(int(x) for x in versions(changelog)[0].split(".")) < last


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
    changelog, anchors = _read("CHANGELOG.md"), _headings_anchors(_read("README.md"))
    assert "](#" not in changelog
    assert [a for a in re.findall(r"\]\(README\.md#([^)]+)\)", changelog) if a not in anchors] == []
    assert re.findall(r"[^\n]\n\*\*\d+\.\d+\.\d+\*\*", changelog) == []


# ------------------------------------------------------------------ LOW-87, LOW-95: text that matches the build
def test_contributing_and_comments_match_the_workflow():
    contributing = _read("CONTRIBUTING.md")
    assert "green `claude/**` branch" not in contributing          # promote merges any branch but main
    assert "bypass" in contributing                                  # protecting main must not stop promote
    assert "Python 3.12" not in _read("pyproject.toml")
    assert "3.27.7" not in _read(os.path.join(".github", "ISSUE_TEMPLATE", "bug_report.yml"))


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
    the app (rstools.guide), and every pointer the README leaves names a chapter and section that are there."""
    import re
    from rstools import guide
    readme = _read("README.md")
    assert len(readme.encode("utf-8")) < 70_000
    for heading in ("## Running it (no admin rights needed)", "## Version history", "## Command line (optional)"):
        assert heading in readme
    pointers = re.findall(r"In the app: \*Help > User guide > ([^*]+?)\*\.", readme)
    assert len(pointers) >= 30
    have = {(c, s) for c, sections in guide.GUIDE for s, _p in sections} | {(c,) for c, _s in guide.GUIDE}
    for p in pointers:
        assert tuple(p.split(" > ", 1)) in have, p
    assert set(guide.TAB_CHAPTERS.values()) <= {c for c, _s in guide.GUIDE}
    assert all(paras for _c, sections in guide.GUIDE for _s, paras in sections)


def test_f1_has_a_guide_section_for_every_task():
    """IMP-42: every task in the Stock Tools, Stats Pack and Timing Tools lists opens a section that is in the guide,
    in that tab's chapter."""
    import pytest
    pytest.importorskip("tkinter")
    from cwn_compare.stock_specs import STOCK_GROUPS
    from rstools import guide
    from rstools.statspack.gui_tab import TASK_GROUPS as STATS
    from rstools.timetable.gui_tab import TASK_GROUPS as TIMING
    have = {(c, s) for c, sections in guide.GUIDE for s, _p in sections}
    for tab, groups in (("Stock Tools", STOCK_GROUPS), ("Stats Pack", STATS), ("Timing Tools", TIMING)):
        for _group, tasks in groups:
            for mode, _label in tasks:
                chapter, section = guide.place_for(tab, mode)
                assert (chapter, section) in have, (tab, mode, section)
    assert set(guide.TASK_SECTIONS) <= {(t, m) for t, gs in (("Stock Tools", STOCK_GROUPS), ("Stats Pack", STATS),
                                                             ("Timing Tools", TIMING)) for _g, ts in gs for m, _l in ts}
    assert guide.place_for("Live View", "cwn") == ("Live View", None)


def _layers():
    """{module: (path, imported modules)} for cwn_compare and rstools, and the window modules (those importing
    tkinter or tkinterdnd2 anywhere in them)."""
    import ast
    mods = {}
    for pkg in ("cwn_compare", "rstools"):
        for folder, _dirs, files in os.walk(os.path.join(ROOT, pkg)):
            for f in files:
                if not f.endswith(".py"):
                    continue
                path = os.path.join(folder, f)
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
                        base = ".".join(parts[:len(parts) - n.level + 1] + [n.module or ""]) if n.level else \
                            n.module or ""
                        base = base.rstrip(".")
                        found |= {base} | {f"{base}.{a.name}" for a in n.names}
                mods[name] = (path, found)
    window = {m for m, (_p, found) in mods.items()
              if any(i.split(".")[0] in ("tkinter", "_tkinter", "tkinterdnd2") for i in found)}
    return mods, window


def test_the_backend_never_loads_the_window_code():
    """Every module outside the window code (parsing, matching, calculating, writing outputs) is free of tkinter: it
    imports neither tkinter nor a window module, not even inside a function, and importing all of them together
    loads no tkinter. So each tool's work runs, and is tested, with no window (the command line, helper processes)."""
    import subprocess
    mods, window = _layers()
    assert {"cwn_compare.gui", "rstools.trackmap.window", "rstools.live.gui_tab"} <= window
    backend = sorted(set(mods) - window)
    assert len(backend) > 100
    mixed = {m: sorted(i for i in mods[m][1] if i in window) for m in backend}
    assert not {m: v for m, v in mixed.items() if v}, "backend modules importing window code"
    probe = ("import importlib, sys\n"
             f"for m in {backend!r}:\n"
             "    importlib.import_module(m)\n"
             "sys.exit(1 if [m for m in sys.modules if m.split('.')[0] in ('tkinter', '_tkinter')] else 0)\n")
    assert subprocess.run([sys.executable, "-c", probe], cwd=ROOT, timeout=300).returncode == 0


def test_only_modules_named_as_window_code_load_tkinter():
    """Audit 2 (TEST-51): the test above counts any module importing tkinter as window code, so a backend module
    that started importing it would only move sides. Every one must be named as the window code is in CLAUDE.md."""
    import re
    _mods, window = _layers()
    named = re.compile(r"gui.*|tab_.*|popout|routepane|stock_.*|.*_?window|.*_?dialogs?|widgets|theme|icons|notify|"
                       r"help_text|autocomplete|table_editor")
    assert sorted(m for m in window if not named.fullmatch(m.rsplit(".", 1)[-1])) == []


def test_start_up_does_not_load_the_web_or_error_report_code():
    """Starting the window loads no web code (urllib, http, email: only a check for updates needs it; xml.sax.saxutils
    loads it too) and no traceback (only an error to log needs it): about 75 ms of every start. A fresh Python, as
    the app starts."""
    import subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    code = ("import sys; import cwn_compare.gui; "
            "print(sorted(m for m in ('urllib.request', 'http.client', 'email.parser', 'xml.sax.saxutils', "
            "'traceback') if m in sys.modules))")
    out = subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {root!r}); {code}"],
                         capture_output=True, text=True, timeout=120, cwd=root)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "[]", out.stdout


def test_app_code_imports_modules_by_name_so_the_exe_bundles_them():
    """PyInstaller puts in the exe only the modules it sees imported. One loaded through importlib.import_module or
    __import__ is left out: the window of a 3.42.128 build failed to open (No module named
    'rstools.timetable.gui_tab'), though every test, run from source, passed."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    found = []
    for folder in ("cwn_compare", "rstools"):
        for base, _dirs, files in os.walk(os.path.join(root, folder)):
            for f in files:
                if f.endswith(".py"):
                    path = os.path.join(base, f)
                    with open(path, encoding="utf-8") as fh:
                        for n, line in enumerate(fh, 1):
                            if re.search(r"\bimport_module\(|\b__import__\(", line.split("#")[0]):
                                found.append(f"{os.path.relpath(path, root)}:{n}")
    assert not found, found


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


def test_the_backend_and_the_tk_window_never_import_the_qt_window():
    """Owner's decision (2026-12-06): cwn_compare and rstools never import tpt_qt, PySide6 or shiboken6, not even
    inside a function, so the Tk app and the command line never load Qt."""
    found = {m: sorted(i for i in imports if i.split(".")[0] in QT_TOP)
             for pkg in ("cwn_compare", "rstools") for m, imports in _imports_of(pkg).items()}
    assert {m: v for m, v in found.items() if v} == {}
    with open(os.path.join(ROOT, "TrainPlanningTools.py"), encoding="utf-8") as fh:
        assert not re.search(r"^\s*(from|import)\s+(tpt_qt|PySide6|shiboken6)\b", fh.read(), re.M)


def test_the_qt_window_never_imports_tkinter_or_a_tk_window_module():
    """tpt_qt uses the backend only: never tkinter, tkinterdnd2 or a Tk window module (the test above names them)."""
    _mods, window = _layers()
    found = {m: sorted(i for i in imports if i.split(".")[0] in ("tkinter", "_tkinter", "tkinterdnd2")
                       or i in window or any(i.startswith(w + ".") for w in window))
             for m, imports in _imports_of("tpt_qt").items()}
    assert {m: v for m, v in found.items() if v} == {}


def _qt_probe(code: str):
    """code run in a fresh Python with the Qt window's start-up environment; (exit code, stdout, stderr)."""
    import subprocess
    pytest = __import__("pytest")
    pytest.importorskip("PySide6")
    out = subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {ROOT!r})\n{code}"],
                         capture_output=True, text=True, timeout=180, cwd=ROOT)
    return out.returncode, out.stdout, out.stderr


def test_every_qt_module_imports_and_none_loads_tkinter():
    """Every tpt_qt module imports on its own (so the preview exe bundles it), and importing them all loads no Tk."""
    names = sorted(_imports_of("tpt_qt"))
    code, out, err = _qt_probe(
        "import importlib\n"
        f"for m in {names!r}:\n"
        "    importlib.import_module(m)\n"
        "print(sorted(m for m in sys.modules if m.split('.')[0] in ('tkinter', '_tkinter', 'tkinterdnd2')))\n")
    assert code == 0, err
    assert out.strip().splitlines()[-1] == "[]", out


def test_the_qt_window_opens_without_readers_web_code_or_traceback(tmp_path):
    """As the Tk window: building and showing the Qt window loads none of the tools' readers (station book, Stats
    Pack, berthing, XML, zipfile), no web code and no traceback (only an error to log needs it). PySide6 loads
    zipfile and traceback itself when it is imported (its own start-up code), so only what the window adds to
    PySide6's own modules is checked."""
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
        "w = MainWindow(); w.show(); qapp.processEvents()\n"
        f"print(sorted(m for m in {heavy!r} if m in sys.modules and m not in before))\n"
        "w.close()\n")
    assert code == 0, err
    assert out.strip().splitlines()[-1] == "[]", out
