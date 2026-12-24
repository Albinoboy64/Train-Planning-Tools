"""What several test files share: the repository's folder and a reader for its files, the main window made as the
window tests make it, the track map's made-up world and page, the Stock Tools tab, and the next-day plan.
tests/conftest.py registers the fixtures (pytest_plugins), so a test file asks for them by name and imports none of
them. Qt is imported only inside the window fixtures: the backend's tests run where PySide6 is not installed."""
import copy
import hashlib
import os
import shutil
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read_repo(*parts: str) -> str:
    """A text file of the repository (UTF-8), by its path's parts from the repository's folder."""
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


def command_line_sources() -> dict:
    """The command line's source, file by file: TrainPlanningTools.py (the entry point) and each module of
    rstools/commands, which holds the commands by area. {path from the repository's folder: its text}. A test that
    reads the commands' code reads these, and fails here if the modules are not found."""
    folder = os.path.join(ROOT, "rstools", "commands")
    modules = sorted(f for f in os.listdir(folder) if f.endswith(".py"))
    assert len(modules) >= 10, modules
    names = ["TrainPlanningTools.py"] + [f"rstools/commands/{f}" for f in modules]
    return {name: read_repo(*name.split("/")) for name in names}


# ------------------------------------------------------------------------------------------------------ the window
@pytest.fixture
def main_window(qtbot, monkeypatch):
    """make(...) -> the main window as the window tests make it: Options() not saved, held by qtbot.
    boxes_ok: information, warning and critical message boxes answer OK at once. recent: True (or a function of the
    paths) in place of the taskbar's Recent list; notify: Windows notifications do nothing; outputs: outputs are not
    opened. size: (width, height) before it is shown; show: shown and waited for."""
    def make(*, boxes_ok=False, recent=None, notify=False, outputs=False, size=None, show=True):
        from PySide6.QtWidgets import QMessageBox

        from cwn_compare.options import Options
        from tpt_qt import app as qt_app, shell
        if boxes_ok:
            for name in ("information", "warning", "critical"):
                monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))
        qt_app.make_app()
        w = shell.MainWindow(Options(last_tool="stock"), save_settings=False)      # (a new copy opens on Timetables)
        if recent is not None:
            monkeypatch.setattr(w.host, "recent", (lambda paths: True) if recent is True else recent)
        if notify:
            monkeypatch.setattr(w.host, "notify", lambda *a, **k: True)
        if outputs:
            monkeypatch.setattr(w, "open_outputs", lambda *a, **k: None)
        qtbot.addWidget(w)
        if size:
            w.resize(*size)
        if show:
            w.show()
            qtbot.waitExposed(w)
        return w
    return make


# ----------------------------------------------------------------------------------------------- the track map's
_MAP_PDF: dict = {}          # the made-up map's bytes, made once per worker
_READ: dict = {}             # (reader, PDF's name, its bytes' hash) -> the pages its read gave, once per worker


def _import_map(pdf: str) -> None:
    """import_map as the app runs it, with each PDF's read (a helper process, about 0.3 s) done once per worker:
    the same bytes always give the same pages."""
    from rstools import isolate
    from rstools.trackmap.pdfmap import import_map
    real = isolate.run

    def remembered(fn, *args, name="the file"):
        with open(args[0], "rb") as fh:
            key = (getattr(fn, "__qualname__", repr(fn)), name, hashlib.sha256(fh.read()).hexdigest())
        if key not in _READ:
            _READ[key] = real(fn, *args, name=name)
        return copy.deepcopy(_READ[key])
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(isolate, "run", remembered)
        import_map(pdf)


@pytest.fixture
def world(tmp_path, monkeypatch):
    """The track map's world: a made-up plan (plan.xml) and a track diagram PDF kept twice (map.pdf, second.pdf)."""
    import test_berthing as tb
    import test_trackmap as tt
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    trains, diagrams = tb.base_plan()
    (tmp_path / "plan.xml").write_text(tb.xml(trains, diagrams))
    if "map" not in _MAP_PDF:
        tt.make_map(str(tmp_path / "map.pdf"))
        _MAP_PDF["map"] = (tmp_path / "map.pdf").read_bytes()
    else:
        (tmp_path / "map.pdf").write_bytes(_MAP_PDF["map"])
    shutil.copy(tmp_path / "map.pdf", tmp_path / "second.pdf")
    _import_map(str(tmp_path / "map.pdf"))
    _import_map(str(tmp_path / "second.pdf"))
    return tmp_path


@pytest.fixture
def page(world, qtbot, monkeypatch):
    """The main window's track map page, in the world's output folder; page.said: what message boxes said."""
    from PySide6.QtWidgets import QMessageBox

    from cwn_compare.options import Options
    from tpt_qt import app as qt_app, shell
    from tpt_qt.trackmap.common import MOVE_TOLD
    monkeypatch.setitem(MOVE_TOLD, "yes", True)       # (how to move the map: said once, whichever test is first)
    said = []
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: said.append(a[2] if len(a) > 2 else "")))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    qt_app.make_app()
    w = shell.MainWindow(Options(output_root=str(world)), save_settings=False)
    monkeypatch.setattr(w.host, "recent", lambda paths: True)
    qtbot.addWidget(w)
    w.resize(1300, 900)
    w.show()
    qtbot.waitExposed(w)
    w.show_tool("trackmap")
    p = w.page("trackmap")
    p.said = said
    qtbot.waitExposed(p.container)
    return p


# ------------------------------------------------------------------------------------------------- Stock Tools
@pytest.fixture
def boxes(monkeypatch):
    """What message boxes said (questions are answered Yes)."""
    from PySide6.QtWidgets import QMessageBox
    said = []

    def say(*a, **k):
        said.append(a[2] if len(a) > 2 else "")
        return QMessageBox.StandardButton.Ok
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(say))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    return said


@pytest.fixture
def tab(main_window, boxes):
    """The main window's Stock Tools tab; tab.said: what message boxes said. (A test file's own `tab` comes first.)"""
    t = main_window(recent=True, notify=True).page("stock")
    t.said = boxes
    return t


def result_text(tab) -> str:
    """What the result bar says (a check that fails is said there, not in a message box)."""
    bar = tab.action_bar.result
    return bar.accessibleDescription() if bar.isVisibleTo(tab) else ""


# --------------------------------------------------------------------------------------------- next-day workings
@pytest.fixture
def plan(tmp_path, monkeypatch):
    """tests/test_nextday.py's dead-end road in plan.xml, with its own places and no chart or model ends."""
    import test_nextday as N
    from rstools.berthing import nextday
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    monkeypatch.setattr(nextday, "Places", lambda at=None: N.PLACES)       # (the app's own places: as in the town)
    monkeypatch.setattr(nextday, "model_ends", lambda locs, places, model=None: {})
    monkeypatch.setattr(nextday, "chart_ends", lambda layout=None: {})     # (not the built-in chart's notes)
    trains, diagrams = N.dead_end()
    (tmp_path / "plan.xml").write_text(N.xml(trains, diagrams))
    return tmp_path
