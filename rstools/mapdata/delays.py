"""Network Rail's historic delay attribution data (the Rail Data Marketplace's 'Historic Delay Attribution', a CSV
for each railway period, or a zip of them) on the network: each stretch's delay minutes, from its start STANOX to its
end STANOX, coloured from the least to the most.

Network Rail's guide to the file ('Explanation document: Historic attributed delays') gives what each field holds:
the train's operator, service group and train service code, the incident's reason (the Delay Attribution Guide's
code), the event (A and M are delays; C, D, F, O, P and S are cancellations, whose 'deemed' minutes are not delay and
are left out), its start and end STANOX, its time and its minutes (PfPI). The headers are matched by name, whatever
their case or spacing ('PFPI_MINUTES', 'PfPI Minutes'), so a file with its own column order still reads; a file
without the fields needed is refused with their names.

Only totals are kept (by stretch, hour, cause and operator), never the rows: a year's file is about a GB."""
from __future__ import annotations

import csv
import io
import math
import os
import re
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

DELAYS = {"A", "M"}                             # performance event codes that are delays (the rest cancellations)
FIELDS = {                                      # what is read: the header names it may have (letters only, lower)
    "start": ("startstanox", "startstanoxcode"),
    "end": ("endstanox", "endstanoxcode"),
    "minutes": ("pfpiminutes", "pfpimins", "delayminutes"),
    "event": ("eventtype", "performanceeventcode", "perfeventcode"),
    "when": ("eventdatetime", "eventdatetimeaffected"),
    "reason": ("incidentreason", "incidentreasoncode"),
    "operator": ("operatoraffected", "operator", "operatorcode"),
    "group": ("servicegroupcodeaffected", "servicegroupcode"),
    "react": ("reactreason", "reactionaryreasoncode", "reactionaryreason"),
}
NEEDED = ("start", "end", "minutes")
# the Delay Attribution Guide's reason codes, by their first letter (its groups)
CAUSES = {"I": "Network Rail infrastructure", "J": "Network Rail infrastructure", "Q": "Network Rail operations",
          "O": "Network Rail operations", "X": "External (weather, trespass, police...)",
          "V": "External (passengers, vandalism...)", "M": "Train fleet", "N": "Train fleet",
          "T": "Train operator", "F": "Freight operator", "R": "Station operations", "A": "Freight terminal",
          "Y": "Reactionary", "P": "Planned (possessions)"}


class DelayFileError(ValueError):
    """The file is not one of Network Rail's delay files (plain words for the window)."""


@dataclass
class Section:
    minutes: float = 0.0
    delays: int = 0
    hours: List[float] = field(default_factory=lambda: [0.0] * 24)
    causes: Dict[str, float] = field(default_factory=lambda: defaultdict(float))     # cause group -> minutes
    reasons: Dict[str, float] = field(default_factory=lambda: defaultdict(float))    # reason code -> minutes


@dataclass
class Delays:
    sections: Dict[Tuple[str, str, str], Section] = field(default_factory=dict)   # (start, end STANOX, operator)
    operators: Dict[str, float] = field(default_factory=lambda: defaultdict(float))  # operator code -> minutes
    rows: int = 0
    left_out: int = 0                                       # cancellations and rows without minutes or places
    first: str = ""                                         # the earliest and latest event dates ('2025-04-01')
    last: str = ""
    files: List[str] = field(default_factory=list)


def _cell(row: Sequence[str], col: Dict[str, int], name: str) -> str:
    i = col.get(name)
    return row[i].strip() if i is not None and i < len(row) else ""


def _key(header: str) -> str:
    return re.sub(r"[^a-z]", "", header.casefold())


def _columns(header: Sequence[str]) -> Dict[str, int]:
    at = {_key(h): i for i, h in enumerate(header)}
    out = {}
    for name, keys in FIELDS.items():
        for k in keys:
            if k in at:
                out[name] = at[k]
                break
    missing = [n for n in NEEDED if n not in out]
    if missing:
        words = {"start": "start STANOX", "end": "end STANOX", "minutes": "PfPI minutes"}
        raise DelayFileError("This is not one of Network Rail's delay files: it has no "
                             + ", ".join(words[m] for m in missing) + " column.")
    return out


def _hour(text: str) -> Optional[int]:
    """The hour of an event time ('01-APR-2025 07:43', '2025-04-01 07:43:00', '07:43')."""
    m = re.search(r"(?<!\d)(\d{1,2}):(\d{2})", text)
    return int(m.group(1)) % 24 if m else None


def _date(text: str) -> str:
    """'2025-04-01' from an event time in either of the forms Network Rail writes, '' when there is none."""
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", text)
    if m:
        return m.group(0)
    m = re.search(r"(\d{1,2})[-/ ]([A-Za-z]{3}|\d{1,2})[-/ ](\d{2,4})", text)
    if not m:
        return ""
    months = "jan feb mar apr may jun jul aug sep oct nov dec".split()
    mon = m.group(2)
    mm = months.index(mon.lower()) + 1 if mon.lower() in months else int(mon) if mon.isdecimal() else 0
    year = int(m.group(3)) + (2000 if len(m.group(3)) == 2 else 0)
    return f"{year:04d}-{mm:02d}-{int(m.group(1)):02d}" if 1 <= mm <= 12 else ""


def _texts(path: str, most: int) -> Iterator[Tuple[str, io.TextIOBase]]:
    """Each CSV in the file (itself, or each one inside a zip), as text, after the size checks."""
    if zipfile.is_zipfile(path):
        from rstools import limits
        with zipfile.ZipFile(path) as z:
            infos = z.infolist()            # (a zip of CSVs: not check_zip, whose Office part sizes refused a year)
            if len(infos) > limits.get("ZIP_MAX_ENTRIES"):
                raise DelayFileError("The delay file holds far more files than a delay zip does.")
            if any(i.flag_bits & 0x1 for i in infos):
                raise DelayFileError("The delay file is password-protected (encrypted). Save a copy without a "
                                     "password and use that.")
            names = [i for i in infos if not i.is_dir() and i.filename.lower().endswith((".csv", ".txt"))]
            if sum(i.file_size for i in names) > most:
                raise DelayFileError("The delay file is larger than the File limits allow.")
            for info in names:
                with z.open(info) as raw:
                    yield info.filename, io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
        return
    if os.path.getsize(path) > most:
        raise DelayFileError("The delay file is larger than the File limits allow.")
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as fh:
        yield os.path.basename(path), fh


def read(paths: Iterable[str], stop: Callable[[], bool] = lambda: False,
         progress: Callable[[int], None] = lambda n: None) -> Delays:
    """The delay minutes of the files' delays (cancellations left out) by stretch and operator, hour and cause."""
    from rstools import limits
    most = limits.get("DELAYS_MAX_BYTES")
    out = Delays()
    for path in paths:
        for name, fh in _texts(path, most):
            out.files.append(name)
            rows = csv.reader(fh)
            header = next(rows, None)
            if header is None:
                continue
            col = _columns(header)
            width = max(col.values()) + 1
            for row in rows:
                out.rows += 1
                if out.rows % 50000 == 0:
                    if stop():
                        raise DelayFileError("Stopped.")
                    progress(out.rows)
                if len(row) < width:
                    out.left_out += 1
                    continue

                event = _cell(row, col, "event").upper()
                try:
                    minutes = float(_cell(row, col, "minutes") or 0)
                except ValueError:
                    minutes = 0.0
                if not math.isfinite(minutes):                   # 'nan', 'inf', '1e999': not a delay
                    minutes = 0.0
                start, end = _cell(row, col, "start"), _cell(row, col, "end")
                if (event and event not in DELAYS) or minutes <= 0 or not start:
                    out.left_out += 1
                    continue
                op = _cell(row, col, "operator").upper()
                out.operators[op] += minutes
                key = (start, end or start, op)
                sec = out.sections.get(key)
                if sec is None:
                    sec = out.sections[key] = Section()
                sec.minutes += minutes
                sec.delays += 1
                when = _cell(row, col, "when")
                hour = _hour(when)
                if hour is not None:
                    sec.hours[hour] += minutes
                day = _date(when)
                if day:
                    out.first = min(out.first or day, day)
                    out.last = max(out.last, day)
                reason = _cell(row, col, "reason").upper()
                if _cell(row, col, "react"):
                    group = "Reactionary"
                else:
                    group = CAUSES.get(reason[:1], "Other") if reason else "Not given"
                sec.causes[group] += minutes
                if reason:
                    sec.reasons[reason] += minutes
    return out


HOURS = {"day": None, "morning": (7, 10), "evening": (16, 19), "night": (22, 6)}     # the choices of hours shown
HOUR_NAMES = {"day": "All day", "morning": "Morning peak (07:00 to 10:00)",
              "evening": "Evening peak (16:00 to 19:00)", "night": "Night (22:00 to 06:00)"}


def stretches(found: Delays, placer, hours: Optional[Tuple[int, int]] = None,
              operators: Optional[Sequence[str]] = None) -> Tuple[list, int]:
    """The delays as stretches.Stretch along the rails (start STANOX to end STANOX, through Network Rail's places'
    STANOX: rstools.network.places), coloured by their minutes among the rest; `hours` (from, to) counts only the
    minutes in those hours and `operators` (codes as the file writes them) only their trains'. Returns (the
    stretches, the minutes that could not be placed)."""
    from rstools.naming import plural
    from rstools.network.places import by_stanox

    from .stretches import Stretch, levels
    tips = by_stanox()
    wanted = {o.strip().upper() for o in operators} if operators else None
    minutes_of: Dict[Tuple[str, str, str], float] = {}
    for key, sec in found.sections.items():
        if wanted is not None and key[2] not in wanted:
            continue
        if hours is None:
            minutes_of[key] = sec.minutes
        else:
            lo, hi = hours
            span = range(lo, hi) if lo < hi else list(range(lo, 24)) + list(range(0, hi))
            minutes_of[key] = sum(sec.hours[h] for h in span)
    merged: Dict[Tuple[str, str], List[Tuple[str, str, str]]] = defaultdict(list)
    lost = 0.0
    for (a, b, op), mins in minutes_of.items():
        if mins <= 0:
            continue
        ta, tb = tips.get(a), tips.get(b)
        if ta is None or tb is None:
            lost += mins
            continue
        merged[(ta, tb) if ta <= tb else (tb, ta)].append((a, b, op))     # (both ways, every operator: one)
    level = levels([sum(minutes_of[k] for k in keys) for keys in merged.values()])
    names = _names()
    out = []
    for (ta, tb), keys in merged.items():
        way = placer.between(ta, tb)
        mins = sum(minutes_of[k] for k in keys)
        if way is None:
            lost += mins
            continue
        secs = [found.sections[k] for k in keys]
        causes: Dict[str, float] = defaultdict(float)
        reasons: Dict[str, float] = defaultdict(float)
        for s in secs:
            for k, v in s.causes.items():
                causes[k] += v
            for k, v in s.reasons.items():
                reasons[k] += v
        busiest = max(range(24), key=lambda h: sum(s.hours[h] for s in secs))
        first = max(keys, key=lambda k: minutes_of[k])  # (named the way most of its minutes ran)
        a_tip, b_tip = (ta, tb) if tips.get(first[0]) == ta else (tb, ta)
        where = names(ta) if ta == tb else f"{names(a_tip)} - {names(b_tip)}"
        card = [(f"Delays: {where}", "title"),
                (f"{_minutes(mins)} in {plural(sum(s.delays for s in secs), 'delay')}", ""),
                (f"Worst hour: {busiest:02d}:00 to {(busiest + 1) % 24:02d}:00", "")]
        card += [(f"{cause}: {_minutes(m)}", "") for cause, m in most(causes, 3)]
        if reasons:
            card.append(("Main reasons: " + ", ".join(r for r, _m in most(reasons, 3)), ""))
        out.append(Stretch("delay", way, level(mins), card))
    out.sort(key=lambda s: s.level)                 # (the worst drawn last, over the rest)
    return out, round(lost)


def most(d: Dict[str, float], n: int) -> List[Tuple[str, float]]:
    """The n largest of a mapping's values, the largest first (the first of equals by name)."""
    return sorted(d.items(), key=lambda kv: (-kv[1], kv[0]))[:n]


def _minutes(m: float) -> str:
    from rstools.naming import plural
    return plural(round(m), "minute")


def _names() -> Callable[[str], str]:
    from rstools.network import places as place_list
    from rstools.network import stations as station_list
    st = station_list.load()
    pl = place_list.load()

    def name(tip: str) -> str:
        if tip in st:
            return st[tip][0]
        p = pl.get(tip)
        return p.name if p is not None else tip
    return name


def summary(found: Delays, shown: list, lost: int) -> str:
    """The status line's words for the delays shown."""
    from rstools.naming import plural
    total = sum(s.minutes for s in found.sections.values())
    def uk(day: str) -> str:
        return f"{day[8:10]}/{day[5:7]}/{day[:4]}"
    when = f" from {uk(found.first)} to {uk(found.last)}" if found.first else ""
    text = f"Delays{when}: {_minutes(total)} in the file; {plural(len(shown), 'stretch', 'stretches')} shown"
    if lost:
        text += f" ({_minutes(lost)} at places not on the map)"
    return text + ". Hover a stretch for its causes."
