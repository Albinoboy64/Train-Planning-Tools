"""One menu for any train (stage 11 of the plan to 5.0, Q-022 as drawn): what a right-click on a headcode offers
anywhere in the window, in the owner's order, each item greyed with the reason when it does not apply. No window
code: the window builds the QMenu from `entries` and runs each action (tpt_qt/trainmenu.py).

The train's files come from the place it was clicked (the XML a page shows) or else the timetable set chosen,
whose earlier set gives *Compare with ...*. Its unit diagram and crew turns are read here, for a small window of
their own."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

MAP, LIVE, DIAGRAM, CREW, COMPARE, RUNNING, COPY = "map", "live", "diagram", "crew", "compare", "running", "copy"

NO_XML = "There is no Attune XML for this train: choose one on the Timetables page, or on this page."
LIVE_OFF = "Live is off: turn it on on the track map first."
NO_CREW = ("No crew prints: add them to the timetable set on the Timetables page, or read them under Settings > "
           "Crew rules.")
NO_EARLIER = "The timetable set has no earlier timetable with an Attune XML: choose one on the Timetables page."


@dataclass(frozen=True)
class Entry:
    action: str
    label: str
    enabled: bool = True
    why: str = ""                           # the tooltip of a greyed item


@dataclass
class Train:
    """A train right-clicked, and what the window knows around it."""
    headcode: str
    xml: str = ""                           # the Attune XML it is in ('' none known)
    day: Optional[int] = None               # the weekday it was shown on (0 Monday), None any
    earlier: str = ""                       # the earlier timetable's name, for 'Compare with ...'
    earlier_xmls: List[str] = field(default_factory=list)
    live_on: bool = False
    crew: bool = False                      # crew turns known (the set's crew prints, or those under Settings)


def for_set(headcode: str, tset, sets: Sequence = (), xml: str = "", day: Optional[int] = None,
            live_on: bool = False, crew_read: bool = False) -> Train:
    """A train with the files of the timetable set chosen (rstools.ttset.TimetableSet, None none): the XML clicked
    wins over the set's first."""
    from rstools import ttset
    xml = xml or (tset.files("xmls")[0] if tset is not None and tset.files("xmls") else "")
    earlier = ttset.find(sets, tset.earlier) if tset is not None and tset.earlier else None
    return Train(headcode[:4].upper(), xml, day, earlier.name if earlier is not None else "",
                 list(earlier.files("xmls")) if earlier is not None else [], live_on,
                 crew_read or bool(tset is not None and tset.files("crew_prints")))


def entries(t: Train) -> List[Entry]:
    """The menu's items, in the order the owner agreed (16 Dec 2026)."""
    xml = bool(t.xml)
    compare = f"Compare with {t.earlier}" if t.earlier else "Compare with the earlier timetable"
    compare_why = NO_XML if not xml else "" if t.earlier_xmls else NO_EARLIER
    return [Entry(MAP, "Show on the track map", xml, "" if xml else NO_XML),
            Entry(LIVE, "Show where it is now (Live)", t.live_on, "" if t.live_on else LIVE_OFF),
            Entry(DIAGRAM, "Open its unit diagram", xml, "" if xml else NO_XML),
            Entry(CREW, "Show its crew turns", t.crew, "" if t.crew else NO_CREW),
            Entry(COMPARE, compare, not compare_why, compare_why),
            Entry(RUNNING, "Crowding and punctuality", xml, "" if xml else NO_XML),
            Entry(COPY, "Copy headcode")]


def _hhmm(secs: Optional[int]) -> str:
    from rstools.clock import clock
    return clock(None if secs is None else int(secs))


def _first(xml: str, headcode: str, day: Optional[int]):
    from rstools.trackmap.route import routes_for
    found = routes_for(xml, headcode, day) if xml else []
    return found[0] if found else None


def heading(t: Train) -> str:
    """'1F04 – Brighton 06:12 to London Victoria, SX', or the headcode alone when the XML does not have it."""
    from rstools.splitcause import weekdays_text
    try:
        r = _first(t.xml, t.headcode, t.day)
    except Exception:                       # noqa: BLE001 - the heading only helps; the items say what is wrong
        r = None
    if r is None or not r.points:
        return t.headcode
    a, b = r.points[0], r.points[-1]
    days = weekdays_text(r.days) if r.days else ""
    return (f"{t.headcode} – {a.name or a.loc} {_hhmm(a.dep if a.dep is not None else a.arr)} to "
            f"{b.name or b.loc}" + (f", {days}" if days else ""))


DIAGRAM_HEADS = ("Train", "From", "Departs", "To", "Arrives")


def diagram_rows(xml: str, headcode: str, day: Optional[int]) -> Tuple[str, List[Tuple[str, ...]]]:
    """The unit diagram(s) working the train on `day` (the first day it runs when None): a title, and each train
    of the diagram's day in time order, this one marked. ('', []) when the XML gives it no diagram."""
    from rstools.trackmap.route import trains_on
    r = _first(xml, headcode, day)
    if r is None or not r.units:
        return "", []
    wd = day if day is not None else min(r.days) if r.days else 0
    rows: List[Tuple[str, ...]] = []
    for unit in r.units:
        for other in trains_on(xml, wd):
            if unit in (other.units or ()) and other.points:
                a, b = other.points[0], other.points[-1]
                rows.append((other.headcode + (" (this train)" if other.train == r.train else ""),
                             a.name or a.loc, _hhmm(a.dep), b.name or b.loc, _hhmm(b.arr)))
    from rstools.naming import plural
    from rstools.splitcause import weekdays_text
    units = ", ".join(r.units)
    title = (f"{'Diagrams' if len(r.units) > 1 else 'Diagram'} {units} on {weekdays_text([wd])}: "
             f"{plural(len(rows), 'train')}.")
    return title, rows


CREW_HEADS = ("Turn", "Joins", "Joins at", "Leaves", "Leaves at")


def crew_rows(work: Sequence[dict], headcode: str, days: Sequence[int]) -> List[Tuple[str, ...]]:
    """The crew turns working the train (crew_work rows from crew prints), by headcode and days, in time order."""
    from rstools.berthing.splitcrew import _turn, turns_of, Crew
    rows = turns_of(Crew(work=list(work)), headcode, list(days) or list(range(7)), None)
    out = [(_turn(r), str(r.get("Joins", "")), str(r.get("Joins at", "")), str(r.get("Leaves", "")),
            str(r.get("Leaves at", ""))) for r in rows]
    return sorted(set(out), key=lambda row: (row[2], row[0]))
