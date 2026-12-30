"""Try it with sample files (stage 12 of the plan to 5.0): the files built into the app for Help > Check this PC
(rstools.checkpc.samples, made-up data only) put in a task's boxes, so a planner can see what a task does before
choosing their own files. The samples are unpacked once into the data folder's 'Sample files' folder; each task's
boxes, by the keys its page's fill_boxes takes (as rstools.ttfill names them), get the sample files listed here.
A task not listed has no sample set: its button is greyed and says why (`why_none`). A few tasks need a word or a
date as well as files; those are listed too (TEXTS), under the names their page's fill_boxes takes.

The samples are never taken for the planner's own files: they are left out of the recent files, the lists every tool
shares and what a page remembers (`is_sample`)."""
from __future__ import annotations

import os
from typing import Dict, List, Sequence

FOLDER = "Sample files"

_STATS_ONE = {"xml_a": ["sp.xml"], "trent_a": ["sp.docx"]}
_STATS_TWO = {"xml_a": ["sp_before.xml"], "trent_a": ["sp_before.docx"], "xml_b": ["sp.xml"], "trent_b": ["sp.docx"]}
_LIVE_TWO = {"xa": ["sp_before.xml"], "ta": ["sp_before.docx"], "xb": ["sp.xml"], "tb": ["sp.docx"]}

SAMPLES: Dict[str, Dict[str, Dict[str, List[str]]]] = {
    "stock": {
        "compare": {"original": ["a.xlsx"], "updated": ["b.xlsx"]},
        "batch": {"original": ["bo"], "updated": ["bu"]},                    # (two folders)
        "reorder": {"util": ["multi.xlsx"]},
        "station": {"util": ["swb_after.xml"], "earlier": ["swb_before.xml"]},
        "places": {"berth:0": ["swb.xml"]},
        "work_berth": {"berth:0": ["wk_a.xlsx"], "berth:1": ["berth.xml"]},
        "work_check": {"berth:0": ["wk_a.xlsx"]},
        "add_others": {"berth:0": ["wk_a.xlsx"], "berth:1": ["se.cif"]},
        "cwn_periods": {"berth:0": ["periods-may.xlsx"], "berth:1": ["periods-sep.xlsx"]},
        "cwn_periods:own": {"berth:0": ["split_cwn.xlsx"], "berth:2": ["split.xml"]},
        "cwn_check": {"berth:0": ["cwncheck.xlsx"], "berth:1": ["cwnbuild.xml"], "berth:2": ["cwnbuild.vpt"]},
        "cwn_build": {"berth:0": ["cwnbuild.xml"], "berth:1": ["cwnbuild.vpt"]},
        "berth_make": {"berth:0": ["berth.xml"], "berth:2": ["berth_layout.xlsx"]},
        "berth_dated": {"berth:0": ["berth.xml"]},
        "berth_next": {"berth:0": ["berth.xml"]},
        "date_check": {"berth:0": ["split.xml"]},
        "merges": {"berth:0": ["daymerge.xml"], "berth:1": ["daymerge.vpt"]},
        "berth_blank": {"berth:0": ["berth.xml"]},
    },
    "stats": {
        "create": _STATS_ONE, "mileage": _STATS_ONE, "units": _STATS_ONE, "seats": _STATS_ONE,
        "plans": _STATS_TWO, "units_compare": _STATS_TWO, "seats_compare": _STATS_TWO,
        "summary": {"xml_a": ["sp.xml"]}, "summaries": {"xml_a": ["sp_before.xml"], "xml_b": ["sp.xml"]},
    },
    "timing": {
        "timetables": {"a": ["gtr.xlsx"], "b": ["nr.xlsx"]},
        "schedule": {"nr_xml": ["nrcheck.xml"], "nr_file": ["nrcheck.json.gz"]},
        "print_tt": {"a": ["attune.pdf"], "b": ["tt_check.xlsx"]},
        "prints": {"a": ["p1.pdf"], "b": ["p2.docx"]},
        "lists": {"a": ["l1.csv"], "b": ["l2.csv"]},
        "s4docs": {"a": ["s4_old.pdf"], "b": ["s4_new.pdf"]},
        "tprs": {"a": ["tpr_old.pdf"], "b": ["tpr_new.pdf"]},
        "section4": {"s4_xml": ["s4plan.xml"], "s4_pdf": ["s4_old.pdf"], "s4_vpt": ["v1.vpt"]},
        "associations": {"as_base": ["assoc_base.xlsx"], "as_xml": ["assoc.xml"], "as_vpt": ["assoc.vpt"]},
        "tovr": {"tv_report": ["changes.pdf"], "tv_vpt": ["changes.vpt"], "tv_trains": ["changes.vpt"]},
        "changesum": {"cs_old": ["cs/old.xml"], "cs_new": ["cs/new.xml"]},
        "crewcheck": {"ck_xml": ["robust/new.xml"], "ck_prints": ["crew-relief.docx"]},
        "work": {"wk_xml": ["work/May 26.xml", "work/Dec 26.xml", "work/May 27.xml"]},
        "rsids": {"rs_file": ["rsids.csv"], "rs_earlier": ["rsids_before.csv"]},
        "crowding": {"cr_xml": ["crowd/plan.xml"], "cr_loads": ["crowd/loads.xlsx"]},
        "robustness": {"rb_xml": ["robust/plan.xml"], "rb_new": ["robust/new.xml"]},
    },
    "live": {
        "cwn": {"a": ["a.xlsx"], "b": ["b.xlsx"]},
        "capacity": _LIVE_TWO, "sp_plans": _LIVE_TWO, "units": _LIVE_TWO,
        "sp_summaries": {"xa": ["sp_before.xml"], "xb": ["sp.xml"]},
        "timetables": {"a": ["gtr.xlsx"], "b": ["nr.xlsx"]},
        "prints": {"a": ["p1.pdf"], "b": ["p2.docx"]},
        "lists": {"a": ["l1.csv"], "b": ["l2.csv"]},
        "s4docs": {"a": ["s4_old.pdf"], "b": ["s4_new.pdf"]},
        "tprs": {"a": ["tpr_old.pdf"], "b": ["tpr_new.pdf"]},
        "date_check": {"xa": ["split.xml"]},
        "schedule": {"xa": ["nrcheck.xml"], "b": ["nrcheck.json.gz"]},
        "cwn_check": {"a": ["cwncheck.xlsx"], "xa": ["cwnbuild.xml"], "xb": ["cwnbuild.vpt"]},
    },
    "trackmap": {"": {"xml": ["berth.xml"]}},
    "editor": {"": {"vpt": ["cwnbuild.vpt"], "xml": ["split.xml"]}},
}

# the words and dates a task needs beside its sample files, by the same keys as its boxes
TEXTS: Dict[str, Dict[str, Dict[str, str]]] = {
    "stock": {"station": {"station": "Alpha", "platforms": "", "list": "", "operator": "All GTR"},
              "places": {"pl_places": "Alpha", "pl_d1": "02/11/2026", "pl_d2": "", "pl_cdate": ""},
              "berth_dated": {"period": "04/01/2027 to 10/01/2027"}},
}

# the days the Stats Pack's sample prints and XMLs have ('0' is Monday), ticked while they are in its boxes
STATS_DAYS = ("0", "1")

NO_SAMPLES = "This task has no sample files: choose your own."
# why a task has none, where there is more to say than that
WHY_NONE: Dict[str, Dict[str, str]] = {
    "stock": {"stp_macro": "This task needs no files: run it as it is.",
              "cumulative": "This task has no sample files: it needs a comparison CWN this app has made.",
              "berth_round": "This task has no sample files: it needs a berthing chart this app has made.",
              "berth_compare": "This task has no sample files: it needs two berthing charts this app has made."},
    "stats": {"packs": "This task has no sample files: it needs two stats packs this app has made."},
    "timing": {"delays": "This task has no sample files: it needs trains that have really run.",
               "changecheck": "This task has no sample files: it needs trains that have really run.",
               "crewreliefs": "This task has no sample files: it needs the relief points from your own crew prints.",
               "crewcancels": "This task needs no files: choose the dates and run it.",
               "laterunning": "This task needs no files: it reads the real times kept while Live trains is on."},
}


def why_none(tool: str, mode: str) -> str:
    """Why a task's *Try it with sample files* is greyed ('' for one with samples)."""
    return "" if has(tool, mode) else WHY_NONE.get(tool, {}).get(mode, NO_SAMPLES)


def is_sample(path: str) -> bool:
    """A path to one of the unpacked sample files (or their folder)."""
    path = (path or "").strip().strip('"')
    if not path:
        return False
    where, path = (os.path.normcase(os.path.normpath(p)) for p in (folder(), path))
    return path == where or path.startswith(where + os.sep)


def any_sample(texts: Sequence[str]) -> bool:
    """One of the paths in these box texts (several joined with '; ') is a sample file."""
    return any(is_sample(p) for text in texts for p in (text or "").split(";"))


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
    """The task's boxes and the sample files that go in them (several joined with '; ', as the boxes take), then the
    words it needs beside them (TEXTS)."""
    by_mode = SAMPLES.get(tool, {})
    boxes = by_mode.get(mode, by_mode.get("", {}))
    files = {box: "; ".join(os.path.join(where, *n.split("/")) for n in names) for box, names in boxes.items()}
    return {**files, **TEXTS.get(tool, {}).get(mode, {})}
