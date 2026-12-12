"""The Qt window's Timing Tools tab (tpt_qt 0.9): what each task shows, drops, saved settings, and output parity: a
timetable check, a train print comparison and an associations check run through the Qt tab give the same files, cell
for cell, as the engines given the same files directly (the tab's rules are
rstools.timetable.choices). Synthetic data only (tests/test_timetable.py's and test_associations.py's); skipped where
PySide6 is not installed."""
import os
import sys

import pytest

pytest.importorskip("PySide6")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QMessageBox  # noqa: E402

from cwn_compare.options import Options  # noqa: E402
from rstools.timetable import choices  # noqa: E402
from tpt_qt import app as qt_app, shell  # noqa: E402


@pytest.fixture
def tab(qtbot, monkeypatch, tmp_path):
    said = []

    def say(*a, **k):
        said.append(a[2] if len(a) > 2 else "")
        return QMessageBox.StandardButton.Ok
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(say))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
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
    w.show_tool("timing")
    t = w.page("timing")
    t.said = said
    return t


def test_every_task_shows_its_own_card_boxes_and_run_button(tab):
    for mode in choices.MODES_ALL:
        tab.set_mode(mode)
        look = choices.layout(mode, tab._last_cmp)
        assert tab.run_bar.run.text() == look.run_text, mode
        assert tab.cmp_card.isVisibleTo(tab) == (look.section == "compare")
        assert tab.s4_card.isVisibleTo(tab) == (look.section == "s4")
        assert tab.as_card.isVisibleTo(tab) == (look.section == "assoc")
        assert tab.tv_card.isVisibleTo(tab) == (look.section == "tovr")
        assert tab.dm_card.isVisibleTo(tab) == (look.section == "daymerge")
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
    assert tab.said[-1] == choices.FILES_DROP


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
    tab.out_dir.setText(qt_out)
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
    tab.out_dir.setText(qt_out)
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
    tab.out_dir.setText(qt_out)
    _run(tab, qtbot)
    from rstools.naming import output_stem
    run_assoc(base, x, v, direct_out, output_stem(""))
    assert _outputs(qt_out) == _outputs(direct_out) and _outputs(qt_out)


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
    assert tab.out_name.placeholderText() == "changes - TOVR"
    tab.out_dir.setText(qt_out)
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
    assert tab.tv_boxes["tracker"].text() == tracker and tab.out_name.placeholderText() == "tracker - updated"
    tab.out_dir.setText(qt2)
    _run(tab, qtbot)
    run_tovr(pdf, vpt, direct2, output_stem(""), tracker=tracker, merge=True)
    assert _outputs(qt2) == _outputs(direct2) and _outputs(qt2)


def test_the_days_to_merge_are_the_same_as_its_engine_gives(tab, qtbot, tmp_path):
    import test_daymerge as td
    from rstools.naming import output_stem
    from rstools.timetable.daymerge import run as run_daymerge
    td.make_smoke(str(tmp_path / "in"))
    x, v = str(tmp_path / "in" / "daymerge.xml"), str(tmp_path / "in" / "daymerge.vpt")
    qt_out, direct_out = str(tmp_path / "qt"), str(tmp_path / "direct")
    os.makedirs(qt_out)
    os.makedirs(direct_out)
    tab.set_mode(choices.DAYMERGE)
    tab.take_files([x, v])
    assert tab.dm_boxes["xml"].text() == x and tab.dm_boxes["vpt"].text() == v
    assert tab.out_name.placeholderText() == "daymerge - days that could merge"
    tab.out_dir.setText(qt_out)
    _run(tab, qtbot)
    run_daymerge(x, v, direct_out, output_stem(""))
    assert _outputs(qt_out) == _outputs(direct_out) and _outputs(qt_out)
    assert "Could be merged across days" in tab.log.toPlainText()


def test_a_run_needs_its_files(tab):
    tab.set_mode("timetables")
    tab.run()
    assert tab.said[-1] == "Choose the GTR timetable." and not tab.running
    tab.set_mode(choices.S4)
    tab.run()
    assert tab.said[-1] == "Choose the Attune XML."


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
    tab.s4_boxes["xml"].set_text(x)                      # no PDFs: the built-in rule set (Settings > Rules)
    tab.out_dir.setText(qt_out)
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
    tab.out_dir.setText(str(tmp_path))
    _run(tab, qtbot)
    log = tab.log.toPlainText()
    assert "WARNING: 'k.pdf' read badly." in log
    assert "WARNING: 1 headway is at places not in the XML, so it was not checked" in log
    shown = tab.action_bar.result.text.text()
    assert "1 headway closer than the rules." in shown and "2 warnings - see the log." in shown
    assert "differences" not in shown


def test_the_running_check_asks_for_the_key_then_runs_with_a_made_up_hsp(tab, qtbot, monkeypatch, tmp_path):
    import test_hsp_running as tr
    from rstools.livefeed import account, running
    tab.set_mode(choices.RUNNING)
    assert tab.rn_card.isVisibleTo(tab) and not tab.cmp_card.isVisibleTo(tab) and not tab.fmt.isVisibleTo(tab)
    for key, text in (("rn_from", "btn"), ("rn_to", "VIC"), ("rn_t1", "0700"), ("rn_t2", "0800"),
                      ("rn_d1", "02/11/2026"), ("rn_d2", "03/11/2026"), ("rn_tocs", "GX")):
        tab.rn_boxes[key].setText(text)
    tab.rn_days.setCurrentIndex(tab.rn_days.findData("WEEKDAY"))
    state = tab.get_state()
    tab.set_mode("timetables")
    tab.set_state(state)
    assert tab.mode() == choices.RUNNING and tab.rn_boxes["rn_d2"].text() == "03/11/2026"
    tab.out_dir.setText(str(tmp_path))
    monkeypatch.setattr(account, "hsp_key", lambda *a: "")
    tab.run()
    assert "Settings > Live data" in tab.said[-1] and not tab.running
    monkeypatch.setattr(account, "hsp_key", lambda *a: "k")
    real = running.run
    monkeypatch.setattr(running, "run", lambda *a, **k: real(*a, **k, opener=tr.fake([])))
    _run(tab, qtbot)
    assert os.path.basename(tab.outputs[0]).startswith("Running against the plan BTN-VIC")
    shown = tab.action_bar.result.text.text()
    assert "ended part way" not in shown and "WARNING" not in tab.log.toPlainText()


def test_the_running_check_explains_an_empty_day_choice_and_a_query_cut_short(tab, qtbot, monkeypatch, tmp_path):
    """Audit 4: a weekday range with Saturdays chosen says so before HSP is asked; a query HSP is lost from part
    way keeps the runs read and says how many were not."""
    import test_hsp_running as tr
    from rstools.livefeed import account, hsp, running
    monkeypatch.setattr(hsp, "WORKERS", 1)                    # (one at a time: the first run is read before the rest)
    tab.set_mode(choices.RUNNING)
    for key, text in (("rn_from", "BTN"), ("rn_to", "VIC"), ("rn_t1", "0700"), ("rn_t2", "0800"),
                      ("rn_d1", "02/11/2026"), ("rn_d2", "03/11/2026"), ("rn_tocs", "")):
        tab.rn_boxes[key].setText(text)
    tab.out_dir.setText(str(tmp_path))
    monkeypatch.setattr(account, "hsp_key", lambda *a: "k")
    asked = []
    real = running.run
    monkeypatch.setattr(running, "run", lambda *a, **k: asked.append(a) or real(*a, **k,
                                                                                 opener=tr.lost_after_first(monkeypatch)))
    tab.rn_days.setCurrentIndex(tab.rn_days.findData("SATURDAY"))
    tab.run()
    assert tab.said[-1] == "There is no Saturday between those dates." and not tab.running and not asked
    tab.rn_days.setCurrentIndex(tab.rn_days.findData("WEEKDAY"))
    _run(tab, qtbot)
    shown = tab.action_bar.result.text.text()
    assert "The query to HSP ended part way, so 3 runs were not read" in shown
    assert "WARNING: The query to HSP ended part way" in tab.log.toPlainText()
