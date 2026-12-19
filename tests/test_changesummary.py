"""The change summary (rstools/changesummary.py): two made-up timetables with planted changes, each found in the
group it belongs to, followed through to the unit diagrams, with its evidence and its reason carried over."""
import datetime as dt
import os
import sys
import zipfile
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools import changesummary as CS  # noqa: E402
from rstools import datesplit as DS  # noqa: E402
from rstools.berthing.xmlread import Move, TrainVersion, UnitDiagram  # noqa: E402
from rstools.stationbook import Call  # noqa: E402

NAMES = {"BTN": "Brighton", "HHE": "Haywards Heath", "TBD": "Three Bridges", "VIC": "London Victoria"}
SPAN = DS.Span(dt.date(2027, 5, 16), dt.date(2027, 12, 11))
DESC = {"1A": "London Victoria and Brighton (fast)", "2H": "Brighton stopping"}


def name(t):
    return NAMES.get(t, t)


def calls(dep, hhe_stops=True, late=0, plat_vic="15", hhe_tbd=10):
    """BTN -> HHE -> TBD -> VIC, departing `dep` minutes after midnight; `late` minutes added from Three Bridges."""
    m = 60
    t_hhe, t_tbd = dep + 15, dep + 15 + hhe_tbd + late
    return [Call("BTN", None, None, dep * m, dep * m, "4", True, True),
            Call("HHE", t_hhe * m if hhe_stops else None, None, (t_hhe + (1 if hhe_stops else 0)) * m, None, "1",
                 hhe_stops, hhe_stops),
            Call("TBD", t_tbd * m, None, (t_tbd + 1) * m, None, "2", True, True),
            Call("VIC", (t_tbd + 40) * m, None, None, None, plat_vic, True, True)]


def plan(trains, diagrams):
    tv = {key: TrainVersion(hc, key, "L", set(range(7)), cs) for key, (hc, cs) in trains.items()}
    ds = []
    for dkey, moves, units in diagrams:
        mv = [Move(tv[k].id, k, "BTN", "VIC", tv[k].calls[0].dep, tv[k].calls[-1].arr, coupled)
              for k, coupled in moves]
        ds.append(UnitDiagram(dkey, "377/4", set(range(5)), "L", 0, mv, start="2027-05-16", end="2027-12-11"))
        for extra in units:
            ds.append(UnitDiagram(extra, "377/4", set(range(5)), "L", 0,
                                  [Move(tv[k].id, k, "BTN", "VIC", tv[k].calls[0].dep, tv[k].calls[-1].arr, c)
                                   for k, c in moves], start="2027-05-16", end="2027-12-11"))
    return SimpleNamespace(trains=tv, diagrams=ds, locations=NAMES)


def timetables():
    """Old and new: 1A01, 1A03 and 1A05 two minutes slower from Haywards Heath to Three Bridges; 2H10 and 2H12 now
    call at Haywards Heath; 1A07 at another platform at Victoria (one train: a smaller change); 2H20 added at 08:00,
    2H22 removed; 1A09 runs with two units; BI1's unit works 2H12 after 1A01 (was 2H10)."""
    old_t = {"a1": ("1A01", calls(360)), "a3": ("1A03", calls(420)), "a5": ("1A05", calls(480)),
             "h10": ("2H10", calls(380, hhe_stops=False)), "h12": ("2H12", calls(440, hhe_stops=False)),
             "a7": ("1A07", calls(540)), "h22": ("2H22", calls(1000)), "a9": ("1A09", calls(600))}
    new_t = {"a1": ("1A01", calls(360, late=2)), "a3": ("1A03", calls(420, late=2)), "a5": ("1A05", calls(480, late=2)),
             "h10": ("2H10", calls(380)), "h12": ("2H12", calls(440)), "a7": ("1A07", calls(540, plat_vic="16")),
             "h20": ("2H20", calls(480)), "a9": ("1A09", calls(600))}
    old_d = [("BI1", [("a1", []), ("h10", [])], []), ("BI2", [("a3", []), ("h12", [])], []), ("BI3", [("a5", [])], []),
             ("BI4", [("a7", [])], []), ("BI5", [("h22", [])], []), ("BI6", [("a9", [])], [])]
    new_d = [("BI1", [("a1", []), ("h12", [])], []), ("BI2", [("a3", []), ("h10", [])], []),
             ("BI3", [("a5", [])], []), ("BI4", [("a7", [])], []), ("BI5", [("h20", [])], []),
             ("BI6", [("a9", ["BI6", "BI7"])], ["BI7"])]
    return plan(old_t, old_d), plan(new_t, new_d)


def summary(**kw):
    old, new = timetables()
    return CS.summarise_sides(CS._Side([old], SPAN, [SPAN]), CS._Side([new], SPAN, [SPAN]), ["old.xml"], ["new.xml"],
                              name,
                              DESC, real=False, crew_from="nowhere", reasons_file=kw.pop("reasons_file", "none.json"),
                              **kw)


def by_kind(s, kind):
    return [g for g in s.groups if g.kind == kind]


def test_each_planted_change_is_found_in_its_group():
    s = summary()
    retime = by_kind(s, CS.RETIME)
    assert [g.heading for g in retime] == ["1A retimed 2 min later from Three Bridges"]
    assert sorted(i.headcode for i in retime[0].items) == ["1A01", "1A03", "1A05"]
    assert retime[0].text == ("3 trains of service group 1A, London Victoria and Brighton (fast), run 2 min later "
                              "from Three Bridges (Mon–Fri). Where the time comes from: running time +2 min.")
    # the slower section is the retime's cause: folded into it, not listed again
    assert not by_kind(s, CS.SECTION)
    assert any("Haywards Heath to Three Bridges is 2 min longer for all of them" in e for e in retime[0].evidence)
    stops = by_kind(s, CS.STOPS_ADDED)
    assert [g.heading for g in stops] == ["Calls added at Haywards Heath"]
    assert sorted(i.headcode for i in stops[0].items) == ["2H10", "2H12"]
    # calling there makes them a minute later from there: said in the stop's group, not a group of its own
    assert stops[0].text.endswith("They are 1 min later from Haywards Heath.")
    assert [g.heading for g in by_kind(s, CS.ADDED)] == ["1 train added in the morning peak: 2H"]
    assert [g.heading for g in by_kind(s, CS.REMOVED)] == ["1 train removed in the evening peak: 2H"]
    assert [g.heading for g in by_kind(s, CS.FORMATION)] == ["1A formations lengthened"]
    assert by_kind(s, CS.FORMATION)[0].text.endswith(
        "lengthened (Mon–Fri): now 377/4 + 377/4 (8 cars, 486 seats), was 377/4 (4 cars, 243 seats): 243 more seats.")
    # a one-train platform change whose unit's next working stays the same: a smaller change
    assert not by_kind(s, CS.PLATFORMS)
    assert [i.headcode for i in s.smaller] == ["1A07"]
    assert s.groups[0].weight >= s.groups[-1].weight                     # (largest first)


def test_groups_are_followed_through_to_the_diagrams():
    s = summary()
    retime = by_kind(s, CS.RETIME)[0]
    assert retime.leads_on
    assert retime.knock_on == ["Worked by 3 unit diagrams in the new timetable, 2 of them changed.",
                               "BI1: after 1A01 its unit now works 2H12 (was 2H10)."]
    stops = by_kind(s, CS.STOPS_ADDED)[0]
    assert stops.knock_on == ["Worked by 2 unit diagrams in the new timetable, 2 of them changed."]
    assert by_kind(s, CS.ADDED)[0].knock_on == ["Worked by 1 unit diagram in the new timetable, which changed."]
    assert ["Mon", "Unit diagrams", 6, 7] in s.figures and ["Mon", "Trains", 8, 8] in s.figures
    assert ["Mon", "Most units out at once", "2 at 07:00", "4 at 08:00"] in s.figures
    assert not any(r[0] in ("Sat", "Sun") for r in s.figures)          # (no trains on either side)


def test_a_group_with_no_evidence_says_so_and_the_document_is_written(tmp_path):
    s = summary()
    path = CS.write(s, str(tmp_path), "summary")
    assert os.path.basename(path) == "summary.docx"
    with zipfile.ZipFile(path) as z:
        doc = z.read("word/document.xml").decode()
    assert CS.NO_EVIDENCE in doc
    assert doc.count(CS.REF_PREFIX) == len(s.groups)           # (each group's heading carries its bookmark)
    assert "Smaller changes" in doc and "1A07" in doc and "Figures before and after" in doc
    assert "Crew turns are not shown" in doc


def test_reasons_are_read_back_from_a_finished_summary_and_suggested_next_time(tmp_path):
    s = summary()
    path = CS.write(s, str(tmp_path), "first")
    retime = by_kind(s, CS.RETIME)[0]
    with zipfile.ZipFile(path) as z:
        parts = {n: z.read(n) for n in z.namelist()}
    doc = parts["word/document.xml"].decode()
    head, tail = doc.split(retime.ref, 1)
    tail = tail.replace(f"{CS.REASON_LABEL} <", f"{CS.REASON_LABEL} New 2 minute timing at Three Bridges <", 1)
    parts["word/document.xml"] = (head + retime.ref + tail).encode()
    edited = tmp_path / "edited.docx"
    with zipfile.ZipFile(edited, "w") as z:
        for n, data in parts.items():
            z.writestr(n, data)
    assert CS.read_reasons(str(edited)) == {retime.ref: "New 2 minute timing at Three Bridges"}
    kept = str(tmp_path / "reasons.json")
    again = summary(reasons_from=[str(edited)], reasons_file=kept)
    assert by_kind(again, CS.RETIME)[0].reason == "New 2 minute timing at Three Bridges"
    assert CS.load_reasons(kept) == {retime.ref: "New 2 minute timing at Three Bridges"}
    later = summary(reasons_file=kept)                                   # (kept: no document needed next time)
    assert by_kind(later, CS.RETIME)[0].reason == "New 2 minute timing at Three Bridges"
    assert all(g.reason == "" for g in later.groups if g.kind != CS.RETIME)
    path2 = CS.write(later, str(tmp_path), "second")
    with zipfile.ZipFile(path2) as z:
        assert "New 2 minute timing at Three Bridges (suggested" in z.read("word/document.xml").decode()


def test_evidence_from_the_tprs_names_the_groups_places(monkeypatch):
    from rstools.timetable.doccompare import CHANGED, DocItem
    item = DocItem("SRT | Haywards Heath | Three Bridges", "Sectional running times", "Haywards Heath to Three Bridges",
                   CHANGED, [("Class 377", "10", "12")], where="KS.pdf p12")
    monkeypatch.setattr(CS, "doc_changes", lambda kind, old, new, log: [item] if kind == "TPR" and old else [])
    s = summary(tprs=(["old.pdf"], ["new.pdf"]))
    retime = by_kind(s, CS.RETIME)[0]
    assert "TPRs: Haywards Heath to Three Bridges (changed, Class 377: 10 to 12), KS.pdf p12." in retime.evidence
    assert all(not e.startswith("TPRs") for g in s.groups if g.kind == CS.ADDED for e in g.evidence)
    assert any("TPRs" in line for line in s.about)


def write_pair(folder, others=0):
    """Two real Attune XMLs (old.xml, new.xml) in `folder`: in the new one 1A01 and 1A03 leave Haywards Heath two
    minutes later, and 2H05 is added. The smoke list's change-summary run uses them. `others`: how many unchanged
    trains (1A11, 1A13...) to add to both, an hour apart from 09:00 (the change check's comparison trains)."""
    import test_berthing as B
    os.makedirs(folder, exist_ok=True)

    def legs(dep, late=0):
        h, m = divmod(dep, 60)
        t = lambda mins: f"{mins // 60:02d}:{mins % 60:02d}:00"   # noqa: E731
        return [("BRGHTN", t(dep), "HYWRDSH", t(dep + 15), "4", "1"),
                ("HYWRDSH", t(dep + 16 + late), "VICTRIC", t(dep + 60 + late), "1", "15")]

    def side(late, extra):
        trains = [B.train("1A01", "1", legs(360, late)), B.train("1A03", "2", legs(420, late))]
        diagrams = [B.diagram(1, "377/4", [("BRGHTN", legs(360, late)[0][1], "VICTRIC", legs(360, late)[1][3], "1A01",
                                            "1", [])], "Stabld"),
                    B.diagram(2, "377/4", [("BRGHTN", legs(420, late)[0][1], "VICTRIC", legs(420, late)[1][3], "1A03",
                                            "2", [])], "Stabld")]
        for k in range(others):
            dep, head = 540 + 60 * k, f"1A{11 + 2 * k:02d}"
            trains.append(B.train(head, str(10 + k), legs(dep)))
            diagrams.append(B.diagram(10 + k, "377/4", [("BRGHTN", legs(dep)[0][1], "VICTRIC", legs(dep)[1][3], head,
                                                        str(10 + k), [])], "Stabld"))
        if extra:
            trains.append(B.train("2H05", "3", legs(480)))
            diagrams.append(B.diagram(3, "377/4", [("BRGHTN", "08:00:00", "VICTRIC", "09:00:00", "2H05", "3", [])],
                                      "Stabld"))
        return B.xml(trains, diagrams)
    for n, late, extra in (("old.xml", 0, False), ("new.xml", 2, True)):
        with open(os.path.join(folder, n), "w", encoding="utf-8") as fh:
            fh.write(side(late, extra))
    return os.path.join(folder, "old.xml"), os.path.join(folder, "new.xml")


def test_two_real_xmls_give_a_word_summary(tmp_path):
    old, new = write_pair(str(tmp_path / "in"))
    res = CS.run([old], [new], str(tmp_path), real=False, reasons_file=str(tmp_path / "none.json"))
    assert os.path.basename(res.path) == "Change summary – old to new.docx"
    with zipfile.ZipFile(res.path) as z:
        doc = z.read("word/document.xml").decode()
    assert "1A retimed 2 min later from Haywards Heath" in doc and "1 train added in the morning peak: 2H" in doc
    assert res.summary.startswith("2 groups of changes found (3 trains)")


def test_side_by_side_lists_the_same_groups(tmp_path):
    """Side by side's read-only list: one item per group, with its trains, as the document has them."""
    from rstools.live import adapters
    from rstools.live.model import ADDED
    old, new = write_pair(str(tmp_path))
    res = adapters.compute("changesum", {"xa": [old], "xb": [new]})
    s = CS.summarise([old], [new], real=False)
    assert [i.label for i in res.items if i.group == "Groups"] == [g.heading for g in s.groups]
    added = [i for i in res.items if i.state == ADDED]
    assert added and added[0].rows[0].cells[0].startswith("2H05")
    assert res.columns[:2] == ["Train", "Days"]


def test_changes_of_different_sizes_share_a_group_by_their_direction():
    """A retime or section change is grouped by where it is and which way it goes, its minutes given as a range;
    trains added one to a time band are put together by service group and days."""
    assert CS._range([60, 60]) == "1 min" and CS._range([60, -180, 120]) == "1 to 3 min"
    one = SimpleNamespace(headcode="2H30")
    two = SimpleNamespace(headcode="2H32")
    three = SimpleNamespace(headcode="2H34")
    found = {(CS.ADDED, "2H", "morning peak", (0,)): [one], (CS.ADDED, "2H", "late evening", (0,)): [two],
             (CS.ADDED, "2H", "off-peak", (5,)): [three]}
    out = CS.spread_out(found)
    assert out[(CS.ADDED, "2H", CS.SPREAD, (0,))] == [one, two]
    assert out[(CS.ADDED, "2H", "off-peak", (5,))] == [three]          # (alone on its days: as it was)
    assert CS.SMALL_MOST[CS.SECTION] == 2 and CS.SMALL_MOST[CS.RETIME] == 1


def test_audit5_real_running_is_found_between_two_stations():
    """Audit 5 (EN-2): a section's ends were turned into station codes and compared with Live's TIPLOCs, so a
    section with a station at either end never had evidence."""
    import datetime as dt
    from rstools import changesummary as CS, trainchange as TC
    from rstools.livefeed import delays as D
    h = 8 * 3600
    svc = D.Service("1A10", "BRGHTN", "VICTRIC", h, h + 3600)
    pts = [D.Point("BRGHTN", True, h, h, h + 60, 60), D.Point("HYWRDSH", True, h + 1200, h + 1200, h + 1500, 300)]
    day = D.Day(svc, dt.date(2026, 11, 2), D.LIVE, pts, None)
    run = CS.Running([day] * 3, (dt.date(2026, 11, 1), dt.date(2026, 11, 30)))
    stops = (TC.Stop("BRGHTN", None, h), TC.Stop("HYWRDSH", h + 1200, h + 1260))
    item = CS.Item(TC.Change("1A10", ((TC.RETIMED, ""),), TC.Run("1A10", stops), TC.Run("1A10", stops)), (0,))
    got = CS.running_evidence(run, [item], [("BRGHTN", "HYWRDSH")], lambda x: x)
    assert len(got) == 1 and "BRGHTN" in got[0] and "4.0 minutes" in got[0]


def test_audit5_a_train_just_after_midnight_stays_in_the_late_evening():
    """Audit 5 (EN-8): 00:30 past midnight (24:30) was folded to 00:30 and put with the early-morning starters."""
    from rstools import changesummary as CS
    assert CS.band(24 * 3600 + 1800) == "late evening" and CS.band(23 * 3600 + 1800) == "late evening"
    assert CS.band(5 * 3600 + 1800) == "early morning" and CS.band(30 * 3600 + 1800) == "early morning"


def test_audit5_a_train_rerouted_between_the_same_ends_is_named_as_a_smaller_change():
    """Audit 5 (EN-5): a reroute that keeps both ends (now via another place) was counted in the totals but went
    into no group, so the summary never named it."""
    m = 60

    def route(via):
        return [Call("BTN", None, None, 700 * m, 700 * m, "4", True, True),
                Call(via, None, None, 720 * m, None, "", False, False),
                Call("VIC", 760 * m, None, None, None, "15", True, True)]
    old = plan({"r": ("1A11", route("TBD"))}, [("BI1", [("r", [])], [])])
    new = plan({"r": ("1A11", route("ECR"))}, [("BI1", [("r", [])], [])])
    s = CS.summarise_sides(CS._Side([old], SPAN, [SPAN]), CS._Side([new], SPAN, [SPAN]), ["old.xml"], ["new.xml"],
                           name, DESC, real=False, crew_from="nowhere", reasons_file="none.json")
    assert [i.headcode for i in s.smaller] == ["1A11"]



def test_audit5_no_folder_saves_into_downloads(tmp_path, monkeypatch):
    """RW-4: with no folder given (the command line without --out) the summary goes to Downloads, not the current
    folder."""
    from rstools import fsutil
    old, new = write_pair(str(tmp_path / "in"))
    here = tmp_path / "here"
    here.mkdir()
    monkeypatch.chdir(here)
    res = CS.run([old], [new], "", real=False, reasons_file=str(tmp_path / "none.json"))
    assert os.path.dirname(res.path) == fsutil.downloads_dir() and os.path.isfile(res.path)
    assert os.listdir(here) == []



def test_audit5_the_kept_reasons_are_read_under_a_size_limit(tmp_path, monkeypatch):
    """RW-11: the kept reasons file is read only up to a limit from rstools/limits.py."""
    import json
    from rstools import limits
    kept = tmp_path / "reasons.json"
    kept.write_text(json.dumps({"a": "New timing at Three Bridges"}), encoding="utf-8")
    assert CS.load_reasons(str(kept)) == {"a": "New timing at Three Bridges"}
    monkeypatch.setattr(limits, "_cache", {**limits.DEFAULTS, "SETTINGS_CSV_MAX_BYTES": 10})
    assert CS.load_reasons(str(kept)) == {}


def test_audit5_fuzz_a_reasons_file_that_cannot_be_read_says_so_plainly(tmp_path):
    """Audit 5 fuzz, changesummary: a reasons file nested too deeply reads as none; a Word file that is not one
    (no document part) or that is damaged gives a plain message, not Python's own wording."""
    import pytest
    deep = tmp_path / "reasons.json"
    deep.write_text("[" * 200_000 + "]" * 200_000, encoding="utf-8")
    assert CS.load_reasons(str(deep)) == {}
    empty = tmp_path / "empty.docx"
    with zipfile.ZipFile(empty, "w") as z:
        z.writestr("other.xml", "<x/>")
    with pytest.raises(ValueError) as got:
        CS.read_reasons(str(empty))
    assert str(got.value) == "it is not a Word file, or it is damaged"
    with pytest.raises(ValueError) as got:
        CS.read_reasons(str(tmp_path / "gone.docx"))
    assert str(got.value).startswith("it could not be opened: ") and "Errno" not in str(got.value)


# ----------------------------------------------------------------------------------------------- where time comes from
def vpt_of(path, trains, allow):
    """A VPT of the made-up trains (hc, calls) running Monday to Friday, each leg's allowances from
    allow[(hc, from, to)] (seconds: engineering, pathing, performance, adjustment)."""
    from tests import vpt_fixture
    rows = []
    for n, (hc, cs) in enumerate(trains, 1):
        rows.append(vpt_fixture.row(vpt_fixture.TRAIN, {0: "01", 1: f"{hc}BS  ", 2: "20270516", 3: "L", 6: str(n),
                                                         8: "BTN", 9: "VIC", 12: "20271211", 13: "62"}))
        for k, (a, b) in enumerate(zip(cs, cs[1:]), 1):
            got = allow.get((hc, a.loc, b.loc), (0, 0, 0, 0))
            rows.append(vpt_fixture.row(vpt_fixture.LEG, {0: "04", 1: str(n), 2: str(k), 3: a.loc, 4: b.loc,
                                                           9: str(b.arr if b.arr is not None else b.dep),
                                                           11: str(a.dep), 26: "S",
                                                           **{22 + i: str(x) for i, x in enumerate(got)}}))
    return vpt_fixture.write(path, "20270516", "20271211", rows)


def test_a_running_time_change_is_split_into_allowances_and_the_sectional_running_time(tmp_path):
    old, new = timetables()
    trains = [("1A01", 360), ("1A03", 420), ("1A05", 480)]
    old_vpt = vpt_of(tmp_path / "old.vpt", [(hc, calls(d)) for hc, d in trains], {})
    new_vpt = vpt_of(tmp_path / "new.vpt", [(hc, calls(d, late=2)) for hc, d in trains],
                     {("1A01", "HHE", "TBD"): (0, 120, 0, 0), ("1A03", "HHE", "TBD"): (0, 0, 60, 0)})
    s = CS.summarise_sides(CS._Side([old], SPAN, [SPAN], CS.Allowances([old_vpt])),
                           CS._Side([new], SPAN, [SPAN], CS.Allowances([new_vpt])), ["old.xml"], ["new.xml"], name,
                           DESC, real=False, crew_from="nowhere", reasons_file="none.json")
    assert by_kind(s, CS.RETIME)[0].text.endswith(
        "Where the time comes from: pathing allowance +2 min (1 train); performance allowance +1 min, sectional "
        "running time +1 min (1 train); sectional running time +2 min (1 train).")
    assert any("each allowance and the sectional running time, from each timetable's VPT" in a for a in s.about)


def test_a_retime_from_a_later_start_or_a_longer_dwell_says_so():
    def run(dep, dwell=60, late=0):
        return CS.TC.Run("1A01", (CS.TC.Stop("BTN", None, dep), CS.TC.Stop("HHE", dep + 900, dep + 900 + dwell),
                                  CS.TC.Stop("VIC", dep + 3000 + late, None)))
    def item(a, b):
        return CS.Item(CS.TC.Change("1A01", ((CS.TC.RETIMED, ""),), b, a), (0,))
    assert CS.retime_cause(item(run(3600), run(3720)), None, None) == [(CS.START, "", 120)]
    assert CS.retime_cause(item(run(3600), run(3600, dwell=120)), None, None) == [(CS.DWELL, "HHE", 60)]
    assert CS.cause_line([[(CS.DWELL, "HHE", 60)]], name) == \
        "Where the time comes from: dwell at Haywards Heath +1 min."
    assert CS.retime_cause(item(run(3600), run(3600, late=-30)), None, None) == [(CS.RUNNING, "", -30)]
    assert CS.cause_line([[(CS.RUNNING, "", -30)]], name) == "Where the time comes from: running time -0.5 min."
    # starting further back at a new place: the old start's shift is the start, not a dwell there
    longer = CS.TC.Run("1A01", (CS.TC.Stop("PRP", None, 3000), CS.TC.Stop("BTN", 3420, 3480),
                                CS.TC.Stop("HHE", 4500, 4560), CS.TC.Stop("VIC", 6600, None)))
    assert CS.retime_cause(item(run(3600), longer), None, None) == [(CS.START, "", -120)]


def test_a_formation_says_each_unit_type_with_its_cars_and_seats():
    from rstools.statspack.fleet import FleetTable
    fleet = FleetTable.load(os.path.join(os.path.dirname(CS.__file__), "statspack", "fleet_default.csv"))
    assert CS.formation_text(("377/4", "387/1"), fleet) == "377/4 + 387/1 (8 cars, 468 seats)"
    assert CS.formation_text(("377/1",), fleet) == "377/1 (4 cars, 243 seats)"        # (diagrammed as a 377/4)
    assert CS.formation_text(("999/9",), fleet) == "999/9"
    assert CS.seat_change(("377/4",), ("387/1", "387/1"), fleet) == 207
    stops = (CS.TC.Stop("BTN", None, 3600), CS.TC.Stop("VIC", 7200, None))
    a, b = CS.TC.Run("1A01", stops, 2, ("377/4",), ("377/4", "377/4")), CS.TC.Run("1A01", stops, 1, ("377/4",))
    items = [CS.Item(CS.TC.Change(hc, ((CS.TC.FORMATION, ""),), b, a), (0,)) for hc in ("1A01", "1A03")]
    assert CS.formation_words(items, fleet) == (
        "now 377/4 (4 cars, 243 seats), was 377/4 + 377/4 (8 cars, 486 seats): 243 fewer seats (2 trains). In all, "
        "486 fewer seats on these trains each day they run.")
    # each train's own row gives its formation now and before, with cars and seats (the owner, after 5.0.8)
    rows = CS.train_rows(items, name, None, fleet)
    assert [r[6] for r in rows] == ["now 377/4 (4 cars, 243 seats), was 377/4 + 377/4 (8 cars, 486 seats): 243 "
                                    "fewer seats"] * 2
    added = CS.Item(CS.TC.Change("2H20", ((CS.TC.ADDED, ""),), a, None), (0,))
    assert CS.train_rows([added], name, None, fleet)[0][6] == "formation 377/4 + 377/4 (8 cars, 486 seats)"


def test_views_passenger_only_major_only_and_chosen_service_groups():
    """5.0.8, the owner's ask: what a summary shows can be narrowed."""
    major = summary(view=CS.View(major_only=True))
    kinds = {g.kind for g in major.groups}
    assert CS.RETIME not in kinds and not major.smaller                 # (2 min: under the major change's 3 min)
    assert {CS.STOPS_ADDED, CS.ADDED, CS.REMOVED, CS.FORMATION} <= kinds
    assert any(line.startswith("Shown: major changes only") for line in major.about)
    only_2h = summary(view=CS.View(service_groups=CS.view_groups("2h ;")))
    assert {i.group for g in only_2h.groups for i in g.items} == {"2H"} and not only_2h.smaller
    assert CS.view_groups("1A, 2h 1a") == ("1A", "2H")
    ecs = CS.Item(SimpleNamespace(headcode="5A01", was=None, run=SimpleNamespace(headcode="5A01")), (0,))
    pax = CS.Item(SimpleNamespace(headcode="1A01", was=None, run=SimpleNamespace(headcode="1A01")), (0,))
    view = CS.View(passenger_only=True)
    assert not view.keeps(ecs) and view.keeps(pax) and CS.View().keeps(ecs)


def test_the_simple_view_gives_a_line_a_service_group(tmp_path):
    s = summary(view=CS.View(layout=CS.SIMPLE, order=CS.BY_GROUP))
    rows = CS.service_lines(s)
    assert [r[0] for r in rows] == ["1A", "2H"]
    assert rows[0][2] == 5 and rows[0][3] == ("3 trains retimed (2 min later); 1 train with a longer or shorter "
                                              "formation (243 more seats each day they run); 1 train with "
                                              "platforms changed.")
    assert rows[1][3] == ("1 train added; 1 train removed; 2 trains retimed (1 min later); 2 trains with stops added "
                          "or dropped.")
    assert [sec.title for sec in CS.doc_sections(s)] == ["What was compared", "Changes by service group",
                                                          "The changes in short", "Figures before and after"]
    assert [CS.service_group_of(g) for g in s.groups] == sorted(CS.service_group_of(g) for g in s.groups)
    path = CS.write(s, str(tmp_path), "simple")
    assert os.path.isfile(path)


def test_polish_after_5_0_13_history_side_by_side_vpts_and_blank_unit_types(tmp_path, monkeypatch):
    """The review after 5.0.13: a narrowed summary keeps no history; Side by side follows Timing Tools' Show and
    Service groups; a VPT for one timetable only is refused everywhere; a diagram with no unit type adds none."""
    from rstools.live import adapters, choices as live
    old, new = write_pair(str(tmp_path / "in"))
    kept = []
    monkeypatch.setattr(CS, "keep_history", lambda s, log=None: kept.append(s))
    said = []
    res = CS.run([old], [new], str(tmp_path), real=False, reasons_file=str(tmp_path / "none.json"), log=said.append,
                 view=CS.View(service_groups=("9Z",)))
    assert not kept and "Note: the change history is kept only from a summary that shows every change." in said
    assert res.summary.startswith("0 groups of changes found")
    with zipfile.ZipFile(res.path) as z:
        doc = z.read("word/document.xml").decode()
    assert "No train changes of the kind chosen between the two timetables" in doc
    CS.run([old], [new], str(tmp_path), real=False, reasons_file=str(tmp_path / "none.json"))
    assert len(kept) == 1
    # Side by side: the same view as Timing Tools, and a note saying so
    got = adapters.change_summary([old], [new], lambda m: None, {"cs_groups": "2H"})
    assert [it.label for it in got.items] == ["1 train added in the morning peak: 2H"]
    assert live.run_options("changesum", {"passenger_only": False, "check_header": True, "check_timing": True},
                            True, None, None, changes={"cs_pax": True, "cs_layout": "simple"})["changes"] == {
        "cs_pax": True, "cs_major": None, "cs_groups": None}
    assert live.uses_note("changesum", True, changes={"cs_pax": True, "cs_groups": "1a"}) == (
        "Follows Timing Tools' change summary choices: passenger trains only; service groups 1A only.", "timing")
    assert live.uses_note("changesum", True, changes={})[0].endswith("every change.")
    # one VPT only
    vpt = tmp_path / "in" / "old.vpt"
    vpt.write_text("x")
    with pytest.raises(CS.SummaryError, match="Give the VPT of both timetables, or of neither"):
        CS.summarise([old, str(vpt)], [new], real=False)
    # no unit type given
    stops = (CS.TC.Stop("BTN", None, 3600), CS.TC.Stop("VIC", 7200, None))
    blank = CS.TC.Run("1A01", stops, 1, ("",), ("",))
    assert CS.formation_of(blank) == () and CS._cars_seats((), None) == (None, None)
    added = CS.Item(CS.TC.Change("1A01", ((CS.TC.ADDED, ""),), blank, None), (0,))
    assert CS.train_rows([added], name, None)[0][6] == ""
