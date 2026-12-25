"""Highlight only what changed (4.37.26 on the berthing chart, 4.37.31 on the split CWN and the CWN comparison):
a changed cell keeps its own look and its changed words are bold in a darker shade of the highlight colour, with
no fill. Excel can colour part of a cell's text (rich text), but only fill a whole cell."""
from __future__ import annotations

import re
from typing import List, Optional, Sequence, Set


def shade(colour: str) -> str:
    """The darker shade of a highlight colour ('RRGGBB') that marks changed words: half way to black."""
    from rstools.berthing.layout import text_shade
    return text_shade(colour)


def marked_text(new: str, old: Optional[str], colour: str, font=None, words: Optional[Sequence[int]] = None):
    """`new` as Excel rich text, the words that differ from `old` (all of them when `old` is None or blank, or the
    places in `words` when given) bold in the shade of `colour`; the rest in the cell's own `font` (an openpyxl
    Font; None: Excel's default)."""
    from openpyxl.cell.text import InlineFont

    from rstools.berthing.layout import changed_words
    if words is None and old:
        words = changed_words(str(old), new)
    base = dict(rFont=getattr(font, "name", None) or None, sz=getattr(font, "sz", None) or None,
                i=getattr(font, "i", None) or None)
    colour_of = getattr(getattr(font, "color", None), "rgb", None)
    plain = InlineFont(**base, b=getattr(font, "b", None) or None,
                       color=colour_of if isinstance(colour_of, str) else None)
    mark = InlineFont(**base, b=True, color="FF" + shade(colour))
    return rich(new, words, plain, mark)


def rich(text: str, words: Optional[Sequence[int]], plain, mark):
    """`text` as Excel rich text: the words at the places in `words` (every word when None) in the InlineFont
    `mark`, the rest in `plain` (the berthing chart's marks are made here too)."""
    from openpyxl.cell.rich_text import CellRichText, TextBlock

    from rstools.berthing.layout import split_words
    pieces = split_words(text)
    runs: list = []
    for n, w in enumerate(pieces):
        f = mark if words is None or n in words else plain
        piece = w + (" " if n < len(pieces) - 1 else "")
        if runs and runs[-1].font is f:
            runs[-1] = TextBlock(f, runs[-1].text + piece)
        elif piece:
            runs.append(TextBlock(f, piece))
    return CellRichText(runs)


def pieces(text: str) -> List[str]:
    """A cell's text in the pieces a station working book's marks count: words, with the spaces and line breaks
    between them as pieces of their own (a time over its platform is two words; a time written '05 34' is one, and so
    is a name and its time kept together with non-breaking spaces)."""
    return re.findall(r"\d\d \d\d(?!\d)|[^ \n]+|[ \n]+", text or "")


def changed_pieces(old: str, new: str) -> Set[int]:
    """The places of the pieces of `new` that are not in `old` where they stand."""
    from difflib import SequenceMatcher
    a, b = pieces(old), pieces(new)
    out: Set[int] = set()
    for op, _i1, _i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op in ("replace", "insert"):
            out |= {j for j in range(j1, j2) if b[j].strip(" \n")}
    return out


def marked_pieces(text: str, places: Set[int], colour: str, font=None):
    """`text` as Excel rich text, the pieces at `places` bold in the shade of `colour`, the rest in `font` (as
    marked_text)."""
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont
    base = dict(rFont=getattr(font, "name", None) or None, sz=getattr(font, "sz", None) or None,
                i=getattr(font, "i", None) or None)
    plain, mark = InlineFont(**base), InlineFont(**base, b=True, color="FF" + shade(colour))
    runs: list = []
    for n, piece in enumerate(pieces(text)):
        # (spaces and line breaks go with what is before them, so a run of changed words is one run)
        look = runs[-1].font if runs and not piece.strip(" \n") else mark if n in places else plain
        if runs and runs[-1].font is look:
            runs[-1] = TextBlock(look, runs[-1].text + piece)
        else:
            runs.append(TextBlock(look, piece))
    return CellRichText(runs)
