"""Stage 11's window (Q-022 as drawn): the Timetables page, the Timetable line on each tool page and the menu for
any train. Synthetic data only; skipped where PySide6 is not installed."""
import os
import sys

import pytest

pytest.importorskip("PySide6")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from rstools import trainmenu as M, ttset
from tpt_qt import menus, shell


@pytest.fixture
def window(main_window):
    return main_window(boxes_ok=True)


@pytest.fixture
def xmls(tmp_path):
    import test_changesummary as T
    T.write_pair(str(tmp_path / "in"))
    return str(tmp_path / "in" / "old.xml"), str(tmp_path / "in" / "new.xml")


def _named(monkeypatch, *names):
    left = list(names)
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: (left.pop(0), True)))


def test_the_page_is_first_in_the_side_list_and_ctrl_t_opens_it(window):
    assert shell.TOOLS[0][:2] == ("timetables", "Timetables")
    assert ("Ctrl+T", "tool", "timetables", "Timetables") in menus.SHORTCUTS
    assert ("Ctrl+1", "tool", "stock", "Stock Tools") in menus.SHORTCUTS          # (the old keys are kept)
    assert window.buttons["timetables"].toolTip() == "Timetables (Ctrl+T)"
    assert window.buttons["stock"].toolTip() == "Stock Tools (Ctrl+1)"
    window.show_tool("timetables")
    page = window.page("timetables")
    assert page.isVisible() and not page.run_bar.run.isEnabled()      # (no set yet)
    assert page.run_bar.run.text() == "Run the 10 ticked checks"      # (the RSID check is off until ticked)


def test_a_set_is_made_filled_compared_and_removed(window, qtbot, monkeypatch, xmls):
    old, new = xmls
    page = window.page("timetables")
    _named(monkeypatch, "Dec 26", "May 27", "May 27 Proof 1")
    page.new_set()
    page.boxes["xmls"].set_text(old)
    page.new_set()
    assert page.current().name == "May 27" and page.files_card.title() == "Files – May 27"
    page.boxes["xmls"].set_text(new)
    qtbot.waitUntil(lambda: page.parts_table.rowCount() == 1, timeout=10000)
    assert page.parts_note.text() == "No date splits." and not page.name_parts.isEnabled()
    page.earlier.setCurrentText("Dec 26")
    page._earlier_picked()
    kept = ttset.find(ttset.load()[0], "May 27")
    assert kept.xmls == [new] and kept.earlier == "Dec 26" and "May 27" in ttset.load()[1]
    page.rename_set()
    assert page.parts_note.text() == "No date splits."      # (its parts kept: the XML not read again for nothing)
    sets, parts = ttset.load()
    assert [s.name for s in sets] == ["Dec 26", "May 27 Proof 1"] and "May 27 Proof 1" in parts
    page.list.setCurrentRow(0)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    page.remove_set()
    assert [s.name for s in ttset.load()[0]] == ["May 27 Proof 1"]
    assert ttset.load()[0][0].earlier == ""                       # (compared with a set that is gone: none)


def test_check_everything_runs_and_keeps_its_result(window, qtbot, monkeypatch, xmls, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    window.opts.output_root = str(out)
    monkeypatch.setattr("rstools.checkall.steps", lambda s, e, k=None: [
        ("Date splits", "", lambda *a: ("", "No date splits.")), ("Merge check", "an Attune XML", None)])
    monkeypatch.setattr(window, "open_outputs", lambda *a, **k: None)
    page = window.page("timetables")
    _named(monkeypatch, "May 27")
    page.new_set()
    page.run()
    qtbot.waitUntil(lambda: not page.running, timeout=20000)
    assert page.last.text().endswith(": 1 check done, 1 not run for want of files.")
    assert page.open_checklist.isEnabled() and page.current().checklist.endswith("Checklist.xlsx")
    assert os.path.isfile(page.current().checklist)


def test_the_ticked_checks_say_which_files_they_need(window, monkeypatch, xmls):
    """Clearing a check takes its files off the list it needs ('(optional)' after their labels) and is kept with
    the set; with none ticked the run button is greyed and says why."""
    monkeypatch.setattr("rstools.checkall._crew_read", lambda: False)
    page = window.page("timetables")
    _named(monkeypatch, "May 27")
    page.new_set()
    rows = page.form.rows

    def label(key):
        return rows[key][0].text()
    assert list(page.ticks) == ["date-splits", "merges", "section4", "associations", "change-summary",
                                "crew-changes", "rsids", "next-day", "berthing-rules", "activities", "tprs",
                                "crew-prints"]
    assert [k for k, t in page.ticks.items() if not t.isChecked()] == ["rsids", "crew-prints"]
    assert page.ticks["crew-prints"].toolTip() not in ("", page.ticks["rsids"].toolTip())
    assert page.run_bar.run.text() == "Run the 10 ticked checks" and page.ticks["rsids"].toolTip()
    page.ticks["rsids"].setChecked(True)
    page.ticks["crew-prints"].setChecked(True)
    assert page.run_bar.run.text() == "Check everything for this timetable"
    assert ttset.find(ttset.load()[0], "May 27").added == ["rsids", "crew-prints"]
    for key in ("rsids", "next-day", "berthing-rules", "activities", "tprs", "crew-prints"):
        page.ticks[key].setChecked(False)
    assert page.run_bar.run.text() == "Run the 6 ticked checks"
    assert (label("xmls"), label("section4"), label("trent"), label("earlier")) == (
        "Attune XML:", "Section 4:", "TRENT unit prints (optional):", "Earlier timetable:")
    assert page.needs.text().startswith("None of the ticked checks can run yet.\nLeft out until their files are "
                                        "chosen: Date splits (Attune XML); Merge check (Attune XML); Section 4 check "
                                        "(Attune XML, Section 4); ")
    for key in ("section4", "associations", "change-summary", "crew-changes"):
        page.ticks[key].setChecked(False)
    assert (label("section4"), label("trackers"), label("earlier")) == (
        "Section 4 (optional):", "Associations tracker (optional):", "Earlier timetable (optional):")
    page.boxes["xmls"].set_text(xmls[1])
    assert page.needs.text() == "Every ticked check has the files it needs."
    page.ticks["section4"].setChecked(True)                          # (UXW-4: check by check)
    assert page.needs.text() == ("Can run now: Date splits, Merge check.\nLeft out until their files are chosen: "
                                 "Section 4 check (Section 4).")
    page.ticks["section4"].setChecked(False)
    kept = ttset.find(ttset.load()[0], "May 27")
    assert kept.left_out == ["section4", "associations", "change-summary", "crew-changes", "rsids", "next-day",
                             "berthing-rules", "activities", "tprs", "crew-prints"]
    assert page.run_bar.run.text() == "Run the 2 ticked checks"      # (the owner: not 'everything' when it isn't)
    page.ticks["date-splits"].setChecked(False)
    page.ticks["merges"].setChecked(False)
    assert page.needs.text() == "Tick at least one check." and not page.run_bar.run.isEnabled()
    assert page.run_bar.run.toolTip() == "Tick at least one check."
    page.ticks["merges"].setChecked(True)
    assert page.run_bar.run.isEnabled() and page.run_bar.run.text() == "Run the ticked check"
    page.ticks["tprs"].setChecked(True)
    assert label("tprs") == "Route TPRs:" and page.needs.text().endswith("are chosen: TPR check (Route TPRs).")
    for tick in page.ticks.values():
        tick.setChecked(True)
    assert page.run_bar.run.text() == "Check everything for this timetable"


def test_the_timetable_line_fills_only_empty_boxes_until_filled_again(window, monkeypatch, xmls):
    old, new = xmls
    ttset.save([ttset.TimetableSet("Dec 26", xmls=[old]), ttset.TimetableSet("May 27", xmls=[new], earlier="Dec 26")],
               {})
    timing = window.page("timing")
    timing.set_mode("changesum")
    timing.cs_boxes["new"].set_text("mine.xml")
    window.set_option("timetable_set", "May 27")
    assert timing.cs_boxes["old"].text() == old and timing.cs_boxes["new"].text() == "mine.xml"
    assert timing.dl_xml.text() == new
    line = timing.timetable_line
    assert line.box.currentText() == "May 27" and line.again.isEnabled()
    line.apply(again=True)
    assert timing.cs_boxes["new"].text() == new
    stock = window.page("stock")
    assert stock.timetable_line.box.currentText() == "May 27"          # (one choice for every page)
    window.set_option("timetable_set", "")
    assert not line.again.isEnabled() and line.box.currentText() == "None"


def test_picking_another_task_fills_its_empty_boxes_from_the_set(window, monkeypatch, xmls, tmp_path):
    """5.0.52, the owner's choice: the set's files come with the task, never over a planner's own file or choice, and
    not when files dropped or brought from another page change the task."""
    old, new = xmls
    vpt = tmp_path / "a.vpt"
    vpt.write_text("x", encoding="utf-8")
    ttset.save([ttset.TimetableSet("Dec 26", xmls=[old]),
                ttset.TimetableSet("May 27", xmls=[new], vpts=[str(vpt)], earlier="Dec 26")], {})
    timing, stock, stats = window.page("timing"), window.page("stock"), window.page("stats")
    window.set_option("timetable_set", "May 27")

    def pick(page, mode):
        page.task_box.show_mode(mode)
        page._task_picked()
    for box in timing._file_boxes().values():
        box.set_text("")
    timing.dl_by.set_chosen(["stations"])
    pick(timing, "changesum")
    assert (timing.cs_boxes["old"].text(), timing.cs_boxes["new"].text()) == (old, new)
    assert timing.dl_xml.text() == ""                               # (another task's box, not shown)
    pick(timing, "delays")
    assert timing.dl_by.value() == "stations" and timing.dl_xml.text() == ""
    timing.rs_boxes["file"].set_text("mine.vpt")
    pick(timing, "rsids")
    assert timing.rs_boxes["file"].text() == "mine.vpt"
    timing.kr_boxes["xml"].set_text("")
    timing.set_mode("crewreliefs")                                  # (as a drop does)
    assert timing.kr_boxes["xml"].text() == ""
    pick(stock, "merges")
    assert stock.box_texts()["berth:0"] == new and stock.box_texts()["berth:1"] == str(vpt)
    pick(stats, "summaries")
    assert stats.boxes["xml_a"].text() == old and stats.boxes["xml_b"].text() == new
    stats.boxes["xml_b"].set_text("mine.xml")
    pick(stats, "create")
    pick(stats, "summaries")                                        # (the set's own file follows the task)
    assert stats.boxes["xml_a"].text() == old and stats.boxes["xml_b"].text() == "mine.xml"
    live = window.page("live")
    pick(live, "sp_merges")
    assert live.boxes["xa"].text() == new and live.boxes["tb"].text() == str(vpt)


def test_the_timetable_line_follows_a_set_renamed_or_removed(window, monkeypatch, xmls):
    """PG-3: the line of every page went blank when its set was renamed, and its boxes no longer filled."""
    old, new = xmls
    ttset.save([ttset.TimetableSet("Dec 26", xmls=[old]), ttset.TimetableSet("May 27", xmls=[new])], {})
    window.set_option("timetable_set", "May 27")
    timing, stock = window.page("timing"), window.page("stock")
    timing.set_mode("changesum")
    timing.cs_boxes["new"].set_text("")
    page = window.page("timetables")
    page.list.setCurrentRow(1)
    _named(monkeypatch, "May 27 Proof 1")
    page.rename_set()
    assert window.opts.timetable_set == "May 27 Proof 1"
    for line in (timing.timetable_line, stock.timetable_line):
        assert line.box.currentText() == "May 27 Proof 1" and line.again.isEnabled()
    assert timing.cs_boxes["new"].text() == ""                         # (a new name does not fill a box again)
    page.list.setCurrentRow(0)
    _named(monkeypatch, "Dec 26 Final")
    page.rename_set()                                                  # another set: the line keeps its own
    assert timing.timetable_line.box.currentText() == "May 27 Proof 1"
    page.list.setCurrentRow(1)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    page.remove_set()
    assert window.opts.timetable_set == "" and stock.timetable_line.box.currentText() == "None"


@pytest.mark.parametrize("ends", ["done", "failed", "stopped"])
def test_the_sets_cannot_be_changed_while_a_check_runs(window, qtbot, monkeypatch, tmp_path, ends):
    """PG-4: New, Rename, Remove and the file boxes stayed live during a run, and a set renamed then lost its result."""
    import threading
    window.opts.output_root = str(tmp_path)
    go, begun = threading.Event(), threading.Event()

    def check(*_a):
        begun.set()
        go.wait(20)
        return "", "No date splits."
    monkeypatch.setattr("rstools.checkall.steps", lambda s, e, k=None: [("Date splits", "", check)])
    if ends == "failed":
        def fails(*_a, **_k):
            begun.set()
            go.wait(20)
            raise RuntimeError("made to fail")
        monkeypatch.setattr("rstools.checkall.run", fails)
    monkeypatch.setattr(window, "open_outputs", lambda *a, **k: None)
    page = window.page("timetables")
    _named(monkeypatch, "May 27")
    page.new_set()
    changing = (page.new_button, page.rename_button, page.remove_button, page.boxes["xmls"], page.earlier,
                page.ticks["merges"])
    assert all(w.isEnabled() for w in changing)
    page.run()
    assert page.running and not any(w.isEnabled() for w in changing)
    assert page.rename_button.toolTip() == "A run is in progress."
    page._show_parts()                                                 # (parts worked out meanwhile)
    assert not page.name_parts.isEnabled()
    assert begun.wait(20)
    if ends == "stopped":
        page.stop_run()
    go.set()
    qtbot.waitUntil(lambda: not page.running, timeout=20000)
    assert all(w.isEnabled() for w in changing) and page.rename_button.toolTip() == ""
    if ends == "done":
        assert page.last.text().endswith(": 1 check done.")


def test_a_stop_before_the_first_message_ends_the_check(window, qtbot, monkeypatch, tmp_path):
    """Stop pressed before Check everything had said anything left the page at Stopping...: the thread was not known
    to the queue yet, so nothing told the window that the run had ended."""
    from tpt_qt import workers
    window.opts.output_root = str(tmp_path)
    ran = []
    monkeypatch.setattr("rstools.checkall.steps", lambda s, e, k=None: [
        ("Date splits", "", lambda *a: ran.append(1) or ("", "No date splits."))])
    page = window.page("timetables")
    _named(monkeypatch, "May 27")
    page.new_set()
    real = workers.start

    def stopped_first(fn, *a):
        page.stop_run()
        return real(fn, *a)
    monkeypatch.setattr(workers, "start", stopped_first)
    page.run()
    assert page.running
    qtbot.waitUntil(lambda: not page.running, timeout=10000)
    assert ran == [] and page.status.text() != "Stopping..." and page.run_bar.run.isEnabled()
    assert os.listdir(tmp_path) == []


def test_a_blank_or_long_set_name_is_said_and_asked_again(window, monkeypatch):
    """UXW-14, UXW-15: OK with no name did nothing, and a long one was cut short without a word."""
    page = window.page("timetables")
    said = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda _p, _t, text, *a: said.append(text)))
    _named(monkeypatch, "  ", "x" * 61, "May 27")
    page.new_set()
    assert [s.name for s in ttset.load()[0]] == ["May 27"]
    assert said[0] == "Give the timetable set a name, e.g. May 27 Proof 1."
    assert said[1].startswith("A timetable set's name can have up to 60 characters, and this one has 61.")
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("", False)))
    page.new_set()                                                      # (Cancel: nothing said)
    page.rename_set()
    assert len(said) == 2 and [s.name for s in ttset.load()[0]] == ["May 27"]


def test_files_dropped_on_a_sets_box_are_added_and_kept(window, monkeypatch, xmls):
    """PG-7: a drop on a box replaced what was there; Add... and a drop on the page added to it."""
    old, new = xmls
    page = window.page("timetables")
    _named(monkeypatch, "May 27")
    page.new_set()
    page.boxes["xmls"].set_text(old)
    page.boxes["xmls"].dropped.emit([new])
    assert ttset.find(ttset.load()[0], "May 27").xmls == [old, new]
    assert page.status.text().startswith("Added ")
    page.take_files([new])                                             # (UXW-15: already there, so not 'Added')
    assert page.status.text() == "1 file was already there."
    assert ttset.find(ttset.load()[0], "May 27").xmls == [old, new]


def test_the_parts_table_is_as_tall_as_its_parts_and_the_greyed_list_talks_of_sets(window, monkeypatch, xmls):
    """UXW-13, UXW-16."""
    from PySide6.QtWidgets import QTableWidgetItem

    from tpt_qt import timetables as TT
    page = window.page("timetables")
    _named(monkeypatch, "May 27")
    page.new_set()
    page._show_parts()
    assert page.parts_table.isHidden()
    heights = []
    for rows in (1, 3, TT.PARTS_MOST, TT.PARTS_MOST + 5):
        page.parts_table.setRowCount(rows)
        for r in range(rows):
            page.parts_table.setItem(r, 0, QTableWidgetItem("Main"))
        page._fit_parts()
        heights.append(page.parts_table.maximumHeight())
    assert heights[0] < heights[1] < heights[2] == heights[3] and not page.parts_table.isHidden()
    assert page.LOCKED_WHY == "A run is in progress. Stop it, or let it finish, to choose another set."


def test_the_train_menu_greys_what_does_not_apply_and_says_why(window):
    from tpt_qt.trainmenu import menu_for
    menu = menu_for(window, M.Train("1F04"))
    acts = [a for a in menu.actions() if not a.isSeparator()]
    assert acts[0].text() == "1F04" and not acts[0].isEnabled()
    assert [a.text() for a in acts[1:]] == [e.label for e in M.entries(M.Train("1F04"))]
    assert [a.isEnabled() for a in acts[1:]] == [False] * 6 + [True]
    assert acts[1].toolTip() == M.NO_XML and acts[2].toolTip() == M.LIVE_OFF
    acts[-1].trigger()
    assert QApplication.clipboard().text() == "1F04"


def test_the_train_menu_takes_the_set_and_opens_the_delay_check_and_unit_diagram(window, qtbot, monkeypatch, xmls):
    old, new = xmls
    ttset.save([ttset.TimetableSet("Dec 26", xmls=[old]), ttset.TimetableSet("May 27", xmls=[new], earlier="Dec 26")],
               {})
    window.opts.timetable_set = "May 27"
    from tpt_qt import trainmenu
    t = trainmenu.train_for(window, "2h05", day=0)
    assert (t.headcode, t.xml, t.earlier, t.earlier_xmls) == ("2H05", new, "Dec 26", [old])
    menu = trainmenu.menu_for(window, t)
    assert menu.actions()[0].text().startswith("2H05 – Brighton 08:00 to London Victoria")
    trainmenu.run(window, t, M.RUNNING)
    timing = window.page("timing")
    assert window.pages.currentIndex() == window.page_of["timing"]
    assert timing.mode() == "delays" and timing.dl_xml.text() == new and timing.dl_trains.text() == "2H05"
    shown = []
    monkeypatch.setattr(trainmenu.TableWindow, "open", lambda self: shown.append(self))
    trainmenu.run(window, t, M.DIAGRAM)
    qtbot.waitUntil(lambda: bool(shown), timeout=10000)
    assert shown[0].table.rowCount() == 1 and shown[0].table.item(0, 0).text() == "2H05 (this train)"
    for w in shown:
        w.deleteLater()
    import tpt_qt.trackmap.window as mapwin
    asked: list = []

    class _Page:
        def compare_train(self, *args):
            asked.append(args[-1])
    monkeypatch.setattr(mapwin, "open_view", lambda w: _Page())
    trainmenu.run(window, t, M.COMPARE)                      # (the set's own name, where it once said 'This one')
    window.opts.timetable_set = ""
    trainmenu.run(window, t, M.COMPARE)
    assert asked == [("Dec 26", "May 27"), ("Dec 26", "This one")]

def test_audit5_the_timetable_line_keeps_the_parts_own_capitals(window, monkeypatch):
    """UI-4: the parts' names are shown as the planner wrote them (str.capitalize lower-cased them)."""
    from rstools import datesplit
    sets = [ttset.TimetableSet("May 27")]
    monkeypatch.setattr(ttset, "load", lambda *a, **k: (sets, {"May 27": object()}))
    monkeypatch.setattr(ttset, "parts_text", lambda parts, names=None: "3 parts: Main, Easter Works, 29/08/27 to "
                        "30/08/27")
    monkeypatch.setattr(datesplit, "load_names", lambda *a, **k: {})
    window.opts.timetable_set = "May 27"
    line = window.page("timing").timetable_line
    line.refresh()
    assert line.parts.text() == "3 parts: Main, Easter Works, 29/08/27 to 30/08/27"
    monkeypatch.setattr(ttset, "parts_text", lambda parts, names=None: "no date splits")
    line.refresh()
    assert line.parts.text() == "No date splits"


def test_audit5_the_sample_files_warning_has_the_apps_title(window, monkeypatch):
    """UI-13: the sample files' warning is titled as every other message box (APP_TITLE)."""
    from rstools import samplefill
    from tpt_qt import APP_TITLE
    said = []
    monkeypatch.setattr(samplefill, "has", lambda tool, mode: True)

    def no_room():
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(samplefill, "unpacked", no_room)
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda parent, title, text, *a: said.append(title)))
    assert not window.page("timing").timetable_line.try_samples()
    assert said == [APP_TITLE]


def test_audit5_a_train_window_that_cannot_be_read_keeps_its_title_and_is_freed(window, qtbot, monkeypatch):
    """UI-13 and UI-5: the window says what could not be read in its title and text, and is deleted once closed."""
    from tpt_qt import APP_TITLE, trainmenu
    from tpt_qt.widgets import alive

    def broken(*a, **k):
        raise RuntimeError("the reader broke")
    monkeypatch.setattr(M, "diagram_rows", broken)
    shown = []
    monkeypatch.setattr(trainmenu.TableWindow, "open", lambda self: shown.append(self))
    trainmenu.run(window, M.Train("1F04", "x.xml", 0), M.DIAGRAM)
    qtbot.waitUntil(lambda: bool(shown), timeout=10000)
    win = shown[0]
    assert win.windowTitle() == f"{APP_TITLE} - 1F04's unit diagram"
    said = win.findChildren(trainmenu.QLabel)[0].text()
    assert said.startswith("The unit diagram could not be read: ")
    win.close()
    qtbot.waitUntil(lambda: not alive(win), timeout=5000)


def test_audit5_the_train_menu_reads_the_crew_lists_only_when_they_change(window, monkeypatch, tmp_path):
    """UI-6: a right-click no longer reads every crew list from disk; the menu still follows a change to them."""
    from rstools.berthing import splitcrew
    from rstools.crew import compendium
    from tpt_qt import trainmenu
    monkeypatch.setattr(compendium, "folder", lambda where=None: str(tmp_path))
    monkeypatch.setattr(trainmenu, "_CREW_SEEN", {})
    reads = []
    real = splitcrew.load_crew
    monkeypatch.setattr(splitcrew, "load_crew", lambda *a, **k: reads.append(1) or real(str(tmp_path)))
    assert not trainmenu.train_for(window, "1F04").crew and reads == []     # (no list: nothing read)
    compendium.save({"crew_work": [{"Print": "BHD 101", "Train": "1F04"}]}, str(tmp_path))
    for _ in range(3):
        assert trainmenu.train_for(window, "1F04").crew
    assert len(reads) == 1
    compendium.save({"crew_work": []}, str(tmp_path))
    os.utime(os.path.join(str(tmp_path), "crew_work.csv"), ns=(1, 1))     # (changed, even within one tick)
    assert not trainmenu.train_for(window, "1F04").crew and len(reads) == 2


def test_a_trains_crew_turns_say_which_of_the_sets_prints_was_not_linked(window, qtbot, monkeypatch, tmp_path):
    """The set's crew prints are read for this window, and a print not linked to the XML went unmentioned."""
    import test_crew_prints as made
    from rstools import trainmenu as M
    from tpt_qt import trainmenu
    print_, xml = made.docx(tmp_path / "tlgn.docx", made.TLGN), made.allowance_xml(tmp_path / "plan.xml")
    monkeypatch.setattr(trainmenu, "_set_prints", lambda w: [print_])
    shown = []
    monkeypatch.setattr(trainmenu.TableWindow, "open", lambda self: shown.append(self))
    none = "No crew turn in the crew prints works 9Z99."
    for share, more in (((90, 100), ""), ((1, 100), " tlgn.docx was not linked: the XML has only 1 of its 100 train "
                                                    "times, so choose the XML of its own trains.")):
        monkeypatch.setattr("rstools.crew.reliefs.found_share", lambda versions, calls, share=share: share)
        shown.clear()
        trainmenu._Jobs(window).read(M.Train("9Z99", xml=xml), M.CREW)
        qtbot.waitUntil(lambda: bool(shown), timeout=20000)
        assert shown[0].findChildren(trainmenu.QLabel)[0].text() == none + more
        shown[0].close()
