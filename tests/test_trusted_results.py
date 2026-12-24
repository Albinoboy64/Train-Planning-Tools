"""Phase 2 of the plan after 5.0.29, the backend's part: a run that measured or matched nothing says so first, wrong
or repeated files are refused in words, a stopped run says what it saved, and reports list what was not checked.
Made-up files only."""
import datetime as dt
import os
import sys
import threading
from types import SimpleNamespace

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rstools import run_texts


def _stopped(work, q=None):
    """`work(q)` on a worker thread, as the window runs it: what it told the window."""
    from rstools.cancel import Cancelled, StopQueue
    q = q or StopQueue()

    def job():
        q.put(("log", "start"))
        try:
            work(q)
        except Cancelled:
            pass
    t = threading.Thread(target=job)
    t.start()
    t.join(120)
    got = []
    while not q.empty():
        got.append(q.get_nowait())
    return got


# ------------------------------------------------------------------------------------------------------- the one rule
def test_a_result_is_green_only_with_nothing_to_look_at():
    assert run_texts.result_state([]) == run_texts.result_state(["", ""]) == "ok"
    assert run_texts.result_state(["Nothing was checked."]) == "warn"
    assert run_texts.result_state(["Nothing was checked."], failed=True) == "error"
    assert run_texts.look_lines(list("abcdef")) == ["a", "b", "c", "(3 more under Details.)"]
    assert run_texts.took(2.0, "warn").endswith(": something needs checking")


def test_a_headline_is_not_cut_after_eg():
    """UXT-8: a long first line lost everything after 'e.g.'."""
    text = ("Give the months or dates the loadings cover, e.g. 01/11/2026 to 30/11/2026, in the box beside the loading "
            "files you chose. Then run it again.")
    head, rest = run_texts.problem_parts(text)
    assert head.endswith("files you chose.") and rest == "Then run it again."


# ---------------------------------------------------------------------------------------------- nothing was checked
def _s4(tmp_path, rows, name="plan.xml", **kw):
    import test_timetable as tt
    from rstools.timetable import section4 as S4
    xml, pdf = str(tmp_path / name), str(tmp_path / "s4.pdf")
    tt.write_s4_xml(xml)
    tt.write_s4_pdf(pdf, rows)
    return S4.run_check(xml, [pdf], str(tmp_path), "s4", **kw)


def test_section_4_lists_what_was_not_checked(tmp_path):
    """TT-11: a window that cannot be read is in the report by its section, not only in the log."""
    import test_timetable as tt
    path, res, st, _start = _s4(tmp_path, [*tt.S4_ROWS,
                                           ("Alpha and Beta Jn 100.1", "MID WEEK", "0100 XYZ to 0400 XYZ BLOCKED", "")])
    wb = openpyxl.load_workbook(path)
    assert "Not Checked" in wb.sheetnames
    rows = [[c or "" for c in r[:3]] for r in wb["Not Checked"].iter_rows(values_only=True)]
    unread = [r for r in rows if "0100 XYZ" in r[0]]
    assert res.nothing() == "" and len(unread) == sum("could not be read" in w for w in st.warnings) == 1
    assert "could not be read" in unread[0][1]


def test_an_unread_section_4_window_needs_a_look_only_where_the_timetable_runs(tmp_path):
    """The owner, 23 Dec 2026: a row that could not be read turns the result amber only when the timetable has trains
    through its section; the places and trains always left out never do. The rows stay on the Not Checked sheet."""
    from rstools import checkall
    from rstools.sidebyside import adapters
    from rstools.timetable import choices
    from rstools.ttset import TimetableSet
    import test_timetable as tt
    away = [*tt.S4_ROWS, ("Nowhere and Elsewhere 900.1", "MID WEEK", "0140 T-F to 0350 T-F BLOCKED", ""),
            ("Nowhere and Elsewhere 900.1", "SUN/MON", "0100 XYZ to 0400 XYZ BLOCKED", "")]
    here = [*tt.S4_ROWS, ("Alpha and Beta Jn 100.1", "MID WEEK", "0100 XYZ to 0400 XYZ BLOCKED", "")]
    for name, rows, looks in (("away", away, 0), ("here", here, 1)):
        folder = tmp_path / name
        folder.mkdir()
        path, res, st, _start = _s4(folder, rows)
        assert res.not_found or name == "here"
        assert sum("could not be read" in w for w in st.warnings) == 1
        lines, _summary, count = choices.section4_summary(res, st)
        assert count == len(res.look) == looks, res.look
        assert any("0100 XYZ" in line for line in lines)                       # still said in the log
        assert any("0100 XYZ" in str(r[0]) for r in openpyxl.load_workbook(path)["Not Checked"].iter_rows(
            values_only=True))
        side = adapters.section4_check(str(folder / "plan.xml"), [str(folder / "s4.pdf")], lambda m: None)
        assert len(side.warnings) == looks
        assert any("0100 XYZ" in i.status for i in side.items) == (not looks)  # (listed when it is not a note)
        files = TimetableSet("T", xmls=[str(folder / "plan.xml")], section4=[str(folder / "s4.pdf")])
        found = checkall._section4(files, None, str(folder), lambda m: None)
        assert bool(found.look) == bool(looks or res.clashes)


def test_section_4_with_nothing_to_check_never_says_no_clashes(tmp_path):
    from rstools.timetable import choices
    path, res, st, _start = _s4(tmp_path, [("Nowhere and Elsewhere 1.1", "MID WEEK", "0140 T-F to 0350 T-F BLOCKED",
                                            "")])
    _lines, summary, _n = choices.section4_summary(res, st)
    assert res.nothing().startswith("Nothing was checked") and "No train runs" not in summary
    rows = [r[0] for r in openpyxl.load_workbook(path)["Not Checked"].iter_rows(values_only=True)]
    assert "Everything" in rows


def test_the_tpr_check_says_which_half_checked_nothing():
    from rstools.timetable import tprcheck as T
    res = T.TPRResult([], [], ["A-B"], [], 3, 0, ["Read 1 PDF."])
    assert T.look(res)[0].startswith("Nothing was checked: ")
    assert T.summary(res) == ""                                   # (it said there were none)


def test_a_robustness_check_with_no_running_says_so(tmp_path, monkeypatch):
    import test_robust as R
    from rstools import robustreport
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    R.write_plan(str(tmp_path))
    (tmp_path / "records").mkdir()
    said = []
    done = robustreport.run(R._query(tmp_path, "turnarounds"), str(tmp_path), "r", log=said.append)
    assert done.look == ["Nothing was measured: no real running was found for these trains and dates."]
    assert "Warning: " + done.look[0] in said


def test_a_crowding_check_with_no_counts_says_so(tmp_path, monkeypatch):
    import test_crowding as C
    from rstools import crowdreport
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    q = C._query(tmp_path)
    q = type(q)(q.xmls, q.loadings, source="none", weekdays=(6,))
    done = crowdreport.run(q, str(tmp_path), "c", where=str(tmp_path / "data"))
    assert done.look == ["Nothing was checked: the XML has no trains on the days chosen."]


def test_a_capacity_report_of_no_trains_says_so(tmp_path, monkeypatch):
    """UXR-9: a report between stations with no trains was saved with no warning."""
    import test_statspack as ts
    from rstools.statspack import choices
    from rstools.statspack.engine import seats_report
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    plan = ts.setup_plan(str(tmp_path))
    _paths, warnings, _s = seats_report(plan, ts.opts(str(tmp_path), [0]), "Station to station", "", True,
                                        journey=("East Croydon", "London Victoria"))
    assert warnings[0].startswith("Nothing was measured: no trains of")
    assert choices.to_look_at(warnings)[0] == warnings[0]


def test_two_cwns_with_no_tab_in_common_are_not_a_clean_result(tmp_path):
    import test_compare as tc
    from cwn_compare.engine import run
    from cwn_compare.options import Options
    a, b = str(tmp_path / "a.xlsx"), str(tmp_path / "b.xlsx")
    tc.make(a, tc.BTN_ORIG, tc.VIC_ORIG)
    tc.make(b, tc.BTN_ORIG, tc.VIC_ORIG)
    wb = openpyxl.load_workbook(b)
    for old, new in (("BTN", "LBG"), ("VIC", "HOR")):
        wb[old].title = new
    wb.save(b)
    said = []
    got = run(Options(original=a, updated=b, output_dir=str(tmp_path)), log=said.append)
    assert got["look"].startswith("Nothing was compared") and "Warning: " + got["look"] in said


def test_a_cwn_is_not_compared_with_platform_workings(tmp_path):
    """UXS-12: it ended green, every train cancelled or new."""
    import test_compare as tc
    import workings_fixture as wf
    from cwn_compare.engine import RunError, run
    from cwn_compare.options import Options
    cwn = str(tmp_path / "cwn.xlsx")
    tc.make(cwn, tc.BTN_ORIG, tc.VIC_ORIG)
    with pytest.raises(RunError, match="platform workings"):
        run(Options(original=cwn, updated=wf.make(str(tmp_path / "w.xlsx"), "victoria"), output_dir=str(tmp_path)))


# ------------------------------------------------------------------------------------------- guessed berthing roads
def test_a_unit_put_on_a_guessed_road_is_marked_and_said(tmp_path):
    """UXS-2: 'check the road' lines were in the log only, under a green result."""
    import workings_fixture as wf
    from cwn_compare import workings_berthing as wb
    src = wf.make(str(tmp_path / "w.xlsx"), "victoria")
    said = []
    res = wb.add_berthing(src, (), str(tmp_path), "one", log=said.append)
    checks = [line for line in said if line.startswith("CHECK: ")]
    book = openpyxl.load_workbook(res.chart)
    marked = [c for ws in book.worksheets for row in ws.iter_rows() for c in row
              if c.comment is not None and c.comment.text.startswith("Check the road")]
    assert checks and marked and all(c.fill.fgColor.rgb == wb.GUESS_FILL for c in marked)
    assert "put on a siding road by guess" in res.look[0]
    again = wb.add_berthing(res.chart, (), str(tmp_path), "two")          # (the marks are remade, never doubled)
    book2 = openpyxl.load_workbook(again.chart)
    assert sum(c.comment is not None for ws in book2.worksheets for row in ws.iter_rows() for c in row) == len(marked)


# ------------------------------------------------------------------------------------ wrong, mistyped or repeated files
def test_check_everything_does_not_run_on_an_empty_set(tmp_path):
    """UXW-3: each press made a dated folder and a checklist of checks not run."""
    from rstools import checkall
    from rstools.ttset import SetError, TimetableSet
    with pytest.raises(SetError, match="has no files yet"):
        checkall.run(TimetableSet("May 27"), None, str(tmp_path))
    assert os.listdir(tmp_path) == []


def test_a_mistyped_place_to_leave_out_is_said(tmp_path):
    import test_berthing as tb
    from rstools.berthing import engine
    xml = tmp_path / "plan.xml"
    trains, diagrams = tb.base_plan()
    xml.write_text(tb.xml(trains, diagrams))
    res = engine.blank("SNGX", "", [str(xml)], str(tmp_path), "b", leave_out=["Brighten"])
    assert res.look == ["'Brighten' is not a sheet or a location, so nothing was left out for it. Check how it is "
                        "spelt."]
    assert "Warning: " + res.look[0] in engine.log_lines(res) and engine.needs_eye(res)


def test_the_same_file_on_both_sides_is_refused(tmp_path):
    import test_changesummary as T
    import test_rsid as R
    from rstools import changesummary, rsid
    from rstools.statspack.engine import StatsPackError, run_task
    from rstools.timetable import choices
    old, _new = T.write_pair(str(tmp_path / "in"))
    other_way = os.path.join(os.path.dirname(old), ".", "OLD.XML") if os.name == "nt" else old
    with pytest.raises(changesummary.SummaryError, match="in both timetables"):
        changesummary.run([old], [other_way], str(tmp_path), real=False)
    assert "in both timetables" in choices.check_changes({"old": [old], "new": [other_way]})
    lst = R.write_csv(tmp_path / "now.csv", R.WORLD)
    with pytest.raises(rsid.RsidError, match="the same file"):
        rsid.run(lst, lst, str(tmp_path))
    with pytest.raises(StatsPackError, match="the same"):
        run_task("packs", {"pack_a": lst, "pack_b": lst}, None)


def test_the_same_file_in_two_stock_tools_boxes_is_refused(tmp_path):
    """UXS-11: CWNs by period and the berthing chart took one file as two."""
    import test_compare as tc
    from cwn_compare import stock_checks
    from cwn_compare.options import Options
    cwn = str(tmp_path / "a.xlsx")
    tc.make(cwn, tc.BTN_ORIG, tc.VIC_ORIG)
    o = Options(mode="cwn_periods", output_dir=str(tmp_path))
    assert "a.xlsx is chosen as both the first period's CWN or workings and the later periods' CWNs" in \
        stock_checks.berthing(o, [cwn, cwn, "", ""])
    o = Options(mode="compare", original=cwn, updated=cwn)
    assert "is chosen as both the original and the updated CWN" in stock_checks.compare(o)


def test_a_timetable_is_not_taken_for_the_changes_tracker(tmp_path):
    """UXT-9: a timetable workbook as the tracker had the rows written into it."""
    import test_timetable as tt
    import test_tovr as V
    from rstools.timetable import tovr
    report = V.write_report(tmp_path / "r.pdf") or str(tmp_path / "r.pdf")
    book, _n = tt._books(str(tmp_path))
    before = sorted(os.listdir(tmp_path))
    with pytest.raises(tovr.TovrError, match="is not a changes tracker"):
        tovr.run(str(report), "", str(tmp_path), "", tracker=book)
    assert sorted(os.listdir(tmp_path)) == before


def test_a_service_group_no_train_is_in_is_said(tmp_path):
    import test_changesummary as T
    from rstools import changesummary as CS
    old, new = T.write_pair(str(tmp_path / "in"))
    said = []
    CS.run([old], [new], str(tmp_path), real=False, reasons_file=str(tmp_path / "none.json"), log=said.append,
           view=CS.View(service_groups=("1A", "9Q")))
    told = [s for s in said if "service group" in s]
    assert len(told) == 1 and "service group 9Q" in told[0] and told[0].startswith("Warning: ")


def test_another_lists_file_is_not_taken_as_your_own_copy(tmp_path):
    """UXD-3: any file was accepted unread."""
    from rstools import dataupdates as du
    from rstools.livefeed import account
    wrong = tmp_path / "notes.json"
    wrong.write_text('{"rows": []}')
    for key in (du.CORPUS, du.SMART, du.SERVICE_CODES):
        with pytest.raises(ValueError, match="not changed"):
            du.set_own_file(key, str(wrong))
    assert account.files() == ("", "") and not account.service_codes_file()


def test_a_name_already_taken_is_said_as_that():
    """UXW-9: renamed to its earlier timetable's name it said 'cannot be compared with itself'."""
    from rstools import ttset as T
    sets = T.put(T.put([], T.TimetableSet("Dec 26")), T.TimetableSet("May 27", earlier="Dec 26"))
    with pytest.raises(T.SetError) as exc:
        T.put(sets, T.TimetableSet("Dec 26", earlier="Dec 26"), "May 27")
    assert "itself" not in str(exc.value) and "Dec 26" in str(exc.value)


def test_a_rule_set_choice_that_is_not_kept_is_said(monkeypatch):
    from rstools import fsutil, rules
    monkeypatch.setattr(fsutil, "write_json", lambda *a, **k: False)
    with pytest.raises(OSError, match="could not be kept"):
        rules.use_set(rules.BUILT_IN_S4)


# ----------------------------------------------------------------------------------------------------- stopped runs
def test_settings_files_are_not_outputs(tmp_path):
    """STOP-2: a settings file written during a run was listed as saved, and Open opened it."""
    from rstools import cancel, fsutil

    def work(q):
        fsutil.write_json(str(tmp_path / "history.json"), {"a": 1})
        with fsutil.atomic_new_path(str(tmp_path / "report.xlsx")) as tmp:
            open(tmp, "w").close()
        q.stop()
        cancel.check()
    assert _stopped(work)[-1] == ("stopped", [str(tmp_path / "report.xlsx")])


def test_check_everything_stopped_still_writes_its_checklist(tmp_path, monkeypatch):
    """STOP-3: the checks done were left in a folder with no checklist."""
    from rstools import cancel, checkall as C
    from rstools.ttset import TimetableSet
    ran = []

    def first(s, e, folder, log):
        path = os.path.join(folder, "Splits.xlsx")
        open(path, "w").close()
        return path, "Done."
    done = []

    def work(q):
        def second(s, e, folder, log):
            ran.append(1)
            q.stop()
            cancel.check()
        monkeypatch.setattr(C, "steps", lambda s, e, k=None: [("Date splits", "", first), ("Merge check", "", second),
                                                              ("Associations", "", first)])
        done.append(C.run(TimetableSet("May 27", xmls=["a.xml"]), None, str(tmp_path)))
    _stopped(work)
    assert ran == [1] and done and os.path.isfile(done[0].checklist)
    assert [o.state for o in done[0].outcomes] == [C.DONE, C.NOT_RUN, C.NOT_RUN]


def test_a_stop_after_the_change_summary_still_keeps_its_history(tmp_path, monkeypatch):
    """STOP-4: the Word file was saved and the history was not."""
    import test_changesummary as T
    from rstools import cancel, changesummary as CS
    old, new = T.write_pair(str(tmp_path / "in"))
    kept = []

    def work(q):
        def keep(s, log=None):
            q.stop()
            cancel.check()
            kept.append(s)
        monkeypatch.setattr(CS, "keep_history", keep)
        CS.run([old], [new], str(tmp_path), real=False, reasons_file=str(tmp_path / "none.json"))
    _stopped(work)
    assert len(kept) == 1


def test_a_stop_is_noticed_while_loadings_are_read(tmp_path, monkeypatch):
    """STOP-5: the file was read to its end first."""
    from rstools.statspack import loadings as LD
    path = str(tmp_path / "loads.xlsx")
    openpyxl.Workbook().save(path)
    checked = []

    def read_file(p, book=None, cancel=lambda: None):
        checked.append(1)
        cancel()
        checked.append(2)
        return LD.Loadings()
    monkeypatch.setattr(LD, "read_file", read_file)

    def work(q):
        q.stop()
        LD.read_or_kept(path)
    got = _stopped(work)
    assert checked == [1] and got[-1][0] == "stopped"


def test_ended_helpers_leave_no_temporary_files(tmp_path):
    """STOP-1: the folder still held '~tpt....tmp' files of the helpers a Stop ended."""
    from rstools.cancel import Cancelled
    from rstools.pools import stoppable

    class Helper:
        pid = 0x12abcd

        def terminate(self):
            pass

        def join(self, _wait):
            pass

    class Pool:
        _processes = {1: Helper()}

        def shutdown(self, **_k):
            self._processes = None
    ours, others = tmp_path / "~tpt12abcd00ff00.tmp", tmp_path / "~tpt99999900ff00.tmp"
    ours.write_text("x")
    others.write_text("x")
    with pytest.raises(Cancelled), stoppable(Pool(), str(tmp_path)):
        raise Cancelled()
    assert not ours.exists() and others.exists()


def test_station_books_stopped_part_way_name_the_books_saved(tmp_path):
    """STOP-1: the helpers save the books, so the window was told nothing was saved."""
    from rstools import cancel, stationbook as SB
    import concurrent.futures as cf
    saved = str(tmp_path / "Alpha.xlsx")

    class Pool:
        def submit(self, fn, xml, entries, kw):
            f: cf.Future = cf.Future()
            if entries[0][0] == "Alpha":
                open(saved, "w").close()
                f.set_result([("Alpha", saved, [], "s", "")])
            return f

        def shutdown(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def work(q):
        def progress(f, m):
            q.stop()
        SB._books_in_pool(Pool(), "x.xml", [("Alpha", ""), ("Beta", "")], {"out_dir": str(tmp_path)}, {}, progress)
        cancel.check()
    assert _stopped(work)[-1] == ("stopped", [saved])


# --------------------------------------------------------------------------------------------------- words and dates
def test_the_rsid_issues_dates_are_day_first(tmp_path):
    """UXR-1: its From and To showed 2026-12-14."""
    import test_rsid as R
    from rstools import rsid
    done = rsid.run(R.write_csv(tmp_path / "now.csv", R.WORLD), "", str(tmp_path), where=str(tmp_path))
    wb = openpyxl.load_workbook(done.path)
    seen = 0
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, (dt.date, dt.datetime)):
                    seen += 1
                    assert c.number_format == "dd/mm/yyyy", (ws.title, c.coordinate, c.number_format)
    assert seen


def test_no_words_send_the_planner_to_a_settings_page_that_is_not_there(tmp_path):
    """UXR-2: the page is Section 4 rules; the README and the check's messages said Rules."""
    from shared_fixtures import read_repo
    text = read_repo("README.md") + read_repo("rstools", "rules.py") + read_repo("rstools", "timetable", "section4.py")
    assert "Settings > Rules" not in text and "*Rules* (the Network Rail rules" not in text


def test_a_failed_command_gives_no_note_that_its_file_was_read(tmp_path, monkeypatch, capsys):
    """UXR-5: 'The rest was read as usual' came after the error that the XML could not be read."""
    import TrainPlanningTools as T
    from rstools import formats
    left = [["Note: a.xml has a part the app does not know. The rest was read as usual."], []]    # (cleared first)
    monkeypatch.setattr(formats, "take", lambda: left.pop() if left else [])
    with pytest.raises(SystemExit) as exc:
        T.main(["timetable-set", "show", "Nobody"])
    assert exc.value.code and "read as usual" not in capsys.readouterr().out


def test_rule_lists_are_named_whole(capsys, tmp_path, monkeypatch):
    """UXR-6: 'Taxi times in minutes (day 06: not read'."""
    from rstools.commands import crew
    from rstools.crew import compendium as C
    monkeypatch.setattr(C, "folder", lambda w=None: w or str(tmp_path))
    crew.crew_rules_cli([])
    said = capsys.readouterr().out
    assert "Taxi times in minutes: not read" in said and all(s.count("(") == s.count(")") for s in said.splitlines())


def test_a_wrong_crew_print_is_the_planners_mistake_not_a_fault():
    """UXD-2: a Word file that is not a TRENT print gave 'Unexpected error'."""
    from rstools.crew.compendium import CompendiumError
    from rstools.crew.prints import PrintError
    from rstools.errors import user_errors
    assert {PrintError, CompendiumError} <= set(user_errors())


def test_a_place_with_no_name_in_the_xml_goes_by_the_apps_name():
    """UXM-5: the Place box was left on the code."""
    from rstools.trackmap import engine
    xml = SimpleNamespace(locations={"BRGHTN": "Brighton"})
    assert engine._names_of(xml, ["BRGHTN", "HOVE"], {"HOVE": "Hove", "BRGHTN": "x"}) == {
        "BRGHTN": "Brighton", "HOVE": "Hove"}


def test_stop7_a_stopped_batch_clears_its_helpers_temporary_files(tmp_path, monkeypatch):
    """The batch did not say which folder it saves to, so the '~tpt....tmp' files of the helpers it ended stayed."""
    import contextlib

    from cwn_compare import batch
    from cwn_compare.options import Options
    from rstools import pools
    folders = []

    @contextlib.contextmanager
    def seen(pool, folder=""):
        folders.append(folder)
        yield pool
    monkeypatch.setattr(pools, "stoppable", seen)

    class Pool:
        def submit(self, *_a):
            raise RuntimeError("enough")
    with pytest.raises(RuntimeError):
        batch._pool_loop(Pool(), [Options(output_dir=str(tmp_path))], [("a", "b")], None, None, None, set())
    assert folders == [str(tmp_path)]


def test_new4_a_callers_temporary_file_is_not_named_as_saved(tmp_path, monkeypatch):
    """A workbook written into a temporary file of its caller's was counted as an output, so a stopped run named it."""
    from rstools import cancel, fsutil
    noted = []
    monkeypatch.setattr(cancel, "saved", noted.append)
    for name in ("~tpt00aa11bb22cc.tmp", "made.xlsx"):
        src = tmp_path / "src"
        src.write_text("x")
        fsutil.move_new(str(src), str(tmp_path / name))
    assert [os.path.basename(p) for p in noted] == ["made.xlsx"]


def _berthing(tmp_path, monkeypatch, how):
    import test_berthing as B
    from rstools.berthing import engine
    old, new = str(tmp_path / "old.xlsx"), str(tmp_path / "new.xlsx")
    if how == "compare":
        B.make_chart(old, rdh_name="Hove Yard Sdg")
        B.make_chart(new, rdh_name="Hove Yard Sdg")
        wb = openpyxl.load_workbook(new)
        wb["Brighton"]["D2"] = "4 387 0510"
        wb.save(new)
        return lambda out: engine.compare_charts(old, new, "FFC000", out)
    for name, kw in (("plan.xml", {}), ("plan2.xml", {"arrive": "02:10:00"})):
        (tmp_path / name).write_text(B.xml(*B.base_plan(**kw)))
    B.make_chart(old)
    chart = engine.generate([str(tmp_path / "plan.xml")], old, str(tmp_path)).chart
    return lambda out: engine.add_round(chart, [str(tmp_path / "plan.xml")], [str(tmp_path / "plan2.xml")], "92D050",
                                        out, "", "Proof 3")


def _section4(tmp_path, _monkeypatch, _how):
    import test_timetable as T
    from rstools.timetable.engine import run
    f = T.write_rule_docs(str(tmp_path))
    return lambda out: run("s4docs", [f["s4_old"]], [f["s4_new"]], out, highlight_pdfs=True)


def _crowding(tmp_path, _monkeypatch, _how):
    import test_crowding as C
    from rstools import crowdreport
    q = C._query(tmp_path)
    return lambda out: crowdreport.run(q, out, "c", where=str(tmp_path / "data"))


def _robustness(tmp_path, _monkeypatch, _how):
    import test_robust as R
    from rstools import robustreport
    R.write_plan(str(tmp_path))
    (tmp_path / "records").mkdir()
    return lambda out: robustreport.run(R._query(tmp_path, "turnarounds"), out, "r")


@pytest.mark.parametrize("make, how, files", [(_berthing, "compare", 2), (_berthing, "round", 2), (_section4, "", 3),
                                              (_crowding, "", 2), (_robustness, "", 2)])
def test_stop6_a_run_stopped_after_its_first_file_still_makes_the_rest(make, how, files, tmp_path, monkeypatch):
    """Stop pressed once the first file was saved left a chart without its change report, a comparison without its
    marked PDFs and a report without its workbook."""
    from rstools import cancel
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    job = make(tmp_path, monkeypatch, how)
    out = tmp_path / "out"
    out.mkdir()
    q = cancel.StopQueue()
    real, done = cancel.saved, []

    def saved(path):
        real(path)
        q.stop()
    monkeypatch.setattr(cancel, "saved", saved)

    def work():
        cancel.reports_to(q)
        done.append(job(str(out)))
    t = threading.Thread(target=work)
    t.start()
    t.join(120)
    assert len(os.listdir(out)) == files, os.listdir(out)
