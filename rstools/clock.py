"""Clock times, shared by every reader and report (IMP-07).

Writing: seconds or minutes after midnight shown as '05 34', '05+34', '0534' or '05:34' (times past midnight wrap
round to the next day's clock).

Reading: one function per source, here together so their rules can be seen side by side; each gives seconds after
midnight (a half minute as 30 s) or HHMM text, and None for what is not a time:
  xml_secs    Attune XML '05:34:30' / '05:34' (any hour: the XML runs on past 24:00)
  cif_secs    Network Rail CIF '0534' / '0534H'
  print_secs  Attune Single Train Report print '05p46½', '05.46', '05/41', '05a41' (00 to 23 h)
  plain_hhmm  a print time as HHMM: '05a52½' -> '0552½' (anything else as it is)
  plain_secs  '0552', '05a52½', '05:52', '0552H' (00 to 29 h: a print runs on past midnight)
  work_secs   a time in the crew lists the app keeps, '05:12' or '31:10' (any hour: a turn's times run on)
  cell_hhmm   a timetable or train list cell (text with footnotes, a number, an Excel time) as HHMM['½']
  cwn_text    a CWN or platform workings time cell as the CWN writes it, 'HH.MM' / 'HH+MM' (text not a time as is)
  cwn_minutes a CWN time's text ('05.34', '05+34', '5/34', '05:34') as minutes after midnight (00 to 29 h)
  typed_secs  a time the user typed, '07:00', '7.00', '0700' (00:00 to 24:00)
  report_secs Attune's changes report '05:43', '23+33:00', '22:01:30' (00 to 99 h)
Two give minutes instead:
  trent_minutes a TRENT print's '06.09', '06+09½' (any hour; a half minute is dropped)
  hhmm_minutes  the timetable comparison's own HHMM text, '0634' or '0634½' (a half minute as 0.5)"""
from __future__ import annotations

import datetime as _dt
import math
import re
from typing import Callable, List, Optional

DAY_SECONDS = 86400
HALF = "½"                                   # a half minute in HHMM text ('0634½')


def secs_of(hours: int, minutes: int, half: bool = False) -> int:
    """Hours and minutes (and a half minute) as seconds after midnight."""
    return int(hours) * 3600 + int(minutes) * 60 + (30 if half else 0)


def xml_secs(text: Optional[str]) -> Optional[int]:
    """'05:34:30' / '05:34' as seconds after midnight; None if blank or not a time."""
    if not text:
        return None
    try:
        parts = [int(p) for p in text.split(":")]
    except ValueError:
        return None
    parts += [0] * (3 - len(parts))
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def cif_secs(text: str) -> Optional[int]:
    """'0534' / '0534H' (half a minute) as seconds after midnight; None if blank."""
    t = text.strip()
    if len(t) < 4 or not t[:4].isdecimal():
        return None
    return secs_of(int(t[:2]), int(t[2:4]), t[4:5] == "H")


def feed_secs(text) -> Optional[int]:
    """A time in Network Rail's SCHEDULE / VSTP feeds: CIF's '0534' / '0534H', or VSTP's '053415' to the second;
    None if blank or not a time."""
    t = text.strip() if isinstance(text, str) else ""
    if len(t) >= 6 and t[4:6].isascii() and t[4:6].isdecimal():
        base = cif_secs(t[:4])
        return None if base is None else base + int(t[4:6])
    return cif_secs(t) if t[:4].isascii() else None


PRINT_TIME = re.compile(r"^(?P<h>[01]\d|2[0-3])(?P<mark>[./ap])(?P<m>[0-5]\d)(?P<half>½)?$")   # '29:00' is a dwell


def print_secs(text: str) -> Optional[int]:
    """'05p46½' / '05.46' / '05/41' -> seconds after midnight (None if blank)."""
    m = PRINT_TIME.match(text or "")
    if not m:
        return None
    return secs_of(int(m.group("h")), int(m.group("m")), bool(m.group("half")))


_PLAIN = re.compile(r"^(\d\d)[./apAP ]?(\d\d)(½)?$")


def plain_hhmm(text: str) -> str:
    """A time as HHMM (with its half): '05a52½' -> '0552½'; anything else as it is."""
    m = _PLAIN.match((text or "").strip())
    return f"{m.group(1)}{m.group(2)}{m.group(3) or ''}" if m else (text or "")


def plain_secs(text) -> Optional[int]:
    """'0552', '05a52½', '05:52' -> seconds (a half minute as 30); None for anything else."""
    t = plain_hhmm(str(text or "").strip())
    m = re.match(r"^(\d{1,2}):?(\d\d)(½|H)?$", t)
    if not m or int(m.group(1)) > 29 or int(m.group(2)) > 59:
        return None
    return secs_of(int(m.group(1)), int(m.group(2)), bool(m.group(3)))


_WORK_TIME = re.compile(r"^(\d{1,3}):(\d\d)$")


def work_secs(text) -> Optional[int]:
    """A time in the crew lists (`crew_work`), '05:12' or '31:10': a turn's times run on past 24:00 for as long
    as the turn does, so any hour is read; None for anything else."""
    m = _WORK_TIME.match(str(text or "").strip())
    if not m or int(m.group(2)) > 59:
        return None
    return secs_of(int(m.group(1)), int(m.group(2)))


CWN_DAY_FROM = 3 * 60          # minutes: a CWN's or platform workings' day starts at 03:00; earlier is after midnight


def cwn_day_minutes(minutes: int) -> int:
    """Minutes after midnight in a CWN's or platform workings' day order: before 03:00 is after midnight, at the
    end of the day (01:30 is 1530)."""
    return minutes + 1440 if minutes < CWN_DAY_FROM else minutes


def work_text(secs: Optional[int]) -> str:
    """A time for the crew lists, as work_secs reads it: '05:12', or '25:10' past midnight (a turn's times run on
    past 24:00); '' for a missing time."""
    return "" if secs is None else f"{secs // 3600:02d}:{secs % 3600 // 60:02d}"


def cell_hhmm(value) -> Optional[str]:
    """A timetable cell as HHMM (with '½' kept for a half minute: '0634½'), or None when it is not a
    time. Footnote characters before, within or after the digits are ignored ('0634a', '06a34', 'a0634',
    '05 10' -> 0634/0510); blanks, dots, dashes and footnote-only cells are not times. A half minute is
    '½', 'H' after the minutes ('0634H'), or 30 seconds in an Excel time. An [h]:mm cell (openpyxl reads it as a
    timedelta) up to 48 hours is a time, wrapped to the clock as one past 24:00 is ('24:30' -> 0030)."""
    if value is None:
        return None
    if isinstance(value, (_dt.time, _dt.datetime)):
        return f"{value.hour:02d}{value.minute:02d}" + (HALF if value.second >= 30 else "")
    if isinstance(value, _dt.timedelta):
        days = value.total_seconds() / DAY_SECONDS
        return cell_hhmm(days) if 0 <= days < 2 else None
    if isinstance(value, float) and 0 <= value < 2 and (value < 1 or value != int(value) or value == 1):
        # an Excel time stored as a fraction of a day; 1 to 2 is a time from 24:00 (after midnight)
        halves = round(value * 2880)
        minutes = halves // 2
        return f"{minutes // 60 % 24:02d}{minutes % 60:02d}" + (HALF if halves % 2 else "")
    if isinstance(value, (int, float)):
        value = f"{int(value):04d}"
    text = str(value)
    hms = re.fullmatch(r"\s*(\d{1,2})[:.](\d{2})[:.](\d{2})\s*", text)      # typed with seconds: 06:34:30
    if hms:
        hh, mm, ss = (int(x) for x in hms.groups())
        return f"{hh:02d}{mm:02d}" + (HALF if ss >= 30 else "") if hh <= 23 and mm <= 59 and ss <= 59 else None
    half = HALF in text or bool(re.search(r"\d\s*[Hh]\s*$", text))
    digits = re.sub(r"\D", "", text)
    if len(digits) != 4:
        return None
    hh, mm = int(digits[:2]), int(digits[2:])
    return digits + (HALF if half else "") if hh <= 23 and mm <= 59 else None


CWN_TIME = re.compile(r"^(\d{1,2})\s*([.+/:hH])\s*(\d{2})(.*)$")    # '05.34', '05+34', '5/34', '05:34'...
_CWN_HHMM = re.compile(r"^(\d{2})(\d{2})$")


def cwn_text(value, sep: str = ".") -> str:
    """A CWN (or platform workings) time cell as the CWN writes it: always HH<sep>MM ('.' for a passenger train,
    '+' for an empty one), never an Excel serial; an Excel time is rounded to the minute and an [h]:mm cell
    (a timedelta) up to 48 hours wraps to the clock. Text that is not a time is kept as written ('2460', '123')."""
    from rstools.cells import cell_text
    if isinstance(value, _dt.timedelta) and 0 <= value.total_seconds() < 2 * DAY_SECONDS:
        mins = int((value.total_seconds() + 30) // 60) % 1440       # rounded to the minute, as a time is below
        return "%02d%s%02d" % (mins // 60, sep, mins % 60)
    if isinstance(value, (_dt.time, _dt.datetime)):
        mins = (value.hour * 60 + value.minute + (value.second * 1_000_000 + value.microsecond >= 30_000_000)) % 1440
        return "%02d%s%02d" % (mins // 60, sep, mins % 60)
    if isinstance(value, float) and 0 <= value < 1:
        mins = int(round(value * 1440)) % 1440
        return "%02d%s%02d" % (mins // 60, sep, mins % 60)
    t = cell_text(value)
    m = _CWN_HHMM.match(t)
    if m and int(m.group(1)) < 24 and int(m.group(2)) < 60:      # '2359', written with no separator
        return "%s%s%s" % (m.group(1), sep, m.group(2))
    m = CWN_TIME.match(t)
    if m:
        s = m.group(2)
        s = sep if s in ":hH" else s
        return "%02d%s%s%s" % (int(m.group(1)), s, m.group(3), m.group(4).strip())
    return t


def cwn_minutes(text) -> Optional[int]:
    """A CWN time's text ('05.34', '05+34', '29.15', with anything after it) as minutes after midnight; None for
    anything else, a time past 29:59 or with more than 59 minutes ('99.99') included."""
    m = CWN_TIME.match(text or "") if isinstance(text, str) else None
    if not m or int(m.group(1)) > 29 or int(m.group(3)) > 59:
        return None
    return int(m.group(1)) * 60 + int(m.group(3))


def cwn_run_minutes(text) -> Optional[int]:
    """cwn_minutes with a '+1' after the time ('00.30+1', the next day) counted on past midnight (1470): for putting
    rows in time order."""
    n = cwn_minutes(text)
    m = CWN_TIME.match(text) if n is not None else None
    return n + 1440 if n is not None and m and "+1" in m.group(4).replace(" ", "") else n


def typed_secs(text: str) -> Optional[int]:
    """A time the user typed ('07:00', '7.00', '0700') as seconds; None unless 00:00 to 24:00 (24:00 is the end of
    the day; 24:30 is not a time)."""
    m = re.fullmatch(r"\s*(\d{1,2})[:.]?(\d{2})\s*", text or "")
    if not m or int(m.group(2)) > 59 or int(m.group(1)) * 60 + int(m.group(2)) > 24 * 60:
        return None
    return secs_of(int(m.group(1)), int(m.group(2)))


def clock(sec: Optional[float], sep: str = ":") -> str:
    """Seconds after midnight as 'HH<sep>MM' ('' for a missing time; a fraction of a second is dropped, rounding
    down, so a measured time such as 3725.9 is 01:02)."""
    if sec is None:
        return ""
    sec = math.floor(sec) % DAY_SECONDS
    return f"{sec // 3600:02d}{sep}{sec % 3600 // 60:02d}"


def hhmm(minutes: Optional[int], sep: str = "") -> str:
    """Minutes after midnight as 'HH<sep>MM' ('' for a missing time)."""
    return "" if minutes is None else clock(int(minutes) * 60, sep)


def unroll(values: List[Optional[int]], public: Optional[Callable[[int], bool]] = None) -> List[Optional[int]]:
    """Seconds after midnight in running order, continued past 24:00 so they always increase (a time more than six
    hours before the one before it is the next day's). Missing times stay None. `public(i)`: value i is a public
    time, put on the right day but never moving the day on itself (a public 23:59 for a train working at 00:00:30
    leaves the rest of the train after midnight)."""
    out: List[Optional[int]] = []
    base, last = 0, None
    for i, v in enumerate(values):
        if v is None:
            out.append(None)
            continue
        v += base
        shown = public is not None and public(i)
        moved = roll_on(v, last)
        if not shown:
            base += moved - v
        v = moved
        out.append(v)
        if not shown:
            last = v
    return out


def unroll_calls(values: List[Optional[int]]) -> List[Optional[int]]:
    """unroll for times in fours, each call's or leg's working time, public time, working time, public time (arr,
    arr_pub, dep, dep_pub, or dep, dep_pub, arr, arr_pub): only the working times move the day (IMP-04)."""
    return unroll(values, lambda i: i % 2 == 1)


def clock_half(sec: Optional[float], sep: str = ":") -> str:
    """Seconds after midnight as clock() writes them, with HALF after a half minute or more ('05:34½'; a fraction of
    a second dropped first); '' for a missing time. The track map's train details (route.clock)."""
    if sec is None:
        return ""
    whole = int(sec)
    return clock(whole, sep) + (HALF if whole % 60 >= 30 else "")


def roll_on(sec: int, last: Optional[int]) -> int:
    """`sec` moved on whole days until it is no more than six hours before `last`, the time before it (as it is when
    `last` is None): the rule unroll continues times past midnight by, and a TRENT print's times one by one."""
    if last is None or sec >= last - 6 * 3600:
        return sec
    # the fewest whole days that bring it level (audit 2: counted, not added a day at a time, so a damaged time of
    # 40 digits cannot hang the reader)
    return sec + -(-(last - 6 * 3600 - sec) // DAY_SECONDS) * DAY_SECONDS


_TRENT_TIME = re.compile(r"^(\d{1,2})[.+:/](\d{2})½?$")


def trent_minutes(text: str) -> Optional[int]:
    """A TRENT print's time, '06.09' or '06+09½', as minutes after midnight (read to the minute: a half minute is
    dropped); None if it is not one."""
    m = _TRENT_TIME.match(text.strip())
    return None if m is None else int(m.group(1)) * 60 + int(m.group(2))


def hhmm_minutes(text: str) -> float:
    """HHMM text the app made ('0634', '0634½') as minutes after midnight, a half minute as 0.5."""
    return int(text[:2]) * 60 + int(text[2:4]) + (0.5 if text.endswith(HALF) else 0)


def public_hhmm(text: str, arriving: bool) -> str:
    """HHMM text as a public time: a half minute ('0634½') rounded up for an arrival and down for a departure."""
    mins = int(text[:2]) * 60 + int(text[2:4]) + (1 if arriving and text.endswith(HALF) else 0)
    return f"{mins // 60 % 24:02d}{mins % 60:02d}"


_REPORT_TIME = re.compile(r"(\d\d)[:+](\d\d)(?::(\d\d))?")


def report_secs(text: str) -> Optional[int]:
    """A time in Attune's changes report, '05:43', '23+33:00' (a working time), '22:01:30', as seconds after midnight
    (anything after the time is ignored); None if the text does not start with one."""
    m = _REPORT_TIME.match(text or "")
    return None if m is None else secs_of(int(m.group(1)), int(m.group(2))) + int(m.group(3) or 0)
