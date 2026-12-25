"""The line under each tool page's title (stage 11, Q-022 as drawn): which boxes a timetable set fills, only the
empty ones unless filled again, and that every task and box named is one the page really has."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools import ttfill as F, ttset

MAY = ttset.TimetableSet("May 27", xmls=["may.xml", "may tlgn.xml"], stp_xmls=["may stp.xml"], cwns=["may.xlsx"],
                         trent=["sx.docx", "so.docx"], earlier="Dec 26")
DEC = ttset.TimetableSet("Dec 26", xmls=["dec.xml"], cwns=["dec.xlsx"])


def test_only_the_empty_boxes_are_filled_unless_filled_again():
    boxes = {"original": "", "updated": "mine.xlsx", "util": ""}
    assert F.fills("stock", "compare", boxes, MAY, DEC) == {"original": "dec.xlsx"}
    assert F.fills("stock", "compare", boxes, MAY, DEC, again=True) == {"original": "dec.xlsx", "updated": "may.xlsx"}
    assert F.fills("stock", "compare", boxes, MAY, None) == {}                 # (no earlier set: left alone)
    assert F.fills("stock", "reorder", {"original": ""}, MAY, DEC) == {}        # (a task the set has nothing for)


def test_a_box_for_one_file_gets_the_first_and_one_for_several_gets_all():
    got = F.fills("stats", "plans", {"xml_a": "", "trent_a": "", "xml_b": "", "trent_b": ""}, MAY, DEC)
    assert got == {"xml_a": "dec.xml", "xml_b": "may.xml", "trent_b": "sx.docx; so.docx"}
    assert F.fills("timing", "crowding", {"cr_xml": "", "dl_xml": ""}, MAY) == {
        "cr_xml": "may.xml; may tlgn.xml; may stp.xml", "dl_xml": "may.xml"}
    assert F.fills("trackmap", "", {"xml": ""}, MAY) == {"xml": "may.xml"}
    assert F.earlier_of(MAY, [DEC, MAY]) is DEC and F.earlier_of(DEC, [DEC, MAY]) is None
    assert F.earlier_of(MAY, [MAY]) is None


def test_every_task_and_box_named_is_one_the_page_has():
    from cwn_compare import stock_specs
    from rstools.sidebyside import specs
    from rstools.statspack import choices as sp
    from rstools.timetable import choices as tt
    stock_modes = {m for m, _t in stock_specs.STOCK_TASKS}
    for mode, boxes in F.WANTS["stock"].items():
        mode, _colon, layout = mode.partition(":")                       # (a layout with its own files)
        assert mode in stock_modes and layout in ("", "own"), mode
        for box in boxes:
            if box.startswith("berth:"):
                label, kind = stock_specs.BERTH_MODES[mode][1][int(box[6:])]
                want = {"xmls": "xml", "stp_xmls": "xml", "cwns": "xlsx", "vpts": "vpt"}[boxes[box][1]]
                assert kind == want and ("STP" in label) == (boxes[box][1] == "stp_xmls"), (mode, box, label)
            else:
                assert box in ("original", "updated"), box
    for mode, boxes in F.WANTS["stats"].items():
        assert set(boxes) <= {k for k, _l in sp.FILES[mode]}, mode
    for mode, boxes in F.WANTS["live"].items():
        assert set(boxes) <= {k for k, *_r in specs.FILES[mode]}, mode
    timing = {f"{p}_{k}" for p, rows in (("s4", tt.S4_BOXES), ("as", tt.ASSOC_BOXES), ("tv", tt.TOVR_BOXES),
                                         ("cs", tt.CS_BOXES), ("cc", tt.CC_BOXES), ("cr", tt.CR_BOXES),
                                         ("rb", tt.RB_BOXES)) for k, *_r in rows} | {"dl_xml"}
    assert set(F.WANTS["timing"][""]) <= timing
    kinds = {k for k, _l in ttset.FILES} | {"xmls+stp"}
    assert all(key in kinds and side in (F.THIS, F.EARLIER) for tool in F.WANTS.values() for boxes in tool.values()
               for side, key, _many in boxes.values())
