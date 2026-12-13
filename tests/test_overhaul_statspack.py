"""UI overhaul, the Stats Pack page: one label column, the capacity report's optional files in the Input card (one
PTAC archive box), the shared Output card and day picker, checks, drops and failures in the result bar, greyed
controls that say why, Enter runs, finish titles, and the words rules on the page.
Synthetic data only; skipped where PySide6 is not installed."""
import os
import re
import sys
import zipfile

import pytest

pytest.importorskip("PySide6")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QAbstractButton, QLabel, QMessageBox  # noqa: E402

from cwn_compare.options import Options  # noqa: E402
from rstools.statspack import choices  # noqa: E402
from tpt_qt import app as qt_app, shell  # noqa: E402


@pytest.fixture
def boxes_said(monkeypatch):
    out = []

    def say(*a, **k):
        out.append(a[2] if len(a) > 2 else "")
        return QMessageBox.StandardButton.Ok
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(say))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    return out


@pytest.fixture
def tab(qtbot, boxes_said, monkeypatch):
    qt_app.make_app()
    w = shell.MainWindow(Options(), save_settings=False)
    monkeypatch.setattr(w.host, "recent", lambda paths: True)
    monkeypatch.setattr(w.host, "notify", lambda *a, **k: True)
    monkeypatch.setattr(w, "open_outputs", lambda *a, **k: None)
    qtbot.addWidget(w)
    w.resize(1280, 820)
    w.show()
    qtbot.waitExposed(w)
    w.show_tool("stats")
    t = w.page("stats")
    t.boxes_said = boxes_said
    return t


def _result(tab) -> str:
    bar = tab.action_bar.result
    return bar.accessibleDescription() if bar.isVisibleTo(tab) else ""


def _workbook(path, sheets):
    """An Excel file with only its list of tabs (all is_pack reads)."""
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    tabs = "".join(f'<sheet name="{n}" sheetId="{i + 1}"/>' for i, n in enumerate(sheets))
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{ns}"><sheets>{tabs}</sheets></workbook>')
    return str(path)


def test_the_page_has_no_alt_letter_clashes_and_every_box_starts_on_one_line(tab, qtbot):
    from tpt_qt.widgets import mnemonic_clashes
    assert mnemonic_clashes(tab) == []
    for mode in choices.MODES:
        tab.set_mode(mode)
        qtbot.wait(20)
        lefts = {tab.boxes[k].edit.mapTo(tab, tab.boxes[k].edit.rect().topLeft()).x()
                 for k, _l in choices.layout(mode, False).boxes}
        lefts.add(tab.out.folder.edit.mapTo(tab, tab.out.folder.edit.rect().topLeft()).x())
        lefts.add(tab.out.name.mapTo(tab, tab.out.name.rect().topLeft()).x())
        assert len(lefts) == 1, (mode, lefts)
        shown = [tab.boxes[k] for k, _l in choices.layout(mode, False).boxes] + [tab.out.folder]
        rights = {b.edit.mapTo(tab, b.edit.rect().topRight()).x() for b in shown}
        assert len(rights) == 1, (mode, rights)                  # (Browse... and Add... the same width)


def test_every_task_with_days_keeps_two_columns_at_the_default_size(tab, qtbot):
    """Look item 14: the capacity report dropped to one column at the default window size."""
    if tab.window().width() < 1280:                      # (a screen too small for the default size, as the build
        pytest.skip("the screen is smaller than the window's default size")     # machine's 1024 x 768)
    for mode in choices.MODES:
        tab.set_mode(mode)
        if choices.layout(mode, False).selection:
            try:
                qtbot.waitUntil(lambda: tab.page_scroll.side_by_side(), timeout=5000)
            except Exception:                                          # (what the page had, to see why)
                raise AssertionError((mode, tab.window().size(), tab.page_scroll.size(),
                                      tab.page_scroll.left_col.sizeHint(), tab.page_scroll.right_col.sizeHint()))
    tab.set_mode("packs")                                # nothing on the right: one column, not stretched
    assert not tab.page_scroll.right_col.isVisibleTo(tab)
    assert tab.page_scroll.left_col.maximumWidth() < 2000
    tab.set_mode("create")
    assert tab.page_scroll.right_col.isVisibleTo(tab) and tab.page_scroll.left_col.maximumWidth() > 10000


def test_optional_files_are_in_the_input_card_labelled_and_plural(tab):
    tab.set_mode("seats")
    for key, label in (("loadings", "GTR loadings (optional):"), ("consists", "PTAC archive (optional):")):
        box = tab.extra_boxes[key]
        assert box.isVisibleTo(tab) and tab.in_form.label(key).text() == label
        assert box.edit.placeholderText() == "Drop files here" and box.browse.text() == "Add..."
        assert tab.in_card.isAncestorOf(box)
    assert len([b for b in tab.findChildren(type(tab.consists)) if "PTAC" in b.edit.accessibleName()]) == 1
    assert tab.boxes["trent_a"].edit.placeholderText() == "Drop files here"
    assert tab.boxes["xml_a"].edit.placeholderText() == "Drop a file here"
    tab.set_mode("create")
    assert not tab.loadings.isVisibleTo(tab) and not tab.consists.isVisibleTo(tab)
    tab.set_mode("units")
    assert tab.consists.isVisibleTo(tab) and not tab.loadings.isVisibleTo(tab)


def test_a_check_is_said_in_the_result_bar_and_enter_runs(tab):
    tab.set_mode("create")
    tab.out.name.returnPressed.emit()                    # Enter in a box runs, as F5 does
    assert _result(tab) == "Choose the Attune XML." and not tab.boxes_said and not tab.running
    st = dict(tab._state())
    assert choices.problem_box(st, "before") == "xml_a"


def test_a_failure_is_said_in_the_result_bar_not_a_message_box(tab):
    tab._run_mode = "seats"
    tab._failed("The XML could not be read.")
    bar = tab.action_bar.result
    assert bar.state == "error" and _result(tab).startswith("Capacity report failed")
    assert not tab.boxes_said


def test_a_finished_run_is_titled_and_offers_the_next_steps(tab, tmp_path):
    out = tmp_path / "Capacity 1F DEC26.xlsx"
    out.write_bytes(b"x")
    tab._run_mode = "seats"
    tab._done([str(out)], ["one"], "Capacity report for 1F.")
    bar = tab.action_bar.result
    assert _result(tab).startswith("Capacity report finished") and bar.state == "warn"
    assert [b.text() for b in bar.buttons] == ["Open", "Open folder"]
    assert "1 warning, listed under Details." in _result(tab)
    assert tab.open_button.usable() and tab.open_button.outputs == [str(out)]           # (Open, one split button)
    assert {m: choices.FINISHED[m] for m in choices.MODES} and set(choices.FINISHED) == set(choices.MODES)


def test_greyed_controls_say_why(tab):
    from tpt_qt.widgets import NOTHING_MADE
    tab.set_mode("units")
    tab.unit_periods["days"].setChecked(True)
    assert not tab.wash_carry.isEnabled() and "Whole week" in tab.wash_carry.toolTip()
    tab.unit_periods["week"].setChecked(True)
    assert tab.wash_carry.toolTip() == choices.WASH_CARRY_TIP
    assert not tab.open_button.usable() and tab.open_button.toolTip().startswith(NOTHING_MADE)
    tab.set_mode("mileage")
    assert not tab.day_picker.isEnabled() and tab.day_picker.toolTip() == choices.DAYS_OFF["mileage"]
    tab.set_mode("seats")
    tab.seat_window.setChecked(False)
    assert not tab.seat_station.isEnabled() and "Only trains between" in tab.seat_station.toolTip()


def test_loadings_and_ptac_days_dropped_on_the_page_go_to_their_boxes(tab, tmp_path):
    loads = _workbook(tmp_path / "2026-27 P08 GTR Passenger Loading.xlsx", ["Week 1", "Week 2"])
    pack = _workbook(tmp_path / "Stats pack for DEC26.xlsx", ["Glossary", "Fleet", "MO Fleet"])
    days = tmp_path / "ptac"
    days.mkdir()
    for d in ("03", "04"):
        (days / f"passenger-consist-202612{d}.log.gz").write_bytes(b"x")
    assert choices.is_pack(pack) and not choices.is_pack(loads)
    tab.set_mode("seats")
    tab.take_files([loads, str(days)], None)                # (a folder gives the files in it)
    assert tab.mode() == "seats" and tab.loadings.text() == loads
    assert [os.path.basename(p) for p in choices.split_paths(tab.consists.text())] == \
        ["passenger-consist-20261203.log.gz", "passenger-consist-20261204.log.gz"]
    tab.set_mode("units")
    tab.consists.set_text("")
    tab.take_files([str(days)], None)                       # the unit reports: Diagrams run ticked with them
    assert tab.unit_ticks["ran"].isChecked() and tab.consists.text()
    tab.set_mode("create")
    tab.take_files([loads], None)                           # not a stats pack: not sent to Compare stats packs
    assert tab.mode() == "create" and _result(tab) == choices.DROP_EXTRAS["loadings"]
    tab.take_files([pack], None)
    assert tab.mode() == "packs" and tab.boxes["pack_a"].text() == pack


def test_the_rules_route_extras_by_task():
    empty = {k: "" for k in choices.BOXES}
    plan = choices.drop_plan(["x.log.gz"], "seats", False, empty)
    assert plan.files == {"consists": "x.log.gz"} and plan.mode == "seats"
    assert choices.drop_plan(["x.log.gz"], "create", False, empty).warning == choices.DROP_EXTRAS["consists"]
    assert choices.drop_plan(["a.log.gz", "b.log.gz"], "units", False, empty, key="consists").files == \
        {"consists": "a.log.gz; b.log.gz"}
    assert choices.extras_for("seats") == ("loadings", "consists") and choices.extras_for("create") == ()


def test_the_page_words_follow_the_rules(tab):
    """No hyphen as a dash, no '(s)', no contractions; sentence tooltips end with a full stop; task names and
    the window labels say 'ticked days', 'rail period' and 'plans'."""
    from rstools.statspack.labels import OUTPUTS
    texts, tips = [], []
    for mode in choices.MODES:
        tab.set_mode(mode)
        for w in [*tab.findChildren(QLabel), *tab.findChildren(QAbstractButton)]:
            if w.isVisibleTo(tab) and w.text():
                texts.append(w.text())
            if w.toolTip():
                tips.append(w.toolTip())
    texts += [text for _m, text in choices.MODES.values()] + list(OUTPUTS.values())
    for text in texts + tips:
        assert " - " not in text and "(s)" not in text and not re.search(r"n't\b", text), text
    for tip in tips:
        if " " in tip.strip() and not tip.endswith(")"):
            assert tip.rstrip().endswith("."), tip
    assert "rail period" in choices.MODES["mileage"][0] and "diagrams run" in choices.MODES["units"][0]
    assert all("selected" not in t for t in OUTPUTS.values())
    assert choices.MODES["units_compare"][0] == "Compare the unit reports of two plans"       # (the tick before
    assert choices.MODES["seats_compare"][0] == "Compare the capacity report of two plans"    # 4.37, now tasks)
