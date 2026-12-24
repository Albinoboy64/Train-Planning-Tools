"""Check everything for a timetable set (stage 11): every check its files allow, and one checklist."""
import datetime as dt
import os
import sys

import openpyxl

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools import checkall as C
from rstools.ttset import SetError, TimetableSet


def test_each_check_runs_only_when_the_set_has_its_files(monkeypatch):
    monkeypatch.setattr(C, "_crew_read", lambda: False)
    bare = TimetableSet("May 27")
    assert [r is None for _n, _w, r in C.steps(bare, None)] == [True] * 6
    full = TimetableSet("May 27", xmls=["a.xml"], vpts=["a.vpt"], section4=["s4.pdf"], trackers=["t.xlsx"],
                        crew_prints=["c.docx"])
    earlier = TimetableSet("Dec 26", xmls=["d.xml"], crew_prints=["d.docx"])
    assert [n for n, _w, r in C.steps(full, earlier) if r is not None] == [
        "Date splits", "Merge check", "Section 4 check", "Associations", "Change summary", "Crew changes"]
    assert [n for n, _w, r in C.steps(full, None) if r is None] == ["Change summary", "Crew changes"]
    earlier.crew_prints = []                          # (the new timetable's prints are not the ones wanted)
    assert [n for n, _w, r in C.steps(full, earlier) if r is None] == ["Crew changes"]
    two = TimetableSet("May 27", xmls=["a.xml", "b.xml"], vpts=["a.vpt"], trackers=["t.xlsx"])
    assert dict((n, r) for n, _w, r in C.steps(two, None))["Associations"] is None     # (which XML is the VPT's?)


def test_a_failed_check_is_noted_and_the_others_still_run(tmp_path, monkeypatch):
    def fine(s, e, folder, log):
        path = os.path.join(folder, "Date splits – a.xlsx")
        open(path, "w").close()
        return path, "The XML has no date splits."

    def told(s, e, folder, log):
        raise SetError("The XML could not be read.")

    def broken(s, e, folder, log):
        raise KeyError("x")
    monkeypatch.setattr(C, "steps", lambda s, e, k=None: [("Date splits", "", fine), ("Merge check", "", told),
                                                  ("Section 4 check", "the Section 4 PDFs", None),
                                                  ("Associations", "", broken)])
    monkeypatch.setattr("rstools.errorlog.write", lambda tb: "error.log")
    tset = TimetableSet("May 27 Proof 1", xmls=["a.xml"])
    got = C.run(tset, None, str(tmp_path), today=dt.date(2026, 12, 16))
    assert os.path.basename(got.folder) == "May 27 Proof 1 – checks 16-12-2026"
    assert [(o.check, o.state) for o in got.outcomes] == [
        ("Date splits", C.DONE), ("Merge check", C.FAILED), ("Section 4 check", C.NOT_RUN), ("Associations", C.FAILED)]
    assert got.outcomes[1].found == "The XML could not be read."
    assert got.outcomes[2].found == "Needs the Section 4 PDFs."
    assert got.outcomes[3].found.startswith("Unexpected error")
    assert got.summary() == "1 check done, 2 failed, 1 not run for want of files."
    wb = openpyxl.load_workbook(got.checklist)
    assert wb.sheetnames == ["Summary", "Checklist"]
    rows = [r for r in wb["Checklist"].iter_rows(values_only=True) if r[0] in {o.check for o in got.outcomes}]
    assert rows[0][:4] == ("Date splits", "Done", "The XML has no date splits.", "Date splits – a.xlsx")
    summary = [r[0] for r in wb["Summary"].iter_rows(values_only=True)]
    assert summary.pop().startswith("Made: ")                 # (when, and by which version)
    assert summary[1:] == ["Timetable set: May 27 Proof 1.", "Attune XML: a.xml.",
                           "Found: 1 check done, 2 failed, 1 not run for want of files."]
    again = C.run(tset, None, str(tmp_path), today=dt.date(2026, 12, 16))
    assert os.path.basename(again.folder) == "May 27 Proof 1 – checks 16-12-2026 (2)"      # (never over the first)


def test_stop_ends_the_run_before_the_next_check(tmp_path, monkeypatch):
    ran = []

    def one(s, e, folder, log):
        ran.append(1)
        path = os.path.join(folder, "Splits.xlsx")
        open(path, "w").close()
        return path, "Done."
    monkeypatch.setattr(C, "steps", lambda s, e, k=None: [("Date splits", "", one), ("Merge check", "", one)])
    got = C.run(TimetableSet("May 27", xmls=["a.xml"]), None, str(tmp_path), stop=lambda: bool(ran))
    assert ran == [1] and [o.state for o in got.outcomes] == [C.DONE, C.NOT_RUN]
    assert got.outcomes[1].found == "Stopped before it ran."


def test_only_the_chosen_checks_run_and_need_their_files(monkeypatch):
    monkeypatch.setattr(C, "_crew_read", lambda: False)
    full = TimetableSet("May 27", xmls=["a.xml"], vpts=["a.vpt"], section4=["s4.pdf"], trackers=["t.xlsx"],
                        left_out=["date-splits", "associations"])
    assert C.chosen(full) == ["merges", "section4", "change-summary", "crew-changes"]
    assert [n for n, _w, _r in C.steps(full, None)] == ["Merge check", "Section 4 check", "Change summary",
                                                        "Crew changes"]
    assert [n for n, _w, _r in C.steps(full, None, ["associations"])] == ["Associations"]
    assert C.needed(["merges"]) == (["xmls"], ["vpts"], False)
    assert C.needed(["section4", "change-summary"]) == (["xmls", "section4"], ["stp_xmls", "vpts"], True)
    assert C.needed([]) == ([], [], False)
    full.left_out = list(C.KEYS)
    assert C.needs_text(full) == "Tick at least one check."
    full.left_out = [k for k in C.KEYS if k not in ("section4", "crew-changes")]
    assert C.needs_text(full) == ("Can run now: Section 4 check.\nLeft out until their files are chosen: Crew changes "
                                  "(an earlier timetable set, its crew prints).")
    before = TimetableSet("Dec 26", xmls=["d.xml"])
    full.earlier = "Dec 26"
    assert C.needs_text(full, before).endswith("Crew changes (Dec 26's crew prints).")
    before.crew_prints = ["d.docx"]
    assert C.needs_text(full, before) == "Every ticked check has the files it needs."
    before.xmls = []
    assert C.needs_text(full, before).endswith("Crew changes (Dec 26's Attune XML).")
    monkeypatch.setattr(C, "_crew_read", lambda: True)              # (crew prints read under Settings > Crew rules)
    assert C.needs_text(full).endswith("Crew changes (an earlier timetable set).")
    full.left_out = [k for k in C.KEYS if k != "section4"]
    full.xmls = []
    assert C.needs_text(full) == ("None of the ticked checks can run yet.\nLeft out until their files are chosen: "
                                  "Section 4 check (Attune XML).")


def test_a_run_lists_only_the_chosen_checks(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "_merges", lambda s, e, folder, log: ("", "No merges found."))
    tset = TimetableSet("May 27", xmls=["a.xml"], left_out=[k for k in C.KEYS if k != "merges"])
    got = C.run(tset, None, str(tmp_path))
    assert [(o.check, o.state) for o in got.outcomes] == [("Merge check", C.DONE)]
    got = C.run(tset, None, str(tmp_path), keys=["merges", "section4"])
    assert [(o.check, o.state) for o in got.outcomes] == [("Merge check", C.DONE), ("Section 4 check", C.NOT_RUN)]


def test_each_outcome_has_one_log_line_and_a_failure_is_a_warning():
    """The window and the command line wrote the same line each, and a failed check's had no Warning:."""
    from rstools import checkall
    assert checkall.Outcome("Merge check", checkall.DONE, "2 merges.").line() == "Merge check: done. 2 merges."
    assert checkall.Outcome("Crowding check", checkall.FAILED, "No XML.").line() == (
        "Warning: Crowding check: failed. No XML.")


def test_a_checks_warnings_are_said_to_be_under_details():
    """5.0.36: the result bar said 'see the log', which the window calls Details everywhere else."""
    assert C._warned(["a", "b"]) == "2 warnings, listed under Details."
    assert C._warned(["a"]) == "1 warning, listed under Details." and C._warned([]) == ""


def test_audit5_the_earlier_timetables_loadings_and_crew_prints_and_both_stp_xmls_are_used(monkeypatch):
    """TIM-1: the change summary was given the new timetable's loadings and the crew changes its crew prints, where
    both want the earlier timetable's (what ran, and the turns that worked it); the STP XMLs were left out."""
    from types import SimpleNamespace

    from rstools import changesummary, crewchanges
    given = {}

    def keep(name):
        def run(old, new, folder, **kw):
            given[name] = (old, new, kw.get("loadings"), kw.get("prints"))
            return SimpleNamespace(path="", summary="", warnings=[], look=[])
        return run
    monkeypatch.setattr(changesummary, "run", keep("summary"))
    monkeypatch.setattr(crewchanges, "run", keep("crew"))
    before = TimetableSet("Dec 26", xmls=["d.xml"], stp_xmls=["ds.xml"], loadings=["d.csv"], crew_prints=["d.docx"])
    now = TimetableSet("May 27", xmls=["m.xml"], stp_xmls=["ms.xml"], loadings=["m.csv"], crew_prints=["m.docx"])
    for _n, _w, runner in C.steps(now, before, ["change-summary", "crew-changes"]):
        runner(now, before, "out", lambda m: None)
    files = (["d.xml", "ds.xml"], ["m.xml", "ms.xml"])
    assert given == {"summary": (*files, ["d.csv"], None), "crew": (*files, None, ["d.docx"])}
