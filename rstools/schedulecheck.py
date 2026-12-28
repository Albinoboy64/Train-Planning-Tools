"""An Attune XML against Network Rail's own timetable for one day (features plan phase 8; `schedule-check` on the
command line): the trains only one of them has, and the times, platforms, stops and routes that differ, so a planner
sees a bid that did not go in as planned.

What Network Rail's timetable is here: the SCHEDULE file Live trains fetches each morning, kept whole in the data
folder (rstools.livefeed.schedule). It has every operator's trains for every date from its own date on, with each
schedule marked long-term (P) or short-term (an overlay O, a new train N, a cancellation C). It has no schedule that
had ended before it was made, so an earlier date cannot be compared, and none of the short-notice (VSTP) trains, which
are sent one by one while Live is on.

The rules, so that what is listed is worth looking at:

- One date is compared, and it is said, with how many of the XML's trains had a schedule to compare with.
- Long-term against long-term: the XML's LTP trains and Network Rail's permanent schedules, unless short-term changes
  are asked for; then each side is the day as its short-term plans leave it.
- A train of the same headcode at the same times all the way is itself, whatever else differs, and one of another
  headcode at the same times all the way was renumbered; the rest are paired by rstools.trainchange, as every other
  comparison of two timetables is.
- Network Rail's trains are looked through for the operators most of whose trains the XML has. Another operator's
  train is only used to find a train of the XML's own (an XML may have a few), never listed as missing from it.
- Buses are left out, as an Attune XML has none."""
from __future__ import annotations

import datetime as _dt
import os
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from rstools import trainchange as TC
from rstools.naming import agree, nonzero, plural

Log = Callable[[str], None]
Progress = Callable[[float, str], None]
Name = Callable[[str], str]

OPERATORS = {"SN": "Southern", "GX": "Gatwick Express", "TL": "Thameslink", "GN": "Great Northern"}
BUSES = ("BR", "BS")                # CIF train categories
SHARE = 0.5                         # an operator less of whose trains than this are in the XML is not the XML's
OFF_ROUTE = "Not on its route"
NOT_XML, NOT_NR = "Not in the XML", "Not in Network Rail's timetable"
TIMES, PLATFORMS, STOPS, ROUTE, HEADCODE = "Times", "Platforms", "Stops", "Route", "Headcode"
KINDS = (NOT_NR, NOT_XML, HEADCODE, TIMES, ROUTE, STOPS, PLATFORMS)
KIND_OF = {TC.ADDED: NOT_XML, TC.REMOVED: NOT_NR, TC.RENUMBERED: HEADCODE, TC.RETIMED: TIMES, TC.REROUTED: ROUTE,
           TC.SHORT: ROUTE, TC.LONGER: ROUTE, TC.PLATFORMS: PLATFORMS, TC.STOPS: STOPS}
NOT_FETCHED = ("Network Rail's timetable is not on this PC. Turn on Live trains once to fetch it (it needs a Network "
               "Rail open data account in Settings > Accounts and keys), or choose a SCHEDULE file.")


class ScheduleCheckError(Exception):
    """A plain-words reason the check could not be made."""


@dataclass
class CallRow:
    """One thing that differs at one location."""
    loc: str
    what: str
    xml: str
    nr: str


@dataclass
class Entry:
    """A train of the XML, of Network Rail's timetable or of both."""
    headcode: str
    xml: Optional[TC.Run]
    nr: Optional[TC.Run]
    kinds: List[str] = field(default_factory=list)              # KINDS, none when they agree
    calls: List[CallRow] = field(default_factory=list)          # what differs, by location
    notes: List[str] = field(default_factory=list)

    @property
    def run(self) -> TC.Run:
        got = self.xml or self.nr
        assert got is not None
        return got


@dataclass
class Result:
    day: _dt.date
    made: Optional[_dt.date]                                    # the SCHEDULE file's date
    short: bool                                                 # short-term changes taken in
    entries: List[Entry] = field(default_factory=list)
    xml_trains: int = 0
    nr_trains: int = 0
    operators: List[str] = field(default_factory=list)          # codes whose trains were looked through
    left_out: List[str] = field(default_factory=list)           # GTR's others, with trains that day
    stp_in_xml: int = 0                                         # the XML's STP trains that day, when not taken in
    names: Dict[str, str] = field(default_factory=dict)
    chosen: bool = True                                         # the planner gave the date

    @property
    def differing(self) -> List[Entry]:
        return [e for e in self.entries if e.kinds]

    @property
    def compared(self) -> int:
        return sum(1 for e in self.entries if e.xml is not None and e.nr is not None)

    def name(self, tiploc: str) -> str:
        return self.names.get(tiploc, tiploc)


# ------------------------------------------------------------------------------------------------------ reading
def _nr_run(p) -> TC.Run:
    """A schedule (livefeed.schedule.Plan) as a Run."""
    return TC.Run(p.headcode, tuple(TC.Stop(c.tiploc, c.arr if c.passes is None else c.passes,
                                            c.dep if c.passes is None else c.passes, c.platform, c.passes is None)
                                    for c in p.calls))


def _start(r: TC.Run) -> int:
    c = r.calls[0]
    return c.dep if c.dep is not None else c.arr if c.arr is not None else 0


def _versions(tt) -> List[Any]:
    from rstools.livefeed.delays import Service, Version
    return [Version(Service(t.id[:4].upper(), "", "", None, None), (), t) for t, _op, _stock in tt.trains]


def _xml_trains(versions: Sequence[Any], day: _dt.date, short: bool) -> Tuple[List[Any], int]:
    """The XML's trains on a date, and how many STP ones were left out of them."""
    from rstools.placelist import running_on_all, winners
    from rstools.statspack.model import plan_rank
    on = running_on_all(versions, day)
    if short:
        return winners(on), 0
    ltp = [v for v in on if plan_rank(v.train.plan) <= plan_rank("L")]
    return ltp, len(on) - len(ltp)


def _first_day(tt, versions: Sequence[Any], after: Optional[_dt.date], short: bool) -> _dt.date:
    """The date compared when none is given: the first Wednesday the XML has trains on, from its start or the SCHEDULE
    file's date (the later), else the first date it has any."""
    try:
        start = _dt.date.fromisoformat(tt.start)
    except ValueError:
        start = after or _dt.date.today()
    start = max(start, after) if after else start
    days = [start + _dt.timedelta(n) for n in range(21)]
    for d in [d for d in days if d.weekday() == 2] + days:
        if _xml_trains(versions, d, short)[0]:
            return d
    raise ScheduleCheckError(f"The Attune XML has no trains in the three weeks from {start:%d/%m/%Y}, the first date "
                             "both it and Network Rail's timetable could cover. Choose a date, or another XML.")


# ------------------------------------------------------------------------------------------------------ the check
def time_text(secs: Optional[int]) -> str:
    from rstools.placelist import hhmm
    return hhmm(secs)


def side_by_side(a: TC.Run, b: TC.Run) -> List[Tuple[Optional[TC.Stop], Optional[TC.Stop]]]:
    """A train's calls in the XML (`a`) beside those in Network Rail's timetable (`b`), in running order; None where
    one of them does not go."""
    out: List[Tuple[Optional[TC.Stop], Optional[TC.Stop]]] = []
    way_a, way_b = [c.loc for c in a.calls], [c.loc for c in b.calls]
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, way_a, way_b, autojunk=False).get_opcodes():
        if tag == "equal":
            out += zip(a.calls[i1:i2], b.calls[j1:j2])
        else:
            out += [(c, None) for c in a.calls[i1:i2]]
            out += [(None, c) for c in b.calls[j1:j2]]
    return out


def differences(x: Optional[TC.Stop], y: Optional[TC.Stop], ends: bool = False) -> List[CallRow]:
    """What differs at one location of a train (`ends`: its first or last, where a stop is no choice). A time or
    platform only one of them gives is not a difference."""
    if x is None or y is None:
        got = x or y
        assert got is not None
        return [CallRow(got.loc, ROUTE, *(OFF_ROUTE if c is None else _at(c) for c in (x, y)))]
    out: List[CallRow] = []
    if x.stops != y.stops and not ends:
        out.append(CallRow(x.loc, STOPS, _at(x), _at(y)))
    elif x.stops and y.stops:
        for what, s, t in (("Arrives", x.arr, y.arr), ("Leaves", x.dep, y.dep)):
            if s is not None and t is not None and s != t:
                out.append(CallRow(x.loc, what, time_text(s), time_text(t)))
    else:
        s, t = (c.dep if c.dep is not None else c.arr for c in (x, y))
        if s is not None and t is not None and s != t:
            out.append(CallRow(x.loc, "Passes", time_text(s), time_text(t)))
    if x.plat and y.plat and x.plat != y.plat:
        out.append(CallRow(x.loc, "Platform", x.plat, y.plat))
    return out


def call_rows(a: TC.Run, b: TC.Run) -> List[CallRow]:
    """What differs between a train's calls in the XML and in Network Rail's timetable, in running order."""
    return [r for x, y in side_by_side(a, b)
            for r in differences(x, y, x is a.calls[0] or x is a.calls[-1])]


def _at(c: TC.Stop) -> str:
    """'Stops 10:05', 'Passes 10:05'."""
    when = time_text(c.dep if c.dep is not None else c.arr)
    return f"{'Stops' if c.stops else 'Passes'} {when}".strip()


ROW_KIND = {"Arrives": TIMES, "Leaves": TIMES, "Passes": TIMES, "Platform": PLATFORMS, STOPS: STOPS, ROUTE: ROUTE}


def _entry(a: TC.Run, b: TC.Run, kinds: Sequence[Tuple[str, str]]) -> Entry:
    """A train both have. Its kinds are trainchange's, and those of its calls (a place called at twice counts only
    once in trainchange, so a difference at the second is found here)."""
    calls = call_rows(a, b)
    said = {KIND_OF[k] for k, _d in kinds if k in KIND_OF} | {ROW_KIND[r.what] for r in calls}
    if a.headcode != b.headcode:
        said.add(HEADCODE)
    e = Entry(a.headcode, a, b, [k for k in KINDS if k in said], calls)
    if a.headcode != b.headcode:
        e.notes.append(f"{b.headcode} in Network Rail's timetable, at the same times.")
    shift = next((d for k, d in kinds if k == TC.RETIMED), "")
    if shift:
        e.notes.append(f"Network Rail's times against the XML's: {shift}.")
    if TIMES in e.kinds and not shift:
        e.notes.append("Its times differ at a location it goes through twice.")
    return e


def match(xml: Sequence[TC.Run], nr: Sequence[TC.Run], name: Name = lambda t: t) -> List[Entry]:
    """The XML's trains against Network Rail's: every train of either, in order of headcode and time."""
    out: List[Entry] = []
    for a, b, kinds in TC.matched(xml, nr, name):
        if a is None or b is None:
            one = a or b
            assert one is not None
            out.append(Entry(one.headcode, a, b, [NOT_XML if a is None else NOT_NR]))
        else:
            out.append(_entry(a, b, kinds))
    return sorted(out, key=lambda e: (e.headcode, _start(e.run)))


def check(tt, path: str, day: Optional[_dt.date] = None, short: bool = False, log: Log = lambda m: None,
          progress: Progress = lambda f, m: None, stop: Callable[[], bool] = lambda: False) -> Result:
    """A timetable (placelist.read) against a SCHEDULE file on a date (None: _first_day)."""
    from rstools.livefeed import schedule as S
    versions = _versions(tt)
    given = day is not None
    made = made_on(path)
    if day is None:
        day = _first_day(tt, versions, made, short)
    if made is not None and day < made:
        raise ScheduleCheckError(f"Network Rail's timetable here is dated {made:%d/%m/%Y} and has nothing for earlier "
                                 f"dates, so {day:%d/%m/%Y} cannot be compared. Choose {made:%d/%m/%Y} or later.")
    on, stp = _xml_trains(versions, day, short)
    if not on:
        more = (f" It has {plural(stp, 'STP train')} that day: tick Include short-term (STP) changes to compare "
                f"{agree(stp, 'it', 'them')}.") if stp else ""
        raise ScheduleCheckError(f"The Attune XML has no {'' if short else 'LTP '}trains on {day:%a %d/%m/%Y}."
                                 + (more or " Choose another date."))
    log(f"Reading Network Rail's timetable for {day:%d/%m/%Y}")
    progress(0.4, "Reading Network Rail's timetable...")
    try:
        records = S.day_records(path, day, OPERATORS, stop)
    except (OSError, ValueError) as exc:
        raise ScheduleCheckError(str(exc)) from None
    if stop():
        raise ScheduleCheckError("Stopped.")
    progress(0.85, "Comparing the trains...")
    permanent = [r for r in records if str(r["JsonScheduleV1"].get("CIF_stp_indicator", "P")).strip() == "P"]
    of_all = {p.uid: p for p in S.day_plans(records, day)} if short else {}
    of_ltp = {p.uid: p for p in S.day_plans(permanent, day)}
    plans = [p for p in (of_all if short else of_ltp).values() if p.category not in BUSES]
    if not plans and made is None:                      # (its first line did not say it was one, and nothing in it is)
        raise ScheduleCheckError(f"{os.path.basename(path)} does not read as Network Rail's timetable. Choose a "
                                 "SCHEDULE file (.json.gz), or leave the box blank for the one Live trains fetches.")
    if not plans:
        raise ScheduleCheckError(f"Network Rail's timetable here has no GTR trains on {day:%a %d/%m/%Y}, so there is "
                                 "nothing to compare with. It may not have that timetable yet.")
    xml = [TC.Run(v.service.headcode, TC.stops_of(v.train.calls)) for v in on]
    res = Result(day, made, short, xml_trains=len(xml), stp_in_xml=stp, names=dict(tt.names), chosen=given)
    have = {(r.headcode, r.origin) for r in xml}
    count, inside = Counter(p.operator for p in plans), Counter(
        p.operator for p in plans if (p.headcode, p.calls[0].tiploc) in have)
    res.operators = [o for o in OPERATORS if count[o] and inside[o] >= SHARE * count[o]]
    res.left_out = [o for o in OPERATORS if count[o] and o not in res.operators]
    if not res.operators:
        raise ScheduleCheckError(f"Hardly any of Network Rail's GTR trains on {day:%a %d/%m/%Y} are in this XML, so "
                                 "they are not the same timetable. Choose another date, or the XML of that date's "
                                 "timetable.")
    runs = {p.uid: _nr_run(p) for p in plans if p.operator in res.operators
            or (p.headcode, p.calls[0].tiploc) in have}
    res.nr_trains = sum(1 for p in plans if p.operator in res.operators)
    ours = {id(runs[p.uid]) for p in plans if p.uid in runs and p.operator in res.operators}
    res.entries = [e for e in match(xml, list(runs.values()), res.name)
                   if e.xml is not None or id(e.nr) in ours]
    if short:
        _say_stp(res, runs, of_ltp, of_all, permanent, records)
    return res


def _say_stp(res: Result, runs: Dict[str, TC.Run], of_ltp: Dict[str, Any], of_all: Dict[str, Any],
             permanent: Sequence[dict], records: Sequence[dict]) -> None:
    """Notes on what Network Rail's short-term changes did to the trains that differ."""
    lasting = {id(r) for r in permanent}
    changed = {str(r["JsonScheduleV1"].get("CIF_train_uid", "")).strip() for r in records if id(r) not in lasting}
    of_run = {id(r): uid for uid, r in runs.items()}
    gone = {(p.headcode, p.calls[0].tiploc, p.start) for uid, p in of_ltp.items() if uid not in of_all}
    for e in res.differing:
        if e.nr is not None and of_run.get(id(e.nr)) in changed:
            e.notes.append("A short-term (STP) schedule in Network Rail's timetable.")
        elif e.nr is None and (e.headcode, e.run.origin, _start(e.run)) in gone:
            e.notes.append("Cancelled by a short-term (STP) change in Network Rail's timetable.")


def made_on(path: str) -> Optional[_dt.date]:
    """The date a SCHEDULE file was made."""
    from rstools.livefeed.schedule import made_on as made
    try:
        return made(path)
    except OSError as exc:
        raise ScheduleCheckError(str(exc)) from None


def source(path: str = "") -> str:
    """The SCHEDULE file to read: the one given, else the one Live trains keeps."""
    from rstools.fsutil import no_file
    from rstools.livefeed.schedule import full_path
    path = path or full_path()
    if not os.path.isfile(path):
        raise ScheduleCheckError(no_file(path) if path != full_path() else NOT_FETCHED)
    return path


def survey(xmls: Sequence[str], schedule: str = "", day: Optional[_dt.date] = None, short: bool = False,
           log: Log = lambda m: None, progress: Progress = lambda f, m: None,
           stop: Callable[[], bool] = lambda: False) -> Result:
    """Read the XMLs (a timetable's LTP XML and any STP XMLs) and the SCHEDULE file and compare them: the report and
    Side by side both show this."""
    from rstools import placelist
    if not xmls:
        raise ScheduleCheckError("Choose the Attune XML.")
    path = source(schedule)
    progress(0.02, "Reading the timetable...")
    try:
        tt = placelist.read(xmls, log)
    except placelist.PlaceListError as exc:
        raise ScheduleCheckError(str(exc)) from None
    return check(tt, path, day, short, log, progress, stop)


# ------------------------------------------------------------------------------------------------------ the report
TITLE = "Attune XML against Network Rail's timetable"
TRAIN_HEAD = ["Train", "From", "Leaves", "To", "Arrives", "What differs", "Notes"]
CALL_HEAD = ["Train", "From", "Leaves", "Location", "What", "Attune XML", "Network Rail"]


def ends_of(r: TC.Run) -> Tuple[str, str, str, str]:
    return r.origin, time_text(_start(r)), r.dest, time_text(r.arr if r.arr is not None else r.calls[-1].dep)


def note_of(e: Entry, name: Name) -> str:
    """An entry's notes, with its platforms and route in words where few differ."""
    out = list(e.notes)
    plats = [r for r in e.calls if r.what == "Platform"]
    if plats:
        said = [f"{name(r.loc)} platform {r.xml} in the XML, {r.nr} in Network Rail's" for r in plats[:2]]
        out.append("; ".join(said) + (f"; and {plural(len(plats) - 2, 'more platform')}" if len(plats) > 2 else "")
                   + ".")
    if e.xml is not None and e.nr is not None and (e.xml.origin, e.xml.dest) != (e.nr.origin, e.nr.dest):
        out.append(f"{name(e.nr.origin)} to {name(e.nr.dest)} in Network Rail's timetable.")
    return " ".join(out)


def train_rows(res: Result) -> List[list]:
    rows = []
    for e in res.differing:
        frm, dep, to, arr = ends_of(e.run)
        rows.append([e.headcode, res.name(frm), dep, res.name(to), arr, ", ".join(e.kinds), note_of(e, res.name)])
    return rows


def location_rows(res: Result) -> List[list]:
    return [[e.headcode, res.name(e.run.origin), time_text(_start(e.run)), res.name(r.loc), r.what, r.xml, r.nr]
            for e in res.differing for r in e.calls]


def covered(res: Result) -> str:
    """The day compared and how many trains had something to compare with: said wherever a result is."""
    day = f"{res.day:%A %d/%m/%Y}"
    return (f"{day}: {res.compared:,} of the XML's {plural(res.xml_trains, 'train')} had a schedule in Network Rail's "
            "timetable to compare with.")


def notes(res: Result) -> List[str]:
    """What was compared, how, and what was not."""
    who = ", ".join(OPERATORS[o] for o in res.operators)
    out = [f"Date compared: {res.day:%A %d/%m/%Y}" + ("." if res.chosen else ", the first Wednesday both cover, as no "
           "date was chosen." if res.day.weekday() == 2 else ", the first date both cover, as no date was chosen."),
           f"Network Rail's timetable: the SCHEDULE file dated {res.made:%d/%m/%Y}, with what had been accepted by "
           "then." if res.made else "Network Rail's timetable: a SCHEDULE file that does not say its date.",
           f"Network Rail's trains looked through: {who} ({plural(res.nr_trains, 'train')}).",
           ("Each side is the day as its short-term (STP) changes leave it." if res.short else
            "The XML's LTP trains are compared with Network Rail's long-term schedules: short-term (STP) changes and "
            "cancellations are not taken in.")]
    if res.left_out:
        out.append(f"Not looked through, as few of their trains are in the XML: "
                   f"{', '.join(OPERATORS[o] for o in res.left_out)}.")
    if res.stp_in_xml:
        out.append(f"{plural(res.stp_in_xml, 'STP train')} of the XML that day {agree(res.stp_in_xml, 'was', 'were')} "
                   "not compared.")
    out.append("Not compared: public times, lines and paths, units and seats, buses, and a time or platform only one "
               "of them gives. Short-notice (VSTP) trains are not in Network Rail's file.")
    return out


def summary(res: Result) -> str:
    said = Counter(k for e in res.differing for k in e.kinds)
    both = sum(1 for e in res.differing if e.xml is not None and e.nr is not None)
    found = nonzero([(said[NOT_NR], lambda n: "XML train" + "s" * (n != 1) + " not in Network Rail's timetable"),
                     (said[NOT_XML], lambda n: "Network Rail train" + "s" * (n != 1) + " not in the XML"),
                     (both, lambda n: "train" + "s" * (n != 1) + agree(n, " differs", " differ"))])
    return f"{covered(res)} {found or 'No differences found'}."


@dataclass
class Done:
    path: str
    summary: str
    result: Result


def default_name(xml: str, day: Optional[_dt.date] = None) -> str:
    from rstools.fsutil import safe_stem
    stem = f"{TITLE} \u2013 {os.path.splitext(os.path.basename(xml))[0]}"
    return safe_stem(stem + (f" {day:%d-%m-%Y}" if day else ""))


def run(xmls: Sequence[str], out_dir: str, schedule: str = "", day: Optional[_dt.date] = None, short: bool = False,
        name: str = "", log: Log = lambda m: None, progress: Progress = lambda f, m: None,
        stop: Callable[[], bool] = lambda: False) -> Done:
    """Check the XMLs against Network Rail's timetable and save the workbook in `out_dir` (a new file, never over
    another)."""
    from rstools import summarysheet
    from rstools.fsutil import output_folder, unique_stem
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    res = survey(xmls, schedule, day, short, log, progress, stop)
    text = summary(res)
    progress(0.92, "Writing the workbook...")
    wb = new_workbook()
    add_sheet(wb, "Trains", TRAIN_HEAD, train_rows(res), [8, 28, 9, 28, 9, 30, 70],
              heading="Trains that differ", note=covered(res))
    add_sheet(wb, "Locations", CALL_HEAD, location_rows(res), [8, 28, 9, 28, 12, 18, 18],
              heading="What differs at each location", note="For the trains both have. A train on another route has "
              "a row for each location only one of them goes through.")
    said = notes(res)
    kinds = Counter(k for e in res.differing for k in e.kinds)
    summarysheet.add(wb, "What was checked", [
        f"Attune XML: {', '.join(os.path.basename(x) for x in xmls)}.", *said, f"Found: {text}",
        *(f"{k}: {plural(kinds[k], 'train')}." for k in KINDS if kinds[k])])
    folder = output_folder(out_dir)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, unique_stem(folder, name or default_name(xmls[0], res.day), (".xlsx",)) + ".xlsx")
    save(wb, path, TITLE)
    progress(1.0, "Done")
    return Done(path, text, res)
