"""Live trains kept moving smoothly from one placing to the next.

rstools.livefeed.onmap places each train afresh every few tenths of a second: in its train describer berth, it runs
on from the signal it last passed at an estimated speed and waits just before the next signal until the berth steps;
the step may come sooner (the placing then leaps on) or later. Drawn just as placed, a train surged and stood. A
Mover keeps, for each train, where it is drawn, how fast it is going there, and the stretch of rails from there to
where it is placed now, and moves it along that stretch the way a train moves: at about the pace its placings have
kept over the last PACE_SECS, a little faster when it has fallen behind (the gap made up over about CATCH_SECS, at
most MORE times that pace or MORE_AT_LEAST faster), changing speed by at most ACCEL a second, and slowing at BRAKE
to stop where it is placed when its placing stands. It never goes faster than FASTEST.

A train placed on another stretch of rails (its next berth, its timetable's way after its berth's, or the other way
round) is moved along that stretch from the point on it nearest where it is drawn, when that is close (ONTO): not
across the land. A train placed behind where it is drawn waits for its placing to come past it rather than going
back; it is taken back only when it is still behind after BACK_WAIT (it has really turned back, at a terminus say).
A placing off to one side (another line) is not behind: the train moves across to it. A train placed more than
JUMP away is put there at once: a train first heard of, one the train describer has put somewhere its timetable did
not, or one whose placing has leapt on (as while the trains' ways are first found): catching up that far would race
it across the map."""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

Point = Tuple[float, float]

# (network units: 1 is 100 m)
PACE_SECS = 20.0                    # a train's pace is that of its placings over about this long ...
CATCH_SECS = 20.0                   # ... plus enough to make up the gap to where it is placed over about this long,
MORE = 1.3                          # ... but no more than this many times its pace ...
MORE_AT_LEAST = 0.08                # ... or this much faster (8 m/s), whichever is more ...
FASTEST = 0.6                       # ... and never more than this (60 m/s, about 134 mph)
ACCEL = 0.008                       # its speed rises by at most this a second (0.8 m/s per second) ...
BRAKE = 0.01                        # ... and falls by this to stop where its placing stops (1 m/s per second), or
#                                     by as much as it must to stop there when its placing stops sooner than that
PLACING_BRAKE = 1.5 * BRAKE         # its placing is taken to stop this much harder (so it keeps about 130 m behind
#                                     a placing running at 30 m/s, and has room to stop gently when that stops)
SIGNAL_SHORT = 0.3                  # a train in a berth stops this far (30 m) short of its signal (as
#                                     onmap.BEHIND_SIGNAL): it brakes for it in time, as for a signal at danger
RECENT_SECS = 2.0                   # (how fast its placing is going now: over about this long)
ONTO = 0.6                          # placed on another stretch of rails within this (60 m): moved along it
JOINED = 0.05                       # one stretch of rails starting within this (5 m) of where the last ended goes on
FIRST_PLACINGS = 3                  # a train first heard of takes its placings' pace at once for this many placings
JUMP = 5.0                          # further than this (500 m) from its place, it is put there at once (catching up
#                                     a placing that far ahead, as when Live is turned on, raced it there)
BEHIND_REACH = 20.0                 # a placing up to this far (2 km) behind is waited for (BACK_WAIT)
BACK_WAIT = 20.0                    # seconds a train placed behind where it is drawn waits before it is taken back
FORGET_SECS = 60.0                  # a train not placed for this long is placed afresh when it comes back
MPH = 0.44704 / 100.0               # (a mile an hour in network units a second)
NEAR = 1e-6


class _Run:
    """One train as drawn: its point, heading and speed, the rails ahead to where it was last placed, and the
    stretch of rails it was placed along (its key, the stretch and how far along, network units)."""

    __slots__ = ("x", "y", "heading", "path", "way_key", "way", "way_len", "gone", "at", "pace", "recent", "speed",
                 "placings", "behind")

    def __init__(self, x: float, y: float, heading: Optional[float], at: float, speed: float = 0.0) -> None:
        self.x, self.y, self.heading, self.at = x, y, heading, at
        self.path: List[Point] = []
        self.way_key: Optional[tuple] = None
        self.way: Optional[Sequence[Point]] = None
        self.way_len = 0.0
        self.gone = 0.0
        self.pace = speed                            # network units a second its placings have been moving ...
        self.recent = speed                          # ... and over the last few seconds
        self.speed = speed                           # ... and it is drawn moving
        self.placings = 0                            # placings since it was first drawn
        self.behind: Optional[float] = None          # since when it has been placed behind where it is drawn

    def end(self) -> Point:
        return self.path[-1] if self.path else (self.x, self.y)


def _length(pts: Sequence[Point]) -> float:
    return sum(math.dist(p, q) for p, q in zip(pts, pts[1:]))


def piece(way: Sequence[Point], a: float, b: float) -> List[Point]:
    """The points of a way from distance a to distance b along it (network units), its ends included; [] when b is
    not past a."""
    if b <= a or len(way) < 2:
        return []
    out: List[Point] = []
    gone = 0.0
    for p, q in zip(way, way[1:]):
        d = math.dist(p, q)
        lo, hi = gone, gone + d
        if hi > a and d > 0:
            if not out:
                f = (a - lo) / d
                out.append((p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f))
            if hi >= b:
                f = (b - lo) / d
                out.append((p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f))
                return out
            out.append(q)
        gone = hi
    return out


def nearest_along(way: Sequence[Point], p: Point) -> Tuple[float, float]:
    """How far along a way the point on it nearest p is, and how far p is from it (network units)."""
    best, best_d, gone = 0.0, math.inf, 0.0
    for a, b in zip(way, way[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        seg = dx * dx + dy * dy
        f = 0.0 if seg <= 0 else min(max(((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / seg, 0.0), 1.0)
        d = math.dist(p, (a[0] + dx * f, a[1] + dy * f))
        if d < best_d:
            best, best_d = gone + f * math.sqrt(seg), d
        gone += math.sqrt(seg)
    return best, best_d


class Mover:
    """Each live train's drawn place, moved on at each placing (move())."""

    def __init__(self) -> None:
        self._runs: Dict[str, _Run] = {}

    def move(self, spots: Sequence, now: float) -> None:
        """The spots (rstools.livefeed.onmap.LiveSpot, as placed now) moved to where each train is drawn: x, y and
        heading changed in place. `now`: seconds (the feed's clock)."""
        from rstools.livefeed.model import live_key
        seen = set()
        for s in spots:
            key = live_key(s.train)
            seen.add(key)
            run = self._runs.get(key)
            if run is None or not 0.0 <= now - run.at <= FORGET_SECS:
                run = self._runs[key] = _Run(s.x, s.y, s.heading, now, min(getattr(s, "speed", 0.0) * MPH, FASTEST))
                self._placed_along(run, s)
                continue
            dt = min(now - run.at, 5.0)
            added = self._ahead(run, s, now)
            if dt > 0:
                run.placings += 1
                n = run.placings                         # (its first placings: their mean; then over PACE_SECS)
                share = 1.0 / n if n <= FIRST_PLACINGS else 1.0 - math.exp(-dt / PACE_SECS)
                sample = min(added / dt, 3 * FASTEST)
                run.pace += share * (sample - run.pace)
                run.recent += max(share, 1.0 - math.exp(-dt / RECENT_SECS)) * (sample - run.recent)
            self._advance(run, s, dt)
            run.at = now
            s.x, s.y = run.x, run.y
            if run.heading is not None:
                s.heading = run.heading
        if len(self._runs) > 2 * len(seen) + 100:        # (trains gone: let go)
            self._runs = {k: r for k, r in self._runs.items() if k in seen or now - r.at <= FORGET_SECS}

    @staticmethod
    def _placed_along(run: _Run, s) -> None:
        way = getattr(s, "way", None)
        if way is not run.way:
            run.way_len = _length(way) if way else 0.0
        run.way_key, run.way, run.gone = getattr(s, "way_key", None), way, getattr(s, "gone", 0.0)

    def _ahead(self, run: _Run, s, now: float) -> float:
        """The rails from the end of the run's path to where the train is placed now, added to the path: their
        length (0 when it is placed where it was, or behind it and waiting)."""
        way, key, gone = getattr(s, "way", None), getattr(s, "way_key", None), getattr(s, "gone", 0.0)
        if way is None or key is None or len(way) < 2:
            return self._straight(run, s, now)
        got: Optional[List[Point]] = None
        if run.way is not None and run.way_key is not None:
            if key == run.way_key:
                if gone > run.gone:
                    got = piece(way, run.gone, gone)[1:]
                elif gone >= run.gone - NEAR:
                    got = []
            elif math.dist(run.way[-1], way[0]) <= JOINED or (
                    len(key) == 3 and len(run.way_key) == 3 and key[0] == run.way_key[0]
                    and key[1] == run.way_key[2]):       # (the next berth, or the next stretch of its way)
                got = piece(run.way, run.gone, _length(run.way))[1:] + piece(way, 0.0, gone)
        if got is None:                                  # (another stretch of rails: along it from the point on it
            end = run.end()                              # nearest where the train is, when that is close)
            at, off = nearest_along(way, end)
            if off <= ONTO:
                if gone >= at - NEAR:
                    got = piece(way, at, gone) if gone > at + NEAR else [(s.x, s.y)]
                    if got and math.dist(got[0], end) <= NEAR:
                        got = got[1:]
                else:
                    return self._behind_on(run, s, now)
        if got is None:
            return self._straight(run, s, now)
        start = run.end()
        run.path += got
        self._placed_along(run, s)
        run.behind = None
        return _length([start] + got)

    def _behind_on(self, run: _Run, s, now: float) -> float:
        """Placed behind it on the stretch of rails it is on: it waits (BACK_WAIT at most), then is taken back."""
        if run.behind is None:
            run.behind = now
        if now - run.behind < BACK_WAIT:
            return 0.0
        run.behind = None
        self._placed_along(run, s)
        run.path = [(s.x, s.y)]
        run.speed = 0.0
        return 0.0

    def _straight(self, run: _Run, s, now: float) -> float:
        """Placed with no stretch of rails known to join the two (or back along its own): straight there, unless that
        is behind the way the train is going (it waits, BACK_WAIT at most)."""
        end = run.end()
        far = math.dist(end, (s.x, s.y))
        if far <= NEAR:
            self._placed_along(run, s)
            run.behind = None
            return 0.0
        h = run.heading if run.heading is not None else s.heading
        if h is not None and far <= BEHIND_REACH:
            dx, dy = s.x - end[0], s.y - end[1]
            on = dx * math.cos(h) + dy * math.sin(h)     # (how far ahead along its heading; and to one side:)
            if on < 0.0 and abs(dx * math.sin(h) - dy * math.cos(h)) < -on:
                if run.behind is None:
                    run.behind = now
                if now - run.behind < BACK_WAIT:
                    return 0.0                           # (behind: it waits for its placing to come past)
        run.behind = None
        self._placed_along(run, s)
        run.path.append((s.x, s.y))
        return far

    @staticmethod
    def _advance(run: _Run, s, dt: float) -> None:
        """On along the path as a train goes (the module's note); put at its end at once when it is far."""
        rest = _length([(run.x, run.y)] + run.path)
        if rest <= NEAR:
            run.path = []
            run.speed = 0.0
            return
        if rest > JUMP:
            run.x, run.y = run.path[-1]
            run.heading = s.heading if s.heading is not None else run.heading
            run.path = []
            return
        if dt <= 0.0:
            return
        pace = run.pace
        top = min(FASTEST, max(pace * MORE, pace + MORE_AT_LEAST))
        line = getattr(s, "top", 0.0)
        if line > 0.0:
            top = min(top, line)                        # (never over the line speed where it is known)
        stop = rest + min(run.recent, FASTEST) ** 2 / (2.0 * PLACING_BRAKE)   # (where it would stop: its placing's
        if run.way and run.way_key and run.way_key[0] != "leg":   # (in a berth: by its signal at the latest)
            stop = min(stop, rest + max(run.way_len - SIGNAL_SHORT - run.gone, 0.0))
        want = min(pace + rest / CATCH_SECS, top, math.sqrt(2.0 * BRAKE * stop))   # place, and on as far as its
        if run.placings <= FIRST_PLACINGS:              # placing would go braking from its speed now) ...
            speed = want                                # (just heard of: at its placings' pace from the start)
        elif want >= run.speed:
            speed = min(want, run.speed + ACCEL * dt)
        else:
            need = run.speed ** 2 / (2.0 * max(stop, NEAR))   # (braking evenly to stop there)
            speed = max(want, run.speed - BRAKE * dt) if need <= BRAKE else run.speed - need * dt
            speed = max(speed, 0.0)
        step = min((run.speed + speed) / 2.0 * dt, rest)
        run.speed = speed
        x, y = run.x, run.y
        path = run.path
        k = 0
        while k < len(path) and step > 0.0:
            q = path[k]
            d = math.dist((x, y), q)
            if d <= step:
                if d > NEAR:
                    run.heading = math.atan2(q[1] - y, q[0] - x)
                x, y = q
                step -= d
                k += 1
            else:
                f = step / d
                run.heading = math.atan2(q[1] - y, q[0] - x)
                x, y = x + (q[0] - x) * f, y + (q[1] - y) * f
                step = 0.0
        run.x, run.y = x, y
        run.path = path[k:]


__all__ = ["Mover", "nearest_along", "piece"]
