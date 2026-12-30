"""The workbook saved beside an edited VPT: every change with what it was, and what to look at."""
from __future__ import annotations

import os
from typing import List, Sequence, Tuple

from rstools.naming import plural

from .model import BY_KEY, EditError, Timetable, Train


def _train(tt: Timetable, t: Train) -> List:
    first, last = t.dates
    return [t.id, t.shown("days", tt.places), first, last, t.shown("origin", tt.places), t.shown("dep", tt.places),
            t.shown("dest", tt.places)]


HEADS = ["Train", "Days", "From", "To", "Origin", "Departs", "Destination"]
WIDTHS = [10, 9, 11, 11, 24, 9, 24]
DATES = {3: "dd/mm/yyyy", 4: "dd/mm/yyyy"}


def write(tt: Timetable, path: str) -> None:
    from rstools import summarysheet
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    wb = new_workbook()
    changes = tt.changes()
    add_sheet(wb, "Changes", [*HEADS, "Location", "Detail", "Was", "Now"],
              [[*_train(tt, tt.trains[c.train - 1]), c.place, c.what, c.was, c.now] for c in changes],
              [*WIDTHS, 24, 18, 18, 18], formats=DATES, heading="Changes made to the timetable",
              note="Each train as it is after the changes, with what each detail was and is now.")
    problems = tt.problems()
    add_sheet(wb, "To Check", [*HEADS, "What to check"], [[*_train(tt, t), text] for t, text in problems],
              [*WIDTHS, 80], formats=DATES, heading="To check before the copy is used",
              note="Trains changed that run on no day, run outside the timetable's dates, or share a train ID with "
                   "another on the same day.")
    summarysheet.add(wb, "What was changed", [
        f"Timetable opened: {tt.name}", f"Changed: {summary(tt)}",
        "The copy of the VPT saved beside this workbook differs from the timetable opened only in these changes. "
        "Unit diagrams and next-day workings are in Attune's XML, which is not changed.", *filter(None, [as_new(tt)])])
    save(wb, path, "Changes")


def summary(tt: Timetable, changes: Sequence = ()) -> str:
    """'12 changes to 4 trains'."""
    changes = changes or tt.changes()
    return f"{plural(len(changes), 'change')} to {plural(len({c.train for c in changes}), 'train')}"


def as_new(tt: Timetable) -> str:
    """What to know of the trains whose ID, days or dates were changed ('' for none): Voyager Plan knows a train by
    them (Bellvedi's guide)."""
    names = {BY_KEY[key].name for key in ("id", "days", "first", "last")}
    n = len({c.train for c in tt.changes() if not c.place and c.what in names})
    return "" if not n else (f"{plural(n, 'train')} changed ID, days or dates. Voyager Plan matches trains by these, "
                             "so it may add such a train as a new one, or refuse it where the dates overlap.")


def save_copy(tt: Timetable, folder: str, name: str = "") -> Tuple[str, str]:
    """The edited VPT and its workbook of changes saved in `folder`, never over another file: their paths."""
    from rstools.fsutil import output_folder, unique_stem
    if not tt.changes():
        raise EditError("Nothing has been changed, so there is nothing to save.")
    folder = output_folder(folder)
    stem = unique_stem(folder, name or default_name(tt.path), (".vpt", ".xlsx"))
    vpt, book = (os.path.join(folder, stem + end) for end in (".vpt", ".xlsx"))
    tt.save(vpt)
    write(tt, book)
    return vpt, book


def default_name(path: str) -> str:
    from rstools.naming import output_stem
    return output_stem(f"{os.path.splitext(os.path.basename(path))[0]} – edited")
