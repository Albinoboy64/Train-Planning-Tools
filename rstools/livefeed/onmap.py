"""Live trains on the maps: where each is drawn on the network (at its place, from the shipped station list when the
plan does not use that place; trains at one place set round it so they do not pile up), which of the plan's trains it
is, its colour by lateness, the words of its hover card, and its signal on a track diagram page (berths are named
after their signals: berth 1069 is signal TVS1069)."""
from __future__ import annotations

import bisect
import math
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from rstools.livefeed.model import LiveTrain, lateness_band, live_key
from rstools.livefeed.schedule import stock_text
from rstools.clock import DAY_SECONDS as DAY

Point = Tuple[float, float]

LATE_COLOURS = ("#3F7CB8", "#E0902F", "#C0392B", "#8FB3D9")    # on time (or not known), up to 5 late, more, early
#                                    (blues, not green beside the red: 24 Dec 2026, as the map's other scales)
LATE_NAMES = ("On time", "Up to 5 minutes late", "More than 5 minutes late", "Early")     # ... as the legend says
SPREAD = 1.2                        # network units (120 m) between live trains set round one place
LATE_EASE_SECS = 40.0               # a change in a train's lateness is taken up over about this long ...
LATE_RATE = (0.4, 2.0)              # ... its timetable's clock running at least and at most this fast meanwhile ...
LATE_LEAST = 0.35                   # ... and at least this much slower or faster (s a second) until it is done
LATE_RESET = 1800.0                 # (a change more than this, seconds, is taken at once)
CHOSEN_KEPT = 20_000                # trains' berth choices kept (placed): let go all at once past this
SNAP_REACH = 30.0                   # a berth's signal further than this (3 km) from where the timetable has its train
#                                     is not used for that train
BEHIND_SIGNAL = 0.3                 # a train in a berth is drawn this far (30 m) before the berth's signal
EASE_FROM = 0.85                    # past this share of the run to its berth's signal, a train slows as it nears it
#                                     (it creeps on rather than standing, until the next step says it has passed)
BerthAt = Callable[[str, str], Optional[Tuple[float, float, float]]]   # (area, berth) -> x, y, heading
BerthWay = Callable[[str, str, str], Optional[List[Point]]]          # (area, from, to) -> the run between their signals
BerthTime = Callable[[str, str, str], Optional[Tuple[List[float], List[float]]]]   # (area, from, to) -> TPS timing
PACE = 0.8                          # a train in a berth runs at this share of line speed when its own is not known ...
PACE_SLOWEST = 0.25                 # ... and at no less than this share
STEP_SPEED = 20.0                   # metres a second a train in a berth is taken to run at when its speed is not known
STEP_SLOWEST, STEP_FASTEST = 4.0, 55.0   # ... and the speeds it is kept within (about 9 to 125 mph)
NEAR_PLAN = 15 * 60                 # seconds: the plan's train with this headcode, running within this of now


@dataclass
class LiveSpot:
    x: float
    y: float
    train: LiveTrain
    planned: Optional[int]          # the plan's route (net.routes index) with this headcode, running now
    heading: Optional[float] = None  # radians, the way it is going (from its timetable), None when not known
    plan: Any = None                # its timetable (rstools.livefeed.schedule.Plan), when Network Rail's is read
    speed: float = 0.0              # mph over the last berth it went through (train describer), 0 not known
    way_key: Optional[tuple] = None  # (area, from, to): the run between two berths' signals it is placed along ...
    way: Optional[List[Point]] = None   # ... that run ...
    gone: float = 0.0               # ... and how far along it (network units), for rstools.livefeed.motion
    how: str = ""                   # how it was placed: 'step' (between two berths' signals), 'signal' (at its
    #                                 berth's), 'timetable' (along its timetabled way), 'next' (toward its next
    #                                 reported place) or 'place' (where it was last reported)
    top: float = 0.0                # the fastest it may run there (network units a second: the line speed TPS gives
    #                                 along its berth's run), 0 not known


def colour(late: Optional[int]) -> str:
    return LATE_COLOURS[lateness_band(late)]


def late_text(late: Optional[int]) -> str:
    from rstools.naming import plural
    if late is None:
        return "Lateness not known yet"
    if late == 0:
        return "On time"
    return f"{plural(abs(late), 'minute')} {'late' if late > 0 else 'early'}"


def late_short(late: Optional[int]) -> str:
    """How late, short enough for a table's column: '3 min late', '1 min early', 'On time' ('' not known)."""
    if late is None:
        return ""
    if late == 0:
        return "On time"
    return f"{abs(late)} min {'late' if late > 0 else 'early'}"


def place_of(net, tip: str, stations: Optional[Dict[str, Tuple[str, float, float]]] = None) -> Optional[Point]:
    """A TIPLOC's place on the network: the plan's own, else the shipped station list's, else Network Rail's timing
    points (BPLAN), else where TPS's tracks put it (junctions, yards and sidings: where freight and other operators'
    trains are often last reported; None: not known)."""
    if not tip:
        return None
    if tip in net.places:
        return net.places[tip]
    if not net.north:
        return None
    if stations is None:
        from rstools.network import stations as station_list
        stations = station_list.load()
    from rstools.network.model import UNIT
    got = stations.get(tip)
    if got is not None:
        return got[1] / UNIT, (net.north - got[2]) / UNIT
    from rstools.network import places
    point = places.load().get(tip)
    if point is not None and (point.east or point.north):
        return point.east / UNIT, (net.north - point.north) / UNIT
    from rstools.network import tps
    grid = tps.grid_places().get(tip)               # (TPS: the junctions and yards BPLAN gives no good place)
    return (grid[0] / UNIT, (net.north - grid[1]) / UNIT) if grid is not None else None


_BY_HEADCODE: Dict[int, Tuple[Any, Dict[str, List[int]]]] = {}


def _headcodes(net) -> Dict[str, List[int]]:
    """The plan's trains by headcode (made once for a network: thousands of live trains look up each frame)."""
    got = _BY_HEADCODE.get(id(net))
    if got is None or got[0] is not net:
        index: Dict[str, List[int]] = {}
        for i, r in enumerate(net.routes):
            index.setdefault(getattr(r, "headcode", ""), []).append(i)
        _BY_HEADCODE.clear()
        got = _BY_HEADCODE[id(net)] = (net, index)
    return got[1]


def planned_index(net, headcode: str, t: float) -> Optional[int]:
    """The plan's train with this headcode running nearest the time t (seconds from midnight), if any."""
    best, best_gap = None, NEAR_PLAN + 1.0
    for i in _headcodes(net).get(headcode, ()):
        r = net.routes[i]
        gap = 0.0 if r.start <= t <= r.end else min(abs(t - r.start), abs(t - r.end))
        if gap < best_gap:
            best, best_gap = i, gap
    return best


def spots(net, trains: Sequence[LiveTrain], t: float,
          stations: Optional[Dict[str, Tuple[str, float, float]]] = None,
          berth_at: Optional[BerthAt] = None, berth_way: Optional[BerthWay] = None,
          now: Optional[float] = None, berth_time: Optional[BerthTime] = None,
          no_berth: Optional[set] = None, step: bool = True) -> List[LiveSpot]:
    """Where each live train is drawn: in its train describer berth, running from the signal it last passed toward
    the signal the berth is named after and stopping just before it (berth_at and berth_way, from TPS; `now` the
    feed's time, seconds since 1970; not `step`, or without berth_way, just before that signal), else at the place
    last reported (a train whose place is not known is left out). Trains waiting in one berth queue back from its
    signal along the run they came in by (where it is known: a signal's facing in TPS can be the wrong way round),
    else straight back against its facing. Trains in `no_berth` (by id) are put at their place, their berth's
    signal being taken to be matched wrongly."""
    now = time.time() if now is None else now
    at: Dict[str, List[LiveTrain]] = {}
    out: List[LiveSpot] = []
    in_berth: Dict[Tuple[str, str], int] = {}
    # (trains in one berth: the one that came in first is in front, so a train coming in later never pushes it back)
    for tr in sorted(trains, key=lambda x: (x.stepped or 0.0, x.headcode)):
        sig = (berth_at(tr.area, tr.berth) if berth_at is not None and tr.area and tr.berth and
               (no_berth is None or id(tr) not in no_berth) else None)
        if sig is not None:
            n = in_berth[(tr.area, tr.berth)] = in_berth.get((tr.area, tr.berth), -1) + 1
            back = BEHIND_SIGNAL + n * SPREAD * 0.5                  # (before the signal, the way trains come)
            x, y, h = _queued(tr, sig, back, berth_way)
            moving = _step_detail(tr, berth_way, now, berth_time) if n == 0 and step else None
            spot = LiveSpot(x, y, tr, planned_index(net, tr.headcode, t), h,
                            speed=step_speed(tr, berth_way, berth_time, now), how="signal")
            if moving is not None:
                spot.x, spot.y, spot.heading, spot.way_key, spot.way, spot.gone = moving
                spot.how = "step"
                spot.top = line_speed(tr, berth_time)
            out.append(spot)
        elif tr.tiploc:
            at.setdefault(tr.tiploc, []).append(tr)
    for tip, here in at.items():
        p = place_of(net, tip, stations)
        if p is None:
            continue
        for n, tr in enumerate(here):
            if n == 0:
                x, y = p
            else:                                         # (a ring round the place, then a wider one)
                ring, k = divmod(n - 1, 6)
                a = k * math.pi / 3 + ring * math.pi / 6
                x, y = p[0] + SPREAD * (ring + 1) * math.cos(a), p[1] + SPREAD * (ring + 1) * math.sin(a)
            out.append(LiveSpot(x, y, tr, planned_index(net, tr.headcode, t), how="place"))
    return out


def _queued(tr: LiveTrain, sig, back: float, berth_way: Optional[BerthWay]) -> Tuple[float, float, float]:
    """Where a train waiting `back` short of its berth's signal is (x, y, heading): along the run it came in by,
    else straight back against the signal's facing."""
    way = berth_way(tr.area, tr.came_from, tr.berth) if berth_way is not None and tr.came_from else None
    if way and len(way) > 1:
        total = sum(math.dist(p, q) for p, q in zip(way, way[1:]))
        if total > 0:
            from rstools.livefeed.position import along
            if back <= total:
                return along(way, (total - back) / total)
            x, y, h = along(way, 0.0)                    # (a queue longer than the run: on straight back from its
            over = back - total                          #  start, not all at one point)
            return x - over * math.cos(h), y - over * math.sin(h), h
    return sig[0] - back * math.cos(sig[2]), sig[1] - back * math.sin(sig[2]), sig[2]


SPEED_FRESH = 300.0                 # seconds: a berth step's speed is said for this long after it
FASTEST_MPH = 140.0                 # ... and never one faster than this (a berth matched to the wrong signal)


def step_speed(tr: LiveTrain, berth_way: Optional[BerthWay], berth_time: Optional[BerthTime] = None,
               now: Optional[float] = None) -> float:
    """How fast a train went through the berth before its last step (mph): the run between the two signals (TPS's
    distance where it times the step, else the map's) over how long it took; 0 when not known or stale."""
    from rstools.network.model import UNIT
    now = time.time() if now is None else now
    if berth_way is None or not tr.before or tr.step_secs <= 0 or now - tr.stepped > SPEED_FRESH:
        return 0.0
    timed = berth_time(tr.area, tr.before, tr.came_from) if berth_time is not None else None
    if timed and timed[0] and timed[0][-1] > 0:
        metres = timed[0][-1]
    else:
        way = berth_way(tr.area, tr.before, tr.came_from)
        metres = sum(math.dist(p, q) for p, q in zip(way, way[1:])) * UNIT if way else 0.0
    mph = metres / tr.step_secs * 3.6 / 1.609344
    return mph if 0 < mph <= FASTEST_MPH else 0.0


def line_speed(tr: LiveTrain, berth_time: Optional[BerthTime]) -> float:
    """The fastest line speed along the run to a train's berth's signal (network units a second; TPS's timing of
    it at line speed), 0 when not known."""
    timed = berth_time(tr.area, tr.came_from, tr.berth) if berth_time is not None and tr.came_from else None
    if not timed or len(timed[0]) < 2:
        return 0.0
    from rstools.network.model import UNIT
    dist, secs = timed
    return max(((b - a) / (t - s) for a, b, s, t in zip(dist, dist[1:], secs, secs[1:]) if t > s),
               default=0.0) / UNIT


def late_eased(clocks: Dict[str, Tuple[float, float]], key: str, t: float, want: float) -> float:
    """The time along a train's timetable to draw it at (`want`: t less its lateness): its timetable's clock runs on
    from the last placing's, a little slower or faster (LATE_RATE) until it is at `want`, so a train that is found a
    minute later than thought slows for a while instead of going back. clocks: key -> (t, time along) last placing."""
    was = clocks.get(key)
    caught_up = was is not None and abs(want - was[1] - (t - was[0])) <= 1e-6
    if was is None or caught_up or not 0.0 <= t - was[0] <= 60.0 or abs(want - was[1]) > LATE_RESET:
        got = want
    else:
        dt = t - was[0]
        gap = want - (was[1] + dt)                      # (ahead: hurry; behind: slow)
        change = math.copysign(max(abs(gap) / LATE_EASE_SECS, LATE_LEAST), gap)
        got = was[1] + dt * min(max(1.0 + change, LATE_RATE[0]), LATE_RATE[1])
        got = min(got, want) if gap > 0 else max(got, want)     # (never past it)
    if len(clocks) > CHOSEN_KEPT:
        clocks.clear()
    clocks[key] = (t, got)
    return got


def eased(d: float, most: float) -> float:
    """How far along a train is drawn when its pace would have taken it `d` along a run it may go `most` of: d
    itself until EASE_FROM of the way, then slowing, nearing `most` but never reaching it (a train that is slower
    than estimated creeps on instead of standing at the signal)."""
    if most <= 0.0:
        return 0.0
    if d <= EASE_FROM * most:
        return max(d, 0.0)
    rest = (1.0 - EASE_FROM) * most
    return most - rest * math.exp(-(d - EASE_FROM * most) / rest)


def _step_detail(tr: LiveTrain, berth_way: Optional[BerthWay], now: float,
                 berth_time: Optional[BerthTime] = None) -> Optional[Tuple[float, float, float, tuple,
                                                                          List[Point], float]]:
    """Where a train is between the signal it last passed and its berth's: as far along as it would have gone since
    it stepped, slowing as it nears the signal (eased: it is never drawn past BEHIND_SIGNAL short of it); with the
    run's key (area, from, to), the run and how far along it is. None when the run between the two is not known.
    Where TPS times the step (berth_time: its line speeds along the way), it runs at line speed slowed as much as it
    was over the berth before (PACE when not known); else at the speed it made over the berth before (STEP_SPEED
    when not known)."""
    from rstools.livefeed.position import along
    from rstools.network.model import UNIT
    if berth_way is None or not tr.came_from or not tr.stepped:
        return None
    way = berth_way(tr.area, tr.came_from, tr.berth)
    if not way:
        return None
    total = sum(math.dist(p, q) for p, q in zip(way, way[1:]))
    if total <= 0:
        return None
    key = (tr.area, tr.came_from, tr.berth)
    most = max(total - BEHIND_SIGNAL, 0.0)
    timed = berth_time(tr.area, tr.came_from, tr.berth) if berth_time is not None else None
    if timed and timed[0][-1] > 0 and timed[1][-1] > 0:
        pace = PACE
        if tr.before and tr.step_secs > 0 and berth_time is not None:
            was = berth_time(tr.area, tr.before, tr.came_from)
            if was and was[1][-1] > 0:
                pace = was[1][-1] / tr.step_secs            # (the last berth's time at line speed / its time)
        pace = min(max(pace, PACE_SLOWEST), 1.0)
        dist, secs = timed
        at = max(now - tr.stepped, 0.0) * pace              # (how long it has run, counted at line speed on TPS;
        #                                                     the way is shared out by TPS's distance, so the
        #                                                     map's own length of it does not change the pace)
        k = bisect.bisect_right(secs, at)
        if k >= len(secs):                                  # (past TPS's time for the run: on at its last speed)
            tail = (dist[-1] - dist[-2]) / max(secs[-1] - secs[-2], 1e-9) if len(secs) > 1 else 0.0
            d = dist[-1] + tail * (at - secs[-1])
        else:
            d = dist[k - 1] + (dist[k] - dist[k - 1]) * (at - secs[k - 1]) / (secs[k] - secs[k - 1])
        gone = eased(d / dist[-1] * total, most)
        return (*along(way, gone / total), key, way, gone)
    speed = STEP_SPEED
    if tr.before and tr.step_secs > 0:
        last = berth_way(tr.area, tr.before, tr.came_from)
        if last:
            speed = sum(math.dist(p, q) for p, q in zip(last, last[1:])) * UNIT / tr.step_secs
    speed = min(max(speed, STEP_SLOWEST), STEP_FASTEST)
    gone = eased(max(now - tr.stepped, 0.0) * speed / UNIT, most)
    return (*along(way, gone / total), key, way, gone)


def placed(net, trains: Sequence[LiveTrain], t: float, plans: Optional[Dict[str, Any]] = None, positioner=None,
           stations: Optional[Dict[str, Tuple[str, float, float]]] = None,
           berth_at: Optional[BerthAt] = None, berth_way: Optional[BerthWay] = None,
           now: Optional[float] = None, berth_time: Optional[BerthTime] = None,
           chosen: Optional[Dict[str, Tuple[str, str, bool]]] = None,
           clocks: Optional[Dict[str, Tuple[float, float]]] = None, smooth: bool = True) -> List[LiveSpot]:
    """Every live train on the map: in its train describer berth, just before the signal the berth is named after
    (berth_at, from TPS), where that is known; else, for a train whose timetable is known (plans by UID), where it
    would be now along its way given how late it is (rstools.livefeed.position); else at the place last reported
    (spots). A train's berth is not used when its signal is more than SNAP_REACH from where its timetable puts it,
    from its booked journey and from the place it was last reported at (_berth_fits: the berth is then taken to be
    matched to the wrong signal). That is decided once for each berth a train is in,
    when `chosen` is given (live key -> (area, berth, berth used), kept by the caller from placing to placing): its
    timetable's place moves on while the train waits in the berth, and decided afresh each time the train was drawn
    by its berth, then by its timetable, then by its berth again, kilometres apart. With `clocks` (live key -> (t,
    the time along its timetable then), kept by the caller too), a change in a train's lateness is taken up over
    about LATE_EASE_SECS (late_eased), so the train slows or hurries rather than leaping a minute's running.

    Not `smooth`: each train is drawn only where it was last reported, moving when the next report comes: just
    before its berth's signal (its timetable is used only to tell a berth matched to the wrong signal), else at
    the place last reported; never estimated along its way."""
    out: List[LiveSpot] = []
    rest: List[LiveTrain] = []
    away: set = set()
    newest: Dict[str, LiveTrain] = {}                # (one train heard of twice, as when a train describer's old
    best: Dict[str, Tuple[bool, float]] = {}         #  record of it lingers: only one placed by its timetable, the
    for tr in trains:                                #  newest of those in a berth whose signal is known, else the
        if tr.uid and not tr.cancelled:              #  newest; else the two are drawn one on the other)
            rank = (berth_at is not None and bool(tr.area and tr.berth) and berth_at(tr.area, tr.berth) is not None,
                    tr.seen)
            if tr.uid not in best or rank > best[tr.uid]:
                newest[tr.uid], best[tr.uid] = tr, rank
    for tr in trains:
        if tr.cancelled:
            continue
        plan = as_run(plans.get(tr.uid), tr) if plans and tr.uid else None
        sig = berth_at(tr.area, tr.berth) if berth_at is not None and tr.area and tr.berth else None
        fix = None
        if plan is not None and newest.get(tr.uid) is not tr:
            rest.append(tr)                 # (another record of a train: where it was reported, if anywhere, not at
            away.add(id(tr))                #  a berth of its own)
            continue
        if plan is not None and positioner is not None and not tr.off_route and (smooth or sig is not None):
            along_at = t - (tr.late or 0) * 60
            if clocks is not None and smooth:
                along_at = late_eased(clocks, live_key(tr), t, along_at)
            fix = positioner.fix(plan, along_at)
        if smooth and fix is None and sig is None and positioner is not None:
            fix = positioner.fix(next_leg(tr, t), t) if tr.next_tiploc and tr.next_secs > 0 else None
            if fix is not None:
                out.append(LiveSpot(fix.x, fix.y, tr, planned_index(net, tr.headcode, t), fix.heading, plan,
                                    way_key=fix.way_key, way=fix.way, gone=fix.gone, how="next"))
                continue
        if fix is None:
            rest.append(tr)                 # (with no timetable: in its berth, or at its place: spots)
            continue
        use = False
        if sig is not None:
            key = live_key(tr)
            was = chosen.get(key) if chosen is not None else None
            if was is not None and was[0] == tr.area and was[1] == tr.berth:
                use = was[2]
            else:
                use = _berth_fits(net, tr, plan, positioner, fix, sig, stations)
                if chosen is not None:
                    if len(chosen) > CHOSEN_KEPT:
                        chosen.clear()
                    chosen[key] = (tr.area, tr.berth, use)
        if use or not smooth:
            rest.append(tr)                 # (in its berth, or at the place reported: spots)
            if not use:
                away.add(id(tr))
            continue
        out.append(LiveSpot(fix.x, fix.y, tr, planned_index(net, tr.headcode, t), fix.heading, plan,
                            way_key=fix.way_key, way=fix.way, gone=fix.gone, how="timetable"))
    for s in spots(net, rest, t, stations, berth_at, berth_way, now, berth_time, away, step=smooth):
        s.plan = as_run(plans.get(s.train.uid), s.train) if plans and s.train.uid else None
        on_rails = getattr(positioner, "on_rails", None)
        if s.how == "place" and on_rails is not None:     # (at its place: on the nearest track, not beside it)
            s.x, s.y = on_rails((s.x, s.y))
        out.append(s)
    return out


def _berth_fits(net, tr: LiveTrain, plan, positioner, fix, sig, stations=None) -> bool:
    """Whether a train's berth is used to place it, its timetable having it elsewhere: its berth's signal is within
    SNAP_REACH of where its timetable has it now, of its booked journey (a train running early or late, its
    lateness not yet reported) or of the place it was last reported at. Else the berth is taken to be matched to
    the wrong signal (or the train to the wrong timetable's train of its headcode, far away)."""
    if math.dist((fix.x, fix.y), sig[:2]) <= SNAP_REACH:
        return True
    near = getattr(positioner, "near_route", None)
    if near is not None and plan is not None and near(plan, sig[:2], SNAP_REACH):
        return True
    here = place_of(net, tr.tiploc, stations) if tr.tiploc else None
    return here is not None and math.dist(here, sig[:2]) <= SNAP_REACH


_AS_RUN: Dict[Tuple, Any] = {}
AS_RUN_KEPT = 20000                 # timetables as run kept made (let go all at once past this)


_CALLS_AT: Dict[int, Tuple[Any, Dict[str, List[Tuple[str, str]]]]] = {}


def _calls_at(plan) -> Dict[str, List[Tuple[str, str]]]:
    """A timetable's (platform, line) at each of its places, worked out once."""
    got = _CALLS_AT.get(id(plan))
    if got is None or got[0] is not plan:
        index: Dict[str, List[Tuple[str, str]]] = {}
        for c in plan.calls:
            index.setdefault(c.tiploc, []).append((c.platform, c.line))
        if len(_CALLS_AT) >= AS_RUN_KEPT:
            _CALLS_AT.clear()
        got = _CALLS_AT[id(plan)] = (plan, index)
    return got[1]


def as_run(plan, tr: LiveTrain):
    """A train's timetable as it is really running: starting where TRUST said it now starts (a change of origin or
    reinstatement), ending where it was cancelled en route, calling where TRUST moved its calls to (changes of
    location), and at the place it was last
    reported, on the platform and line it was reported on there (TRUST, or SMART's for its berth step) when they
    differ from the timetable's. The timetable itself when nothing differs (None stays None)."""
    calls = getattr(plan, "calls", None)
    if calls is None or not (tr.origin or tr.cut_at or tr.swaps or (tr.tiploc and (tr.platform or tr.line))):
        return plan                                     # (nothing to change: most trains, every frame)
    if not (tr.origin or tr.cut_at or tr.swaps):        # (only its platform or line: the same as booked, mostly)
        booked = _calls_at(plan).get(tr.tiploc, ())
        if all((not tr.platform or tr.platform == p) and (not tr.line or tr.line == ln) for p, ln in booked):
            return plan
    swaps = dict(tr.swaps)
    start = 0
    if tr.origin:
        start = next((i for i, c in enumerate(calls) if swaps.get(c.tiploc, c.tiploc) == tr.origin), 0)
        start = start if start < len(calls) - 1 else 0
    end = len(calls)
    if tr.cut_at:
        tips = [swaps.get(c.tiploc, c.tiploc) for c in calls]
        end = next((i + 1 for i in range(start, len(calls)) if tips[i] == tr.cut_at), end)
        end = end if end - start >= 2 else len(calls)
    here, plat, line = tr.tiploc, tr.platform, tr.line
    moved = here and (plat or line) and any(
        swaps.get(c.tiploc, c.tiploc) == here and ((plat and plat != c.platform) or (line and line != c.line))
        for c in calls)
    if not (start or end < len(calls) or moved or any(c.tiploc in swaps for c in calls)):
        return plan
    key = (id(plan), start, end, tr.swaps, here if moved else "", plat if moved else "", line if moved else "")
    got = _AS_RUN.get(key)
    if got is not None and got[0] is plan:
        return got[1]
    from dataclasses import replace
    out = []
    for c in calls[start:end]:
        tip = swaps.get(c.tiploc, c.tiploc)
        if moved and tip == here:
            out.append(replace(c, tiploc=tip, platform=plat or c.platform, line=line or c.line,
                               path=line or c.path))
        elif tip != c.tiploc:
            out.append(replace(c, tiploc=tip))
        else:
            out.append(c)
    run = replace(plan, calls=out)
    if len(_AS_RUN) >= AS_RUN_KEPT:
        _AS_RUN.clear()
    _AS_RUN[key] = (plan, run)
    return run


def next_leg(tr: LiveTrain, t: float):
    """A train with no timetable as a timetable of one leg, from where TRUST last had it leave or pass to where
    TRUST expects it next, taking the running time TRUST gives (t: the map's clock, seconds from midnight)."""
    from rstools.livefeed.schedule import Call, Plan
    lt = time.localtime(tr.at_place())
    left = lt.tm_hour * 3600 + lt.tm_min * 60 + lt.tm_sec
    if left > t + 43200:                                    # (it left before midnight)
        left -= 86400
    return Plan("", tr.headcode, "", calls=[Call(tr.tiploc, None, left, None),
                                            Call(tr.next_tiploc, int(left + tr.next_secs), None, None)])


MATCH_BEFORE, MATCH_AFTER = 1800, 900  # seconds: a timetable counts from this before its start to this after its end


def by_headcode(plans: Dict[str, Any]) -> Dict[str, List[Any]]:
    """The day's timetables by headcode (for finding a train's own when its activation was not heard)."""
    out: Dict[str, List[Any]] = {}
    for p in plans.values():
        out.setdefault(p.headcode.upper(), []).append(p)
    return out




def shifted(plan, by: int):
    """A timetable with every time moved by `by` seconds (a copy; None stays None)."""
    from dataclasses import replace

    def move(v: Optional[int]) -> Optional[int]:
        return None if v is None else v + by
    return replace(plan, calls=[replace(c, arr=move(c.arr), dep=move(c.dep), passes=move(c.passes))
                                for c in plan.calls])


def carried_over(plans: Dict[str, Any], t: float) -> Dict[str, Any]:
    """The day before's timetables (by UID, times on that day's clock) still running after midnight, moved a day
    back so they read against the new day's clock (t: seconds from the new day's midnight, which the map's clock
    starts again from): only those that, so moved, end no more than MATCH_AFTER before t."""
    return {uid: shifted(p, -DAY) for uid, p in plans.items() if p.calls and p.end - DAY + MATCH_AFTER >= t}


def past_midnight(plans: List[Any]) -> List[Any]:
    """The day's timetables that carried_over can still want after midnight."""
    return [p for p in plans if p.calls and p.end + MATCH_AFTER >= DAY]


def add_plans(plans: Dict[str, Any], carried: Iterable[str], waiting: Dict[str, Any],
              new: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """(timetables to use, timetables waiting) with the new day's timetables `new` added: one whose UID is a train
    carried over from the day before (still running, `carried`) waits until that train ends (let_go). New dicts:
    the ones given are left as they are (another thread may be reading them)."""
    carried = set(carried)
    keep = {uid: p for uid, p in new.items() if uid not in carried}
    return {**plans, **keep}, {**waiting, **{uid: p for uid, p in new.items() if uid in carried}}


def let_go(plans: Dict[str, Any], carried: Iterable[str], waiting: Dict[str, Any], t: float):
    """(plans, carried, waiting) once the trains carried over from the day before that have ended (by more than
    MATCH_AFTER, at t) are let go, each replaced by the new day's timetable of its UID if one waits. The ones given
    when nothing has ended; else new dicts and set."""
    carried = set(carried)
    done = {uid for uid in carried if uid not in plans or plans[uid].end + MATCH_AFTER < t}
    if not done:
        return plans, carried, waiting
    out = {uid: p for uid, p in plans.items() if uid not in done}
    out.update({uid: waiting[uid] for uid in done if uid in waiting})
    return out, carried - done, {uid: p for uid, p in waiting.items() if uid not in done}


def match_plan(tr: LiveTrain, index: Dict[str, List[Any]], t: float,
               stanox_of: Callable[[str], str] = lambda tip: "") -> Optional[Any]:
    """A live train's timetable when Network Rail's activation of it was not heard (it was called before Live was
    on): one with its headcode running now, allowing for its lateness; of several, the one calling where it was last
    reported, then the one starting where its TRUST ID says (its first two digits are its origin's STANOX's), then
    the nearest in time. None when no timetable fits."""
    got = index.get(tr.headcode.upper(), [])
    when = t - (tr.late or 0) * 60
    fit = [p for p in got if p.start - MATCH_BEFORE <= when <= p.end + MATCH_AFTER]
    if not fit:
        return None
    origin = tr.train_id[:2] if len(tr.train_id) >= 6 else ""

    def score(p) -> Tuple[int, int, float]:
        here = 0 if tr.tiploc and any(c.tiploc == tr.tiploc for c in p.calls) else 1
        start = 0 if origin and p.calls and (stanox_of(p.calls[0].tiploc) or "").startswith(origin) else 1
        gap = 0.0 if p.start <= when <= p.end else min(abs(when - p.start), abs(when - p.end))
        return here, start, gap
    return min(fit, key=score)


def journey(plan, reports: Sequence, names: Callable[[str], str] = lambda s: s,
            clock: Callable[[int], str] = str) -> List[Tuple[str, str, str, str, str]]:
    """A train's whole journey for its panel: (place, platform, planned, actual, late) for each timing point, the
    real times from its TRUST reports (rstools.livefeed.model.Movement) where it has passed."""
    by_place: Dict[str, List] = {}
    for m in reports:
        by_place.setdefault(m.tiploc, []).append(m)
    rows = []
    for c in plan.calls:
        if c.passes is not None:
            planned = f"pass {clock(c.passes)}"
        elif c.arr is not None and c.dep is not None:
            planned = f"{clock(c.arr)} – {clock(c.dep)}"
        else:
            planned = clock(c.at)
        actual = late = ""
        got = by_place.get(c.tiploc, [])
        if got:
            m = next((x for x in got if x.event == "departure"), got[-1])
            lt = time.localtime(m.actual)
            actual = f"{lt.tm_hour:02d}:{lt.tm_min:02d}"
            late = late_short(m.late)
        rows.append((names(c.tiploc), c.platform, planned, actual, late))
    return rows


def operator_colour(code: str, service: str = "") -> str:
    """The train's operator's colour (rstools.trackmap.operators: a 'ZZ' train's company by its service code)."""
    from rstools.trackmap.operators import key_colour, operator_key
    return key_colour(operator_key(code, service))


def operator_name(code: str, service: str = "") -> str:
    from rstools.trackmap.operators import key_name, operator_key
    return key_name(operator_key(code, service))


def _service_text(plan) -> str:
    """'Service 24747000: LONDON - BRIGHTON (SOUTHERN)' from Network Rail's train service codes ('' with no code)."""
    code = getattr(plan, "service", "")
    if not code:
        return ""
    from rstools.livefeed.servicecodes import service_text
    return service_text(code)


def _how(tr: LiveTrain) -> List[str]:
    """What else TRUST says of the way a train is running, in words."""
    out = []
    if tr.off_route:
        out.append("Off its timetabled route (diverted)")
    if tr.direction:
        out.append(f"Running in the {tr.direction} direction")
    return out


def next_stop(plan, tr: LiveTrain) -> Optional[Tuple[str, int, Optional[int]]]:
    """Where a real train calls next and when: (TIPLOC, the time it is booked, the time expected from how late it
    was last reported, None when not known), after the place it was last at (its first stop when it is at none of
    its journey's places); None at its last stop or without its timetable."""
    calls = getattr(plan, "calls", None)
    if not calls:
        return None
    here = None
    if tr.tiploc:
        here = next((i for i in range(len(calls) - 1, -1, -1) if calls[i].tiploc == tr.tiploc), None)
    for c in calls[0 if here is None else here + 1:]:     # (at a stop, standing or leaving: the one after it)
        if c.passes is None and (c.arr is not None or c.dep is not None):
            due = c.arr if c.arr is not None else c.at
            return c.tiploc, due, (due + tr.late * 60 if tr.late is not None else None)
    return None


def next_text(plan, tr: LiveTrain, names: Callable[[str], str], clock: Callable[[int], str]) -> str:
    """'Next stop Gatwick Airport at 19:05, expected 19:08' (the expected time only when it differs); '' none."""
    got = next_stop(plan, tr)
    if got is None:
        return ""
    tip, due, expected = got
    text = f"Next stop {names(tip)} at {clock(due)}"
    if expected is not None and clock(expected) != clock(due):
        text += f", expected {clock(expected)}"
    return text


def summary(spot: LiveSpot, names: Callable[[str], str] = lambda s: s,
            clock: Callable[[int], str] = str) -> Tuple[str, List[str], Optional[int]]:
    """The panel's title, its lines in words, and the journey row it is at or last passed (None when not known),
    for a real train."""
    tr, plan = spot.train, spot.plan
    lines: List[str] = []
    if plan is not None and plan.calls:
        title = (f"{tr.headcode} {names(plan.calls[0].tiploc)} {clock(plan.start)} to "
                 f"{names(plan.calls[-1].tiploc)}")
        lines.append(operator_name(plan.operator, getattr(plan, "service", ""))
                     + (" (short-notice train)" if plan.short_notice else ""))
        service = _service_text(plan)
        if service:
            lines.append(service)
        stock = stock_text(plan)
        if stock:
            lines.append(stock + " (Network Rail's timetable)")
    else:
        title = f"{tr.headcode} (live)"
        lines.append("Network Rail's timetable for this train is not read yet.")
    lines.append(late_text(tr.late))
    coming = next_text(plan, tr, names, clock) if plan is not None and not tr.ended else ""
    if coming:
        lines.append(coming)
    lines += _how(tr)
    if tr.tiploc:
        verb = {"arrival": "Arrived at", "departure": "Left", "pass": "Passed"}.get(tr.event, "Last seen at")
        heard = time.localtime(tr.at_place())
        lines.append(f"{verb} {names(tr.tiploc)}" + (f", platform {tr.platform}" if tr.platform else "")
                     + f" at {heard.tm_hour:02d}:{heard.tm_min:02d}")
    if tr.berth:
        lines.append(f"Signal berth {tr.area} {tr.berth}")
    at = None
    if plan is not None and tr.tiploc:
        at = next((i for i in range(len(plan.calls) - 1, -1, -1) if plan.calls[i].tiploc == tr.tiploc), None)
    return title, lines, at


def at_point(found: Sequence[LiveSpot], point: Point, reach: float) -> Optional[LiveSpot]:
    best, best_d = None, reach
    for s in found:
        d = math.hypot(s.x - point[0], s.y - point[1])
        if d <= best_d:
            best, best_d = s, d
    return best


def card(spot: LiveSpot, net, names: Callable[[str], str] = lambda s: s,
         clock: Callable[[int], str] = str) -> List[Tuple[str, str]]:
    """The hover card of a live train: (text, kind) rows, kind 'title' or ''."""
    tr = spot.train
    rows: List[Tuple[str, str]] = [(f"{tr.headcode} (live)", "title")]
    place = names(tr.tiploc) if tr.tiploc else ""
    verb = {"arrival": "Arrived at", "departure": "Left", "pass": "Passed"}.get(tr.event, "At")
    if place:
        rows.append((f"{verb} {place}" + (f", platform {tr.platform}" if tr.platform else ""), ""))
    if tr.berth:
        rows.append((f"Berth {tr.area} {tr.berth}", ""))
    rows.append((late_text(tr.late), ""))
    coming = next_text(spot.plan, tr, names, clock) if spot.plan is not None and not tr.ended else ""
    if coming:
        rows.append((coming, ""))
    service = _service_text(spot.plan) if spot.plan is not None else ""
    if service:
        rows.append((service, ""))
    stock = stock_text(spot.plan) if spot.plan is not None else ""
    if stock:
        rows.append((stock, ""))
    if spot.speed > 0:
        from rstools.network.model import speed_row
        rows.append(speed_row(spot.speed, spot.x, spot.y, getattr(net, "north", 0.0), "Speed over the last berth"))
    rows += [(text, "") for text in _how(tr)]
    heard = time.localtime(tr.seen)
    rows.append((f"Last heard of at {heard.tm_hour:02d}:{heard.tm_min:02d}", ""))
    if spot.planned is not None:
        r = net.routes[spot.planned]
        pts = r.points
        if pts:
            rows.append((f"Planned: {pts[0].name} {clock(r.start)} to {pts[-1].name} {clock(r.end)}", ""))
    return rows


def find_live(trains: Iterable[LiveTrain], text: str) -> List[LiveTrain]:
    """The real trains Find's words name: by headcode ('2C08') or TRUST train ID, the one heard of last first (a
    headcode may be shown by more than one train in Great Britain)."""
    want = (text or "").replace(" ", "").upper()
    if not want:
        return []
    got = [t for t in trains if t.headcode.upper() == want or (t.train_id or "").upper() == want]
    return sorted(got, key=lambda t: -t.seen)


def live_headcodes(spots: Sequence[LiveSpot]) -> List[str]:
    """Every real train's headcode, once each, for Find's suggestions."""
    return sorted({s.train.headcode for s in spots if s.train.headcode})


def page_signals() -> List[Tuple[str, int, Dict[str, Any]]]:
    """Every kept track diagram page's signals by what a berth may call them (signs.signal_index), as (map name,
    page index, index); the books' overview pages left out. About a second for seven books: made once, in a helper
    thread, so the pages showing a train's berth are found at once (berth_pages)."""
    from rstools.trackmap.engine import overview
    from rstools.trackmap.pdfmap import TrackMapError, load_map, stored_maps
    from rstools.trackmap.signs import signal_index
    out: List[Tuple[str, int, Dict[str, Any]]] = []
    for name in stored_maps():
        try:
            pages = load_map(name)
        except TrackMapError:
            continue
        for p in pages:
            if not overview(p):
                index = signal_index(p)
                if index:
                    out.append((name, p.index, index))
    return out


def berth_pages(pages: Sequence[Tuple[str, int, Dict[str, Any]]], area: str, berth: str, plates
                ) -> List[Tuple[str, int]]:
    """The pages (map name, page index) of page_signals that draw the signal a berth is named after."""
    return [(name, index) for name, index, signals in pages
            if berth_signal(signals, area, berth, plates) is not None]


def berth_signal(index: Dict, area: str, berth: str, plates=None, plated: bool = False):
    """The signal on a track diagram page a berth is named after (rstools.trackmap.signs.Sign), or None; `index` is
    the page's signs.signal_index. `plates` (tps.BerthSignals) gives the berth's own signal plate (berth 0273 in
    area TB is T273): the page must write that plate. A berth TPS does not know is matched by its number only with
    the plate letters its area uses (a number alone is in many areas: 0273 in any of them is not Three Bridges'
    T273). With no plates (TPS not read yet) nothing is matched. `plated`: `berth` is the plate a signalling
    table names (sclass.plate_of): one with its letters is the page's signal of that plate."""
    if plates is None:
        return None
    from rstools.network.tps import plate
    berth = (berth or "").strip().upper()
    got = plate(berth)
    if got is None:
        return None
    if plated and got[0] and berth in index:
        return index[berth]
    sg = plates.find(area, berth, True) if plated else plates.find(area, berth)
    if sg is not None:
        return index.get(sg.name.replace(" ", "").upper())
    if plated and got[0]:
        return None
    for letters in sorted(plates.prefixes.get(area, ())):
        hit = index.get(f"{letters}{got[1]}{got[2]}")
        if hit is not None:
            return hit
    return None


def now_on_the_day(at: Optional[float] = None) -> Tuple[int, int]:
    """(seconds since this PC's midnight, weekday with Monday 0): where the map's clock goes for Live."""
    lt = time.localtime(at if at is not None else time.time())
    return lt.tm_hour * 3600 + lt.tm_min * 60 + lt.tm_sec, lt.tm_wday


# ------------------------------------------------------------------------------------------- signalling (S-class)
SIGNAL_COLOURS = ("#C0392B", "#2E8B57")     # a learned signal on (at danger), off (cleared)
TRACK_COLOUR = "#D0453A"                    # an occupied track circuit
TRACK_REACH = 25.0                          # page points of track either side of a signal shown occupied


@dataclass
class SignalMark:
    """A learned signal, or an occupied track circuit ('track'), where it is drawn: on a track diagram page at the
    signal its berth is named after (`sign`), or on the network (x, y) at that signal (TPS) or the place SMART gives
    its berth."""
    kind: str
    area: str
    berth: str
    bits: list                              # its rstools.livefeed.sclass.BitState
    x: float = 0.0
    y: float = 0.0
    sign: Any = None
    plate: str = ""                         # the signal's plate, where a signalling table names it (TW103)
    where: str = ""                         # how its place was found, when it is not the signal's own (for its card)

    @property
    def off(self) -> bool:
        from rstools.livefeed.sclass import is_off
        return is_off(self.bits) if self.kind == "signal" else any(b.on for b in self.bits)

    @property
    def name(self) -> str:
        return self.sign.text if self.sign is not None else f"{self.plate or self.berth} ({self.area})"


def page_signalling(index: Dict, states: Sequence, plates=None) -> List[SignalMark]:
    """The learned signals on a page (`index`: its signs.signal_index), and its occupied track circuits, each at the
    signal its berth is named after (berth_signal, with `plates`)."""
    from rstools.livefeed.sclass import plate_of, signals_by_berth, tracks_by_berth
    out: List[SignalMark] = []
    for kind, groups in (("signal", signals_by_berth(states)), ("track", tracks_by_berth(states))):
        for (area, berth), bits in sorted(groups.items()):
            if kind == "track" and not any(b.on for b in bits):
                continue
            named = plate_of(bits) if kind == "signal" else ""
            sign = (berth_signal(index, area, named, plates, plated=True) if named else
                    berth_signal(index, area, berth, plates))
            if sign is not None:
                out.append(SignalMark(kind, area, berth, bits, sign.on[0], sign.on[1], sign, named))
    return out


def track_near(page, at: Point, reach: float = TRACK_REACH) -> List[Point]:
    """The stretch of the page's track nearest `at` (a signal's place on it) within `reach` page points of it, for
    showing its track circuit occupied ([] when no track is near)."""
    best, best_d = None, reach
    for t in page.tracks:
        if t.kind == "points":
            continue
        for a, b in zip(t.pts, t.pts[1:]):
            d = _to_segment(at, a, b)
            if d < best_d:
                best, best_d = t.pts, d
    if best is None:
        return []
    out: List[Point] = []
    for a, b in zip(best, best[1:]):
        n = max(1, int(math.dist(a, b) / 2.0))
        for i in range(n + 1):
            p = (a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)
            if math.dist(p, at) <= reach:
                if not out or out[-1] != p:
                    out.append(p)
            elif out:
                return out
    return out


def _to_segment(p: Point, a: Point, b: Point) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    u = 0.0 if n == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n))
    return math.dist(p, (a[0] + u * dx, a[1] + u * dy))


def network_signalling(net, states: Sequence, ref, signals: bool = True, tracks: bool = False,
                       stations: Optional[Dict[str, Tuple[str, float, float]]] = None,
                       berth_at: Optional[Callable[..., Optional[Tuple[float, float, float]]]] = None,
                       links: Optional[Dict[str, Iterable[Tuple[str, str]]]] = None) -> List[SignalMark]:
    """The learned signals (and occupied track circuits) on the network: at the signal each berth is named after
    (berth_at, from TPS; a track circuit just before it), or a signalling table's signal at its plate (berth_at
    with plated), else in a small ring round the place SMART gives the berth, else (a table's signal) between the
    placed signals numbered either side of it (`between_numbers`), else along the berth steps trains make (`links`,
    area -> (from, to): `along_steps`). Berths none of these place are left out. Each placed any way but at its own
    signal is then put on the nearest shipped track (`on_track`), so none floats beside the railway."""
    from rstools.livefeed.sclass import plate_of, signals_by_berth, tracks_by_berth
    at: Dict[str, List[SignalMark]] = {}
    out_now: List[SignalMark] = []
    unplaced: List[SignalMark] = []
    anchors: Dict[Tuple[str, str], Tuple[float, float, Optional[float]]] = {}
    groups = []
    if signals:
        groups.append(("signal", signals_by_berth(states)))
    if tracks:
        groups.append(("track", tracks_by_berth(states)))
    for kind, got in groups:
        for (area, berth), bits in sorted(got.items()):
            if kind == "track" and not any(b.on for b in bits):
                continue
            named = plate_of(bits) if kind == "signal" else ""
            sig = None if berth_at is None else berth_at(area, named, True) if named else berth_at(area, berth)
            if sig is not None:
                back = BEHIND_SIGNAL if kind == "track" else 0.0
                out_now.append(SignalMark(kind, area, berth, bits, sig[0] - back * math.cos(sig[2]),
                                          sig[1] - back * math.sin(sig[2]), plate=named))
                anchors.setdefault((area, berth), (sig[0], sig[1], sig[2] or None))
                continue
            stanox = ref.berths.get((area, berth)) or ref.berths.get((area, berth.zfill(4)), "") if ref else ""
            tip = ref.tiploc(stanox) if stanox else ""
            if tip:
                at.setdefault(tip, []).append(SignalMark(kind, area, berth, bits, plate=named,
                                                         where="Placed near its berth's timing point"))
            else:
                unplaced.append(SignalMark(kind, area, berth, bits, plate=named))
    between = between_numbers([m for m in unplaced if m.plate], out_now)
    for m in between:
        anchors.setdefault((m.area, m.berth), (m.x, m.y, None))
    left = [m for m in unplaced if m not in between]
    out: List[SignalMark] = out_now + between
    if links and berth_at is not None:
        stepped = along_steps(left, anchors, links, berth_at)
        out += stepped
        left = [m for m in left if m not in stepped]
        out += between_numbers([m for m in left if m.plate], [m for m in out if m.kind == "signal"])
    for tip, here in sorted(at.items()):
        p = place_of(net, tip, stations)
        if p is None:
            continue
        for n, m in enumerate(here):
            a = n * 2 * math.pi / max(len(here), 6)
            m.x, m.y = p[0] + SPREAD * 0.7 * math.cos(a), p[1] + SPREAD * 0.7 * math.sin(a)
            out.append(m)
    exact = {id(m) for m in out_now}
    on_track(net, [m for m in out if id(m) not in exact])
    return out


def on_track(net, marks: Sequence[SignalMark]) -> Sequence[SignalMark]:
    """The marks moved onto the nearest shipped track (within position.SNAP_REACH; one further off stays where it
    is): a ring round a timing point, a place between two numbered signals or past the last one is worked out
    across country, so it can lie off the railway."""
    from rstools.livefeed import position
    snap = position.snapper(net) if marks else None
    if snap is not None:
        for m in marks:
            got = snap((m.x, m.y))
            if got is not None:
                m.x, m.y = got
    return marks


STEP_HOPS = 6                               # berths searched each way along the steps trains make, for...
HOP_MOST = 15.0                             # ... a place between two placed ones at most this far apart a step on
                                            # average (network units: 1.5 km)
PAST_HOP = 5.0                              # a berth placed on one side only is put this far past it a step (500 m)
PAST_HOPS = 2                               # ... when it is at most this many steps away and its signal's way known


def along_steps(unplaced: Sequence[SignalMark], anchors: Dict[Tuple[str, str], Tuple[float, float, Optional[float]]],
                links: Dict[str, Iterable[Tuple[str, str]]],
                berth_at: Callable[..., Optional[Tuple[float, float, float]]]) -> List[SignalMark]:
    """Signals and track circuits whose berth has no place of its own, put where the trains stepping through it say:
    between the nearest placed berths trains step to it from and on to from it (within STEP_HOPS steps each way,
    at its share of the steps between them), else, with only one side placed, a little past that berth's signal
    the way trains pass it. `anchors` are the berths already placed ((x, y, heading or None) by (area, berth)), and
    any other berth whose signal berth_at finds. A berth placed so becomes an anchor for the next. A table's signal
    is looked for by its number as a berth too (berth 0103 for S103). Their cards say how each was placed."""
    places: Dict[Tuple[str, str], Optional[Tuple[float, float, Optional[float]]]] = dict(anchors)

    def place(area: str, berth: str) -> Optional[Tuple[float, float, Optional[float]]]:
        key = (area, berth)
        if key not in places:
            sig = berth_at(area, berth)
            places[key] = None if sig is None else (sig[0], sig[1], sig[2] or None)
        return places[key]
    graph: Dict[str, Tuple[Dict[str, List[str]], Dict[str, List[str]]]] = {}

    def ways(area: str) -> Tuple[Dict[str, List[str]], Dict[str, List[str]]]:
        if area not in graph:
            back: Dict[str, List[str]] = {}
            ahead: Dict[str, List[str]] = {}
            for a, b in sorted(links.get(area, ())):
                if a and b and a != b:
                    ahead.setdefault(a, []).append(b)
                    back.setdefault(b, []).append(a)
            graph[area] = (back, ahead)
        return graph[area]

    def nearest(area: str, berth: str, step: Dict[str, List[str]]
                ) -> Optional[Tuple[int, Tuple[float, float, Optional[float]], str]]:
        seen, frontier = {berth}, [berth]
        for hop in range(1, STEP_HOPS + 1):
            nxt = []
            for x in frontier:
                for y in step.get(x, ()):
                    if y in seen:
                        continue
                    seen.add(y)
                    got = place(area, y)
                    if got is not None:
                        return hop, got, y
                    nxt.append(y)
            frontier = nxt
        return None
    out: List[SignalMark] = []
    todo = list(unplaced)
    for _pass in range(3):                          # (each placed berth can help place the next)
        left = []
        for m in todo:
            back, ahead = ways(m.area)
            names = [m.berth] + ([m.berth.zfill(4)] if m.plate and m.berth.isdecimal() else [])
            berth = next((b for b in names if b in back or b in ahead), "")
            behind = nearest(m.area, berth, back) if berth else None
            before = nearest(m.area, berth, ahead) if berth else None
            if behind and before:
                (hb, pb, nb), (ha, pa, na) = behind, before
                if math.hypot(pa[0] - pb[0], pa[1] - pb[1]) <= HOP_MOST * (hb + ha):
                    f = hb / (hb + ha)
                    m.x, m.y = pb[0] + (pa[0] - pb[0]) * f, pb[1] + (pa[1] - pb[1]) * f
                    m.where = f"Placed between berths {nb} and {na} (trains pass through it between them)"
                    out.append(m)
                    places[(m.area, berth)] = places[(m.area, m.berth)] = (m.x, m.y, None)
                    continue
            one = behind or before
            if _pass == 2 and one is not None and not (behind and before):
                hop, (x, y, heading), near = one
                if heading is not None and hop <= PAST_HOPS:
                    d = PAST_HOP * hop * (1 if behind else -1)
                    m.x, m.y = x + d * math.cos(heading), y + d * math.sin(heading)
                    m.where = (f"Placed just past berth {near}'s signal" if behind else
                               f"Placed just before berth {near}'s signal")
                    out.append(m)
                    continue
            left.append(m)
        todo = left
    return out


NEIGHBOUR_NUMBERS = 8                       # a signal is placed between signals numbered this near it either side...
NEIGHBOURS_APART = 30.0                     # ... when those two are this near each other (network units of 100 m)


def between_numbers(unplaced: Sequence[SignalMark], placed: Sequence[SignalMark]) -> List[SignalMark]:
    """Signals of a signalling table found neither in TPS nor SMART, each put halfway between the placed signals of
    its area and plate letters numbered nearest below and above it (within NEIGHBOUR_NUMBERS, of the same odd or even
    number, so the same way: consecutive signals of a line are numbered so), when those two are near each other.
    Their cards say so."""
    from rstools.network.tps import plate
    by: Dict[Tuple[str, str], Dict[int, SignalMark]] = {}
    for m in placed:
        got = plate(m.plate or m.berth) if m.kind == "signal" else None
        if got is not None:
            by.setdefault((m.area, got[0]), {}).setdefault(got[1], m)
    out: List[SignalMark] = []
    for m in unplaced:
        got = plate(m.plate)
        if got is None:
            continue
        here = by.get((m.area, got[0]), {})
        below = next((here[n] for n in range(got[1] - 2, got[1] - NEIGHBOUR_NUMBERS - 1, -2) if n in here), None)
        above = next((here[n] for n in range(got[1] + 2, got[1] + NEIGHBOUR_NUMBERS + 1, 2) if n in here), None)
        if below is None or above is None or math.hypot(below.x - above.x, below.y - above.y) > NEIGHBOURS_APART:
            continue
        m.x, m.y = (below.x + above.x) / 2, (below.y + above.y) / 2
        m.where = f"Placed between signals {below.plate or below.berth} and {above.plate or above.berth}"
        out.append(m)
    return out


def signal_at(marks: Sequence[SignalMark], point: Point, reach: float) -> Optional[SignalMark]:
    best, best_d = None, reach
    for m in marks:
        if m.kind != "signal":
            continue
        d = math.hypot(m.x - point[0], m.y - point[1])
        if d <= best_d:
            best, best_d = m, d
    return best
