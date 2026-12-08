"""Default output names: short, readable and unique to what was compared."""
from __future__ import annotations

import datetime as _dt
import os
import re
from collections import Counter
from typing import Callable, Iterable, Optional

MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
_DATE = re.compile(r"\b\d{1,2}[-./]\d{1,2}[-./]\d{2,4}\b")
_NOISE = re.compile(r"\b(?:carriage\s+working\s+notices?|cwn|stats?\s*pack(?:\s+for)?|comparison|copy(?:\s+of)?)\b",
                    re.IGNORECASE)
_COPY = re.compile(r"\s*[(\[]\d+[)\]]\s*$")
MAX_LABEL = 30
MAX_NAME = 120                      # keeps full paths well inside Windows' path length limit


def today() -> str:
    return _dt.date.today().strftime("%d-%m-%Y")


def short_label(path: str) -> str:
    """'C:/.../DEC26 CWN Proof 2 (1).xlsx' -> 'DEC26 Proof 2'."""
    stem = os.path.splitext(os.path.basename(path or ""))[0]
    if " vs " in stem:                      # an earlier comparison: keep its newest side
        stem = stem.rsplit(" vs ", 1)[1]
    text = _COPY.sub("", stem.replace("_", " "))
    text = _NOISE.sub(" ", _DATE.sub(" ", text))
    text = " ".join(text.replace(" - ", " ").split()).strip(" -.")
    text = text or " ".join(stem.replace("_", " ").split())
    return text if len(text) <= MAX_LABEL else text[:MAX_LABEL].rstrip(" -.")


def vs(a: str, b: str) -> str:
    """'DEC26 Proof 1' and 'DEC26 Proof 2' -> 'DEC26 Proof 1 vs Proof 2' (shared start shown once)."""
    wa, wb = a.split(), b.split()
    n = 0
    while n < min(len(wa), len(wb)) - 1 and wa[n].casefold() == wb[n].casefold():
        n += 1
    if n and not any(ch.isalpha() for ch in " ".join(wb[n:])):
        n -= 1                                   # 'Proof 1 vs Proof 2', not 'Proof 1 vs 2'
    return f"{a} vs {' '.join(wb[n:])}" if a and b else (a or b)


def compare_name(first: str, second: str) -> str:
    """Default CWN comparison name: today's date and the two (shortened) file names."""
    if not first or not second:
        return today()
    return clip(f"{today()} {vs(short_label(first), short_label(second))}")


def timetable_of(start_dates: Iterable[str]) -> str:
    """Timetable name from diagram start dates ('14/12/2026' ...) -> 'DEC26': the timetable (from the real May and
    December change dates, rstools.rules.timetable_of) that most of the dates fall in, so a diagram starting in
    January still names the December timetable."""
    import datetime

    from rstools.rules import timetable_of as timetable_at
    seen: Counter = Counter()
    for d in start_dates:
        m = re.match(r"\s*(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})", d or "")
        if not m:
            continue
        year = int(m.group(3))
        try:
            day = datetime.date(year + 2000 if year < 100 else year, int(m.group(2)), int(m.group(1)))
        except ValueError:
            continue
        seen[timetable_at(day)] += 1
    return seen.most_common(1)[0][0] if seen else ""


def pick_vs(*pairs) -> Optional[str]:
    """The first pair of labels that tells the two sides apart, as 'a vs b'."""
    for a, b in pairs:
        if a and b and a.casefold() != b.casefold():
            return vs(a, b)
    return None


def clip(name: str) -> str:
    return name if len(name) <= MAX_NAME else name[:MAX_NAME].rstrip(" -.")


def output_stem(name: str) -> str:
    """A typed output name made safe as a file name (fsutil.safe_stem: characters Windows does not allow become '-',
    names Windows keeps for devices get a '_'), a typed '.xlsx' / '.pdf' / '.docx' is dropped and the name is
    shortened to MAX_NAME ('' stays '': the caller picks a default)."""
    name = (name or "").strip()
    for ext in (".xlsx", ".pdf", ".docx"):
        if name.lower().endswith(ext):
            name = name[:-len(ext)].strip()
    if not name:
        return ""
    from rstools.fsutil import safe_stem
    return clip(safe_stem(name)).rstrip(" .")


_PLAIN_FIRST = {"original", "updated", "earlier", "timetable", "train", "associations", "route", "other"}


def file_label(label: str) -> str:
    """A file box's label as words for a message: 'Original Attune XML:' -> 'original Attune XML',
    'GTR timetable:' -> 'GTR timetable' (names such as Attune, TRENT, CWN and GTR keep their capitals)."""
    text = label.rstrip(":").replace(" - reference", "").replace("(s)", "").strip()
    text = re.sub(r"\s*\([^)]*\)", "", text).strip()           # '(optional)', '(blank: ...)' and the like
    text = re.sub(r"\b(print|PDF|XML)s\b", r"\1", text)       # 'TRENT VL29 prints' -> 'TRENT VL29 print'
    first, _sep, rest = text.partition(" ")
    if first.casefold() in _PLAIN_FIRST:
        first = first.lower()
    return f"{first} {rest}".strip()


def plural(n: int, word: str, many: str = "") -> str:
    """'1 train', '2 trains', '0 trains'; `many` for an irregular plural ('1 clash', '3 clashes')."""
    if n == 1:
        return f"1 {word}"
    if not many:
        many = word + ("es" if word.endswith(("s", "sh", "ch", "x")) else "s")
    return f"{n:,} {many}"


def agree(n: int, one: str, many: str) -> str:
    """The verb (or other word) that goes with a count: agree(1, 'does', 'do') -> 'does', agree(3, ...) -> 'do'."""
    return one if n == 1 else many


def shorten_path(path: str, fits: Callable[[str], bool]) -> str:
    """The path as it is if `fits` says so; else with folders after the drive left out, nearest the drive
    first ('C:\\...\\Downloads\\file.xlsx'), so the drive, the last folders and the whole file name stay readable."""
    if fits(path):
        return path
    sep = "\\" if "\\" in path else "/"
    head, _, name = path.rpartition(sep)
    first, *rest = head.split(sep)
    for i in range(1, len(rest) + 1):
        cand = sep.join([first, "...", *rest[i:], name])
        if fits(cand):
            return cand
    return name


def plain_file_name(name: str) -> str:
    """A file name as words, to show in a sentence: no folder or extension, underscores as spaces
    ('SNGX_Berthing_Char_Traffic_Dec_26_Proof__2.xlsx' -> 'SNGX Berthing Char Traffic Dec 26 Proof 2'). Text that
    is not a file name ('edited in Settings') comes back as it is."""
    import os
    base = os.path.basename(name.strip())
    stem, ext = os.path.splitext(base)
    if ext.lower() not in (".xlsx", ".xlsm", ".xls", ".xlsb", ".xml", ".csv", ".docx", ".pdf", ".vpt", ".txt"):
        stem = base
    return " ".join(stem.replace("_", " ").split()) or name.strip()


def nonzero(counts, none: str = "") -> str:
    """'3 new, 1 removed' from (count, words) pairs, leaving out every count of 0 (C15: a run summary that listed
    each zero was long and hid what happened); `none` when every count is 0. The words may be a function of the
    count, for plurals."""
    parts = [f"{n:,} {w(n) if callable(w) else w}" for n, w in counts if n]
    return ", ".join(parts) or none

