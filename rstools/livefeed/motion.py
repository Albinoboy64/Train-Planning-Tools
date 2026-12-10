"""Live trains kept moving smoothly from one placing to the next.

rstools.livefeed.onmap places each train afresh every few tenths of a second. Drawn just as placed, a train jumped
forward when its next berth step came sooner than its estimated pace allowed, slid back when its lateness changed,
and stood at a signal until the step came. A Mover keeps, for each train, where it is drawn and the stretch of rails
from there to where it is placed now, and moves it along that stretch: at the pace its placing has been moving, plus
enough to make up the gap over about CATCH_SECS (FASTEST at most).

A train placed behind where it is drawn waits for its placing to come past it rather than going back; it is taken
back only when it is still behind after BACK_WAIT (it has really turned back, at a terminus say). A placing off to
one side (another line) is not behind: the train moves across to it. A train placed more than JUMP away is put there
at once: it is a train first heard of, or one the train describer has put somewhere its timetable did not."""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

Point = Tuple[float, float]

CATCH_SECS = 2.5                    # a drawn train makes up the gap to where it is placed over about this long ...
FASTEST = 0.6                       # ... moving at most this (network units a second: 60 m/s) ...
FASTEST_SHARE = 1.6                 # ... or this many times the pace of its placing, whichever is more
JUMP = 20.0                         # network units (2 km): further than this from its place, it is put there at once
BACK_WAIT = 20.0                    # seconds a train placed behind where it is drawn waits before it is taken back
FORGET_SECS = 60.0                  # a train not placed for this long is placed afresh when it comes back
PACE_SHARE = 0.3                    # each placing's share of the pace kept (the rest is the pace before)
NEAR = 1e-6


class _Run:
    """One train as drawn: its point and heading, the rails ahead to where it was last placed, and the berth's way
    it was placed along (its key, the way and how far along, network units)."""

    __slots__ = ("x", "y", "heading", "path", "way_key", "way", "gone", "at", "pace", "behind")

    def __init__(self, x: float, y: float, heading: Optional[float], at: float) -> None:
        self.x, self.y, self.heading, self.at = x, y, heading, at
        self.path: List[Point] = []
        self.way_key: Optional[tuple] = None
        self.way: Optional[Sequence[Point]] = None
        self.gone = 0.0
        self.pace = 0.0                              # network units a second its placing has been moving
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
                run = self._runs[key] = _Run(s.x, s.y, s.heading, now)
                self._placed_along(run, s)
                continue
            dt = min(now - run.at, 5.0)
            added = self._ahead(run, s, now)
            if dt > 0:
                run.pace = (1.0 - PACE_SHARE) * run.pace + PACE_SHARE * min(added / dt, FASTEST)
            self._advance(run, s, dt)
            run.at = now
            s.x, s.y = run.x, run.y
            if run.heading is not None:
                s.heading = run.heading
        if len(self._runs) > 2 * len(seen) + 100:        # (trains gone: let go)
            self._runs = {k: r for k, r in self._runs.items() if k in seen or now - r.at <= FORGET_SECS}

    @staticmethod
    def _placed_along(run: _Run, s) -> None:
        run.way_key, run.way, run.gone = getattr(s, "way_key", None), getattr(s, "way", None), getattr(s, "gone", 0.0)

    def _ahead(self, run: _Run, s, now: float) -> float:
        """The rails from the end of the run's path to where the train is placed now, added to the path: their
        length (0 when it is placed where it was, or behind it and waiting)."""
        way, key, gone = getattr(s, "way", None), getattr(s, "way_key", None), getattr(s, "gone", 0.0)
        if way is not None and key is not None and run.way is not None and run.way_key is not None:
            got: Optional[List[Point]] = None
            if key == run.way_key:
                if gone > run.gone:
                    got = piece(way, run.gone, gone)[1:]
                elif gone >= run.gone - NEAR:
                    got = []
            elif len(key) == 3 and len(run.way_key) == 3 and key[0] == run.way_key[0] and key[1] == run.way_key[2]:
                got = piece(run.way, run.gone, _length(run.way))[1:] + piece(way, 0.0, gone)   # (the next berth)
            if got is not None:
                start = run.end()
                run.path += got
                run.way_key, run.way, run.gone, run.behind = key, way, gone, None
                return _length([start] + got)
        return self._straight(run, s, now)

    def _straight(self, run: _Run, s, now: float) -> float:
        """Placed another way (or back along its berth's way): straight there, unless that is behind the way the
        train is going (it waits, BACK_WAIT at most)."""
        end = run.end()
        far = math.dist(end, (s.x, s.y))
        if far <= NEAR:
            self._placed_along(run, s)
            run.behind = None
            return 0.0
        h = run.heading if run.heading is not None else s.heading
        if h is not None and far <= JUMP:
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
        """On along the path at the placing's pace plus a share of the gap; put at its end at once when it is far."""
        rest = _length([(run.x, run.y)] + run.path)
        if rest <= NEAR:
            run.path = []
            return
        if rest > JUMP:
            run.x, run.y = run.path[-1]
            run.heading = s.heading if s.heading is not None else run.heading
            run.path = []
            return
        if dt <= 0.0:
            return
        speed = min(run.pace + rest / CATCH_SECS, max(FASTEST, run.pace * FASTEST_SHARE))
        step = min(speed * dt, rest)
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


__all__ = ["Mover", "piece"]
