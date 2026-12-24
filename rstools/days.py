"""Days of the week, shared by every reader and report: names, codes and the day each code means (0 = Monday).

The one place day codes are read and written (IMP-06). A code is day letters (M T W Th F S Su; Tu and Sa read
too) with 'O' (only those days) or 'X' (except those days). 'X' has two meanings, each with its own function:
  * reading a timetable or diagram code, 'X' excepts days from Monday to Saturday (days_of_code: 'MX' runs Tuesday
    to Saturday; the Sunday timetable is separate);
  * writing a CWN's DAYS cell, 'X' excepts days from the CWN's own days (code_within, code_in_cover)."""
from __future__ import annotations

import datetime as _dt
import re
from typing import Iterable, List, Optional, Set, Tuple

DAYS = ["MO", "TO", "WO", "ThO", "FO", "SO", "Su"]          # display codes, Monday first
DAY_CODES = ("MO", "TO", "WO", "ThO", "FO", "SO", "SuO")    # the CWN / platform workings codes
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DAY_LABELS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
# the three day types a timetable is planned and its running measured by (HSP's names for them): their weekdays
# and their words; the change check keys them in lower case ('weekdays'), the timetable tools' Running page by these
DAY_TYPES = {"WEEKDAY": (0, 1, 2, 3, 4), "SATURDAY": (5,), "SUNDAY": (6,)}
DAY_TYPE_WORDS = {"WEEKDAY": "Weekdays", "SATURDAY": "Saturdays", "SUNDAY": "Sundays"}
DAY_LETTERS = ("M", "T", "W", "Th", "F", "S", "Su")
_TOKENS = re.compile(r"Su|Sa|Th|Tu|M|T|W|F|S", re.I)
TOKEN_DAY = {"m": 0, "t": 1, "tu": 1, "w": 2, "th": 3, "f": 4, "s": 5, "sa": 5, "su": 6}     # one letter group
MON_SAT = frozenset(range(6))
# a day's name as a Section 4 document writes it: one letter group, a short name or the whole name (lower case)
DAY_WORDS = {**TOKEN_DAY, **{name.lower(): i for i, name in enumerate(DAY_NAMES)}, "mo": 0, "mon": 0, "tue": 1,
             "tues": 1, "we": 2, "wed": 2, "thu": 3, "thur": 3, "thurs": 3, "fr": 4, "fri": 4, "sat": 5, "sun": 6}
# what a timetable means by these, which days_of_code reads another way or not at all
_TIMETABLE_WORDS = {"MF": frozenset(range(5)), "SM": frozenset({5}), "SUN": frozenset({6}),
                    "DAILY": frozenset(range(7))}


def split_code(code: str) -> Optional[Tuple[List[str], str]]:
    """(day letter groups, suffix 'O' / 'X' / '') if `code` is a days code such as 'MO', 'FSX', 'ThFO', 'Su',
    'MTWThF', else None. The one tokenizer of day codes."""
    suffix, body = "", code
    if len(code) > 1 and code[-1] in "OXox":        # Only / eXcepted
        suffix, body = code[-1].upper(), code[:-1]
    tokens = _TOKENS.findall(body)
    if not tokens or "".join(tokens).lower() != body.lower():
        return None
    return tokens, suffix


def days_of_tokens(tokens: List[str]) -> Set[int]:
    """The days (0 = Monday) day letter groups name."""
    return {TOKEN_DAY[t.lower()] for t in tokens}


def days_in_order(code: str) -> List[int]:
    """The days (0 = Monday) of day letters run together, in the order they are written: 'TWThF' -> [1, 2, 3, 4],
    'FS' -> [4, 5], 'SSu' -> [5, 6]. [] when `code` is anything else, names a day twice, or ends in a letter that is
    not a day ('SX' and 'MO' are days_of_code's)."""
    tokens = _TOKENS.findall(code.strip())
    if not tokens or "".join(tokens).lower() != code.strip().lower():
        return []
    days = [TOKEN_DAY[t.lower()] for t in tokens]
    return days if len(set(days)) == len(days) else []


def days_of_code(code: str) -> Set[int]:
    """Weekdays (0 = Monday) covered by a days-run code such as WO, ThO, SX, MSX, FSX, Su, MTWThF.

    'X' codes exclude days from Monday-Saturday (the Sunday timetable is separate)."""
    code = code.strip()
    if not code:
        return set()
    if code.lower() in ("su", "suo"):
        return {6}
    parsed = split_code(code)
    if parsed is None:
        return set()
    tokens, suffix = parsed
    days = days_of_tokens(tokens)
    if suffix == "X":
        return set(MON_SAT) - days
    return days


def timetable_days(code: str) -> Optional[Set[int]]:
    """The days of a code in a timetable (the timetable comparison): days_of_code, with 'MF' as Monday to Friday, 'SM'
    as Saturday, 'SUN' and 'Daily'; None when it is not a day code."""
    code = (code or "").upper().replace(" ", "")
    if code in _TIMETABLE_WORDS:
        return set(_TIMETABLE_WORDS[code])
    return None if split_code(code) is None else days_of_code(code)


def canon_code(code: str) -> str:
    """'ThFO' == 'FThO', 'SU' == 'Su': day letters put in week order, case normalised ('' codes left as they are)."""
    parsed = split_code(code)
    if parsed is None:
        return code
    tokens, suffix = parsed
    return "".join(DAY_LETTERS[d] for d in sorted(days_of_tokens(tokens))) + suffix


def only_code(days: Set[int]) -> str:
    """'MFO', 'ThO', 'SuO' for the days given ('' for none)."""
    return "".join(DAY_LETTERS[d] for d in sorted(days)) + "O" if days else ""


def code_within(days: Set[int], base: Set[int], sx_style: bool = False) -> str:
    """A CWN's DAYS code for `days` within the CWN's days `base` ('X' relative to `base`): '' for every day of the
    CWN, else the shorter of the 'only' form (MFO, ThFO) and the 'excepted' form (FX - or FSX in a weekday CWN
    written that way, `sx_style`). Used when day variants are put in order."""
    days, base = set(days), set(base)
    if not days or days >= base:
        return ""
    rest = base - days
    if len(days) <= len(rest):
        return only_code(days)
    sat = sx_style and 5 not in base
    return "".join(DAY_LETTERS[d] for d in sorted(rest | ({5} if sat else set()))) + "X"


def code_in_cover(days: Set[int], cover: Set[int]) -> str:
    """The CWN days code for the days another operator's train runs within the days a CWN covers ('X' relative to
    `cover`, for one missing day only): '' for all of them, 'MO', 'SuO', 'MX', 'SX' (Monday to Friday in a CWN
    without Sunday) or the day letters ('MWO', 'MTWThFO')."""
    days = set(days) & set(cover)
    if not days or days == set(cover):
        return ""
    if len(days) == 1:
        return DAY_CODES[next(iter(days))]
    missing = set(cover) - days
    if len(missing) == 1:
        return DAY_CODES[next(iter(missing))][:-1] + "X"
    return only_code(days)


def days_of_mask(mask: str) -> Set[int]:
    """Attune daysRun mask of 9 characters: the 2nd is Sunday, the 3rd-8th Monday-Saturday
    ('NNYYYYYNN' Mon-Fri, 'NNNNNNNYN' Saturday, 'NYNNNNNNN' Sunday). The 9th is read as Sunday too."""
    mask = (mask or "").upper()
    if len(mask) < 9:
        return {i for i, ch in enumerate(mask[-7:]) if ch == "Y"}
    days = {i for i, ch in enumerate(mask[2:8]) if ch == "Y"}
    if mask[1] == "Y" or mask[8] == "Y":
        days.add(6)
    return days


def weekdays_text(days: Iterable[int]) -> str:
    """'Every day', 'Mon–Fri', 'Sat', 'Sun', 'Mon, Tue' and the like."""
    d = sorted(set(days))
    if d == list(range(7)):
        return "Every day"
    if d == list(range(5)):
        return "Mon–Fri"
    if d == [5, 6]:
        return "Weekends"
    if len(d) == 6:
        return "Every day but " + DAY_LABELS[(set(range(7)) - set(d)).pop()]
    if len(d) > 2 and d == list(range(d[0], d[-1] + 1)):
        return f"{DAY_LABELS[d[0]]}–{DAY_LABELS[d[-1]]}"
    return ", ".join(DAY_LABELS[i] for i in d)


def day_type(weekday: int) -> str:
    """The day type (DAY_TYPES) a weekday (0 = Monday) is in."""
    return next(k for k, wds in DAY_TYPES.items() if weekday in wds)


def dmy(iso: str) -> str:
    """A date a file writes as yyyy-mm-dd (a time after it left off) as dd/mm/yyyy; other text as it is."""
    try:
        return _dt.date.fromisoformat(iso[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return iso
