"""The owner's choices round (4.37.0) on the Stock Tools page: the Output card's folder is an override of the one in
Settings > General, a typed output name lasts one run, one shared list of other operators' files, 'Changes to
include' folded to a line, no batch pairing question, drops on a box of several files add them, en dashes in the
output text, and 'Locations: the usual set'. Synthetic data only; the window tests are skipped where PySide6 is not
installed."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cwn_compare import stock_state
from cwn_compare.options import Options
from cwn_compare.stock_specs import BERTH_MODES, HAS_OLD, OTHER_ROW

EN = "\u2013"


# ------------------------------------------------------------------------------------------------ the rules (no window)
def test_a_run_saves_to_the_page_folder_else_the_default_one():
    o = Options(output_dir="", output_root="C:/Plans")
    assert stock_state.run_options(o).output_dir == "C:/Plans" and o.output_dir == ""
    assert stock_state.run_options(Options(output_dir="D:/Own", output_root="C:/Plans")).output_dir == "D:/Own"
    assert stock_state.run_options(Options()).output_dir == ""                  # (blank: Downloads)


def test_every_box_of_other_operators_files_shows_the_one_list():
    assert set(OTHER_ROW) == {"berth_make", "berth_round", "work_berth", "add_others", "berth_dated"}
    o = Options(other_files=["C:/a.vpt", "C:/b.xml"])
    f = stock_state.fields_from(o)
    assert f.other_files == ["C:/a.vpt", "C:/b.xml"] and f.book["merge"] == "C:/a.vpt; C:/b.xml"
    assert all(f.berth_files[m][i] == "C:/a.vpt; C:/b.xml" for m, i in OTHER_ROW.items())
    f.other_files = ["C:/c.cif"]
    got = stock_state.collect(f, Options())
    assert got.other_files == ["C:/c.cif"] and got.book_merge == "C:/c.cif"           # (the engines' inputs as before)
    assert all(got.berth_files[m][i] == "C:/c.cif" for m, i in OTHER_ROW.items())
    assert len(got.berth_files["berth_make"]) == len(BERTH_MODES["berth_make"][1])
    # saved settings that name other operators' files put them in the shared list; naming none leaves it
    state = stock_state.state_of(got)
    state["book_merge"], state["mode"] = "C:/d.vpt ; C:/e.vpt", "station"
    assert stock_state.options_from_state(state, Options(other_files=["C:/x.vpt"])).other_files == ["C:/d.vpt",
                                                                                                    "C:/e.vpt"]
    state["book_merge"] = ""
    assert stock_state.options_from_state(state, Options(other_files=["C:/x.vpt"])).other_files == ["C:/x.vpt"]
    assert stock_state.others_in_state({"mode": "compare", "book_merge": "C:/d.vpt"}) is None


def test_a_task_with_choices_in_the_options_card_shows_the_card():
    """PG-1: five tasks kept their choices in an Options card that was hidden for them. Every choice a berthing
    task has, apart from its file boxes and the tick under them, is in that card."""
    import dataclasses
    for mode in ("places", "cwn_periods", "merges", "cwn_build", "work_berth"):
        assert stock_state.options_shown(mode), mode
        assert "options" in stock_state.columns(mode)[1], mode
    for mode in BERTH_MODES:
        for op in ("SNGX", "TLGN"):
            card = stock_state.berth_card(mode, op)
            has = [f.name for f in dataclasses.fields(card)
                   if f.name not in stock_state.IN_INPUT_CARD and getattr(card, f.name)]
            assert stock_state.options_shown(mode, op) == bool(has), (mode, op, has)
    for mode in ("work_check", "add_others", "stp_macro"):          # (files only: no card)
        assert not stock_state.options_shown(mode), mode


def test_the_changes_to_include_line():
    every = {k: {"cwn": True, "show_old": True, "report": True} for k in HAS_OLD}
    assert stock_state.categories_summary(every) == "All changes"
    bare = [k for k, has in HAS_OLD.items() if has][:2]
    some = {k: dict(v, show_old=k not in bare) for k, v in every.items()}
    total = len(HAS_OLD)
    assert stock_state.categories_summary(some) == f"{total} of {total} shown, 2 without previous values"
    assert stock_state.categories_summary(some, highlight_only=True) == "All changes"
    first = next(iter(HAS_OLD))
    fewer = dict(every, **{first: {"cwn": False, "show_old": True, "report": True}})
    assert stock_state.categories_summary(fewer) == f"{total - 1} of {total} shown, {total} in the report"
    off = {k: {"cwn": False, "show_old": True, "report": False} for k in HAS_OLD}
    assert stock_state.categories_summary(off).startswith("No changes")


def test_a_batch_says_its_pairs_after_the_run():
    pairs = [(f"o/{n}.xlsx", f"u/{n}.xlsx") for n in "ABCDEF"]
    note = stock_state.pairing_note(pairs, ["o/X.xlsx"], ["u/Y.xlsx"])
    assert note.startswith("Paired by file name: A.xlsx > A.xlsx; B.xlsx > B.xlsx")
    assert "and 2 other pairs." in note and note.endswith("Not paired, so not compared: X.xlsx, Y.xlsx.")
    assert stock_state.pairing_note(pairs[:1], [], []) == "Paired by file name: A.xlsx > A.xlsx."
    lines = stock_state.pairing_lines(pairs[:2], [], ["u/Y.xlsx"])
    assert lines == ["2 pairs of CWNs found by file name:", "  A.xlsx > A.xlsx", "  B.xlsx > B.xlsx",
                     "Warning: Updated CWNs not paired (left out): Y.xlsx"]


def test_locations_on_the_chart_start_as_the_usual_set():
    assert stock_state.places_text([], []) == "Locations: the usual set"


def test_the_change_report_and_change_notes_use_an_en_dash(tmp_path):
    import openpyxl
    import test_compare as tc
    from cwn_compare.engine import run
    d = str(tmp_path)
    o_p, u_p = os.path.join(d, "o.xlsx"), os.path.join(d, "u.xlsx")
    tc.make(o_p, tc.BTN_ORIG, tc.VIC_ORIG)
    tc.make(u_p, *tc._upd_rows())
    res = run(Options(original=o_p, updated=u_p, output_dir=d, output_name="dash"))
    assert openpyxl.load_workbook(res["report"])["Summary"]["A1"].value == f"Carriage Working Notice {EN} Change Report"


def test_the_berthing_and_split_headings_use_an_en_dash():
    import inspect
    from cwn_compare import datesplit
    from rstools.berthing import nextday, summary, writer
    assert writer.OTHER_PREFIX == f"Other {EN} "
    assert f"Berthing summary {EN} " in inspect.getsource(summary)
    assert f"' {EN} ' + label" in inspect.getsource(nextday)
    assert inspect.getsource(datesplit).count(f'f"{{base}} {EN} ') == 3          # (and each part's own copy)


# ------------------------------------------------------------------------------------------------ the page
def _tab(qtbot, monkeypatch, opts):
    pytest.importorskip("PySide6")
    from tpt_qt import app as qt_app, shell
    qt_app.make_app()
    w = shell.MainWindow(opts, save_settings=False)
    monkeypatch.setattr(w.host, "recent", lambda paths: True)
    monkeypatch.setattr(w.host, "notify", lambda *a, **k: True)
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    return w.page("stock")


@pytest.fixture
def tab(qtbot, monkeypatch):
    return _tab(qtbot, monkeypatch, Options(last_tool="stock"))


def test_the_output_folder_is_an_override_of_the_default(qtbot, monkeypatch, tmp_path):
    root, own = tmp_path / "Plans", tmp_path / "Mine"
    root.mkdir()
    own.mkdir()
    tab = _tab(qtbot, monkeypatch, Options(output_root=str(root)))
    assert tab.out_dir.edit.placeholderText() == "Plans" and tab.out_dir.text() == ""
    from cwn_compare import stock_jobs
    from tpt_qt import workers
    used: list = []
    monkeypatch.setattr(stock_jobs, "reorder", lambda o, q: used.append(o.output_dir))
    monkeypatch.setattr(workers, "start", lambda job, *a, **k: job())
    cwn = tmp_path / "multi.xlsx"
    cwn.write_bytes(b"x")
    tab.set_mode("reorder")
    tab.util.set_text(str(cwn))
    tab.run()
    assert used == [str(root)]                                   # blank: the folder in Settings > General
    assert tab.window_.opts.output_dir == "" and tab.window_.opts.output_root == str(root)   # (saved as blank)
    tab._finish()
    tab.out_dir.set_text(str(own))
    tab.run()
    assert used[-1] == str(own) and tab.window_.opts.output_dir == str(own)
    tab._finish()
    tab.window_.set_option("output_root", str(tmp_path))         # Settings > General changed: the hint follows
    assert tab.out_dir.edit.placeholderText() == tmp_path.name


def test_a_typed_output_name_lasts_one_run(tab, monkeypatch, tmp_path):
    monkeypatch.setattr(tab.window_, "notify_done", lambda *a, **k: None)
    monkeypatch.setattr(tab.window_, "open_outputs", lambda *a, **k: None)
    tab.set_mode("compare")
    tab.out_name.setText("My comparison")
    tab._run_task = stock_state.task_name("compare")
    tab._compare_done({"cwn": str(tmp_path / "x.xlsx"), "report": "", "changes": 1, "trains": 1})
    assert tab.out_name.text() == "" and tab.out_name.placeholderText()          # the hint shows again
    tab.out_name.setText("Kept")
    tab._failed("The CWN could not be read.")                    # nothing saved: the name stays
    assert tab.out_name.text() == "Kept"


def test_other_operators_files_are_one_list_on_every_box_and_page(tab, qtbot, tmp_path):
    a, b = str(tmp_path / "a.vpt"), str(tmp_path / "b.xml")
    tab.set_mode("berth_make")
    tab.berth_boxes["berth_make"][OTHER_ROW["berth_make"]].set_text(f"{a}; {b}")
    for mode, at in OTHER_ROW.items():
        assert stock_state.entries(tab.berth_boxes[mode][at].text()) == [a, b], mode
    assert stock_state.entries(tab.merge_box.text()) == [a, b]
    qtbot.waitUntil(lambda: tab.window_.opts.other_files == [a, b], timeout=3000)     # shared once the box is still
    tab.window_.set_option("other_files", [b])                   # another page (the track map...) changed it
    assert tab.merge_box.text() == b and tab.berth_boxes["add_others"][1].text() == b
    o = tab.collect()
    assert o.other_files == [b] and o.book_merge == b and o.berth_files["work_berth"][2] == b
    tab.window_.opts.other_files = [a]                           # changed without a signal: shown when the page shows
    tab.hide()
    tab.show()
    assert tab.merge_box.text() == a


def test_changes_to_include_is_folded_to_a_line(tab):
    tab.set_mode("compare")
    assert tab.cats_card.isVisibleTo(tab) and not tab.cats_body.isVisibleTo(tab)
    assert tab.cats_summary.text() == "All changes" and tab.cats_edit.text() == "Edit..."
    keys = [k for k, has in HAS_OLD.items() if has][:2]
    for k in keys:
        tab.cat_grid.set_value(k, "show_old", False)
    total = len(HAS_OLD)
    assert tab.cats_summary.text() == f"{total} of {total} shown, 2 without previous values"
    tab.cats_edit.click()
    assert tab.cats_body.isVisibleTo(tab) and tab.cats_edit.text() == "Done"
    tab.cats_edit.click()
    assert not tab.cats_body.isVisibleTo(tab)
    for k in HAS_OLD:                                            # every type off: the run's check opens the grid
        tab.cat_grid.set_value(k, "cwn", False)
        tab.cat_grid.set_value(k, "report", False)
    tab.say_problem("Every change type is switched off.", "categories")
    assert tab.cats_body.isVisibleTo(tab)


def test_a_batch_starts_without_asking_and_says_its_pairs_after(tab, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QMessageBox

    from tpt_qt import workers

    def ask(*a, **k):
        raise AssertionError("the batch asked a question")
    monkeypatch.setattr(QMessageBox, "question", staticmethod(ask))
    started: list = []
    monkeypatch.setattr(workers, "start", lambda job, *a, **k: started.append(job))
    monkeypatch.setattr(tab.window_, "notify_done", lambda *a, **k: None)
    monkeypatch.setattr(tab.window_, "open_outputs", lambda *a, **k: None)
    o_dir, u_dir = tmp_path / "o", tmp_path / "u"
    o_dir.mkdir()
    u_dir.mkdir()
    tab.set_mode("batch")
    tab.orig.set_text(str(o_dir))
    tab.upd.set_text(str(u_dir))
    started.clear()                                              # (the pairs listed under the folders)
    tab.run()                                                    # pairing on a helper thread
    assert len(started) == 1
    pairs = [(str(o_dir / "A.xlsx"), str(u_dir / "A.xlsx"))]
    tab._batch_paired(stock_state.run_options(tab.collect()), (pairs, [str(o_dir / "Z.xlsx")], []), "")
    assert tab.running and len(started) == 2                     # started at once, with the pairs as found
    log = tab.log.toPlainText()
    assert "A.xlsx > A.xlsx" in log and "Original CWNs not paired (left out): Z.xlsx" in log
    tab._batch_done([{"cwn": str(tmp_path / "out" / "A vs A.xlsx"), "changes": 3}])
    shown = tab.action_bar.result.accessibleDescription()
    assert "Paired by file name: A.xlsx > A.xlsx." in shown and "Not paired, so not compared: Z.xlsx." in shown
    assert tab.action_bar.result.state == "warn"                 # (a file was left out)


def test_files_dropped_on_a_box_of_several_files_are_added(tab, tmp_path):
    first, second = tmp_path / "a.xml", tmp_path / "b.xml"
    for p in (first, second):
        p.write_text("<x/>")
    tab.set_mode("berth_round")
    before = tab.berth_boxes["berth_round"][1]
    assert before.multi
    tab.take_files([str(first)], before)
    tab.take_files([str(second)], before)
    assert stock_state.entries(before.text()) == [str(first), str(second)]
    chart = tab.berth_boxes["berth_round"][0]                    # a box of one file: replaced
    book = tmp_path / "c.xlsx"
    book.write_bytes(b"x")
    tab.take_files([str(book)], chart)
    assert chart.text() == str(book)


def test_stage14_the_dated_chart_offers_other_operators_the_front_page_and_the_highlights():
    card = stock_state.berth_card("berth_dated", "SNGX")
    assert card.use_others and card.summary and card.acts and card.dated
    assert not card.marks and not card.split and not card.next_day      # (no date splits' highlights, no next-day)
    assert [kind for _label, kind in BERTH_MODES["berth_dated"][1]] == ["xml", "xlsx", "other"]


def test_boxes_that_take_several_files_are_said_not_guessed_from_their_words():
    """Several files were once guessed from a box's last word: the dated chart's 'Attune XMLs (LTP and STP, of each
    timetable)' was taken as one file, its Choose... window letting only one be picked."""
    from cwn_compare import stock_specs as S
    many = {(m, r) for m, spec in S.BERTH_MODES.items() for r in range(len(spec[1])) if S.takes_many(m, r)}
    assert ("berth_dated", 0) in many and ("berth_round", 1) in many and ("cwn_periods", 3) in many
    assert all(S.takes_many(m, r) for m, r in S.OTHER_ROW.items())
    assert not S.takes_many("berth_make", 0) and not S.takes_many("cwn_build", 0)
    for mode, rows in S.XML_ROWS.items():
        assert all(S.BERTH_MODES[mode][1][r][1] == "xml" for r in rows), mode
    assert S.xml_rows("berth_make") == (0, 1) and S.xml_rows("berth_round") == (2,)


# ------------------------------------------------------------------------------------- phase 4 (5.0.33)
def test_what_is_kept_for_next_time_leaves_the_sample_files_out():
    """UXT-7: a sample run's files would have opened in the boxes next time, in place of the planner's own."""
    from rstools import samplefill
    mine = Options(original="C:/p/a.xlsx", updated="C:/p/b.xlsx", berth_period="01/01/2027")
    mine.berth_files = {"berth_dated": ["C:/p/plan.xml"]}
    mine.other_files = ["C:/p/se.cif"]
    one = os.path.join(samplefill.folder(), "a.xlsx")
    tried = Options(original=one, updated=one, berth_period="04/01/2027", output_name="x", mode="berth_dated")
    tried.berth_files = {"berth_dated": [one], "berth_next": ["C:/p/new.xml"]}
    tried.other_files = [one]
    kept = stock_state.saved_for_next_time(tried, mine)
    assert (kept.original, kept.updated, kept.berth_period, kept.output_name) == (
        "C:/p/a.xlsx", "C:/p/b.xlsx", "01/01/2027", "")
    assert kept.berth_files["berth_dated"][0] == "C:/p/plan.xml" and kept.berth_files["berth_next"][0] == "C:/p/new.xml"
    assert kept.other_files == ["C:/p/se.cif"]


def test_clear_remembered_empties_every_typed_box():
    """PG-10: the nights, dates on cover, period names and the trains list's places were left filled."""
    from rstools import remembered
    o = Options(berth_dates="x", berth_period="y")
    o.places = {**stock_state.PLACES, "places": "Alpha", "d1": "01/01/2027"}
    o.cwn_tools = {**stock_state.CWN_TOOLS, "names": "May"}
    remembered.clear_options(o)
    assert (o.berth_dates, o.berth_period, o.places["places"], o.places["d1"], o.cwn_tools["names"]) == ("",) * 5


def test_a_file_of_another_kind_and_a_folder_are_said_before_the_run(tmp_path):
    """UXS-4 and UXS-16: an Excel file in an XML box gave the parser's words; a folder "could not be found"."""
    from cwn_compare import stock_checks
    book = tmp_path / "plan.xlsx"
    book.write_bytes(b"x")
    for path, words in ((book, "It takes an Attune XML (.xml)."), (tmp_path, "This is a folder, not a file:")):
        assert words in stock_checks.berthing(Options(mode="date_check"), [str(path), ""]), path


def test_an_xml_that_is_another_file_inside_is_said_in_plain_words(tmp_path):
    from rstools import safexml
    for data, words in ((b"PK\x03\x04abcd", "is an Excel, Word or zip file, not an XML"), (b"1A01,x", "is not an XML")):
        p = tmp_path / "plan.xml"
        p.write_bytes(data)
        with pytest.raises(safexml.UnsafeXMLError, match=words):
            safexml.check_file(str(p))


def test_a_folder_that_cannot_be_made_says_why_in_plain_words(tmp_path):
    from rstools import fsutil
    held = tmp_path / "held"
    held.write_bytes(b"x")
    said = fsutil.make_output_folder(str(held / "sub"))
    assert "Choose another folder" in said and "WinError" not in said and "Errno" not in said
    assert "is a file, not a folder" in fsutil.check_output_folder(str(held))[1]


def _drop(tab, *files):
    tab.take_files([str(f) for f in files], None)


def test_drops_on_the_compare_page_go_where_expected_and_say_so(tab, tmp_path):
    """UXS-15: one CWN went to Updated; a folder dropped with a file lost the file, and an XML changed the task,
    both without a word."""
    cwn, xml, folder = tmp_path / "a.xlsx", tmp_path / "p.xml", tmp_path / "cwns"
    cwn.write_bytes(b"x")
    xml.write_text("<a/>")
    folder.mkdir()
    bar = tab.window_.statusBar()
    tab.set_mode("compare")
    _drop(tab, cwn)
    assert tab.orig.text() == str(cwn) and not tab.upd.text()
    _drop(tab, xml)
    assert tab.mode() == "station" and "opens the station working book" in bar.currentMessage()
    tab.set_mode("compare")
    _drop(tab, folder, cwn)
    assert bar.currentMessage(), "the file left out is said"


def test_a_drop_during_a_run_is_said_for_a_while_only(tab, monkeypatch):
    """PG-8: the message stayed in the status bar until something else was said."""
    said: list = []
    monkeypatch.setattr(tab.window_.statusBar(), "showMessage", lambda *a: said.append(a))
    tab.running = True
    try:
        _drop(tab, "C:/p/a.xlsx")
        for key in ("stats", "timing"):
            page = tab.window_.page(key)
            page.running = True
            page.take_files(["C:/p/a.xml"])
            page.running = False
    finally:
        tab.running = False
    assert said == [("Files can be dropped once the run has finished.", 10000)] * 3


def test_files_dropped_from_a_network_drive_are_looked_at_off_the_window(tab, qtbot, monkeypatch, tmp_path):
    """PG-9: a slow share held the whole window while each file was opened."""
    import threading

    from cwn_compare import stock_drop
    from tpt_qt.stock import tab as page
    cwn = tmp_path / "a.xlsx"
    cwn.write_bytes(b"x")
    real, where = stock_drop.sort_drop, []

    def sort(*a, **k):
        where.append(threading.current_thread() is threading.main_thread())
        return real(*a, **k)
    monkeypatch.setattr(stock_drop, "sort_drop", sort)
    monkeypatch.setattr(page, "remote", lambda path: True)
    tab.set_mode("compare")
    _drop(tab, cwn)
    qtbot.waitUntil(lambda: tab.orig.text() == str(cwn), timeout=5000)
    assert where == [False]


def test_the_page_keeps_its_choices_on_close_and_brings_them_back(tab, qtbot, monkeypatch, tmp_path):
    """PG-5: Stock Tools kept its choices only when a run started. A file gone since opens the page without error."""
    tab.set_mode("berth_blank")
    tab.cover_dates.setText("17/05/2027 to 11/12/2027")
    tab.set_mode("date_check")
    tab.berth_boxes["date_check"][0].set_text(str(tmp_path / "gone.xml"))
    tab.period.setText("04/06/2027 to 17/06/2027")
    tab.close_page()
    again = _tab(qtbot, monkeypatch, tab.window_.opts)
    assert again.mode() == "date_check" and again.berth_boxes["date_check"][0].text().endswith("gone.xml")
    assert again.period.text() == "04/06/2027 to 17/06/2027"
    assert again.cover_dates.text() == "17/05/2027 to 11/12/2027"
    assert not again.action_bar.result.isVisible()
    again.clear_inputs()                                                                    # (PG-10)
    left = [w.text() for w in (again.cover_dates, again.period, again.period_names, *again.pl_texts.values())]
    assert not any(left) and not again.berth_boxes["date_check"][0].text()


def test_saved_settings_bring_back_dates_on_cover(tab):
    """PG-6."""
    tab.set_mode("berth_blank")
    tab.cover_dates.setText("17/05/2027 to 11/12/2027")
    state = tab.get_state()
    tab.cover_dates.setText("")
    tab.set_state(state)
    assert tab.cover_dates.text() == "17/05/2027 to 11/12/2027"


def test_the_next_day_numbers_show_no_tick_that_changes_nothing(tab):
    """UXS-5 and UXS-10."""
    tab.set_mode("berth_next")
    assert not tab.counts.isVisibleTo(tab)
    tab.set_mode("date_check")
    from PySide6.QtWidgets import QLabel
    shown = [x.text() for x in tab.findChildren(QLabel) if x.isVisibleTo(tab)]
    assert "Operators" in shown and "Add tabs" in shown
