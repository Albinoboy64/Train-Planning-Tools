"""The owner's choices round (4.37.0), the Stats Pack: the unit and capacity reports of two plans as tasks of their own
(saved settings with the old tick open them), the Output card's folder as an override of Settings > General's, a
typed name lasting one run, the missing-days box turned into a note after the run, drops on the multi-file boxes,
the wash tick's words, and the en dash in the files' titles (older packs still compared).
Synthetic data only; the window tests are skipped where PySide6 is not installed."""
import os
import sys
import zipfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rstools.statspack import choices


# ------------------------------------------------------------------------------------------------ the rules
def test_the_two_compare_tasks_are_named_as_side_by_side_names_them():
    from rstools.sidebyside import adapters
    names = {k: v for _g, tasks in adapters.MODE_GROUPS for k, v in tasks}
    assert choices.MODES["units_compare"] == ("Compare the unit reports of two plans", "Compare unit reports")
    assert choices.MODES["seats_compare"] == ("Compare the capacity reports of two plans", "Compare capacity reports")
    assert names["units"] == choices.MODES["units_compare"][0]          # (the same words as Side by side's)
    assert names["capacity"] == choices.MODES["seats_compare"][0]
    reports = dict(choices.TASK_GROUPS)["Reports"]
    assert [m for m, _n in reports] == ["units", "seats", "units_compare", "seats_compare"]
    assert "merges" not in choices.MODES                    # (Stock Tools' since 5.0.8)
    for mode, report in choices.REPORT_OF.items():
        look = choices.layout(mode)
        assert [k for k, _l in look.boxes] == ["xml_a", "trent_a", "xml_b", "trent_b"]
        assert look.units == (report == "units") and look.seats == (report == "seats") and look.options
        assert choices.extras_for(mode) == choices.extras_for(report)
        assert choices.FINISHED[mode].endswith("comparison")
    assert not hasattr(choices, "TWO_PLANS")             # (the tick is gone)


def test_saved_settings_with_the_old_tick_open_the_compare_task():
    for report in ("units", "seats"):
        st = choices.normalise({"mode": report, "two_plans": True})
        assert st["mode"] == f"{report}_compare" and "two_plans" not in st
        assert choices.normalise({"mode": report, "two_plans": False})["mode"] == report
        assert choices.normalise({"mode": report})["mode"] == report
    assert choices.normalise({"mode": "create", "two_plans": True})["mode"] == "create"   # (other tasks: no tick)
    saved = choices.saved_state(choices.normalise({"mode": "units_compare"}))
    assert saved["mode"] == "units_compare" and "two_plans" not in saved
    assert "two_plans" not in choices.settings_of(choices.defaults(), {})
    old = {"mode": "units", "two_plans": True, "files": {"xml_a": "a.xml", "trent_a": "a.docx", "xml_b": "b.xml",
                                                          "trent_b": "b.docx", "pack_a": "p.xlsx"}}
    assert choices.files_in_state(old) == ["a.xml", "a.docx", "b.xml", "b.docx"]     # (Saved settings' file list)


def test_a_compare_task_runs_the_report_of_two_plans():
    st = dict(choices.defaults(), mode="seats_compare")
    _files, _opts, extra = choices.run_args(st, None)
    assert extra["two_plans"] is True
    assert choices.run_args(dict(st, mode="seats"), None)[2]["two_plans"] is False
    assert choices.check(st, None, "before") == "Choose the original Attune XML."
    units = dict(st, mode="units_compare", files={k: "" for k in choices.BOXES})
    assert choices.check(units, None, "before") == "Choose the original Attune XML."   # (both XMLs needed, as before)
    assert choices.name_hint("units_compare", [], {}, [], {}, {}) == choices.NAME_EXAMPLES["units_compare"]
    assert choices.name_hint("seats_compare", [], {}, [], {}, {}) == choices.NAME_EXAMPLES["seats_compare"]


def test_two_xmls_dropped_on_a_report_open_its_compare_task():
    empty = {k: "" for k in choices.BOXES}
    for report in ("units", "seats"):
        for mode in (report, f"{report}_compare"):
            plan = choices.drop_plan(["one.xml", "two.xml"], mode, empty)
            assert plan.mode == f"{report}_compare" and plan.files == {"xml_a": "one.xml", "xml_b": "two.xml"}
    assert choices.drop_plan(["one.xml", "two.xml"], "create", empty).mode == "plans"


def test_trent_boxes_take_the_prints_dropped_in_place_of_their_set_and_other_boxes_add():
    held = dict({k: "" for k in choices.BOXES}, trent_a="old SX.docx ; old SO.docx", loadings="P07.xlsx",
                consists="a.log.gz")
    trent = choices.drop_plan(["new SX.docx", "new SO.docx"], "create", held, key="trent_a")
    assert trent.files == {"trent_a": "new SX.docx ; new SO.docx"}
    loads = choices.drop_plan(["P08.xlsx", "P07.xlsx"], "seats", held, key="loadings")
    assert loads.files == {"loadings": "P07.xlsx; P08.xlsx"}                       # (added, none twice)
    days = choices.drop_plan(["b.log.gz"], "units_compare", held, key="consists")
    assert days.files == {"consists": "a.log.gz; b.log.gz"} and days.mode == "units_compare"
    assert choices.drop_plan(["b.log.gz"], "seats", {}, key="consists").files == {"consists": "b.log.gz"}


def test_files_left_in_boxes_the_task_does_not_show_do_not_stop_it(tmp_path):
    """5.0.36: the same files left in the updated boxes by Compare two plans refused every task for one plan, two
    packs alike refused Compare two plans, and a TRENT print of its own hid that a comparison's two XMLs were one."""
    paths = {}
    for name in ("one.xml", "two.xml", "one.docx", "two.docx", "pack.xlsx"):
        paths[name] = str(tmp_path / name)
        (tmp_path / name).write_text("x")

    def state(mode, **boxes):
        st = choices.defaults()
        return {**st, "mode": mode, "files": {**st["files"], **{k: paths[n] for k, n in boxes.items()}}}
    same = dict(xml_a="one.xml", trent_a="one.docx", xml_b="one.xml", trent_b="one.docx")
    for mode in ("create", "mileage", "units", "seats", "summary"):
        assert choices.check(state(mode, **same), None, "before") == "", mode
        files, _opts, _extra = choices.run_args(state(mode, **same), None)
        assert files["xml_a"] == paths["one.xml"] and not files["xml_b"] and not files["trent_b"], mode
    plans = dict(same, xml_b="two.xml", trent_b="two.docx")
    packs = dict(plans, pack_a="pack.xlsx", pack_b="pack.xlsx")
    for mode in ("plans", "units_compare", "seats_compare", "summaries"):
        assert choices.check(state(mode, **packs), None, "before") == "", mode
        files, _opts, _extra = choices.run_args(state(mode, **packs), None)
        assert files["xml_b"] == paths["two.xml"] and not files["pack_a"], mode
    said = "The original and updated files are the same, so there is nothing to compare."
    assert choices.check(state("plans", **same), None, "before") == said
    assert choices.check(state("summaries", **dict(same, trent_b="two.docx")), None, "before") == said


def test_the_missing_days_text_reads_as_a_note():
    text = choices.missing_days_text(["Not in the TRENT print: Wed."])
    assert text.startswith("Some ticked days are not in the files") and "\n\n" not in text
    assert "left out" in text


def test_the_engine_runs_the_compare_tasks_as_the_report_of_two_plans(monkeypatch):
    from rstools.statspack import engine
    seen = []

    def load(inputs, log, xml_optional=False):
        seen.append(inputs)
        if len(seen) == 2:                               # (both plans read: no need to go on)
            raise engine.StatsPackError("stop here")
        return object()
    monkeypatch.setattr(engine, "load_plan", load)
    files = {"xml_a": "a.xml", "trent_a": "a.docx", "xml_b": "b.xml", "trent_b": "b.docx"}
    with pytest.raises(engine.StatsPackError, match="stop here"):
        engine.run_task("units_compare", files, engine.PackOptions(days=[0], operators=set(), fleets=None),
                        {"which": ["washes"]})
    assert [i.xml for i in seen] == ["a.xml", "b.xml"]


# ------------------------------------------------------------------------------------------------ output words
def _plan(d):
    import test_statspack as ts
    return ts.setup_plan(d), ts.opts


def test_stats_pack_titles_use_an_en_dash_and_older_packs_still_compare(tmp_path):
    """Owner's choice 14: ' - ' as a dash in sheet titles and notes is an en dash. The comparison finds a pack's
    tabs by their names (no dash in any), so a pack made before 4.37 (hyphens in its titles) compares the same."""
    import openpyxl

    from rstools.statspack.compare import compare_pack_files, read_pack
    from rstools.statspack.engine import build_pack, write_pack
    d = str(tmp_path)
    plan, opts = _plan(d)
    new = write_pack(build_pack(plan, opts(d, [0, 1]), "t")[0], opts(d, [0, 1], output_name="new"), plan, "t")[0]
    titles = [ws.cell(1, 1).value for ws in openpyxl.load_workbook(new).worksheets]
    assert "Fleet – total (MO+TO)" in titles and "Fleet – Monday" in titles
    assert not any(" - " in str(t) for t in titles)
    old = str(tmp_path / "old.xlsx")                     # the same pack as an older version wrote it
    with zipfile.ZipFile(new) as zin, zipfile.ZipFile(old, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item)
            if item.filename.endswith(".xml"):
                data = data.replace(" – ".encode(), b" - ")
            zout.writestr(item, data)
    assert any(" - " in str(ws.cell(1, 1).value) for ws in openpyxl.load_workbook(old).worksheets)
    assert [n for n, _t in read_pack(old)] == [n for n, _t in read_pack(new)]
    out = str(tmp_path / "compared.xlsx")
    assert compare_pack_files(old, new, out) == 0
    diffs = openpyxl.load_workbook(out)["Summary"]
    labels = [r[0] for r in diffs.iter_rows(values_only=True)]
    assert "Train miles – loaded" in labels and "Unit miles – total" in labels


def test_unit_report_titles_use_an_en_dash(tmp_path):
    import openpyxl

    from rstools.statspack.engine import unit_reports
    d = str(tmp_path)
    plan, opts = _plan(d)
    path = unit_reports(plan, opts(d, [0, 1]), ["depots", "captive"], True)[0][0]
    titles = [ws.cell(1, 1).value for ws in openpyxl.load_workbook(path).worksheets]
    assert "Depot returns and swaps – summary" in titles
    assert any(str(t).startswith("Captive units – ") for t in titles)
    assert not any(" - " in str(t) for t in titles)


# ------------------------------------------------------------------------------------------------ the page
@pytest.fixture
def page(main_window, monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QMessageBox

    boxes: list = []

    def say(*a, **k):
        boxes.append(a[2] if len(a) > 2 else "")
        return QMessageBox.StandardButton.Ok
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(say))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    w = main_window(recent=True, notify=True, outputs=True, size=(1300, 900))
    w.show_tool("stats")
    t = w.page("stats")
    t.boxes_said = boxes
    return t


def _plans(d):
    import test_statspack as ts
    os.makedirs(d, exist_ok=True)
    out = {}
    for side, extra in (("a", 0.0), ("b", 12.0)):
        ts.write_xml(os.path.join(d, f"{side}.xml"))
        ts.write_docx(os.path.join(d, f"{side}.docx"), ts.plan_lines(extra_miles=extra))
        out[f"xml_{side}"], out[f"trent_{side}"] = os.path.join(d, f"{side}.xml"), os.path.join(d, f"{side}.docx")
    return out


def _show(tab, qtbot, mode, files, **more):
    st = choices.normalise(dict({"mode": mode, "files": dict({k: "" for k in choices.BOXES}, **files)}, **more),
                           tab._state())
    tab._apply(st)
    tab._mode_changed()
    qtbot.waitUntil(lambda: not tab._reading and tab.print_days is not None and bool(tab._prints), timeout=30000)


def test_the_page_shows_the_compare_tasks_and_no_tick(page):
    assert not hasattr(page, "two_plans")
    page.set_mode("units_compare")
    assert page.run_bar.run.text() == "Compare unit reports" and page.units_box.isVisibleTo(page)
    assert {k for k, b in page.boxes.items() if b.isVisibleTo(page)} == {"xml_a", "trent_a", "xml_b", "trent_b"}
    assert page.in_form.label("xml_a").text() == "Original Attune XML:"
    page.set_mode("seats_compare")
    assert page.seats_box.isVisibleTo(page) and page.loadings.isVisibleTo(page)
    page.set_state({"mode": "units", "two_plans": True})  # a saved setting with the old tick
    assert page.mode() == "units_compare" and page.get_state()["mode"] == "units_compare"
    assert page.wash_carry.text() == "Carry wash gaps over into the next week"


def test_a_blank_folder_saves_to_settings_general_and_a_typed_name_lasts_one_run(page, qtbot, tmp_path):
    from tpt_qt.widgets import default_folder_name
    root = tmp_path / "Team outputs"
    root.mkdir()
    page.window_.set_option("output_root", str(root))
    assert page.out.folder.edit.placeholderText() == default_folder_name(str(root)) == "Team outputs"
    f = _plans(str(tmp_path / "in"))
    _show(page, qtbot, "create", {"xml_a": f["xml_a"], "trent_a": f["trent_a"]}, output_dir="",
          output_name="Mine", days=[0, 1])
    page.run()
    qtbot.waitUntil(lambda: not page.running, timeout=120000)
    assert page.outputs and os.path.dirname(page.outputs[0]) == str(root), page.log.toPlainText()
    assert os.path.basename(page.outputs[0]) == "Mine.xlsx"
    assert page.out.name.text() == "" and page.out.name.placeholderText() != "Mine"     # the hint shows again
    assert page.out.folder.text() == "" and page.open_button.usable()
    own = tmp_path / "own"
    own.mkdir()
    page.out.folder.set_text(str(own))                   # the page's own folder wins
    page.run()
    qtbot.waitUntil(lambda: not page.running, timeout=120000)
    assert os.path.dirname(page.outputs[0]) == str(own)


def test_missing_days_are_a_note_after_the_run_not_a_box(page, qtbot, tmp_path):
    """Owner's choice 10: the run goes on (as it always did: the box only told), and the days are said in the
    result bar after it."""
    out = tmp_path / "out"
    out.mkdir()
    f = _plans(str(tmp_path / "in"))
    _show(page, qtbot, "create", {"xml_a": f["xml_a"], "trent_a": f["trent_a"]}, output_dir=str(out),
          days=[0, 1, 2])                                # (the synthetic print has Monday and Tuesday)
    page.window_.activateWindow()
    page.run()
    qtbot.waitUntil(lambda: not page.running, timeout=120000)
    assert page.outputs and not page.boxes_said
    bar = page.action_bar.result
    assert bar.state == "warn" and "Some ticked days are not in the files" in bar.accessibleDescription()
    said = "Not in the TRENT print or the XML: Wed."
    assert said in bar.accessibleDescription() and f"Missing days: {said}" in page.log.toPlainText()
    _show(page, qtbot, "create", {"xml_a": f["xml_a"], "trent_a": f["trent_a"]}, days=[0, 1])
    page.run()                                           # the next run starts afresh
    qtbot.waitUntil(lambda: not page.running, timeout=120000)
    assert "Some ticked days" not in page.action_bar.result.accessibleDescription()


def test_drops_on_the_multi_file_boxes(page, tmp_path):
    days = []
    for d in ("03", "04"):
        p = tmp_path / f"passenger-consist-202612{d}.log.gz"
        p.write_bytes(b"x")
        days.append(str(p))
    page.set_mode("seats")
    page.consists.set_text(days[0])
    page.take_files([days[1]], "consists")
    assert choices.split_paths(page.consists.text()) == days                    # added
    prints = []
    for n in ("SX", "SO", "SU"):
        p = tmp_path / f"{n}.docx"
        p.write_bytes(b"x")
        prints.append(str(p))
    page.set_mode("create")
    page.boxes["trent_a"].set_text(prints[0])
    page.take_files(prints[1:], "trent_a")
    assert choices.split_paths(page.boxes["trent_a"].text()) == prints[1:]     # replaced


def test_the_window_refuses_what_the_command_line_refuses():
    """Stage 12 (a parked gap): a negative mileage increase to flag (--flag-miles) and a time window whose two
    times are the same (--between) are refused in the window too."""
    state = choices.defaults()
    state.update(mode="plans", flag_on=True, flag_miles="-5")
    assert choices.check(state, None, "after").startswith("The mileage increase to flag must be 0 or more")
    state["flag_miles"] = "0"
    assert choices.check(state, None, "after") == ""
    state = choices.defaults()
    seats = dict(state["seats"], kind="Station to station", journey=["Brighton", "Hove"], window=True)
    state.update(mode="seats", seats=dict(seats, **{"from": "07:00", "to": "07:00"}))
    assert choices.check(state, None, "after") == "The time window's two times are the same, so no train can be in it."
    state["seats"] = dict(seats, **{"from": "07:00", "to": "10:00"})
    assert choices.check(state, None, "after") == ""


# ------------------------------------------------------------------------------------- phase 4 (5.0.33)
@pytest.mark.parametrize("typed", ["January 2027", "Jan 2027", "Jan 27", "January 27", "01/2027"])
def test_a_month_can_be_typed_the_ways_planners_write_it(typed):
    from rstools.statspack.period import parse_month
    assert parse_month(typed) == parse_month("January 2027")


def test_a_mistyped_month_group_or_station_is_caught_before_the_run(tmp_path):
    """UXT-11: each failed in red after the run had started."""
    from rstools.statspack.seats import Stations
    files = {**{k: "" for k in choices.BOXES}, **_plans(tmp_path)}
    places = [Stations({"ALPHA": "Alpha"})]

    def asked(mode, **more):
        st = choices.normalise({"mode": mode, "files": files, **more}, None)
        return choices.check(st, None, "after", places), choices.problem_box(st, "after", places)
    seat = choices.seat_state(choices.defaults())
    said, box = asked("seats", seats={**seat, "kind": "Station to station", "journey": ["Alpha", "Alhpa"]})
    assert said == "'Alhpa' is not a station in the XML. Choose one from the list." and box == "journey_1"
    groups = {**seat["groups"], "Corridor": "Nowhere"}
    said, box = asked("seats", seats={**seat, "kind": "Corridor", "groups": groups})
    assert "Nowhere" in said and box == "Corridor"


def test_a_sample_run_adds_no_stabling_locations_and_no_recent_files():
    from rstools import recent_types, samplefill
    one = os.path.join(samplefill.folder(), "sp.xml")
    assert samplefill.is_sample(one) and samplefill.any_sample(["C:/p/a.xml; " + one])
    assert not samplefill.is_sample("C:/p/sp.xml") and not samplefill.is_sample("")
    from rstools.statspack import stabling
    before = stabling.keys()
    assert stabling.learn([("ZZZZ", "Nowhere Sidings", "SNGX")], lambda p: False, one) == []
    assert stabling.keys() == before
    recent: dict = {}
    recent_types.add(recent, "xml", [one])
    assert recent == {}
    recent_types.add(recent, "xml", [one, "C:/p/a.xml"])
    assert [os.path.basename(p) for p in recent["type:xml"]] == ["a.xml"]
