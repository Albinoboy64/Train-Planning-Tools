"""Which of a tool page's boxes a timetable set fills (stage 11 of the plan to 5.0, Q-022 as drawn: the line under
each page's title). Each task's boxes by key, as the page's fill_boxes names them (rstools.sidebyside.crosslinks' keys),
to the set it takes files from ('this' set, its 'earlier' one, or 'both', the earlier's first), the kind of file
(rstools.ttset.FILES, or one of JOINED or EITHER) and whether the box takes several files. A box not listed is left
alone: one that would change what a run makes (the layout of a berthing chart, a timetable to compare trains with),
and one for files a set does not hold (other operators', a trains to check list)."""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

Want = Tuple[str, str, bool]                 # ('this', 'earlier' or 'both', the set's kind of file, takes several)
THIS, EARLIER, BOTH = "this", "earlier", "both"
JOINED = {"xmls+stp": ("xmls", "stp_xmls")}             # kinds put in one box together
EITHER = {"cwns/workings": ("cwns", "workings")}        # the first of these kinds the set has
# a box left empty while another has files, as its task takes one or the other: (tool, task) -> {box: the other}
UNLESS = {("stock", "cwn_periods"): {"berth:2": "berth:1"}}

_PLANS = {"xml_a": (EARLIER, "xmls", False), "trent_a": (EARLIER, "trent", True),
          "xml_b": (THIS, "xmls", False), "trent_b": (THIS, "trent", True)}
_ONE_PLAN = {"xml_a": (THIS, "xmls", False), "trent_a": (THIS, "trent", True)}
_XML_STP = {"berth:0": (THIS, "xmls", False), "berth:1": (THIS, "stp_xmls", False)}
_LIVE_XML_STP = {"xa": (THIS, "xmls", False), "xb": (THIS, "stp_xmls", False)}
_SECTION4 = {"a": (EARLIER, "section4", True), "b": (THIS, "section4", True)}
_TPRS = {"a": (EARLIER, "tprs", True), "b": (THIS, "tprs", True)}
_LIVE_PLANS = {"xa": (EARLIER, "xmls", False), "ta": (EARLIER, "trent", True),
               "xb": (THIS, "xmls", False), "tb": (THIS, "trent", True)}

WANTS: Dict[str, Dict[str, Dict[str, Want]]] = {
    "stock": {
        "compare": {"original": (EARLIER, "cwns", False), "updated": (THIS, "cwns", False)},
        "cumulative": {"updated": (THIS, "cwns", False)},
        "station": {"util": (THIS, "xmls", False), "earlier": (EARLIER, "xmls", False)},
        "places": {"berth:0": (THIS, "xmls+stp", True)},
        "berth_make": _XML_STP, "berth_next": _XML_STP, "date_check": _XML_STP,
        "berth_dated": {"berth:0": (THIS, "xmls+stp", True)},
        "berth_blank": {"berth:0": (THIS, "xmls", False)},
        "berth_round": {"berth:0": (EARLIER, "charts", False), "berth:1": (EARLIER, "xmls", True),
                        "berth:2": (THIS, "xmls", True)},
        "berth_compare": {"berth:0": (EARLIER, "charts", False), "berth:1": (THIS, "charts", False)},
        "work_berth": {"berth:0": (THIS, "workings", False), "berth:1": (THIS, "xmls", False)},
        "work_check": {"berth:0": (THIS, "workings", False)},
        "add_others": {"berth:0": (THIS, "cwns/workings", False)},
        # (the first week's CWN and the XML whose date splits are laid onto it: a set's other CWNs are its other days,
        # not later periods, so those are chosen by hand)
        "cwn_periods": {"berth:0": (THIS, "cwns", False), "berth:2": (THIS, "xmls", False)},
        "cwn_periods:own": {"berth:0": (THIS, "cwns", False), "berth:2": (THIS, "xmls", False),
                            "berth:4": (THIS, "stp_xmls", False)},          # (the periods on the CWN's own tabs)
        "cwn_build": {"berth:0": (THIS, "xmls", False), "berth:1": (THIS, "vpts", False)},
        "cwn_check": {"berth:0": (THIS, "cwns", False), "berth:1": (THIS, "xmls", False),
                      "berth:2": (THIS, "vpts", False)},
        "merges": {"berth:0": (THIS, "xmls", False), "berth:1": (THIS, "vpts", False)},
    },
    "stats": {
        "create": _ONE_PLAN, "mileage": _ONE_PLAN, "units": _ONE_PLAN, "seats": _ONE_PLAN,
        "plans": _PLANS, "units_compare": _PLANS, "seats_compare": _PLANS,
        "summary": {"xml_a": (THIS, "xmls", False)},
        "summaries": {"xml_a": (EARLIER, "xmls", False), "xml_b": (THIS, "xmls", False)},
    },
    "timing": {
      "s4docs": _SECTION4, "tprs": _TPRS,       # (the two boxes the comparing tasks share: by task)
      "tprcheck": {"a": (THIS, "xmls", False), "b": (THIS, "tprs", True)},
      "": {               # (the others' keys name their task: one list for every task)
        "s4_xml": (THIS, "xmls", False), "s4_pdf": (THIS, "section4", True), "s4_vpt": (THIS, "vpts", False),
        "as_base": (THIS, "trackers", False), "as_xml": (THIS, "xmls", False), "as_vpt": (THIS, "vpts", False),
        "tv_vpt": (THIS, "vpts", False), "tv_xml": (THIS, "xmls", False),
        "tv_report": (THIS, "changes", False), "dl_xml": (THIS, "xmls", False),
        "cs_old": (EARLIER, "xmls", True), "cs_new": (THIS, "xmls", True),
        "cs_old_s4": (EARLIER, "section4", True), "cs_new_s4": (THIS, "section4", True),
        "cs_old_tprs": (EARLIER, "tprs", True), "cs_new_tprs": (THIS, "tprs", True),
        "cs_loadings": (THIS, "loadings", True),
        "cc_old": (EARLIER, "xmls", True), "cc_new": (THIS, "xmls", True),
        "cc_old_load": (EARLIER, "loadings", True), "cc_new_load": (THIS, "loadings", True),
        "cr_xml": (THIS, "xmls+stp", True), "cr_loads": (THIS, "loadings", True),
        "cr_tprs": (THIS, "tprs", True),
        "rb_xml": (EARLIER, "xmls+stp", True), "rb_new": (THIS, "xmls", True),
        "rb_tprs": (EARLIER, "tprs", True),                   # (the rules of the timetable that ran, as its XML)
        "rs_file": (THIS, "vpts", False), "rs_earlier": (EARLIER, "vpts", False),
        "wk_xml": (BOTH, "xmls+stp", True), "wk_prints": (BOTH, "crew_prints", True),
        "ck_xml": (THIS, "xmls", False), "ck_prints": (THIS, "crew_prints", True),
        "nr_xml": (THIS, "xmls+stp", True),
        "kr_xml": (THIS, "xmls+stp", True)}},
    "live": {
        "cwn": {"a": (EARLIER, "cwns", False), "b": (THIS, "cwns", False)},
        "cwn_check": {"a": (THIS, "cwns", False), "xa": (THIS, "xmls", False), "xb": (THIS, "vpts", False)},
        "capacity": _LIVE_PLANS, "sp_plans": _LIVE_PLANS, "units": _LIVE_PLANS,
        "sp_summaries": {"xa": (EARLIER, "xmls", False), "xb": (THIS, "xmls", False)},
        "sp_merges": {"xa": (THIS, "xmls", False), "tb": (THIS, "vpts", False)},
        "s4docs": _SECTION4, "tprs": _TPRS, "schedule": {"xa": (THIS, "xmls+stp", True)},
        "tprcheck": {"xa": (THIS, "xmls", False), "a": (THIS, "tprs", True)},
        "s4check": {"xa": (THIS, "xmls", False), "a": (THIS, "section4", True), "xb": (THIS, "vpts", False)},
        "associations": {"a": (THIS, "trackers", False), "xa": (THIS, "xmls", False), "xb": (THIS, "vpts", False)},
        "changes": {"a": (THIS, "changes", False), "xa": (THIS, "xmls", False), "xb": (THIS, "vpts", False)},
        "berthing": {"a": (EARLIER, "charts", False), "b": (THIS, "charts", False)},
        "berth_next": _LIVE_XML_STP, "date_check": _LIVE_XML_STP,
        "berth_round": {"a": (EARLIER, "charts", False), "xa": (EARLIER, "xmls", True), "xb": (THIS, "xmls", True)},
    },
    "trackmap": {"": {"xml": (THIS, "xmls", False)}},
    "editor": {"": {"vpt": (THIS, "vpts", False), "xml": (THIS, "xmls", False)}},
}


def wants(tool: str, mode: str) -> Dict[str, Want]:
    """The boxes the set fills on a page showing `mode` (Timing Tools and the track map: every box, Timing Tools'
    two shared ones as the task takes them)."""
    by_mode = WANTS.get(tool, {})
    return {**by_mode.get("", {}), **by_mode.get(mode, {})}


def _files(tset, key: str) -> List[str]:
    if tset is None:
        return []
    if key in EITHER:
        return next((got for k in EITHER[key] if (got := tset.files(k))), [])
    return [p for k in JOINED.get(key, (key,)) for p in tset.files(k)]


def fills(tool: str, mode: str, boxes: Dict[str, str], tset, earlier=None, again: bool = False) -> Dict[str, str]:
    """The boxes to fill and what goes in each: only those empty now unless `again` (Fill from the set again), and
    only where the set has files of that kind, and not a box whose task takes another one's files instead (UNLESS). A
    box that takes one file gets the first."""
    out: Dict[str, str] = {}
    unless = UNLESS.get((tool, mode), {})
    for box, (side, key, many) in wants(tool, mode).items():
        if box not in boxes or (boxes[box].strip() and not again):
            continue
        if boxes.get(unless.get(box, ""), "").strip():
            continue
        files = [p for s in {THIS: (tset,), EARLIER: (earlier,), BOTH: (earlier, tset)}[side] for p in _files(s, key)]
        if files:
            out[box] = "; ".join(files if many else files[:1])
    return out


def earlier_of(tset, sets) -> Optional[object]:
    """The set's earlier set, None when it has none (or it is gone)."""
    from rstools import ttset
    if tset is None or not tset.earlier:
        return None
    try:
        return ttset.find(sets, tset.earlier)
    except ttset.SetError:
        return None
