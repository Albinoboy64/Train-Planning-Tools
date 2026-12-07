"""The Qt window's Stats Pack tab (tpt_qt 0.8): what each task shows, drops, the fleet list, saved settings, and
output parity: each task run through the Qt tab gives the same files, cell for cell, as engine.run_task given the same
choices directly (the tab's rules are rstools.statspack.choices).
Synthetic data only (tests/test_statspack.py's plan); skipped where PySide6 is not installed."""
import os
import sys

import pytest

pytest.importorskip("PySide6")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QMessageBox  # noqa: E402

from cwn_compare.options import Options  # noqa: E402
from rstools.statspack import choices  # noqa: E402
from tpt_qt import app as qt_app, shell  # noqa: E402
from tpt_qt.statspack.tab import _version  # noqa: E402


@pytest.fixture
def said(monkeypatch):
    out = []

    def say(*a, **k):
        out.append(a[2] if len(a) > 2 else "")
        return QMessageBox.StandardButton.Ok
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(say))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    return out


@pytest.fixture
def tab(qtbot, said, monkeypatch):
    qt_app.make_app()
    w = shell.MainWindow(Options(), save_settings=False)
    monkeypatch.setattr(w.host, "recent", lambda paths: True)
    monkeypatch.setattr(w.host, "notify", lambda *a, **k: True)
    monkeypatch.setattr(w, "open_outputs", lambda *a, **k: None)
    qtbot.addWidget(w)
    w.resize(1300, 900)
    w.show()
    qtbot.waitExposed(w)
    w.show_tool("stats")
    t = w.page("stats")
    t.said = said
    return t


def _plans(d):
    import test_statspack as ts
    os.makedirs(d, exist_ok=True)
    ts.write_xml(os.path.join(d, "a.xml"))
    ts.write_docx(os.path.join(d, "a.docx"), ts.plan_lines())
    ts.write_xml(os.path.join(d, "b.xml"))
    ts.write_docx(os.path.join(d, "b.docx"), ts.plan_lines(extra_miles=12.0))
    return {k: os.path.join(d, f) for k, f in (("xml_a", "a.xml"), ("trent_a", "a.docx"), ("xml_b", "b.xml"),
                                                ("trent_b", "b.docx"))}


def _show(tab, qtbot, mode, files, **more):
    st = choices.normalise(dict({"mode": mode, "files": dict({k: "" for k in choices.BOXES}, **files),
                                 "days": list(range(7))}, **more), tab._state())
    tab._apply(st)
    tab._mode_changed()
    if mode not in ("packs", "summary", "summaries"):       # (the summaries read no TRENT print)
        qtbot.waitUntil(lambda: tab.print_days is not None and bool(tab._prints), timeout=30000)


def test_every_task_shows_its_own_boxes_cards_and_run_button(tab):
    for mode in choices.MODES:
        for two in (False, True):
            tab.two_plans.setChecked(two)
            tab.set_mode(mode) if tab.mode() != mode else tab._mode_changed()
            look = choices.layout(mode, two)
            assert tab.run_bar.run.text() == look.run_text, mode
            shown = {k for k, b in tab.boxes.items() if b.isVisibleTo(tab)}
            assert shown == {k for k, _l in look.boxes}, (mode, two)
            assert tab.sel_card.isVisibleTo(tab) == look.selection and tab.opt_card.isVisibleTo(tab) == look.options
            assert tab.cmp_box.isVisibleTo(tab) == look.compare and tab.in_card.title() == look.titles["input"]
    tab.two_plans.setChecked(False)


def test_dropped_files_go_to_the_task_and_boxes_they_suit(tab, tmp_path):
    f = _plans(str(tmp_path))
    tab.set_mode("create")
    tab.take_files([f["xml_a"], f["xml_b"]], None)
    assert tab.mode() == "plans" and tab.boxes["xml_a"].text() == f["xml_a"] and tab.boxes["xml_b"].text() == f["xml_b"]
    tab.take_files([str(tmp_path / "notes.txt")], None)
    assert tab.said[-1] == choices.DROP_WARNING or not os.path.exists(tmp_path / "notes.txt")
    (tmp_path / "notes.txt").write_text("x")
    tab.take_files([str(tmp_path / "notes.txt")], None)
    assert tab.said[-1] == choices.DROP_WARNING


def test_the_fleets_in_the_print_are_listed_and_days_noted(tab, qtbot, tmp_path):
    f = _plans(str(tmp_path))
    _show(tab, qtbot, "create", {"xml_a": f["xml_a"], "trent_a": f["trent_a"]})
    assert tab.fleet_boxes and set(tab.op_ticks) <= set(choices.OPERATORS)
    present = [n for n, b in tab.fleet_boxes.items() if b.isEnabled()]
    assert present and tab.fleets() == {n for n in present if tab.fleet_boxes[n].isChecked()}
    for box in tab.fleet_boxes.values():                # every fleet unticked, the operators left ticked
        box.setChecked(False)
    assert tab.fleets() == set()
    tab.run()
    assert tab.said[-1] == "Tick at least one fleet." and not tab.running
    tab._set_fleets(False)                              # None: the operators too
    tab.run()
    assert tab.said[-1] == "Tick at least one operator."
    tab._set_fleets(True)
    assert tab.out_name.placeholderText() != choices.NAME_EXAMPLES["create"]       # named from the print


def test_saved_settings_round_trip_and_clear(tab, qtbot, tmp_path):
    f = _plans(str(tmp_path))
    _show(tab, qtbot, "seats", {"xml_a": f["xml_a"], "trent_a": f["trent_a"]}, output_name="Mine",
          seats={"kind": "Station to station", "journey": ["Brighton", "London Victoria"], "window": True})
    state = tab.get_state()
    assert state["seats"]["kind"] == "Station to station" and state["output_name"] == "Mine"
    assert choices.files_in_state(state) == [f["xml_a"], f["trent_a"]]
    tab.set_mode("create")
    tab.set_state(state)
    assert tab.mode() == "seats" and tab.journey[0].currentText() == "Brighton" and tab.seat_window.isChecked()
    tab.clear_inputs()
    assert tab.boxes["xml_a"].text() == "" and tab.out_name.text() == "" and tab.mode() == "seats"
    assert os.path.isfile(choices.settings_path())                   # statspack.json, the app's own


def _outputs(d):
    import test_outputs
    return {n: test_outputs._values(os.path.join(d, n)) for n in sorted(os.listdir(d)) if n.endswith(".xlsx")}


def _stabling(put_back=None):
    """The user's stabling list as it is (None: not made yet), or put back as it was."""
    from rstools.statspack.stabling import user_stabling_path
    path = user_stabling_path()
    if put_back is None:
        try:
            with open(path, "rb") as fh:
                return fh.read()
        except OSError:
            return b""
    if put_back:
        with open(path, "wb") as fh:
            fh.write(put_back)
    elif os.path.exists(path):
        os.remove(path)
    return None


def _first_difference(a: dict, b: dict) -> str:
    for name in sorted(set(a) | set(b)):
        if a.get(name) == b.get(name):
            continue
        sa, sb = a.get(name) or {}, b.get(name) or {}
        for sheet in sorted(set(sa) | set(sb)):
            ra, rb = sa.get(sheet), sb.get(sheet)
            if ra != rb:
                if isinstance(ra, list) and isinstance(rb, list):
                    for i, (x, y) in enumerate(zip(ra, rb)):
                        if x != y:
                            return f"{name} / {sheet} row {i}: {x} | {y}"
                    return f"{name} / {sheet}: {len(ra)} rows | {len(rb)} rows"
                return f"{name} / {sheet}: {str(ra)[:200]} | {str(rb)[:200]}"
    return "no difference found"


def test_every_task_gives_the_same_files_as_the_engine(tab, qtbot, tmp_path):
    """Owner's parity rule: the Qt tab's files are the same, cell for cell (stamps aside), as engine.run_task given
    the same choices, for every task."""
    from rstools.statspack.engine import run_task
    f = _plans(str(tmp_path / "in"))
    one = {"xml_a": f["xml_a"], "trent_a": f["trent_a"]}
    tasks = [("create", one, {}), ("mileage", one, {"mileage": {"kind": "month", "month": "January 2027"}}),
             ("plans", f, {}), ("units", one, {}), ("units", f, {"two_plans": True}), ("seats", one, {}),
             ("summary", {"xml_a": f["xml_a"]}, {}), ("summaries", {"xml_a": f["xml_a"], "xml_b": f["xml_b"]}, {})]
    packs = []
    for i, (mode, files, more) in enumerate(tasks):
        qt_out, direct_out = str(tmp_path / f"qt{i}"), str(tmp_path / f"direct{i}")
        os.makedirs(qt_out)
        os.makedirs(direct_out)
        _show(tab, qtbot, mode, files, output_dir=qt_out, **dict({"two_plans": False}, **more))
        listed = _stabling()                        # a unit report adds new stabling places to the user's list and
        tab.run()                                   # says so: both runs start from the same list
        qtbot.waitUntil(lambda: not tab.running, timeout=120000)
        assert tab.outputs, (mode, tab.said, tab.log.toPlainText())
        _stabling(listed)
        state = dict(tab._state(), output_dir=direct_out)
        files_, opts, extra = choices.run_args(state, tab.fleets())
        run_task(mode, files_, opts, extra, _version())
        got, want = _outputs(qt_out), _outputs(direct_out)
        assert got and got == want, (mode, _first_difference(got, want))
        if mode == "create":
            packs.append(os.path.join(qt_out, sorted(got)[0]))
    # two stats packs compared: the pack made above against itself made again from the updated plan
    qt_out, direct_out = str(tmp_path / "qtpacks"), str(tmp_path / "directpacks")
    os.makedirs(qt_out)
    os.makedirs(direct_out)
    second = str(tmp_path / "second")
    os.makedirs(second)
    _show(tab, qtbot, "create", {"xml_a": f["xml_b"], "trent_a": f["trent_b"]}, output_dir=second)
    tab.run()
    qtbot.waitUntil(lambda: not tab.running, timeout=120000)
    packs.append(tab.outputs[0])
    _show(tab, qtbot, "packs", {"pack_a": packs[0], "pack_b": packs[1]}, output_dir=qt_out)
    tab.run()
    qtbot.waitUntil(lambda: not tab.running, timeout=120000)
    assert tab.outputs, tab.log.toPlainText()
    files_, opts, extra = choices.run_args(dict(tab._state(), output_dir=direct_out), tab.fleets())
    run_task("packs", files_, opts, extra, _version())
    assert _outputs(qt_out) == _outputs(direct_out)


def test_a_run_can_be_stopped(tab, qtbot, tmp_path):
    f = _plans(str(tmp_path / "in"))
    out = str(tmp_path / "out")
    os.makedirs(out)
    _show(tab, qtbot, "create", {"xml_a": f["xml_a"], "trent_a": f["trent_a"]}, output_dir=out)
    tab.run()
    tab.stop_run()
    qtbot.waitUntil(lambda: not tab.running, timeout=60000)
    from rstools import run_texts
    assert tab.status.text() == run_texts.STOPPED or tab.outputs             # (it may finish first)
