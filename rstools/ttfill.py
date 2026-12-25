"""Which of a tool page's boxes a timetable set fills (stage 11 of the plan to 5.0, Q-022 as drawn: the line under
each page's title). Each task's boxes by key, as the page's fill_boxes names them (rstools.sidebyside.crosslinks' keys),
to the set it takes files from ('this' set, or its 'earlier' one), the kind of file (rstools.ttset.FILES, or
'xmls+stp': the XMLs and their STP XMLs) and whether the box takes several files. A box not listed is left alone."""
from __future__ import annotations

from typing import Dict, Optional, Tuple

Want = Tuple[str, str, bool]                 # ('this' or 'earlier', the set's kind of file, takes several)
THIS, EARLIER = "this", "earlier"

_PLANS = {"xml_a": (EARLIER, "xmls", False), "trent_a": (EARLIER, "trent", True),
          "xml_b": (THIS, "xmls", False), "trent_b": (THIS, "trent", True)}
_ONE_PLAN = {"xml_a": (THIS, "xmls", False), "trent_a": (THIS, "trent", True)}
_LIVE_PLANS = {"xa": (EARLIER, "xmls", False), "ta": (EARLIER, "trent", True),
               "xb": (THIS, "xmls", False), "tb": (THIS, "trent", True)}

WANTS: Dict[str, Dict[str, Dict[str, Want]]] = {
    "stock": {
        "compare": {"original": (EARLIER, "cwns", False), "updated": (THIS, "cwns", False)},
        "cumulative": {"updated": (THIS, "cwns", False)},
        "berth_make": {"berth:0": (THIS, "xmls", False), "berth:1": (THIS, "stp_xmls", False)},
        "berth_next": {"berth:0": (THIS, "xmls", False), "berth:1": (THIS, "stp_xmls", False)},
        "berth_blank": {"berth:0": (THIS, "xmls", False)},
        "berth_round": {"berth:1": (EARLIER, "xmls", True), "berth:2": (THIS, "xmls", True)},
        "work_berth": {"berth:1": (THIS, "xmls", False)},
        "cwn_periods:own": {"berth:0": (THIS, "cwns", False), "berth:2": (THIS, "xmls", False),
                            "berth:4": (THIS, "stp_xmls", False)},          # (the periods on the CWN's own tabs)
        "cwn_build": {"berth:0": (THIS, "xmls", False), "berth:1": (THIS, "vpts", False)},
        "merges": {"berth:0": (THIS, "xmls", False), "berth:1": (THIS, "vpts", False)},
    },
    "stats": {
        "create": _ONE_PLAN, "mileage": _ONE_PLAN, "units": _ONE_PLAN, "seats": _ONE_PLAN,
        "plans": _PLANS, "units_compare": _PLANS, "seats_compare": _PLANS,
        "summary": {"xml_a": (THIS, "xmls", False)},
        "summaries": {"xml_a": (EARLIER, "xmls", False), "xml_b": (THIS, "xmls", False)},
    },
    "timing": {"": {      # (Timing Tools' box keys name their task: one list for every task)
        "s4_xml": (THIS, "xmls", False), "s4_pdf": (THIS, "section4", True), "s4_vpt": (THIS, "vpts", False),
        "as_base": (THIS, "trackers", False), "as_xml": (THIS, "xmls", False), "as_vpt": (THIS, "vpts", False),
        "tv_vpt": (THIS, "vpts", False), "tv_xml": (THIS, "xmls", False), "dl_xml": (THIS, "xmls", False),
        "cs_old": (EARLIER, "xmls", True), "cs_new": (THIS, "xmls", True),
        "cs_old_s4": (EARLIER, "section4", True), "cs_new_s4": (THIS, "section4", True),
        "cs_loadings": (THIS, "loadings", True),
        "cc_old": (EARLIER, "xmls", True), "cc_new": (THIS, "xmls", True),
        "cc_old_load": (EARLIER, "loadings", True), "cc_new_load": (THIS, "loadings", True),
        "cr_xml": (THIS, "xmls+stp", True), "cr_loads": (THIS, "loadings", True),
        "rb_xml": (EARLIER, "xmls+stp", True), "rb_new": (THIS, "xmls", True)}},
    "live": {
        "cwn": {"a": (EARLIER, "cwns", False), "b": (THIS, "cwns", False)},
        "capacity": _LIVE_PLANS, "sp_plans": _LIVE_PLANS,
        "sp_summaries": {"xa": (EARLIER, "xmls", False), "xb": (THIS, "xmls", False)},
        "sp_merges": {"xa": (THIS, "xmls", False), "tb": (THIS, "vpts", False)},
        "s4docs": {"a": (EARLIER, "section4", True), "b": (THIS, "section4", True)},
        "berth_round": {"xa": (EARLIER, "xmls", True), "xb": (THIS, "xmls", True)},
    },
    "trackmap": {"": {"xml": (THIS, "xmls", False)}},
}


def wants(tool: str, mode: str) -> Dict[str, Want]:
    """The boxes the set fills on a page showing `mode` (Timing Tools and the track map: every box)."""
    by_mode = WANTS.get(tool, {})
    return by_mode.get(mode, by_mode.get("", {}))


def _files(tset, key: str):
    if tset is None:
        return []
    if key == "xmls+stp":
        return tset.files("xmls") + tset.files("stp_xmls")
    return tset.files(key)


def fills(tool: str, mode: str, boxes: Dict[str, str], tset, earlier=None, again: bool = False) -> Dict[str, str]:
    """The boxes to fill and what goes in each: only those empty now unless `again` (Fill from the set again), and
    only where the set has files of that kind. A box that takes one file gets the first."""
    out: Dict[str, str] = {}
    for box, (side, key, many) in wants(tool, mode).items():
        if box not in boxes or (boxes[box].strip() and not again):
            continue
        files = _files(tset if side == THIS else earlier, key)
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
