"""Timetable sets (stage 11): a period's files chosen once and its date split parts worked out once."""
import datetime as dt
import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools import ttset as T


def _leaf_fall_xml(monkeypatch, folder):
    """A made-up XML whose diagrams change on Monday 4 October 2027 (the date splits report's own test)."""
    from rstools.berthing import splitcheck
    from rstools.berthing.xmlread import Move, UnitDiagram
    reads = []

    def d(key, days, dep, start, end):
        return UnitDiagram(key, "377/4", set(days), "L", 0, [Move(f"1A{key[2:]}", "k", "BRGHTN", "VICTRIC", dep,
                                                                    dep + 3600, [])], [], start=start, end=end)
    diagrams = []
    for k in range(12):
        diagrams += [d(f"BI{k}", range(5), 36000, "2027-05-16", "2027-10-03"),
                     d(f"BI{k}", range(5), 36300, "2027-10-04", "2027-12-11")]
    x = SimpleNamespace(path="x.xml", start="2027-05-16", end="2027-12-11", diagrams=diagrams, trains={},
                        locations={})

    def read(p, n=0):
        reads.append(p)
        return x
    monkeypatch.setattr(splitcheck, "read_xml", read)
    path = folder / "May 27.xml"
    path.write_text("<x/>")
    return str(path), reads


def test_sets_are_kept_renamed_and_removed(tmp_path):
    store = str(tmp_path / "sets.json")
    sets = T.put([], T.TimetableSet("Dec 26", xmls=["dec.xml"]))
    sets = T.put(sets, T.TimetableSet("  May 27   Proof 1 ", xmls=["may.xml"], cwns=["sx.xlsx"], earlier="Dec 26"))
    assert [s.name for s in sets] == ["Dec 26", "May 27 Proof 1"]
    with pytest.raises(T.SetError, match="already a timetable set called Dec 26"):
        T.put(sets, T.TimetableSet("dec 26"))
    with pytest.raises(T.SetError, match="cannot be compared with itself"):
        T.put(sets, T.TimetableSet("Sep 27", earlier="sep 27"))
    with pytest.raises(T.SetError, match="Give the timetable set a name"):
        T.put(sets, T.TimetableSet("   "))
    sets = T.put(sets, T.TimetableSet("December 26", xmls=["dec.xml"]), was="Dec 26")
    assert T.find(sets, "may 27 proof 1").earlier == "December 26"          # (follows the rename)
    assert T.save(sets, {}, store)
    back, parts = T.load(store)
    assert [(s.name, s.xmls, s.cwns, s.earlier) for s in back] == [
        ("December 26", ["dec.xml"], [], ""), ("May 27 Proof 1", ["may.xml"], ["sx.xlsx"], "December 26")]
    assert parts == {}
    left = T.remove(back, "December 26")
    assert [(s.name, s.earlier) for s in left] == [("May 27 Proof 1", "")]
    with pytest.raises(T.SetError, match="no timetable set called Sep 27. Choose one of: May 27 Proof 1"):
        T.find(left, "Sep 27")


def test_a_damaged_store_gives_no_sets(tmp_path):
    bad = tmp_path / "sets.json"
    bad.write_text("{not json", encoding="utf-8")
    assert T.load(str(bad)) == ([], {})
    bad.write_text('{"sets": [{"name": ""}, {"name": "May 27", "xmls": ["a.xml", 3]}, "x"]}', encoding="utf-8")
    sets, _parts = T.load(str(bad))
    assert [(s.name, s.xmls) for s in sets] == [("May 27", ["a.xml"])]
    assert T.load(str(tmp_path / "none.json")) == ([], {})


def test_the_parts_are_worked_out_once_until_the_xml_changes(tmp_path, monkeypatch):
    xml, reads = _leaf_fall_xml(monkeypatch, tmp_path)
    tset = T.TimetableSet("May 27", xmls=[xml])
    parts = T.parts_for(tset)
    assert [s.dates() for s in parts.spans()] == ["16/05/27 to 03/10/27", "04/10/27 to 11/12/27"]
    assert T.parts_text(parts) == "2 parts: 16/05/27 to 03/10/27, 04/10/27 to 11/12/27"
    assert T.parts_text(parts, {"04/10/27 to 11/12/27": "Leaf fall"}) == "2 parts: 16/05/27 to 03/10/27, Leaf fall"
    store = str(tmp_path / "sets.json")
    T.save([tset], {"May 27": parts}, store)
    _sets, kept = T.load(store)
    assert kept["May 27"] == parts
    n = len(reads)
    assert T.parts_for(tset, kept["May 27"]) is kept["May 27"] and len(reads) == n      # not read again
    os.utime(xml, ns=(1, 1))                                                              # the XML changed
    again = T.parts_for(tset, kept["May 27"])
    assert len(reads) > n and again.spans() == parts.spans()
    with pytest.raises(T.SetError, match="has no Attune XML"):
        T.parts_for(T.TimetableSet("Empty"))


def test_each_part_has_its_likely_cause_and_parts_kept_without_them_are_worked_out_again(tmp_path, monkeypatch):
    """The files' names were given where the files as read were wanted, so no part ever had a cause. Parts an earlier
    version kept have none, and are worked out once more though the XML has not changed."""
    from rstools import splitcause
    xml, reads = _leaf_fall_xml(monkeypatch, tmp_path)
    monkeypatch.setattr(splitcause, "cause", lambda change, part: f"{change.slots} trains retimed")
    tset = T.TimetableSet("May 27", xmls=[xml])
    said = []
    parts = T.parts_for(tset, log=said.append)
    assert parts.causes == {"04/10/27 to 11/12/27": "60 trains retimed"}
    assert not any("could not be worked out" in x for x in said)
    before = T.Parts(parts.report, parts.shown, parts.hidden, parts.stamp)
    assert not T.up_to_date(tset, before) and T.parts_for(tset, before).causes == parts.causes
    monkeypatch.setattr(splitcause, "cause", lambda change, part: "")         # (none clear: not asked for each time)
    parts = T.parts_for(tset, before)
    n = len(reads)
    assert T.up_to_date(tset, parts) and T.parts_for(tset, parts) is parts and len(reads) == n


def test_a_page_is_filled_only_where_its_boxes_are_empty():
    tset = T.TimetableSet("May 27", xmls=["a.xml", "b.xml"], vpts=["p.vpt"])
    wants = {"xml": "xmls", "vpt": "vpts", "cwn": "cwns"}
    assert T.fill({"xml": "", "vpt": "mine.vpt", "cwn": ""}, tset, wants) == {
        "xml": "a.xml; b.xml", "vpt": "mine.vpt", "cwn": ""}
    assert T.fill({"xml": "", "vpt": "mine.vpt"}, tset, wants, again=True)["vpt"] == "p.vpt"
    assert tset.missing() == ["a.xml", "b.xml", "p.vpt"]
    others = ("name", "earlier", "checked", "checklist", "left_out", "added")
    assert [k for k, _l in T.FILES] == [f for f in T.TimetableSet.__dataclass_fields__ if f not in others]


def test_dates_are_kept_exactly():
    span = T._span({"start": "2027-05-16", "end": "2027-10-03", "name": "", "kind": "small", "days": 3,
                    "core": ["2027-05-16", "2027-09-30"]})
    assert span.core is not None and span.core.end == dt.date(2027, 9, 30) and span.kind == "small"
    assert T._dict(span)["core"] == ["2027-05-16", "2027-09-30"]


def test_the_command_makes_shows_checks_and_removes_a_set(tmp_path, monkeypatch):
    import contextlib
    import io

    import TrainPlanningTools as App
    monkeypatch.setattr(T, "store_path", lambda: str(tmp_path / "sets.json"))
    xml, _reads = _leaf_fall_xml(monkeypatch, tmp_path)
    out = tmp_path / "out"
    out.mkdir()

    def run(*argv):
        text, code = io.StringIO(), None
        with contextlib.redirect_stdout(text), contextlib.redirect_stderr(io.StringIO()):
            try:
                App.main(["timetable-set", *argv])
            except SystemExit as exc:
                code = exc.code
        return code, text.getvalue()
    assert run("list")[1].startswith("No timetable sets yet")
    code, said = run("save", "May 27", "--xml", xml)
    assert code is None and "Made the timetable set May 27." in said
    assert "Date split parts: 2 parts: 16/05/27 to 03/10/27, 04/10/27 to 11/12/27." in said
    assert run("save", "Sep 27", "--vpt", str(tmp_path / "none.vpt"))[0] == 2              # (not found)
    code, said = run("save", "Dec 26", "--earlier", "Sep 27")
    assert code == 1 and "There is no timetable set called Sep 27" in said
    run("save", "Dec 26")
    code, said = run("save", "May 27", "--earlier", "dec 26")
    assert "Saved the timetable set May 27." in said
    assert run("list")[1].splitlines() == ["May 27: 1 file, compared with Dec 26; 2 parts: 16/05/27 to 03/10/27, "
                                           "04/10/27 to 11/12/27", "Dec 26: no files"]
    assert f"Attune XML: {xml}" in run("show", "May 27")[1]
    monkeypatch.setattr("rstools.checkall.steps", lambda s, e, k=None: [
        ("Date splits", "", lambda *a: ("", "No date splits.")), ("Merge check", "an Attune XML", None)])
    code, said = run("check", "May 27", "--out", str(out))
    assert "Merge check: not run. Needs an Attune XML." in said and "Checklist.xlsx" in said
    kept = T.find(T.load()[0], "May 27")
    assert kept.checked.endswith(": 1 check done, 1 not run for want of files.")
    assert kept.checklist.endswith("Checklist.xlsx") and not T.record_check("Nobody", "x", "y")
    code, said = run("save", "May 27", "--checks", "merges", "date-splits")
    assert code is None and T.find(T.load()[0], "May 27").left_out == [
        "section4", "associations", "change-summary", "crew-changes", "rsids", "next-day", "berthing-rules",
        "activities", "tprs", "crew-prints"]
    assert "Checks: Date splits, Merge check" in run("show", "May 27")[1]
    assert run("save", "May 27", "--checks", "nothing")[0] == 2
    seen = []
    monkeypatch.setattr("rstools.checkall.steps", lambda s, e, k=None: seen.append(k) or [])
    run("check", "May 27", "--out", str(out), "--checks", "section4")
    assert seen == [["section4"]]
    assert "Removed the timetable set Dec 26" in run("remove", "Dec 26")[1]
    assert run("list")[1].startswith("May 27: 1 file;")


def test_audit5_fuzz_a_damaged_sets_file_gives_no_sets_and_parts_that_read(tmp_path):
    """Audit 5 fuzz, timetable sets: sets or parts of the wrong type, or a part without good dates, never raise."""
    import json
    store = tmp_path / "sets.json"
    good = {"start": "2027-05-16", "end": "2027-10-03", "name": "", "kind": "", "days": 0, "core": None}

    def kept(data):
        store.write_text(json.dumps(data), encoding="utf-8")
        return T.load(str(store))
    assert kept({"sets": 5}) == ([], {})
    assert kept({"sets": "May 27"}) == ([], {})
    assert kept({"parts": 1.5, "sets": [{"name": "May 27"}]})[1] == {}
    store.write_text("[" * 30000 + "]" * 30000, encoding="utf-8")
    assert T.load(str(store)) == ([], {})
    for bad in ({"end": "2027-10-03"}, {**good, "start": 20270516}, {**good, "days": "three"},
                {**good, "days": float("inf")}, {**good, "core": ["2027-05-16"]}, {**good, "core": "x"}, 7):
        sets, parts = kept({"sets": [{"name": "May 27"}], "parts": {
            "May 27": {"report": [good, bad], "shown": [good], "hidden": [], "stamp": []},
            "Dec 26": {"report": [good], "shown": [good], "hidden": [], "stamp": []}}})
        assert [s.name for s in sets] == ["May 27"] and list(parts) == ["Dec 26"], bad
        assert T.parts_text(parts["Dec 26"]) == "no date splits"


def test_audit5_a_set_is_said_to_be_made_only_once_it_is_saved(tmp_path, monkeypatch, capsys):
    """TIM-8: 'Made the timetable set' was printed, and then the save failed."""
    from TrainPlanningTools import timetable_set_cli
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(T, "save", lambda *a, **k: False)
    with pytest.raises(OSError):
        timetable_set_cli(["save", "May 27"])
    assert "Made" not in capsys.readouterr().out


# a set as 5.0.50 saved it (its own kinds of file only)
SET_5_0_50 = {"name": "May 27", "xmls": ["a.xml"], "stp_xmls": ["s.xml"], "vpts": ["a.vpt"], "trent": ["sx.docx"],
              "crew_prints": ["c.docx"], "compendiums": ["b.docx"], "cwns": ["sx.xlsx"], "loadings": ["l.xlsx"],
              "section4": ["s4.pdf"], "trackers": ["t.xlsx"], "earlier": "Dec 26", "checked": "24/12/2026 09:00: 6 "
              "checks done.", "checklist": "Checklist.xlsx", "left_out": ["merges"]}


def test_a_set_saved_by_5_0_50_loads_unchanged_and_the_new_kinds_are_kept(tmp_path):
    """5.0.51 added the route TPRs, platform workings, berthing chart and changes report. 5.0.50 reads only the kinds
    it knows from a newer file, as this version does, so an unknown kind never stops a set from loading."""
    import dataclasses
    import json
    store = tmp_path / "sets.json"
    store.write_text(json.dumps({"version": 1, "sets": [SET_5_0_50], "parts": {}}), encoding="utf-8")
    (tset,), _parts = T.load(str(store))
    new = {"tprs", "workings", "charts", "changes", "added"}
    assert {k: v for k, v in dataclasses.asdict(tset).items() if k not in new} == SET_5_0_50
    assert all(tset.files(k) == [] for k in new - {"added"}) and tset.added == []
    tset.tprs, tset.workings, tset.charts, tset.changes = ["t.pdf"], ["w.xlsx"], ["b.xlsx"], ["c.pdf"]
    T.save([tset], {}, str(store))
    assert T.load(str(store))[0] == [tset]
    kept = json.loads(store.read_text(encoding="utf-8"))
    assert kept["version"] == 1 and {k: v for k, v in kept["sets"][0].items() if k not in new} == SET_5_0_50
    kept["sets"][0]["posters"] = ["later.pdf"]                                   # (a kind of some later version)
    store.write_text(json.dumps(kept), encoding="utf-8")
    assert T.load(str(store))[0] == [tset]


def test_a_dropped_tpr_pdf_goes_to_its_box_and_a_workbook_is_left(tmp_path, monkeypatch):
    from rstools import filekind
    monkeypatch.setattr(filekind, "_first_page", lambda p: "2027 Timetable  Planning\nRules, Sussex"
                        if os.path.basename(p) == "tpr.pdf"
                        else "Working Timetable")
    paths = []
    for name in ("tpr.pdf", "other.pdf", "workings.xlsx"):
        (tmp_path / name).write_bytes(b"x")
        paths.append(str(tmp_path / name))
    placed, left = T.place(paths)
    assert placed == {"tprs": paths[:1]} and left == paths[1:]
    assert T.placed_words(placed, left) == (
        "Added 1 file to Route TPRs. 2 files were left out: drop a workbook on the box it belongs in (CWNs, Loadings, "
        "Associations tracker, Platform workings or Berthing chart), and a changes report on its own.")
