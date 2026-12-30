"""The Qt window's Timing Tools tab (tpt_qt 0.9): what each task shows, drops, saved settings, and output parity:
every task (each comparison, the TPR check, the delay check, associations, the changes sheet, days to merge and the
Section 4 check) run through the Qt tab gives the same files, cell for cell, as the engines given the same files
directly (the tab's rules are rstools.timetable.choices). Synthetic data only (tests/test_timetable.py's and
test_associations.py's); skipped where PySide6 is not installed."""
import os
import sys

import pytest

pytest.importorskip("PySide6")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from rstools.timetable import choices


@pytest.fixture
def tab(main_window, monkeypatch):
    said = []

    def say(*a, **k):
        said.append(a[2] if len(a) > 2 else "")
        return QMessageBox.StandardButton.Ok
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(say))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    w = main_window(recent=True, notify=True, outputs=True, size=(1300, 900))
    w.show_tool("timing")
    t = w.page("timing")
    t.said = said
    return t


def _said(tab):
    """What the result bar says (a problem before a run, a run's result): its words, as a screen reader reads them."""
    return tab.action_bar.result.accessibleDescription()


def _stations(tab, d1="02/11/2026", d2="03/11/2026", days="01234", **boxes):
    """The delay check's boxes for two stations filled in (dates in the date boxes, the days in their pills)."""
    tab.set_mode(choices.DELAYS)
    tab.dl_by.buttons["stations"].click()
    from PySide6.QtCore import QDate
    for key, text in boxes.items():
        tab.dl_boxes[key].setText(text)
    for key, text in (("dl_d1", d1), ("dl_d2", d2)):
        tab.dl_dates[key].setDate(QDate.fromString(text, "dd/MM/yyyy"))
    tab.dl_days.set_chosen(list(days))


def test_every_task_shows_its_own_card_boxes_and_run_button(tab):
    for mode in choices.MODES_ALL:
        tab.set_mode(mode)
        look = choices.layout(mode, tab._last_cmp)
        assert tab.run_bar.run.text() == look.run_text, mode
        assert tab.cmp_card.isVisibleTo(tab) == (look.section == "compare")
        assert tab.s4_card.isVisibleTo(tab) == (look.section == "s4")
        assert tab.as_card.isVisibleTo(tab) == (look.section == "assoc")
        assert tab.tv_card.isVisibleTo(tab) == (look.section == "tovr")
        assert tab.fmt.isVisibleTo(tab) == look.formats
        if look.section == "compare":
            assert tab.cmp_labels["a"].text() == choices.SIDES[mode][0]
            assert tab.cmp_boxes["a"].browse.text() == ("Add..." if look.multi[0] else "Browse...")
            assert tab.pax.isVisibleTo(tab) == look.pax and tab.hl.isVisibleTo(tab) == look.highlight
    tab.set_mode("timetables")
    tab.cmp_boxes["a"].set_text("prints.pdf")
    tab.set_mode("lists")                                  # a file the comparison does not take is let go
    assert tab.cmp_boxes["a"].text() == ""


def test_dropped_files_go_where_they_belong(tab, qtbot, tmp_path):
    for name in ("plan.xml", "s4.pdf", "gtr.vpt", "tracker.xlsx"):
        (tmp_path / name).write_text("x")
    tab.take_files([str(tmp_path / "plan.xml"), str(tmp_path / "gtr.vpt")], None)
    assert tab.mode() == choices.S4 and tab.s4_boxes["xml"].text() == str(tmp_path / "plan.xml")
    assert tab.s4_boxes["vpt"].text() == str(tmp_path / "gtr.vpt")
    tab.take_files([str(tmp_path / "tracker.xlsx"), str(tmp_path / "plan.xml")], None)
    assert tab.mode() == choices.ASSOC and tab.as_boxes["base"].text() == str(tmp_path / "tracker.xlsx")
    tab.set_mode("timetables")
    (tmp_path / "notes.txt").write_text("x")
    tab.take_files([str(tmp_path / "notes.txt")], None)
    assert _said(tab).startswith(choices.FILES_DROP) and not tab.said          # (in the result bar, not a box)


def test_saved_settings_round_trip_and_clear(tab, tmp_path):
    tab.set_mode("prints")
    tab.cmp_boxes["a"].set_text("C:/a.pdf ; C:/b.pdf")
    tab.out_name.setText("Mine")
    tab.pax.setChecked(True)
    state = tab.get_state()
    assert state["mode"] == "prints" and state["passenger_only"] and choices.files_in_state(state)[:2] == \
        ["C:/a.pdf", "C:/b.pdf"]
    tab.set_mode("lists")
    tab.set_state(state)
    assert tab.mode() == "prints" and tab.cmp_boxes["a"].text() == "C:/a.pdf ; C:/b.pdf" and tab.pax.isChecked()
    tab.clear_inputs()
    assert tab.cmp_boxes["a"].text() == "" and tab.out_name.text() == "" and tab.pax.isChecked()
    assert os.path.isfile(choices.settings_path())                   # timetable.json, the app's own


def _outputs(d):
    import test_outputs
    return {n: test_outputs._values(os.path.join(d, n)) for n in sorted(os.listdir(d)) if n.endswith(".xlsx")}


def _run(tab, qtbot):
    tab.run()
    qtbot.waitUntil(lambda: not tab.running, timeout=120000)
    assert tab.outputs, (tab.said, tab.log.toPlainText())


def test_the_files_are_the_same_as_the_engines_give(tab, qtbot, tmp_path):
    """Owner's parity rule: the Qt tab's files are the same, cell for cell (stamps aside), as the engines'."""
    import test_associations as ta
    import test_timetable as tt
    from rstools.docexport import Section, write_docx, write_pdf
    from rstools.timetable.engine import run as run_compare
    d = str(tmp_path / "in")
    os.makedirs(d)
    # a timetable check
    g_path, n_path = tt._books(d)
    qt_out, direct_out = str(tmp_path / "qt1"), str(tmp_path / "direct1")
    os.makedirs(qt_out)
    os.makedirs(direct_out)
    tab.set_mode("timetables")
    tab.cmp_boxes["a"].set_text(g_path)
    tab.cmp_boxes["b"].set_text(n_path)
    tab.out_dir.set_text(qt_out)
    _run(tab, qtbot)
    run_compare("timetables", [g_path], [n_path], direct_out)
    assert _outputs(qt_out) == _outputs(direct_out) and _outputs(qt_out)
    # two sets of train prints
    rows = [["Brighton (BTN)", "", "0500", "4"], ["Gatwick Airport", "0526", "0527", "5"],
            ["London Bridge", "0553", "", "6"]]
    a, b = os.path.join(d, "old.docx"), os.path.join(d, "new.pdf")
    write_docx(a, "Prints", [Section("Train 1A00  UID C12340  SX", ["Location", "Arr", "Dep", "Plat"], rows)])
    rows[1] = ["Gatwick Airport", "0528", "0529", "5"]
    write_pdf(b, "Prints", [Section("Train 1A00  UID C12340  SX", ["Location", "Arr", "Dep", "Plat"], rows)])
    qt_out, direct_out = str(tmp_path / "qt2"), str(tmp_path / "direct2")
    os.makedirs(qt_out)
    os.makedirs(direct_out)
    tab.set_mode("prints")
    tab.cmp_boxes["a"].set_text(a)
    tab.cmp_boxes["b"].set_text(b)
    tab.out_dir.set_text(qt_out)
    _run(tab, qtbot)
    run_compare("prints", [a], [b], direct_out)
    assert _outputs(qt_out) == _outputs(direct_out) and _outputs(qt_out)
    # the associations check
    from rstools.associations.engine import run as run_assoc
    x, v, base = os.path.join(d, "plan.xml"), os.path.join(d, "plan.vpt"), os.path.join(d, "tracker.xlsx")
    ta.world(x)
    ta.write_vpt(v)
    ta.write_tracker(base)
    qt_out, direct_out = str(tmp_path / "qt3"), str(tmp_path / "direct3")
    os.makedirs(qt_out)
    os.makedirs(direct_out)
    tab.set_mode(choices.ASSOC)
    for key, path in (("base", base), ("xml", x), ("vpt", v)):
        tab.as_boxes[key].set_text(path)
    tab.out_dir.set_text(qt_out)
    _run(tab, qtbot)
    from rstools.naming import output_stem
    run_assoc(base, x, v, direct_out, output_stem(""))
    assert _outputs(qt_out) == _outputs(direct_out) and _outputs(qt_out)


def _pdf_notes(d):
    """{name: the notes of its highlights} of every PDF in folder d (the highlighted copies)."""
    import pypdf
    return {n: [str(a.get_object()["/Contents"]) for pg in pypdf.PdfReader(os.path.join(d, n)).pages
                for a in pg.get("/Annots", [])]
            for n in sorted(os.listdir(d)) if n.endswith(".pdf")}


def _train_list(path, version):
    """An Attune train list (tests/test_timetable.py's test_train_lists): the second retimes, reclasses, drops and
    adds a train."""
    import datetime as dt
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Attune export"])
    ws.append(["Headcode", "UID", "Days", "Origin", "Origin Dep", "Destination", "Class"])
    for i in range(5):
        dep = dt.time(6, 10 * i + (3 if version == 2 and i == 1 else 0))
        if not (version == 2 and i == 4):
            ws.append([f"1A0{i}", f"C1000{i}", "SX", "Brighton", dep, "Bedford",
                       377 if i != 2 or version == 1 else 700])
    if version == 2:
        ws.append(["2B00", "D20000", "SO", "Horsham", "07:15", "Victoria", 377])
    wb.save(path)


def test_every_comparison_gives_the_same_files_as_its_engine(tab, qtbot, tmp_path):
    """Owner's parity rule for the comparisons the first parity test leaves out: a print or a train list against a
    timetable, two train lists, two sets of Section 4 or TPR PDFs (with their highlighted copies) and the TPR check,
    each through the Qt tab and straight through rstools.timetable.engine.run, give the same files, cell for cell."""
    pytest.importorskip("reportlab")
    import openpyxl
    import test_timetable as tt
    from rstools.naming import output_stem
    from rstools.timetable.engine import run as run_compare
    d = str(tmp_path / "in")
    os.makedirs(d)
    pdf, tt_wrong = os.path.join(d, "print.pdf"), os.path.join(d, "wrong.xlsx")
    tt.write_attune_pdf(pdf)
    tt._gtr_from(tt.ATTUNE[:1], tt_wrong, lambda n, s, r, v: {("East Croydon", "dep"): "0621",
                                                            ("Haywards Heath", "arr"): ""}.get((s, r), v))
    lst = os.path.join(d, "list.xlsx")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["TrainID", "SignalID", "Days Pattern", "Origin Loc", "Origin Time", "Destination Loc",
               "Destination Time"])
    ws.append(["1H05BS", "1H05", "SX", "Brighton", "05:37", "London Victoria", "06:37"])
    ws.append(["5H07BV", "5H07", "FSX", "Brighton", "07:00", "Lovers Walk", "07:05"])
    ws.append(["1H09BS", "1H09", "SX", "Brighton", "06:40", "London Victoria", "07:40"])
    wb.save(lst)
    l1, l2 = os.path.join(d, "l1.xlsx"), os.path.join(d, "l2.xlsx")
    _train_list(l1, 1)
    _train_list(l2, 2)
    docs = tt.write_rule_docs(d)
    xml = os.path.join(d, "s4plan.xml")
    tt.write_s4_xml(xml)
    runs = [("print_tt", [pdf], [tt_wrong], {}), ("print_tt", [lst], [tt_wrong], {}), ("lists", [l1], [l2], {}),
            ("s4docs", [docs["s4_old"]], [docs["s4_new"]], {"highlight_pdfs": True}),
            ("tprs", [docs["tpr_old"]], [docs["tpr_new"]], {"highlight_pdfs": True}),
            ("tprcheck", [xml], [docs["tpr_new"]], {})]
    for i, (mode, first, second, more) in enumerate(runs):
        qt_out, direct_out = str(tmp_path / f"qt{i}"), str(tmp_path / f"direct{i}")
        os.makedirs(qt_out)
        os.makedirs(direct_out)
        tab.set_mode(mode)
        tab.cmp_boxes["a"].set_text(choices.SEP.join(first))
        tab.cmp_boxes["b"].set_text(choices.SEP.join(second))
        if mode in ("s4docs", "tprs"):
            tab.hl.setChecked(bool(more.get("highlight_pdfs")))
        tab.out_dir.set_text(qt_out)
        _run(tab, qtbot)
        run_compare(mode, first, second, direct_out, output_stem(""), highlight_pdfs=bool(more.get("highlight_pdfs")))
        assert sorted(os.listdir(qt_out)) == sorted(os.listdir(direct_out)), mode
        assert _outputs(qt_out) == _outputs(direct_out) and _outputs(qt_out), mode
        assert _pdf_notes(qt_out) == _pdf_notes(direct_out), mode
        if more.get("highlight_pdfs"):
            assert len(_pdf_notes(qt_out)) == 2 and all(_pdf_notes(qt_out).values()), mode
        tab.clear_inputs()


def test_the_delay_check_between_two_stations_gives_the_same_file_as_its_engine(tab, qtbot, monkeypatch, tmp_path):
    """The delay check between two stations through the Qt tab and straight through its engine, both asking the
    made-up HSP of tests/test_hsp_running.py: the same file, cell for cell."""
    import test_hsp_running as tr
    from rstools.livefeed import account, delays
    from rstools.naming import output_stem
    qt_out, direct_out = str(tmp_path / "qt"), str(tmp_path / "direct")
    os.makedirs(qt_out)
    os.makedirs(direct_out)
    _stations(tab, dl_from="btn", dl_to="London Victoria (VIC)", dl_t1="0700", dl_t2="08:00", dl_tocs="gx")
    tab.dl_dwells.setChecked(True)
    tab.dl_runs.setChecked(True)
    tab.out_dir.set_text(qt_out)
    monkeypatch.setattr(account, "hsp_key", lambda *a: "k")
    real = delays.run
    monkeypatch.setattr(delays, "run", lambda *a, **k: real(*a, **k, opener=tr.fake([])))
    _run(tab, qtbot)
    real(tr.query(tocs=("GX",), dwells=True, every_run=True), direct_out, output_stem(""), "k", opener=tr.fake([]))
    assert sorted(os.listdir(qt_out)) == sorted(os.listdir(direct_out))
    assert _outputs(qt_out) == _outputs(direct_out) and _outputs(qt_out)


def test_platforms_used_is_offered_with_live_records_and_an_xml(tab):
    """The delay check's Platforms option (5.0.53) shows only where Live records and an XML are read, and is kept."""
    tab.set_mode(choices.DELAYS)
    tab.set_state({**tab.get_state(), "dl_by": "xml", "dl_source": "both", "dl_plats": True})
    assert tab.dl_plats.isVisibleTo(tab) and tab.dl_plats.isChecked() and tab.dl_plats.toolTip()
    tab.set_state({**tab.get_state(), "dl_source": "hsp"})
    assert not tab.dl_plats.isVisibleTo(tab)
    _stations(tab)
    assert not tab.dl_plats.isVisibleTo(tab) and tab.get_state()["dl_plats"] is True


def test_the_tovr_sheet_is_the_same_as_its_engine_gives(tab, qtbot, tmp_path):
    pytest.importorskip("reportlab")
    import test_tovr as tt
    from rstools.naming import output_stem
    from rstools.timetable.tovr import run as run_tovr
    tt.make_smoke(str(tmp_path / "in"))
    pdf, vpt = str(tmp_path / "in" / "changes.pdf"), str(tmp_path / "in" / "changes.vpt")
    qt_out, direct_out = str(tmp_path / "qt"), str(tmp_path / "direct")
    os.makedirs(qt_out)
    os.makedirs(direct_out)
    tab.set_mode(choices.TOVR)
    tab.take_files([pdf, vpt])                             # (dropped while the task is shown: its own boxes)
    assert tab.tv_boxes["report"].text() == pdf and tab.tv_boxes["vpt"].text() == vpt
    assert tab.out_name.placeholderText() == "changes \u2013 Changes sheet"
    tab.out_dir.set_text(qt_out)
    _run(tab, qtbot)
    run_tovr(pdf, vpt, direct_out, output_stem(""))
    assert _outputs(qt_out) == _outputs(direct_out) and _outputs(qt_out)
    assert "5D40XX FSX 23.02 is not in the VPT" in tab.log.toPlainText()
    # added to a tracker, standard-hour changes merged
    tracker = tt._tracker(tmp_path / "in" / "tracker.xlsx")
    qt2, direct2 = str(tmp_path / "qt2"), str(tmp_path / "direct2")
    os.makedirs(qt2)
    os.makedirs(direct2)
    tab.take_files([tracker])
    tab.tv_merge.setChecked(True)
    assert tab.tv_boxes["tracker"].text() == tracker and tab.out_name.placeholderText() == "tracker \u2013 updated"
    tab.out_dir.set_text(qt2)
    _run(tab, qtbot)
    run_tovr(pdf, vpt, direct2, output_stem(""), tracker=tracker, merge=True)
    assert _outputs(qt2) == _outputs(direct2) and _outputs(qt2)


def test_the_changes_sheets_notes_xml_and_list_are_the_same_as_its_engine_gives(tab, qtbot, tmp_path):
    """Read the report, type a note beside a row, untick an operator and check a list: the file is the engine's
    given the same choices."""
    pytest.importorskip("reportlab")
    import test_tovr as tt
    from rstools.naming import output_stem
    from rstools.timetable.tovr import run as run_tovr
    tt.make_smoke(str(tmp_path / "in"))
    pdf, vpt = str(tmp_path / "in" / "changes.pdf"), str(tmp_path / "in" / "changes.vpt")
    xml = tt._op_xml(tmp_path / "in" / "plan.xml")
    qt_out, direct_out = str(tmp_path / "qt"), str(tmp_path / "direct")
    os.makedirs(qt_out)
    os.makedirs(direct_out)
    tab.set_mode(choices.TOVR)
    assert tab.tv_review.isVisibleTo(tab) and not tab.tv_table.isVisibleTo(tab)
    tab.take_files([pdf, xml])
    tab.take_files([vpt], "tv_trains")                     # (dropped on its own box: the list, not the plan's VPT)
    assert tab.tv_boxes["xml"].text() == xml and tab.tv_boxes["trains"].text() == vpt
    assert not tab.tv_boxes["vpt"].text()
    tab.tv_ops["Thameslink"].setChecked(False)
    tab.tv_other.setText("Bid 5")
    tab.read_report()
    qtbot.waitUntil(lambda: not tab.running, timeout=120000)
    table = tab.tv_table
    assert tab.tv_table.isVisibleTo(tab) and table.rowCount() == len(tab._tv_keys) > 0
    tids = [table.item(n, 0).text() for n in range(table.rowCount())]
    assert "1H80XX" not in tids and "1A10XX" in tids
    n = tids.index("1A10XX")
    assert not table.item(n, 0).flags() & Qt.ItemFlag.ItemIsEditable
    table.item(n, 4).setText("Driver request")
    assert tab.notes() == {tab._tv_keys[n]: "Driver request"}
    assert "in the list to check" in tab.log.toPlainText()
    tab.read_report()                                      # (read again: the note is kept for its row)
    qtbot.waitUntil(lambda: not tab.running, timeout=120000)
    assert tab.notes() == {tab._tv_keys[n]: "Driver request"}
    tab.out_dir.set_text(qt_out)
    _run(tab, qtbot)
    run_tovr(pdf, "", direct_out, output_stem(""), other="Bid 5", xml=xml,
             operators=["Southern", "Gatwick Express", "Great Northern"], notes={tab._tv_keys[n]: "Driver request"},
             trains=vpt)
    assert _outputs(qt_out) == _outputs(direct_out) and _outputs(qt_out)
    assert choices.from_settings(choices.settings_of(tab._state()))["tv_ops"] == ("Southern, Gatwick Express, "
                                                                                  "Great Northern")


def test_the_review_table_rewords_leaves_off_keeps_its_choices_and_uses_the_previous_plan(tab, qtbot, tmp_path):
    """Reword an alteration, tick Leave off and add the previous plan: the file is the engine's given the same
    choices, and the choices are there again when the report is read in a fresh tab."""
    pytest.importorskip("reportlab")
    import test_tovr as tt
    from rstools.naming import output_stem
    from rstools.timetable import tovr
    folder = tmp_path / "in"
    folder.mkdir()
    pdf = tt.write_report(folder / "changes.pdf")
    now, old = tt.write_vpt(folder / "now.vpt"), tt.write_vpt(folder / "old.vpt")
    xml = tt._op_xml(folder / "plan.xml")
    qt_out, direct_out = str(tmp_path / "qt"), str(tmp_path / "direct")
    os.makedirs(qt_out)
    os.makedirs(direct_out)
    tab.set_mode(choices.TOVR)
    tab.take_files([pdf, now, xml])
    tab.take_files([old], "tv_previous")
    assert tab.tv_boxes["previous"].text() == old and tab.tv_boxes["vpt"].text() == now
    tab.tv_opcol.setChecked(True)
    tab.read_report()
    qtbot.waitUntil(lambda: not tab.running, timeout=120000)
    table = tab.tv_table
    assert table.columnCount() == len(choices.TOVR_NOTES_HEADINGS)
    tids = [table.item(n, 0).text() for n in range(table.rowCount())]
    a, h = tids.index("1A10XX"), tids.index("1H80XX")
    assert table.item(h, 5).text() == "The same as the previous plan"
    assert not table.item(h, 5).flags() & Qt.ItemFlag.ItemIsEditable
    assert table.item(a, 3).flags() & Qt.ItemFlag.ItemIsEditable
    table.item(a, 3).setText("Victoria platform 12")
    table.item(h, choices.TOVR_LEAVE_COL).setCheckState(Qt.CheckState.Checked)
    key_a, key_h = tab._tv_keys[a], tab._tv_keys[h]
    assert tab.edits() == {key_a: "Victoria platform 12"} and tab.leave() == [key_h]
    assert tovr.load_review(pdf)[key_h]["leave"] is True                    # (kept as it is ticked)
    tab.out_dir.set_text(qt_out)
    _run(tab, qtbot)
    tovr.run(pdf, now, direct_out, output_stem(""), xml=xml, previous=[old], operator_column=True,
             edits={key_a: "Victoria platform 12"}, leave=[key_h])
    assert _outputs(qt_out) == _outputs(direct_out) and _outputs(qt_out)
    tab._tv_report = ""                                     # (as a fresh window: only what was kept)
    tab.read_report()
    qtbot.waitUntil(lambda: not tab.running, timeout=120000)
    assert tab.edits() == {key_a: "Victoria platform 12"} and tab.leave() == [key_h]


def test_a_run_needs_its_files(tab):
    tab.set_mode("timetables")
    tab.run()
    assert _said(tab) == "Choose the GTR timetable." and not tab.running and not tab.said
    tab.set_mode(choices.S4)
    tab.run()
    assert _said(tab) == "Choose the Attune XML."


def test_the_section4_check_gives_the_same_file_as_its_engine(tab, qtbot, tmp_path):
    import test_associations as ta
    from rstools.naming import output_stem
    from rstools.timetable.section4 import run_check
    d = str(tmp_path / "in")
    os.makedirs(d)
    x = os.path.join(d, "plan.xml")
    ta.world(x)
    qt_out, direct_out = str(tmp_path / "qt"), str(tmp_path / "direct")
    os.makedirs(qt_out)
    os.makedirs(direct_out)
    tab.set_mode(choices.S4)
    tab.s4_boxes["xml"].set_text(x)                      # no PDFs: the built-in rule set (Settings > Section 4 rules)
    tab.out_dir.set_text(qt_out)
    assert "rule set" in tab.rule_note.text()
    _run(tab, qtbot)
    run_check(x, [], direct_out, output_stem(""), "xlsx")
    assert _outputs(qt_out) == _outputs(direct_out) and _outputs(qt_out)


def test_file_dialogs_start_in_the_files_folder_and_name_what_they_take(tab, monkeypatch, tmp_path):
    """Browse opens in the folder of the file the box holds (the associations boxes too), a box that takes several
    files says so in its dialog's title and in its empty text (the user run's T11 and T14)."""
    from PySide6.QtWidgets import QFileDialog
    asked = []
    monkeypatch.setattr(QFileDialog, "getOpenFileNames",
                        staticmethod(lambda parent, title, start, filters: asked.append((title, start)) or ([], "")))
    monkeypatch.setattr(QFileDialog, "getOpenFileName",
                        staticmethod(lambda parent, title, start, filters: asked.append((title, start)) or ("", "")))
    one, two = tmp_path / "pdfs", tmp_path / "trackers"
    one.mkdir()
    two.mkdir()
    (one / "old.pdf").write_text("x")
    (two / "tracker.xlsx").write_text("x")
    tab.set_mode("s4docs")
    assert tab.cmp_boxes["a"].edit.placeholderText() == "Drop files here"
    tab.cmp_boxes["a"].set_text(str(one / "old.pdf"))
    tab.cmp_boxes["a"].browse.click()
    assert asked[-1] == ("Choose the original Section 4 PDFs", str(one))
    tab.set_mode("tprcheck")
    assert tab.cmp_boxes["a"].edit.placeholderText() == "Drop a file here"
    tab.set_mode(choices.ASSOC)
    tab.as_boxes["base"].set_text(str(two / "tracker.xlsx"))
    tab.as_boxes["base"].browse.click()
    assert asked[-1] == ("Choose the associations tracker", str(two))


def test_the_tpr_check_logs_its_warnings_and_says_what_it_found(tab, qtbot, monkeypatch, tmp_path):
    """The result's 'warnings - see the log' are in the log, and the result says what the check found, not
    'differences' (the user run's T2 and T3)."""
    import rstools.timetable.engine as engine
    from rstools.timetable import tprcheck as T
    b = T.Breach("Headway", 0, "Alpha to Beta", ("AAA", "BBB"), "1A02XX", "1A00XX", 240, 5.0, 4.0, "rule", "TPR")
    monkeypatch.setattr(engine, "compare_files",
                        lambda *a, **k: T.TPRResult([b], [], ["SO1 X - Y"], [], 2, 0, ["'k.pdf' read badly."]))
    xml, pdf = tmp_path / "plan.xml", tmp_path / "route.pdf"
    xml.write_text("x")
    pdf.write_text("x")
    tab.set_mode("tprcheck")
    tab.cmp_boxes["a"].set_text(str(xml))
    tab.cmp_boxes["b"].set_text(str(pdf))
    tab.out_dir.set_text(str(tmp_path))
    _run(tab, qtbot)
    log = tab.log.toPlainText()
    assert "Warning: 'k.pdf' read badly." in log
    assert "Warning: 1 headway is at places not in the XML, so it was not checked" in log
    shown = tab.action_bar.result.text.text()
    assert "1 headway closer than the rules." in shown and "2 warnings, listed under Details." in shown
    assert "differences" not in shown


def test_two_stations_ask_for_the_key_then_run_with_a_made_up_hsp(tab, qtbot, monkeypatch, tmp_path):
    import test_hsp_running as tr
    from rstools.livefeed import account, delays
    _stations(tab, dl_from="btn", dl_to="VIC", dl_t1="0700", dl_t2="0800", dl_tocs="GX")
    row = tab._dl_form.label
    assert tab.dl_card.isVisibleTo(tab) and not tab.cmp_card.isVisibleTo(tab) and not tab.fmt.isVisibleTo(tab)
    shown = {k for k in ("dl_xml", "dl_trains", "dl_source", "dl_ops", "dl_second", "dl_from", "dl_to", "dl_times",
                         "dl_tocs", "dl_hsp") if row(k).isVisibleTo(tab)}
    assert shown == {"dl_from", "dl_to", "dl_times", "dl_tocs", "dl_hsp"} and not tab.dl_compare.isVisibleTo(tab)
    state = tab.get_state()
    tab.set_mode("timetables")
    tab.set_state(state)
    assert tab.mode() == choices.DELAYS and tab.dl_dates["dl_d2"].text() == "03/11/2026"
    assert tab.dl_by.value() == "stations" and tab.dl_boxes["dl_from"].text() == "btn"
    tab.out_dir.set_text(str(tmp_path))
    monkeypatch.setattr(account, "hsp_key", lambda *a: "")
    tab.run()
    assert "Settings > Accounts and keys" in _said(tab) and not tab.running
    assert [b.text() for b in tab.action_bar.result.buttons] == ["Open Settings..."]
    monkeypatch.setattr(account, "hsp_key", lambda *a: "k")
    real = delays.run
    monkeypatch.setattr(delays, "run", lambda *a, **k: real(*a, **k, opener=tr.fake([])))
    _run(tab, qtbot)
    assert os.path.basename(tab.outputs[0]).startswith("Delays BTN to VIC ")
    shown = tab.action_bar.result.text.text()
    assert "ended part way" not in shown and "Warning:" not in tab.log.toPlainText()
    tab.fill_boxes({"dl_xml": "C:/plans/a.xml"})                 # (an XML for the check: its trains, not the stations')
    assert tab.dl_by.value() == "xml" and row("dl_xml").isVisibleTo(tab) and not row("dl_from").isVisibleTo(tab)


def test_two_stations_explain_an_empty_day_choice_and_a_query_cut_short(tab, qtbot, monkeypatch, tmp_path):
    """Audit 4: a weekday range with Saturdays chosen says so before HSP is asked; a query HSP is lost from part
    way keeps the runs read and says how many were not."""
    import test_hsp_running as tr
    from rstools.livefeed import account, delays, hsp
    monkeypatch.setattr(hsp, "WORKERS", 1)                    # (one at a time: the first run is read before the rest)
    _stations(tab, dl_from="BTN", dl_to="VIC", dl_t1="0700", dl_t2="0800", dl_tocs="")
    tab.out_dir.set_text(str(tmp_path))
    monkeypatch.setattr(account, "hsp_key", lambda *a: "k")
    asked = []
    real = delays.run
    monkeypatch.setattr(delays, "run", lambda *a, **k: asked.append(a) or real(*a, **k,
                                                                                 opener=tr.lost_after_first(monkeypatch)))
    tab.dl_days.set_chosen(["5"])
    tab.run()
    assert _said(tab) == "There is no Saturday between those dates." and not tab.running and not asked
    tab.dl_days.set_chosen(list("01234"))
    _run(tab, qtbot)
    shown = tab.action_bar.result.text.text()
    assert "The query to HSP ended part way, so 3 runs were not read" in shown
    assert "Warning: The query to HSP ended part way" in tab.log.toPlainText()


def test_the_delay_check_gives_the_same_file_as_its_engine(tab, qtbot, monkeypatch, tmp_path):
    """Check delays for chosen services through the Qt tab and straight through rstools.livefeed.delays.run, both
    reading the made-up trains and Live records of tests/test_delay_check.py: the same file, cell for cell. Without the
    HSP key the tab asks for Live records only."""
    import test_delay_check as td
    from PySide6.QtCore import QDate
    from rstools import stationbook
    from rstools.livefeed import account, delays
    records = tmp_path / "records"
    records.mkdir()
    td.keep(str(records), td.DAY, td.live_rows())
    xml = tmp_path / "plan.xml"
    xml.write_text("<x/>")
    monkeypatch.setattr(stationbook, "read_plan", lambda path: td.base())
    real = delays.run
    monkeypatch.setattr(delays, "run", lambda *a, **k: real(*a, **k, records=str(records)))
    monkeypatch.setattr(account, "hsp_key", lambda *a: "")
    qt_out, direct_out = str(tmp_path / "qt"), str(tmp_path / "direct")
    os.makedirs(qt_out)
    os.makedirs(direct_out)
    tab.set_mode(choices.DELAYS)
    assert tab.dl_card.isVisibleTo(tab) and not tab.cmp_card.isVisibleTo(tab)
    assert tab.run_bar.run.text() == "Check delays"
    tab.dl_xml.set_text(str(xml))
    tab.dl_trains.setText("1F23")
    for key in ("dl_d1", "dl_d2"):
        tab.dl_dates[key].setDate(QDate(2026, 11, 2))
    tab.dl_sections.setChecked(True)
    tab.out_dir.set_text(qt_out)
    tab.run()
    assert "Settings > Accounts and keys" in _said(tab) and not tab.running
    tab.dl_source.buttons["live"].click()
    assert not tab._dl_form.label("dl_hsp").isVisibleTo(tab)
    _run(tab, qtbot)
    assert "1 train, 1 run; PPM 100.0%." in tab.action_bar.result.text.text()
    real(delays.Query(str(xml), "1F23", td.DAY, td.DAY, source="live", sections=True), direct_out,
         records=str(records))
    assert sorted(os.listdir(qt_out)) == sorted(os.listdir(direct_out))
    assert _outputs(qt_out) == _outputs(direct_out) and _outputs(qt_out)
    state = tab.get_state()
    tab.set_mode("timetables")
    tab.set_state(state)
    assert tab.mode() == choices.DELAYS and tab.dl_trains.text() == "1F23" and tab.dl_sections.isChecked()
    assert tab.dl_source.value() == "live"
    tab.dl_ops.set_chosen(["TLGN"])
    state = tab.get_state()
    tab.dl_ops.set_chosen([])
    tab.set_state(state)
    assert tab.dl_ops.chosen() == ["TLGN"] and choices.delays_query(tab._state()).operators == ("TLGN",)


def _doc_text(path):
    """A Word file's text, its Created line left out."""
    import re
    import zipfile
    with zipfile.ZipFile(path) as z:
        doc = z.read("word/document.xml").decode()
    return [t for t in re.findall(r"<w:t[^>]*>(.*?)</w:t>", doc) if not t.startswith("Created ")]


def test_the_change_summary_gives_the_same_document_as_its_engine(tab, qtbot, tmp_path):
    """Summarise the changes between two timetables through the Qt tab and straight through
    rstools.changesummary.run, from the made-up XMLs of tests/test_changesummary.py: the same document. One side's
    TPRs alone is refused before anything is read; XMLs dropped on the page go to the old timetable, then the new."""
    import test_changesummary as tc
    from rstools import changesummary
    old, new = tc.write_pair(str(tmp_path / "in"))
    qt_out, direct_out = str(tmp_path / "qt"), str(tmp_path / "direct")
    os.makedirs(qt_out)
    os.makedirs(direct_out)
    tab.set_mode(choices.CHANGES)
    assert tab.cs_card.isVisibleTo(tab) and not tab.cmp_card.isVisibleTo(tab)
    assert tab.run_bar.run.text() == "Summarise changes"
    tab._take_found([old], None)
    tab._take_found([new], None)
    assert tab.cs_boxes["old"].text() == old and tab.cs_boxes["new"].text() == new
    pdf = tmp_path / "t.pdf"
    pdf.write_text("x")
    tab.cs_boxes["old_tprs"].set_text(str(pdf))
    tab.run()
    assert "Give the TPRs of both timetables, or of neither." in _said(tab) and not tab.running
    tab.cs_boxes["old_tprs"].set_text("")
    tab.cs_real.setChecked(False)
    tab.out_dir.set_text(qt_out)
    _run(tab, qtbot)
    assert "2 groups of changes found (3 trains)" in tab.action_bar.result.text.text()
    changesummary.run([old], [new], direct_out, real=False)
    assert sorted(os.listdir(qt_out)) == sorted(os.listdir(direct_out)) == ["Change summary – old to new.docx"]
    name = "Change summary – old to new.docx"
    assert _doc_text(os.path.join(qt_out, name)) == _doc_text(os.path.join(direct_out, name))
    state = tab.get_state()
    tab.set_mode("timetables")
    tab.set_state(state)
    assert tab.mode() == choices.CHANGES and tab.cs_boxes["new"].text() == new and not tab.cs_real.isChecked()
    assert not tab.cs_put_away.isEnabled() and not tab.cs_put_away.isChecked()
    tab.cs_crew.setChecked(True)                         # the changes for crew too: no crew prints read here
    assert tab.cs_put_away.isEnabled()
    tab.cs_put_away.setChecked(True)
    state = tab.get_state()
    tab.set_mode("timetables")
    tab.set_state(state)
    assert tab.cs_crew.isChecked() and tab.cs_put_away.isChecked()
    crew_out = tmp_path / "crew"
    crew_out.mkdir()
    tab.out_dir.set_text(str(crew_out))
    _run(tab, qtbot)
    assert os.listdir(crew_out) == [name]
    assert "The changes for crew were not saved: No crew prints have been read" in _said(tab)


def test_the_change_check_gives_the_same_document_as_its_engine(tab, qtbot, monkeypatch, tmp_path):
    """Check whether timetable changes worked through the Qt tab and straight through rstools.changecheck.run, from
    a filled-in summary of the made-up XMLs (tests/test_changecheck.py) and Live records only: the same document.
    Dates the wrong way round are refused before anything is read; a summary and XMLs dropped on the page go to
    their boxes, the first XML to the old timetable."""
    import datetime as dt
    from PySide6.QtCore import QDate
    import test_changecheck as tcc
    from rstools import changecheck
    from rstools.livefeed import account
    monkeypatch.setattr(account, "hsp_key", lambda *a: "")
    filled, old, new = tcc.filled_summary(str(tmp_path / "in"))
    qt_out, direct_out = str(tmp_path / "qt"), str(tmp_path / "direct")
    os.makedirs(qt_out)
    os.makedirs(direct_out)
    tab.set_mode(choices.CHECK)
    assert tab.cc_card.isVisibleTo(tab) and not tab.cmp_card.isVisibleTo(tab)
    assert tab.run_bar.run.text() == "Check the changes worked"
    tab._take_found([filled, old], None)
    tab._take_found([new], None)
    assert tab.cc_boxes["summary"].text() == filled and tab.cc_boxes["old"].text() == old
    assert tab.cc_boxes["new"].text() == new
    dates = {"cc_b1": "07/09/2026", "cc_b2": "30/10/2026", "cc_a1": "02/11/2026", "cc_a2": "11/12/2026"}
    for key, text in {**dates, "cc_a1": "01/09/2026"}.items():
        tab.cc_dates[key].setDate(QDate.fromString(text, "dd/MM/yyyy"))
    tab.cc_source.set_chosen(["live"])
    tab.run()
    assert "The after range must start after the before range ends." in _said(tab) and not tab.running
    tab.cc_dates["cc_a1"].setDate(QDate.fromString(dates["cc_a1"], "dd/MM/yyyy"))
    tab.cc_source.set_chosen(["both"])
    tab.run()
    assert "Add your Rail Data Marketplace key" in _said(tab) and not tab.running
    tab.cc_source.set_chosen(["live"])
    tab.out_dir.set_text(qt_out)
    _run(tab, qtbot)
    assert "1 reason checked (not enough data yet 1)." in tab.action_bar.result.text.text()
    periods = changecheck.Periods((dt.date(2026, 9, 7), dt.date(2026, 10, 30)),
                                  (dt.date(2026, 11, 2), dt.date(2026, 12, 11)))
    changecheck.run(filled, [old], [new], periods, direct_out, source="live")
    name = "Did the changes work – filled.docx"
    assert sorted(os.listdir(qt_out)) == sorted(os.listdir(direct_out)) == [name]
    assert _doc_text(os.path.join(qt_out, name)) == _doc_text(os.path.join(direct_out, name))
    state = tab.get_state()
    tab.set_mode("timetables")
    tab.set_state(state)
    assert tab.mode() == choices.CHECK and tab.cc_boxes["new"].text() == new
    assert tab.cc_dates["cc_b1"].date().toString("dd/MM/yyyy") == "07/09/2026"
    assert tab.cc_source.value() == "live"


def _book_values(path):
    """A workbook's cells, sheet by sheet (a Created line left out, and the time in a Made line: the two are made a
    moment apart, so in different minutes now and then)."""
    import test_outputs
    return {name: [[v for v in row if not (isinstance(v, str) and v.startswith("Created "))] for row in rows]
            for name, rows in test_outputs._values(path).items()}


def test_the_crowding_check_gives_the_same_report_as_its_engine(tab, qtbot, monkeypatch, tmp_path):
    """Check crowding and performance through the Qt tab and straight through rstools.crowdreport.run, from the
    made-up plan and counts of tests/test_crowding.py with no real running: the page's choices make the same Query,
    and the same Word report and workbook. Running dates the wrong way round, or one that cannot be read, are
    refused before anything is read; an XML and a loading file dropped on the page go to their boxes."""
    import datetime as dt
    import test_crowding as tcr
    from rstools import crowding, crowdreport
    from rstools.livefeed import account
    for var in ("TPT_DATA_DIR", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(var, str(tmp_path / var.lower()))
    monkeypatch.setattr(account, "hsp_key", lambda *a: "")
    tcr._confirm(None)                                   # (the rules confirmed: neither run drafts them)
    xml, loads = tcr.write_plan(str(tmp_path / "in")), tcr.write_counts(str(tmp_path / "in"))
    qt_out, direct_out = str(tmp_path / "qt"), str(tmp_path / "direct")
    os.makedirs(qt_out)
    os.makedirs(direct_out)
    tab.set_mode(choices.CROWDING)
    assert tab.cr_card.isVisibleTo(tab) and not tab.cc_card.isVisibleTo(tab) and not tab.cmp_card.isVisibleTo(tab)
    assert tab.run_bar.run.text() == "Check crowding"
    assert tab.cr_source.value() == "live" and tab.cr_days.chosen() == list("01234")
    assert not tab._cr_form.label("cr_hsp").isVisibleTo(tab)
    tab.cr_source.buttons["hsp"].click()
    assert tab._cr_form.label("cr_hsp").isVisibleTo(tab)
    tab._take_found([xml, loads], None)
    assert tab.cr_boxes["xml"].text() == xml and tab.cr_boxes["loads"].text() == loads
    tab.run()
    assert "Add your Rail Data Marketplace key" in _said(tab) and not tab.running
    tab.cr_source.buttons["none"].click()
    assert not tab._cr_form.label("cr_hsp").isVisibleTo(tab)
    for first, last, words in (("17/12/2026", "14/12/2026", "wrong way round"), ("14/13/2026", "", "not a date"),
                               ("", "17/12/2026", "Type the first running date")):
        tab.cr_dates["cr_d1"].setText(first)
        tab.cr_dates["cr_d2"].setText(last)
        tab.run()
        assert words in _said(tab) and not tab.running, words
    tab.cr_dates["cr_d1"].setText("14/12/2026")
    tab.cr_dates["cr_d2"].setText("17/12/2026")
    assert choices.crowding_query(tab.get_state()).dates == (dt.date(2026, 12, 14), dt.date(2026, 12, 17))
    tab.cr_dates["cr_d1"].clear()
    tab.cr_dates["cr_d2"].clear()
    query = crowding.Query((xml,), (loads,), source="none")
    assert choices.crowding_query(tab.get_state()) == query
    assert choices.name_hint(choices.CROWDING, "", "", "", "", tab.get_state()) == "Crowding and performance – plan"
    tab.out_dir.set_text(qt_out)
    _run(tab, qtbot)
    done = crowdreport.run(query, direct_out)
    assert done.summary in tab.action_bar.result.text.text()
    names = ["Crowding and performance – plan.docx", "Crowding and performance – plan.xlsx"]
    assert sorted(os.listdir(qt_out)) == sorted(os.listdir(direct_out)) == names
    assert [os.path.basename(p) for p in tab.outputs] == names
    assert _doc_text(os.path.join(qt_out, names[0])) == _doc_text(done.path)
    assert _book_values(os.path.join(qt_out, names[1])) == _book_values(done.workbook)
    state = tab.get_state()
    tab.set_mode("timetables")
    tab.set_state(state)
    assert tab.mode() == choices.CROWDING and tab.cr_boxes["loads"].text() == loads
    assert tab.cr_source.value() == "none" and not tab._cr_form.label("cr_hsp").isVisibleTo(tab)


def test_the_robustness_check_gives_the_same_report_as_its_engine(tab, qtbot, monkeypatch, tmp_path):
    """Check how robust the plan is through the Qt tab and straight through rstools.robustreport.run, from the
    made-up plan and Live records of tests/test_robust.py: the page's choices make the same Query and the same Word
    report and workbook. The replay with HSP is refused before anything is read; the plan, a new plan and TPRs
    dropped on the page go to their boxes; the check chosen comes back with the page's state."""
    import test_robust as trb
    from rstools import robust, robustreport
    from rstools.livefeed import account
    for var in ("TPT_DATA_DIR", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(var, str(tmp_path / var.lower()))
    monkeypatch.setattr(account, "hsp_key", lambda *a: "")
    trb.make_smoke(str(tmp_path / "in"))
    here = tmp_path / "in" / "robust"
    xml, new, records = str(here / "plan.xml"), str(here / "new.xml"), str(here / "records")
    qt_out, direct_out = str(tmp_path / "qt"), str(tmp_path / "direct")
    os.makedirs(qt_out)
    os.makedirs(direct_out)
    tab.set_mode(choices.ROBUST)
    assert tab.rb_card.isVisibleTo(tab) and not tab.cr_card.isVisibleTo(tab) and not tab.cmp_card.isVisibleTo(tab)
    assert tab.run_bar.run.text() == "Check robustness"
    assert tab.rb_source.value() == "live" and tab.rb_check.value() == "turnarounds"
    assert not tab._rb_form.label("rb_hsp").isVisibleTo(tab)
    tab._take_found([xml, new], None)
    assert tab.rb_boxes["xml"].text() == xml and tab.rb_boxes["new"].text() == new
    tab.rb_check.buttons["replay"].click()
    tab.rb_source.buttons["hsp"].click()
    assert tab._rb_form.label("rb_hsp").isVisibleTo(tab)
    tab.run()
    assert "choose Live records" in _said(tab) and not tab.running
    tab.rb_source.buttons["live"].click()
    tab.rb_check.buttons["turnarounds"].click()
    tab.rb_dates["rb_d1"].setText("14/12/2026")
    tab.rb_dates["rb_d2"].setText("18/12/2026")
    query = choices.robust_query(tab.get_state())
    assert query.check == "turnarounds" and query.xmls == (xml,) and query.new_xmls == (new,)
    # (the window reads this PC's Live records; both runs are pointed at the made-up ones)
    monkeypatch.setattr(choices, "robust_query", lambda st, _q=query: robust.Query(
        _q.xmls, _q.check, _q.new_xmls, _q.weekdays, _q.source, _q.dates, records=records))
    tab.out_dir.set_text(qt_out)
    _run(tab, qtbot)
    done = robustreport.run(robust.Query(query.xmls, query.check, query.new_xmls, query.weekdays, query.source,
                                         query.dates, records=records), direct_out)
    assert done.summary in tab.action_bar.result.text.text()
    names = ["Tight unit turnarounds – plan.docx", "Tight unit turnarounds – plan.xlsx"]
    assert sorted(os.listdir(qt_out)) == sorted(os.listdir(direct_out)) == names
    assert [os.path.basename(p) for p in tab.outputs] == names
    assert _doc_text(os.path.join(qt_out, names[0])) == _doc_text(done.path)
    assert _book_values(os.path.join(qt_out, names[1])) == _book_values(done.workbook)
    state = tab.get_state()
    tab.set_mode("timetables")
    tab.set_state(state)
    assert tab.mode() == choices.ROBUST and tab.rb_boxes["new"].text() == new
    assert tab.rb_check.value() == "turnarounds" and tab.rb_dates["rb_d1"].text() == "14/12/2026"


def test_stage14_the_work_measure_gives_the_same_workbook_as_its_engine(tab, qtbot, monkeypatch, tmp_path):
    """Measure the work of each timetable change through the Qt tab and straight through rstools.workload.run, from
    the made-up timetables of tests/test_workload.py: the same workbook, cell for cell. One timetable, a weight
    that cannot be read or a period without dates is refused before anything is read; XMLs dropped on the page go
    to the timetables box."""
    import test_workload as tw
    from rstools import workload
    for var in ("TPT_DATA_DIR", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(var, str(tmp_path / var.lower()))
    (tmp_path / "in").mkdir()
    xmls = tw.three_timetables(tmp_path / "in")
    qt_out, direct_out = str(tmp_path / "qt"), str(tmp_path / "direct")
    os.makedirs(qt_out)
    os.makedirs(direct_out)
    tab.set_mode(choices.WORK)
    assert tab.wk_card.isVisibleTo(tab) and not tab.cr_card.isVisibleTo(tab) and not tab.cmp_card.isVisibleTo(tab)
    assert tab.run_bar.run.text() == "Measure work"
    tab._take_found(xmls[:1], None)
    tab.run()
    assert "two or more timetables" in _said(tab) and not tab.running
    tab._take_found(xmls[1:], None)
    assert workload.timetables(choices.work_inputs(tab.get_state())["xml"])[0].name == "May 26"
    for key, text, words in (("wk_weights", "units=2", "is not a weight"),
                             ("wk_periods", "Blockade", "is not a scheme or period"),
                             ("wk_cutoffs", "September", "is not a cut-off date")):
        tab.wk_texts[key].setText(text)
        tab.run()
        assert words in _said(tab) and not tab.running, words
        tab.wk_texts[key].clear()
    tab._take_found([tw.december_proof(tmp_path / "in")], None)
    dec = tmp_path / "in" / "Dec 26.xml"
    tw._made(dec, "2026-10-01")
    tab.wk_texts["wk_weights"].setText("trains=1, diagrams=2")
    assert not tab.wk_rework.isChecked()
    tab.wk_rework.setChecked(True)
    tab.wk_texts["wk_cutoffs"].setText("01/09/2026")
    tab.out_dir.set_text(qt_out)
    _run(tab, qtbot)
    done = workload.run(choices.work_inputs(tab.get_state())["xml"], direct_out, weights="trains=1, diagrams=2",
                        rework=True, cutoffs="01/09/2026")
    assert done.summary in tab.action_bar.result.text.text()
    name = "Timetable work – May 26 to May 27.xlsx"
    assert os.listdir(qt_out) == os.listdir(direct_out) == [name]
    assert _book_values(os.path.join(qt_out, name)) == _book_values(done.path)
    state = tab.get_state()
    tab.set_mode("timetables")
    tab.wk_rework.setChecked(False)
    tab.set_state(choices.from_saved(choices.saved_state(state), choices.defaults()))
    assert tab.mode() == choices.WORK and tab.wk_texts["wk_weights"].text() == "trains=1, diagrams=2"
    assert tab.wk_rework.isChecked() and tab.wk_texts["wk_cutoffs"].text() == "01/09/2026"


def test_rsids_filled_in_are_the_commands_own_and_the_choice_is_kept(tab, qtbot, tmp_path):
    """(5.0.89) The page's copy of the VPT and its workbook are rsid.run's own. Open opens the
    workbook only (5.0.95: Windows had nothing to open a VPT with)."""
    import test_rsid as tr
    from rstools import rsid
    qt_out, direct_out = str(tmp_path / "qt"), str(tmp_path / "direct")
    os.mkdir(qt_out)
    os.mkdir(direct_out)
    vpt = tr.fill_vpt(tmp_path / "plan.vpt")
    listed = tr.write_csv(tmp_path / "before.csv", tr.WORLD[:6])
    tab.set_mode(choices.RSID)
    tab.out_dir.set_text(qt_out)
    tab.rs_boxes["file"].set_text(listed)
    tab.rs_fill.setChecked(True)
    tab.run()
    assert "filled in on a copy of a VPT" in _said(tab) and not tab.running
    tab.rs_boxes["file"].set_text(vpt)
    tab.rs_boxes["earlier"].set_text(listed)
    _run(tab, qtbot)
    done = rsid.run(vpt, listed, direct_out, fill_in=True)
    assert sorted(os.listdir(qt_out)) == sorted(os.listdir(direct_out)) and len(tab.outputs) == 1
    names = [os.path.basename(p) for p in (done.path, done.vpt)]
    assert os.path.basename(tab.outputs[0]) == names[0] and names[1] in tab.log.toPlainText()
    assert _book_values(os.path.join(qt_out, names[0])) == _book_values(done.path)
    with open(os.path.join(qt_out, names[1]), "rb") as a, open(done.vpt, "rb") as b:
        assert a.read() == b.read()
    state = tab.get_state()
    tab.rs_fill.setChecked(False)
    tab.set_state(choices.from_saved(choices.saved_state(state), choices.defaults()))
    assert tab.rs_fill.isChecked()


def test_the_crew_reliefs_are_the_same_as_the_command_gives(tab, qtbot, monkeypatch, tmp_path):
    """List crew reliefs and their walks (5.0.51): the page's workbook is crew-reliefs' own, cell for cell, with the
    choices as the command starts with and changed; what is missing is said before anything is read."""
    import TrainPlanningTools as app
    import test_robust as tr
    from rstools.crew import compendium
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    tr.write_plan(str(tmp_path))
    plan = str(tmp_path / "plan.xml")
    tab.set_mode(choices.RELIEFS)
    assert tab.kr_card.isVisibleTo(tab) and not tab.kc_card.isVisibleTo(tab) and not tab.cmp_card.isVisibleTo(tab)
    tab.run()
    assert "Choose the Attune XML" in _said(tab) and not tab.running
    tab._take_found([str(tmp_path / "print.docx")], None)
    assert _said(tab).startswith(choices.KR_DROP)
    tab._take_found([plan], None)
    assert tab.kr_boxes["xml"].text() == plan
    assert tab.out_name.placeholderText() == "Relief points and walking \u2013 plan"
    tab.run()                                              # (no crew prints read: said, with what to do)
    qtbot.waitUntil(lambda: not tab.running, timeout=60000)
    assert "No relief points have been worked out" in _said(tab)
    compendium.save({"relief_points": [{"Place": "Victoria", "TIPLOC": "VICTRIC", "Source": "Crew prints"}],
                     "walking": [{"From": "Victoria Platforms", "To": "Victoria Taxi Point", "Minutes": "6"}]},
                    str(tmp_path / "data" / "crew_rules"))
    for n, (least, days, ops, flags) in enumerate((
            (5, "01234", [], []), (6, "05", ["SNGX", "TLGN"], ["--least", "6", "--days", "MSO",
                                                               "--operators", "SNGX,TLGN"]))):
        qt_out, direct_out = str(tmp_path / f"qt{n}"), str(tmp_path / f"direct{n}")
        os.makedirs(qt_out)
        os.makedirs(direct_out)
        tab.kr_least.setValue(least)
        tab.kr_days.set_chosen(list(days))
        tab.kr_ops.set_chosen(ops)
        tab.out_dir.set_text(qt_out)
        _run(tab, qtbot)
        app.main(["crew-reliefs", "--xml", plan, "--out", direct_out, *flags])
        assert os.listdir(qt_out) == os.listdir(direct_out) == ["Relief points and walking \u2013 plan.xlsx"]
        assert _outputs(qt_out) == _outputs(direct_out) and _outputs(qt_out)
    state = tab.get_state()
    tab.set_mode("timetables")
    tab.kr_least.setValue(20)
    tab.set_state(state)
    assert (tab.mode(), tab.kr_least.value(), tab.kr_ops.chosen()) == (choices.RELIEFS, 6, ["SNGX", "TLGN"])
    assert choices.files_in_state(state) == [plan]


def test_the_crew_cancellations_are_the_same_as_the_command_gives(tab, qtbot, monkeypatch, tmp_path):
    """List crew cancellations (5.0.51), on the made-up record of tests/test_crewcancels.py: the page's workbook is
    crew-cancellations' own, cell for cell, for every day and for some."""
    from PySide6.QtCore import QDate
    import TrainPlanningTools as app
    import test_crewcancels as tc
    from rstools.crew import compendium
    from rstools.livefeed import runrecord
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    kept = tc.make_record(tmp_path)
    monkeypatch.setattr(runrecord, "folder", lambda: kept)
    compendium.save({"crew_work": tc.WORK}, str(tmp_path / "data" / "crew_rules"))
    tab.set_mode(choices.CANCELS)
    assert tab.kc_card.isVisibleTo(tab) and not tab.kr_card.isVisibleTo(tab)
    tab._take_found([str(tmp_path / "plan.xml")], None)
    assert _said(tab).startswith(choices.KC_DROP) and tab.mode() == choices.CANCELS

    def dates(first, last):
        for d, day in zip(tab.kc_dates.values(), (first, last)):
            d.setMaximumDate(QDate(2030, 1, 1))
            d.setDate(QDate(day.year, day.month, day.day))
    dates(tc.TUE, tc.MON)
    tab.run()
    assert "wrong way round" in _said(tab) and not tab.running
    dates(tc.MON, tc.TUE)
    name = "Crew cancellations \u2013 14-12-2026 to 15-12-2026"
    assert tab.out_name.placeholderText() == name
    for n, (days, flags) in enumerate((("0123456", []), ("1", ["--days", "TO"]))):
        qt_out, direct_out = str(tmp_path / f"qt{n}"), str(tmp_path / f"direct{n}")
        os.makedirs(qt_out)
        os.makedirs(direct_out)
        tab.kc_days.set_chosen(list(days))
        tab.out_dir.set_text(qt_out)
        _run(tab, qtbot)
        app.main(["crew-cancellations", "--dates", "2026-12-14:2026-12-15", "--out", direct_out, *flags])
        assert os.listdir(qt_out) == os.listdir(direct_out) == [name + ".xlsx"]
        assert _outputs(qt_out) == _outputs(direct_out) and _outputs(qt_out)
    assert "crew cancellation" in tab.action_bar.result.text.text()


def test_late_running_is_the_same_as_the_command_and_the_map_give(tab, qtbot, monkeypatch, tmp_path):
    """Report late running (5.0.52), on made-up kept times: the page's workbook is late-running's own, cell for cell,
    for every day kept (which is what the track map's menu saves) and for chosen dates and days."""
    from PySide6.QtCore import QDate
    import TrainPlanningTools as app
    import test_robust as tr
    from rstools.livefeed import model
    kept = str(tmp_path / "kept")
    tr.write_records(kept)
    monkeypatch.setattr(model, "store_dir", lambda: kept)
    first, last = tr.DAYS[0], tr.DAYS[-1]
    tab.set_state({**choices.defaults(), "mode": choices.LATE})
    assert tab.lr_card.isVisibleTo(tab) and not tab.kc_card.isVisibleTo(tab)
    assert [d.date().toPython() for d in tab.lr_dates.values()] == [first, last]
    assert (tab.get_state()["lr_d1"], tab.get_state()["lr_d2"]) == ("", "")          # (every day kept)
    assert tab.out_name.placeholderText() == "Late running"
    for n, (chosen, days, flags) in enumerate((
            (None, "0123456", []), ((first, tr.DAYS[1]), "0123456", ["--dates", f"{first}:{tr.DAYS[1]}"]),
            ((first, last), str(first.weekday()), ["--days", ("MO", "TO", "WO", "ThO", "FO", "SO", "SuO")[
                first.weekday()]]))):
        qt_out, direct_out = str(tmp_path / f"qt{n}"), str(tmp_path / f"direct{n}")
        os.makedirs(qt_out)
        os.makedirs(direct_out)
        for d, day in zip(tab.lr_dates.values(), chosen or ()):
            d.setDate(QDate(day.year, day.month, day.day))
        tab.lr_days.set_chosen(list(days))
        tab.out_dir.set_text(qt_out)
        _run(tab, qtbot)
        app.main(["late-running", "--out", direct_out, *flags])
        assert os.listdir(qt_out) == os.listdir(direct_out) == ["Late running.xlsx"]
        assert _outputs(qt_out) == _outputs(direct_out) and _outputs(qt_out)
    tab.lr_dates["lr_d1"].setDate(QDate(last.year, last.month, last.day))
    tab.lr_dates["lr_d2"].setDate(QDate(first.year, first.month, first.day))
    tab.run()
    assert "wrong way round" in _said(tab) and not tab.running
    assert choices.check_late({**choices.defaults(), "lr_days": ""}) == "Choose at least one day."
    assert "date" in choices.check_late({"lr_d1": "x", "lr_d2": "02/12/2026"})
    assert choices.from_settings({"mode": "laterunning", "lr_days": "9", "lr_d1": "01/12/2026"})["lr_days"] == "0123456"


def test_the_station_checks_tick_gives_the_command_lines_report(tab, qtbot, tmp_path, monkeypatch):
    """The TPR check's Station checks (5.0.52): shown for that task only, off to start with, and kept."""
    import TrainPlanningTools as app
    import test_tprstations as ts
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    ts.make_smoke(str(tmp_path))
    xml, pdf = str(tmp_path / "stations.xml"), str(tmp_path / "stations_tpr.pdf")
    tab.set_mode("tprs")
    assert not tab.tpr_stations.isVisibleTo(tab)
    tab.set_mode("tprcheck")
    assert tab.tpr_stations.isVisibleTo(tab) and not tab.tpr_stations.isChecked()
    for box, path in zip(tab.cmp_boxes.values(), (xml, pdf)):
        box.set_text(path)
    for on, flags in ((False, []), (True, ["--station-checks"])):
        qt_out, direct_out = str(tmp_path / f"qt{on}"), str(tmp_path / f"direct{on}")
        os.makedirs(qt_out)
        os.makedirs(direct_out)
        tab.tpr_stations.setChecked(on)
        tab.out_dir.set_text(qt_out)
        _run(tab, qtbot)
        app.main(["timetable", "--tpr-check", xml, "--tpr-pdf", pdf, "--out", direct_out, *flags])
        assert _outputs(qt_out) == _outputs(direct_out) and _outputs(qt_out)
    state = tab.get_state()
    tab.tpr_stations.setChecked(False)
    tab.set_state(state)
    assert tab.tpr_stations.isChecked()


def test_the_crew_tasks_choices_are_kept_and_checked():
    import datetime as dt
    kept = choices.from_settings({"mode": "crewreliefs", "kr_least": 12, "kr_days": "65", "kr_ops": "tlgn,x",
                                  "kc_d1": "01/12/2026", "kc_d2": "02/12/2026", "kc_days": "9"})
    assert (kept["mode"], kept["kr_least"], kept["kr_days"], kept["kr_ops"], kept["kc_days"]) == (
        "crewreliefs", 12, "56", "TLGN", "0123456")
    assert choices.cancel_dates(kept) == (dt.date(2026, 12, 1), dt.date(2026, 12, 2))
    assert choices.cancel_dates({}, dt.date(2026, 12, 25)) == (dt.date(2026, 11, 27), dt.date(2026, 12, 24))
    assert choices.from_settings({"kr_least": 500})["kr_least"] == 5
    assert "date" in choices.check_cancels({"kc_d1": "x", "kc_d2": "02/12/2026"})
    assert choices.check_cancels({**choices.defaults(), "kc_days": ""}) == "Choose at least one day."
    assert choices.cleared(kept)["kc_d1"] == ""
    assert choices.settings_of({**choices.defaults(), **kept})["kr_least"] == 12


def test_the_crew_print_check_is_the_same_as_the_command_gives(tab, qtbot, monkeypatch, tmp_path):
    """Check crew prints against the timetable (5.0.53): the page's workbook is crew-check's own, cell for cell; the
    files go to their boxes, and what is missing is said before anything is read."""
    import TrainPlanningTools as app
    import test_robust as tr
    from test_crew_prints import RELIEF, docx
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    tr.write_plan(str(tmp_path), "new.xml", back_1b01=492, back_1b03=492)
    plan, prints = str(tmp_path / "new.xml"), docx(tmp_path / "crew.docx", RELIEF)
    tab.set_mode(choices.CREWCHECK)
    assert tab.ck_card.isVisibleTo(tab) and not tab.kr_card.isVisibleTo(tab) and not tab.cmp_card.isVisibleTo(tab)
    tab.run()
    assert "Choose the Attune XML" in _said(tab) and not tab.running
    tab._take_found([str(tmp_path / "x.csv")], None)
    assert _said(tab).startswith(choices.CK_DROP)
    tab._take_found([prints, plan], None)
    assert (tab.ck_boxes["xml"].text(), tab.ck_boxes["prints"].text()) == (plan, prints)
    assert tab.out_name.placeholderText() == "Crew prints against the timetable \u2013 new"
    qt_out, direct_out = str(tmp_path / "qt"), str(tmp_path / "direct")
    os.makedirs(qt_out)
    os.makedirs(direct_out)
    tab.out_dir.set_text(qt_out)
    _run(tab, qtbot)
    app.main(["crew-check", "--xml", plan, "--prints", prints, "--out", direct_out])
    assert os.listdir(qt_out) == os.listdir(direct_out) == ["Crew prints against the timetable \u2013 new.xlsx"]
    assert _outputs(qt_out) == _outputs(direct_out) and _outputs(qt_out)
    state = tab.get_state()
    assert choices.files_in_state(state) == [plan, prints]
    tab.set_mode("timetables")
    tab.ck_boxes["xml"].set_text("")
    tab.set_state(state)
    assert tab.mode() == choices.CREWCHECK and tab.ck_boxes["xml"].text() == plan
    assert "one Attune XML" in choices.check_crewcheck({**state, "ck_xml": f"{plan}; {tr.write_plan(str(tmp_path))}"})


def test_the_check_against_network_rails_timetable_is_the_same_as_the_command_gives(tab, qtbot, monkeypatch, tmp_path):
    """Check an Attune XML against Network Rail's timetable (5.0.55): the page's workbook is schedule-check's own, cell
    for cell; the files go to their boxes, and what is missing or cannot be read is said before anything is read."""
    import TrainPlanningTools as app
    import test_schedulecheck as ts
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    plan, nr = ts.write_xml(tmp_path / "plan.xml"), ts.write_schedule(tmp_path / "nr.json.gz")
    tab.set_mode(choices.SCHED)
    assert tab.nr_card.isVisibleTo(tab) and not tab.ck_card.isVisibleTo(tab) and not tab.cmp_card.isVisibleTo(tab)
    tab.run()
    assert "Choose the Attune XML" in _said(tab) and not tab.running
    tab._take_found([str(tmp_path / "x.csv")], None)
    assert _said(tab).startswith(choices.NR_DROP)
    tab._take_found([plan], None)
    tab.run()                                                  # (no Live trains here, so no file is kept)
    assert "Turn on Live trains once" in _said(tab) and not tab.running
    tab._take_found([nr], None)
    assert (tab.nr_boxes["xml"].text(), tab.nr_boxes["file"].text()) == (plan, nr)
    tab.nr_day.setText("19/05/27x")
    tab.run()
    assert "date" in _said(tab) and not tab.running
    tab.nr_day.setText("19/05/2027")
    tab.nr_stp.setChecked(True)
    name = "Attune XML against Network Rail's timetable \u2013 plan 19-05-2027"
    assert tab.out_name.placeholderText() == name
    qt_out, direct_out = str(tmp_path / "qt"), str(tmp_path / "direct")
    os.makedirs(qt_out)
    os.makedirs(direct_out)
    tab.out_dir.set_text(qt_out)
    _run(tab, qtbot)
    app.main(["schedule-check", "--xml", plan, "--schedule", nr, "--date", "2027-05-19", "--stp", "--out", direct_out])
    assert os.listdir(qt_out) == os.listdir(direct_out) == [name + ".xlsx"]
    assert _outputs(qt_out) == _outputs(direct_out) and _outputs(qt_out)
    state = tab.get_state()
    assert choices.files_in_state(state) == [plan, nr]
    kept = choices.from_settings(choices.settings_of(tab._state()))
    assert (kept["nr_day"], kept["nr_stp"]) == ("19/05/2027", True)
    tab.set_mode("timetables")
    tab.nr_boxes["xml"].set_text("")
    tab.nr_stp.setChecked(False)
    tab.set_state(state)
    assert tab.mode() == choices.SCHED and tab.nr_boxes["xml"].text() == plan and tab.nr_stp.isChecked()
