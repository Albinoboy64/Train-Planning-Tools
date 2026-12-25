"""What changed in a station working book since an earlier timetable (rstools.bookchanges, features plan phase 8):
the changed words marked in the book, every change on a Changes tab, and nothing else different."""
import os
import zipfile

import openpyxl
import pytest

from rstools import bookchanges as BC, stationbook as SB
from rstools.richmark import changed_pieces, pieces
from test_stationbook import write_xml

NB = SB.NBSP


def write_pair(folder):
    """The plan of test_stationbook, and the same a timetable later: 1A02 leaves a minute later, 1C04 from platform 4
    and on to Beta a minute later, 1F06 renumbered 1F08, 2E05 (Mondays and Fridays) with other stock and on Mondays
    only, and a new 2G07."""
    old, new = (os.path.join(str(folder), n) for n in ("swb_before.xml", "swb_after.xml"))
    write_xml(old)
    with open(old, encoding="utf-8") as fh:
        text = fh.read()
    for a, b in (('startdate="2023-12-10"', 'startdate="2024-06-02"'),
                 ('origin="AAA" dep="05:30:00"', 'origin="AAA" dep="05:31:00"'),
                 ('dest="AAA" arr="06:20:00" arrPlat="2"', 'dest="AAA" arr="06:20:00" arrPlat="4"'),
                 ('origin="AAA" dep="06:21:00" dest="BBB" arr="06:40:00" depPlat="2"',
                  'origin="AAA" dep="06:21:00" dest="BBB" arr="06:41:00" depPlat="4"'),
                 ("1F06XX", "1F08XX"), ('id="377/3"', 'id="387/1"'),
                 ('<train id="2E05XX" daysRun="NNYNNNYNN"', '<train id="2E05XX" daysRun="NNYNNNNNN"'),
                 ("</trainList>", '<train id="2G07XX" daysRun="NNYYYYYNN" planType="L"><leg origin="AAA" '
                                  'dep="09:00:00" dest="BBB" arr="09:20:00" depPlat="1"/></train></trainList>')):
        assert a in text, a
        text = text.replace(a, b)
    with open(new, "w", encoding="utf-8") as fh:
        fh.write(text)
    return old, new


@pytest.fixture
def pair(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    return write_pair(tmp_path)


def _changes(path):
    ws = openpyxl.load_workbook(path)["Changes"]
    rows = [[c or "" for c in r] for r in ws.iter_rows(min_row=4, values_only=True)]
    return {r[2]: r for r in rows}


def _bold(cell):
    """The words marked in a cell."""
    got = cell.value
    return "" if isinstance(got, str) or got is None else "|".join(
        b.text.strip() for b in got if getattr(b, "font", None) is not None and b.font.b)


def test_the_changes_are_marked_and_listed(pair, tmp_path):
    old, new = pair
    path, warnings, summary = SB.make_book(new, "Alpha", str(tmp_path), "book", day_types=["SX"], book_operator="GTR",
                                           earlier=old)
    assert summary.endswith("Since the earlier timetable: 4 trains changed, 1 added.") and warnings == []
    got = _changes(path)
    assert {k: (r[5], r[6]) for k, r in got.items() if k != "2E05XX"} == {
        "1A02XX": ("Changed", "Departs 05 30 → 05 31; Origin time 05 30 → 05 31"),
        "1C04XX": ("Changed", "Platform 2 → 4; Calls retimed: Beta 0640 → 0641"),
        "1F08XX": ("Changed", "Train ID 1F06XX → 1F08XX"),
        "2G07XX": ("Added", "")}
    assert got["1A02XX"][:5] == ["SX", "", "1A02XX", "05 31", "Gamma"]
    wb = openpyxl.load_workbook(path, rich_text=True)
    assert wb.sheetnames == ["Alpha (GTR) SX", "Changes"]
    rows = {str(r[1].value).split("\n")[0]: r for r in wb["Alpha (GTR) SX"].iter_rows(min_row=2)}
    assert [_bold(c) for c in rows["1C04XX"]] == ["", "", "", "", "", "(4)", f"BETA{NB}(0641)"]
    assert [_bold(c) for c in rows["1A02XX"]] == ["", "", "05 31", "", "", "05 31", ""]
    assert _bold(rows["1F08XX"][1]) == "1F08XX" and _bold(rows["2G07XX"][3]) == "Alpha"
    assert "387/1" in _bold(rows["2E05XX"][1]) and "Runs Monday only" in _bold(rows["2E05XX"][6]).replace("|", " ")
    assert rows["1C04XX"][5].fill.fill_type is None                       # (bold in colour, never a fill)


def test_a_day_taken_off_a_train_and_its_new_stock_are_both_said(pair, tmp_path):
    old, new = pair
    path, _w, _s = SB.make_book(new, "Alpha", str(tmp_path), "book", day_types=["SX"], book_operator="GTR",
                                earlier=old)
    ws = openpyxl.load_workbook(path)["Changes"]
    said = {(r[1], r[5], r[6]) for r in ws.iter_rows(min_row=4, values_only=True) if r[2] == "2E05XX"}
    assert said == {("Monday", "Changed", "Stock (377/3) → (387/1)"), ("Friday", "Changed", "No longer runs on Friday")}


def _parts(path):
    with zipfile.ZipFile(path) as z:
        return {n: z.read(n) for n in z.namelist() if n != "docProps/core.xml"}


def test_the_rows_are_the_same_as_without_the_option(pair, tmp_path):
    """The marks change no text, and with nothing changed no sheet differs by a byte."""
    old, new = pair
    plain, _w, _s = SB.make_book(new, "Alpha", str(tmp_path), "plain", book_operator="GTR")
    marked, _w, _s = SB.make_book(new, "Alpha", str(tmp_path), "marked", book_operator="GTR", earlier=old)
    a, b = openpyxl.load_workbook(plain), openpyxl.load_workbook(marked)
    assert b.sheetnames == [*a.sheetnames, "Changes"]
    for name in a.sheetnames:
        assert [list(r) for r in a[name].values] == [list(r) for r in b[name].values]
        assert {k: v.height for k, v in a[name].row_dimensions.items()} == {
            k: v.height for k, v in b[name].row_dimensions.items()}
    same, _w, summary = SB.make_book(new, "Alpha", str(tmp_path), "same", book_operator="GTR", earlier=new)
    assert summary.endswith("Since the earlier timetable: no changes.")
    assert openpyxl.load_workbook(same)["Changes"]["A4"].value == "None identified"
    one, two = _parts(plain), _parts(same)
    assert one["xl/worksheets/sheet1.xml"] == two["xl/worksheets/sheet1.xml"]


def test_a_train_moved_off_the_platforms_chosen_is_said_to_have_moved(pair, tmp_path):
    old, new = pair
    path, _w, _s = SB.make_book(new, "Alpha", str(tmp_path), "p12", platforms="1-2", day_types=["SX"],
                                book_operator="GTR", earlier=old)
    got = _changes(path)
    assert got["1C04XX"][5:] == ["Removed", "Now leaves from platform 4"]
    path, _w, _s = SB.make_book(new, "Alpha", str(tmp_path), "p4", platforms="4", day_types=["SX"],
                                book_operator="GTR", earlier=old)
    got = _changes(path)
    assert list(got) == ["1C04XX"] and got["1C04XX"][5] == "Changed" and got["1C04XX"][6].startswith("Platform 2 → 4")


def test_a_timetable_without_a_days_trains_or_diagrams_is_not_compared_on_them(pair, tmp_path):
    """A file exported for some days only: nothing is listed as taken out or as having lost its stock."""
    old, new = pair
    with open(new, encoding="utf-8") as fh:
        text = fh.read()
    head, rest = text.split("<unitDiagramList>")
    wednesday = str(tmp_path / "wednesday.xml")
    with open(wednesday, "w", encoding="utf-8") as fh:
        fh.write(head + "<unitDiagramList>" + rest.replace('daysrun="NNYYYYYNN"', 'daysrun="NNNNYNNNN"'))
    path, warnings, _s = SB.make_book(wednesday, "Alpha", str(tmp_path), "wo", day_types=["SX"], book_operator="GTR",
                                      earlier=old)
    assert any(w.startswith("Stock, inward workings and dividing trains are not compared on Monday, Tuesday, Thursday "
                            "and Friday") for w in warnings)
    assert not any("→ none" in r[6] for r in _changes(path).values())
    no_friday = str(tmp_path / "nofriday.xml")
    with open(no_friday, "w", encoding="utf-8") as fh:
        fh.write(text.replace("NNYYYYYNN", "NNYYYYNNN"))
    path, warnings, _s = SB.make_book(no_friday, "Alpha", str(tmp_path), "nf", day_types=["SX"], book_operator="GTR",
                                      earlier=old)
    assert any(w.startswith("Not compared on Friday: one of the two timetables has no trains at all then")
               for w in warnings)
    assert not any("longer runs" in r[6] for r in _changes(path).values())


def test_files_that_cannot_be_compared_are_refused(pair, tmp_path):
    old, new = pair
    vpt = tmp_path / "old.vpt"
    vpt.write_text("x")
    for earlier, why in ((str(vpt), "Compare two Attune XMLs or two VPTs"),
                         (str(tmp_path / "no.xml"), "could not be found")):
        with pytest.raises(SB.StationBookError, match=why):
            SB.make_book(new, "Alpha", str(tmp_path), earlier=earlier)
        with pytest.raises(SB.StationBookError, match=why):
            SB.make_books(new, [("Alpha", ""), ("Beta", "")], str(tmp_path), earlier=earlier)
    with open(old, encoding="utf-8") as fh:
        text = fh.read().replace('longDesc="Alpha"', 'longDesc="Omega"')
    other = tmp_path / "other.xml"
    other.write_text(text, encoding="utf-8")
    with pytest.raises(SB.StationBookError, match="not a location in the earlier XML"):
        SB.make_book(new, "Alpha", str(tmp_path), earlier=str(other))


def test_several_books_are_each_compared(pair, tmp_path):
    old, new = pair
    got = SB.make_books(new, [("Alpha", ""), ("Beta", "")], str(tmp_path), book_operator="GTR", earlier=old)
    assert all(not r[4] and "Since the earlier timetable:" in r[3] for r in got)


def test_marks_count_times_and_names_as_one_word():
    assert pieces("05 34\n(4)") == ["05 34", "\n", "(4)"]
    assert changed_pieces("05 34\n(4)", "05 34\n(5)") == {2}
    assert changed_pieces(f"A{NB}(0700) B{NB}(0710)", f"A{NB}(0700) B{NB}(0711)") == {2}


def test_the_commands_flags(pair, tmp_path, capsys):
    from rstools.commands.stationbook import stationbook_cli
    old, new = pair
    stationbook_cli(["--xml", new, "--station", "Alpha", "--book-operator", "GTR", "--earlier", old, "--colour",
                     "Orange", "--out", str(tmp_path), "--name", "cli"])
    assert "Since the earlier timetable: 4 trains changed, 1 added." in capsys.readouterr().out
    assert "Changes" in openpyxl.load_workbook(tmp_path / "cli.xlsx").sheetnames
    for args, why in ((["--colour", "Orange"], "--colour is for the changes marked"),
                      (["--earlier", str(tmp_path / "no.xml")], "could not be found")):
        with pytest.raises(SystemExit) as end:
            stationbook_cli(["--xml", new, "--station", "Alpha", "--out", str(tmp_path), *args])
        assert end.value.code == 2 and why in capsys.readouterr().err


def test_the_summary_leaves_out_what_there_is_none_of():
    made = BC.Changes("FFFF00", [], [], "", "", {BC.ADDED: 0, BC.REMOVED: 2, BC.CHANGED: 1})
    assert made.summary == "Since the earlier timetable: 1 train changed, 2 removed."
