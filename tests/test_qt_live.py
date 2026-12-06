"""The Qt window's Live View tab (tpt_qt 0.10): what each task shows, drops, and a comparison browsed: the list
matches adapters.compute item for item, filters and search narrow it, Next steps between differences, confirmations
are saved and come back, progress is saved and loaded, and the list is exported. Synthetic data only
(tests/test_timetable.py's timetables); skipped where PySide6 is not installed."""
import os
import sys

import pytest

pytest.importorskip("PySide6")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QMessageBox  # noqa: E402

from cwn_compare.options import Options  # noqa: E402
from rstools.live import choices  # noqa: E402
from rstools.live.adapters import MODE_GROUPS  # noqa: E402
from rstools.live.specs import FILES  # noqa: E402
from tpt_qt import app as qt_app, shell  # noqa: E402


@pytest.fixture
def tab(qtbot, monkeypatch, tmp_path):
    said = []

    def say(*a, **k):
        said.append(a[2] if len(a) > 2 else "")
        return QMessageBox.StandardButton.Ok
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(say))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    qt_app.make_app()
    w = shell.MainWindow(Options(), save_settings=False)
    monkeypatch.setattr(w.host, "recent", lambda paths: True)
    monkeypatch.setattr(w.host, "notify", lambda *a, **k: True)
    monkeypatch.setattr(w, "open_outputs", lambda *a, **k: None)
    qtbot.addWidget(w)
    w.resize(1300, 900)
    w.show()
    qtbot.waitExposed(w)
    w.show_tool("live")
    t = w.page("live")
    t.said = said
    return t


def test_every_task_shows_its_own_boxes_options_and_run_button(tab):
    for _group, modes in MODE_GROUPS:
        for mode, label in modes:
            tab.set_mode(mode)
            shown = {k for k, b in tab.boxes.items() if b.isVisibleTo(tab)}
            assert shown == {k for k, *_r in FILES[mode]}, mode
            look = choices.layout(mode)
            assert tab.days.isVisibleTo(tab) == look.days and tab.pax.isVisibleTo(tab) == look.passenger
            assert tab.hdr.isVisibleTo(tab) == look.checks and tab.check.isVisibleTo(tab) == look.paired
            from rstools.live.specs import run_label
            assert tab.run_bar.run.text() == run_label(label), mode


def test_dropped_files_go_to_their_boxes(tab, tmp_path):
    tab.set_mode("prints")
    for name in ("a.pdf", "b.pdf", "c.pdf"):
        (tmp_path / name).write_text("x")
    tab.take_files([str(tmp_path / "a.pdf"), str(tmp_path / "b.pdf")], "a")
    assert tab.boxes["a"].text() == f"{tmp_path / 'a.pdf'} ; {tmp_path / 'b.pdf'}"
    tab.set_mode("cwn")
    tab.take_files([str(tmp_path / "a.pdf")], "a")
    assert tab.said[-1].startswith("The original CWN box takes")


def _compared(tab, qtbot, d):
    import test_timetable as tt
    g_path, n_path = tt._books(d)
    tab.set_mode("timetables")
    tab.boxes["a"].set_text(g_path)
    tab.boxes["b"].set_text(n_path)
    tab.run()
    qtbot.waitUntil(lambda: not tab.running and tab.result is not None, timeout=60000)
    return g_path, n_path


def test_a_comparison_lists_what_the_engine_finds_and_can_be_browsed(tab, qtbot, tmp_path):
    from rstools.live.adapters import compute
    from rstools.live.model import DIFF_STATES, view
    d = str(tmp_path / "in")
    os.makedirs(d)
    g_path, n_path = _compared(tab, qtbot, d)
    want = view(compute("timetables", {"a": [g_path], "b": [n_path]}, None, loose=True), False, True)
    assert [(it.key, it.state, it.status) for it in tab.result.items] == \
        [(it.key, it.state, it.status) for it in want.items]
    diffs = [it.key for it in want.items if it.state in DIFF_STATES]
    tab.filter_box.setCurrentText("Differences only")
    tab._fill_list()
    assert tab.keys_listed() == diffs and tab.status.text().startswith("Compared ")
    assert tab.detail.topLevelItemCount() > 0 and tab.head.text()
    first = tab._selected_key()
    tab.step(1)
    assert tab._selected_key() != first or len(diffs) == 1
    tab.filter_box.setCurrentText("All")
    tab._fill_list()
    tab.find_box.setText("zzz-nothing")
    tab._fill_list()
    assert tab.keys_listed() == [] and tab.head.text() == "Nothing to show"


def test_confirmations_are_saved_and_come_back(tab, qtbot, tmp_path):
    d = str(tmp_path / "in")
    os.makedirs(d)
    _compared(tab, qtbot, d)
    key = tab._selected_key()
    tab.toggle_confirmed()
    assert key in tab.confirmed and tab.confirm_button.text() == choices.confirm_text(True)
    tab._autosave()                                          # (the timer's save, at once)
    tab._saver.close()
    from rstools.live.progress import Saver
    tab._saver = Saver()
    tab._clear()
    assert not tab.confirmed
    tab.run()
    qtbot.waitUntil(lambda: not tab.running and tab.result is not None, timeout=60000)
    assert key in tab.confirmed and "confirmed earlier (restored)" in tab.status.text()


def test_progress_saved_and_loaded_and_the_list_exported(tab, qtbot, tmp_path):
    d = str(tmp_path / "in")
    os.makedirs(d)
    _compared(tab, qtbot, d)
    tab.toggle_confirmed()
    from rstools.live.progress import save
    path = str(tmp_path / "progress.json")
    assert save(path, tab.mode(), choices.files_now(tab.mode(), tab._boxes()), tab.confirmed, tab.get_state(),
                tab.reopened)
    held = dict(tab.confirmed)
    tab.clear_inputs()
    assert tab.boxes["a"].text() == ""
    tab.load_progress(path)
    qtbot.waitUntil(lambda: not tab.running and tab.result is not None, timeout=60000)
    assert tab.confirmed == held and tab.boxes["a"].text()
    out = str(tmp_path / "out" / "Live View.xlsx")
    os.makedirs(os.path.dirname(out))
    tab.export(out)
    qtbot.waitUntil(lambda: tab.status.text().startswith("Exported to"), timeout=30000)
    assert os.path.isfile(out)


def test_saved_settings_round_trip(tab):
    tab.set_mode("prints")
    tab.boxes["a"].set_text("C:/a.pdf")
    tab.check.setChecked(False)
    state = tab.get_state()
    assert state["mode"] == "prints" and state["check"] is False and choices.files_in_state(state) == ["C:/a.pdf"]
    tab.set_mode("lists")
    tab.set_state(state)
    assert tab.mode() == "prints" and tab.boxes["a"].text() == "C:/a.pdf" and not tab.check.isChecked()
    assert tab.filter_box.currentText() == "All"                   # nothing judged: every train listed
