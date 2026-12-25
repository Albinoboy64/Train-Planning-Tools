"""Side by side's rules (its settings are still named `live`), used by the window (tpt_qt.sidebyside): where dropped
files go, the files a run needs, saved settings, the days of a CWN comparison, a run's options, the run button's and
the status and note texts, the detail columns' widths, the train-details heading and which tasks offer a train's
route.

No window code: every function takes and returns plain values (the comparison itself is adapters.compute)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from rstools.naming import file_label, plural
from rstools.timetable import reference

from .model import CHANGED, DIFF_STATES, SAME, marked
from .specs import (CHECK_MODES, DROP_EXTS, FILES, OPTIONAL, OTHERS, PASSENGER_MODES, STATS_MODES, UNPAIRED_MODES,
                    _join, _split)
from .watch import named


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


def trent_box(mode: str, key: str) -> bool:
    """The box takes TRENT VL29 prints (Word files only): one plan's set of prints."""
    return tuple(next((e for k, _l, e, _m in FILES[mode] if k == key), ())) == (".docx",)


def place_files(mode: str, paths: Sequence[str], boxes: Dict[str, str], key: Optional[str] = None) -> Placed:
    """Dropped on a box: the files go in that box. A box of TRENT prints (one plan's set) then holds the files
    dropped, in place of those it held; any other box taking several adds them. Dropped anywhere else: they fill the
    task's boxes in order, each by its file type."""
    spec = FILES[mode]
    target = next((s for s in spec if s[0] == key), None)
    if target is not None:
        box, label, exts, many = target
        found = [p for p in paths if p.lower().endswith(exts)]
        if found:
            if mode == "print_tt" and box == "a":       # (prints join prints; a train list is on its own)
                return Placed(files={box: _join("", reference.added(_split(boxes.get(box, "")), found))})
            kept = "" if trent_box(mode, box) else boxes.get(box, "")
            return Placed(files={box: _join(kept, found) if many else found[0]},
                          status=f"The {file_label(label)} box takes one file, so the first was used."
                          if not many and len(found) > 1 else "")
        return Placed(warning=f"The {file_label(label)} box takes {' / '.join(exts)} files.")
    from rstools.dropping import Slot, route_drop

    takes = {k: DROP_EXTS.get((mode, k), exts) for k, _l, exts, _m in spec}   # (a box may take a kind only by hand)
    several = {k: many for k, _l, _e, many in spec}
    if mode == "print_tt":                 # (prints given: the workbook is the timetable; else a list, then it)
        lists = not any(p.lower().endswith(reference.PRINT_EXTS) for p in [*paths, *_split(boxes.get("a", ""))])
        takes["a"], several["a"] = reference.LIST_EXTS if lists else reference.PRINT_EXTS, not lists
    slots = [Slot(boxes.get(k, ""), lambda p, e=takes[k]: p.lower().endswith(e), multi=several[k], key=k)  # type: ignore[misc]
             for k, *_r in spec]
    _placed, left = route_drop(paths, slots, join=lambda fs: _join("", fs))
    status = (f"{plural(len(left), 'file')} did not fit a box for this task and "
              + ("was" if len(left) == 1 else "were") + " left out.") if left else ""
    return Placed(files={str(sl.key): sl.text for sl in slots if sl.touched}, status=status)


def files_for_run(mode: str, boxes: Dict[str, str]) -> Tuple[Dict[str, List[str]], str]:
    """(the files of each box, '') when a run can start, else ({}, what to choose or fix). A task with no boxes (the
    running check: its choices are Timing Tools') has nothing to choose here: running_query checks it."""
    if not FILES[mode]:
        return {}, ""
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
                from rstools.fsutil import no_file
                return {}, no_file(p)
            if not p.lower().endswith(exts):
                return {}, f"The {what} should be a {' / '.join(exts)} file:\n{p}"
        out[key] = paths
    if not out:                                         # (a task whose every box is optional still needs one)
        return {}, f"Choose the {file_label(FILES[mode][0][1])}."
    if mode == "print_tt" and reference.problem(out["a"]):
        return {}, reference.ONE_KIND
    # (the shared other operators' files may hold one of the task's own, as on the tool pages, which take it too)
    problem = same_file_problem({k: v for k, v in out.items() if k != others_box(mode)})
    return ({}, problem) if problem else (out, "")


def others_box(mode: str) -> str:
    """The task's box showing the other operators' files every tool shares (Options.other_files), or ''."""
    return OTHERS.get(mode, "")


def others_list(text: str) -> List[str]:
    """The other operators' files in a box's text, each once, in order (as the shared list keeps them)."""
    return list(dict.fromkeys(_split(text or "")))


def saved_others(mode: str, files: Dict[str, str]) -> List[str]:
    """The other operators' files a saved setting or progress names, for the shared list. One that names none
    leaves the shared list as it is: the list is every tool's, not only this setting's."""
    key = others_box(mode)
    return others_list(files.get(key, "")) if key else []


def files_now(mode: str, boxes: Dict[str, str]) -> Dict[str, List[str]]:
    return {k: _split(boxes.get(k, "")) for k in boxes_of(mode) if _split(boxes.get(k, ""))}


def fits(mode: str, key: str, text: str) -> bool:
    """The files in a box are of the kind the task takes there (else the box is emptied)."""
    exts = next(s[2] for s in FILES[mode] if s[0] == key)
    return all(p.lower().endswith(exts) for p in _split(text))


def borrowed(mode: str, boxes: Dict[str, str], elsewhere: Dict[str, str]) -> Dict[str, str]:
    """The files the same check last used on another tab (`elsewhere`), for a task whose boxes are all empty; the
    boxes' own file types still apply."""
    keys = [k for k in boxes_of(mode) if k != others_box(mode)]   # (the shared other operators' files: not
    if any((boxes.get(k) or "").strip() for k in keys):              # borrowed, and shown whatever is)
        return {}
    exts = {k: e for k, _l, e, _m in FILES[mode]}
    out = {}
    for key, text in elsewhere.items():
        paths = _split(text or "")
        if key in keys and paths and all(p.lower().endswith(exts[key]) for p in paths):
            out[key] = text
    return out


def files_kept(mode: str, boxes: Dict[str, str]) -> Dict[str, str]:
    """The task's boxes as the page remembers them between sessions (Options.live_files): not the other operators'
    files, which every tool shares, nor the sample files, which are not the planner's."""
    from rstools.samplefill import is_sample
    return {k: text for k, text in boxes.items() if k in boxes_of(mode) and k != others_box(mode) and text.strip()
            and not any(is_sample(p) for p in _split(text))}


def files_back(mode: str, kept: Dict[str, str]) -> Dict[str, str]:
    """The remembered files the task's boxes take (kept from another task, or damaged by hand: left out)."""
    return {k: v for k, v in kept.items() if k in boxes_of(mode) and k != others_box(mode) and fits(mode, k, v)}


def not_found_text(paths: Sequence[str]) -> str:
    """The status line at start when remembered files have gone since ('' when none has)."""
    if not paths:
        return ""
    return f"Not found since last time: {named(paths)}. Choose {'it' if len(paths) == 1 else 'them'} again."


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


DAYS_LATER = "Days can be picked once both CWNs are chosen."
DAYS_READING = "Reading which days the CWNs cover..."


def days_note(known: Optional[Set[int]]) -> str:
    """The note under the days: which days the CWNs cover, or (None: they could not be read before the run) when
    they can be picked."""
    if not known:
        return "The days are read once both CWNs are chosen."
    from cwn_compare.days import label
    return f"The CWNs cover {label(known)}. Untick days to show only trains running on the ticked days."


# ------------------------------------------------------------------------------------------------------ the run
def run_options(mode: str, opts: Dict[str, bool], loose: bool, seats: Optional[dict],
                pack: Optional[dict], running: Optional[dict] = None, next_day: str = "attune",
                split: Optional[dict] = None, maint: bool = False,
                changes: Optional[dict] = None) -> Dict[str, Any]:
    """adapters.compute's options for a task: the tab's ticks (only those the task shows), Stock Tools' 'Ignore
    spacing', 'Next-day workings from', 'Show MAINT units' (`maint`) and date splits report choices (`split`:
    show_staggers, operators), the
    Stats Pack tab's capacity and pack choices for the Stats Pack tasks, and the running check's query
    (running_query); `changes`: Timing Tools' change summary choices (its cs_ keys: what the summary shows)."""
    extra: Dict[str, Any] = dict(passenger_only=mode in PASSENGER_MODES and opts["passenger_only"],
                                 header=opts["check_header"] or mode not in CHECK_MODES,
                                 timing=opts["check_timing"] or mode not in CHECK_MODES, loose=loose)
    if mode == "capacity":
        extra["seats"] = seats or {}
    if mode in STATS_MODES and pack is not None:
        extra["pack"] = pack
    if mode in QUERY_MODES:
        extra["running"] = dict(running or {})
    if mode == "berth_next":
        extra["next_day"] = next_day if next_day in ("attune", "berths") else "attune"
    if mode == "berth_round":
        extra["maint"] = bool(maint)
    if mode == "date_check":
        got = split or {}
        extra["split"] = {"show_staggers": bool(got.get("show_staggers")),
                          "operators": [str(o) for o in got.get("operators") or []]}
    if mode == "changesum":            # (Timing Tools' Show and Service groups; its layout and order are the page's)
        got = changes or {}
        extra["changes"] = {k: got.get(k) for k in ("cs_pax", "cs_major", "cs_groups")}
    if mode == "sp_merges":            # (Stock Tools' merge check choices: its day groups, the operators shared)
        got = split or {}
        extra["pack"] = {"merge_days": got.get("merge_days") or "neighbours",
                         "operators": [str(o) for o in got.get("operators") or []]}
    return extra


# no files: Timing Tools' own choices and the HSP key
QUERY_MODES = ("running", "delays", "changecheck", "crowding", "robustness", "places")


def running_query(state: Dict[str, Any], key: str, mode: str = "running") -> Tuple[Optional[Dict[str, Any]], str]:
    """(the running check's or the delay check's query, '') from Timing Tools' choices (its state) and the HSP key,
    else (None, what to fix): the same checks and words as Timing Tools' own run (rstools.timetable.choices)."""
    from rstools.timetable import choices as timing
    if mode == "crowding":
        problem = timing.check_crowding(state, bool(key))
        return (None, problem) if problem else ({"query": timing.crowding_query(state), "key": key}, "")
    if mode == "places":
        problem = timing.check_places(state, bool(key))
        return (None, problem) if problem else ({"query": timing.places_query(state), "key": key}, "")
    if mode == "robustness":
        problem = timing.check_robust(state, bool(key))
        return (None, problem) if problem else ({"query": timing.robust_query(state), "key": key}, "")
    if mode == "changecheck":
        problem = timing.check_check(state, bool(key))
        if problem:
            return None, problem
        files = timing.check_inputs(state)
        return {"summary": files["summary"][0], "old": files["old"], "new": files["new"],
                "periods": timing.check_periods(state), "source": state.get("cc_source") or "both", "key": key,
                "loadings": (files["old_load"], files["new_load"])}, ""
    if mode == "delays":
        problem = timing.check_delays(state, bool(key))
        return (None, problem) if problem else ({"query": timing.delays_query(state), "key": key}, "")
    problem = timing.check_running(state, bool(key))
    if problem:
        return None, problem
    return dict(timing.running_inputs(state), key=key), ""


COMPARED, REFRESHED, RERUN = "compared", "refreshed", "rerun"     # why a run was made (loaded_text)


def loaded_text(kind: str, stamp: str, took: float, items: int, fresh: int, diffs: int, notes: int,
                restored: int, gone: int = 0, word: str = "item", checked: bool = False) -> str:
    """The status after a run: a first comparison (COMPARED), a refresh after a compared file was saved (REFRESHED:
    what changed, and how many items are no longer listed) or the same files compared again with new days or
    options (RERUN: nothing is marked as updated, as no file changed). `word`: what the list holds (train or item);
    a count of 0 differences is said in words. `checked`: a check, which finds things to look at, not differences."""
    found, none = ("to look at", "nothing to look at") if checked else ("with differences", "no differences")
    note = f" {plural(notes, 'note')} (above the list)." if notes else ""
    if kind == REFRESHED:
        moved = [x for x in (f"{plural(fresh, word)} changed" if fresh else "",
                             f"{plural(gone, word)} no longer listed" if gone else "") if x]
        what = " and ".join(moved) if moved else "nothing changed"
        return (f"Refreshed {stamp} ({took:.1f} s): {what} since the last refresh; "
                + (f"{diffs:,} {found} in all." if diffs else f"{none} in all.") + note)
    head = "Compared again with the new choices" if kind == RERUN else "Compared"
    return (f"{head} {stamp} ({took:.1f} s): {plural(items, word)}, "
            + (f"{diffs:,} {found}." if diffs else f"{none}.") + note
            + (f" {restored:,} confirmed earlier (restored)." if restored and kind != RERUN else ""))


def finish_summary(mode: str, items: int, diffs: int) -> str:
    """The finish notification's words: how many were listed and how many differ, a count of 0 left out
    (naming.nonzero)."""
    from rstools.naming import nonzero
    one = items_word(mode)[:-1]
    return nonzero([(items, lambda n: one if n == 1 else items_word(mode)),
                    (diffs, "with differences" if layout(mode).paired else "to look at")],
                   none=f"No {items_word(mode)} to list") + "."


def to_look_at(mode: str, result) -> List[str]:
    """What needs looking at after a first run: that nothing was listed first, then the notes over the list (days a
    file does not cover, files that hold no trains)."""
    notes = [w for w in result.warnings if w and w.strip()]
    return ([] if result.items else ["Nothing was found to list. Check these are the right files."]) + (
        [f"{plural(len(notes), 'note')} above the list to read."] if notes else [])


def refresh_failed_text(stamp: str, message: str) -> str:
    first = (message.splitlines() or ["Failed"])[0].strip() or "Failed"
    if first[-1] not in ".?!":
        first += "."
    return f"Refresh failed at {stamp}: {first} It is tried again when a file is saved."


NO_DAYS = "Tick at least one day to show its trains."


def warnings_text(warnings: Sequence[str], most: int = 3) -> Tuple[str, str]:
    """(the notes shown over the list, all of them for its tooltip) for a comparison's notes (its warnings, e.g. days
    an XML does not cover): at most `most` lines, then how many more; ('', '') when there are none."""
    lines = [w.strip() for w in warnings if w and w.strip()]
    if not lines:
        return "", ""
    shown = lines if len(lines) <= most else lines[:most - 1] + [f"And {plural(len(lines) - most + 1, 'more note')}"
                                                                 " (point at this note to read them all)."]
    return "\n".join(shown), "\n".join(lines)


def differences(items: Iterable) -> int:
    return sum(1 for it in items if it.state in DIFF_STATES)


def column_texts(result) -> List[List[str]]:
    """For each detail column, the texts it is made wide enough for (listing.typical_texts over a spread of the
    items); the window measures them in its own font."""
    from .listing import typical_texts
    cols = list(result.columns)
    seen: List[List[str]] = [[] for _c in cols]
    step = max(1, len(result.items) // 400)            # a spread of up to ~400 items is enough to size by
    for it in result.items[::step]:
        for row in it.rows:
            cap = 24 if row.state == "muted" else 200    # long details may be cut short rather than widen every column
            for i, cell in enumerate(row.cells[:len(cols)]):
                seen[i].append(str(cell)[:cap])
    return [typical_texts(c, s, last=i == len(cols) - 1) for i, (c, s) in enumerate(zip(cols, seen))]


# ------------------------------------------------------------------------------------------------------ details
def shown_rows(item, changed_only: bool) -> List[Any]:
    return [r for r in item.rows if not changed_only or r.state not in (SAME, "muted")]


def details_rows(item) -> List[Any]:
    return [r for r in item.rows if r.group == "details"]


def details_heading(details: Sequence[Any], is_open: bool, columns: int, title: str) -> List[str]:
    """The train details' heading row (train prints): its title, how many there are and how many differ."""
    differ = sum(1 for r in details if r.state not in (SAME, "muted"))
    info = (plural(len(details), "item") + (f", {differ} {'differs' if differ == 1 else 'differ'}" if differ else "")
            + ("" if is_open else "   (click to show)"))
    cells = [title] + [""] * max(columns - 1, 0)
    if len(cells) > 2:
        cells[2] = info                                # in a wide column: nothing is clipped by the next one
    else:
        cells[0] = title + f" ({len(details)})"
    return marked(cells, len(cells), CHANGED if differ else SAME)


DETAILS_TITLES = ("Train header details", "Train Header Details", "Header Details", "Header")   # (the first is shown)


def item_notes(item) -> List[str]:
    """The notes box for a train: what the list and heading do not already say."""
    notes = [n for n in (item.notes or []) if n.strip() != item.status.strip()]
    return notes or (["No differences."] if item.state == SAME else [])


def row_notes(columns: Sequence[str], cells: Sequence[Any], notes: Sequence[str]) -> List[str]:
    shown = [f"{c}: {v}" for c, v in zip(columns, cells) if str(v).strip()]
    return ["Selected row: " + "   |   ".join(shown), ""] + list(notes)


DETAILS_NOTE = "Train header details: click the heading (or press Enter) to show or hide them."
SAME_ROWS = "(every row is the same on both sides)"


def confirm_text(confirmed: bool) -> str:
    return "Take off the confirmed mark (Space)" if confirmed else "Confirm (Space)"


def before_run_why(mode: str) -> str:
    """Why the result's buttons (Confirm, Export, Previous, Next) are greyed before a run."""
    return f"Run the {'check' if mode in UNPAIRED_MODES else 'comparison'} first (F5)."


def empty_text(mode: str, ran: bool, total: int, filter_name: str, find: str) -> str:
    """What the empty list says: before a run, what to do; after one, why nothing is listed (nothing found, no
    differences, nothing under the filter chosen or nothing matching the search) and how to see more."""
    word, one = items_word(mode), items_word(mode)[:-1]
    if not ran:
        return ("Choose the stations, times and dates on Timing Tools, then press F5." if not FILES[mode]
                else "Choose the files above and press F5.")
    if not total:
        return (f"The check found no {word} to list." if mode in UNPAIRED_MODES
                else f"The comparison found no {word} to list.")
    if find.strip():
        return f"No {word} match '{find.strip()}'. Clear the search to list them again."
    if filter_name == "Differences only":
        return f"No differences found. Choose All under Show to list every {one}."
    return f"No {word} under '{filter_name}'. Choose All under Show to list every {one}."


def detail_hint(mode: str, ran: bool, listed: int) -> str:
    """What the empty details pane says (nothing when the list already says why it is empty)."""
    one = items_word(mode)[:-1]
    if not ran:
        return f"The {one} selected in the list is shown here, side by side, with its differences coloured."
    return f"Select a {one} in the list to see its differences." if listed else ""


def files_title(mode: str) -> str:
    """The first card's title: the task's files, or its choices for a task that takes none (the running check)."""
    return "Files" if FILES[mode] else "Choices"


def find_hint(mode: str) -> str:
    return f"Find {items_word(mode)} (Ctrl+F)"


def uses_note(mode: str, loose: bool, next_day: str = "attune", split: Optional[dict] = None,
              changes: Optional[dict] = None) -> Tuple[str, str]:
    """(the note saying which other page's choices a task follows, that page's key) or ('', '') (flow 8: Side by side
    used them without saying so). `loose`: Stock Tools' spacing tick; `next_day`: its Next-day workings from;
    `split`: its date splits report choices; `changes`: Timing Tools' change summary choices."""
    if mode in ("cwn", "cwn_round"):
        how = "ignored" if loose else "shown"
        return (f"Follows Stock Tools' spacing and punctuation tick: differences only in spacing or punctuation are "
                f"{how}.", "stock")
    if mode == "running":
        return ("Uses Timing Tools' stations, departure times, dates, days and operators for Check running against "
                "the plan, and the HSP key in Settings > Accounts and keys.", "timing")
    if mode == "delays":
        return ("Uses Timing Tools' XML, trains, dates, days, source and options for Check delays for chosen "
                "services, and the HSP key in Settings > Accounts and keys.", "timing")
    if mode == "crowding":
        return ("Uses Timing Tools' XML, loading files, days, running source and dates for Check crowding and "
                "performance, and the HSP key in Settings > Accounts and keys.", "timing")
    if mode == "places":
        return ("Uses Stock Tools' timetable, locations, dates, days, what to show, operators and comparison for "
                "List the trains at chosen locations.", "stock")
    if mode == "robustness":
        return ("Uses Timing Tools' timetables, check, days, running source and dates for Check how robust the plan "
                "is, and the HSP key in Settings > Accounts and keys.", "timing")
    if mode == "changecheck":
        return ("Uses Timing Tools' change summary, timetables, dates, days and source for Check whether timetable "
                "changes worked, and the HSP key in Settings > Accounts and keys.", "timing")
    if mode == "berth_next":
        how = ("worked out from the berths" if next_day == "berths"
               else "from Attune's notes, checked against the berths")
        return (f"Follows Stock Tools' Next-day workings from: next-day workings {how}. The whole timetable is "
                "listed (no date splits).", "stock")
    if mode == "sp_merges":
        got = split or {}
        ops = list(got.get("operators") or [])
        return ("Follows Stock Tools' merge check choices: "
                + ("any weekdays put together" if got.get("merge_days") == "any" else "neighbouring days only")
                + (f"; {', '.join(ops)} only." if ops else "; every operator."), "stock")
    if mode == "date_check":
        got = split or {}
        ops = list(got.get("operators") or [])
        return ("Follows Stock Tools' date splits choices: staggered changes "
                + ("shown as parts of their own" if got.get("show_staggers") else "shown in the part they belong to")
                + (f"; {', '.join(ops)} only." if ops else "; every operator."), "stock")
    if mode == "changesum":
        from rstools.timetable.choices import cs_view
        view = cs_view(changes or {})
        parts = ((["passenger trains only"] if view.passenger_only else [])
                 + (["major changes only"] if view.major_only else [])
                 + ([f"service groups {', '.join(view.service_groups)} only"] if view.service_groups else []))
        return ("Follows Timing Tools' change summary choices: " + ("; ".join(parts) if parts else "every change")
                + ".", "timing")
    if mode == "capacity":
        return ("Uses the Stats Pack page's days, operators, fleets and capacity choices (seating and loadings), so "
                "the list matches its report.", "stats")
    if mode in STATS_MODES:
        return ("Uses the Stats Pack page's days, operators, fleets and unit reports, so the list matches its "
                "report.", "stats")
    return "", ""


def problem_box(mode: str, boxes: Dict[str, str]) -> str:
    """The box a run's problem (files_for_run) is about, to put the cursor in ('' when it is not one box's)."""
    for key, _label, exts, many in FILES[mode]:
        paths = _split(boxes.get(key, ""))
        if not paths and (mode, key) in OPTIONAL:
            continue
        if not paths or (not many and len(paths) > 1):
            return key
        if any(not os.path.isfile(p) or not p.lower().endswith(exts) for p in paths):
            return key
    if not FILES[mode]:
        return ""
    return FILES[mode][0][0] if not any(_split(boxes.get(k, "")) for k in boxes_of(mode)) else ""


def recent_type(mode: str, key: str) -> Optional[str]:
    """The shared file type a box offers recent files of (rstools.recent_types), where its kind does not say it:
    a CWN box, a TRENT print box; None leaves it to the box's extensions."""
    if mode in ("cwn", "cwn_round"):
        return "cwn"
    if trent_box(mode, key):
        return "trent"
    return None


def count_text(shown: int, total: int, listed: int) -> str:
    """How many items the list shows: those the filter and search let through, of every item; when more pass than
    the list holds, only the first `listed` are listed."""
    if shown > listed:
        return (f"First {listed:,} listed of {shown:,} found" + (f" ({total:,} in all)" if shown != total else "")
                + ". Search to narrow the list.")
    return f"{shown:,} shown of {total:,}"


# ------------------------------------------------------------------------------------------------------ words
TRAIN_MODES = ("cwn", "cwn_round", "timetables", "print_tt", "prints", "lists", "running", "delays")   # trains


def items_word(mode: str) -> str:
    """What a task's list holds, in the plural: trains for the train comparisons, else items."""
    return "trains" if mode in TRAIN_MODES else "items"


# the tasks whose items are trains with a planned route in an Attune XML: the train comparisons, a train against the
# rules or a possession. The running check's trains are HSP's (no headcode, no XML), so it has none.
ROUTE_MODES = tuple(m for m in TRAIN_MODES if m not in ("running", "delays")) + ("tprcheck", "s4check")


def route_shown(mode: str) -> bool:
    """The Train route tick (and its pane) is offered: hidden for a task whose items are not trains (berths, rows of
    a report, possessions, documents, associations)."""
    return mode in ROUTE_MODES


def run_text(mode: str, task: str) -> str:
    """The run button's words: those of the tool page whose task makes the same comparison as a report (Stock
    Tools, Stats Pack, Timing Tools: rstools.sidebyside.crosslinks), else said from the task's own words
    (specs.run_label)."""
    from .crosslinks import for_live, run_words
    from .specs import run_label
    link = for_live(mode)
    return (run_words(link) if link is not None else "") or run_label(task)


def tick_texts(mode: str) -> Tuple[str, str]:
    """The paired tasks' two ticks, in the task's own word for what is listed."""
    word = items_word(mode)
    return (f"Leave out {word} only in the first file (the original or reference)",
            f"Check for differences (untick to pair {word} for checking by eye)")


def same_file_problem(files: Dict[str, List[str]]) -> str:
    """'' unless one file is chosen in two boxes (a file compared with itself shows nothing)."""
    from rstools.fsutil import same_file
    seen: List[Tuple[str, str]] = []
    for key, paths in files.items():
        for p in paths:
            if any(k != key and same_file(p, q) for k, q in seen):
                return "The same file is chosen in two boxes. Choose two different files."
            seen.append((key, p))
    return ""
