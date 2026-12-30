"""The workbook saved beside an edited VPT or XML: every change with what it was, and what to look at."""
from __future__ import annotations

import os
from typing import AbstractSet, List, Optional, Sequence, Tuple

from rstools.naming import plural

from .choose import Choice, pick
from .doc import Change, Document, EditError

Only = Optional[AbstractSet[int]]        # the trains or diagrams in the copy, by their number (None: all of them)


def write(tt: Document, path: str, only: Only = None, chosen: Sequence[str] = ()) -> None:
    """The workbook at `path`. `only` and `chosen`: those in the copy and how they were chosen, for a part of the
    file: they get a tab of their own."""
    from rstools import summarysheet
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    wb = new_workbook()
    book, many = tt.book, f"{tt.noun}s"
    dates = {at: "dd/mm/yyyy" for at in book.dates}
    changes = _changes(tt, only)
    add_sheet(wb, "Changes", [*book.heads, "Location", "Detail", "Was", "Now"],
              [[*tt.about(tt.row(c.train)), c.place, c.what, c.was, c.now] for c in changes],
              [*book.widths, 24, 18, 18, 18], formats=dates, heading="Changes made to the timetable",
              note=f"Each {tt.noun} as it is after the changes, with what each detail was and is now.")
    problems = [(t, text) for t, text in tt.problems() if only is None or t.n in only]
    add_sheet(wb, "To Check", [*book.heads, "What to check"], [[*tt.about(t), text] for t, text in problems],
              [*book.widths, 80], formats=dates, heading="To check before the copy is used", note=book.checked)
    part = []
    if only is not None:
        rows = [t for t in tt.rows if t.n in only]
        part = [f"{many.capitalize()} saved: {len(rows):,} of {plural(len(tt.rows), tt.noun)}", *chosen, book.part]
        add_sheet(wb, f"{many.capitalize()} Saved", list(book.heads), [tt.about(t) for t in rows], list(book.widths),
                  formats=dates, heading=f"{many.capitalize()} in the copy")
    kind = tt.ext[1:].upper()
    summarysheet.add(wb, "What was changed", [
        f"Timetable opened: {tt.name}", f"Changed: {summary(tt, only)}", *part,
        (f"The copy of the {kind} saved beside this workbook differs from the timetable opened only in these changes. "
         if only is None else f"The {many} saved differ from the timetable opened only in these changes. ")
        + book.left, *filter(None, [as_new(tt, only)])])
    save(wb, path, "Changes")


def _changes(tt: Document, only: Only) -> List[Change]:
    return [c for c in tt.changes() if only is None or c.train in only]


def summary(tt: Document, only: Only = None) -> str:
    """'12 changes to 4 trains'."""
    changes = _changes(tt, only)
    return f"{plural(len(changes), 'change')} to {plural(len({c.train for c in changes}), tt.noun)}"


def as_new(tt: Document, only: Only = None) -> str:
    """What to know of those whose ID, days or dates were changed ('' for none): Voyager Plan knows a train by them
    (Bellvedi's guide)."""
    names = {tt.field(key).name for key in tt.book.new_keys}
    n = len({c.train for c in _changes(tt, only) if not c.place and (c.what in names or c.what.startswith("Version"))})
    return "" if not n else tt.book.new.format(plural(n, tt.noun))


EVERY = Choice()


def nothing(tt: Document) -> str:
    return f"Every {tt.noun} is chosen and none is changed, so the copy would be the same as the file opened."


def save_copy(tt: Document, folder: str, choice: Choice = EVERY) -> Tuple[str, str, Only]:
    """The edited file (those chosen) and its workbook of changes saved in `folder`, never over another file: their
    paths, and the trains or diagrams saved (None: all of them)."""
    from rstools.fsutil import output_folder, unique_stem
    rows = pick(tt, choice)
    if not rows:
        raise EditError(f"No {tt.noun} fits what was chosen, so nothing was saved.")
    only = frozenset(t.n for t in rows) if len(rows) < len(tt.rows) else None
    if only is None and not tt.changes():
        raise EditError(nothing(tt))
    folder = output_folder(folder)
    stem = unique_stem(folder, default_name(tt, only is not None), (tt.ext, ".xlsx"))
    copy, book = (os.path.join(folder, stem + end) for end in (tt.ext, ".xlsx"))
    tt.save(copy, only)
    try:
        write(tt, book, only, choice.words(tt))
    except Exception as exc:
        from rstools import errorlog
        raise EditError(f"The copy was saved as '{os.path.basename(copy)}', but the workbook of its changes could not "
                        f"be. {errorlog.describe(exc)}") from exc
    return copy, book, only


def default_name(tt: Document, part: bool = False) -> str:
    from rstools.naming import output_stem
    return output_stem(f"{os.path.splitext(tt.name)[0]} – {f'chosen {tt.noun}s' if part else 'edited'}")
