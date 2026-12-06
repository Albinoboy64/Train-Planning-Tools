"""The Live View tab's rules, shared by the Tk window (rstools.live.gui_tab and its mixins) and the Qt window
(tpt_qt.live): where dropped files go, the files a run needs, saved settings, the days of a CWN comparison, a run's
options, the status and note texts, the detail columns' widths and the train-details heading.

No window code: every function takes and returns plain values (the comparison itself is adapters.compute)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from rstools.naming import file_label, plural

from .model import CHANGED, DIFF_STATES, SAME, marked
from .specs import (CHECK_MODES, DROP_EXTS, FILES, OPTIONAL, PASSENGER_MODES, STATS_MODES, TICK, UNPAIRED_MODES,
                    _join, _split)


def boxes_of(mode: str) -> List[str]:
    return [k for k, *_r in FILES[mode]]


# ------------------------------------------------------------------------------------------------------ the options
@dataclass
class Look:
    """What a task shows besides its boxes."""
    days: bool                         # the day ticks (a CWN comparison)
    passenger: bool                    # 'Passenger times only'
    checks: bool                       # 'Check header' / 'Check timing'
    paired: bool                       # 'Ignore source-only' / 'Check differences' (nothing is paired in a check)
    options: bool                      # the options row at all


def layout(mode: str) -> Look:
    paired = mode not in UNPAIRED_MODES
    return Look(mode == "cwn", mode in PASSENGER_MODES, mode in CHECK_MODES, paired,
                paired or mode in PASSENGER_MODES or mode in CHECK_MODES)


def filter_after_check(check: bool, current: str) -> str:
    """The list's filter when 'Check differences' is turned on or off: paired trains are what is checked by eye."""
    if not check and current == "Differences only":
        return "All"
    if check and current == "Paired (check by eye)":
        return "Differences only"
    return current


# ------------------------------------------------------------------------------------------------------ files
@dataclass
class Placed:
    warning: str = ""
    files: Dict[str, str] = field(default_factory=dict)     # box -> its new text
    status: str = ""


def place_files(mode: str, paths: Sequence[str], boxes: Dict[str, str], key: Optional[str] = None) -> Placed:
    """Dropped on a box: the files go in that box (a box taking several adds them all). Dropped anywhere else: they
    fill the task's boxes in order, each by its file type."""
    spec = FILES[mode]
    target = next((s for s in spec if s[0] == key), None)
    if target is not None:
        box, label, exts, many = target
        found = [p for p in paths if p.lower().endswith(exts)]
        if found:
            return Placed(files={box: _join(boxes.get(box, ""), found) if many else found[0]},
                          status=f"{label.rstrip(':')} takes one file - the first was used."
                          if not many and len(found) > 1 else "")
        return Placed(warning=f"The {file_label(label)} box takes {' / '.join(exts)} files.")
    from rstools.dropping import Slot, route_drop

    class _Box:
        def __init__(self, text: str) -> None:
            self.text = text
            self.touched = False         # set by the drop, even to the same text (the window reacts to it)

        def get(self) -> str:
            return self.text

        def set(self, text: str) -> None:
            self.text = text
            self.touched = True
    held = {k: _Box(boxes.get(k, "")) for k, *_r in spec}
    takes = {k: DROP_EXTS.get((mode, k), exts) for k, _l, exts, _m in spec}   # (a box may take a kind only by hand)
    slots = [Slot(held[k], lambda p, e=takes[k]: p.lower().endswith(e), multi=many)  # type: ignore[misc]
             for k, _l, _e, many in spec]
    _placed, left = route_drop(paths, slots, join=lambda fs: _join("", fs))
    status = (f"{plural(len(left), 'file')} did not fit a box for this task and "
              + ("was" if len(left) == 1 else "were") + " left out.") if left else ""
    return Placed(files={k: b.get() for k, b in held.items() if b.touched}, status=status)


def files_for_run(mode: str, boxes: Dict[str, str]) -> Tuple[Dict[str, List[str]], str]:
    """(the files of each box, '') when a run can start, else ({}, what to choose or fix)."""
    out: Dict[str, List[str]] = {}
    for key, label, exts, many in FILES[mode]:
        paths = _split(boxes.get(key, ""))
        what = file_label(label)
        if not paths and (mode, key) in OPTIONAL:
            continue
        if not paths:
            return {}, f"Choose the {what}."
        if not many and len(paths) > 1:
            return {}, f"Choose one file for the {what}."
        for p in paths:
            if not os.path.isfile(p):
                return {}, f"This file could not be found:\n{p}"
            if not p.lower().endswith(exts):
                return {}, f"The {what} should be a {' / '.join(exts)} file:\n{p}"
        out[key] = paths
    return out, ""


def files_now(mode: str, boxes: Dict[str, str]) -> Dict[str, List[str]]:
    return {k: _split(boxes.get(k, "")) for k in boxes_of(mode) if _split(boxes.get(k, ""))}


def fits(mode: str, key: str, text: str) -> bool:
    """The files in a box are of the kind the task takes there (else the box is emptied)."""
    exts = next(s[2] for s in FILES[mode] if s[0] == key)
    return all(p.lower().endswith(exts) for p in _split(text))


def borrowed(mode: str, boxes: Dict[str, str], elsewhere: Dict[str, str]) -> Dict[str, str]:
    """The files the same check last used on another tab (`elsewhere`), for a task whose boxes are all empty; the
    boxes' own file types still apply."""
    keys = boxes_of(mode)
    if any((boxes.get(k) or "").strip() for k in keys):
        return {}
    exts = {k: e for k, _l, e, _m in FILES[mode]}
    out = {}
    for key, text in elsewhere.items():
        paths = _split(text or "")
        if key in exts and paths and all(p.lower().endswith(exts[key]) for p in paths):
            out[key] = text
    return out


# ------------------------------------------------------------------------------------------------------ settings
OPTION_KEYS = ("auto", "ignore_source_only", "check", "passenger_only", "check_header", "check_timing")


def saved_state(mode: str, boxes: Dict[str, str], opts: Dict[str, bool]) -> Dict[str, Any]:
    return {"mode": mode, "files": {k: boxes.get(k, "") for k in boxes_of(mode)}, "auto": opts["auto"],
            "ignore_source_only": opts["ignore_source_only"], "check": opts["check"],
            "passenger_only": opts["passenger_only"], "check_header": opts["check_header"],
            "check_timing": opts["check_timing"]}


def from_state(s: Dict[str, Any], passenger_now: bool) -> Tuple[Dict[str, str], Dict[str, bool]]:
    """(the boxes' text, the options) of a saved setting; passenger_only stays as it is when not saved."""
    files = {k: v for k, v in (s.get("files") or {}).items() if isinstance(v, str)}
    opts = {"auto": bool(s.get("auto", True)), "ignore_source_only": bool(s.get("ignore_source_only", False)),
            "check": bool(s.get("check", True)),
            "passenger_only": s["passenger_only"] if isinstance(s.get("passenger_only"), bool) else passenger_now,
            "check_header": s.get("check_header") is not False, "check_timing": s.get("check_timing") is not False}
    return files, opts


def files_in_state(s: Dict[str, Any]) -> List[str]:
    return [p for v in (s.get("files") or {}).values() for p in _split(v)]


# ------------------------------------------------------------------------------------------------------ days
def days_shown(mode: str, known: Set[int], ticked: Set[int]) -> Optional[List[int]]:
    """The days a CWN comparison is limited to (None: every day the CWNs cover)."""
    if mode != "cwn" or not known:
        return None
    chosen = ticked & known
    return None if chosen == known else sorted(chosen)


def days_note(known: Optional[Set[int]]) -> str:
    if not known:
        return "Days can be picked after Compare."
    from cwn_compare.days import label
    return f"The CWNs cover {label(known)}. Untick days to show only trains running on the ticked days."


# ------------------------------------------------------------------------------------------------------ the run
def run_options(mode: str, opts: Dict[str, bool], loose: bool, seats: Optional[dict],
                pack: Optional[dict]) -> Dict[str, Any]:
    """adapters.compute's options for a task: the tab's ticks (only those the task shows), Stock Tools' 'Ignore
    spacing', and the Stats Pack tab's capacity and pack choices for the Stats Pack tasks."""
    extra: Dict[str, Any] = dict(passenger_only=mode in PASSENGER_MODES and opts["passenger_only"],
                                 header=opts["check_header"] or mode not in CHECK_MODES,
                                 timing=opts["check_timing"] or mode not in CHECK_MODES, loose=loose)
    if mode == "capacity":
        extra["seats"] = seats or {}
    if mode in STATS_MODES and pack is not None:
        extra["pack"] = pack
    return extra


def loaded_text(refresh: bool, stamp: str, took: float, items: int, fresh: int, diffs: int, notes: int,
                restored: int) -> str:
    if refresh:
        return (f"Refreshed {stamp} ({took:.1f} s): {plural(fresh, 'item')} changed since the last refresh; "
                f"{plural(diffs, 'difference')} in all.")
    return (f"Compared {stamp} ({took:.1f} s): {plural(items, 'item')}, {diffs:,} with differences."
            + (f" {plural(notes, 'note')}." if notes else "")
            + (f" {restored} confirmed earlier (restored)." if restored else ""))


def refresh_failed_text(stamp: str, message: str) -> str:
    first = (message.splitlines() or ["Failed"])[0]
    return f"Refresh failed at {stamp}: {first} - will try again when the file is saved."


def differences(items: Iterable) -> int:
    return sum(1 for it in items if it.state in DIFF_STATES)


def column_widths(result) -> List[int]:
    """How many characters wide each detail column is made (listing.detail_width over a spread of the items)."""
    from .listing import detail_width
    cols = list(result.columns)
    seen: List[List[int]] = [[] for _c in cols]
    step = max(1, len(result.items) // 400)            # a spread of up to ~400 items is enough to size by
    for it in result.items[::step]:
        for row in it.rows:
            cap = 24 if row.state == "muted" else 200    # long details may be cut short rather than widen every column
            for i, cell in enumerate(row.cells[:len(cols)]):
                seen[i].append(min(cap, len(str(cell))))
    return [detail_width(c, s, last=i == len(cols) - 1) for i, (c, s) in enumerate(zip(cols, seen))]


# ------------------------------------------------------------------------------------------------------ details
def shown_rows(item, changed_only: bool) -> List[Any]:
    return [r for r in item.rows if not changed_only or r.state not in (SAME, "muted")]


def details_rows(item) -> List[Any]:
    return [r for r in item.rows if r.group == "details"]


def details_heading(details: Sequence[Any], is_open: bool, columns: int, title: str) -> List[str]:
    """The train details' heading row (train prints): its title, how many there are and how many differ."""
    differ = sum(1 for r in details if r.state not in (SAME, "muted"))
    info = (plural(len(details), "item") + (f" - {differ} {'differs' if differ == 1 else 'differ'}" if differ else "")
            + ("" if is_open else "   (click to show)"))
    cells = [title] + [""] * max(columns - 1, 0)
    if len(cells) > 2:
        cells[2] = info                                # in a wide column: nothing is clipped by the next one
    else:
        cells[0] = title + f" ({len(details)})"
    return marked(cells, len(cells), CHANGED if differ else SAME)


DETAILS_TITLES = ("Train Header Details", "Header Details", "Header")


def item_notes(item) -> List[str]:
    """The notes box for a train: what the list and heading do not already say."""
    notes = [n for n in (item.notes or []) if n.strip() != item.status.strip()]
    return notes or (["No differences."] if item.state == SAME else [])


def row_notes(columns: Sequence[str], cells: Sequence[Any], notes: Sequence[str]) -> List[str]:
    shown = [f"{c}: {v}" for c, v in zip(columns, cells) if str(v).strip()]
    return ["Selected row - " + "   |   ".join(shown), ""] + list(notes)


DETAILS_NOTE = "Train Header Details: click the heading (or press Enter) to show or hide them."
SAME_ROWS = "(every row is the same on both sides)"


def confirm_text(confirmed: bool) -> str:
    return "Unconfirm (Space)" if confirmed else f"{TICK} Confirm (Space)"


def count_text(shown: int, total: int, listed: int, most: int) -> str:
    extra = f" (first {most:,} shown - search to narrow)" if shown > listed else ""
    return f"{shown:,} shown of {total:,}{extra}"
