"""Try it with sample files (stage 12 of the plan to 5.0): the files built into the app for Help > Check this PC
(rstools.checkpc.samples, made-up data only) put in a task's boxes, so a planner can see what a task does before
choosing their own files. The samples are unpacked once into the data folder's 'Sample files' folder; each task's
boxes, by the keys its page's fill_boxes takes (as rstools.ttfill names them), get the sample files listed here.
A task not listed has no sample set (its button is greyed and says so)."""
from __future__ import annotations

import os
from typing import Dict, List

FOLDER = "Sample files"

_STATS_ONE = {"xml_a": ["sp.xml"], "trent_a": ["sp.docx"]}
_STATS_TWO = {"xml_a": ["sp.xml"], "trent_a": ["sp.docx"], "xml_b": ["sp.xml"], "trent_b": ["sp.docx"]}
_LIVE_TWO = {"xa": ["sp.xml"], "ta": ["sp.docx"], "xb": ["sp.xml"], "tb": ["sp.docx"]}

SAMPLES: Dict[str, Dict[str, Dict[str, List[str]]]] = {
    "stock": {
        "compare": {"original": ["a.xlsx"], "updated": ["b.xlsx"]},
        "work_berth": {"berth:0": ["wk_a.xlsx"], "berth:1": ["berth.xml"]},
        "work_check": {"berth:0": ["wk_a.xlsx"]},
        "add_others": {"berth:0": ["wk_a.xlsx"], "berth:1": ["se.cif"]},
        "cwn_split": {"berth:0": ["split_cwn.xlsx"], "berth:1": ["split.xml"]},
        "cwn_periods": {"berth:0": ["periods-may.xlsx"], "berth:1": ["periods-sep.xlsx"]},
        "cwn_build": {"berth:0": ["cwnbuild.xml"], "berth:1": ["cwnbuild.vpt"]},
        "berth_make": {"berth:0": ["berth.xml"], "berth:2": ["berth_layout.xlsx"]},
        "berth_next": {"berth:0": ["berth.xml"]},
        "date_check": {"berth:0": ["split.xml"]},
        "merges": {"berth:0": ["daymerge.xml"], "berth:1": ["daymerge.vpt"]},
        "berth_blank": {"berth:0": ["berth.xml"]},
    },
    "stats": {
        "create": _STATS_ONE, "mileage": _STATS_ONE, "units": _STATS_ONE, "seats": _STATS_ONE,
        "plans": _STATS_TWO, "units_compare": _STATS_TWO, "seats_compare": _STATS_TWO,
        "summary": {"xml_a": ["sp.xml"]}, "summaries": {"xml_a": ["sp.xml"], "xml_b": ["sp.xml"]},
    },
    "timing": {
        "timetables": {"a": ["gtr.xlsx"], "b": ["nr.xlsx"]},
        "print_tt": {"a": ["attune.pdf"], "b": ["tt_check.xlsx"]},
        "list_tt": {"a": ["l1.csv"], "b": ["tt_check.xlsx"]},
        "prints": {"a": ["p1.pdf"], "b": ["p2.docx"]},
        "lists": {"a": ["l1.csv"], "b": ["l2.csv"]},
        "s4docs": {"a": ["s4_old.pdf"], "b": ["s4_new.pdf"]},
        "tprs": {"a": ["tpr_old.pdf"], "b": ["tpr_new.pdf"]},
        "section4": {"s4_xml": ["s4plan.xml"], "s4_pdf": ["s4_old.pdf"], "s4_vpt": ["v1.vpt"]},
        "associations": {"as_base": ["assoc_base.xlsx"], "as_xml": ["assoc.xml"], "as_vpt": ["assoc.vpt"]},
        "tovr": {"tv_report": ["changes.pdf"], "tv_vpt": ["changes.vpt"], "tv_trains": ["changes.vpt"]},
        "changesum": {"cs_old": ["cs/old.xml"], "cs_new": ["cs/new.xml"]},
        "changecheck": {"cc_summary": ["cc/filled.docx"], "cc_old": ["cc/in/old.xml"], "cc_new": ["cc/in/new.xml"]},
        "crowding": {"cr_xml": ["crowd/plan.xml"], "cr_loads": ["crowd/loads.xlsx"]},
        "robustness": {"rb_xml": ["robust/plan.xml"], "rb_new": ["robust/new.xml"]},
    },
    "live": {
        "cwn": {"a": ["a.xlsx"], "b": ["b.xlsx"]},
        "capacity": _LIVE_TWO, "sp_plans": _LIVE_TWO, "units": _LIVE_TWO,
        "sp_summaries": {"xa": ["sp.xml"], "xb": ["sp.xml"]},
        "timetables": {"a": ["gtr.xlsx"], "b": ["nr.xlsx"]},
        "prints": {"a": ["p1.pdf"], "b": ["p2.docx"]},
        "lists": {"a": ["l1.csv"], "b": ["l2.csv"]},
        "s4docs": {"a": ["s4_old.pdf"], "b": ["s4_new.pdf"]},
        "tprs": {"a": ["tpr_old.pdf"], "b": ["tpr_new.pdf"]},
        "changesum": {"xa": ["cs/old.xml"], "xb": ["cs/new.xml"]},
        "date_check": {"xa": ["split.xml"]},
    },
    "trackmap": {"": {"xml": ["berth.xml"]}},
}


def has(tool: str, mode: str) -> bool:
    by_mode = SAMPLES.get(tool, {})
    return bool(by_mode.get(mode, by_mode.get("")))


def folder() -> str:
    """The data folder's 'Sample files' folder (made, and the samples unpacked, by unpacked())."""
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), FOLDER)


def unpacked() -> str:
    """The sample files unpacked into folder(), once: a file already there is left alone (a planner may have
    opened it), and one missing is written again. Returns the folder."""
    from rstools.checkpc import samples
    from rstools.fsutil import atomic_path
    import base64
    where = folder()
    for name, data in samples.load()["inputs"].items():
        path = os.path.join(where, *name.split("/"))
        if os.path.isfile(path):
            continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with atomic_path(path) as tmp, open(tmp, "wb") as fh:
            fh.write(base64.b64decode(data))
    return where


def files_for(tool: str, mode: str, where: str) -> Dict[str, str]:
    """The task's boxes and the sample files that go in them (several joined with '; ', as the boxes take)."""
    by_mode = SAMPLES.get(tool, {})
    boxes = by_mode.get(mode, by_mode.get("", {}))
    return {box: "; ".join(os.path.join(where, *n.split("/")) for n in names) for box, names in boxes.items()}
