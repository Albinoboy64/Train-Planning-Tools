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
                want = {"xmls": "xml", "stp_xmls": "xml", "xmls+stp": "xml", "vpts": "vpt"}.get(boxes[box][1], "xlsx")
                want = "plan" if mode == "places" else want
                assert kind == want and ("STP" in label) == ("stp" in boxes[box][1]), (
                    mode, box, label)
            else:
                assert box in ("original", "updated") or (mode, box) in (("station", "util"),
                                                                                ("station", "earlier")), box
    for mode, boxes in F.WANTS["stats"].items():
        assert set(boxes) <= {k for k, _l in sp.FILES[mode]}, mode
    for mode, boxes in F.WANTS["live"].items():
        assert set(boxes) <= {k for k, *_r in specs.FILES[mode]}, mode
    timing = {f"{p}_{k}" for p, rows in (("s4", tt.S4_BOXES), ("as", tt.ASSOC_BOXES), ("tv", tt.TOVR_BOXES),
                                         ("cs", tt.CS_BOXES), ("cc", tt.CC_BOXES), ("cr", tt.CR_BOXES),
                                         ("rb", tt.RB_BOXES), ("wk", tt.WK_BOXES), ("rs", tt.RS_BOXES),
                                         ("kr", tt.KR_BOXES), ("ck", tt.CK_BOXES), ("nr", tt.NR_BOXES))
              for k, *_r in rows} | {"dl_xml"}
    assert set(F.WANTS["timing"][""]) <= timing
    assert all(m in tt.MODE_TEXT and set(b) <= {"a", "b"} for m, b in F.WANTS["timing"].items() if m)
    kinds = {k for k, _l in ttset.FILES} | set(F.JOINED) | set(F.EITHER)
    assert all(k in dict(ttset.FILES) for ks in (*F.JOINED.values(), *F.EITHER.values()) for k in ks)
    assert all(key in kinds and side in (F.THIS, F.EARLIER, F.BOTH) for tool in F.WANTS.values()
               for boxes in tool.values() for side, key, _many in boxes.values())


def _takes(tool, mode, box):
    """The extensions a page's box takes."""
    from rstools.sidebyside import specs
    from rstools.timetable import choices as tt
    if tool == "live":
        return next(e for k, _l, e, _m in specs.FILES[mode] if k == box)
    if tool == "timing" and mode:
        return tt.EXTS[mode]["ab".index(box)]
    rows = {"s4": [("xml", "", (".xml",)), ("pdf", "", (".pdf",)), ("vpt", "", (".vpt",))], "as": tt.ASSOC_BOXES,
            "tv": tt.TOVR_BOXES, "cs": tt.CS_BOXES, "cc": tt.CC_BOXES, "cr": tt.CR_BOXES, "rb": tt.RB_BOXES,
            "wk": tt.WK_BOXES, "rs": tt.RS_BOXES, "kr": tt.KR_BOXES, "ck": tt.CK_BOXES, "nr": tt.NR_BOXES,
            "dl": [("xml", "", (".xml",))]}
    task, _u, key = box.partition("_")
    return next(r[2] for r in rows[task] if r[0] == key)


def test_every_box_filled_takes_the_kind_of_file_it_gets():
    from rstools.filetypes import exts
    for tool in ("timing", "live"):
        for mode, boxes in F.WANTS[tool].items():
            for box, (_side, key, _many) in boxes.items():
                kinds = [k for one in F.JOINED.get(key, (key,)) for k in ttset.KINDS[one]]
                assert set(exts(kinds[0])) & set(_takes(tool, mode, box)), (tool, mode, box)


def test_the_tprs_and_the_other_new_kinds_fill_their_boxes():
    may = ttset.TimetableSet("May 27", xmls=["may.xml"], stp_xmls=["ms.xml"], vpts=["may.vpt"],
                             tprs=["m1.pdf", "m2.pdf"], workings=["mw.xlsx"], charts=["mc.xlsx"], changes=["ch.pdf"],
                             section4=["ms4.pdf"],
                             crew_prints=["mp.docx"])
    dec = ttset.TimetableSet("Dec 26", xmls=["dec.xml"], stp_xmls=["ds.xml"], vpts=["dec.vpt"], tprs=["d.pdf"],
                             charts=["dc.xlsx"], section4=["ds4.pdf"], crew_prints=["dp.docx"])

    def got(tool, mode, *boxes):
        return F.fills(tool, mode, dict.fromkeys(boxes, ""), may, dec)
    assert got("timing", "tprcheck", "a", "b") == {"a": "may.xml", "b": "m1.pdf; m2.pdf"}
    assert got("timing", "tprs", "a", "b") == {"a": "d.pdf", "b": "m1.pdf; m2.pdf"}
    assert got("timing", "s4docs", "a", "b") == {"a": "ds4.pdf", "b": "ms4.pdf"}
    assert got("timing", "timetables", "a", "b") == {}             # (a set has neither timetable)
    assert got("timing", "crowding", "cr_tprs", "rb_tprs", "cs_old_tprs", "cs_new_tprs", "tv_report") == {
        "cr_tprs": "m1.pdf; m2.pdf", "rb_tprs": "d.pdf", "cs_old_tprs": "d.pdf", "cs_new_tprs": "m1.pdf; m2.pdf",
        "tv_report": "ch.pdf"}
    assert got("timing", "work", "wk_xml", "wk_prints", "rs_file", "rs_earlier") == {
        "wk_xml": "dec.xml; ds.xml; may.xml; ms.xml", "wk_prints": "dp.docx; mp.docx", "rs_file": "may.vpt",
        "rs_earlier": "dec.vpt"}
    assert got("stock", "date_check", "berth:0", "berth:1") == {"berth:0": "may.xml", "berth:1": "ms.xml"}
    assert got("stock", "berth_dated", "berth:0", "berth:1") == {"berth:0": "may.xml; ms.xml"}
    assert got("stock", "berth_compare", "berth:0", "berth:1") == {"berth:0": "dc.xlsx", "berth:1": "mc.xlsx"}
    assert got("stock", "work_check", "berth:0") == {"berth:0": "mw.xlsx"} == got("stock", "add_others", "berth:0")
    assert got("live", "changes", "a", "xa", "xb", "tb") == {"a": "ch.pdf", "xa": "may.xml", "xb": "may.vpt"}


def test_combining_periods_is_given_the_xml_only_without_later_cwns():
    """The task takes the later periods' CWNs or the XML, never both: filling the XML beside the planner's CWNs would
    stop the run. The set's other CWNs are its other days, so they are not taken for later periods."""
    empty = {"berth:0": "", "berth:1": "", "berth:2": "", "berth:3": ""}
    may = ttset.TimetableSet("May 27", xmls=["may.xml"], cwns=["sx.xlsx", "so.xlsx"])
    assert F.fills("stock", "cwn_periods", empty, may) == {"berth:0": "sx.xlsx", "berth:2": "may.xml"}
    assert F.fills("stock", "cwn_periods", {**empty, "berth:1": "sep.xlsx"}, may, again=True) == {"berth:0": "sx.xlsx"}
