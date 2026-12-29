"""The merge check (rstools/statspack/merges.py) on made-up whole-week XMLs."""
import os
import sys

import openpyxl

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rstools.berthing.xmlread import read_xml
from rstools.statspack import merges as M
from test_berthing import diagram, train, xml


def mask(*days):
    """Attune daysRun for weekdays (0 = Monday)."""
    return "NN" + "".join("Y" if d in days else "N" for d in range(6)) + "N"


SX = mask(0, 1, 2, 3, 4)


def week(merged=False):
    """A made-up week:
    - BI1 runs the same Monday to Friday, as five day versions (identical);
    - BI2 Monday and Tuesday work 2B01, two versions alike but for their train keys (once its trains are merged),
      and 2B01's Wednesday version runs later;
    - BI3 and BI4 swap their work on Tuesday (a merge after renumbering);
    - BI5 Monday and Tuesday differ only in the next-day number, whose diagrams (BI6, BI7) start alike;
    - BI8 FO and SO are alike (never merged: Saturday); BI9 Monday LTP and Tuesday STP are alike (never merged);
    - BI10 Monday and Wednesday are alike and Tuesday is not (only with any days).
    `merged`: the same week after the train and BI2 merges."""
    leg = ("BRGHTN", "06:00:00", "HOVE", "06:10:00", "1", "2")
    t = [train("1A01", "a", [leg], SX), train("1X01", "x", [("BRGHTN", "07:00:00", "VIC", "08:00:00", "3", "")], SX),
         train("1Y01", "y", [("BRGHTN", "09:00:00", "VIC", "10:00:00", "4", "")], SX),
         train("5N01", "n", [("BRGHTN", "05:00:00", "HOVE", "05:20:00", "5", "")], SX),
         train("1Z01", "z", [("HOVE", "11:00:00", "BRGHTN", "11:20:00", "", "6")], SX),
         train("1Z02", "z2", [("HOVE", "12:00:00", "BRGHTN", "12:20:00", "", "6")], SX),
         train("1W01", "w", [("HOVE", "13:00:00", "BRGHTN", "13:20:00", "", "6")], mask(0, 1, 2, 3, 4, 5)),
         train("1S01", "s", [("HOVE", "14:00:00", "BRGHTN", "14:20:00", "", "6")], mask(0, 1, 2, 3, 4)),
         train("2B01", "b3", [("HOVE", "15:30:00", "BRGHTN", "15:50:00", "", "1")], mask(2))]
    t += ([train("2B01", "b", [("HOVE", "15:00:00", "BRGHTN", "15:20:00", "", "1")], mask(0, 1))] if merged else
          [train("2B01", "b1", [("HOVE", "15:00:00", "BRGHTN", "15:20:00", "", "1")], mask(0)),
           train("2B01", "b2", [("HOVE", "15:00:00", "BRGHTN", "15:20:00", "", "1")], mask(1))])

    def mv(hc, key, o="BRGHTN", d="06:00:00", to="HOVE", a="06:10:00"):
        return (o, d, to, a, hc, key, [])
    a, x_, y_ = mv("1A01", "a"), mv("1X01", "x", d="07:00:00", to="VIC", a="08:00:00"), \
        mv("1Y01", "y", d="09:00:00", to="VIC", a="10:00:00")
    d = [diagram(1, "387/3", [a], "", mask(day)) for day in range(5)]
    d += ([diagram(2, "387/3", [mv("2B01", "b", "HOVE", "15:00:00", "BRGHTN", "15:20:00")], "", mask(0, 1))]
          if merged else
          [diagram(2, "387/3", [mv("2B01", k, "HOVE", "15:00:00", "BRGHTN", "15:20:00")], "", mask(day))
           for day, k in ((0, "b1"), (1, "b2"))])
    d += [diagram(3, "377/4", [x_], "", mask(0)), diagram(4, "377/4", [y_], "", mask(0)),
          diagram(3, "377/4", [y_], "", mask(1)), diagram(4, "377/4", [x_], "", mask(1))]
    z = mv("1Z01", "z", "HOVE", "11:00:00", "BRGHTN", "11:20:00")
    d += [diagram(5, "377/3", [z], "BI6 05:00", mask(0)), diagram(5, "377/3", [z], "BI7 05:00", mask(1)),
          diagram(6, "377/5", [mv("5N01", "n", d="05:00:00", a="05:20:00")], "", mask(1)),
          diagram(7, "377/5", [mv("5N01", "n", d="05:00:00", a="05:20:00")], "", mask(2))]
    w_ = mv("1W01", "w", "HOVE", "13:00:00", "BRGHTN", "13:20:00")
    d += [diagram(8, "377/6", [w_], "", mask(4)), diagram(8, "377/6", [w_], "", mask(5))]
    s_ = mv("1S01", "s", "HOVE", "14:00:00", "BRGHTN", "14:20:00")
    d += [diagram(9, "377/7", [s_], "", mask(0)), diagram(9, "377/7", [s_], "", mask(1), plan="S")]
    z2 = mv("1Z02", "z2", "HOVE", "12:00:00", "BRGHTN", "12:20:00")
    d += [diagram(10, "377/1", [z2], "", mask(0)), diagram(10, "377/1", [z], "", mask(1)),
          diagram(10, "377/1", [z2], "", mask(2))]
    return xml(t, d)


def read(tmp_path, text, name="week.xml"):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return read_xml(str(p))


def test_the_merge_check_finds_diagram_train_and_next_day_merges(tmp_path):
    got = M.find(read(tmp_path, week()), "neighbours", turns=[])
    found = {(m.key, M.days_code(m.merged)): m.kind for m in got.diagrams}
    assert found == {("BI1", "SX"): "Identical", ("BI2", "MTO"): "Identical once its trains are merged",
                     ("BI5", "MTO"): "Next-day number only; the next-day diagrams start alike"}
    five = next(m for m in got.diagrams if m.key == "BI5")
    assert five.held and five.numbers == "Next day: BI6 (MO), BI7 (TO)"
    assert not any(m.held for m in got.diagrams + got.after_renumber if m is not five)
    assert [(n.name, n.what, n.numbers) for n in got.near if n.name == "BI5"] == [
        ("BI5", five.kind, five.numbers)]                                  # (on both tabs: the owner, 5.0.88)
    assert [(t.headcode, [M.days_code(d) for d in t.days]) for t in got.trains] == [("2B01", ["MO", "TO"])]
    assert sorted((r.day, r.old, r.new) for r in got.renumber) == [(1, "BI3", "BI4"), (1, "BI4", "BI3")]
    assert sorted((m.key, M.days_code(m.merged)) for m in got.after_renumber) == [("BI3", "MTO"), ("BI4", "MTO")]
    assert {m.kind for m in got.after_renumber} == {"Identical after renumbering"}
    anyday = M.find(read(tmp_path, week()), "any", turns=[])
    assert ("BI10", "MWO") in {(m.key, M.days_code(m.merged)) for m in anyday.diagrams}
    assert "BI10" not in {m.key for m in got.diagrams}                     # (Tuesday differs: not neighbours)


def test_a_next_day_difference_says_whether_the_next_day_diagrams_start_alike(tmp_path):
    other = week().replace('<unitDiagram id="7" type="L" daysrun="' + mask(2) + '"><depot id="BI"/><res id="377/5"/>',
                           '<unitDiagram id="7" type="L" daysrun="' + mask(2) + '"><depot id="BI"/><res id="387/3"/>')
    assert other != week()
    kinds = {m.key: m.kind for m in M.find(read(tmp_path, other), turns=[]).diagrams}
    assert kinds.get("BI5") == "Next-day number only"                      # (BI7 is another unit type now)


def short_week(diagrams, start="2027-05-17", end="2027-12-10"):
    """1A01 every weekday, Lovers Walk to Selhurst (depot to depot), with these diagrams."""
    runs = [train("1A01", "a", [("LOVRSWS", "06:00:00", "SLHRSTD", "07:00:00", "", "")], SX)]
    return xml(runs, diagrams, start, end)


def work(num, day, note="", coupled=()):
    return diagram(num, "377/4", [("LOVRSWS", "06:00:00", "SLHRSTD", "07:00:00", "1A01", "a", list(coupled))],
                   note, mask(day))


def test_how_alike_names_the_number_that_differs(tmp_path):
    """The owner's wording (5.0.88): only the next-day number, only an attached unit's, or both, with the numbers;
    depot to depot only where no next-day number is needed."""
    def one(*diagrams):
        got = M.find(read(tmp_path, short_week(list(diagrams))), turns=[])
        return [(m.kind, m.numbers, m.depot, m.held) for m in got.diagrams if m.key == "BI1"]
    assert one(work(1, 0), work(1, 1)) == [("Identical", "", True, False)]
    assert one(work(1, 0, "BI6 05+10TO"), work(1, 1, "BI6 05+10WO")) == [("Identical", "", False, False)]
    assert one(work(1, 0, coupled=[8]), work(1, 1, coupled=[9])) == [
        ("Attached unit's number only", "Attached: BI8 (MO), BI9 (TO)", True, False)]
    assert one(work(1, 0, "BI6 05+10"), work(1, 1, "BI7 05+10")) == [
        ("Next-day number only", "Next day: BI6 (MO), BI7 (TO)", False, True)]
    assert one(work(1, 0, "BI6 05+10", [8]), work(1, 1, "BI7 05+10", [9])) == [
        ("Next-day number and an attached unit's number only",
         "Next day: BI6 (MO), BI7 (TO). Attached: BI8 (MO), BI9 (TO)", False, True)]
    kind, numbers, _depot, held = one(work(1, 0, "BI6 05+10"), work(1, 1, "BI6 05+20"))[0]
    assert (kind, held) == ("Next-day time only", True) and "05+10 (MO)" in numbers and "05+20 (TO)" in numbers


def test_each_version_shows_its_timetable_period_by_name(tmp_path, monkeypatch):
    """The date split parts' names (5.0.88): the planner's own, else by their causes, else the dates; a version of
    every part runs the whole timetable."""
    from rstools import datesplit as DS
    monkeypatch.setattr(DS, "load_names", lambda path="": {"17/05/27 to 03/10/27": "Before autumn"})

    def dated(d, start, end):
        return d.replace("<unitDiagram ", f'<unitDiagram startdate="{start}" enddate="{end}" ', 1)
    whole = [dated(work(1, day), "2027-05-17", "2027-12-10") for day in range(5)]
    split = [dated(work(2 if first else 3, day), *((
        "2027-05-17", "2027-10-03") if first else ("2027-10-04", "2027-12-10"))) for first in (True, False)
        for day in range(5)]
    x = read(tmp_path, short_week(whole + split))
    got = M.find(x, turns=[])
    when = {m.key: m.when for m in got.diagrams}
    assert when["BI1"] == "Whole timetable" and when["BI2"] == "Before autumn"
    assert when["BI3"] == "04/10/27 to 10/12/27" and "Before autumn (17/05/27 to 03/10/27)" in got.periods
    assert M.find(read(tmp_path, short_week(whole), "one.xml"), turns=[]).periods.startswith("No date splits")


def test_a_version_of_another_period_is_not_nearly_the_same(tmp_path):
    """Versions of other dates can never be one (5.0.88: one before leaf fall was paired with one in it)."""
    def dated(d, start, end):
        return d.replace("<unitDiagram ", f'<unitDiagram startdate="{start}" enddate="{end}" ', 1)
    one, other = work(1, 0, coupled=[8]), work(1, 1, "Clean at depot", [8])
    same = short_week([dated(one, "2027-05-17", "2027-12-10"), dated(other, "2027-05-18", "2027-12-07")])
    assert [n.what for n in M.find(read(tmp_path, same), turns=[]).near] == ["Notes only"]
    apart = short_week([dated(one, "2027-05-17", "2027-10-03"), dated(other, "2027-10-05", "2027-12-07")])
    assert M.find(read(tmp_path, apart), turns=[]).near == []


def test_crew_turn_versions_alike_but_for_their_days_merge():
    def row(days, fp, frm="18/05/27", to="11/12/27", plan="LTP"):
        return {"Print": "SNGX DVR", "Depot": "BHD", "Turn": "101", "Plan": plan, "Days": days, "From": frm,
                "To": to, "Trains": "2B01 1A01", "Fingerprint": fp}
    rows = [row("MO", "f1"), row("TO", "f1", frm="19/05/27"), row("WThO", "f1", frm="20/05/27"),
            row("FO", "f2", frm="21/05/27"), row("SO", "f1", frm="22/05/27"), row("FO", "f1", plan="STP")]
    got = M.turn_merges(rows, "neighbours", ["2B01"])
    assert [(t.turn, t.days, M.days_code(t.merged), t.trains_merge) for t in got] == [
        ("SNGX DVR BHD 101", ["MO", "TO", "WThO"], "MTWThO", True)]
    # a train the turn only prepares is listed after those it works, marked, and counts for a train merge
    got = M.turn_merges([{**r, "Prepares": "5H10"} for r in rows], "neighbours", ["5H10"])
    assert [(t.trains, t.trains_merge) for t in got] == [(["2B01", "1A01", "5H10 (prep)"], True)]


def test_the_workbook_and_the_check_after_the_merges(tmp_path):
    before, after = tmp_path / "before.xml", tmp_path / "after.xml"
    before.write_text(week(), encoding="utf-8")
    after.write_text(week(merged=True), encoding="utf-8")
    path, summary = M.run(str(before), str(tmp_path), "check", after=str(after), turns=[])
    assert summary == ("4 diagram merges, 1 train merge found. 1 more diagram merge needs its next-day number made "
                       "the same first. After the merges: every train and diagram runs the same on every date.")
    wb = openpyxl.load_workbook(path)
    assert wb.sheetnames == ["Summary", "Diagram merges", "Train merges", "Nearly the same",
                             "Crew turn merges", "Suggested numbering", "Steps", "Check after the merges"]
    steps = [r[1] for r in wb["Steps"].iter_rows(min_row=4, values_only=True) if r[0]]
    assert steps == ["Merge trains", "Renumber diagrams", "Renumber diagrams", *["Merge diagrams"] * 4,
                     "Merge diagrams, next-day number first"]
    heads = [c.value for c in wb["Diagram merges"][3]]
    assert heads == ["Diagram", "Unit type", "Timetable period", "Plan and dates", "Versions now", "Could be",
                     "Depot to depot", "How alike", "Numbers that differ"]
    wrong = tmp_path / "wrong.xml"
    wrong.write_text(week(merged=True).replace(f'<unitDiagram id="1" type="L" daysrun="{mask(4)}"',
                                               f'<unitDiagram id="1" type="L" daysrun="{mask(3)}"'), encoding="utf-8")
    _p, said = M.run(str(before), str(tmp_path), "wrong", after=str(wrong), turns=[])
    assert said.endswith("After the merges: 2 differences listed.")
    rows = [r for r in openpyxl.load_workbook(_p)["Check after the merges"].iter_rows(min_row=4, values_only=True)
            if r[0]]
    assert [(r[2], r[5], r[6], r[7]) for r in rows] == [
        ("Thursday", "BI1", None, "Runs differently or is new"),
        ("Friday", "BI1", "Runs differently or not at all", None)]


def test_side_by_side_lists_the_same_merges(tmp_path, monkeypatch):
    """Side by side's merge check (rstools.sidebyside.adapters.merge_check) shows what the report finds, one item
    each."""
    from rstools.sidebyside import adapters
    monkeypatch.setattr(M, "_crew_turns", lambda: None)
    path = tmp_path / "week.xml"
    path.write_text(week())
    found = M.find(read_xml(str(path)), "neighbours")
    res = adapters.merge_check(str(path), "", lambda _m: None, {"merge_days": "neighbours"})
    groups = [i.group for i in res.items]
    assert groups.count("Diagram merges") == len(found.diagrams) + len(found.after_renumber)
    assert groups.count("Nearly the same") == len(found.near)
    five = next(i for i in res.items if i.label == "BI5" and i.group == "Diagram merges")
    assert ["Numbers that differ", "Next day: BI6 (MO), BI7 (TO)", ""] in [list(r.cells) for r in five.rows]
    assert groups.count("Train merges") == len(found.trains)
    assert groups.count("Suggested numbering") == len(found.renumber)
    assert any("No crew prints read" in n for n in res.warnings)


def test_only_crew_turns_in_the_xml_dates_are_checked():
    """A crew print of another timetable's dates is left out; a turn or XML without dates is kept."""
    assert M.in_period({"From": "13/12/26", "To": "16/05/27"}, "2027-05-10", "2027-05-14")
    assert not M.in_period({"From": "13/12/26", "To": "16/05/27"}, "2027-05-31", "2027-06-04")
    assert not M.in_period({"From": "13/12/26", "To": "16/05/27"}, "2026-12-01", "2026-12-05")
    assert M.in_period({"From": "", "To": ""}, "2026-12-01", "2026-12-05")
    assert M.in_period({"From": "13/12/26", "To": "16/05/27"}, "", "")



def test_audit5_day_codes_come_from_the_shared_writer():
    """RW-10: the merge check writes day codes through rstools.days.only_code (none gives '', not 'O')."""
    from rstools.days import only_code
    assert M.days_code(set()) == "" == only_code(set())
    assert M.days_code({0, 1, 2, 3, 4}) == "SX"
    assert [M.days_code(d) for d in ({0, 4}, {3}, {0, 1, 2})] == ["MFO", "ThO", "MTWO"]
