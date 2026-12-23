"""One menu for any train (stage 11, Q-022 as drawn): its items in the owner's order, greyed with the reason when
they do not apply, its heading, and the unit diagram and crew turns behind two of them."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools import trainmenu as M, ttset


def _xml(tmp_path):
    import test_changesummary as T
    T.write_pair(str(tmp_path / "in"))
    return str(tmp_path / "in" / "new.xml")


def test_the_items_are_in_the_agreed_order_and_say_why_when_greyed():
    bare = M.entries(M.Train("1F04"))
    assert [e.label for e in bare] == ["Show on the track map", "Show where it is now (Live trains)",
                                       "Open its unit diagram...",
                                       "Show its crew turns...", "Compare with the earlier timetable",
                                       "Crowding and punctuality", "Copy headcode"]
    assert [e.enabled for e in bare] == [False] * 6 + [True]
    assert {e.why for e in bare[:6]} == {M.NO_XML, M.LIVE_OFF, M.NO_CREW}
    full = M.entries(M.Train("1F04", "x.xml", 0, "Dec 26", ["dec.xml"], True, True))
    assert all(e.enabled and not e.why for e in full) and full[4].label == "Compare with Dec 26"
    no_earlier = M.entries(M.Train("1F04", "x.xml"))
    assert (no_earlier[4].enabled, no_earlier[4].why) == (False, M.NO_EARLIER)


def test_the_train_takes_its_files_from_the_set_unless_the_page_gives_an_xml():
    dec = ttset.TimetableSet("Dec 26", xmls=["dec.xml"])
    may = ttset.TimetableSet("May 27", xmls=["may.xml"], crew_prints=["crew.docx"], earlier="Dec 26")
    t = M.for_set("1f04x", may, [dec, may], day=2, live_on=True)
    assert (t.headcode, t.xml, t.day, t.earlier, t.earlier_xmls, t.live_on, t.crew) == (
        "1F04", "may.xml", 2, "Dec 26", ["dec.xml"], True, True)
    assert M.for_set("1F04", may, [dec, may], xml="own.xml").xml == "own.xml"
    none = M.for_set("1F04", None)
    assert (none.xml, none.earlier, none.crew) == ("", "", False)
    assert M.for_set("1F04", None, crew_read=True).crew


def test_the_heading_and_unit_diagram_come_from_the_xml(tmp_path):
    xml = _xml(tmp_path)
    assert M.heading(M.Train("1A01", xml, 0)) == "1A01 – Brighton 06:00 to London Victoria (C), Every day"
    assert M.heading(M.Train("9Z99", xml)) == "9Z99"
    assert M.heading(M.Train("1A01", str(tmp_path / "gone.xml"))) == "1A01"
    title, rows = M.diagram_rows(xml, "2H05", 0)
    assert title == "Diagram BI3 on Mon: 1 train."
    assert rows == [("2H05 (this train)", "Brighton", "08:00", "London Victoria (C)", "09:00")]
    assert M.diagram_rows(xml, "9Z99", 0) == ("", [])


def test_the_crew_turns_are_found_by_headcode_and_days():
    work = [{"Depot": "BTN", "Turn": "101", "Days": "SX", "Print": "BTN 101 SX DVR", "Train": "1A01",
             "Joins": "Brighton", "Joins at": "06:00", "Leaves": "Victoria", "Leaves at": "07:02"},
            {"Depot": "SLS", "Turn": "7", "Days": "SU", "Train": "1A01", "Joins at": "08:00"},
            {"Depot": "BTN", "Turn": "102", "Days": "SX", "Train": "2H05", "Joins at": "08:00"}]
    assert M.crew_rows(work, "1A01", [0]) == [("BTN 101 SX (DVR)", "Brighton", "06:00", "Victoria", "07:02")]
    assert [r[0] for r in M.crew_rows(work, "1A01", [])] == ["BTN 101 SX (DVR)", "SLS 7 SU"]
