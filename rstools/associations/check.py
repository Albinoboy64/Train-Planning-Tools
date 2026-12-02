"""The associations found in a timetable, set out by day tab, compared with the base tracker, and checked: RSIDs
and split dwells (see docs/superpowers/specs/2026-12-02-associations-design.md)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, FrozenSet, List, Optional, Sequence, Tuple

from rstools.clock import clock
from rstools.timetable.vpt import Header

from .find import DAY, Assoc
from .tracker import EXTRA, TABS, BaseAssoc, Tracker, _mins

TAB_DAYS = {"SX": frozenset(range(5)), "SO": frozenset({5}), "Sun": frozenset({6})}
FIRST_DIGIT = {"SX": ("1", "2"), "SO": ("3", "4"), "Sun": ("5", "6")}       # (up, down)
LONDON = frozenset({"VIC", "LBG", "CST", "CHX", "BFR", "STP", "LST", "WAT", "CLJ", "ECR", "MYB"})
DEFAULT_DWELL = 60                  # TPS and Attune give a train's starting point a one-minute dwell
NEAR = 10 * 60                      # times this close count as the same association renumbered or re-partnered


@dataclass
class Entry:
    """A found association on one day tab, with the trains' VPT headers for those days."""
    tab: str
    days: FrozenSet[int]
    a: Assoc
    loc: str                        # the station's three-letter code (its TIPLOC when the VPT has none)
    th: Optional[Header]            # the through train's header
    ph: Optional[Header]            # the portion's
    th_all: List[Header] = field(default_factory=list)
    ph_all: List[Header] = field(default_factory=list)
    service: FrozenSet[int] = frozenset()   # the days as the tracker writes them (see service_days)

    @property
    def key(self) -> Tuple[str, str, str, str, str]:
        return self.tab, self.a.kind, self.loc, self.a.through[:4], self.a.portion[:4]

    @property
    def days_text(self) -> str:
        return days_text(self.tab, self.service or self.days)

    @property
    def plan_tab(self) -> str:
        """The tab whose RSID first digits apply: the days the tracker files it under (a Sunday-morning train on
        the SO tab takes Sunday's)."""
        return tab_of(self.service or self.days) or self.tab

    @property
    def portion_days_text(self) -> str:
        """The portion's own days, which the tracker writes on a DET row whose portion starts the next day."""
        shift = {"N": 1, "P": -1}.get(self.a.date_ind, 0)
        days = frozenset((d + shift) % 7 for d in self.days)
        return days_text(tab_of(days), days) if tab_of(days) else self.days_text


SMALL_HOURS = 5 * 3600              # a through train at the station before this (from its own start day) is a night one


def service_days(days: FrozenSet[int], small_hours: bool) -> Dict[int, int]:
    """Each running day with the day the tracker files it under. A train that starts in the small hours of Tuesday
    to Saturday belongs to the night before (Monday to Friday, SX: the tracker writes "SX, RSID applies MX"); one on
    Sunday or Monday morning stays on its own day."""
    return {d: (d - 1 if small_hours and 1 <= d <= 5 else d) for d in days}


def tab_of(days) -> str:
    for tab in TABS:
        if days and set(days) <= TAB_DAYS[tab]:
            return tab
    return ""


def days_text(tab: str, days: FrozenSet[int]) -> str:
    """The days as the tracker writes them: SX, SO, SUN, or a code within Monday to Friday (MO, MX, ...). A
    Saturday-night train on the SO tab can run on Sunday (SUN)."""
    if days == TAB_DAYS["SO"]:
        return "SO"
    if days == TAB_DAYS["Sun"]:
        return "SUN"
    if days == TAB_DAYS["SX"]:
        return "SX"
    from rstools.days import code_within
    if days <= TAB_DAYS["SX"]:
        return code_within(set(days), set(TAB_DAYS["SX"]), sx_style=True)
    return code_within(set(days), set(range(7)), sx_style=True)


def _headers(hdrs: Dict[str, List[Header]], train: str, days: FrozenSet[int]) -> List[Header]:
    return [h for h in hdrs.get(train, []) if h.days & days and h.plan in ("L", "D", "")]


def crs_of(hdrs: Dict[str, List[Header]]) -> Dict[str, str]:
    """TIPLOC -> three-letter code, from every VPT train's origin and destination."""
    out: Dict[str, str] = {}
    for hs in hdrs.values():
        for h in hs:
            if h.origin and h.origin_crs:
                out.setdefault(h.origin, h.origin_crs)
            if h.dest and h.dest_crs:
                out.setdefault(h.dest, h.dest_crs)
    return out


def entries(assocs: Sequence[Assoc], hdrs: Dict[str, List[Header]]) -> List[Entry]:
    """Each association once for each day tab it runs on."""
    crs = crs_of(hdrs)
    out: List[Entry] = []
    for a in assocs:
        served = service_days(a.days, a.through_time < SMALL_HOURS)
        for tab in TABS:
            days = frozenset(d for d, s in served.items() if s in TAB_DAYS[tab])
            if not days:
                continue
            shift = {"N": 1, "P": -1}.get(a.date_ind, 0)       # the portion's own days
            th, ph = _headers(hdrs, a.through, days), _headers(hdrs, a.portion, frozenset((d + shift) % 7
                                                                                          for d in days))
            out.append(Entry(tab, days, a, crs.get(a.tiploc, a.tiploc), th[0] if th else None,
                             ph[0] if ph else None, th, ph, frozenset(served[d] for d in days)))
    return out


# --------------------------------------------------------------------------- against the base
@dataclass
class Change:
    kind: str                       # New / Removed / Changed / Renumbered / Timing / Back
    tab: str
    text: str
    entry: Optional[Entry] = None
    base: Optional[BaseAssoc] = None


def _origin_time(h: Optional[Header]) -> str:
    return clock(h.origin_time, ".") if h is not None else ""


def compare(found: List[Entry], base: Tracker) -> Tuple[List[Change], Dict[int, BaseAssoc]]:
    """What changed between the base tracker and the timetable: each found entry matched to a base association
    (returned by id(entry)), and the changes in TPS terms."""
    changes: List[Change] = []
    matched: Dict[int, BaseAssoc] = {}
    pool = list(base.assocs)
    by_key: Dict[Tuple, List[BaseAssoc]] = {}
    for b in pool:
        by_key.setdefault(b.key, []).append(b)
    taken = set()

    def take(e: Entry, b: BaseAssoc):
        matched[id(e)] = b
        taken.add(id(b))

    rest: List[Entry] = []
    for e in found:                                         # the same trains, station and kind
        cands = [b for b in by_key.get(e.key, []) if id(b) not in taken]
        if not cands and e.a.through_time < SMALL_HOURS:   # a night train the tracker files on the night before
            cands = [b for t in TABS if t != e.tab for b in by_key.get((t,) + e.key[1:], [])
                     if id(b) not in taken and b.part.days in (e.days_text, e.portion_days_text)]
        cands.sort(key=lambda b: (not b.live,))
        if cands:
            e.tab = cands[0].tab
            take(e, cands[0])
        else:
            rest.append(e)
    left: List[Entry] = []
    for e in rest:                                          # the same pair, something else about it changed
        what, hit = _changed(e, [b for b in pool if id(b) not in taken])
        if hit is not None:
            take(e, hit)
            changes.append(Change("Changed", e.tab, what, e, hit))
        else:
            left.append(e)
    for e in left:                                          # renumbered: everything but the headcodes the same
        cands = [b for b in pool if id(b) not in taken and b.live and b.tab == e.tab and b.kind == e.a.kind
                 and b.loc == e.loc and _near(b.main.time if b.main else "", _origin_time(e.th))
                 and _near(b.part.time, _origin_time(e.ph))]
        if cands:
            old = cands[0]
            take(e, old)
            changes.append(Change("Renumbered", e.tab, f"{old.portion}/{old.through} is now {e.a.portion[:4]}/"
                                  f"{e.a.through[:4]}", e, old))
        else:
            changes.append(Change("New", e.tab, "", e))
    for e in found:
        got = matched.get(id(e))
        if got is None:
            continue
        b = got
        if not b.live:
            where = "on the tracker's removed list" if b.part.archived else "greyed out on the tracker"
            changes.append(Change("Back", e.tab, f"{where}, but it is in the timetable", e, b))
        changes.extend(_timing(e, b))
    for b in pool:
        if id(b) not in taken and b.live:
            changes.append(Change("Removed", b.tab, "", None, b))
    order = {"New": 0, "Removed": 1, "Back": 2, "Changed": 3, "Renumbered": 4, "Timing": 5}
    changes.sort(key=lambda c: (order[c.kind], TABS.index(c.tab), _loc(c), _hc(c)))
    return changes, matched


def _loc(c: Change) -> str:
    return c.entry.loc if c.entry else (c.base.loc if c.base else "")


def _hc(c: Change) -> str:
    return c.entry.a.portion if c.entry else (c.base.portion if c.base else "")


def _near(a: str, b: str, within: int = NEAR // 60) -> bool:
    x, y = _mins(a), _mins(b)
    return x is not None and y is not None and min(abs(x - y), 1440 - abs(x - y)) <= within


def _changed(e: Entry, pool: List[BaseAssoc]) -> Tuple[str, Optional[BaseAssoc]]:
    """A base association of the same trains with something else different, or one trains' partner changed."""
    th, pt = e.a.through[:4], e.a.portion[:4]
    for b in pool:
        if b.tab != e.tab or not b.live:
            continue
        pair = {b.through, b.portion}
        if pair == {th, pt}:
            what = []
            if (b.through, b.portion) != (th, pt):
                what.append(f"through and portion the other way round (now {th} carries on, {pt} is the portion)")
            if b.kind != e.a.kind:
                what.append(f"{b.kind} is now {e.a.kind}")
            if b.loc != e.loc:
                what.append(f"at {e.loc}, was {b.loc}")
            return "; ".join(what) or "changed", b
    for b in pool:
        if b.tab != e.tab or not b.live or b.kind != e.a.kind or b.loc != e.loc:
            continue
        if b.through == th and b.portion != pt and _near(b.part.time, _origin_time(e.ph)):
            return f"{th} now has {pt} as its portion, was {b.portion}", b
        if b.portion == pt and b.through != th and _near(b.main.time if b.main else "", _origin_time(e.th)):
            return f"{pt} now joins or leaves {th}, was {b.through}", b
    return "", None


def swapped(e: Entry, b: BaseAssoc) -> bool:
    """The base has the same two trains the other way round (its through train is now the portion)."""
    return (b.through, b.portion) == (e.a.portion[:4], e.a.through[:4]) and b.through != b.portion


def start_rows(e: Entry, b: BaseAssoc):
    """The base rows holding the start times of (this through train, this portion): the MAIN row has the base's
    through train's, the ATT / DET row its portion's, so they cross over when the two swapped roles."""
    return (b.part, b.main) if swapped(e, b) else (b.main, b.part)


def _timing(e: Entry, b: BaseAssoc) -> List[Change]:
    """Changes that need nothing in TPS: the trains' times (each train against its own time on the base), and
    the days within the tab and the date indicator (which do change the association)."""
    out: List[Change] = []
    if b.part.days and b.part.days not in (e.days_text, e.portion_days_text):
        out.append(Change("Changed", e.tab, f"days {e.days_text}, were {b.part.days}", e, b))
    ind = b.part.extra.get("Date indicator", "")
    if ind and ind != e.a.date_ind:
        out.append(Change("Changed", e.tab, f"date indicator {e.a.date_ind}, was {ind} (a retiming across "
                                            "midnight)", e, b))
    moved = []
    for hc, h, row in zip((e.a.through[:4], e.a.portion[:4]), (e.th, e.ph), start_rows(e, b)):
        if row is not None and row.time and _origin_time(h) and not _near(row.time, _origin_time(h), 0):
            moved.append(f"{hc} starts {_origin_time(h)}, was {row.time}")
    for name, now in (("Through time there", clock(e.a.through_time, ".")),
                      ("Portion time there", clock(e.a.portion_time, "."))):
        was = b.part.extra.get(name, "")
        if was and was != now and not swapped(e, b):     # swapped: the roles' times are not alike (Changed says so)
            moved.append(f"{name.lower().replace(' there', '')} at {e.loc} {now}, was {was}")
    if moved:
        out.append(Change("Timing", e.tab, "; ".join(moved), e, b))
    return out


# --------------------------------------------------------------------------- RSIDs
@dataclass
class Issue:
    tab: str
    kind: str
    text: str
    entry: Optional[Entry] = None


def _direction(e: Entry) -> Optional[int]:
    """0 up, 1 down: the through train towards or away from London (the tracker's own digit can be wrong)."""
    h = e.th
    if h is None:
        return None
    if h.dest_crs in LONDON:
        return 0
    if h.origin_crs in LONDON:
        return 1
    return None


def rsid_issues(found: List[Entry], hdrs: Dict[str, List[Header]], matched: Dict[int, BaseAssoc],
                digits: Dict[str, str]) -> List[Issue]:
    out: List[Issue] = []
    on_days: Dict[str, set] = {}                            # each train's days with an association
    pairs = {frozenset((e.a.through, e.a.portion)) for e in found}
    for e in found:
        shift = {"N": 1, "P": -1}.get(e.a.date_ind, 0)
        on_days.setdefault(e.a.through, set()).update(e.days)
        on_days.setdefault(e.a.portion, set()).update((d + shift) % 7 for d in e.days)
        out.extend(_entry_rsid(e, matched.get(id(e)), digits))
    for tab in TABS:                                        # two trains with the same RSID and portion one day
        seen: Dict[Tuple[str, str, int], List[Header]] = {}
        for hs in hdrs.values():
            for h in hs:
                if h.plan not in ("L", "D", "") or len(h.rsid) != 4 or h.rsid[1:2] == "1":
                    continue
                for d in h.days & TAB_DAYS[tab]:
                    seen.setdefault((h.rsid, h.portion, d), []).append(h)
        dup = set()
        for (rsid, portion, _d), hs in seen.items():
            ids = sorted({h.id for h in hs if _overlap(hs, h)})
            if len(ids) == 2 and frozenset(ids) in pairs:
                continue                    # an association's two trains share an RSID: a wrong portion is listed
            if len(ids) > 1 and (rsid, portion, tuple(ids)) not in dup:
                dup.add((rsid, portion, tuple(ids)))
                out.append(Issue(tab, "Duplicate", f"RSID {rsid} portion {portion or '-'} is on {', '.join(ids)}"))
        for hs in hdrs.values():                             # attach / detach RSIDs on trains with no association
            for h in hs:
                if h.plan not in ("L", "D", "") or not (h.days & TAB_DAYS[tab]):
                    continue
                if (len(h.rsid) == 4 and h.rsid[1:2] != "1") or h.portion == "2":
                    if not (h.days & TAB_DAYS[tab] & on_days.get(h.id, set())):
                        on = days_text(tab, h.days & TAB_DAYS[tab])
                        out.append(Issue(tab, "Left over", f"{h.id} has RSID {h.rsid or '-'} portion "
                                         f"{h.portion or '-'} but no attach or detach on {on}"))
    return out


def _overlap(hs: List[Header], h: Header) -> bool:
    """h shares dates with another header of a different train."""
    return any(o.id != h.id and o.valid[0] <= h.valid[1] and h.valid[0] <= o.valid[1] for o in hs)


def _entry_rsid(e: Entry, base: Optional[BaseAssoc], digits: Dict[str, str]) -> List[Issue]:
    out: List[Issue] = []
    a = e.a
    name = f"{a.portion[:4]}/{a.through[:4]} at {e.loc}"
    for role, h, alls, want in (("through", e.th, e.th_all, "1"), ("portion", e.ph, e.ph_all, "2")):
        train = a.through if role == "through" else a.portion
        if h is None:
            out.append(Issue(e.tab, "Missing", f"{name}: {train} is not in the VPT on {e.days_text}", e))
            continue
        if not h.rsid:
            out.append(Issue(e.tab, "Missing", f"{name}: {train} has no RSID", e))
        elif len(h.rsid) != 4 or not h.rsid.isdigit():
            out.append(Issue(e.tab, "Wrong", f"{name}: {train}'s RSID '{h.rsid}' is not four digits", e))
        if h.portion != want:
            out.append(Issue(e.tab, "Portion", f"{name}: {train} is the {role} train, so its portion should be "
                             f"{want}, not {h.portion or 'blank'}", e))
        if len({x.rsid for x in alls}) > 1:
            out.append(Issue(e.tab, "Versions", f"{name}: {train}'s date ranges have different RSIDs "
                             f"({', '.join(sorted({x.rsid or '-' for x in alls}))})", e))
    if e.th and e.ph and e.th.rsid and e.ph.rsid and e.th.rsid != e.ph.rsid:
        out.append(Issue(e.tab, "Differ", f"{name}: the two trains' RSIDs differ ({a.through[:4]} {e.th.rsid}, "
                         f"{a.portion[:4]} {e.ph.rsid})", e))
    rsid = (e.ph.rsid if e.ph else "") or (e.th.rsid if e.th else "")
    if len(rsid) == 4 and rsid.isdigit():
        pair = FIRST_DIGIT[e.plan_tab]
        if rsid[0] not in pair:
            out.append(Issue(e.tab, "Plan", f"{name}: RSID {rsid} starts {rsid[0]}, but {e.plan_tab} RSIDs start "
                             f"{pair[0]} (up) or {pair[1]} (down)", e))
        else:
            way = _direction(e)
            if way is not None and rsid[0] != pair[way]:
                out.append(Issue(e.tab, "Plan", f"{name}: RSID {rsid} is numbered for {'down' if way == 0 else 'up'} "
                                 f"trains, but {a.through[:4]} runs {'up' if way == 0 else 'down'} "
                                 f"({e.th.origin_crs if e.th else '?'} to {e.th.dest_crs if e.th else '?'})", e))
        second = digits.get(e.loc)
        if second is None:
            out.append(Issue(e.tab, "Plan", f"{name}: {e.loc} has no second digit in the RSID plan", e))
        elif rsid[1] != second:
            out.append(Issue(e.tab, "Plan", f"{name}: RSID {rsid}'s second digit should be {second} for {e.loc}",
                             e))
    if base is not None and base.part.digits and rsid and base.part.digits != rsid:
        out.append(Issue(e.tab, "Tracker", f"{name}: the tracker says {base.part.digits}, the VPT {rsid}", e))
    return out


# --------------------------------------------------------------------------- split dwells
def dwell_needed(e: Entry) -> int:
    """For a detach: the starting dwell (seconds) the portion needs for TPS to accept the association (its arrival,
    departure less dwell, no later than the through train's departure); 0 when the one-minute default does."""
    a = e.a
    if a.kind != "DET":
        return 0
    off = {"S": 0, "N": 1, "P": -1}.get(a.date_ind, 0)
    gap = a.portion_time + off * DAY - a.through_time
    return gap if gap > DEFAULT_DWELL else 0


# --------------------------------------------------------------------------- the rows to write
def extra_of(e: Entry, timetable: str) -> Dict[str, str]:
    a = e.a
    return dict(zip(EXTRA, (a.through, a.portion, a.tiploc, clock(a.through_time, "."), clock(a.portion_time, "."),
                            a.date_ind, e.days_text, timetable)))
