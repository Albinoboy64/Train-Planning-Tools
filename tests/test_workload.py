"""How much work each timetable change was (rstools.workload; synthetic XMLs and crew turns only)."""
import datetime
import os
import sys

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools import workload as W
from test_berthing import diagram, train

D = datetime.date


def _xml(trains, diagrams, start, end, plan="L"):
    return (f'<diagramExchange plantype="{plan}" startdate="{start}" enddate="{end}" '
            'xmlns="http://www.tracsis.com/TTVP_Interface">'
            f'<trainList>{"".join(trains)}</trainList><locationList>'
            '<location tiploc="BRGHTN" longDesc="Brighton"/><location tiploc="HOVE" longDesc="Hove"/>'
            f'</locationList><diagramList><unitDiagramList>{"".join(diagrams)}</unitDiagramList></diagramList>'
            '</diagramExchange>')


def _t(hc, key, dep, arr, start="", end="", plan="L"):
    t = train(hc, key, [("BRGHTN", dep, "HOVE", arr, "1", "1")], plan=plan)
    return t.replace(f'planType="{plan}"', f'planType="{plan}" validFrom="{start}" validUntil="{end}"') if start else t


def _d(num, moves, start="", end="", plan="L"):
    d = diagram(num, "377/4", [("BRGHTN", dep, "HOVE", arr, hc, key, []) for hc, key, dep, arr in moves], "Stabld",
                plan=plan)
    return d.replace(f'<unitDiagram id="{num}"', f'<unitDiagram id="{num}" startdate="{start}" enddate="{end}"') \
        if start else d


def make_smoke(folder):
    """The smoke list's timetable work run: the three made-up timetables in folder/work."""
    import pathlib
    out = pathlib.Path(folder) / "work"
    out.mkdir(parents=True, exist_ok=True)
    december_proof(out)
    return three_timetables(out)


def three_timetables(tmp_path):
    """May 26: 1A01 06:00 and 1A02 07:00, both on BI1. Dec 26: 1A01 retimed to 06:05, 1A03 added on a new BI2.
    May 27: as December, but from 16/09/27 1A02 runs at 07:30 (a date split of BI1)."""
    may26 = _xml([_t("1A01", "1", "06:00:00", "06:10:00"), _t("1A02", "2", "07:00:00", "07:10:00")],
                 [_d(1, [("1A01", "1", "06:00:00", "06:10:00"), ("1A02", "2", "07:00:00", "07:10:00")])],
                 "2026-05-17", "2026-12-12")
    dec26 = _xml([_t("1A01", "1", "06:05:00", "06:15:00"), _t("1A02", "2", "07:00:00", "07:10:00"),
                  _t("1A03", "3", "08:00:00", "08:10:00")],
                 [_d(1, [("1A01", "1", "06:05:00", "06:15:00"), ("1A02", "2", "07:00:00", "07:10:00")]),
                  _d(2, [("1A03", "3", "08:00:00", "08:10:00")])], "2026-12-13", "2027-05-15")
    may27 = _xml([_t("1A01", "1", "06:05:00", "06:15:00"),
                  _t("1A02", "2", "07:00:00", "07:10:00", "2027-05-16", "2027-09-15"),
                  _t("1A02", "4", "07:30:00", "07:40:00", "2027-09-16", "2027-12-11"),
                  _t("1A03", "3", "08:00:00", "08:10:00")],
                 [_d(1, [("1A01", "1", "06:05:00", "06:15:00"), ("1A02", "2", "07:00:00", "07:10:00")],
                     "2027-05-16", "2027-09-15"),
                  _d(1, [("1A01", "1", "06:05:00", "06:15:00"), ("1A02", "4", "07:30:00", "07:40:00")],
                     "2027-09-16", "2027-12-11"),
                  _d(2, [("1A03", "3", "08:00:00", "08:10:00")])], "2027-05-16", "2027-12-11")
    paths = []
    for name, text in (("May 27.xml", may27), ("May 26.xml", may26), ("Dec 26.xml", dec26)):     # (any order)
        p = tmp_path / name
        p.write_text(text)
        paths.append(str(p))
    return paths


def _made(path, day):
    """The XML saying it was exported on `day`."""
    path.write_text(path.read_text().replace("<diagramExchange ", f'<diagramExchange creationdate="{day}T09:00:00Z" '))


def december_proof(folder, made="2026-08-01"):
    """December's first proof: 1A03 not there yet, and 1A02 with a split version from 01/03/27 that the last proof
    dropped."""
    p = folder / "Dec 26 proof 1.xml"
    p.write_text(_xml([_t("1A01", "1", "06:05:00", "06:15:00"),
                       _t("1A02", "2", "07:00:00", "07:10:00", "2026-12-13", "2027-02-28"),
                       _t("1A02", "5", "07:20:00", "07:30:00", "2027-03-01", "2027-05-15")],
                      [_d(1, [("1A01", "1", "06:05:00", "06:15:00"), ("1A02", "2", "07:00:00", "07:10:00")],
                          "2026-12-13", "2027-02-28"),
                       _d(1, [("1A01", "1", "06:05:00", "06:15:00"), ("1A02", "5", "07:20:00", "07:30:00")],
                          "2027-03-01", "2027-05-15")], "2026-12-13", "2027-05-15"))
    _made(p, made)
    return str(p)


def test_rework_sets_each_proof_against_the_one_before_and_leaves_the_work_alone(tmp_path):
    """Three proofs of December: the first against the second is 1A03 added and 1A02's split version gone; the second
    and the last are the same. The change from May to December is the last proof's alone."""
    paths = three_timetables(tmp_path)[1:]                          # (May 26, Dec 26)
    first = december_proof(tmp_path)
    second = tmp_path / "Dec 26 proof 2.xml"
    second.write_text((tmp_path / "Dec 26.xml").read_text())
    _made(second, "2026-09-10")
    _made(tmp_path / "Dec 26.xml", "2026-10-01")
    tts, steps, warnings = W.measure([paths[1], str(second), first, paths[0]], proofs=True)
    assert not warnings and [t.name for t in tts] == ["May 26", "Dec 26"]
    assert [p.name for p in tts[1].proofs] == ["Dec 26 proof 1", "Dec 26 proof 2"]
    assert steps[0].areas == W.measure(paths)[1][0].areas
    one, two = W.rework_rounds(tts)
    t, d = one.areas["trains"], one.areas["diagrams"]
    assert (t.changed, t.new, t.splits, t.split_items, t.work) == (1, 1, 1, 1, 2)
    assert (d.changed, d.new, d.splits) == (1, 1, 0)                 # (BI1's split works the same trains)
    assert two.areas["trains"].work == two.areas["diagrams"].work == 0
    rows = W.rework_rows([one, two], steps)
    assert [r[0] for r in rows] == [1, 2, "All"]
    assert rows[-1][-2:] == [1.0, 1.0]                               # (2 trains of rework, 2 in the change)
    late = W.after_cutoffs(tts, W.parse_cutoffs("10/09/2026; 09/09/2026"))
    assert [(r.before.name, r.areas["trains"].work) for r in late] == [("Dec 26 proof 1", 2), ("Dec 26 proof 2", 0)]


def test_a_split_version_that_stays_the_same_is_not_rework(tmp_path):
    """May 27's split of 1A02 is in both proofs: nothing changed. Moved to other dates, it is one change."""
    three_timetables(tmp_path)
    old, new = tmp_path / "May 27.xml", tmp_path / "May 27 proof 2.xml"
    new.write_text(old.read_text())
    _made(old, "2026-11-01")
    _made(new, "2026-12-01")
    tts, _s, _w = W.measure([str(new), str(old)], proofs=True)
    assert W.rework_rounds(tts)[0].areas["trains"].work == 0
    new.write_text(new.read_text().replace("2027-09-15", "2027-09-22").replace("2027-09-16", "2027-09-23"))
    tts, _s, _w = W.measure([str(new), str(old)], proofs=True)
    a = W.rework_rounds(tts)[0].areas["trains"]
    assert (a.changed, a.splits, a.work) == (0, 1, 1)


def test_the_workbook_shows_rework_and_the_cut_off_only_when_asked(tmp_path):
    paths = three_timetables(tmp_path)[1:]
    first = december_proof(tmp_path)
    _made(tmp_path / "Dec 26.xml", "2026-10-01")
    out = tmp_path / "out"
    out.mkdir()
    res = W.run([*paths, first], str(out), rework=True, cutoffs="01/09/2026; 01/07/2026; 01/01/2028")
    wb = openpyxl.load_workbook(res.path)
    assert wb.sheetnames[-2:] == ["Rework", "After Cut-off"]
    assert "Dec 26: 1 round of rework, 2 trains and 1 unit diagram of work." in res.summary
    assert "Dec 26 after 01/09/2026: 2 trains and 1 unit diagram of work." in res.summary
    said = " ".join(res.warnings)
    assert "no XML of Dec 26 was exported on or before the cut-off date 01/07/2026" in said
    assert "no timetable starts after the cut-off date 01/01/2028" in said
    plain = openpyxl.load_workbook(W.run(paths, str(out)).path)
    assert "Rework" not in plain.sheetnames and "After Cut-off" not in plain.sheetnames
    with pytest.raises(W.WorkError, match="not a cut-off date"):
        W.parse_cutoffs("September")


def test_proofs_that_do_not_say_when_they_were_exported_keep_their_order(tmp_path):
    paths = three_timetables(tmp_path)[1:]
    late = tmp_path / "Dec 26 later.xml"
    late.write_text((tmp_path / "Dec 26.xml").read_text())
    said = []
    tts = W.timetables([*paths, str(late)], said.append, proofs=True)
    assert tts[1].name == "Dec 26 later" and "taken in the order given" in said[0]
    tts[1].survey = tts[0].survey = None
    assert W.after_cutoffs(tts, W.parse_cutoffs("01/09/2026"), said.append) == []
    assert "not every XML" in said[-1]
    W.rework_rounds(tts[:1], said.append)
    assert "no rework to count" in said[-1]


def test_each_change_is_counted_with_its_splits_and_set_against_the_change_before(tmp_path):
    tts, steps, warnings = W.measure(three_timetables(tmp_path))
    assert [t.name for t in tts] == ["May 26", "Dec 26", "May 27"] and not warnings
    first, second = steps
    t1, d1 = first.areas["trains"], first.areas["diagrams"]
    assert (t1.changed, t1.new, t1.gone, t1.splits, t1.work) == (2, 1, 0, 0, 2)       # 1A01 retimed, 1A03 added
    assert (d1.changed, d1.new, d1.work) == (1, 1, 1)                 # BI2 new; BI1 works the same trains
    assert first.kinds["Retimed"] == 1 and first.kinds["Added"] == 1
    t2, d2 = second.areas["trains"], second.areas["diagrams"]
    assert (t2.changed, t2.splits, t2.split_items, t2.work) == (0, 1, 1, 1)           # 1A02's split version
    assert d2.work == 0                                               # (BI1's split works the same trains)
    assert W.against(t2, t1) == 0.5                                   # half the train work of the change before
    assert "crew" not in second.areas


def test_the_workbook_says_more_or_less_work_than_the_change_before(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    res = W.run(three_timetables(tmp_path), str(out), weights="trains=1, diagrams=2")
    assert os.path.basename(res.path) == "Timetable work – May 26 to May 27.xlsx"
    assert res.summary.endswith("50% less than the change before.")
    wb = openpyxl.load_workbook(res.path)
    assert wb.sheetnames[:2] == ["Summary", "Work by Change"]
    rows = list(wb["Work by Change"].iter_rows(min_row=5, values_only=True))
    assert rows[0][:7] == ("May 26 to Dec 26", "Every day", 2, 0, 2, 0.6667, None)
    assert rows[1][:7] == ("Dec 26 to May 27", "Every day", 0, 1, 1, 0.3333, 0.5)
    assert rows[0][-2:] == (4, None) and rows[1][-2:] == (1, 0.25)   # (weighted: trains 1, diagrams 2)
    assert wb["Work by Change"]._charts                                 # (a chart of the work in each change)


def _v(turn, work, start, days="SX"):
    from rstools.crew.prints import Step, Version
    return Version("LTP", "BHD", turn, days=days, start=start, on=6 * 3600,
                   steps=[Step(place="Brighton", train=work)])


def test_crew_turns_count_changed_new_gone_and_split_versions_that_differ():
    before = [_v("1", "Drive 1A01", D(2026, 12, 13)), _v("3", "Drive 1A09", D(2026, 12, 13))]
    after = [_v("1", "Drive 1A02", D(2027, 5, 16)),                                  # changed
             _v("2", "Drive 1A03", D(2027, 5, 16)), _v("2", "Drive 1A04", D(2027, 9, 16)),   # new, and split
             _v("2", "Drive 1A03", D(2027, 9, 16), days="SO")]               # (a split the same in crew work)
    c = W.crew_area(before, after)
    assert (c.changed, c.new, c.gone, c.splits, c.split_items, c.size, c.work) == (3, 1, 1, 1, 1, 2, 4)


def test_stp_xmls_go_with_their_timetable_and_periods_count_their_stp_work(tmp_path):
    paths = three_timetables(tmp_path)
    stp = tmp_path / "Week 20 STP.xml"
    stp.write_text(_xml([_t("1A01", "9", "06:20:00", "06:30:00", "2027-05-20", "2027-05-21", plan="S")],
                        [_d(9, [("1A01", "9", "06:20:00", "06:30:00")], "2027-05-20", "2027-05-21", plan="S")],
                        "2027-05-17", "2027-05-23", plan="S"))
    tts = W.timetables(paths + [str(stp)])
    assert [t.stp for t in tts] == [[], [], [str(stp)]]
    assert W.period_work(tts, W.Period("Blockade", D(2027, 5, 21), D(2027, 5, 21))) == (1, 1)
    assert W.period_work(tts, W.Period("Later", D(2027, 6, 1), D(2027, 6, 2))) == (0, 0)


def test_weights_and_periods_are_read_in_plain_words():
    assert W.parse_weights("trains=1, diagrams=4; crew=2.5") == {"trains": 1, "diagrams": 4, "crew": 2.5}
    assert W.parse_weights("") == {}
    with pytest.raises(W.WorkError, match="trains=1"):
        W.parse_weights("units=3")
    assert W.parse_periods(["Brighton blockade: 01/02/2027-14/02/2027; Easter: 26/03/2027"]) == [
        W.Period("Brighton blockade", D(2027, 2, 1), D(2027, 2, 14)), W.Period("Easter", D(2027, 3, 26),
                                                                                 D(2027, 3, 26))]
    for bad in ("No dates", "Back: 14/02/2027-01/02/2027", "Odd: 31/02/2027"):
        with pytest.raises(W.WorkError):
            W.parse_periods([bad])


def test_one_timetable_alone_is_refused(tmp_path):
    with pytest.raises(W.WorkError, match="at least two"):
        W.measure(three_timetables(tmp_path)[:1])


def test_changes_on_different_weekdays_are_compared_on_the_days_both_cover(tmp_path):
    """An export of Wednesday's diagrams only (as the May 27 SNGX unit diagrams are): the change into it is set
    against the change before on Wednesday only, and the Summary says so."""
    paths = three_timetables(tmp_path)
    p = tmp_path / "May 27.xml"
    p.write_text(p.read_text().replace('daysRun="NNYYYYYYY"', 'daysRun="NNNNYNNNN"')
                 .replace('daysrun="NNYYYYYYY"', 'daysrun="NNNNYNNNN"'))
    tts, steps, _w = W.measure(paths)
    assert steps[0].weekdays == set(range(7)) and steps[1].weekdays == {2}
    assert steps[1].like is not None and steps[1].like[2] == {2}
    out = tmp_path / "out"
    out.mkdir()
    res = W.run(paths, str(out))
    lines = [r[0] for r in openpyxl.load_workbook(res.path)["Summary"].iter_rows(values_only=True)]
    assert "Dec 26 to May 27 is set against the change before on Wed only, the weekdays both changes cover." in lines
