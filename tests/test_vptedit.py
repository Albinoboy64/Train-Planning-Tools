"""The Timetable editor's engine (rstools.vptedit): an Attune VPT's trains changed one at a time or many at once,
undone, filled in from the trains like them, and saved as a copy that differs only where it was changed. Every train
here is made up."""
import os

import pytest

import vpt_fixture
from rstools.vptedit import choose, fillin, report
from rstools.vptedit.choose import Choice, Rule
from rstools.vptedit.model import EditError, Timetable

HOUR = 3600
SOUTHERN = "24747000"
SX, SO, SU = 62, 64, 1
CODE, OTHER = "24999001", "24999002"


def train(tid, path, dep=8 * HOUR, days=SX, category="XX", service=CODE, load="377   ", first="20261214",
          last="20270514", platform="4", status="", stops=("BRGHTN", "HYWRDSH", "GTWK", "VICTRIC"), changes=()):
    """A train calling at the stops 20 minutes apart (a minute at each, HYWRDSH passed), as Attune writes one."""
    legs, at = [], dep
    for n, (a, b) in enumerate(zip(stops, stops[1:]), 1):
        passed = a == "HYWRDSH"
        wait = 0 if b == "HYWRDSH" or b == stops[-1] else 60
        legs.append(vpt_fixture.row(vpt_fixture.LEG, {
            0: "04", 1: path, 2: str(n), 3: a, 4: b, 9: str(at + 1200), 10: "0", 11: str(at), 12: "0", 18: str(wait),
            19: f"{platform if a == stops[0] else '':<3}", 20: " " * 12, 21: " " * 4, 22: "0", 23: "0", 24: "0",
            25: "0", 26: "P" if passed else "S"}))
        at += 1200 + wait
    legs.append(vpt_fixture.row(vpt_fixture.LEG, {
        0: "04", 1: path, 2: str(len(stops)), 3: stops[-1], 4: stops[-1], 9: "0", 10: "0", 11: str(at), 12: "0",
        18: "0", 19: "12 ", 20: " " * 12, 21: " " * 4, 22: "0", 23: "0", 24: "0", 25: "0", 26: "S"}))
    head = vpt_fixture.row(vpt_fixture.TRAIN, {
        0: "01", 1: f"{tid:<8}", 2: first, 3: "L", 6: path, 8: f"{stops[0]:<8}", 9: f"{stops[-1]:<8}", 11: load,
        12: last, 13: str(days), 16: f"P{path:<5}", 19: "BTN ", 20: str(dep), 21: "VIC ", 22: str(at), 23: tid[:1],
        26: "ET", 34: category, 35: " " * 6, 36: service, 37: "S", 40: " ", 43: "D     ", 44: " ", 46: "EMU",
        47: "100", 48: f"{status:<4}", 52: f"ET{tid:<8}", 78: service})
    ways = [",".join(["03", path, "1", first, "CONTRACT", "", loc, code, "", last]) for loc, code in changes]
    return [head, *ways, *legs]


def write(folder, *trains, name="plan.vpt"):
    return vpt_fixture.write(folder / name, "20261213", "20270515", [line for t in trains for line in t])


@pytest.fixture
def tt(tmp_path):
    return Timetable(write(
        tmp_path, train("1A01BT", "101"), train("1A03BT", "103", 9 * HOUR, changes=[("GTWK", OTHER)]),
        train("1A05BT", "105", 23 * HOUR + 1800, platform="5"), train("1A05BU", "106", 10 * HOUR, days=SO)))


def lines(path):
    with open(path, "rb") as fh:
        return fh.read().split(b"\r\n")


def test_the_trains_and_their_calls_read_as_the_planner_knows_them(tt):
    t = tt.trains[0]
    assert [t.shown(k, tt.places) for k in ("id", "days", "first", "last", "dep", "arr", "service")] == [
        "1A01BT", "SX", "14/12/2026", "14/05/2027", "08:00", "09:01", CODE]
    calls = t.calls()
    assert [(c.loc, c.kind, c.shown("arr"), c.shown("dep")) for c in calls] == [
        ("BRGHTN", "S", "", "08:00"), ("HYWRDSH", "P", "", "08:20"), ("GTWK", "S", "08:40", "08:41"),
        ("VICTRIC", "S", "09:01", "")]
    assert calls[-1].editable("plat") and calls[-1].editable("arr") and not calls[-1].editable("dep")
    assert not tt.unsaved and tt.changes() == []


def test_a_copy_differs_only_in_the_fields_changed_and_undo_takes_them_back(tt, tmp_path):
    before = lines(tt.path)
    tt.set_field(tt.trains[:2], "service", OTHER)
    tt.set_call(tt.trains[0], 0, "plat", "7")
    assert report.summary(tt) == "3 changes to 2 trains" and tt.unsaved
    out = str(tmp_path / "copy.vpt")
    tt.save(out)
    assert not tt.unsaved
    after = lines(out)
    assert lines(tt.path) == before and len(after) == len(before)
    changed = [(a.split(b","), b.split(b",")) for a, b in zip(before, after) if a != b]
    assert [[i for i, (x, y) in enumerate(zip(a, b)) if x != y] for a, b in changed] == [[36, 78], [19], [36, 78]]
    assert [len(a) for a in before] == [len(b) for b in after]                 # (every field as wide as it was)
    while tt.undo():
        pass
    assert tt.changes() == [] and tt.unsaved                                    # (the copy saved has them)
    while tt.redo():
        pass
    assert len(tt.changes()) == 3 and not tt.unsaved


def test_a_new_train_id_changes_every_field_that_repeats_it(tt):
    tt.set_field([tt.trains[0]], "id", "2b07bt")
    head = tt.trains[0].head
    assert (tt.trains[0].id, head.text(23), head.text(52)) == ("2B07BT", "2", "ET2B07BT")


def test_new_dates_are_carried_to_the_changes_on_the_way(tt):
    tt.set_field([tt.trains[1]], "first", "21/12/2026")
    assert (tt.trains[1]["first"], tt.trains[1].notes[0].text(3)) == ("20261221", "20261221")
    with pytest.raises(EditError, match="before it starts"):
        tt.set_field([tt.trains[1]], "last", "20/12/2026")
    assert tt.trains[1]["last"] == "20270514"


def test_retiming_moves_every_time_and_what_repeats_them(tt):
    tt.retime(tt.trains[:1], 90)
    t = tt.trains[0]
    assert [c.shown("dep") or c.shown("arr") for c in t.calls()] == ["08:01½", "08:21½", "08:42½", "09:02½"]
    assert (t.shown("dep", {}), t.shown("arr", {})) == ("08:01½", "09:02½")
    (change,) = tt.changes()
    assert (change.what, change.was, change.now) == ("All times", "08:00 to 09:01", "08:01½ to 09:02½")


def test_one_time_changed_moves_the_later_ones_only_when_asked(tt):
    t = tt.trains[0]
    tt.set_call(t, 2, "dep", "08:44")
    assert [c.shown("dep") for c in t.calls()][:3] == ["08:00", "08:20", "08:44"]
    assert t.calls()[-1].shown("arr") == "09:01" and t.legs[1].text(18) == "240"        # (its wait, worked out again)
    tt.undo()
    tt.set_call(t, 2, "dep", "08:44", follow=True)
    assert t.calls()[-1].shown("arr") == "09:04" and t.shown("arr", {}) == "09:04"
    tt.undo()
    tt.set_call(t, 1, "dep", "08:22")                                        # (a passing train: its one time)
    assert (t.legs[0].text(9), t.legs[1].text(11)) == ("30120", "30120")


def test_a_time_after_midnight_is_typed_as_a_clock_shows_it(tt):
    t = tt.trains[2]
    assert t.calls()[-1].shown("arr") == "00:31"
    tt.set_call(t, 3, "arr", "00:35")
    assert t.legs[-1].text(11) == str(24 * HOUR + 35 * 60) and t.calls()[-1].shown("arr") == "00:35"


@pytest.mark.parametrize("do, says", [
    (lambda tt: tt.set_field(tt.trains, "service", "123"), "It takes 8 digits"),
    (lambda tt: tt.set_field(tt.trains, "days", "someday"), "is not a days code"),
    (lambda tt: tt.set_field(tt.trains, "first", "31/02/2027"), "is not a date"),
    (lambda tt: tt.set_field(tt.trains, "category", "O,"), "two letters"),
    (lambda tt: tt.set_call(tt.trains[0], 2, "arr", "08:50"), "run backwards"),
    (lambda tt: tt.set_call(tt.trains[0], 2, "dep", "25 past"), "is not a time"),
    (lambda tt: tt.retime(tt.trains, -9 * HOUR), "start on another day"),
    (lambda tt: tt.set_each([(tt.trains[0], "service", OTHER), (tt.trains[1], "service", "x")], "Pasted"), "8 digits"),
    (lambda tt: tt.set_each([(tt.trains[0], "origin", "GTWK")], "Pasted"), "cannot be typed here"),
    (lambda tt: tt.replatform(tt.trains, "BRGHTN", None, "12AB"), "cannot be used for the platform")])
def test_an_entry_that_cannot_be_is_refused_and_nothing_is_changed(tt, do, says):
    before = [list(r.cells) for t in tt.trains for r in (t.head, *t.legs, *t.notes)]
    with pytest.raises(EditError, match=says):
        do(tt)
    assert [r.cells for t in tt.trains for r in (t.head, *t.legs, *t.notes)] == before
    assert not tt.done and tt.changes() == []


def test_a_preview_lists_the_changes_and_makes_none(tt):
    tt.set_field(tt.trains[:1], "seating", "B")
    listed = tt.preview(lambda: tt.replatform(tt.trains, "BRGHTN", "4", "6"))
    assert [(tt.trains[c.train - 1].id, c.was, c.now) for c in listed] == [
        ("1A01BT", "4", "6"), ("1A03BT", "4", "6"), ("1A05BU", "4", "6")]
    assert tt.platforms(tt.trains, "BRGHTN") == {"4": 3, "5": 1}
    assert len(tt.done) == 1 and report.summary(tt) == "1 change to 1 train"


def test_find_and_replace_changes_only_the_trains_with_it(tt):
    batch = tt.replace(tt.trains, "id", "BT", "BW")
    assert [t.id for t in tt.trains] == ["1A01BW", "1A03BW", "1A05BW", "1A05BU"] and len(batch.changes) == 3


def test_what_to_check_names_shared_ids_days_dates_and_later_service_codes(tt):
    assert tt.problems() == []
    tt.set_field([tt.trains[1]], "service", OTHER)
    tt.set_field([tt.trains[0]], "id", "1A05BT")
    tt.set_field([tt.trains[3]], "last", "01/06/2027")
    tt.set_field([tt.trains[2]], "days", "Su")
    tt.set_field([tt.trains[2]], "last", "15/12/2026")
    said = [(t.n, text) for t, text in tt.problems()]
    assert said == [
        (2, "Its service code changes on the way as well, and that code is as it was."),
        (3, "It runs on no day: none of its days falls within its dates."),
        (4, "Its dates go outside the timetable's (13/12/2026 to 15/05/2027).")]
    tt.undo()
    tt.undo()                                                                 # (SX again: the same days as train 1)
    assert "Another 1A05BT runs on 110 dates it runs, from 14/12/2026." in [text for _t, text in tt.problems()]


def test_two_trains_on_one_path_keep_their_times(tmp_path):
    first, second = train("1A01BT", "101"), train("1A03BT", "101")
    tt = Timetable(write(tmp_path, first, second[:1]))
    with pytest.raises(EditError, match="another train's as well"):
        tt.retime(tt.trains[:1], 60)
    tt.set_field(tt.trains, "service", OTHER)                                 # (their own details can be changed)
    assert len(tt.changes()) == 2


def like(n, **kw):
    return train(f"1C{n:02}BT", str(200 + n), 7 * HOUR + n * 600, **kw)


def test_blank_details_are_filled_in_and_odd_ones_listed(tmp_path):
    tt = Timetable(write(tmp_path, *[like(n) for n in range(1, 8)], like(8, category="  "),
                         like(9, category="  ", status="CAN"), train("9Z01BT", "301", load="66    ")))
    odd = fillin.look(tt)
    assert [(o.train.id, o.key, o.was, o.like, o.fill) for o in odd] == [
        ("1C08BT", "category", "", "XX", True)]                               # (not the cancelled one, nor 9Z01)
    fillin.put(tt, odd)
    assert tt.trains[7]["category"] == "XX" and fillin.look(tt) == []


def test_a_detail_nearly_all_agree_on_is_listed_not_ticked(tmp_path):
    tt = Timetable(write(tmp_path, *[like(n) for n in range(1, 8)], like(8, load="170   ")))
    (odd,) = fillin.look(tt)
    assert (odd.train.id, odd.name, odd.was, odd.like, odd.why, odd.fill) == (
        "1C08BT", "Timing load", "170", "377", "7 of 7 trains like it", False)


def test_rsids_are_filled_in_by_the_checks_own_rules(tt):
    tt.set_field(tt.trains, "service", SOUTHERN)
    rows, none, alone = fillin.rsids(tt, "")
    assert not none and {key for _t, key, _v in rows} <= {"rsid", "portion"}
    tt.set_each(rows, "RSIDs filled in")
    given = [t["rsid"] for t in tt.trains]
    assert all(len(g) == 4 and g.isdecimal() for g in given), given


def test_the_copy_comes_with_a_workbook_of_the_changes(tt, tmp_path):
    import openpyxl
    with pytest.raises(EditError, match="the same as the file opened"):
        report.save_copy(tt, str(tmp_path))
    tt.set_field(tt.trains[:1], "service", OTHER)
    assert report.as_new(tt) == ""
    tt.set_field(tt.trains[1:3], "days", "SO")
    assert report.as_new(tt).startswith("2 trains changed ID, days or dates. Voyager Plan matches trains by these")
    vpt, book, only = report.save_copy(tt, str(tmp_path))
    again, _book, _only = report.save_copy(tt, str(tmp_path))
    assert only is None
    assert [os.path.basename(p) for p in (vpt, book)] == ["plan – edited.vpt", "plan – edited.xlsx"] and again != vpt
    wb = openpyxl.load_workbook(book)
    assert wb.sheetnames == ["Summary", "Changes", "To Check"]
    rows = [[c for c in r if c is not None] for r in wb["Changes"].iter_rows(values_only=True)]
    assert any(r[0] == "1A01BT" and r[-3:] == ["Service code", CODE, OTHER] for r in rows if r)
    wb.close()


def test_a_file_changed_since_it_was_opened_gives_no_copy(tt, tmp_path):
    tt.set_field(tt.trains[:1], "service", OTHER)
    write(tmp_path, train("1A01BT", "101"), train("1A03BT", "103", 9 * HOUR + 60))
    out = tmp_path / "copy.vpt"
    with pytest.raises(EditError):
        tt.save(str(out))
    assert not out.exists() and tt.unsaved


def test_a_file_that_is_not_a_vpt_says_so(tmp_path):
    bad = tmp_path / "x.vpt"
    bad.write_text("hello", encoding="utf8")
    with pytest.raises(EditError, match="not an Attune Voyager plan train export"):
        Timetable(str(bad))
    with pytest.raises(EditError, match="No trains were found"):
        Timetable(write(tmp_path))


def chosen(tt, **choice):
    return [t.id for t in choose.pick(tt, Choice(**choice))]


def test_trains_are_chosen_by_the_dates_and_days_they_run(tmp_path):
    tt = Timetable(write(
        tmp_path, train("1A01BS", "1", last="20270226"), train("1A01BU", "2", first="20270301"),
        train("1A03BT", "3", days=SO), train("1A05BU", "4", days=SU)))
    assert chosen(tt) == ["1A01BS", "1A01BU", "1A03BT", "1A05BU"]
    assert chosen(tt, first="01/03/2027", last="05/03/2027") == ["1A01BU"]        # (a Monday to Friday)
    assert chosen(tt, last="18/12/2026") == ["1A01BS"]
    assert chosen(tt, days=frozenset({5, 6})) == ["1A03BT", "1A05BU"]
    assert chosen(tt, first="27/02/2027", last="28/02/2027", days=frozenset({0, 5})) == ["1A03BT"]
    assert chosen(tt, among=frozenset({2, 3}), days=frozenset({0})) == ["1A01BU"]
    for wrong, words in (({"first": "02/01/2027", "last": "01/01/2027"}, "the wrong way round"),
                         ({"first": "soon"}, "'soon' is not a date"), ({"days": frozenset()}, "at least one day")):
        with pytest.raises(EditError, match=words):
            chosen(tt, **wrong)


@pytest.mark.parametrize("key, how, text, want", [
    ("id", "starts", "1a", ["1A01BT", "1A03BT"]), ("id", "is", "2C05BT, 1A01BT", ["1A01BT", "2C05BT"]),
    ("id", "not", "2C05BT, 1A01BT", ["1A03BT"]), ("id", "has", "03", ["1A03BT"]),
    ("id", "hasnt", "03", ["1A01BT", "2C05BT"]), ("service", "blank", "", ["2C05BT"]),
    ("service", "filled", "", ["1A01BT", "1A03BT"]), ("days", "is", "SO", ["1A03BT"]),
    ("days", "not", "SO", ["1A01BT", "2C05BT"]), ("dep", "before", "09:00", ["1A01BT"]),
    ("dep", "after", "09:00", ["2C05BT"]), ("dep", "is", "0900", ["1A03BT"]),
    ("last", "before", "01/03/2027", ["1A01BT"]), ("last", "is", "14/05/2027", ["1A03BT", "2C05BT"]),
    ("calls", "is", "hywrdsh", []), ("through", "is", "hywrdsh", ["1A01BT", "1A03BT"]),
    ("calls", "has", "gatwick", ["1A01BT", "1A03BT"]), ("calls", "not", "GTWK", ["2C05BT"]),
    ("origin", "is", "Brighton", ["1A01BT", "1A03BT", "2C05BT"])])
def test_a_filter_finds_its_trains(tmp_path, key, how, text, want):
    tt = Timetable(write(tmp_path, train("1A01BT", "1", last="20270226"), train("1A03BT", "2", 9 * HOUR, days=SO),
                         train("2C05BT", "3", 10 * HOUR, service="        ", stops=("BRGHTN", "HOVE"))))
    assert how in dict(choose.ways(tt, key))
    assert chosen(tt, rules=(Rule(key, how, text),)) == want


def test_filters_are_all_met_or_any(tt):
    two = (Rule("id", "starts", "1A05"), Rule("days", "is", "SO"))
    assert chosen(tt, rules=two) == ["1A05BU"]
    assert chosen(tt, rules=(two[0], Rule("dep", "is", "08:00")), any_rule=True) == ["1A01BT", "1A05BT", "1A05BU"]
    for rule, words in ((Rule("id", "is", " "), "Type what to look for in Train"),
                        (Rule("days", "is", "whenever"), "not a days code"), (Rule("dep", "is", "noon"), "not a time"),
                        (Rule("dep", "after", "08:00, 09:00"), "Type one time")):
        with pytest.raises(EditError, match=words):
            chosen(tt, rules=(rule,))


def test_a_copy_of_the_chosen_trains_holds_them_whole_and_no_others(tt, tmp_path):
    import openpyxl
    was = lines(tt.path)
    tt.set_field([tt.trains[1]], "service", OTHER)
    tt.set_field([tt.trains[3]], "load", "700")
    choice = Choice(frozenset({2, 4}), "Only the trains changed", rules=(Rule("id", "starts", "1A03"),))
    vpt, book, only = report.save_copy(tt, str(tmp_path), choice)
    assert os.path.basename(vpt) == "plan – chosen trains.vpt" and only == {2} and tt.unsaved     # (1A05BU is left)
    theirs = (b"00,", b"01,1A03BT", b"03,103,", b"04,103,")
    kept = [line for line in was if line.startswith(theirs)] + [b""]
    got = lines(vpt)
    assert [x.replace(OTHER.encode(), CODE.encode()) for x in got] == \
        [x.replace(OTHER.encode(), CODE.encode()) for x in kept] and got != kept
    again = Timetable(vpt)
    assert [t.id for t in again.trains] == ["1A03BT"] and again.trains[0].notes and again.trains[0]["service"] == OTHER
    wb = openpyxl.load_workbook(book)
    assert wb.sheetnames == ["Summary", "Changes", "To Check", "Trains Saved"]
    said = "\n".join(str(r[0]) for r in wb["Summary"].iter_rows(values_only=True))
    for words in ("Changed: 1 change to 1 train", "Trains saved: 1 of 4 trains", "Only the trains changed",
                  "Filter: Train starts with 1A03", "has not been checked"):
        assert words in said
    vpt, _book, only = report.save_copy(tt, str(tmp_path), Choice(frozenset({2, 4}), "Only the trains changed"))
    assert only == {2, 4} and not tt.unsaved and [t.id for t in Timetable(vpt).trains] == ["1A03BT", "1A05BU"]


def test_an_unchanged_timetable_is_saved_in_part_but_not_whole(tt, tmp_path):
    with pytest.raises(EditError, match="the same as the file opened"):
        report.save_copy(tt, str(tmp_path))
    with pytest.raises(EditError, match="No train fits"):
        report.save_copy(tt, str(tmp_path), Choice(rules=(Rule("id", "is", "9Z99"),)))
    vpt, _book, only = report.save_copy(tt, str(tmp_path), Choice(days=frozenset({5})))
    assert only == {4} and [t.id for t in Timetable(vpt).trains] == ["1A05BU"]
    assert choose.count_words(tt, []).startswith("No train fits")
    tt.set_field(tt.trains[:2], "load", "700")
    assert choose.count_words(tt, tt.trains) == "All 4 trains will be saved, 2 of them changed."
    assert choose.count_words(tt, tt.trains[1:]) == \
        "3 of 4 trains will be saved, 1 of them changed. 1 train you changed is not in it."


# ---------------------------------------------------------------------------------- what the check of 5.0.95 found
def test_changes_are_listed_against_the_file_however_they_were_made(tt):
    """(5.0.95) A retime undone by hand, or mixed with other edits, was listed step by step."""
    first = tt.trains[0]
    tt.retime([first], 60)
    tt.retime([first], -60)
    assert tt.changes() == []
    tt.retime([first], 60)
    tt.set_field([first], "service", OTHER)
    assert [(c.what, c.was, c.now) for c in tt.changes()] == [
        ("Service code", CODE, OTHER), ("All times", "08:00 to 09:01", "08:01 to 09:02")]
    while tt.done:
        tt.undo()
    assert tt.changes() == [] and not tt.unsaved


def test_from_and_to_can_be_pasted_together_in_either_order(tt):
    """(5.0.95) Moving both dates past the old ones was refused: each was looked at before the other was in."""
    t = tt.trains[0]
    for pair in ([("first", "17/05/2027"), ("last", "28/05/2027")], [("last", "18/12/2026"), ("first", "14/12/2026")]):
        tt.set_each([(t, key, text) for key, text in pair], "Pasted")
        assert [t.shown(key, tt.places) for key, _text in pair] == [text for _key, text in pair]
    with pytest.raises(EditError):
        tt.set_each([(t, "first", "01/06/2027"), (t, "last", "01/05/2027")], "Pasted")
    assert t.shown("last", tt.places) == "18/12/2026"


def test_a_filter_by_time_finds_a_train_that_arrives_after_midnight(tt):
    late = tt.trains[2]
    assert late.shown("arr", tt.places) == "00:31"
    assert chosen(tt, rules=(Rule("arr", "before", "01:00"),)) == [late.id]


def test_a_file_moved_or_a_workbook_that_fails_says_what_was_saved(tt, tmp_path, monkeypatch):
    tt.set_field(tt.trains[:1], "service", OTHER)

    def broken(*_a, **_k):
        raise PermissionError(13, "Access is denied")
    (tmp_path / "out").mkdir()
    with monkeypatch.context() as patch:
        patch.setattr(report, "write", broken)
        with pytest.raises(EditError, match="The copy was saved as 'plan – edited.vpt', but the workbook"):
            report.save_copy(tt, str(tmp_path / "out"))
    os.remove(tt.path)
    with pytest.raises(EditError, match="no longer where it was opened from"):
        report.save_copy(tt, str(tmp_path / "out"))
