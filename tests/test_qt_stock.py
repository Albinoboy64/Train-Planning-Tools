"""The Qt window's Stock Tools tab (tpt_qt 0.3): what each task shows, its checks, drops, saved settings, and output
parity: every task run through the Qt tab (with the next-day and date-split choices of the tasks that take them)
gives the same files, cell for cell (date stamps and the folder aside), as the same task run straight through
cwn_compare.stock_jobs with the Options stock_state makes.
Synthetic data only; skipped where PySide6 is not installed."""
import os
import shutil
import sys

import pytest

pytest.importorskip("PySide6")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cwn_compare import stock_jobs, stock_state
from cwn_compare.options import Options
from cwn_compare.stock_specs import BERTH_MODES, OTHER_ROW, STOCK_TASKS
from shared_fixtures import result_text


def test_every_task_shows_its_own_cards_and_run_button(tab):
    for mode, _label in STOCK_TASKS:
        tab.set_mode(mode)
        look = stock_state.layout(mode)
        assert tab.run_bar.run.text() == look.run_text, mode
        assert tab.cmp_card.isVisibleTo(tab) == ("compare" in look.cards), mode
        assert tab.berth_card.isVisibleTo(tab) == ("berth" in look.cards), mode
        assert tab.book_box.isVisibleTo(tab) == ("book" in look.cards), mode
        assert tab.cats_card.isVisibleTo(tab) == ("categories" in look.cards), mode
        assert tab.out_card.title() == look.out_card
        if mode in BERTH_MODES:
            shown = [i for i, box in enumerate(tab.berth_boxes[mode]) if box.isVisibleTo(tab)]
            assert tuple(shown) == stock_state.berth_card(mode, tab.operator.value() or "SNGX").rows, mode


def test_the_layout_box_goes_for_a_tlgn_chart(tab):
    tab.set_mode("berth_make")
    tab.operator.buttons["TLGN"].click()
    assert not tab.berth_boxes["berth_make"][2].isVisibleTo(tab)
    assert tab.places_lbl.text() == "Locations: the usual set"
    tab.operator.buttons["SNGX"].click()
    assert tab.berth_boxes["berth_make"][2].isVisibleTo(tab)


def test_the_checks_before_a_run_say_what_is_missing(tab, tmp_path):
    tab.set_mode("compare")
    tab.run()
    assert result_text(tab) == "Choose the original and the updated CWN." and not tab.running
    assert tab.window().focusWidget() is tab.orig.edit and not tab.said      # (hasFocus needs the window active)
    tab.set_mode("reorder")
    tab.run()
    assert result_text(tab) == "Choose the CWN first."
    tab.set_mode("berth_round")
    tab.run()
    assert result_text(tab) == "Choose the berthing chart."


def test_the_name_hint_follows_the_boxes(tab):
    tab.set_mode("batch")
    assert tab.out_name.placeholderText().startswith("[today's date]")
    tab.set_mode("station")
    tab.book["station"].setText("Alpha")
    assert tab.out_name.placeholderText().endswith("Station Working Book \u2013 Alpha")


def test_two_dropped_cwns_go_in_date_order_and_an_xml_makes_a_station_book(tab, tmp_path):
    import test_compare as tc
    a, b = str(tmp_path / "a.xlsx"), str(tmp_path / "b.xlsx")
    tc.make(a, tc.BTN_ORIG, tc.VIC_ORIG)
    tc.make(b, *tc._upd_rows())
    os.utime(a, (2_000_000, 2_000_000))
    os.utime(b, (1_000_000, 1_000_000))
    tab.take_files([a, b], None)
    assert (tab.orig.text(), tab.upd.text()) == (b, a)
    x = tmp_path / "plan.xml"
    x.write_text("<x/>")
    tab.take_files([str(x)], None)
    assert tab.mode() == "station" and tab.util.text() == str(x)


def test_saved_state_round_trip(tab, tmp_path):
    tab.set_mode("reorder")
    tab.util.set_text(str(tmp_path / "m.xlsx"))
    tab.by_time.setChecked(True)
    state = tab.get_state()
    assert state["mode"] == "reorder" and state["variant_order"] == "time"
    assert tab.files_in_state(state) == [str(tmp_path / "m.xlsx")]
    tab.set_mode("compare")
    tab.set_state(state)
    assert tab.mode() == "reorder" and tab.util.text() == str(tmp_path / "m.xlsx") and tab.by_time.isChecked()


# ------------------------------------------------------------------------------------------------- output parity
def _inputs(d: str) -> dict:
    """Every task's synthetic inputs, made in folder d."""
    import openpyxl
    import others_fixture
    import test_berthing as tb
    import test_compare as tc
    import test_stationbook as tsb
    import workings_fixture
    os.makedirs(d, exist_ok=True)
    f = {k: os.path.join(d, v) for k, v in (("a", "a.xlsx"), ("b", "b.xlsx"), ("multi", "multi.xlsx"),
                                             ("swb", "swb.xml"), ("berth", "berth.xml"), ("chart", "chart.xlsx"),
                                             ("chart2", "chart2.xlsx"), ("cif", "se.cif"))}
    tc.make(f["a"], tc.BTN_ORIG, tc.VIC_ORIG)
    tc.make(f["b"], *tc._upd_rows())
    tc.make_multi_day(f["multi"])
    tsb.write_xml(f["swb"])
    trains, diagrams = tb.base_plan()
    with open(f["berth"], "w") as fh:
        fh.write(tb.xml(trains, diagrams))
    f["berth_new"] = os.path.join(d, "berth_new.xml")      # (the updated timetable: the same plan in its own file)
    shutil.copy(f["berth"], f["berth_new"])
    tb.make_chart(f["chart"])
    tb.make_chart(f["chart2"])
    wb = openpyxl.load_workbook(f["chart2"])
    wb["Brighton"]["D2"] = "4 387 0510"
    wb.save(f["chart2"])
    workings_fixture.make_smoke(d)
    f["wk"] = os.path.join(d, "wk_a.xlsx")
    import test_nextday
    test_nextday.make_smoke(d)                      # an XML with a date split and a CWN made from it
    f["split"], f["split_cwn"] = os.path.join(d, "split.xml"), os.path.join(d, "split_cwn.xlsx")
    others_fixture.southeastern_cif(f["cif"])
    from cwn_compare.engine import run as compare_run
    prev = os.path.join(d, "prev")
    os.makedirs(prev, exist_ok=True)
    f["prev"] = compare_run(Options(original=f["a"], updated=f["b"], output_dir=prev, output_name="round1"))["cwn"]
    for side in ("bo", "bu"):
        os.makedirs(os.path.join(d, side), exist_ok=True)
    for n in ("BTN", "VIC"):
        tc.make(os.path.join(d, "bo", f"{n} Proof 1.xlsx"), tc.BTN_ORIG, tc.VIC_ORIG)
        tc.make(os.path.join(d, "bu", f"{n} Proof 2.xlsx"), *tc._upd_rows())
    return f


def _tasks(f: dict, d: str):
    """(mode, the boxes to fill as {box: text}, the Options stock_state makes from them). Every task is here, and
    the next-day choice (Attune's notes or the berths) and Split tabs by date of the tasks that take them."""
    by_berths = dict(berth_next="berths", berth_split=True)
    berth = [("berth_make", [f["berth"], "", "", ""], {}), ("berth_blank", ["", ""], {}),
             ("berth_round", [f["chart"], f["berth"], f["berth_new"], ""], {}),
             ("berth_compare", [f["chart"], f["chart2"]], {}),
             ("work_berth", [f["wk"], "", ""], {}), ("work_check", [f["wk"]], {}),
             ("add_others", [f["wk"], f["cif"]], {}),
             ("berth_next", [f["berth"], ""], {}),
             ("berth_next", [f["split"], ""], by_berths),
             ("berth_make", [f["split"], "", "", ""], by_berths),
             ("berth_make", [f["berth"], "", "", ""], dict(berth_box_rows="shown", berth_mark_acts=True,
                                                           berth_depots_done=True)),
             ("cwn_periods", [f["split_cwn"], "", f["split"], "", ""], dict(cwn_tools={"layout": "own"})),
             ("cwn_build", [f["split"], "", f["split_cwn"]], {}),
             ("cwn_check", [f["split_cwn"], f["split"], ""], {}),
             ("cwn_periods", [f["a"], f["b"], "", "", ""], {}),
             ("merges", [f["berth"], "", ""], {}),
             ("places", [f["berth"], ""], dict(places={"places": "Brighton", "d1": "14/12/2026", "d2": "15/12/2026"})),
             ("cwn_periods", [f["split_cwn"], "", f["split"], "", ""], {}),
             ("date_check", [f["split"], ""], {}),
             ("berth_dated", [f["berth"], "", ""], dict(berth_period="01/01/2027 to 14/01/2027",
                                                    berth_period_sheets="both", berth_box_rows="capacity"))]
    out = [("compare", {"orig": f["a"], "upd": f["b"]}, dict(original=f["a"], updated=f["b"])),
           ("batch", {"orig": os.path.join(d, "bo"), "upd": os.path.join(d, "bu")},
            dict(original=os.path.join(d, "bo"), updated=os.path.join(d, "bu"))),
           ("cumulative", {"orig": f["prev"], "upd": f["b"]},
            dict(original=f["prev"], updated=f["b"], colour=_next_colour())),
           ("reorder", {"util": f["multi"]}, dict(original=f["multi"])),
           ("station", {"util": f["swb"], "station": "Alpha"}, dict(original=f["swb"], book_station="Alpha"))]
    empty = {m: [""] * len(spec[1]) for m, spec in BERTH_MODES.items()}
    for mode, files, choices in berth:
        fill = {"berth": files, "next": choices.get("berth_next", "attune"), "places": choices.get("places", {}),
                "split": choices.get("berth_split", False), "period": choices.get("berth_period", ""),
                "period_sheets": choices.get("berth_period_sheets", "whole"),
                "cwn_tools": choices.get("cwn_tools", {"layout": "merged"}),
                "box_rows": choices.get("berth_box_rows", "full"),
                "ticks": {"mark_acts": choices.get("berth_mark_acts", False),
                          "depots_done": choices.get("berth_depots_done", False)}}
        shared = [files[OTHER_ROW[mode]]] if mode in OTHER_ROW and files[OTHER_ROW[mode]] else []
        out.append((mode, fill, dict(berth_files={**empty, mode: list(files)}, other_files=shared, **choices)))
    assert {m for m, _f, _o in out} == {m for m, _label in STOCK_TASKS} - {"stp_macro"}  # (every task of the tab:
    # the STP macro workbook is made by Excel, tested in tests/test_stpmacro.py)
    return out


def _next_colour() -> str:
    """A new round is highlighted in the first of the app's colours the earlier rounds have not used (yellow, the
    first round's here), as both windows pick it once the earlier comparison is read."""
    from cwn_compare.options import PRESET_COLOURS
    return next(v for v in PRESET_COLOURS.values() if v != "FFFF00")


def _direct(o: Options, mode: str) -> None:
    """The task run straight through stock_jobs, (a plain queue; batch pairs as found)."""
    from cwn_compare import stock_checks
    from rstools.cancel import StopQueue
    q = StopQueue()
    if mode == "compare" or mode == "cumulative":
        stock_jobs.compare(o, q)
    elif mode == "reorder":
        stock_jobs.reorder(o, q)
    elif mode == "station":
        _p, entries = stock_checks.station_book(o)
        stock_jobs.station_books(o, entries, [], None, q)
    elif mode == "batch":
        from cwn_compare.batch import pair_files
        pairs, _l, _r = pair_files(o.original, o.updated)
        stock_jobs.batch(pairs, o, q)
    else:
        stock_jobs.berthing(mode, stock_checks.berthing_files(o, o.berth_files[mode]), o, q)
    while not q.empty():
        item = q.get()
        assert item[0] != "error", item


def _outputs(d: str) -> dict:
    """{name: cells} of every workbook in folder d (stamps and the folder taken out)."""
    import test_outputs
    return {n: test_outputs._values(os.path.join(d, n)) for n in sorted(os.listdir(d)) if n.endswith(".xlsx")}


def _first_difference(a: dict, b: dict) -> str:
    for sheet in a:
        rows_a, rows_b = a[sheet], b.get(sheet)
        if rows_a != rows_b:
            if not isinstance(rows_a, list) or not isinstance(rows_b, list):
                return f"{sheet}: {str(rows_a)[:300]} | {str(rows_b)[:300]}"
            for i, (x, y) in enumerate(zip(rows_a, rows_b)):
                if x != y:
                    return f"{sheet} row {i}: {x} | {y}"
            return f"{sheet}: {len(rows_a)} rows | {len(rows_b)} rows"
    return "sheets differ"


def test_every_task_gives_the_same_files_from_the_qt_tab(tab, qtbot, tmp_path):
    d = str(tmp_path / "in")
    f = _inputs(d)
    for i, (mode, fill, made) in enumerate(_tasks(f, d)):
        qt_out, direct_out = str(tmp_path / f"qt{i}"), str(tmp_path / f"direct{i}")
        os.makedirs(qt_out)
        os.makedirs(direct_out)
        tab.set_mode(mode)
        tab.colour.set("FFFF00")                         # (a new round before changed it, as it should)
        for key, value in fill.items():
            if key == "berth":
                for box, text in zip(tab.berth_boxes[mode], value):
                    box.set_text(text)
            elif key == "station":
                tab.book["station"].setText(value)
            elif key == "next":
                tab.next_from.setCurrentIndex(tab.next_from.findData(value))
            elif key == "split":
                tab.split.setChecked(value)
            elif key == "period":
                tab.period.setText(value)
            elif key == "places":
                tab._set_places(value)
            elif key == "cwn_tools":
                tab.period_layout.setCurrentIndex(tab.period_layout.findData(value["layout"]))
            elif key == "period_sheets":
                tab.period_sheets.setCurrentIndex(tab.period_sheets.findData(value))
            elif key == "box_rows":
                tab.box_rows.setCurrentIndex(tab.box_rows.findData(value))
            elif key == "ticks":
                for name, on in value.items():
                    getattr(tab, name).setChecked(on)
            else:
                getattr(tab, key).set_text(value)
        tab.out_dir.set_text(qt_out)
        tab.out_name.setText(f"out{i}")
        if mode in ("compare", "cumulative"):
            qtbot.waitUntil(lambda: bool(tab.available_days), timeout=20000)      # the CWNs' days read
        if mode == "cumulative":                                  # as after Browse or a drop: the earlier rounds read
            tab._read_prev_info()
            qtbot.waitUntil(lambda: tab.colour.value != "FFFF00", timeout=20000)
        tab.run()
        qtbot.waitUntil(lambda: not tab.running and tab.status.text().startswith(("Finished", "Failed",
                                                                                     "Stopped")), timeout=120000)
        assert tab.status.text().startswith("Finished"), (mode, tab.log.toPlainText())
        expected = Options(mode=mode, output_dir=direct_out, output_name=f"out{i}", **made)
        got = stock_state.collect(tab._fields(), Options())
        want = stock_state.collect(stock_state.fields_from(expected), Options())
        assert (got.berth_files, got.berth_next, got.berth_split, got.berth_box_rows, got.berth_depots_done) == \
            (want.berth_files, want.berth_next, want.berth_split, want.berth_box_rows, want.berth_depots_done), mode
        _direct(expected, mode)
        qt_files, direct_files = _outputs(qt_out), _outputs(direct_out)
        assert qt_files, (mode, os.listdir(qt_out))
        assert sorted(qt_files) == sorted(direct_files), mode
        for name in qt_files:
            assert qt_files[name] == direct_files[name], (mode, name, _first_difference(qt_files[name],
                                                                                    direct_files[name]))
        # the next task starts from empty boxes
        tab.clear_inputs()


def test_every_control_on_the_tab_has_a_name_for_screen_readers(tab):
    from PySide6.QtWidgets import QAbstractButton, QComboBox, QLineEdit, QListWidget, QTableWidget, QWidget
    unnamed = []
    for w in tab.findChildren(QWidget):
        if isinstance(w, QAbstractButton) and not (w.accessibleName() or w.text()):
            unnamed.append(w)
        elif isinstance(w, (QComboBox, QListWidget, QTableWidget)) and not w.accessibleName():
            unnamed.append(w)
        elif isinstance(w, QLineEdit) and not w.accessibleName() and not isinstance(w.parent(), QComboBox):
            unnamed.append(w)
    assert unnamed == [], [type(w).__name__ for w in unnamed]


def test_f1_opens_the_chosen_tasks_section(tab):
    from rstools import guide
    tab.set_mode("berth_make")
    tab.window_.open_guide()
    win = tab.window_.guide_win
    chapter, section = guide.place_for("Stock Tools", "berth_make")
    item = win.list.currentItem()
    assert item is not None and item.data(0, 0x0100)[:2] == (chapter, section)
    win.close()


# ---------------------------------------------------------------------------------------- 0.7: owner's findings
def _drag(widget, paths, kind):
    """A drag of files sent to `widget` as Windows sends it: to the innermost widget under the pointer that takes
    drops, through the application (so its event filters see it, as they do a real drag)."""
    from PySide6.QtCore import QMimeData, QPointF, QUrl, Qt
    from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent
    from PySide6.QtWidgets import QApplication
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(p) for p in paths])
    point = QPointF(5, 5)
    if kind == "enter":
        event = QDragEnterEvent(point, Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton,
                                Qt.KeyboardModifier.NoModifier)
    elif kind == "move":
        event = QDragMoveEvent(point, Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton,
                               Qt.KeyboardModifier.NoModifier)
    else:
        event = QDropEvent(point, Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton,
                           Qt.KeyboardModifier.NoModifier)
    event.ignore()
    QApplication.sendEvent(widget, event)
    return event


def test_a_file_dropped_on_a_file_boxs_text_reaches_the_box(tab, tmp_path):
    """A drag over a file box arrives at its text box (the innermost widget that takes drops); the text box takes
    text only, and Qt hands the files on to the file box around it. Sent through the application, as a real drag is
    (the earlier drop tests handed their files to the box directly)."""
    cwn = tmp_path / "original.xlsx"
    cwn.write_bytes(b"x")
    tab.set_mode("compare")
    edit = tab.orig.edit
    assert _drag(edit, [str(cwn)], "enter").isAccepted()
    assert _drag(edit, [str(cwn)], "move").isAccepted()
    _drag(edit, [str(cwn)], "drop")
    assert tab.orig.text() == str(cwn)


def test_the_stock_page_fits_the_default_window_and_stacks_when_narrow(tab, qtbot):
    """Owner's finding on 0.6: at the default size the right column was cut off and the page scrolled sideways."""
    window = tab.window_
    tab.set_mode("compare")
    for size, side in (((1240, 800), True), ((900, 700), False), ((1600, 900), True)):
        window.resize(*size)
        qtbot.waitUntil(lambda s=side: tab.side_by_side() == s, timeout=3000)
        qtbot.waitUntil(lambda: not tab.page_scroll.horizontalScrollBar().isVisible(), timeout=3000)
    grid = tab.cat_grid
    heads = grid.horizontalHeader()
    for c in range(grid.columnCount()):                     # no heading cut short
        assert heads.sectionSize(c) >= heads.sectionSizeFromContents(c).width() - 1, c


def test_a_batch_stop_reaches_the_window_and_run_twice_starts_one_batch(qtbot, monkeypatch, tmp_path):
    """K2: the batch put its last messages past the window's bell, so Stop stayed on 'Stopping...' until some
    other message came. K3: Run pressed again while the folders were being paired asked, and started, twice."""
    from tpt_qt import workers as qt_workers
    q = qt_workers.SignalQueue()
    rang: list = []
    q.bell.rang.connect(lambda: rang.append(1))
    q.put_anyway(("batch_stopped", 0, 2))
    qtbot.waitUntil(lambda: bool(rang), timeout=2000)
    assert q.get_nowait() == ("batch_stopped", 0, 2)


def test_run_pressed_twice_while_batch_folders_are_paired_pairs_once(tab, tmp_path, monkeypatch):
    from tpt_qt import workers as qt_workers
    a, b, out = tmp_path / "a", tmp_path / "b", tmp_path / "out"
    for d in (a, b, out):
        d.mkdir()
    tab.set_mode("batch")
    tab.orig.set_text(str(a))
    tab.upd.set_text(str(b))
    tab.out_dir.set_text(str(out))
    started: list = []
    monkeypatch.setattr(qt_workers, "start", lambda job: started.append(job))
    tab.run()
    tab.run()
    assert len(started) == 1 and not tab.run_bar.run.isEnabled()
    tab._batch_paired(tab.collect(), ([], [], []), "")          # no pairs: the Run button is back
    assert tab.run_bar.run.isEnabled() and not tab._pairing


def test_load_and_run_with_chosen_days_runs_once_the_days_are_read(tab, qtbot, tmp_path, monkeypatch):
    """K4: the 'Reading which days...' step cleared the wait, so a Load and run with chosen days never ran."""
    import test_compare as tc
    a, b = str(tmp_path / "a.xlsx"), str(tmp_path / "b.xlsx")
    tc.make(a, tc.BTN_ORIG, tc.VIC_ORIG)
    tc.make(b, *tc._upd_rows())
    tab.set_mode("compare")
    tab.orig.set_text(a)
    tab.upd.set_text(b)
    state = tab.get_state()
    state["days"] = [0]
    ran: list = []
    monkeypatch.setattr(tab, "run", lambda: ran.append(sorted(int(k) for k in tab.days.chosen())))
    tab.set_state(state)
    tab.run_when_ready(state)
    qtbot.waitUntil(lambda: bool(ran), timeout=10000)
    assert ran == [[0]]


def test_a_new_round_reads_the_earlier_rounds_when_the_file_is_typed_or_chosen(tab, qtbot, tmp_path):
    """K5: the earlier rounds were read only on a drop or a task change, not when the box was typed in or Browse
    filled it; and the colour and the file name ran together ('(Yellow,SNGX')."""
    import test_compare as tc
    from cwn_compare.engine import run as compare_run
    a, b = str(tmp_path / "a.xlsx"), str(tmp_path / "b.xlsx")
    tc.make(a, tc.BTN_ORIG, tc.VIC_ORIG)
    tc.make(b, *tc._upd_rows())
    prev = compare_run(Options(original=a, updated=b, output_dir=str(tmp_path), output_name="round1"))["cwn"]
    tab.set_mode("cumulative")
    tab.orig.set_text(prev)
    qtbot.waitUntil(lambda: tab.prev_info.text().startswith("Previous rounds: Round 1 (Yellow, "), timeout=10000)


def test_a_batch_shows_only_what_it_uses_and_a_station_book_says_what_is_wrong_with_its_xml(tab, qtbot, tmp_path):
    """K13: a batch showed a name box it ignored, Swap, the days row, paired a folder with itself and its Stop said
    nothing was kept. K14: a CWN in the station book's XML box said nothing; an unreadable XML said so twice."""
    a = tmp_path / "a"
    a.mkdir()
    tab.set_mode("compare")
    tab.out_name.setText("typed")
    tab.set_mode("batch")
    assert not tab.out_name.isEnabled() and tab.out_name.text() == ""
    assert tab.swap_row.isHidden() and tab.days_row.isHidden()
    assert "pairs already compared are kept" in tab.run_bar.stop.toolTip()
    tab.orig.set_text(str(a))
    tab.upd.set_text(str(a))
    qtbot.waitUntil(lambda: tab.prev_info.text().startswith("These are the same folder"), timeout=5000)
    tab.set_mode("compare")
    assert tab.out_name.isEnabled() and not tab.days_row.isHidden()
    assert "the one being made is not saved" in tab.run_bar.stop.toolTip()
    tab.set_mode("station")
    cwn = tmp_path / "x.xlsx"
    cwn.write_bytes(b"not a workbook")
    tab.util.set_text(str(cwn))
    qtbot.waitUntil(lambda: tab.book_note.text() == stock_state.NOT_BOOK_XML, timeout=5000)
    bad = tmp_path / "bad.xml"
    bad.write_text("not xml", encoding="utf-8")
    tab.util.set_text(str(bad))
    qtbot.waitUntil(lambda: "could not be read as XML" in tab.book_note.text(), timeout=10000)
    assert tab.book_note.text().count("could not be read") == 1, tab.book_note.text()


def test_the_page_puts_each_control_where_it_belongs(tab, qtbot):
    """K19: no empty row under Swap; the other operators' tick under their box; a station book's stations in the
    right-hand column. K20: the ACWN choice has a tooltip; Weekend is not offered for a weekday CWN."""
    tab.set_mode("compare")
    assert tab.prev_info.isHidden()
    tab.set_mode("cumulative")
    assert not tab.prev_info.isHidden()
    tab.set_mode("station")
    assert tab.book_card.isVisibleTo(tab) and tab.right_col.isAncestorOf(tab.book_card)
    assert tab.out_card.title() == "Output"
    tab.set_mode("add_others")
    lay = tab.berth_card.layout()
    at = {lay.indexOf(w): w for w in (tab.berth_pages["add_others"], tab.use_others, tab.berth_intros["add_others"])}
    assert [at[i] for i in sorted(at)] == [tab.berth_pages["add_others"], tab.use_others,
                                           tab.berth_intros["add_others"]]
    tab.set_mode("compare")
    assert tab.out_types["acwn"].toolTip()
    tab._show_days({0, 1, 2, 3, 4}, "weekdays")
    enabled = {b.text(): b.isEnabled() for b in tab.day_picks}
    assert enabled == {"All": True, "Weekdays": True, "Weekend": False, "None": True}


def test_the_date_splits_report_choices_show_only_for_its_task_and_are_kept(tab):
    tab.set_mode("berth_make")
    assert not tab.split_report_row.isVisibleTo(tab)
    tab.set_mode("date_check")
    assert tab.split_report_row.isVisibleTo(tab) and not tab.split_staggers.isChecked()
    assert tab.split_ops.chosen() == [] and tab.split_tabs.chosen() == []  # (every operator, no tabs added)
    assert tab.split_tabs_row.isVisibleTo(tab)
    tab.split_staggers.setChecked(True)
    tab.split_ops.set_chosen(["TLGN"])
    o = stock_state.collect(tab._fields(), Options())
    assert o.split_staggers and o.split_operators == ["TLGN"]
    # the turns that put a train away: only with the crew tabs, and kept
    tick = tab.split_put_away
    assert tab.put_away_row.isVisibleTo(tab) and not tick.isEnabled() and not tick.isChecked()
    tab.split_tabs.buttons["crew"].click()
    assert tick.isEnabled()
    tick.setChecked(True)
    o = stock_state.collect(tab._fields(), Options())
    assert o.split_put_away and o.split_tabs == ["crew"]
    tab.load(Options())
    assert not tick.isChecked() and not tick.isEnabled()
    tab.load(o)
    assert tick.isChecked() and tick.isEnabled()


# ------------------------------------------------------------------------------------- phase 4 (5.0.33)
@pytest.mark.parametrize("tool", ["stock", "stats", "timing"])
def test_every_task_fits_a_small_window(tab, qtbot, tool):
    """No task's cards are wider than the page at 1,024 wide or in the smallest window (880), and Tab does not stop on
    the scroll area round them (UXS-18)."""
    from PySide6.QtCore import Qt
    window = tab.window_
    window.show_tool(tool)
    page = window.page(tool)
    assert page.page_scroll.focusPolicy() == Qt.FocusPolicy.NoFocus
    modes = [page.task_box.itemData(i) for i in range(page.task_box.count()) if page.task_box.itemData(i)]
    assert len(modes) > 8
    for width in (1024, 880):
        window.resize(width, 700)
        for mode in modes:
            page.set_mode(mode)
            page.page_scroll.reflow()
            qtbot.waitUntil(lambda: page.page_scroll.widget().width() <= page.page_scroll.viewport().width(),
                            timeout=3000)


def test_the_dated_chart_and_the_date_splits_stand_beside_their_options_at_1280(tab, qtbot):
    """UXS-3: they dropped to one column with Output above Options, the required Nights box partly off the page."""
    tab.window_.resize(1280, 800)
    for mode in ("berth_dated", "date_check"):
        tab.set_mode(mode)
        qtbot.waitUntil(tab.side_by_side, timeout=3000)
    tab.window_.resize(1024, 768)
    tab.set_mode("berth_dated")
    qtbot.waitUntil(lambda: not tab.side_by_side(), timeout=3000)
    qtbot.waitUntil(lambda: tab.period.mapTo(tab, tab.period.rect().topLeft()).y()
                    < tab.out_card.mapTo(tab, tab.out_card.rect().topLeft()).y(), timeout=3000)


def test_the_largest_text_fits_a_small_window(tab, qtbot):
    """At Extra large text, chosen while the app runs: nothing sideways in the smallest window (long ticks go over two
    lines), the pills are as high as their words, and a low window scrolls rather than squeeze the boxes and notes."""
    from PySide6.QtWidgets import QLabel, QPushButton
    window = tab.window_
    window.resize(880, 530)
    for tool, modes in (("timing", ("delays", "prints", "tovr", "changesum")),
                        ("stats", ("create", "plans", "packs", "units", "units_compare")),
                        ("stock", ("work_check", "stp_macro", "add_others", "compare", "date_check"))):
        window.show_tool(tool)
        page = window.page(tool)
        window.set_text_size("normal")
        window.set_text_size("xlarge")
        for mode in modes:
            page.set_mode(mode)
            scroll = page.page_scroll

            def fits(scroll=scroll):
                return (scroll.widget().width() <= scroll.viewport().width()
                        and all(b.height() >= b.minimumSizeHint().height() for b in scroll.findChildren(QPushButton)
                                if b.isVisible())
                        and all(x.height() >= x.heightForWidth(x.width()) for x in scroll.findChildren(QLabel)
                                if x.isVisible() and x.wordWrap() and x.text()))
            qtbot.waitUntil(fits, timeout=3000)
            if mode in ("changesum", "date_check"):          # (the longest tick, with a second column beside it too)
                window.resize(1024, 768)
                qtbot.waitUntil(fits, timeout=3000)
                window.resize(880, 530)
    tick = window.page("timing").dl_sections
    assert "\n" in tick.text() and "\n" not in tick.accessibleName()
    window.resize(1300, 800)
    window.set_text_size("normal")
    window.show_tool("timing")
    qtbot.waitUntil(lambda: "\n" not in tick.text(), timeout=3000)


def test_a_station_book_with_the_changes_marked_is_the_same_as_the_command_gives(tab, qtbot, tmp_path):
    """Mark the changes since an earlier timetable (5.0.55): off until ticked, its box shown while it is, and the page's
    book stationbook --earlier's own."""
    import TrainPlanningTools as app
    import test_bookchanges as bc
    from test_outputs import _values
    old, new = bc.write_pair(tmp_path)
    tab.set_mode("station")
    assert not tab.book_compare.isChecked() and tab.book_compare.isVisibleTo(tab)
    assert not tab.earlier_row.isVisibleTo(tab)
    tab.util.set_text(new)
    tab.book["station"].setText("Alpha")
    tab.book_group.setCurrentText("All GTR")
    tab.book_compare.setChecked(True)
    assert tab.earlier_row.isVisibleTo(tab)
    tab.run()
    assert "Choose the earlier timetable's Attune XML" in result_text(tab) and not tab.running
    tab._earlier_dropped([old])
    out, direct = tmp_path / "qt", tmp_path / "direct"
    out.mkdir()
    direct.mkdir()
    tab.out_dir.set_text(str(out))
    tab.run()
    qtbot.waitUntil(lambda: not tab.running, timeout=60000)
    app.main(["stationbook", "--xml", new, "--station", "Alpha", "--book-operator", "GTR", "--earlier", old, "--out",
              str(direct)])
    (a,), (b,) = os.listdir(out), os.listdir(direct)
    assert a == b and _values(str(out / a)) == _values(str(direct / b))
    kept = tab.get_state()
    assert kept["book_compare"] is True and kept["book_earlier"] == old
    tab.set_mode("reorder")
    assert not tab.book_compare.isVisibleTo(tab) and not tab.earlier_row.isVisibleTo(tab)
