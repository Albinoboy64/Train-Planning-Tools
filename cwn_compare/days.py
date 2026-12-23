"""Days of the week in a CWN: which days a CWN covers, which days each train runs, and a CWN cut down
to the trains running on chosen days.

A train's DAYS cell says when it runs: blank = every day the CWN covers, 'MO' / 'FO' / 'ThFO' = only
those days, 'MX' / 'FSX' = the CWN's days except those. The days a CWN covers come from its own
wording ('Mondays to Fridays', 'Saturdays', 'Sundays' on the cover or above the headings, or in the
file name) together with every DAYS code used in it.
"""
from __future__ import annotations

import dataclasses
import os
import re
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from rstools.days import DAY_CODES, DAY_LABELS
from rstools.days import days_of_tokens, split_code

from .loader import LoadError
from .model import CWNModel, SheetModel

WEEKDAYS = frozenset(range(5))
ALL = frozenset(range(7))
_HINTS = (
    (re.compile(r"\b(daily|every\s*day|7\s*day|seven\s*day|mon(day)?s?\s*(to|-|–)\s*sun(day)?s?)\b", re.I), ALL),
    (re.compile(r"\b(mon(day)?s?\s*(to|-|–)\s*sat(urday)?s?|mtwthfs|m-sa)\b", re.I), frozenset(range(6))),
    (re.compile(r"\b(mon(day)?s?\s*(to|-|–)\s*fri(day)?s?|weekdays?|m-f)\b", re.I), WEEKDAYS),
    (re.compile(r"\b(saturdays?|sats?)\b", re.I), frozenset({5})),
    (re.compile(r"\b(sundays?|suns?)\b", re.I), frozenset({6})),
)
# short codes are only trusted in the file name ('SU' in a sheet may be the Selhurst depot code)
_NAME_CODES = {"SX": WEEKDAYS, "MF": WEEKDAYS, "SO": frozenset({5}), "SAT": frozenset({5}), "SUO": frozenset({6}),
               "SU": frozenset({6}), "SUN": frozenset({6})}


def code_days(code: str, base: Iterable[int]) -> Optional[Set[int]]:
    """Days one DAYS cell runs ('FSX', 'MO FO', '' ...) within the CWN's days `base`; None if the cell
    is not a day code (it is then treated as every day of the CWN)."""
    base = set(base)
    parts = [p for p in re.split(r"[\s,/&+;]+", code or "") if p]
    if not parts:
        return set(base)
    out: Set[int] = set()
    for part in parts:
        parsed = split_code(part)
        if parsed is None:
            return None
        tokens, suffix = parsed
        listed = days_of_tokens(tokens)
        out |= (base - listed) if suffix == "X" else listed     # 'X' within the CWN's own days
    return out


def _codes(model: CWNModel) -> List[str]:
    return [b.days for sh in model.sheets.values() for b in sh.blocks if b.days]


# platform workings have one tab per day ('MO', 'TO', ..., 'SO', 'SuO') and no DAYS column
SHEET_DAYS = {"MO": 0, "TO": 1, "WO": 2, "THO": 3, "FO": 4, "SO": 5, "SUO": 6}


def tab_day(key: str) -> Optional[int]:
    """The day of a platform workings tab from its name: 'MO', 'SuO', or the code followed by a date or
    other words ('MO 14-12-26', 'SuO_13.12.26'); else None."""
    first = re.split(r"[\s_\-.#(]+", (key or "").strip().upper(), maxsplit=1)[0]
    return SHEET_DAYS.get(first)


def sheet_day(sm: SheetModel) -> Optional[int]:
    """The day of a platform workings tab, else None."""
    return tab_day(sm.key) if "cars" in sm.cols else None


# a key to the day codes on the cover ('SO – Saturdays only', 'SX = Saturdays excepted') says nothing about the days
# the CWN is for; one code explained on its own is the CWN's name (_own_name)
_LEGEND = re.compile(r"\b([A-Za-z]{2,7})\s*[-–:=]\s*(?:(?:mon|tues|wednes|thurs|fri|satur|sun)days?[\s,&]*(?:and\s+)?)+"
                     r"(?:only|excepted|except|excluded)\b", re.I)


def _not_a_legend(m: re.Match) -> str:
    return " " if split_code(m.group(1)) else m.group(0)


def _own_name(hint: str) -> Optional[Set[int]]:
    """The days of the one day code the wording explains ('SO – Saturdays only' on a Saturday CWN's cover: its own
    name, where a key explains several codes), an 'X' code within Monday to Friday as in a DAYS cell; None when it
    explains none or more than one."""
    codes = {m.group(1).casefold(): m.group(1) for m in _LEGEND.finditer(hint) if split_code(m.group(1))}
    if len(codes) != 1:
        return None
    return code_days(next(iter(codes.values())), WEEKDAYS)


def coverage(model: CWNModel, path: str = "") -> Tuple[Set[int], bool]:
    """(days the CWN covers, whether that had to be assumed). Assumed means neither the wording nor
    the DAYS codes say which days it is for; every day is then offered."""
    tab_days = {d for d in map(sheet_day, model.sheets.values()) if d is not None}
    if tab_days:
        return tab_days, False
    found: Set[int] = set()
    name = os.path.splitext(os.path.basename(path or ""))[0]
    text = " ".join([_LEGEND.sub(_not_a_legend, model.day_hint), name.replace("_", " ")])
    for pattern, days in _HINTS:
        if pattern.search(text):
            found |= days
    name_codes = [_NAME_CODES[t] for t in re.split(r"[\s_\-.()]+", name.upper()) if t in _NAME_CODES]
    for days in name_codes:
        found |= days
    has_blank = any(not b.days for sh in model.sheets.values() for b in sh.blocks)
    codes = _codes(model)
    for code in codes:
        for part in re.split(r"[\s,/&+;]+", code):
            parsed = split_code(part) if part else None
            if parsed is None:
                continue
            tokens, suffix = parsed
            listed = days_of_tokens(tokens)
            found |= (WEEKDAYS - listed) if suffix == "X" else listed   # 'MX' in a CWN: Tuesday to Friday
    hinted = any(p.search(text) for p, _d in _HINTS) or bool(name_codes)
    if not hinted:
        # one code explained and no other wording: the CWN's own name ('SO – Saturdays only'), unless its trains
        # run on other days (then it is a key after all)
        own = _own_name(model.day_hint)
        if own and found <= own:
            found, hinted = set(own), True
    if not found:
        return set(ALL), True
    if has_blank and not hinted and found & WEEKDAYS:
        # trains with no DAYS code run every day of the CWN; with weekday codes (MO, FO, MX...) and no
        # wording to say otherwise, that is Monday to Friday
        return found | WEEKDAYS, True
    return found, not hinted and has_blank


def block_days(days_text: str, base: Set[int]) -> Set[int]:
    got = code_days(days_text, base)
    return set(base) if got is None else got


def filter_model(model: CWNModel, chosen: Iterable[int], base: Optional[Set[int]] = None) -> CWNModel:
    """The CWN with only the trains (blocks) that run on at least one of the `chosen` days."""
    chosen = set(chosen)
    base = set(base) if base is not None else coverage(model)[0]
    sheets = {}
    for key, sh in model.sheets.items():
        d = sheet_day(sh)
        if d is not None and d not in chosen:                # platform workings: a tab is a day
            continue
        kept = [dataclasses.replace(b, order=i)            # copies: the original model is left as it was
                for i, b in enumerate(b for b in sh.blocks if block_days(b.days, base) & chosen)]
        sheets[key] = SheetModel(sh.key, sh.title, sh.header_row, sh.cols, sh.max_col, kept, sh.footer)
    return CWNModel(sheets, model.other_sheets, list(model.warnings), model.day_hint)


def label(days: Iterable[int]) -> str:
    days = sorted(set(days))
    if set(days) == WEEKDAYS:
        return "Mon-Fri"
    if set(days) == set(ALL):
        return "every day"
    return ", ".join(DAY_LABELS[d] for d in days)


def parse_day_list(text: str) -> Set[int]:
    """'MO,TO,FO' / 'Mon Tue' / 'weekdays' -> {0, 1, 4} (for the command line)."""
    out: Set[int] = set()
    for part in re.split(r"[\s,;]+", text.strip()):
        if not part:
            continue
        low = part.lower()
        if low in ("weekdays", "mf", "mon-fri"):
            out |= WEEKDAYS
            continue
        hit = next((i for i, (c, lab) in enumerate(zip(DAY_CODES, DAY_LABELS))
                    if low in (c.lower(), lab.lower(), c.lower().rstrip("o"))), None)
        if hit is None:
            raise ValueError(f"Unknown day '{part}' (use MO, TO, WO, ThO, FO, SO, SuO)")
        out.add(hit)
    return out


def read_days(path: str) -> Tuple[List[int], bool]:
    """(days a CWN file covers, assumed?) - for the day picker; run in a helper process."""
    from .engine import load_model
    from .meta import is_comparison_output, read_meta_file
    from .model import model_from_dict
    model = None
    if is_comparison_output(path):
        try:                                   # the trains it was made from, kept in the output
            model = model_from_dict((read_meta_file(path) or {})["baseline"])
        except Exception as exc:               # damaged or older: read the workbook itself instead
            from rstools import errorlog
            errorlog.note_once("Reading the days a comparison output covers (read as a CWN instead)", exc)
    if model is None:
        model = load_model(path)
    days, assumed = coverage(model, path)
    return sorted(days), assumed


LARGE_CWN = 3 * 1024 * 1024         # a CWN this big is read in a helper process (smaller: quicker to read here)


def _note_failure():
    """Keep the reason a helper process could not be used in the error log (the file is then read here)."""
    from rstools import errorlog
    errorlog.write("Reading a CWN's days in a helper process failed; read in the app instead.\n"
                   + errorlog.format_exc())


def _read_here(path: str, mtime: float) -> Optional[tuple]:
    try:
        days, assumed = read_days(path)
    except Exception as exc:                   # the picker shows the file as unreadable
        from .loader import LoadError
        if not isinstance(exc, LoadError):    # (a file that is not a CWN is expected: said in the note, not logged)
            from rstools import errorlog
            errorlog.note_once("Reading the days a CWN covers", exc)
        return None
    return (mtime, days, assumed)


def read_days_cached(paths: Sequence[str], cache: Dict[str, tuple]) -> Dict[str, Optional[tuple]]:
    """The days each CWN covers: {path: (modified time, days, assumed?)}, or None for a file that cannot be read.
    `cache` holds earlier results (a file is read again only when it has changed). Small files are read here; all
    the large ones go to ONE pool of helper processes (started once, not once per file; at most one per CPU core
    less one), with every file sent before any result is waited for. If the helper process cannot be used, or a
    file's job fails, that file is read here instead."""
    found: Dict[str, Optional[tuple]] = {}
    large: List[Tuple[str, float]] = []
    for path in paths:
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            found[path] = None
            continue
        hit = cache.get(path)
        if hit and hit[0] == mtime:
            found[path] = hit
            continue
        try:
            big = os.path.getsize(path) >= LARGE_CWN
        except OSError:
            big = False
        if big:
            large.append((path, mtime))
        else:
            found[path] = _read_here(path, mtime)
    if large:
        try:
            from concurrent.futures import ProcessPoolExecutor
            from multiprocessing import get_context
            from rstools.isolate import end_with_app
            from rstools import cores, pools
            workers = cores.helpers(len(large))
            with pools.stoppable(ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn"),
                                                     initializer=end_with_app)) as pool:
                jobs = [(path, mtime, pool.submit(read_days, path)) for path, mtime in large]
                for path, mtime, job in jobs:
                    try:
                        days, assumed = job.result()
                        found[path] = (mtime, days, assumed)
                    except (LoadError, OSError):
                        pass                                    # an unreadable file: read below, which says why
                    except Exception:
                        _note_failure()                         # read below, here
        except Exception:
            _note_failure()                                     # no helper process: read them here
        for path, mtime in large:
            if path not in found:
                found[path] = _read_here(path, mtime)
    return {path: found[path] for path in paths}


def days_of_files(paths) -> set:
    """Every day the CWNs cover (for Side by side's day tick boxes). The CWNs are taken from the app's store of
    files read (they were just read for the comparison). A file that cannot be read adds no days (and is logged)."""
    from rstools import errorlog
    from rstools.sidebyside.adapters import model_of
    from rstools.timetable.engine import read_jobs
    days: set = set()
    for path in paths:
        try:
            (model,) = read_jobs([(model_of, path)])
            days |= set(coverage(model, path)[0])
        except Exception:
            errorlog.write(f"The days of a CWN could not be read for the day tickboxes:\n{errorlog.format_exc()}")
    return days
