"""The UI overhaul's links between Side by side and the tool pages (rstools.live.crosslinks):
every Side by side task has the tool task that writes its report (or a reason it has none), each Side by side box
goes to the tool's box of the same name and back, and in the window a tool's run offers *Browse side by side* and a
Side by side run *Make the report in ...*, each showing the other page with the task chosen and the same files in the
same boxes, not run, the other page's options kept. Synthetic data only; skipped (the window tests) where PySide6 is
not installed."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cwn_compare.stock_specs import BERTH_MODES, STOCK_TASKS  # noqa: E402
from rstools.live import crosslinks  # noqa: E402
from rstools.live.adapters import MODE_GROUPS  # noqa: E402
from rstools.live.specs import FILES  # noqa: E402
from rstools.statspack import choices as sp  # noqa: E402
from rstools.timetable import choices as tt  # noqa: E402

LIVE_MODES = [m for _g, tasks in MODE_GROUPS for m, _l in tasks]
GROUP_TOOL = {"Stock Tools": "stock", "Stats Pack": "stats", "Timing Tools": "timing"}


def _tool_labels(link):
    """The tool task's boxes: key -> its label, as that page shows them for the task."""
    if not link.boxes:                                   # (the running check: no files, Timing Tools' choices)
        return {}
    if link.tool == "stock":
        if link.mode in BERTH_MODES:
            return {f"berth:{i}": label for i, (label, _k) in enumerate(BERTH_MODES[link.mode][1])}
        from cwn_compare import stock_state
        look = stock_state.layout(link.mode)
        return {"original": look.orig_label, "updated": look.upd_label}
    if link.tool == "stats":
        return dict(sp.files_for(link.mode))
    if link.mode == tt.S4:
        return {f"s4_{k}": label for k, label, _m in tt.S4_BOXES}
    if link.mode == tt.ASSOC:
        return {f"as_{k}": label for k, label, _e, _f in tt.ASSOC_BOXES}
    if link.mode == tt.TOVR:       # (the list to check and the tracker are for the sheet: Side by side has neither)
        return {f"tv_{k}": label for k, label, _e, _f in tt.TOVR_BOXES if k not in ("trains", "tracker")}
    if link.mode == tt.CHANGES:    # (Side by side takes the two timetables only: evidence is for the document)
        return {f"cs_{k}": label for k, label, _e, _f in tt.CS_BOXES if k in ("old", "new")}
    return dict(zip(("a", "b"), tt.SIDES[link.mode]))


def _words(label: str) -> str:
    return label.replace("(optional)", "").replace(":", "").strip().lower()


def test_every_live_view_task_has_a_report_task_or_a_reason():
    """A Side by side task added without a link fails here: add a crosslinks.Link, or say why in UNLINKED."""
    for mode in LIVE_MODES:
        link = crosslinks.for_live(mode)
        assert (link is None) == (mode in crosslinks.UNLINKED), mode
        assert link is not None or crosslinks.UNLINKED[mode].strip(), mode
    assert {link.live for link in crosslinks.LINKS} <= set(LIVE_MODES)
    assert set(crosslinks.UNLINKED) <= set(LIVE_MODES)
    assert len({link.live for link in crosslinks.LINKS}) == len(crosslinks.LINKS)          # one link a task


def test_each_link_is_to_its_own_tools_task_and_every_box_goes_to_the_box_of_the_same_name():
    """Every Side by side box of the task is linked once, to the tool's box with the same words (Original to
    Original, the reference to the reference), never by the files' dates."""
    tool_modes = {"stock": {m for m, _l in STOCK_TASKS}, "stats": set(sp.MODES), "timing": set(tt.MODES_ALL)}
    for group, tasks in MODE_GROUPS:
        for mode, _label in tasks:
            link = crosslinks.for_live(mode)
            assert link is not None and link.tool == GROUP_TOOL[group], mode
            assert link.mode in tool_modes[link.tool], mode
            ours = [k for k, _t in link.boxes]
            theirs = [k for _o, k in link.boxes]
            assert sorted(ours) == sorted(k for k, *_r in FILES[mode]), mode       # each Side by side box once
            labels = _tool_labels(link)
            assert sorted(theirs) == sorted(labels), mode                             # each tool box once
            live_labels = {k: label for k, label, _e, _m in FILES[mode]}
            for o, t in link.boxes:
                assert _words(live_labels[o]) == _words(labels[t]), (mode, o, t)
            assert crosslinks.for_tool(link.tool, link.mode) is link, mode


def test_files_go_box_to_box_both_ways():
    for link in crosslinks.LINKS:
        live = {k: f"C:\\plans\\{link.live}-{k}" for k, *_r in FILES[link.live]}
        tool = crosslinks.tool_files(link, live)
        assert crosslinks.live_files(link, tool) == live, link.live
        assert len(set(tool.values())) == len(live), link.live                     # none dropped or doubled
    link = crosslinks.for_live("s4check")
    assert crosslinks.tool_files(link, {"xa": "p.xml"}) == {"s4_xml": "p.xml", "s4_pdf": "", "s4_vpt": "",
                                                            "s4_others": ""}       # (a blank box emptied there)


def test_tasks_with_nothing_to_browse_have_no_link():
    for tool, mode in (("stock", "batch"), ("stock", "reorder"), ("stock", "station"), ("stock", "berth_make"),
                       ("stats", "create"), ("stats", "mileage"), ("stats", "summary")):
        assert crosslinks.for_tool(tool, mode) is None, (tool, mode)
    assert crosslinks.for_tool("timing", tt.TOVR).live == "changes"                # (4.37.7: rows beside the plans)
    assert crosslinks.for_tool("stats", "units") is None and crosslinks.for_tool("stats", "seats") is None
    assert crosslinks.for_tool("stats", "units_compare").live == "units"           # (choice 5: tasks of their own)
    assert crosslinks.for_tool("stats", "seats_compare").live == "capacity"


def test_the_buttons_words():
    from rstools.live import choices
    for mode in LIVE_MODES:
        assert crosslinks.browse_words(mode) == crosslinks.BROWSE == "Browse side by side"      # (choice 1)
        link = crosslinks.for_live(mode)
        assert crosslinks.report_words(link) == f"Make the report in {crosslinks.TOOL_NAMES[link.tool]}..."
        assert choices.run_text(mode, "") == crosslinks.run_words(link) != "", mode            # (choice 15)


def test_the_backend_module_has_no_window_code():
    import inspect
    src = inspect.getsource(crosslinks)
    assert "PySide6" not in src and "tpt_qt" not in src


# ------------------------------------------------------------------------------------------------------ the window
@pytest.fixture
def win(qtbot, monkeypatch, tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QMessageBox

    from cwn_compare.options import Options
    from tpt_qt import app as qt_app, shell
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    qt_app.make_app()
    w = shell.MainWindow(Options(), save_settings=False)
    monkeypatch.setattr(w.host, "recent", lambda paths: True)
    monkeypatch.setattr(w.host, "notify", lambda *a, **k: True)
    monkeypatch.setattr(w, "open_outputs", lambda *a, **k: None)
    monkeypatch.setattr(w, "notify_done", lambda *a, **k: None)
    qtbot.addWidget(w)
    w.resize(1300, 900)
    w.show()
    qtbot.waitExposed(w)
    return w


def _button(page, words):
    bar = page.action_bar.result
    assert bar.isVisibleTo(page), bar.accessibleDescription()
    found = [b for b in bar.buttons if b.text() == words]
    assert found, [b.text() for b in bar.buttons]
    assert found[0].accessibleName() == words
    return found[0]


def _live_files(link, folder):
    """Made-up paths of the right kind for each of the Side by side task's boxes (two for a box taking several)."""
    out = {}
    for key, _label, exts, many in FILES[link.live]:
        one = os.path.join(folder, f"{link.live}-{key}{exts[0]}")
        out[key] = one + (" ; " + one.replace(exts[0], "-2" + exts[0]) if many else "")
    return out


def test_every_link_shows_the_other_page_with_the_task_and_the_files_and_back(win, tmp_path):
    """Side by side -> the tool (Make the report in ...) -> Side by side (Browse ...), for every pair: the task chosen,
    each file in the box it came from, nothing run."""
    live = win.page("live")
    for link in crosslinks.LINKS:
        files = _live_files(link, str(tmp_path))
        (words, go), = win.report_action(link.live, files)
        assert words == crosslinks.report_words(link)
        go()
        page = win.page(link.tool)
        assert win.current_tool() == link.tool and page.mode() == link.mode, link.live
        got = page.box_texts()
        for ours, theirs in link.boxes:
            assert got[theirs] == files[ours], (link.live, ours, theirs)
        assert not page.running and not page.action_bar.result.isVisibleTo(page)
        (words, back), = win.browse_action(link.tool, link.mode, got)
        assert words == crosslinks.browse_words(link.live)
        back()
        assert win.current_tool() == "live" and live.mode() == link.live, link.live
        assert {k: live.boxes[k].text() for k in files} == files, link.live
        assert not live.running and live.result is None


def test_a_page_with_a_run_going_is_left_alone(win):
    timing = win.page("timing")
    timing.set_mode("prints")
    timing.running = True
    try:
        assert not win.open_task("timing", "timetables", {"a": "x.xlsx", "b": "y.xlsx"})
        assert timing.mode() == "prints" and timing.cmp_boxes["a"].text() == ""
        assert "A run is in progress in Timing Tools" in win.statusBar().currentMessage()
    finally:
        timing.running = False


def test_a_timing_tools_run_offers_live_view_and_a_live_view_run_offers_the_report(win, qtbot, tmp_path):
    import test_timetable as ttt
    g_path, n_path = ttt._books(str(tmp_path))
    live = win.page("live")
    live.set_mode("cwn")
    live.pax.setChecked(True)                             # (Side by side's own choices, kept)
    live.check.setChecked(False)
    win.show_tool("timing")
    timing = win.page("timing")
    timing.set_mode("timetables")
    timing.cmp_boxes["a"].set_text(g_path)
    timing.cmp_boxes["b"].set_text(n_path)
    timing.out.folder.set_text(str(tmp_path / "out"))
    os.makedirs(tmp_path / "out")
    timing.run()
    qtbot.waitUntil(lambda: not timing.running, timeout=60000)
    assert timing.outputs, timing.log.toPlainText()
    timing.cmp_boxes["a"].set_text("")                    # (changed after the run: the run's files still go)
    _button(timing, "Browse side by side").click()
    assert win.current_tool() == "live" and live.mode() == "timetables"
    assert live.boxes["a"].text() == g_path and live.boxes["b"].text() == n_path
    assert live.pax.isChecked() and not live.check.isChecked()
    assert not live.running and live.result is None       # (not run: F5 does it)
    live.check.setChecked(True)
    live.run()
    qtbot.waitUntil(lambda: not live.running and live.result is not None, timeout=60000)
    assert live.result_bar.state == "ok"
    timing.set_mode("prints")                             # (Timing Tools on another task, its boxes cleared)
    _button(live, "Make the report in Timing Tools...").click()
    assert win.current_tool() == "timing" and timing.mode() == "timetables"
    assert timing.cmp_boxes["a"].text() == g_path and timing.cmp_boxes["b"].text() == n_path
    assert not timing.running


def test_a_stock_tools_comparison_offers_live_view(win, qtbot, tmp_path):
    import test_compare as tc
    a, b = str(tmp_path / "a.xlsx"), str(tmp_path / "b.xlsx")
    tc.make(a, tc.BTN_ORIG, tc.VIC_ORIG)
    tc.make(b, *tc._upd_rows())
    stock = win.page("stock")
    win.show_tool("stock")
    stock.set_mode("compare")
    stock.orig.set_text(a)
    stock.upd.set_text(b)
    stock.out_dir.set_text(str(tmp_path))
    qtbot.waitUntil(lambda: bool(stock.available_days), timeout=20000)
    stock.run()
    qtbot.waitUntil(lambda: not stock.running and stock.status.text().startswith(("Finished", "Failed")),
                    timeout=120000)
    assert stock.status.text().startswith("Finished"), stock.log.toPlainText()
    _button(stock, "Browse side by side").click()
    live = win.page("live")
    assert win.current_tool() == "live" and live.mode() == "cwn"
    assert live.boxes["a"].text() == a and live.boxes["b"].text() == b      # the original in the original's box
    assert live.result is None
    # and back, to a berthing round: the chart, the original and the updated XMLs each in their own box
    files = {"a": str(tmp_path / "chart.xlsx"), "xa": str(tmp_path / "old.xml"), "xb": str(tmp_path / "new.xml"),
             "tb": ""}
    (_w, go), = win.report_action("berth_round", files)
    go()
    assert stock.mode() == "berth_round"
    assert [box.text() for box in stock.berth_boxes["berth_round"]] == [files[k] for k in ("a", "xa", "xb", "tb")]


def test_a_stats_pack_comparison_of_two_plans_offers_side_by_side(win, qtbot, tmp_path):
    from test_qt_statspack import _plans, _show
    f = _plans(str(tmp_path / "in"))
    stats = win.page("stats")
    win.show_tool("stats")
    os.makedirs(tmp_path / "out")
    _show(stats, qtbot, "units_compare", f, output_dir=str(tmp_path / "out"))
    stats.run()
    qtbot.waitUntil(lambda: not stats.running, timeout=120000)
    assert stats.outputs, stats.log.toPlainText()
    _button(stats, "Browse side by side").click()
    live = win.page("live")
    assert win.current_tool() == "live" and live.mode() == "units"
    assert {k: live.boxes[k].text() for k in ("xa", "ta", "xb", "tb")} == {
        "xa": f["xml_a"], "ta": f["trent_a"], "xb": f["xml_b"], "tb": f["trent_b"]}
    # one plan's unit reports: nothing to browse
    assert win.browse_action("stats", "units", stats.box_texts()) == []
