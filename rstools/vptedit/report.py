"""The workbook saved beside an edited VPT: every change with what it was, and what to look at."""
from __future__ import annotations

import os
from typing import AbstractSet, List, Optional, Sequence, Tuple

from rstools.naming import plural

from .choose import Choice, pick
from .model import BY_KEY, Change, EditError, Timetable, Train


def _train(tt: Timetable, t: Train) -> List:
    first, last = t.dates
    return [t.id, t.shown("days", tt.places), first, last, t.shown("origin", tt.places), t.shown("dep", tt.places),
            t.shown("dest", tt.places)]


HEADS = ["Train", "Days", "From", "To", "Origin", "Departs", "Destination"]
WIDTHS = [10, 9, 11, 11, 24, 9, 24]
DATES = {3: "dd/mm/yyyy", 4: "dd/mm/yyyy"}


Only = Optional[AbstractSet[int]]        # the trains in the copy, by their number (None: all of them)


def write(tt: Timetable, path: str, only: Only = None, chosen: Sequence[str] = ()) -> None:
    """The workbook at `path`. `only` and `chosen`: the trains in the copy and how they were chosen, for a part of the
    timetable: they get a tab of their own."""
    from rstools import summarysheet
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    wb = new_workbook()
    changes = _changes(tt, only)
    add_sheet(wb, "Changes", [*HEADS, "Location", "Detail", "Was", "Now"],
              [[*_train(tt, tt.trains[c.train - 1]), c.place, c.what, c.was, c.now] for c in changes],
              [*WIDTHS, 24, 18, 18, 18], formats=DATES, heading="Changes made to the timetable",
              note="Each train as it is after the changes, with what each detail was and is now.")
    problems = [(t, text) for t, text in tt.problems() if only is None or t.n in only]
    add_sheet(wb, "To Check", [*HEADS, "What to check"], [[*_train(tt, t), text] for t, text in problems],
              [*WIDTHS, 80], formats=DATES, heading="To check before the copy is used",
              note="Trains changed that run on no day, run outside the timetable's dates, or share a train ID with "
                   "another on the same day.")
    part = []
    if only is not None:
        trains = [t for t in tt.trains if t.n in only]
        part = [f"Trains saved: {len(trains):,} of {plural(len(tt.trains), 'train')}", *chosen, PART]
        add_sheet(wb, "Trains Saved", HEADS, [_train(tt, t) for t in trains], WIDTHS, formats=DATES,
                  heading="Trains in the copy")
    summarysheet.add(wb, "What was changed", [
        f"Timetable opened: {tt.name}", f"Changed: {summary(tt, only)}", *part,
        ("The copy of the VPT saved beside this workbook differs from the timetable opened only in these changes. "
         if only is None else "The trains saved differ from the timetable opened only in these changes. ")
        + "Unit diagrams and next-day workings are in Attune's XML, which is not changed.",
        *filter(None, [as_new(tt, only)])])
    save(wb, path, "Changes")


PART = ("Each train is saved whole, with all its own days and dates. How Attune treats trains that are not in the "
        "file has not been checked: import it into a copy of the timetable first.")


def _changes(tt: Timetable, only: Only) -> List[Change]:
    return [c for c in tt.changes() if only is None or c.train in only]


def summary(tt: Timetable, only: Only = None) -> str:
    """'12 changes to 4 trains'."""
    changes = _changes(tt, only)
    return f"{plural(len(changes), 'change')} to {plural(len({c.train for c in changes}), 'train')}"


def as_new(tt: Timetable, only: Only = None) -> str:
    """What to know of the trains whose ID, days or dates were changed ('' for none): Voyager Plan knows a train by
    them (Bellvedi's guide)."""
    names = {BY_KEY[key].name for key in ("id", "days", "first", "last")}
    n = len({c.train for c in _changes(tt, only) if not c.place and c.what in names})
    return "" if not n else (f"{plural(n, 'train')} changed ID, days or dates. Voyager Plan matches trains by these, "
                             "so it may add such a train as a new one, or refuse it where the dates overlap.")


EVERY = Choice()
NOTHING = "Every train is chosen and none is changed, so the copy would be the same as the file opened."


def save_copy(tt: Timetable, folder: str, choice: Choice = EVERY) -> Tuple[str, str, Only]:
    """The edited VPT (the trains chosen) and its workbook of changes saved in `folder`, never over another file:
    their paths, and the trains saved (None: all of them)."""
    from rstools.fsutil import output_folder, unique_stem
    trains = pick(tt, choice)
    if not trains:
        raise EditError("No train fits what was chosen, so nothing was saved.")
    only = frozenset(t.n for t in trains) if len(trains) < len(tt.trains) else None
    if only is None and not tt.changes():
        raise EditError(NOTHING)
    folder = output_folder(folder)
    stem = unique_stem(folder, default_name(tt.path, only is not None), (".vpt", ".xlsx"))
    vpt, book = (os.path.join(folder, stem + end) for end in (".vpt", ".xlsx"))
    tt.save(vpt, only)
    write(tt, book, only, choice.words())
    return vpt, book, only


def default_name(path: str, part: bool = False) -> str:
    from rstools.naming import output_stem
    return output_stem(f"{os.path.splitext(os.path.basename(path))[0]} – {'chosen trains' if part else 'edited'}")
