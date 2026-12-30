"""The Timetable editor's unit diagrams (rstools.xmledit): an Attune XML's diagrams changed, split, merged, renumbered
and given next-day numbers, and a copy saved with everything else as Attune wrote it (synthetic XML only)."""
import datetime as dt
import os
import re
import sys

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.berthing import nextday as berths
from rstools.vptedit import choose, report
from rstools.vptedit.choose import Choice, Rule
from rstools.vptedit.doc import EditError
from rstools.vptedit.model import Timetable
from rstools.xmledit import blocks, checks, fewest, nextday, versions
from rstools.xmledit.model import Diagrams, mask_of
from test_berthing import diagram, train, xml
from test_vptedit import train as vpt_train
from test_vptedit import write as write_vpt

FIRST, LAST = "2026-12-13", "2027-05-15"            # a Sunday to a Saturday
ALL = mask_of(range(7))
SX = mask_of(range(5))
IN = [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "5A01", "1", [1, 2])]
OUT = [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "5A02", "2", [3, 4])]


def dated(text, first=FIRST, last=LAST):
    return text.replace('" daysrun=', f'" startdate="{first}" enddate="{last}" daysrun=', 1)


def laid_out(text):
    """An XML as Attune lays one out: two spaces a level, Windows line ends and no declaration."""
    out, deep = [], 0
    for tag, words in re.findall(r"(<[^>]+>)([^<]*)", text):
        if tag.startswith("</"):
            deep -= 1
            out.append(tag if out[-1].endswith("\0") else "\r\n" + "  " * deep + tag)
        else:
            out.append(("\r\n" if out else "") + "  " * deep + tag + words + ("\0" if words.strip() else ""))
            deep += not tag.endswith("/>")
    return "".join(out).replace("\0", "")


def night(days=ALL):
    """BI1 (front) and BI2 come into Hove Yard road S3 from London at night; BI3 (front) and BI4 leave it the same way
    in the morning, so BI2 is then in front. BI1's note says BI3, BI2 has none yet."""
    trains = [train("5A01", "1", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "", "S3")], ALL),
              train("5A02", "2", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "S3", "")], ALL)]
    return trains, [dated(diagram(1, "377/4", IN, "BI3 05+00 (F)", days)),
                    dated(diagram(2, "377/4", IN, "Stabld", days)),
                    dated(diagram(3, "377/4", OUT, "BI1 22+00 (F)", days)),
                    dated(diagram(4, "377/4", OUT, "Clean", days, act="CET"))]


def write(folder, trains, diagrams, name="plan.xml"):
    path = folder / name
    path.write_bytes(laid_out(xml(trains, diagrams)).encode("utf-8"))
    return str(path)


@pytest.fixture
def doc(tmp_path):
    return Diagrams(write(tmp_path, *night()))


def by(doc, key):
    return doc.versions(key)[0]


def lists(doc, key):
    return [m.coupled for d in doc.versions(key) for m in d.raw.moves]


def saved(doc, tmp_path, name="copy.xml"):
    doc.save(str(tmp_path / name))
    return Diagrams(str(tmp_path / name))


# ------------------------------------------------------------------------------------------------ opening and saving
def test_the_diagrams_are_read_and_a_copy_with_no_change_is_the_same_bytes(doc, tmp_path):
    assert [d.key for d in doc.rows] == ["BI1", "BI2", "BI3", "BI4"] and not doc.changes()
    one = doc.rows[0]
    keys = ("unit", "days", "first", "last", "origin", "dep", "dest", "next", "plan")
    assert [one.shown(k, doc.places) for k in keys] == [
        "377/4", "Daily", "13/12/2026", "15/05/2027", "Brighton", "22:00", "Hove Yard Sidings 3-6",
        "BI3 05+00 (F)", "L"]
    assert one.work() == [("5A01", "Brighton", "22:00", "Hove Yard Sidings 3-6", "22:30", "BI1, BI2"),
                          ("BI3 05+00 (F)", "Hove Yard Sidings 3-6", "", "", "", "")]
    doc.save(str(tmp_path / "copy.xml"))
    assert (tmp_path / "copy.xml").read_bytes() == (tmp_path / "plan.xml").read_bytes()


@pytest.mark.parametrize("change", [
    lambda t: t.replace("<unitDiagramList>", "<unitDiagramList><!-- one -->"),
    lambda t: t.replace("Brighton", "<![CDATA[Brighton]]>"), lambda t: t[:len(t) // 2], lambda t: "not a timetable"])
def test_a_file_not_laid_out_as_attune_writes_it_is_refused(tmp_path, change):
    path = tmp_path / "odd.xml"
    path.write_text(change(laid_out(xml(*night()))), encoding="utf8")
    with pytest.raises(EditError):
        Diagrams(str(path))


def test_only_what_is_changed_differs_in_the_saved_copy(doc, tmp_path):
    doc.set_field([doc.rows[3]], "notes", "Clean; Tank & toilets")
    doc.save(str(tmp_path / "copy.xml"))
    was, now = ((tmp_path / n).read_bytes().split(b"\r\n") for n in ("plan.xml", "copy.xml"))
    assert [line for line in was if line not in now] == []
    assert b"<text>Tank &amp; toilets</text>" in b"".join(now) and len(now) == len(was) + 5
    assert by(Diagrams(str(tmp_path / "copy.xml")), "BI4").others == ["Clean", "Tank & toilets"]


# ------------------------------------------------------------------------------------------------ changing details
def test_a_new_number_follows_into_the_units_coupled_and_the_next_day_notes(doc, tmp_path):
    doc.set_field([by(doc, "BI1")], "number", "19")
    again = saved(doc, tmp_path)
    assert [d.key for d in again.rows] == ["BI19", "BI2", "BI3", "BI4"]
    assert lists(again, "BI19") == lists(again, "BI2") == [["BI19", "BI2"]]
    assert by(again, "BI3").shown("next", {}) == "BI19 22+00 (F)"
    assert {(doc.row_name(c.train), c.what, c.was, c.now) for c in doc.changes()} == {
        ("BI19", "Diagram", "BI1", "BI19"), ("BI19", "Units coupled", "BI1, BI2", "BI19, BI2"),
        ("BI2", "Units coupled", "BI1, BI2", "BI19, BI2"), ("BI3", "Next day", "BI1 22+00 (F)", "BI19 22+00 (F)")}
    doc.undo()
    assert not doc.changes() and doc.text_of(doc.rows) == doc._text


def test_two_diagrams_can_swap_numbers(doc):
    a, b = by(doc, "BI1"), by(doc, "BI2")
    versions.renumber(doc, [(a, "BI2"), (b, "BI1")])
    assert [d.key for d in doc.rows[:2]] == ["BI2", "BI1"] and lists(doc, "BI1") == [["BI2", "BI1"]]


@pytest.mark.parametrize("key, text, words", [
    ("number", "?", "a number"), ("unit", "", "a unit type"), ("days", "XX", ""), ("first", "31/13/2026", ""),
    ("first", "01/06/2027", "the wrong way"), ("next", "tomorrow", "cannot be used for the next day"),
    ("next", "99", "does not run"),
    ("dep", "05:00", "cannot be typed")])
def test_what_cannot_be_is_refused_and_nothing_changes(doc, key, text, words):
    with pytest.raises(EditError, match="Nothing was changed") as said:
        doc.set_each([(doc.rows[0], "unit", "387/1"), (doc.rows[1], key, text)], "Paste")
    assert words in str(said.value) and not doc.changes() and not doc.done


def test_a_next_day_number_typed_alone_is_written_as_its_whole_note(doc):
    doc.set_field([by(doc, "BI2")], "next", "4")
    two = by(doc, "BI2")
    assert two.shown("next", {}) == "BI4 05+00 (R)" and two.others == []            # (in place of 'Stabld')
    doc.set_field([two], "next", "")
    assert by(doc, "BI2").said == ()


def test_dates_typed_are_moved_in_to_the_first_and_last_day_run(tmp_path):
    doc = Diagrams(write(tmp_path, *night(SX)))
    doc.set_field([doc.rows[0]], "first", "19/12/2026")                                # (a Saturday)
    assert doc.rows[0].shown("first", {}) == "21/12/2026"


# ------------------------------------------------------------------------------------------------ splitting and merging
def test_a_split_by_date_joined_up_again_is_the_file_as_it_was(doc, tmp_path):
    whole = doc.text_of(doc.rows)
    versions.split(doc, doc.rows, [dt.date(2027, 3, 1)])
    again = saved(doc, tmp_path)
    assert [d.dates_words() for d in again.versions("BI1")] == [
        "Daily 13/12/2026 to 28/02/2027", "Daily 01/03/2027 to 15/05/2027"]
    assert lists(again, "BI1") == [["BI1", "BI2"], ["BI1", "BI2"]]
    assert checks.problems(again) == []
    found = versions.merges(doc, doc.rows)
    assert [(m.rows[0].key, m.kind, len(m.rows)) for m in found] == [(k, versions.SAME, 2)
                                                                     for k in ("BI1", "BI2", "BI3", "BI4")]
    assert versions.merged_words(doc, found[0]) == "Daily 13/12/2026 to 15/05/2027"
    versions.merge(doc, found)
    assert doc.text_of(doc.rows) == whole and not doc.changes()


def test_one_unit_of_a_coupled_pair_split_is_listed_once_for_each_version(doc):
    versions.split(doc, [by(doc, "BI1")], [dt.date(2027, 3, 1)])
    assert lists(doc, "BI2") == [["BI1", "BI1", "BI2"]] and lists(doc, "BI1") == [["BI1", "BI2"], ["BI1", "BI2"]]


def test_a_split_into_several_dates_and_days_gives_a_version_for_each_that_runs(doc):
    versions.split(doc, [by(doc, "BI1")], [dt.date(2027, 3, 1), dt.date(2027, 5, 10)],
                   versions.days_of("MTWThO, FO"))
    runs = [d.runs for d in doc.versions("BI1")]
    whole = doc.file[1].runs
    assert sum(runs) == whole and len(runs) == 9                                         # (every date once, no more)


def test_each_version_split_by_day_keeps_the_note_for_its_own_day(tmp_path):
    trains, diagrams = night()
    diagrams[0] = diagrams[0].replace("BI3 05+00 (F)", "BI3 05+00 (F)</text></activity></diagStatic><diagStatic legno="
                                      '"100" loc="HOVEY36" time="00:00:00"><activity id=" "><text>BI4 05+00SO (R)')
    doc = Diagrams(write(tmp_path, trains, diagrams))
    versions.split(doc, [by(doc, "BI1")], days=versions.days_of("FO"))
    friday = next(d for d in doc.versions("BI1") if d.days == {4})
    rest = next(d for d in doc.versions("BI1") if d.days != {4})
    assert [n.key for n in friday.said] and "BI4 05+00SO (R)" in friday.shown("next", {})
    assert "BI4" not in rest.shown("next", {})


def test_versions_whose_next_day_differs_merge_with_a_note_for_each_day(tmp_path):
    trains, diagrams = night(SX)
    one = diagrams[0].replace(SX, "{}")
    diagrams[0:1] = [one.format(mask_of(range(4))),
                     one.format(mask_of([4])).replace("BI3 05+00 (F)", "BI4 05+00 (R)")]
    doc = Diagrams(write(tmp_path, trains, diagrams))
    found = versions.merges(doc, doc.rows)
    assert [m.kind for m in found] == [versions.NEXT] and "BI4" in found[0].numbers
    versions.merge(doc, found)
    whole = by(doc, "BI1")
    assert whole.days == {0, 1, 2, 3, 4} and {n.key for n in whole.said} == {"BI3", "BI4"}


@pytest.mark.parametrize("pair, words", [
    (("BI1",), "two or more"), (("BI1", "BI2"), "different numbers"), (("BI1", "BI1"), "more")])
def test_diagrams_that_cannot_be_merged_say_why(tmp_path, pair, words):
    trains, diagrams = night()
    text = diagrams[0].replace(LAST, "2027-02-28")
    more = IN + [("HOVEY36", "23:00:00", "BRGHTN", "23:30:00", "5A02", "2", [])]
    diagrams[0:1] = [text, dated(diagram(1, "377/4", more, "Stabld"), "2027-03-01")]
    doc = Diagrams(write(tmp_path, trains, diagrams))
    rows = doc.rows[:2] if pair == ("BI1", "BI1") else [by(doc, k) for k in pair]
    with pytest.raises(EditError, match=words):
        versions.pick(doc, rows)


def test_renumbering_in_order_keeps_a_diagrams_versions_together(doc):
    versions.split(doc, doc.rows, [dt.date(2027, 3, 1)])
    versions.renumber(doc, versions.in_order(doc, doc.rows, "BI201"))
    assert [d.key for d in doc.rows] == [k for n in (201, 202, 203, 204) for k in [f"BI{n}"] * 2]
    assert lists(doc, "BI202") == [["BI201", "BI202"]] * 2
    with pytest.raises(EditError, match="first number"):
        versions.in_order(doc, doc.rows, "first")


# ------------------------------------------------------------------------------------------------ next-day numbers
@pytest.fixture
def sided(monkeypatch):
    """Brighton nearer London than Hove Yard, whose road is closed at its far end."""
    real = berths.Places
    monkeypatch.setattr(berths, "Places", lambda *a, **k: real({"BRGHTN": (530000.0, 170000.0),
                                                                 "HOVEY36": (530000.0, 150000.0)}))


def test_next_day_numbers_come_from_the_order_units_leave_the_road(doc, sided):
    said = {s.row.key: s for s in nextday.work_out(doc, doc.rows)}
    assert said["BI1"].kind == nextday.DIFFERS and said["BI1"].now == "BI4 05+00 (R)" and not said["BI1"].ticked
    assert said["BI2"].now == "BI3 05+00 (F)" and "road" in said["BI2"].where.lower() + said["BI2"].where
    nextday.apply(doc, [said["BI1"], said["BI2"]])
    assert [by(doc, k).shown("next", {}) for k in ("BI1", "BI2")] == ["BI4 05+00 (R)", "BI3 05+00 (F)"]
    assert not [s for s in nextday.work_out(doc, doc.rows[:2])]


def test_a_next_day_that_changes_part_way_can_split_its_diagram(doc, sided):
    versions.split(doc, [by(doc, "BI3"), by(doc, "BI4")], [dt.date(2027, 3, 1)])
    later = [d for d in doc.rows if d.key in ("BI3", "BI4") and d.dates[0] == dt.date(2027, 3, 1)]
    versions.renumber(doc, [(d, {"BI3": "BI5", "BI4": "BI6"}[d.key]) for d in later])
    said = next(s for s in nextday.work_out(doc, [by(doc, "BI2")]))
    assert said.cuts == [dt.date(2027, 2, 28)] and "split it there" in said.why
    nextday.apply(doc, [said], split=True)
    assert [(d.dates_words(), d.shown("next", {})) for d in doc.versions("BI2")] == [
        ("Daily 13/12/2026 to 27/02/2027", "BI3 05+00 (F)"), ("Daily 28/02/2027 to 15/05/2027", "BI5 05+00 (F)")]


def test_working_them_out_can_be_stopped(doc, sided):
    def stop(n, of):
        assert 0 <= n <= of
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        nextday.work_out(doc, doc.rows, stop)


def test_a_week_of_stp_work_keeps_the_dates_of_the_diagrams_that_run_beyond_it(tmp_path, sided):
    """An STP week's export is dated that week, but the LTP diagrams in it run for the whole timetable (5.0.91)."""
    path = tmp_path / "week.xml"
    path.write_text(laid_out(xml(*night(), start="2027-01-10", end="2027-01-16")), encoding="utf-8", newline="")
    doc = Diagrams(str(path))
    whole = by(doc, "BI1").runs
    assert checks.problems(doc) == []
    said = nextday.work_out(doc, doc.rows[:2])
    assert {s.kind for s in said} <= {nextday.DIFFERS, nextday.UNSURE} and not any(s.ticked for s in said)
    assert "only, and it runs on other dates too" in said[0].why
    versions.split(doc, doc.rows, [dt.date(2027, 3, 1)])
    a, b = doc.versions("BI1")
    assert a.runs | b.runs == whole and not a.runs & b.runs
    with pytest.raises(EditError, match="not inside the timetable's dates"):
        versions.split(doc, doc.rows, [dt.date(2028, 3, 1)])


def test_an_stp_diagram_stands_in_for_the_ltp_one_of_its_number(tmp_path, sided):
    trains, diagrams = night()
    week = {"first": "2027-01-10", "last": "2027-01-16"}
    diagrams += [dated(diagram(n, "377/4", work, note, ALL, plan="S"), **week) for n, work, note in (
        (1, IN, "BI3 05+00 (F)"), (3, OUT, "BI1 22+00 (F)"))]
    path = tmp_path / "week.xml"
    path.write_text(laid_out(xml(trains, diagrams, start=week["first"], end=week["last"])), encoding="utf-8",
                    newline="")
    doc = Diagrams(str(path))
    ltp, stp = doc.versions("BI1")
    assert ltp.raw.type == "L" and stp.runs and not doc.stands(ltp) & stp.runs and doc.stands(stp) == stp.runs
    assert checks.problems(doc) == []                                    # (not worked next by the LTP and the STP both)
    assert ltp.n not in {s.row.n for s in nextday.work_out(doc, doc.rows)}


# ------------------------------------------------------------------------------------------------ what to check
def test_what_does_not_fit_is_listed_for_the_diagrams_changed(doc):
    assert doc.problems() == []
    doc.set_field([by(doc, "BI2")], "next", "BI3 05+00 (F)")
    words = [f"{d.key}: {text}" for d, text in doc.problems()]
    assert any(w.startswith("BI3: BI1 and BI2 both work it next on ") for w in words)
    doc.set_field([by(doc, "BI4")], "number", "3")
    assert any(text.startswith("Another BI3 runs on ") for _d, text in doc.problems())


def test_dates_outside_the_timetable_and_trains_that_do_not_run_are_listed(tmp_path):
    trains, diagrams = night()
    doc = Diagrams(write(tmp_path, [trains[0].replace(ALL, SX), trains[1]], diagrams))
    doc.set_field([doc.rows[0]], "last", "16/05/2027")
    words = " ".join(text for _d, text in doc.problems())
    assert "outside the timetable's (13/12/2026 to 15/05/2027)" in words and "5A01 does not run on " in words


# ------------------------------------------------------------------------------------------------ the copy
def test_a_copy_with_chosen_diagrams_only_and_its_workbook(doc, tmp_path):
    doc.set_field([by(doc, "BI1")], "unit", "387/1")
    copy, book, only = report.save_copy(doc, str(tmp_path), Choice({1}, "changed"))
    assert only == {1} and [d.key for d in Diagrams(copy).rows] == ["BI1"] and not doc.unsaved
    assert len(Diagrams(copy).xml.trains) == 2                                      # (every train is still there)
    wb = openpyxl.load_workbook(book)
    said = [str(c.value) for ws in wb for row in ws for c in row]
    assert any("How Attune takes an edited XML has not been checked" in words for words in said)
    wb.close()


@pytest.mark.parametrize("key, how, text, want", [
    ("number", "is", "BI1", ["BI1"]), ("next", "filled", "", ["BI1", "BI3"]),
    ("calls", "has", "Hove", ["BI1", "BI2", "BI3", "BI4"]),
    ("dep", "before", "06:00", ["BI3", "BI4"]), ("unit", "not", "377/4", [])])
def test_a_filter_finds_its_diagrams(doc, key, how, text, want):
    assert how in dict(choose.ways(doc, key))
    assert [d.key for d in choose.pick(doc, Choice(rules=(Rule(key, how, text),)))] == want


def test_the_text_edits_leave_the_rest_of_a_block_alone(doc):
    block = doc.rows[0].text
    assert blocks.with_coupled(block, {0: ["BI1", "BI2"]}, lambda k: ("BI", k[2:])) == block
    alone = blocks.with_coupled(block, {0: []}, lambda k: ("BI", k[2:]))
    assert "<coupled" not in alone
    assert blocks.with_coupled(alone, {0: ["BI1", "BI2"]}, lambda k: ("BI", k[2:])) == block


# ------------------------------------------------------------------------------------------------ the fewest diagrams
MO, TO, WO, THO, FO = (mask_of([n]) for n in range(5))


def week(days=(MO, TO, WO, THO, FO), split=()):
    """Two units' work, a diagram for each day: one leaves Hove Yard at 05:00, the other at 06:00, and each goes back
    to the same work next day. BI1 and BI2 change over on each day in `split`'s place in the week (0: Monday)."""
    trains, diagrams = [], []
    for at, mask in enumerate(days):
        early, late = ("2", "1") if at in split else ("1", "2")
        then = ("2", "1") if at + 1 in split else ("1", "2")
        for num, nxt, hour, key in ((early, then[0], 5, "1"), (late, then[1], 6, "2")):
            moves = [("HOVEY36", f"{hour:02}:00:00", "BRGHTN", f"{hour:02}:30:00", f"5A0{key}", key, [])]
            code = ("TO", "WO", "ThO", "FO")[at] if at < 4 else ""
            diagrams.append((num, at, dated(diagram(num, "377/4", moves, f"BI{nxt} {hour:02}+00{code}" if code else
                                                    "Stabld", mask))))
    trains = [train(f"5A0{key}", key, [("HOVEY36", f"{hour:02}:00:00", "BRGHTN", f"{hour:02}:30:00", "", "")], SX)
              for hour, key in ((5, "1"), (6, "2"))]
    return trains, [text for _num, _at, text in sorted(diagrams, key=lambda x: x[:2])]


def worked(doc):
    """What runs on each date, and what each unit works the day after, by its first train and never by its number."""
    out = set()
    for d in doc.rows:
        for day, note, gap in d.followed() or [(day, None, 0) for day in d.days]:
            runs = d.runs & doc.on(day)
            out |= {(date, d.ways, t.ways) for t in doc.versions(note.key if note else "")
                    for date in doc.dates_of(runs) if t.runs & doc.bits(range(7), date, date) << gap}
            out |= {(date, d.ways) for date in doc.dates_of(runs)}
    return out


def test_numbers_that_change_over_midweek_are_put_right_and_the_week_is_two_diagrams(tmp_path):
    doc = Diagrams(write(tmp_path, *week(split=(2, 3))))
    text, before = doc.text_of(doc.rows), worked(doc)
    assert len(doc.rows) == 10
    plan = fewest.work_out(doc, doc.rows)
    # Friday ends the week with no next day, so it stays a diagram of its own
    assert (plan.before, plan.after, len(plan.changes)) == (10, 4, 4) and not plan.held
    assert {(m.kind, plan.number(m), len(m.rows)) for m in plan.merges} == {
        ("Identical after renumbering", "BI1", 4), ("Identical after renumbering", "BI2", 4)}
    step = fewest.apply(doc, plan, plan.merges)
    assert step.label == "4 diagrams renumbered and 2 merges made" and len(doc.done) == 1
    assert sorted(d.shown("days", {}) for d in doc.rows) == ["FO", "FO", "FSX", "FSX"]
    assert {d.shown("next", {}) for d in doc.rows if len(d.days) > 1} == {"BI1 05+00MSX", "BI2 06+00MSX"}
    assert worked(doc) == before == worked(saved(doc, tmp_path))
    assert all("starts at Hove Yard" in text for _d, text in checks.problems(doc))         # (as they always did)
    doc.undo()
    assert doc.text_of(doc.rows) == text


def other_next(folder, arrives="06:30:00", parts=False):
    """BI1 works 5A01 on Monday and Tuesday (`parts`: Monday only, before and after 1 March), and its next day is
    BI2 05+00 each time; but BI2 works 5A02 first and then a train of the same time that arrives at `arrives`."""
    trains = [train("5A01", "1", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "", "")], SX),
              train("5A02", "2", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "", "")], SX),
              train("5A03", "3", [("HOVEY36", "05:00:00", "BRGHTN", arrives, "", "")], SX)]
    come = [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "5A01", "1", [])]
    go = [[("HOVEY36", "05:00:00", "BRGHTN", at, hc, key, [])] for at, hc, key in
          (("05:30:00", "5A02", "2"), (arrives, "5A03", "3"))]
    if parts:
        made = [dated(diagram(1, "377/4", come, "BI2 05+00", mask_of({0}))),
                dated(diagram(2, "377/4", go[0], "Stabld", mask_of({1})), last="2027-02-28"),
                dated(diagram(2, "377/4", go[1], "Stabld", mask_of({1})), first="2027-03-01")]
    else:
        made = [dated(diagram(1, "377/4", come, f"BI2 05+00{('TO', 'WO')[day]}", mask_of({day}))) for day in (0, 1)]
        made += [dated(diagram(2, "377/4", go[day], "Stabld", mask_of({day + 1}))) for day in (0, 1)]
    return Diagrams(write(folder, trains, made))


def test_one_next_day_number_that_is_another_train_keeps_its_days_apart(tmp_path):
    doc = other_next(tmp_path)
    plan = fewest.work_out(doc, doc.rows)
    assert not plan.merges and not plan.changes and plan.after == 4
    (held,) = plan.held
    assert [d.key for d in held.rows] == ["BI1", "BI1"] and held.why == (
        "The next day is BI2 each time, but its train differs: MO 5A02 05:00 Hove Yard Sidings 3-6 to Brighton 05:30; "
        "TO 5A03 05:00 Hove Yard Sidings 3-6 to Brighton 06:30.")
    (found,) = versions.merges(doc, doc.rows)                       # (Merge... lists it, not ticked)
    assert found.kind == versions.TRAIN
    assert found.numbers.endswith("BI2 5A03 05:00 Hove Yard Sidings 3-6 to Brighton 06:30 (TO)")


def test_a_next_day_number_whose_train_changes_part_way_is_said_to_need_a_split(tmp_path):
    doc = other_next(tmp_path, parts=True)
    said = [text for d, text in checks.problems(doc) if d.key == "BI1"]
    assert said == ["Its next day, BI2, is not the same train each time: 5A02 05:00 Hove Yard Sidings 3-6 to Brighton "
                    "05:30 or 5A03 05:00 Hove Yard Sidings 3-6 to Brighton 06:30. Split it where that changes."]
    versions.split(doc, doc.versions("BI1"), [dt.date(2027, 3, 1)])
    assert not [text for d, text in checks.problems(doc) if d.key == "BI1" and "same train" in text]


def test_a_diagram_with_two_next_days_is_split_with_the_right_note_on_each_part(tmp_path):
    """BI2 and BI3 swap their work on 1 March, so BI1 leads to one and then the other: Attune gives it both notes."""
    trains = [train("5A01", "1", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "", "")], SX),
              train("5A02", "2", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "", "")], SX),
              train("5A03", "3", [("HOVEY36", "06:00:00", "BRGHTN", "06:30:00", "", "")], SX)]
    go = [[("HOVEY36", f"0{at}:00:00", "BRGHTN", f"0{at}:30:00", f"5A0{key}", key, [])]
          for at, key in ((5, "2"), (6, "3"))]
    come = [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "5A01", "1", [])]
    first = diagram(1, "377/4", come, "BI2 05+00", mask_of({0}))
    first = first.replace("<text>BI2 05+00</text>", "<text>BI2 05+00</text><text>BI3 05+00</text>")
    halves = ((FIRST, "2027-02-28"), ("2027-03-01", LAST))
    made = [dated(first)] + [dated(diagram(num, "377/4", go[(num == 3) != late], "Stabld", mask_of({1})), *dates)
                             for num in (2, 3) for late, dates in enumerate(halves)]
    doc = Diagrams(write(tmp_path, trains, made))
    (one,) = doc.versions("BI1")
    assert [note.key for note in one.said] == ["BI2", "BI3"]
    wants = "Its next day changes part way through its dates (BI2 or BI3). Split it where that changes."
    assert [text for d, text in checks.problems(doc) if d.key == "BI1"] == [wants]
    versions.split(doc, [one], [dt.date(2027, 3, 1)])
    assert [d.shown("next", {}) for d in doc.versions("BI1")] == ["BI2 05+00", "BI3 05+00"]
    assert not [text for d, text in checks.problems(doc) if d.key == "BI1"]


def test_an_stp_weeks_next_day_does_not_keep_the_ltp_diagrams_apart(tmp_path):
    """The STP version of a next-day diagram stands in for a week: the LTP days before it are still one diagram."""
    trains, diagrams = week()
    stp = next(t for t in diagrams if 'id="1"' in t and f'daysrun="{mask_of({1})}"' in t)
    other = stp.replace('type="L"', 'type="S"').replace("BRGHTN", "LOVRSWS").replace(LAST, "2027-01-31")
    plain = fewest.work_out(Diagrams(write(tmp_path, trains, diagrams)), [])
    doc = Diagrams(write(tmp_path, trains, [*diagrams, other], "stp.xml"))
    assert not plain.held
    assert {d.days for m in versions.merges(doc, doc.rows) for d in m.rows if d.key == "BI1"} >= {
        frozenset({0}), frozenset({1})}


def test_a_merge_not_ticked_leaves_its_versions_apart_and_only_those_chosen_are_renumbered(tmp_path):
    doc = Diagrams(write(tmp_path, *week(split=(2, 3))))
    plan = fewest.work_out(doc, doc.rows)
    fewest.apply(doc, plan, plan.merges[:1])
    assert len(doc.rows) == 7
    doc.undo()
    early = [d for d in doc.rows if d.days <= {0, 1, 2}]
    plan = fewest.work_out(doc, early)
    assert {d.n for d, _new in plan.changes} <= {d.n for d in early} and plan.before == 6
    assert {d.n for m in plan.merges for d in m.rows} <= {d.n for d in early}
    assert fewest.words(plan).startswith("6 diagrams become ")


def test_nothing_to_gain_says_so(doc):
    plan = fewest.work_out(doc, doc.rows)
    assert not plan.merges and not plan.changes and plan.before == plan.after == 4
    assert fewest.words(plan).startswith("No other numbers would let more of these diagrams merge.")
    assert not fewest.apply(doc, plan, []).changes and not doc.done


def vpt_of(folder, *versions_of_first):
    """The VPT of `week`'s trains, 5A01 as versions on these days (a bit for each, from Sunday)."""
    trains = [vpt_train("5A02XX", "2", 6 * 3600, last="20270515")]
    trains += [vpt_train("5A01XX", key, 5 * 3600, days=days, last="20270515", platform=plat)
               for key, days, plat in versions_of_first]
    return Timetable(write_vpt(folder, *trains))


@pytest.mark.parametrize("plat, why", [
    ("4", "The VPT has no other difference, so merge the train in Attune first."),
    ("5", "The versions also differ in their platforms.")])
def test_days_with_a_train_split_between_them_in_the_vpt_stay_apart(tmp_path, plat, why):
    trains, diagrams = week()
    doc = Diagrams(write(tmp_path, [re.sub('id="(5A0.)"', r'id="\1XX"', t) for t in trains], diagrams))
    whole = fewest.work_out(doc, doc.rows, vpt_of(tmp_path, ("1", 62, "4")))
    assert whole.after == 4 and not whole.held and whole.splits.missing == 0
    plan = fewest.work_out(doc, doc.rows, vpt_of(tmp_path, ("1", 6, "4"), ("9", 56, plat)))
    assert plan.after == 5 and "No days are merged where plan.vpt has a train split" in fewest.words(plan)
    first = {versions.merged_words(doc, m).split()[0] for m in plan.merges if plan.number(m) == "BI1"}
    assert first == {"MTO", "WThO"}
    (held,) = plan.held
    assert held.saves == 1 and len(held.rows) == 4 and held.why.startswith("5A01 is split (MTO 14/12/2026 to ")
    assert held.why.endswith(why)


def test_a_vpt_of_another_timetable_is_said(tmp_path):
    doc = Diagrams(write(tmp_path, *week()))
    plan = fewest.work_out(doc, doc.rows, Timetable(write_vpt(tmp_path, vpt_train("1A01BT", "101"))))
    assert "2 of the 2 trains the diagrams work are not in it" in fewest.words(plan)


def test_an_stp_diagram_keeps_the_number_it_stands_in_for(tmp_path):
    trains, diagrams = week(split=(2,))
    stp = diagrams[2].replace('type="L"', 'type="S"').replace(LAST, "2027-01-31")
    doc = Diagrams(write(tmp_path, trains, [*diagrams, stp]))
    plan = fewest.work_out(doc, doc.rows)
    assert "S" not in {d.raw.type for d, _new in plan.changes} and "BI1" not in {d.key for d, _new in plan.changes}


def test_a_next_day_further_off_is_not_merged_with_one_that_is_the_day_after(tmp_path):
    trains, diagrams = week()
    diagrams = [t.replace("BI1 05+00FO", "BI1 05+00SO") for t in diagrams]
    doc = Diagrams(write(tmp_path, trains, diagrams))
    for merges in (versions.merges(doc, doc.rows), fewest.work_out(doc, doc.rows).merges):
        assert all(d.days != {3} for m in merges for d in m.rows if d.key == "BI1")
        assert len(merges) == 2


@pytest.mark.parametrize("have, want", [
    ([(0, 0), (1, 0), (0, 1), (1, 1)], [4]),                    # two days in two parts: one
    ([(0, 0), (1, 0), (2, 0), (0, 1)], [1, 3]),                 # the three days together leave fewer
    ([(4, 0), (5, 0)], [1, 1]), ([(0, 0), (2, 0)], [1, 1]),     # not Friday with Saturday, nor Monday with Wednesday
    ([(5, 0), (5, 1)], [2])])
def test_versions_join_into_as_few_as_they_can(doc, have, want):
    cut = [(dt.date(2026, 12, 13), dt.date(2027, 2, 28)), (dt.date(2027, 3, 1), dt.date(2027, 5, 15))]
    runs = [doc.bits({day}, *cut[part]) for day, part in have]
    parts = versions.joined(doc, runs)
    assert sorted(len(p) for p in parts) == want and sorted(i for p in parts for i in p) == list(range(len(have)))


# ---------------------------------------------------------------------------------- what the check of 5.0.95 found
def pair(tmp_path, first, second, trains=(), rest=()):
    """BI1 on Mondays with `first` in its text and on Tuesdays with `second`, among the night's diagrams."""
    ts, ds = night(SX)
    one = ds[0].replace(SX, "{}")
    ds[0:1] = [one.format(MO).replace(*first), one.format(TO).replace(*second)]
    return Diagrams(write(tmp_path, [*ts, *trains], [*ds, *rest]))


def test_versions_of_a_split_train_are_not_merged_with_other_units_beside_them(tmp_path):
    """(5.0.95) A train split by day was looked at only where nothing else differed."""
    call = [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "", "S3")]
    doc = pair(tmp_path, ("[1, 2]", ""), ('trainKey="1"', 'trainKey="9"'), [train("5A01", "9", call, ALL)])
    rows = doc.versions("BI1")
    assert rows[0].raw.moves[0].key != rows[1].raw.moves[0].key
    assert not [m for m in versions.merges(doc, doc.rows) if m.rows[0].key == "BI1"]
    with pytest.raises(EditError, match="different version of the train in each"):
        versions.pick(doc, rows)


def test_a_units_own_place_in_the_train_is_part_of_what_is_merged(tmp_path):
    """(5.0.95) BI1 is in front on Mondays and behind on Tuesdays: with the numbers left out, the two looked alike."""
    trains, _ds = night(SX)
    ds = [dated(diagram(n, "377/4", [(*IN[0][:6], units)], "Stabld", day))
          for day, units in ((MO, [1, 2]), (TO, [2, 1])) for n in (1, 2)]
    doc = Diagrams(write(tmp_path, trains, ds))
    assert lists(doc, "BI1") == [["BI1", "BI2"], ["BI2", "BI1"]] and versions.merges(doc, doc.rows) == []


def test_words_after_a_next_day_note_and_notes_for_a_day_are_kept(tmp_path):
    """(5.0.95) They were lost when versions were merged."""
    note = "BI3 05+00 (F)"
    via = pair(tmp_path, (note, "BI3 05+00TO (F) via wash"), (note, "BI3 05+00WO (F) via wash"))
    versions.merge(via, versions.merges(via, via.rows))
    assert by(via, "BI1").shown("next", {}) == "BI3 05+00TWO (F) via wash"
    one = pair(tmp_path, (note, "Wash MO only"), (note, "Wash TO only"))
    versions.merge(one, [m for m in versions.merges(one, one.rows) if m.rows[0].key == "BI1"])
    assert by(one, "BI1").others == ["Wash MO only", "Wash TO only"]
    plain = pair(tmp_path, (note, "BI3 05+00TO (F) via wash"), (note, "BI3 05+00WO (F)"))
    assert not fewest.work_out(plain, plain.rows).merges


def test_a_note_follows_the_number_of_its_own_plan_and_past_the_files_last_date(tmp_path):
    """(5.0.95) An STP week renumbered was put on every LTP diagram that leads to that number."""
    trains, ds = night()
    stp = dated(diagram(3, "377/4", OUT, "BI1 22+00 (F)", ALL, plan="S"), "2027-01-04", "2027-01-10")
    doc = Diagrams(write(tmp_path, trains, [*ds, stp]))
    versions.renumber(doc, [(next(d for d in doc.versions("BI3") if d.raw.type == "S"), "BI30")])
    assert by(doc, "BI1").shown("next", {}) == "BI3 05+00 (F)"
    doc.undo()
    versions.renumber(doc, [(next(d for d in doc.versions("BI3") if d.raw.type == "L"), "BI30")])
    assert by(doc, "BI1").shown("next", {}) == "BI30 05+00 (F)"
    last = diagram(5, "377/4", [("BRGHTN", "23:00:00", "HOVEY36", "23:30:00", "5A01", "1", [])], "BI3 05+00SuO (F)",
                   mask_of([5]))
    doc = Diagrams(write(tmp_path, trains, [*ds, dated(last, LAST, LAST)]))
    versions.renumber(doc, [(by(doc, "BI3"), "BI30")])
    assert by(doc, "BI5").shown("next", {}) == "BI30 05+00SuO (F)"


def test_a_version_that_runs_on_no_day_is_passed_over_and_said(tmp_path):
    doc = pair(tmp_path, ("", ""), (TO, mask_of([])))
    assert versions.merges(doc, doc.rows) == []
    with pytest.raises(EditError, match="runs on no day"):
        versions.pick(doc, [d for d in doc.rows if d.raw.number in ("1", "BI1")])


def test_a_note_pasted_with_control_characters_and_a_date_far_outside_are_handled(doc):
    """(5.0.95) The first ended in an error, and the second was quietly moved."""
    doc.set_field([by(doc, "BI4")], "notes", "Clean\x0binside\ud800")
    assert by(doc, "BI4").shown("notes", {}) == "Clean inside"
    with pytest.raises(EditError, match="01/06/2026 is too far outside the timetable's dates"):
        doc.set_field([by(doc, "BI4")], "first", "01/06/2026")


def test_a_great_many_versions_alike_are_still_joined_quickly(doc):
    first = dt.date(2026, 12, 14)
    runs = [doc.bits({day}, first + dt.timedelta(7 * n), first + dt.timedelta(7 * n + 6))
            for n in range(15) for day in range(5) if (n, day) not in ((4, 2), (9, 1))]
    got = versions.joined(doc, runs)
    assert sorted(i for part in got for i in part) == list(range(len(runs))) and len(got) <= 12


def test_a_file_with_no_dates_is_one_week(tmp_path):
    trains, ds = night()
    path = tmp_path / "none.xml"
    path.write_bytes(re.sub(r' (startdate|enddate)="[^"]*"', "", laid_out(xml(trains, ds))).encode())
    doc = Diagrams(str(path))
    assert [len(doc.dates_of(d.runs)) for d in doc.rows] == [7] * 4
