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
from rstools.xmledit import blocks, checks, nextday, versions
from rstools.xmledit.model import Diagrams, mask_of
from test_berthing import diagram, train, xml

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
    ("first", "01/06/2027", "the wrong way"), ("next", "tomorrow", "a next-day working"),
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
