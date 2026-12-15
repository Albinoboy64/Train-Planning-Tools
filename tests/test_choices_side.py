"""The owner's choices round (4.37.0) on Side by side (once called Live View; `live` inside the app): the page's new
name wherever the planner reads it (choice 1), the run button in the tool page's own words (15), the Train route
tick only for tasks whose items are trains (20), a TRENT print box replaced by the prints dropped on it while other
boxes add (12), Export starting in the default output folder (3) and the Stats Pack's comparisons of two plans as
tasks of their own (5). Synthetic data only; the window tests are skipped where PySide6 is not installed."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rstools.live import choices, crosslinks, routeview  # noqa: E402
from rstools.live.adapters import MODE_GROUPS  # noqa: E402
from rstools.live.specs import FILES, NAME, TITLE  # noqa: E402

TASKS = {m: label for _g, ms in MODE_GROUPS for m, label in ms}


# ------------------------------------------------------------------------------------------------------ the rules
def test_the_run_button_says_the_tool_pages_own_words_for_the_task():
    from cwn_compare import stock_state
    from rstools.statspack import choices as sp
    from rstools.timetable import choices as tt
    assert choices.run_text("cwn", TASKS["cwn"]) == stock_state.layout("compare").run_text
    assert choices.run_text("cwn_round", TASKS["cwn_round"]) == stock_state.layout("cumulative").run_text
    assert choices.run_text("berthing", TASKS["berthing"]) == stock_state.layout("berth_compare").run_text
    assert choices.run_text("timetables", TASKS["timetables"]) == "Check timetable" == \
        tt.layout("timetables", "timetables").run_text
    assert choices.run_text("prints", TASKS["prints"]) == "Compare train prints"
    assert choices.run_text("s4check", TASKS["s4check"]) == tt.layout(tt.S4, "timetables").run_text
    assert choices.run_text("daymerge", TASKS["daymerge"]) == "Check what could merge"
    assert choices.run_text("sp_plans", TASKS["sp_plans"]) == sp.MODES["plans"][1]
    for mode, label in TASKS.items():                       # every task: its tool's words, never a copy of them
        link = crosslinks.for_live(mode)
        assert link is not None and choices.run_text(mode, label) == crosslinks.run_words(link), mode
    for mode in ("units", "capacity"):                      # (the Stats Pack's own tasks for two plans: choice 5)
        link = crosslinks.for_live(mode)
        assert choices.run_text(mode, TASKS[mode]) == sp.MODES.get(link.mode, ("", "Compare"))[1]


def test_the_train_route_is_offered_only_where_the_items_are_trains():
    assert all(choices.route_shown(m) for m in choices.TRAIN_MODES
               if m not in ("running", "delays"))      # (HSP's trains, and the delay check's: no XML of their own here)
    assert not choices.route_shown("running") and not choices.route_shown("delays")
    assert choices.route_shown("tprcheck") and choices.route_shown("s4check") and choices.route_shown("daymerge")
    for mode in ("berthing", "berth_round", "sp_plans", "sp_packs", "units", "capacity", "sp_summaries", "s4docs",
                 "tprs", "associations"):
        assert not choices.route_shown(mode), mode
    assert set(choices.ROUTE_MODES) <= set(TASKS)
    from types import SimpleNamespace
    item = SimpleNamespace(label="1A23 SX", key="1A23|SX", versions=(None, None), names=(), status="", group="",
                           notes=[])
    by = {m.action: m for m in routeview.list_menu(item, False, "", False, route=False) if not m.separator}
    assert not by["route"].enabled                                     # (no Train route on this task)
    assert {m.action: m for m in routeview.list_menu(item, False, "", False)}["route"].enabled


def test_a_trent_print_box_takes_the_prints_dropped_in_place_of_its_own_and_other_boxes_add():
    trent = choices.place_files("sp_plans", ["new1.docx", "new2.docx"], {"ta": "old.docx"}, key="ta")
    assert trent.files == {"ta": "new1.docx ; new2.docx"}
    assert choices.trent_box("capacity", "tb") and choices.trent_box("units", "ta")
    assert not choices.trent_box("s4check", "a") and not choices.trent_box("prints", "a")
    pdfs = choices.place_files("s4check", ["b.pdf"], {"a": "a.pdf"}, key="a")
    assert pdfs.files == {"a": "a.pdf ; b.pdf"}                           # (Section 4 PDFs: added)
    xmls = choices.place_files("berth_round", ["n2.xml"], {"xb": "n1.xml"}, key="xb")
    assert xmls.files == {"xb": "n1.xml ; n2.xml"}
    assert choices.recent_type("units", "tb") == "trent" and choices.recent_type("units", "xa") is None


def test_the_stats_packs_comparisons_of_two_plans_are_its_own_tasks():
    units, seats = crosslinks.for_live("units"), crosslinks.for_live("capacity")
    assert (units.tool, units.mode) == ("stats", "units_compare")
    assert (seats.tool, seats.mode) == ("stats", "seats_compare")
    for link in (units, seats):
        assert dict(link.boxes) == {"xa": "xml_a", "ta": "trent_a", "xb": "xml_b", "tb": "trent_b"}
        assert crosslinks.for_tool("stats", link.mode) is link
    assert crosslinks.for_tool("stats", "units") is None and crosslinks.for_tool("stats", "seats") is None
    assert not hasattr(units, "two_plans")                    # (no two-plans flag: the tasks say it)


def test_the_new_name_in_the_rules_and_files():
    assert NAME == "Side by side" and TITLE.endswith(" - Side by side")
    assert crosslinks.browse_words("cwn") == crosslinks.browse_words("units") == "Browse side by side"
    import inspect

    from rstools.live import export, progress
    for module in (choices, crosslinks, export, progress, routeview):
        strings = [line for line in inspect.getsource(module).splitlines() if '"' in line and "Live View" in line
                   and not line.strip().startswith(("#", '"""'))]
        assert not strings, (module.__name__, strings)


def test_an_export_on_paper_is_headed_with_the_new_name(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from rstools.live import export
    from rstools.timetable import xlstyle
    titles = []
    monkeypatch.setattr(xlstyle, "save", lambda wb, path, title, sections=None: titles.append(title))
    res = SimpleNamespace(title="Two prints", counts={}, warnings=[], columns=["A"])
    export.export(str(tmp_path / "x.pdf"), res, [], "All", "")
    assert titles == ["Side by side – Two prints"]


def test_a_progress_file_of_another_kind_is_refused_in_the_new_words(tmp_path):
    from rstools.live import progress
    p = tmp_path / "x.json"
    p.write_text('{"kind": "other"}', encoding="utf-8")
    with pytest.raises(ValueError, match="not a Side by side progress file"):
        progress.load(str(p))


# ------------------------------------------------------------------------------------------------------ the window
@pytest.fixture
def tab(qtbot, monkeypatch, tmp_path):
    pytest.importorskip("PySide6")
    from cwn_compare.options import Options
    from tpt_qt import app as qt_app, shell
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
    return w.page("live")


def _texts(root):
    from PySide6.QtWidgets import QAbstractButton, QLabel, QLineEdit, QWidget
    out = [root.accessibleName()]
    for w in root.findChildren(QWidget):
        out += [w.accessibleName(), w.toolTip(), w.accessibleDescription()]
        if isinstance(w, (QLabel, QAbstractButton)):
            out.append(w.text())
        if isinstance(w, QLineEdit):
            out.append(w.placeholderText())
    return [t for t in out if t]


def test_the_page_is_named_side_by_side_and_says_live_view_nowhere(tab, qtbot):
    from PySide6.QtWidgets import QLabel
    assert tab.accessibleName() == "Side by side"
    assert any(label.text() == "Side by side" for label in tab.findChildren(QLabel))
    for mode in TASKS:
        tab.set_mode(mode)
        assert not [t for t in _texts(tab) if "Live View" in t], mode
    tab.toggle_window()
    try:
        assert tab.window_out.windowTitle() == TITLE
    finally:
        tab.bring_back()


def test_each_task_runs_with_its_tool_pages_words(tab):
    for mode, label in TASKS.items():
        tab.set_mode(mode)
        assert tab.run_bar.run.text() == choices.run_text(mode, label), mode
    tab.set_mode("timetables")
    assert tab.run_bar.run.text() == "Check timetable"


def test_the_train_route_tick_and_pane_go_for_a_task_of_rows_and_come_back(tab):
    tab.set_mode("cwn")
    tab.route_tick.setChecked(True)
    assert tab.route_tick.isVisibleTo(tab) and tab.route_pane.isVisibleTo(tab)
    tab.set_mode("berthing")                                      # (berths: no route)
    assert not tab.route_tick.isVisibleTo(tab) and not tab.route_pane.isVisibleTo(tab)
    assert not tab.route_divider.isVisibleTo(tab)
    assert tab.window_.opts.live_route is True                   # (kept as it was left, for the next train task)
    tab._show_route()                                             # (the menu's route item does nothing here)
    assert not tab.route_pane.isVisibleTo(tab)
    tab.set_mode("prints")
    assert tab.route_tick.isVisibleTo(tab) and tab.route_tick.isChecked() and tab.route_pane.isVisibleTo(tab)
    tab.route_tick.setChecked(False)


def test_dropping_on_a_trent_box_replaces_its_prints_and_on_a_pdf_box_adds(tab, tmp_path):
    for name in ("old.docx", "new1.docx", "new2.docx", "a.pdf", "b.pdf"):
        (tmp_path / name).write_text("x")
    tab.set_mode("units")
    tab.boxes["ta"].set_text(str(tmp_path / "old.docx"))
    tab.take_files([str(tmp_path / "new1.docx"), str(tmp_path / "new2.docx")], "ta")
    assert tab.boxes["ta"].text() == f"{tmp_path / 'new1.docx'} ; {tmp_path / 'new2.docx'}"
    tab.set_mode("s4docs")
    tab.boxes["a"].set_text(str(tmp_path / "a.pdf"))
    tab.take_files([str(tmp_path / "b.pdf")], "a")
    assert tab.boxes["a"].text() == f"{tmp_path / 'a.pdf'} ; {tmp_path / 'b.pdf'}"


def test_export_and_progress_start_in_the_default_output_folder(tab, qtbot, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    import test_qt_live
    d = str(tmp_path / "in")
    os.makedirs(d)
    test_qt_live._compared(tab, qtbot, d)
    root = tmp_path / "outputs"
    root.mkdir()
    tab.window_.opts.output_root = str(root)
    asked = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (asked.append(a), ("", ""))[1]))
    tab.export()
    tab.save_progress()
    (_p, title, start, _f), (_p2, title2, start2, _f2) = asked
    assert os.path.dirname(start) == str(root) and os.path.basename(start).startswith("Side by side ")
    assert title == "Export the list" and title2 == "Save Side by side progress"
    assert os.path.dirname(start2) == str(root) and os.path.basename(start2).startswith("Side by side progress ")


# ------------------------------------------------------------------------- choice 11: two more tasks (the rules)
def _query(**more):
    import test_hsp_running as tr
    return dict({"frm": "BTN", "to": "VIC", "t1": "0700", "t2": "0800", "d1": tr.D1, "d2": tr.D2, "days": "WEEKDAY",
                 "tocs": [], "key": "k"}, **more)


def test_running_against_the_plan_train_by_train_agrees_with_the_report():
    """Each train is the report's (running.analyse, the same HSP reading): its figures in the status, and every run's
    calls with booked and actual times under it (tests/test_hsp_running.py's made-up HSP)."""
    import test_hsp_running as tr
    from rstools.live.adapters import running_check
    from rstools.live.model import CHANGED, ISSUE, SAME
    from rstools.livefeed import hsp, running
    res = running_check(_query(), lambda m: None, opener=tr.fake([]))
    svcs = hsp.services("k", "BTN", "VIC", "0700", "0800", tr.D1, tr.D2, "WEEKDAY", opener=tr.fake([]))
    got = hsp.all_details("k", [r for s in svcs for r in s.rids], opener=tr.fake([]))
    report = running.analyse(svcs, got.runs, "BTN", "VIC", running.station_names())
    assert [it.label.split()[0] for it in res.items] == [r[0] for r in report.by_train] == ["07:06", "07:36"]
    first, second = res.items
    assert first.state == ISSUE and first.status == "2 runs: 1 on time, 1 more than 5 min late; most 7 min late"
    assert second.state == ISSUE and second.status == "2 runs: 1 on time, 1 with no arrival recorded"
    assert res.columns[:4] == ["Date", "Station", "Booked arr", "Actual arr"]
    late = [r for r in first.rows if r.cells[0] == "02/11/2026"]
    assert [r.cells[6] for r in late] == ["0", "2", "7"] and [r.state for r in late] == [SAME, CHANGED, ISSUE]
    assert late[-1].cells[7] == "A fire at a station"                      # (the delay reason in words)
    gone = [r for r in second.rows if r.cells[0] == "03/11/2026"]
    assert len(gone) == 1 and gone[0].state == ISSUE and gone[0].cells[7].startswith("No arrival recorded")
    assert res.title.startswith("Running against the plan: ") and "weekdays 02/11/2026 to 03/11/2026" in res.title


def test_the_running_check_takes_timing_tools_choices_and_says_what_is_missing():
    from rstools.timetable import choices as tt
    state = tt.from_settings({"mode": tt.RUNNING})
    state.update(rn_from="Brighton (BTN)", rn_to="vic", rn_t1="07:00", rn_t2="0800", rn_d1="02/11/2026",
                 rn_d2="03/11/2026", rn_tocs="gx")
    query, problem = choices.running_query(state, "k")
    assert problem == "" and query is not None
    assert (query["frm"], query["to"], query["t1"], query["key"], query["tocs"]) == ("BTN", "VIC", "0700", "k", ["GX"])
    none, why = choices.running_query(state, "")
    assert none is None and why == tt.check_running(state, False) and "Settings > Accounts and keys" in why
    assert choices.files_for_run("running", {}) == ({}, "") and choices.problem_box("running", {}) == ""
    assert choices.files_title("running") == "Choices" and choices.files_title("cwn") == "Files"
    assert choices.uses_note("running", True)[1] == "timing"
    assert choices.run_options("running", {"passenger_only": False, "check_header": True, "check_timing": True},
                               True, None, None, query)["running"] == query
    assert choices.items_word("running") == "trains" and not choices.route_shown("running")


def _next_day_plan(tmp_path, monkeypatch):
    import test_nextday as tn
    from rstools.berthing import nextday
    from test_berthing import xml
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    monkeypatch.setattr(nextday, "Places", lambda at=None: tn.PLACES)
    monkeypatch.setattr(nextday, "model_ends", lambda locs, places, model=None: {})
    trains, diagrams = tn.dead_end()
    path = tmp_path / "plan.xml"
    path.write_text(xml(trains, diagrams))
    return str(path)


def test_next_day_diagram_numbers_unit_by_unit_are_the_lists_own_rows(tmp_path, monkeypatch):
    """Every row of Stock Tools' next-day list is an item, with the same values (rstools.berthing.engine
    .next_day_list's workbook, read back): parity with the engine."""
    import openpyxl

    from rstools.berthing import engine, nextday
    from rstools.live.adapters import compute
    from rstools.live.model import CHANGED
    plan = _next_day_plan(tmp_path, monkeypatch)
    res = compute("berth_next", {"xa": [plan]}, next_day="berths")
    out = engine.next_day_list([plan], str(tmp_path), next_day="berths")
    ws = openpyxl.load_workbook(out.chart)["Next-day workings"]
    head = next(i for i in range(1, 10) if ws.cell(i, 1).value == "Night")
    sheet = [["" if c is None else str(c) for c in row] for row in ws.iter_rows(min_row=head + 1, values_only=True)]
    shown = [[r.cells[1] for r in it.rows] for it in res.items]
    assert shown == sheet and sheet
    assert all([r.cells[0] for r in it.rows] == nextday.LIST_HEADERS for it in res.items)
    mon = {it.label: it for it in res.items if it.label.endswith("(Mon)")}
    assert {"BI1 (Mon)", "BI2 (Mon)"} <= set(mon)
    assert mon["BI1 (Mon)"].state == CHANGED and mon["BI1 (Mon)"].status.startswith("Attune's notes give")
    assert res.warnings == [out.summary]
    assert choices.uses_note("berth_next", True, "berths")[0].startswith(
        "Follows Stock Tools' Next-day workings from: next-day workings worked out from the berths.")


def test_the_new_tasks_are_linked_to_their_tool_tasks():
    assert crosslinks.for_live("running").mode == "running" and crosslinks.for_live("running").boxes == ()
    assert dict(crosslinks.for_live("berth_next").boxes) == {"xa": "berth:0", "xb": "berth:1"}
    assert crosslinks.for_tool("timing", "running").live == "running"
    assert crosslinks.for_tool("stock", "berth_next").live == "berth_next"
    assert choices.run_text("running", TASKS["running"]) == "Check running"
    groups = {g: [m for m, _l in ms] for g, ms in MODE_GROUPS}
    assert groups["Stock Tools"].index("berth_next") < groups["Stock Tools"].index("berthing")
    assert groups["Timing Tools"].index("running") == groups["Timing Tools"].index("list_tt") + 1
    assert FILES["running"] == [] and [k for k, *_r in FILES["berth_next"]] == ["xa", "xb"]


# ------------------------------------------------------------------------- choice 11: the window
def test_side_by_side_checks_running_with_timing_tools_choices(tab, qtbot, monkeypatch):
    import test_hsp_running as tr
    import test_qt_timing
    from rstools.live.adapters import running_check
    from rstools.livefeed import account, running
    timing = tab.window_.page("timing")
    timing.set_mode("running")
    test_qt_timing._running(timing, rn_from="btn", rn_to="London Victoria (VIC)", rn_t1="0700", rn_t2="08:00")
    monkeypatch.setattr(account, "hsp_key", lambda *a: "")
    tab.set_mode("running")
    assert tab.files_card.title() == "Choices" and not any(b.isVisibleTo(tab) for b in tab.boxes.values())
    assert tab.uses_link.text() == "Show Timing Tools" and tab.run_bar.run.text() == "Check running"
    tab.run()
    assert tab.result_bar.state == "warn" and not tab.running
    assert [b.text() for b in tab.result_bar.buttons] == ["Accounts and keys..."]
    monkeypatch.setattr(account, "hsp_key", lambda *a: "k")
    real = running.fetch
    monkeypatch.setattr(running, "fetch", lambda *a, **k: real(*a, **dict(k, opener=tr.fake([]))))
    tab.run()
    qtbot.waitUntil(lambda: not tab.running and tab.result is not None, timeout=60000)
    want = running_check(_query(), lambda m: None, opener=tr.fake([]))
    assert [(it.key, it.state, it.status) for it in tab.result.items] == \
        [(it.key, it.state, it.status) for it in want.items]
    assert [b.text() for b in tab.result_bar.buttons] == ["Make the report in Timing Tools..."]


def test_side_by_side_lists_next_day_numbers_with_stock_tools_choice(tab, qtbot, tmp_path, monkeypatch):
    from rstools.live.adapters import compute
    plan = _next_day_plan(tmp_path, monkeypatch)
    stock = tab.window_.page("stock")                              # (its 'Next-day workings from' as shown)
    stock.next_from.setCurrentIndex(stock.next_from.findData("berths"))
    tab.set_mode("berth_next")
    assert "worked out from the berths" in tab.uses_note.text() and not tab.route_tick.isVisibleTo(tab)
    tab.boxes["xa"].set_text(plan)
    tab.run()
    qtbot.waitUntil(lambda: not tab.running and tab.result is not None, timeout=60000)
    want = compute("berth_next", {"xa": [plan]}, next_day="berths")
    assert [(it.key, it.state, it.status) for it in tab.result.items] == \
        [(it.key, it.state, it.status) for it in want.items]
    assert tab.run_bar.run.text() == "Create next-day diagram numbers"


def test_side_by_side_checks_the_date_splits_as_the_report_does(tmp_path, monkeypatch):
    """Check the date splits in Side by side (4.37.21): the report's parts, flags and changed diagrams item by item
    (both read through splitcheck.survey), linked to Stock Tools' task of the same name."""
    import openpyxl

    import test_nextday as tn
    from rstools.berthing import splitcheck
    from rstools.live import crosslinks
    from rstools.live.adapters import MODE_GROUPS, compute
    from rstools.live.model import CHANGED, ISSUE, REMOVED, SAME
    monkeypatch.setenv("APPDATA", str(tmp_path))
    xml = tmp_path / "x.xml"
    xml.write_text(tn.later_plan(arrive="23:30:00"))
    res = compute("date_check", {"xa": [str(xml)]})
    rep = splitcheck.check([str(xml)], str(tmp_path))
    parts = [it for it in res.items if it.group == "Parts"]
    assert [(it.label, it.state) for it in parts] == [("16/05/27 to 15/09/27", SAME), ("16/09/27 to 11/12/27", CHANGED)]
    assert [it.status for it in res.items if it.state == ISSUE] == rep.warnings
    wb = openpyxl.load_workbook(rep.chart)
    sheet = {row[0]: row[3:] for row in wb["Diagrams"].iter_rows(min_row=4, values_only=True) if row[0]}
    wb.close()
    shown = {it.label.split(" ")[0]: tuple(r.cells[1] for r in it.rows) for it in res.items
             if it.key.startswith("diagram|")}
    assert shown == sheet
    assert {it.label: it.state for it in res.items if it.key.startswith("diagram|")} == {
        "BI1 (377/4)": CHANGED, "BI7 (377/4)": REMOVED}
    assert res.warnings[0].startswith("2 date splits") and "2 things to check" in res.warnings[0]
    assert dict(crosslinks.for_live("date_check").boxes) == {"xa": "berth:0", "xb": "berth:1"}
    assert crosslinks.for_tool("stock", "date_check").live == "date_check"
    assert ("date_check", "Check the date splits") in dict(MODE_GROUPS)["Stock Tools"]


def test_the_date_splits_task_follows_stock_tools_report_choices():
    extra = choices.run_options("date_check", {"passenger_only": False, "check_header": True, "check_timing": True},
                                True, None, None, split={"show_staggers": True, "operators": ["SNGX"]})
    assert extra["split"] == {"show_staggers": True, "operators": ["SNGX"]}
    assert "split" not in choices.run_options("cwn", {"passenger_only": False, "check_header": True,
                                                      "check_timing": True}, True, None, None)
    text, key = choices.uses_note("date_check", True, split={"operators": ["SNGX", "TLGN"]})
    assert key == "stock" and "shown in the part they belong to; SNGX, TLGN only." in text
