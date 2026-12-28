"""Stage 10: what an input had that the app does not read is said in the log (rstools.formats), for Attune's XML
and VPT, Network Rail's CIF, TRENT's crew prints, a compendium and GTR's loadings; the files of today say nothing."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rstools import filecache, formats

XML = """<?xml version="1.0"?>
<diagramExchange version="1" plantype="L" startdate="2027-05-16" enddate="2027-12-11" creationdate="" user="x">
 <locationList><location tiploc="BRGHTN" shortDesc="BTN" longDesc="Brighton"/></locationList>
 <trainList><train id="1A01XX" trainKey="1" daysRun="1111100" planType="L" validFrom="2027-05-16"
   validUntil="2027-12-11"{extra_train}>
  <leg origin="BRGHTN" dest="HOVE" dep="08:00:00" arr="08:20:00"{extra_leg}/>{extra_part}
 </train></trainList>
</diagramExchange>"""


def _xml(path, extra_train="", extra_leg="", extra_part=""):
    path.write_text(XML.format(extra_train=extra_train, extra_leg=extra_leg, extra_part=extra_part), encoding="utf-8")
    return str(path)


def test_an_attune_xml_with_new_parts_says_which(tmp_path):
    from rstools import attune_xml
    formats.take()
    list(attune_xml.records(_xml(tmp_path / "today.xml")))
    assert formats.take() == []
    new = _xml(tmp_path / "new.xml", ' trainCategory="OO"', ' depLine="FL"', "<crewNote/>")
    list(attune_xml.records(new))
    notes = formats.take()
    assert notes == ["Note: new.xml has parts this version does not read: <crewNote>, leg depLine, train "
                     "trainCategory. The rest of the file was read as usual; if these parts matter, check the "
                     "output by hand."]
    assert formats.take() == []                                  # (said once)


def test_a_file_the_cache_serves_says_its_notes_again(tmp_path):
    from rstools import attune_xml
    new = _xml(tmp_path / "new.xml", extra_part="<crewNote/>")

    def read(path):
        return list(attune_xml.records(path))
    filecache.clear()
    formats.take()
    filecache.remember(read, new)
    first = formats.take()
    filecache.remember(read, new)                                # not read again: the notes are said again
    assert formats.take() == first and len(first) == 1
    _xml(tmp_path / "new.xml")                                   # changed since: an older reading's notes are not
    os.utime(new, (1_000_000, 1_000_000))
    filecache.remember(read, new)
    assert formats.take() == []
    filecache.clear()


def test_vpt_and_cif_records_of_a_new_kind_or_length(tmp_path):
    from others_fixture import make_cif, schedule
    from test_timetable import write_vpt
    from rstools.timetable import cif, vpt
    formats.take()
    p = str(tmp_path / "a.vpt")
    write_vpt(p, [dict(id="1A01XX", start="20270516", end="20271211", bits=2,
                       points=[dict(tip="BRGHTN", dep=8 * 3600, plat="2"), dict(tip="HOVE", arr=8 * 3600 + 1200)])])
    vpt._records(p)
    assert formats.take() == []
    with open(p, "a", encoding="latin-1") as fh:
        fh.write("05,new\n" + "03," + ",".join([""] * 16) + "\n")
    vpt._records(p)
    assert "records of a kind or length this version does not read: 03 (17 fields), 05." in formats.take()[0]
    c = str(tmp_path / "a.cif")
    make_cif(c, [schedule("A00001", "1A01", "1111100", "SN", [("BRGHTN", "", "0800", "1"), ("HOVE", "0820", "", "2")])])
    cif.read_plan(c)
    assert formats.take() == []
    with open(c, encoding="ascii") as fh:
        lines = fh.read().splitlines()
    lines.insert(1, "QQ" + " " * 78)
    with open(c, "w", encoding="ascii") as fh:
        fh.write("\n".join(lines) + "\n")
    cif.read_plan(c)
    assert "record types this version does not read: QQ." in formats.take()[0]


def test_crew_prints_and_compendiums_with_parts_not_read(tmp_path):
    from test_crew_prints import BOOK, SNGX, compendium_docx, docx
    from rstools.crew import compendium, prints
    formats.take()
    prints.read_print(docx(tmp_path / "sngx.docx", SNGX))
    compendium.read(compendium_docx(tmp_path / "book.docx", BOOK))
    assert formats.take() == []
    changed = [("h", "Walking Times"), ("t", [["Walk", "From", "To"], ["Platforms", "Room", "five"]])] + BOOK[:4]
    compendium.read(compendium_docx(tmp_path / "new.docx", changed))
    assert formats.take() == ["Note: new.docx has sections whose tables or lists this version does not read: Walking "
                              "Times. The rest of the file was read as usual; if these parts matter, check the output "
                              "by hand."]


def test_loadings_without_the_capacity_columns(tmp_path):
    import datetime
    import openpyxl
    from rstools.statspack import loadings as L
    formats.take()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append([L.HEADCODE, L.DATE, L.CRS, L.TIME, L.FORMATION, L.LOAD, "Seats"])
    ws.append(["1A01", datetime.datetime(2027, 5, 17), "BTN", datetime.datetime(2027, 5, 17, 8, 0), "377", 50, 200])
    p = str(tmp_path / "loads.xlsx")
    wb.save(p)
    L.read_file(p)
    notes = formats.take()
    assert len(notes) == 2
    assert ("has no columns First class seating capacity, Maximum standing capacity, Standard seating capacity, "
            "which this version reads, so the capacities are left out.") in notes[0]


def test_a_vpt_or_cif_that_stops_part_way_through_says_so(tmp_path):
    from others_fixture import make_cif, schedule
    from test_timetable import write_vpt
    from rstools.timetable import cif, vpt

    def cut(path, by):
        with open(path, "rb") as fh:
            data = fh.read().rstrip()
        with open(path, "wb") as fh:
            fh.write(by(data))
    formats.take()
    p = str(tmp_path / "a.vpt")
    trains = [dict(id=f"1A0{n}XX", start="20270516", end="20271211", bits=2,
                   points=[dict(tip="BRGHTN", dep=n * 3600, plat="2"), dict(tip="HOVE", arr=n * 3600 + 600),
                           dict(tip="WRTHNG", arr=n * 3600 + 1200)]) for n in (6, 7, 8)]
    said = ["Warning: a.vpt looks cut off: it stops part way through, so trains after that point are missing. Export "
            "or copy the file again."]
    write_vpt(p, trains)
    vpt._records(p)
    assert formats.take() == []
    cut(p, lambda data: b"\n".join(data.split(b"\n")[:-2]) + b"\n")   # its last train ends a leg early
    vpt._records(p)
    assert formats.take() == said
    write_vpt(p, trains)
    cut(p, lambda data: data[:-12])                                 # in the middle of a record: not called a new kind
    vpt._records(p)
    assert formats.take() == said
    c = str(tmp_path / "a.cif")
    make_cif(c, [schedule("A00001", "1A01", "1111100", "SN", [("BRGHTN", "", "0800", "1"), ("HOVE", "0820", "", "2")])])
    cut(c, lambda data: data.rpartition(b"ZZ")[0])
    cif.read_plan(c)
    assert formats.take() == [said[0].replace("a.vpt", "a.cif")]


def test_side_by_side_lists_what_its_files_had_among_its_notes(tmp_path):
    from test_timetable import write_vpt
    from rstools.sidebyside import adapters
    files = {}
    for side, id_ in (("a", "1A01XX"), ("b", "2B02XX")):
        p = str(tmp_path / f"{side}.vpt")
        write_vpt(p, [dict(id=id_, start="20270516", end="20271211", bits=2,
                           points=[dict(tip="BRGHTN", dep=8 * 3600), dict(tip="HOVE", arr=8 * 3600 + 1200)])])
        files[side] = [p]
    with open(files["b"][0], "a", encoding="latin-1") as fh:
        fh.write("05,new\n")
    got = adapters.compute("prints", files).warnings
    assert got[0].startswith("b.vpt has records of a kind or length this version does not read: 05.")
    assert got[1] == "No train is in both sides, so nothing was compared: check the files are the right ones."
    assert formats.take() == []
