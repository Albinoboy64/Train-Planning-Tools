"""Searching the user guide (rstools.guide): the words in any order and any form (*back up* finds *Backups*), the
best matches first: a section's title, then the opening words of a paragraph, then the rest."""
from __future__ import annotations

import difflib
import functools
import re
from dataclasses import dataclass
from typing import Dict, List, Sequence, Set, Tuple

from rstools import guide

_WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)?")
_OPENING = 8                    # how many words of a paragraph are its opening words
_SAME = {"turnround": "turnaround", "colour": "color", "license": "licence", "print-out": "print",
         "crash": "error", "dark": "theme", "font": "text", "zoomed": "zoom"}       # (another word for the same thing)
# left out of what is looked for, where other words are left
_SMALL = frozenset("a an and at by do does for from get how i in is it my of on or the to what when where which why "
                   "with".split())
_ENDINGS = ("ings", "ing", "ies", "ied", "es", "ed", "s", "e", "y")


def stem(word: str) -> str:
    """A word without its ending, so its forms are alike: 'berthing', 'berths' and 'berthed' are 'berth'."""
    word = word.casefold().replace("'s", "").replace("'", "")
    word = _SAME.get(word, word)
    if re.search("[0-9]", word):
        return word                                     # (a headcode or a code is itself)
    for end in _ENDINGS:
        if word.endswith(end) and len(word) - len(end) >= 3:
            word = word[:-len(end)]
            break
    return _SAME.get(word, word)


def _words(text: str) -> List[Tuple[int, int, str]]:
    """(start, end, stem) of each word."""
    return [(m.start(), m.end(), stem(m.group())) for m in _WORD.finditer(text)]


def _wanted(looked_for: str) -> List[str]:
    """The stems of the words looked for, without the small words unless there are no others."""
    typed = [m.group() for m in _WORD.finditer(looked_for)]
    return [stem(w) for w in typed if w.casefold() not in _SMALL] or [stem(w) for w in typed]


def _spans(words: Sequence[Tuple[int, int, str]], wanted: Sequence[str]) -> Dict[int, List[Tuple[int, int]]]:
    """Where each word wanted is: the number of the word -> its places. Two words together are found as one word
    too, and one word as two ('backup' and 'back up'); the last word may be only begun."""
    found: Dict[int, List[Tuple[int, int]]] = {}
    joined = [stem(wanted[i] + wanted[i + 1]) for i in range(len(wanted) - 1)]
    for n, (a, b, word) in enumerate(words):
        pair = word + words[n + 1][2] if n + 1 < len(words) else ""
        for i, want in enumerate(wanted):
            if word == want or (len(want) >= 3 and word.startswith(want)):
                found.setdefault(i, []).append((a, b))
            elif len(want) >= 5 and pair == want:
                found.setdefault(i, []).append((a, words[n + 1][1]))
        for i, want in enumerate(joined):
            if len(want) >= 5 and word == want:
                found.setdefault(i, []).append((a, b))
                found.setdefault(i + 1, []).append((a, b))
    return found


def marks(text: str, looked_for: str) -> List[Tuple[int, int]]:
    """The places in `text` of the words looked for, in order, none twice."""
    found = _spans(_words(text), _wanted(looked_for))
    out: List[Tuple[int, int]] = []
    for a, b in sorted({span for spans in found.values() for span in spans}):
        if not out or a >= out[-1][1]:
            out.append((a, b))
    return out


@dataclass(frozen=True)
class Hit:
    """A section found, and its paragraphs to show, the best first."""
    chapter: str
    section: str
    paragraphs: Tuple[int, ...]


@functools.lru_cache(maxsize=1)
def _index() -> List[Tuple[str, str, List[Tuple[int, int, str]], List[List[Tuple[int, int, str]]]]]:
    return [(chapter, section, _words(section), [_words(p) for p in paras])
            for chapter, sections in guide.GUIDE for section, paras in sections]


def search(looked_for: str) -> List[Hit]:
    """The sections with every word looked for, the best first."""
    wanted = _wanted(looked_for)
    if not wanted:
        return []
    every = set(range(len(wanted)))
    ranked: List[Tuple[int, int, Hit]] = []
    for order, (chapter, section, title, paras) in enumerate(_index()):
        in_title = set(_spans(title, wanted))
        seen: Set[int] = set(in_title)
        scores: List[Tuple[int, int]] = []              # (score, paragraph)
        for n, words in enumerate(paras):
            here = set(_spans(words, wanted))
            if not here:
                continue
            seen |= here
            opening = set(_spans(words[:_OPENING], wanted))
            scores.append((300 if opening == every else 200 if here == every else 10 * len(here), n))
        if seen != every:
            continue
        scores.sort(key=lambda s: (-s[0], s[1]))
        best = scores[0][0] if scores else 0
        whole = [n for score, n in scores if score >= 200] or [n for _score, n in scores[:1]]
        score = best + (1000 - 10 * len(title) if in_title == every else 100 * len(in_title) // len(wanted))
        ranked.append((-score - min(len(whole), 9), order, Hit(chapter, section, tuple(whole))))
    return [hit for _score, _order, hit in sorted(ranked, key=lambda r: r[:2])]


@functools.lru_cache(maxsize=1)
def _vocabulary() -> Dict[str, str]:
    """Each stem of the guide -> a word as the guide writes it."""
    out: Dict[str, str] = {}
    for _chapter, sections in guide.GUIDE:
        for section, paras in sections:
            for text in (section, *paras):
                for a, b, word in _words(text):
                    if len(word) >= 4:
                        out.setdefault(word, text[a:b].lower())
    return out


def suggestions(looked_for: str) -> List[str]:
    """Words of the guide most like those looked for that it does not have."""
    known = _vocabulary()
    out: List[str] = []
    for word in _wanted(looked_for):
        if word not in known:
            out += [known[w] for w in difflib.get_close_matches(word, list(known), n=2, cutoff=0.75)]
    return list(dict.fromkeys(out))[:4]
