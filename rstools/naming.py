"""Default output names: short, readable and unique to what was compared."""
from __future__ import annotations

import datetime as _dt
import os
import re
from collections import Counter
from typing import Iterable, Optional

MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
_DATE = re.compile(r"\b\d{1,2}[-./]\d{1,2}[-./]\d{2,4}\b")
_NOISE = re.compile(r"\b(?:carriage\s+working\s+notices?|cwn|stats?\s*pack(?:\s+for)?|comparison|copy(?:\s+of)?)\b",
                    re.IGNORECASE)
_COPY = re.compile(r"\s*[(\[]\d+[)\]]\s*$")
MAX_LABEL = 30
MAX_NAME = 120                      # keeps full paths well inside Windows' path length limit
DASH = " \u2013 "                    # a dash between words in names, messages and outputs: an en dash
_EITHER_DASH = re.compile(r" [-\u2013] ")         # either, as older versions wrote ' - ' (names, the changes sheet)


def same_dash(text: str) -> str:
    """`text` with a spaced hyphen read as the en dash written now, so words written by an older version compare
    equal to the same words written by this one."""
    return _EITHER_DASH.sub(DASH, text)


def today() -> str:
    return _dt.date.today().strftime("%d-%m-%Y")


def cut_words(text: str, room: int) -> str:
    """`text` cut to `room` characters at a word break where there is one in its second half (never mid-word),
    without a dangling joining word ('vs', 'and', '-') or a list cut part-way ('platforms 1, 2, 3, 5' is left out
    whole rather than kept as 'platforms 1, 2', which would name the wrong platforms)."""
    if len(text) <= room:
        return text
    cut = text[:room]
    if text[room] != " ":
        space = cut.rfind(" ")
        if space >= room // 2:
            cut = cut[:space]
    words = cut.split()
    if words and words[-1].endswith(","):            # a list cut part-way: leave the list and its label out
        while words and words[-1].endswith(","):
            words.pop()
        if len(words) > 1:
            words.pop()
    while len(words) > 1 and words[-1].casefold() in _JOINERS:
        words.pop()
    return " ".join(words).rstrip(" -.,(\u2013") or text[:room]


_JOINERS = {"vs", "v", "and", "or", "for", "to", "of", "from", "with", "-", "\u2013", "&", "+"}


def short_label(path: str, words: bool = True) -> str:
    """'C:/.../DEC26 CWN Proof 2 (1).xlsx' -> 'DEC26 Proof 2', shortened at a word break (cut_words; `words`
    False cuts at MAX_LABEL characters as before, for a label written into an output's cells)."""
    stem = os.path.splitext(os.path.basename(path or ""))[0]
    if " vs " in stem:                      # an earlier comparison: keep its newest side
        stem = stem.rsplit(" vs ", 1)[1]
    text = _COPY.sub("", stem.replace("_", " "))
    text = _NOISE.sub(" ", _DATE.sub(" ", text))
    text = " ".join(_EITHER_DASH.sub(" ", text).split()).strip(" -.\u2013")
    text = text or " ".join(stem.replace("_", " ").split())
    if len(text) <= MAX_LABEL:
        return text
    return cut_words(text, MAX_LABEL) if words else text[:MAX_LABEL].rstrip(" -.\u2013")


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
    return cut_words(name, MAX_NAME)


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


def name_change(name: str) -> str:
    """What is said when a typed output name cannot be used as it is ('' when it can, or is left to the default): the
    name used in its place and why (output_stem makes it)."""
    typed = (name or "").strip()
    for ext in (".xlsx", ".pdf", ".docx"):
        if typed.lower().endswith(ext):
            typed = typed[:-len(ext)].strip()
    used = output_stem(name)
    if used == typed:
        return ""
    from rstools.fsutil import safe_stem
    safe, why = safe_stem(typed), []
    if safe.removeprefix("_") != typed.rstrip(". ").removeprefix("_"):
        why.append('A file name cannot hold < > : " / \\ | ? *.')
    elif safe != typed.rstrip(". "):
        why.append("Windows keeps the name typed for its own use.")
    elif safe != typed:
        why.append("A file name cannot end with a dot.")
    if used != safe:
        why.append(f"A name is cut to {MAX_NAME} characters.")
    return f"{used}. {' '.join(why)}"


_PLAIN_FIRST = {"original", "updated", "earlier", "old", "new", "later", "previous",
                "timetable", "timetables", "train", "associations", "route", "other"}


def file_label(label: str) -> str:
    """A file box's label as words for a message: 'Original Attune XML:' -> 'original Attune XML',
    'GTR timetable:' -> 'GTR timetable' (names such as Attune, TRENT, CWN and GTR keep their capitals)."""
    text = same_dash(label.rstrip(":")).replace(f"{DASH}reference", "").replace("(s)", "").strip()
    text = re.sub(r"\s*\([^)]*\)", "", text).strip()           # '(optional)', '(blank: ...)' and the like
    text = re.sub(r"\b(print|PDF|XML)s\b", r"\1", text)       # 'TRENT VL29 prints' -> 'TRENT VL29 print'
    first, _sep, rest = text.partition(" ")
    if first.casefold() in _PLAIN_FIRST:
        first = first.lower()
    return f"{first} {rest}".strip()


def first_lower(text: str) -> str:
    """A label inside a sentence: its first word lower case unless it is a name ('Attune XML' stays, 'CWN' stays,
    'Original CWN' -> 'original CWN')."""
    first, sep, rest = text.partition(" ")
    if (first.isupper() or first[:1].isdecimal() or any(ch.isupper() for ch in first[1:])
            or first.casefold() in _NAMES):
        return text
    return first[:1].lower() + first[1:] + sep + rest


_NAMES = {"attune", "network", "excel", "word", "windows", "southern", "thameslink", "gatwick", "great", "sectional",
          "section", "openstreetmap", "live"}


def plural(n: int, word: str, many: str = "") -> str:
    """'1 train', '2 trains', '0 trains'; `many` for an irregular plural ('1 clash', '3 clashes')."""
    if n == 1:
        return f"1 {word}"
    if not many:
        many = word + ("es" if word.endswith(("s", "sh", "ch", "x")) else "s")
    return f"{n:,} {many}"


def join_and(names: Iterable[str]) -> str:
    """'4', '4 and 5', '4, 5 and 6'."""
    said = list(names)
    return " and ".join(x for x in (", ".join(said[:-1]), said[-1] if said else "") if x)


def agree(n: int, one: str, many: str) -> str:
    """The verb (or other word) that goes with a count: agree(1, 'does', 'do') -> 'does', agree(3, ...) -> 'do'."""
    return one if n == 1 else many


def plain_file_name(name: str) -> str:
    """A file name as words, to show in a sentence: no folder or extension, underscores as spaces
    ('SNGX_Berthing_Char_Traffic_Dec_26_Proof__2.xlsx' -> 'SNGX Berthing Char Traffic Dec 26 Proof 2'). Text that
    is not a file name ('edited in Settings') comes back as it is."""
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


def natural_key(text: str):
    """A sort key putting numbers (possessions, platforms, seats) in natural order: '2' < '12' < '12A' < '12B'
    (numbers as numbers, letters in any case; keys of any mix of the two compare)."""
    parts = re.findall(r"\d+|[a-z]+", (text or "").lower())
    return [(0, int(x), "") if x.isdecimal() else (1, 0, x) for x in parts]
