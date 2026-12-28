"""The TPR check's station checks (5.0.52, off until asked for): a unit's turnaround against the route TPRs' minimum
at the station, a platform taken by the next train sooner than its re-occupation margin, and a train longer than the
platform it is booked to call at. The rows are read by the readers the crowding check, the platform workings check
and the track map share (rstools.trackmap.lengths, crowding.turn_rows_for, workings_check.margin_for); the plan by
the crowding check's (crowding.read_plan), empty stock included where it takes a platform.

A TPR often gives a station several figures and says in words which train each is for ('Main Line Services 12',
'Suburban Services 7'), which an Attune XML does not tell. So each train is held to the shortest that may be its
own: what is listed is under every figure the TPR gives for it, and turnarounds between the shortest and the longest
are only counted. (London Bridge's suburban figure is for Southern Metro trains only: crowding.rows_for_service.) A note
under the TPR's table can allow less still, so a row that has one shows it. Only a station's
own figures are used: the TPRs' standard values for the other stations are not read, and those stations are counted
as not checked."""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from rstools.clock import DAY_SECONDS as DAY
from rstools.naming import plural

OVER = 2.0          # metres a train may be over a platform's length: both are rounded, and 12 cars are 1 or 2 m over
_FOLLOWING = re.compile(r"\bsame direction\b|\bfollowing\b", re.I)
_TURNED = re.compile(r"\b(?:opposite|change of|reverse) direction\b", re.I)
_REDUCED = re.compile(r"\b(?:may|can) be reduced\b.*", re.I)
_MINUTES = re.compile(r"\d½?\s+minutes\b", re.I)
_PLATFORM = re.compile(r"^(\d+|[A-Z])")
ALL_DATES = "All"


@dataclass
class Found:
    """One thing listed: a turnaround, a platform re-occupation, or a train length at a platform."""
    loc: str
    place: str
    train: str                              # the train leaving (a turnaround), or taking the platform
    other: str                              # the train its unit came in on, or that left the platform before
    at: int                                 # seconds from the day's midnight: the first of the two times
    then: int                               # ... and the second
    needs: float                            # minutes, or the platform's metres
    given: float                            # minutes, or the train's metres
    rule: str                               # the TPR's row
    note: str = ""                          # the TPR's note to it, which may allow less
    plat: str = ""
    units: str = ""                         # the classes of the units
    days: Set[int] = field(default_factory=set)
    parts: List[str] = field(default_factory=list)      # the date split parts it is in
    trains: Set[str] = field(default_factory=set)       # (a train length: every train it is so for)

    def days_text(self) -> str:
        from rstools.trackmap.route import days_text
        return days_text(self.days)


@dataclass
class StationChecks:
    turns: List[Found] = field(default_factory=list)
    reoccupied: List[Found] = field(default_factory=list)
    long: List[Found] = field(default_factory=list)
    parts: List[str] = field(default_factory=list)      # the timetable's date split parts
    turns_checked: int = 0
    turns_unsure: int = 0                               # between the shortest and the longest that may apply
    reoccupied_checked: int = 0
    calls_checked: int = 0                              # trains at a platform with a length
    just_over: int = 0                                  # ... over it by OVER metres or less
    no_turns: Dict[str, str] = field(default_factory=dict)      # places not checked -> why
    no_reoccupy: Set[str] = field(default_factory=set)
    no_length: Set[str] = field(default_factory=set)            # platforms with no length
    no_units: Set[str] = field(default_factory=set)             # unit classes with no length in the fleet data
    problem: str = ""                                   # why none could be made (an XML with no unit diagrams)

    @property
    def any_checked(self) -> bool:
        return bool(self.turns_checked or self.reoccupied_checked or self.calls_checked)

    @property
    def count(self) -> int:
        return len(self.turns) + len(self.reoccupied) + len(self.long)


class _Rows:
    """The TPRs' rows for each place, found once."""

    def __init__(self, table: Dict[str, Any], name: Callable[[str], str]) -> None:
        self.table, self.name = table, name
        self._at: Dict[Tuple[str, str], Any] = {}
        self._usable: Dict[str, Dict[str, float]] = {}

    def at(self, what: str, loc: str) -> Any:
        from rstools.trackmap.lengths import station_with
        if (what, loc) not in self._at:
            self._at[(what, loc)] = station_with(what, self.name(loc), self.table) if self.table else None
        return self._at[(what, loc)]

    def usable(self, loc: str) -> Dict[str, float]:
        """The place's platforms' lengths, those the TPRs give under a part of the station included."""
        from rstools.trackmap.lengths import platforms_at
        if loc not in self._usable:
            self._usable[loc] = platforms_at(self.name(loc), self.table)[0] if self.table else {}
        return self._usable[loc]


def _note(words: str, notes: Dict[str, str]) -> str:
    """What the TPR allows below a row's figure: the note its mark points to, or the row's own words."""
    from rstools.trackmap.lengths import note_for
    m = _REDUCED.search(words)
    return note_for(words, notes) or (m.group(0) if m else "")


def _platform(plat: str) -> str:
    """The platform a berth in it belongs to ('3N' -> '3')."""
    m = _PLATFORM.match((plat or "").upper())
    return m.group(1) if m else (plat or "").upper()


def _merge(found: Dict[Tuple, Found], key: Tuple, part: str, days: Iterable[int], new: Found) -> None:
    """The same thing on other days, or in another date split part, on one row."""
    f = found.setdefault(key, new)
    f.days.update(days)
    if part not in f.parts:
        f.parts.append(part)


def _turnarounds(parts, name, rows: _Rows, fleet, out: StationChecks) -> None:
    from rstools.crowding import Margins, capacity_of, rows_for_service, turn_rows_for
    from rstools.robust import unit_links
    found: Dict[Tuple, Found] = {}
    checked: Set[Tuple] = set()
    unsure: Set[Tuple] = set()
    for link in unit_links(parts, Margins(name=name), fleet, {}):
        if link.kind != "Turnaround":
            continue
        st = rows.at("turns", link.loc)
        if st is None:
            out.no_turns[name(link.loc)] = "the TPRs give it no turnaround of its own"
            continue
        fit = turn_rows_for(st.turns, link.classes, capacity_of(link.classes, fleet).cars)
        if any(len(_MINUTES.findall(words)) > 1 for words, _m in fit):       # (rows run together in the PDF's text)
            out.no_turns[name(link.loc)] = "its turnarounds could not be told apart in the TPR"
            continue
        if not fit:
            out.no_turns.setdefault(name(link.loc), "the TPR's turnarounds there are for other operators' trains, "
                                                    "classes or lengths")
            continue
        fit, _metro = rows_for_service(name(link.loc), fit, (link.inbound.headcode, link.outbound.headcode))
        key = (link.loc, link.inbound.headcode, link.outbound.headcode, link.arr, link.dep)
        checked.add(key)
        words, least = min(fit, key=lambda wm: wm[1])
        given = link.gap / 60
        if given < least:
            note = _note(words, st.turn_notes)
            _merge(found, key, link.part, link.weekdays, Found(
                link.loc, name(link.loc), link.outbound.headcode, link.inbound.headcode, link.arr, link.dep, least,
                given, words, note, units=" + ".join(link.classes)))
        elif given < max(m for _w, m in fit):
            unsure.add(key)
    for place in {f.place for f in found.values()} | {name(k[0]) for k in checked}:
        out.no_turns.pop(place, None)
    out.turns, out.turns_checked, out.turns_unsure = list(found.values()), len(checked), len(unsure - set(found))


@dataclass
class _Visit:
    """A train at a platform: when it came (None: it starts there) and went (None: it ends there)."""
    train: str
    key: Tuple[int, str]
    came: Optional[int]
    went: Optional[int]
    before: str                             # the timing point before and after
    after: str
    own: bool = True                        # the day's own (else the night before's, on this day's clock)

    @property
    def here_from(self) -> int:
        return self.came if self.came is not None else (self.went or 0)


def _visits(units, xmls) -> Tuple[Dict[Tuple[str, str], List[_Visit]], Dict[Tuple[int, str], Set[str]]]:
    """((TIPLOC, platform) -> the visits of the trains a day's unit diagrams work, each train -> its units)."""
    worked: Dict[Tuple[int, str], Set[str]] = defaultdict(set)
    for dkey, u in units.items():
        for m in u.moves:
            worked[(u.source, m.key)].add(dkey)
    at: Dict[Tuple[str, str], List[_Visit]] = defaultdict(list)
    for key in sorted(worked):
        tv = xmls[key[0]].trains.get(key[1])
        calls = tv.calls if tv is not None else []
        for i, c in enumerate(calls):
            if not c.plat:
                continue
            arr = c.arr if c.arr is not None else c.dep
            dep = c.dep if c.dep is not None else c.arr
            at[(c.loc, _platform(c.plat))].append(_Visit(
                tv.id, key, arr if i else None, dep if i < len(calls) - 1 else None,
                calls[i - 1].loc if i else "", calls[i + 1].loc if i < len(calls) - 1 else ""))
    return at, worked


def _direction_fits(words: str, turned: bool) -> bool:
    """Whether a re-occupation row is for a train following the one before, or going back the way it came."""
    if _TURNED.search(words):
        return turned
    return not (turned and _FOLLOWING.search(words))


def _reoccupied(parts, name, xmls, rows: _Rows, out: StationChecks) -> None:
    from cwn_compare.workings_check import margin_for
    found: Dict[Tuple, Found] = {}
    checked: Set[Tuple] = set()
    for part in parts:
        days = {wd: _visits(units, xmls) for wd, units in part.units.items() if units}
        for wd, (own, _worked) in sorted(days.items()):
            night = days.get((wd - 1) % 7, ({}, {}))[0] if len(days) > 1 else {}
            for place in sorted(set(own) | set(night)):
                st = rows.at("reoccupy", place[0])
                if st is None:
                    out.no_reoccupy.add(name(place[0]))
                    continue
                here = [r for r in st.reoccupy if margin_for([r], place[1], 0)[1]]
                if not here:
                    continue
                # the day's trains and the night before's late ones on one clock, each pair looked at once
                late = [_Visit(v.train, v.key, v.came - DAY if v.came is not None else None,
                               v.went - DAY if v.went is not None else None, v.before, v.after, False)
                        for v in night.get(place, []) if max(v.came or 0, v.went or 0) >= DAY]
                # (a visit past midnight is looked at with the next day's, as its night before: where that day
                # is not among those checked it stays here, on its own day's clock)
                last_night = (wd + 1) % 7 not in days
                visits = [v for v in own.get(place, []) if v.here_from < DAY or last_night] + late
                leaving = sorted((v for v in visits if v.went is not None), key=lambda v: (v.went, v.train))
                for v in visits:
                    if v.came is None or v.came < 0:
                        continue
                    units = days[wd if v.own else (wd - 1) % 7][1][v.key]
                    ahead = None
                    for w in leaving:
                        if w.went is None or w.went > v.came:
                            break
                        # (one that came at the same moment runs with it, coupled)
                        if (w.key != v.key and w.here_from < v.came
                                and not (w.own == v.own and units & days[wd if w.own else (wd - 1) % 7][1][w.key])):
                            ahead = w
                    if ahead is None or ahead.went is None:
                        continue
                    turned = bool(v.before) and v.before == ahead.after
                    fit = [r for r in here if _direction_fits(r[0], turned)]
                    if not fit:
                        continue
                    back = 0 if v.own else DAY
                    key = (place, ahead.train, v.train, ahead.went + back, v.came + back)
                    checked.add(key)
                    words, least = min(fit, key=lambda wm: wm[1])
                    given = (v.came - ahead.went) / 60
                    if given < least:
                        note = _note(words, st.reoccupy_notes)
                        _merge(found, key, part.label, (wd if v.own else (wd - 1) % 7,), Found(
                            place[0], name(place[0]), v.train, ahead.train, ahead.went + back, v.came + back, least,
                            given, words, note, place[1]))
    out.reoccupied, out.reoccupied_checked = list(found.values()), len(checked)


def _too_long(parts, name, rows: _Rows, fleet, out: StationChecks) -> None:
    found: Dict[Tuple, Found] = {}
    checked: Set[Tuple] = set()
    near: Set[Tuple] = set()
    for part in parts:
        for t in part.trains:
            for i, s in enumerate(t.stops):
                if not s.stops or not s.plat:
                    continue
                plat = _platform(s.plat)
                usable = rows.usable(s.loc).get(plat)
                if usable is None:
                    out.no_length.add(f"{name(s.loc)} platform {plat}")
                    continue
                best: Tuple[float, Tuple[str, ...]] = (0.0, ())
                for j in (i - 1, i):                   # the units it comes in with, and those it leaves with
                    classes = tuple(sorted(t.classes_at(j))) if j >= 0 else ()
                    lengths = [getattr(fleet.get(c), "length", 0) or 0 for c in classes]
                    out.no_units.update(c for c, n in zip(classes, lengths) if not n)
                    if classes and all(lengths):
                        best = max(best, (float(sum(lengths)), classes))
                metres, classes = best
                if not metres:
                    continue
                call = (s.loc, plat, t.headcode, t.dep, metres)
                checked.add(call)
                if metres <= usable:
                    continue
                if metres <= usable + OVER:
                    near.add(call)
                    continue
                key = (s.loc, plat, metres, classes)
                _merge(found, key, part.label, t.weekdays, Found(
                    s.loc, name(s.loc), "", "", 0, 0, usable, metres, "", plat=plat, units=" + ".join(classes)))
                found[key].trains.add(t.headcode)
    out.long, out.calls_checked, out.just_over = list(found.values()), len(checked), len(near)


def check(xml: str, tprs: Sequence[str], days: Sequence[int] = range(7), log: Callable[[str], None] = lambda m: None,
          progress: Callable[[float, str], None] = lambda f, m: None) -> StationChecks:
    """The three checks of an Attune XML against the route TPRs' station tables."""
    from rstools.crowding import CrowdingError, read_plan, tpr_stations
    from rstools.statspack.fleet import FleetTable
    progress(0.0, "Reading the stations in the TPRs...")
    table = tpr_stations(tprs, log)
    progress(0.4, "Reading the unit diagrams...")
    try:
        parts, name, xmls = read_plan([xml], list(days))
    except CrowdingError as exc:                        # (the headways and running times are still worth having)
        return StationChecks(problem=str(exc))
    fleet = FleetTable.load()
    rows = _Rows(table, name)
    out = StationChecks(parts=[p.label for p in parts])
    log("Checking turnarounds, platform re-occupation and train lengths")
    progress(0.6, "Checking turnarounds, platform re-occupation and train lengths...")
    _turnarounds(parts, name, rows, fleet, out)
    _reoccupied(parts, name, xmls, rows, out)
    _too_long(parts, name, rows, fleet, out)
    for found in (out.turns, out.reoccupied):       # (those no note may allow first)
        found.sort(key=lambda f: (bool(f.note), f.place, min(f.days), f.at, f.train, f.other))
    out.long.sort(key=lambda f: (f.place, f.plat.rjust(3), f.given, f.units))
    return out


def counts(res: StationChecks) -> List[Tuple[int, Callable[[int], str]]]:
    """What the checks found, for the run's sentence (naming.nonzero)."""
    return [(len(res.turns), lambda n: "turnaround" + "s" * (n != 1) + " below the TPR's minimum"),
            (len(res.reoccupied), lambda n: "platform" + "s" * (n != 1) + " re-occupied sooner than the TPR's margin"),
            (len(res.long), lambda n: "train length" + "s" * (n != 1) + " over a platform's")]


def unchecked(res: StationChecks) -> List[Tuple[str, str]]:
    """(what was not checked at all, why) for the three checks."""
    if res.problem:
        return [("turnarounds, platform re-occupation or train lengths", res.problem.strip().rstrip("."))]
    why = "the TPRs given have no figures for its locations"
    return [(what, why) for checked, what in ((res.turns_checked, "turnarounds"),
                                              (res.reoccupied_checked, "platform re-occupations"),
                                              (res.calls_checked, "train lengths")) if not checked]


def none_found(res: StationChecks) -> List[str]:
    """What was checked and gave nothing, for the run's sentence when nothing at all was found."""
    return [words for checked, words in ((res.turns_checked, "no turnarounds below the TPR's minimum"),
                                         (res.reoccupied_checked, "no platforms re-occupied too soon"),
                                         (res.calls_checked, "no trains longer than their platform")) if checked]


def dates_text(f: Found, parts: Sequence[str]) -> str:
    """The dates a row is for: the date split parts it is in, 'All' when that is every one."""
    return ALL_DATES if len(f.parts) >= len(parts) else "; ".join(p for p in parts if p in f.parts)


def not_checked(res: StationChecks) -> List[List[str]]:
    """The places and trains the checks could not judge, a row for each reason."""
    out = [[what[:1].upper() + what[1:], f"None were checked: {reason}"] for what, reason in unchecked(res)]
    why: Dict[str, List[str]] = defaultdict(list)
    for place, reason in sorted(res.no_turns.items()):
        why[reason].append(place)
    out += [["Turnarounds", f"{plural(len(places), 'location')}, as {reason}: {', '.join(places)}"]
            for reason, places in sorted(why.items())]
    if res.no_reoccupy:
        out.append(["Platform re-occupation", f"{plural(len(res.no_reoccupy), 'location')}, as the TPRs give no margin "
                                              f"of their own: {', '.join(sorted(res.no_reoccupy))}"])
    if res.no_length:
        out.append(["Train lengths", f"{plural(len(res.no_length), 'platform')}, as the TPRs give no length: "
                                     f"{', '.join(sorted(res.no_length))}"])
    if res.no_units:
        out.append(["Train lengths", "Trains with a unit that has no length in Settings > Fleet data: "
                                     f"{', '.join(sorted(res.no_units))}"])
    return out


def summary_rows(res: StationChecks) -> List[list]:
    """The Summary tab's rows, after the headways' and running times'."""
    return [["Turnarounds checked", res.turns_checked],
            ["Turnarounds below the TPR's minimum", len(res.turns)],
            ["– of these, with a note in the TPR that may allow it", sum(1 for f in res.turns if f.note)],
            ["Turnarounds between the shortest and longest minimum there (not listed)", res.turns_unsure],
            ["Platform re-occupations checked", res.reoccupied_checked],
            ["Platforms re-occupied sooner than the TPR's margin", len(res.reoccupied)],
            ["– of these, with a note in the TPR that may allow it", sum(1 for f in res.reoccupied if f.note)],
            ["Trains checked against a platform's length", res.calls_checked],
            ["Train lengths over a platform's", len(res.long)],
            [f"Trains over a platform's length by {OVER:g} m or less (not listed)", res.just_over]]


TABS = ("Turnarounds", "Platform re-occupation", "Train lengths")
WIDTHS = {TABS[0]: [10, 14, 24, 10, 10, 9, 9, 11, 11, 18, 44, 50],
          TABS[1]: [10, 14, 24, 9, 12, 10, 9, 9, 11, 11, 44, 50],
          TABS[2]: [10, 14, 24, 9, 12, 12, 9, 24, 8, 50]}


def sections(res: StationChecks, clock: Callable[[int], str], num: Callable[[float], Any]) -> list:
    """The three tabs (rstools.docexport.Section)."""
    from rstools.docexport import Section
    turns = Section(TABS[0], ["Days", "Dates", "Location", "Arrives as", "Leaves as", "Arrives", "Leaves",
                              "Needs (min)", "Given (min)", "Units", "Rule", "The TPR's note"],
                    [[f.days_text(), dates_text(f, res.parts), f.place, f.other, f.train, clock(f.at), clock(f.then),
                      num(f.needs), num(f.given), f.units, f.rule, f.note] for f in res.turns],
                    note="Each is below the shortest turnaround the TPR gives that station for such units. Where "
                         "the TPR gives several by service (main line, suburban), the XML does not say which "
                         "applies, so the shortest is used. London Bridge's suburban turnaround is for Southern "
                         "Metro trains only, told by their headcodes.")
    back = Section(TABS[1], ["Days", "Dates", "Location", "Platform", "Train before", "Train", "Leaves", "Arrives",
                             "Needs (min)", "Given (min)", "Rule", "The TPR's note"],
                   [[f.days_text(), dates_text(f, res.parts), f.place, f.plat, f.other, f.train, clock(f.at),
                     clock(f.then), num(f.needs), num(f.given), f.rule, f.note] for f in res.reoccupied],
                   note="Empty stock trains are included. The shortest margin the TPR gives the platform is used.")
    long = Section(TABS[2], ["Days", "Dates", "Location", "Platform", "Platform (m)", "Train (m)", "Over (m)", "Units",
                             "Trains", "Headcodes"],
                   [[f.days_text(), dates_text(f, res.parts), f.place, f.plat, num(f.needs), num(round(f.given, 1)),
                     num(round(f.given - f.needs, 1)), f.units, len(f.trains), ", ".join(sorted(f.trains))]
                    for f in res.long],
                   note="Passenger stops only: the units working the train against the platform's usable length in the "
                        "TPR. The app does not know where selective door opening is allowed, so some of these are as "
                        "planned.")
    return [turns, back, long]
