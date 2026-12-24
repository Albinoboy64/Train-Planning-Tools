"""Location notes on berthing charts, edited in the app for each timetable.

The built-in layout carries each berth's notes (e.g. 'Max 12 CET', 'Attachments are not permitted'). In the
app (Settings > Berthing notes) a berth's notes can be changed, added or removed for a timetable - the
current one and the next five (May 26, Dec 26, ...) - and every chart made for that timetable shows them. A
berth with no entry for the timetable keeps the layout's own notes.

Saved in berth_notes.json in the settings folder (rstools.branding.settings_dir):

    {"DEC26": {"Brighton|Sdg 3": {"label_note": "CET", "notes": ["Max 12 CET", "..."], "removed": false}}}

`label_note` is shown beside the berth's name, each line of `notes` on a row under it (a long one across the
day columns, in the berth's box). A note with two parts for columns A and B is written 'A | B'.
"""
from __future__ import annotations

import datetime
import os
from typing import Dict, List, Optional, Sequence, Tuple

from .auto import _TIPLOC
from .layout import Block, GridSheet, Layout, split_line
from .mapping import one_name

FILE_NAME = "berth_notes.json"
SPLIT = " | "                                   # a note row with text in both columns A and B


def path() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), FILE_NAME)


def _clean(text: str) -> str:
    """Text safe to keep and write to a chart: no control characters, at most the note length allowed."""
    from rstools import limits
    from rstools.fsutil import clean_cell
    text = str(clean_cell(str(text or ""))).replace("\t", " ").strip()
    return text[:int(limits.get("BERTH_NOTE_CHARS"))]


def key(sheet: str, label: str, operator: str = "SNGX") -> str:
    """'Brighton|Sdg 3': a berth, as notes are saved ('TLGN:Bedford|Plat 1' for another operator's location set,
    so the same sheet name never mixes two operators' notes)."""
    prefix = "" if operator.upper() == "SNGX" else f"{operator.upper()}:"
    return f"{prefix}{' '.join(sheet.split())}|{' '.join(label.split())}"


def _norm(k: str) -> str:
    return one_name(" ".join(k.split()).casefold())


def saved_key(saved: Dict[str, dict], k: str) -> str:
    """The key a berth's notes are saved under: `k`, or another spelling of it already there ('Bognor|Plat1' for
    'Bognor|Plat 1')."""
    return k if k in saved else next((x for x in saved if _norm(x) == _norm(k)), k)


# --------------------------------------------------------------------------- timetables
def timetable_label(tt: str) -> str:
    """'DEC26' -> 'Dec 26'."""
    return f"{tt[:3].title()} {tt[3:]}" if len(tt) == 5 else tt


def upcoming_timetables(today: Optional[datetime.date] = None, n: int = 6) -> List[str]:
    """The timetable running on `today` and the ones after it: ['MAY26', 'DEC26', 'MAY27', ...] (n of them)."""
    from rstools.rules import timetable_of
    tt = timetable_of(today or datetime.date.today())
    out = [tt]
    while len(out) < n:
        season, year = out[-1][:3], int(out[-1][3:])
        out.append(f"DEC{year:02d}" if season == "MAY" else f"MAY{(year + 1) % 100:02d}")
    return out


def timetable_of_name(text: str) -> str:
    """'May 2027' / 'December 2026' / 'Dec 26' (a blank chart's timetable) -> 'MAY27' / 'DEC26' ('' otherwise)."""
    import re
    m = re.fullmatch(r"\s*(may|dec(?:ember)?)\s+(?:20)?(\d\d)\s*", text or "", re.I)
    return f"{m.group(1)[:3].upper()}{m.group(2)}" if m else ""


def timetable_of_start(start: str) -> str:
    """'2026-12-13' (an XML's start date) -> 'DEC26' ('' if it is not a date)."""
    from rstools.rules import parse_date, timetable_of
    day = parse_date(start)
    return timetable_of(day) if day else ""


# --------------------------------------------------------------------------- saved notes
def load(file: str = "") -> Dict[str, Dict[str, dict]]:
    """Every timetable's saved notes ({} when there are none or the file cannot be read)."""
    from rstools import limits
    from rstools.fsutil import loads_json
    try:
        file = file or path()
        if os.path.getsize(file) > limits.get("BERTH_NOTES_MAX_BYTES"):
            return {}
        with open(file, encoding="utf-8") as fh:
            data = loads_json(fh.read())
    except (OSError, ValueError):
        return {}
    out: Dict[str, Dict[str, dict]] = {}
    if not isinstance(data, dict):
        return out
    for tt, berths in data.items():
        if not isinstance(tt, str) or not isinstance(berths, dict):
            continue
        for k, v in berths.items():
            if isinstance(k, str) and isinstance(v, dict):
                out.setdefault(tt, {})[k] = entry(v.get("label_note", ""), v.get("notes") or [],
                                                  bool(v.get("removed")))
    return out


def save(data: Dict[str, Dict[str, dict]], file: str = "") -> bool:
    """Save every timetable's notes (atomically); False if the settings folder cannot be written."""
    from rstools.fsutil import write_json
    return write_json(file or path(), {tt: dict(sorted(b.items())) for tt, b in sorted(data.items()) if b})


def too_long(notes: Sequence[str]) -> str:
    """What to say of a note longer than is kept ('' when none is): it is not cut short unsaid."""
    from rstools import limits
    most = int(limits.get("BERTH_NOTE_CHARS"))
    over = next((n for n in notes if len(n.strip()) > most), "")
    return (f"A note has {len(over.strip()):,} letters, more than the {most:,} a chart takes. Shorten it, or put part "
            f"of it on a line of its own:\n\n{over.strip()[:60]}...") if over else ""


def entry(label_note: str = "", notes=(), removed: bool = False) -> dict:
    lines = [_clean(n) for n in (notes if isinstance(notes, (list, tuple)) else []) if isinstance(n, str)]
    return {"label_note": _clean(label_note), "notes": [n for n in lines if n], "removed": bool(removed)}


def entry_of(blk: Block) -> dict:
    """A berth's notes in the layout, as an entry (what the app shows before anything is changed)."""
    label_note = blk.notes[0][1] if 0 in blk.notes else ""
    lines = []
    for off in sorted(o for o in blk.notes if o):
        a, b = blk.notes[off]
        if a or b:
            lines.append(f"{a}{SPLIT}{b}" if a and b else a or b)
    lines += [t for _k, t in sorted(blk.data_notes.items()) if t]
    return entry(label_note, lines)


def berths(layout: Layout, operator: str = "SNGX") -> List[Tuple[str, GridSheet, Block]]:
    """(key, sheet, berth) of every berth in the layout, in chart order (a date split's own tab: its location's)."""
    return [(key(sh.base or sh.name, b.label, operator), sh, b) for sh in layout.sheets if isinstance(sh, GridSheet)
            for b in sh.blocks]


SEP = "  \u2013  "                  # 'Brighton  -  Sdg 3' in Settings > Berthing notes' location list


def choices(operator: str) -> Tuple[Dict[str, Tuple[str, Block]], str]:
    """Settings > Berthing notes' locations for a chart type: ({'sheet - berth': (key, block)}, a problem to show)."""
    from . import sets
    op = operator.upper()
    try:
        layout = sets.base_layout(op)
    except Exception as exc:                        # the built-in layout missing (BerthingError)
        return {}, str(exc)
    if op != "SNGX" and not sets.has_set(op):
        return {}, ""
    return {f"{sh.name}{SEP}{b.label}": (k, b) for k, sh, b in berths(layout, op)}, ""


def none_text(operator: str, any_listed: bool) -> str:
    return ("Choose a location from the list." if any_listed else
            f"{operator.upper()} has no location set yet: make it in Berthing locations (Make from XML...), then its "
            "locations are listed here.")


def state_text(e: Optional[dict], changed: int, timetable: str) -> str:
    """The line under the notes: whether the location's notes are the layout's, changed or removed for the
    timetable, and how many locations are changed for it."""
    from rstools.naming import plural
    label = timetable_label(timetable)
    if e is None:
        state = "The built-in layout's notes (not changed for this timetable)."
    elif e.get("removed"):
        state = f"Notes removed for {label}."
    else:
        state = "Changed."
    return f"{state} {plural(changed, 'location')} changed for {label}." if changed else state


def _set(blk: Block, e: dict):
    """Replace a berth's notes with an entry's (its units are left alone)."""
    blk.notes = {}
    blk.data_notes = {}
    if e.get("removed"):
        return
    if e.get("label_note"):
        blk.notes[0] = ("", e["label_note"])
    for i, line in enumerate(e.get("notes") or [], start=1):
        a, _sep, b = line.partition(SPLIT)
        blk.notes[i] = (a.strip(), b.strip())


def apply(layout: Layout, timetable: str, data: Optional[Dict[str, Dict[str, dict]]] = None,
          operator: str = "SNGX") -> int:
    """Put the notes saved for `timetable` on the layout's berths. Returns how many berths were changed."""
    saved = (load() if data is None else data).get(timetable) or {}
    if not saved:
        return 0
    wanted = {_norm(k): e for k, e in saved.items()}
    n = 0
    for k, _sh, blk in berths(layout, operator):
        e = wanted.get(_norm(k))
        if e is not None:
            _set(blk, e)
            n += 1
    return n


def strip(layout: Layout):
    """Every note off the chart (berths, and the note rows above and before them); berths and capacities stay,
    and so do the 'TIPLOC <code>' lines a sheet made from the XML is placed by and the lines saying which dates a
    split tab shows (layout.split_line): they are not notes, and a later round needs them."""
    for sh in layout.sheets:
        if isinstance(sh, GridSheet):
            sh.preface = [(a, b) for a, b in sh.preface if _TIPLOC.match(a) or split_line(a)]
            sh.lead = []
            for blk in sh.blocks:
                blk.notes, blk.data_notes = {}, {}
