"""The train describer's signalling data (TD S-class) and what its bits mean, learned on this PC.

Each TD area sends the state of its signalling as bytes at addresses: SF is one byte changed at an address, SG one of
the four-byte parts of a refresh (four bytes from its address on), SH the last part of a refresh. Network Rail does
not publish what each bit means (a signal's aspect, a route set, a track circuit occupied...), and it differs from area
to area and when an area is resignalled, so the meanings are learned here from the berth steps (C-class) of the same
area:

- a signal: a bit that changes just after a train steps out of berth X (the signal is put back to danger as the train
  passes it), and changes back a while before the next train steps out of X (the signal clears for it);
- a track circuit: a bit that changes as a train steps into berth Y (occupied), and back as or soon after it steps out
  of Y (clear).

Every change of a bit (heard as SF, so its time is known) is set against the area's berth steps a few minutes either
side, and each meaning it fits is counted. A meaning is taken once it explains most of the bit's changes
(`Learner.meaning`): its confidence is the share of the bit's changes it explains. Counts are halved once a bit has
been heard to change many times, so a bit renumbered by resignalling is learned again. Berths are named after their
signals (berth 1069 is signal TVS1069), so a learned signal is shown at the signal its berth is named after.

Where the planner has added a signalling table for an area (`tables_dir`: Network Rail's S-class definitions as the
Open Rail Data wiki lists them, one 'XA0D:3 R505A(M)' line a bit), its meanings are taken as they are and win over
what is learned (`read_table`).

Bits are numbered 0 (the lowest, 1) to 7 (128) in the byte at their address, as Network Rail's tables number them.
Nothing here sends anything anywhere: the learned meanings are kept in the settings folder (`store_path`)."""
from __future__ import annotations

import os
import re
import threading
import time
from html.parser import HTMLParser
from collections import deque
from dataclasses import dataclass
from typing import Deque, Dict, Iterable, List, Optional, Sequence, Tuple


REPLACE = 15.0                      # seconds: a signal goes back to danger within this of the train stepping past it
CLEAR_FROM, CLEAR_TO = 2.0, 300.0   # ... and clears between these before the next train steps past it
TRACK_CLEARS = 60.0                 # a track circuit clears up to this long after its train steps out of the berth
EARLY = 2.0                         # (a change heard up to this long before the step it goes with: the clocks differ)
TOGETHER = 3.0                      # a change this near a train stepping into a berth is its track, not its signal
SETTLE = CLEAR_TO + 5.0             # a change is counted once the steps this long after it have been heard
STEPS_KEPT = SETTLE + 60.0          # an area's berth steps are kept this long
SECTION_SETTLE = 10.0               # a track section occupied is counted once the steps this long after it are heard
SECTION_EARLY = 10.0                # (a train steps into a berth up to this long after its first section occupies)
INSIDE_MOST = 5 * 60.0              # a train stepped in longer ago than this is not the one moving on to a section
SECTION_SURE = 0.4                  # a section's berth is taken from this sure (lower than a bit's LEAST_SURE: a
                                    # train moving with no berth step, a shunt say, lowers it with nothing against it)
TWO_ROUTES_LIFT = 0.25              # ... or two berths each this sure whose trains together make up its occupations
TWO_ROUTES_SHARE = (0.85, 1.2)      # (between these shares of them: points used by the trains of two routes)
NEAR_SECTIONS = 3                   # a section's berth is otherwise looked for near the berths of the sections this
NEAR_SURE = 0.15                    # many rows either side of it in its table, at this lift or more...
NEAR_RIVAL = 0.8                    # ... when no other berth there comes within this share of it
SECTIONS_EVERY = 60.0               # seconds: the sections' berths are worked out again after this, as heard
MOST_AREA_COUNTS = 4000             # an area's count of sections occupied is halved once it reaches this
BREAK = 10 * 60.0                   # with nothing heard from any area for this long, the feed had stopped
AHEAD_MOST = 5 * 60.0               # the feed's time is never taken as more than this past this PC's clock (one
#                                     message dated in the future would otherwise empty the steps and stall learning)
MOST_CHANGES = 400                  # a bit's counts are halved once it has changed this often (relearning)
KEPT_GUESSES = 6                    # the most meanings kept for one bit
LEAST_FITS = 3                      # a meaning is taken once it fits this many changes...
LEAST_SURE = 0.6                    # ... and explains this share of the bit's changes
LEAST_KEPT = 2                      # a bit that changed fewer times than this is not kept to disk
MOST_LINKS = 5000                   # the most berth steps kept for one area (a large area has under 2,000)
FILE_VERSION = 1

BitKey = Tuple[str, int, int]       # (TD area, address, bit 0-7)


@dataclass(frozen=True)
class Meaning:
    """What a bit is taken to mean: a signal ('signal') or a track circuit ('track') of a berth, or from a table also
    a route set from a signal ('route', its berth the signal's number), a track section ('section', by its name) or
    another indication ('other'); `level` is the bit's value when the signal is off (cleared), the route set or the
    track occupied."""
    kind: str
    berth: str
    level: int
    fits: int                       # the changes it explains
    changes: int                    # the bit's changes heard
    confidence: float               # 0 to 1
    name: str = ""                  # as the table writes it ('R505A(M)'), for a meaning from a table
    table: bool = False             # from a signalling table the planner added (not learned)

    @property
    def sure(self) -> str:
        """How sure, in words."""
        if self.table:
            return "from Network Rail's signalling table"
        if self.confidence >= 0.85:
            return "sure"
        if self.confidence >= 0.7:
            return "fairly sure"
        return "likely"


@dataclass
class BitState:
    """A learned bit now: what it means, whether it is on (signal off / track occupied), and when it last changed
    (seconds since 1970, the feed's time; None when it has not changed since Live trains was switched on)."""
    area: str
    address: int
    bit: int
    meaning: Meaning
    on: bool
    changed: Optional[float]


def _guess(kind: str, berth: str, level: int) -> str:
    return f"{kind[0].upper()}{level}{berth}"


def _unguess(key: str) -> Optional[Tuple[str, str, int]]:
    if len(key) < 3 or key[0] not in "ST" or key[1] not in "01":
        return None
    return ("signal" if key[0] == "S" else "track"), key[2:], int(key[1])


class Learner:
    """Each bit's changes counted against the meanings they fit."""

    def __init__(self) -> None:
        self.changes: Dict[BitKey, int] = {}
        self.fits: Dict[BitKey, Dict[str, int]] = {}
        self.links: Dict[str, set] = {}                  # area -> the berth steps (from, to) heard in it
        self.solved: Dict[BitKey, Meaning] = {}          # worked out from the recordings (rstools.livefeed.solve)
        self._cache: Dict[BitKey, Optional[Meaning]] = {}
        # a signalling table's track sections: how often each was occupied, and in which berths a train was then
        self.occupied: Dict[BitKey, int] = {}
        self.inside: Dict[BitKey, Dict[str, int]] = {}
        # ... and for each area, how often any of its sections was occupied and each berth had a train in then (how
        # often a berth has a train in at all, which a section's own berth must beat)
        self.area_occupied: Dict[str, int] = {}
        self.area_inside: Dict[str, Dict[str, int]] = {}

    def link(self, area: str, a: str, b: str) -> None:
        """A berth step from a to b heard: a track circuit of b is just past a's signal."""
        got = self.links.setdefault(area, set())
        if (a, b) not in got and len(got) < MOST_LINKS:
            got.add((a, b))
            for key in [k for k in self._cache if k[0] == area]:    # (this area's meanings only: a step heard in
                del self._cache[key]                                # one says nothing of another's)

    def _partners(self, area: str, guess: str) -> set:
        """The meanings that go with a guess on the same bit by how the railway works: a track circuit of berth Y
        occupied is, to the berth steps, the signal of the berth X before it put back (and cleared again once the
        track circuit is clear), so either fits as well as the other."""
        parts = _unguess(guess)
        if parts is None:
            return set()
        kind, berth, level = parts
        steps = self.links.get(area, ())
        if kind == "track":
            return {_guess("signal", x, 1 - level) for x, y in steps if y == berth}
        return {_guess("track", y, 1 - level) for x, y in steps if x == berth}

    def count(self, key: BitKey, guesses: Iterable[str]) -> None:
        """One change of the bit, and the meanings it fits."""
        n = self.changes.get(key, 0) + 1
        got = self.fits.setdefault(key, {})
        for g in guesses:
            got[g] = got.get(g, 0) + 1
        if n >= MOST_CHANGES:                                 # (old evidence counts for less: halved)
            n //= 2
            for g in list(got):
                got[g] //= 2
                if not got[g]:
                    del got[g]
        if len(got) > 4 * KEPT_GUESSES:
            for g in sorted(got, key=lambda x: (-got[x], x))[KEPT_GUESSES:]:
                del got[g]
        self.changes[key] = n
        self._cache.pop(key, None)

    def meaning(self, key: BitKey) -> Optional[Meaning]:
        """The bit's meaning, once one fits at least LEAST_FITS changes and explains LEAST_SURE of them."""
        if key in self._cache:
            return self._cache[key]
        got, n = self.fits.get(key), self.changes.get(key, 0)
        out = None
        if got and n:
            order = sorted(got, key=lambda g: (-got[g], g[0] == "S", g))      # (a track circuit first if equal)
            best = order[0]
            if best[0] == "S":                        # (a track circuit just past the signal that fits as well)
                tied = [g for g in self._partners(key[0], best) if got.get(g, 0) >= 0.9 * got[best]]
                best = max(tied, key=lambda g: (got[g], g)) if tied else best
            fits = got[best]
            pair = self._partners(key[0], best) | {best}
            rival = max((got[g] for g in order if g not in pair), default=0)
            # the share of its changes it explains (a few changes are never quite sure), less when another meaning
            # comes near it (a bit that fits every berth alike means none of them)
            sure = fits / (n + 2) * min(1.0, 2.0 * (1.0 - rival / fits))
            parts = _unguess(best)
            if parts is not None and fits >= LEAST_FITS and sure >= LEAST_SURE:
                out = Meaning(parts[0], parts[1], parts[2], fits, n, round(sure, 3))
        self._cache[key] = out
        return out

    def merge(self, other: "Learner") -> None:
        """Another learner's counts added to these (what was heard while the kept ones were being read)."""
        for key, n in other.changes.items():
            self.changes[key] = min(self.changes.get(key, 0) + n, MOST_CHANGES)
            got = self.fits.setdefault(key, {})
            for g, c in other.fits.get(key, {}).items():
                got[g] = min(got.get(g, 0) + c, self.changes[key])
        for area, steps in other.links.items():
            for a, b in steps:
                self.link(area, a, b)
        self.solved.update(other.solved)
        for key, n in other.occupied.items():
            self.occupied[key] = min(self.occupied.get(key, 0) + n, MOST_CHANGES)
            got = self.inside.setdefault(key, {})
            for berth, c in other.inside.get(key, {}).items():
                got[berth] = min(got.get(berth, 0) + c, self.occupied[key])
        for area, n in other.area_occupied.items():
            self.area_occupied[area] = self.area_occupied.get(area, 0) + n
            here = self.area_inside.setdefault(area, {})
            for berth, c in other.area_inside.get(area, {}).items():
                here[berth] = min(here.get(berth, 0) + c, self.area_occupied[area])
        self._cache.clear()

    # ------------------------------------------------------------------------------------------- track sections
    def count_section(self, key: BitKey, berths: Iterable[str]) -> None:
        """A signalling table's track section occupied, with the berths a train had just stepped into then
        (Signalling.trains_in): the section is in the berth a train is always in when it occupies, far more often
        than that berth has a train in when the area's other sections occupy."""
        berths = list(berths)
        n = self.occupied.get(key, 0) + 1
        got = self.inside.setdefault(key, {})
        for berth in berths:
            got[berth] = got.get(berth, 0) + 1
        area = key[0]
        an = self.area_occupied.get(area, 0) + 1
        here = self.area_inside.setdefault(area, {})
        for berth in berths:
            here[berth] = here.get(berth, 0) + 1
        if an >= MOST_AREA_COUNTS:
            an //= 2
            for b in list(here):
                here[b] //= 2
                if not here[b]:
                    del here[b]
        self.area_occupied[area] = an
        if n >= MOST_CHANGES:                                 # (old evidence counts for less, as `count`)
            n //= 2
            for b in list(got):
                got[b] //= 2
                if not got[b]:
                    del got[b]
        if len(got) > 4 * KEPT_GUESSES:
            for b in sorted(got, key=lambda x: (-got[x], x))[KEPT_GUESSES:]:
                del got[b]
        self.occupied[key] = n

    def section_berths(self, key: BitKey) -> List[Tuple[str, int, int, float]]:
        """[(berth, times a train was in it, times occupied, how sure)] for a track section: one berth, two (points
        the trains of two routes use) or none. Each berth's lift is how much more often it had a train in when the
        section occupied than when any of the area's sections did (a siding a train stands in all day has one in
        every time, and means nothing). The best is taken when it had a train in at least LEAST_FITS times and its
        lift, less when another berth's comes near, is at least SECTION_SURE; else the best two, when each's lift is
        at least TWO_ROUTES_LIFT and their trains together make up its occupations (TWO_ROUTES_SHARE)."""
        got, n = self.inside.get(key), self.occupied.get(key, 0)
        an, here = self.area_occupied.get(key[0], 0), self.area_inside.get(key[0], {})
        if not got or not n or not an:
            return []

        def lift(berth: str) -> float:                # (0: no more often than any time, 1: every time)
            chance = min(here.get(berth, 0) / an, 0.99)
            return max(0.0, (got[berth] / (n + 2) - chance) / (1.0 - chance))
        order = sorted(got, key=lambda b: (-lift(b), b))
        best = lift(order[0])
        rival = lift(order[1]) if len(order) > 1 else 0.0
        sure = best * min(1.0, 2.0 * (1.0 - rival / best)) if best else 0.0
        if got[order[0]] >= LEAST_FITS and sure >= SECTION_SURE:
            return [(order[0], got[order[0]], n, round(sure, 3))]
        two = order[:2]
        lo, hi = TWO_ROUTES_SHARE
        if len(two) == 2 and rival >= TWO_ROUTES_LIFT and min(got[b] for b in two) >= LEAST_FITS and \
                lo * n <= got[two[0]] + got[two[1]] <= hi * n:
            return [(b, got[b], n, round(lift(b), 3)) for b in two]
        return []

    def section_places(self, table: Dict[BitKey, Meaning]) -> Dict[BitKey, List[Tuple[str, int, int, float]]]:
        """Every heard track section's berths (section_berths), and for one with no berth sure enough, a berth near
        those of the sections listed beside it in its table (within NEAR_SECTIONS rows: a table lists a line's
        sections together, and on the real tables a placed section's neighbours' berths are its own or a step or
        two from it four times in five): the berth there a train was most often just in when it occupied, at a
        lift of NEAR_SURE or more and clear of any other there (NEAR_RIVAL). On the real tables this agrees with
        995 in 1,000 of the sections placed by their own counts. Run twice, so a section placed so helps the
        next."""
        order: Dict[str, List[BitKey]] = {}
        for key in sorted(k for k, m in table.items() if m.kind == "section"):
            order.setdefault(key[0], []).append(key)
        out = {}
        for key in self.occupied:
            if key in table:
                got = self.section_berths(key)
                if got:
                    out[key] = got
        steps: Dict[str, Dict[str, set]] = {}

        def near(area: str, berth: str) -> set:
            if area not in steps:
                here: Dict[str, set] = {}
                for a, b in self.links.get(area, ()):
                    here.setdefault(a, set()).add(b)
                    here.setdefault(b, set()).add(a)
                steps[area] = here
            return {berth} | steps[area].get(berth, set())
        for _round in range(2):
            added = {}
            for key in sorted(self.occupied):
                rows = order.get(key[0])
                if key in out or not rows or key not in table:
                    continue
                i = rows.index(key)
                beside = [rows[j] for j in range(max(0, i - NEAR_SECTIONS), i + NEAR_SECTIONS + 1)
                          if j != i and j < len(rows) and rows[j] in out]
                zone = set()
                for other in beside:
                    for placed in out[other]:
                        zone |= near(key[0], placed[0])
                inside, n = self.inside.get(key, {}), self.occupied[key]
                lifts = self._lifts(key)
                cands = sorted(((lifts[b], b) for b in zone if inside.get(b, 0) >= LEAST_FITS),
                               key=lambda c: (-c[0], c[1]))
                if cands and cands[0][0] >= NEAR_SURE and (len(cands) < 2 or cands[1][0] <= NEAR_RIVAL * cands[0][0]):
                    b = cands[0][1]
                    added[key] = [(b, inside[b], n, round(cands[0][0], 3))]
            if not added:
                break
            out.update(added)
        return out

    def _lifts(self, key: BitKey) -> Dict[str, float]:
        got, n = self.inside.get(key, {}), self.occupied.get(key, 0)
        an, here = self.area_occupied.get(key[0], 0), self.area_inside.get(key[0], {})
        if not n or not an:
            return {}
        return {b: max(0.0, (c / (n + 2) - min(here.get(b, 0) / an, 0.99)) / (1.0 - min(here.get(b, 0) / an, 0.99)))
                for b, c in got.items()}

    def known(self) -> Dict[BitKey, Meaning]:
        """Each bit's meaning: worked out from the recordings where it was, else counted."""
        out = {}
        for key in self.changes:
            m = self.meaning(key)
            if m is not None:
                out[key] = m
        out.update(self.solved)
        return out

    # ------------------------------------------------------------------------------------------- kept to disk
    def to_json(self) -> dict:
        bits = {}
        for key, n in sorted(self.changes.items()):
            got = self.fits.get(key, {})
            if n < LEAST_KEPT or not got:
                continue
            best = sorted(got, key=lambda g: (-got[g], g))[:KEPT_GUESSES]
            bits[f"{key[0]}:{key[1]:02X}:{key[2]}"] = {"n": n, "fits": {g: got[g] for g in best}}
        links = {area: sorted(f"{a}>{b}" for a, b in got) for area, got in sorted(self.links.items())}
        solved = {f"{k[0]}:{k[1]:02X}:{k[2]}": [m.kind, m.berth, m.level, m.fits, m.changes, m.confidence]
                  for k, m in sorted(self.solved.items())}
        sections = {f"{k[0]}:{k[1]:02X}:{k[2]}": {"n": n, "in": dict(sorted(self.inside.get(k, {}).items(),
                                                                               key=lambda x: (-x[1], x[0]))
                                                                        [:KEPT_GUESSES])}
                    for k, n in sorted(self.occupied.items()) if n >= LEAST_KEPT and self.inside.get(k)}
        areas = {area: {"n": n, "in": dict(sorted(self.area_inside.get(area, {}).items()))}
                 for area, n in sorted(self.area_occupied.items())}
        return {"version": FILE_VERSION, "bits": bits, "links": links, "solved": solved, "sections": sections,
                "section_areas": areas}

    @classmethod
    def from_json(cls, data) -> "Learner":
        out = cls()
        bits = data.get("bits") if isinstance(data, dict) and data.get("version") == FILE_VERSION else None
        for name, row in (bits.items() if isinstance(bits, dict) else ()):
            key = _bit_key(name)
            if key is None or not isinstance(row, dict):
                continue
            n, fits = row.get("n"), row.get("fits")
            if not isinstance(n, int) or n < 1 or not isinstance(fits, dict):
                continue
            got = {g: c for g, c in fits.items()
                   if isinstance(g, str) and _unguess(g) is not None and isinstance(c, int) and 0 < c <= n}
            out.changes[key] = min(n, MOST_CHANGES)
            out.fits[key] = got
        solved = data.get("solved") if isinstance(data, dict) and bits is not None else None
        for name, row in (solved.items() if isinstance(solved, dict) else ()):
            key = _bit_key(name)
            if key is None or not isinstance(row, list) or len(row) != 6 or row[0] not in ("signal", "track"):
                continue
            kind, berth, level, fits, changes, sure = row
            if isinstance(berth, str) and level in (0, 1) and isinstance(fits, int) and isinstance(changes, int) \
                    and isinstance(sure, (int, float)) and 0 <= sure <= 1:
                out.solved[key] = Meaning(kind, berth, level, fits, changes, float(sure), "recordings")
        links = data.get("links") if isinstance(data, dict) else None
        for area, got in (links.items() if isinstance(links, dict) and bits is not None else ()):
            for step in got if isinstance(area, str) and isinstance(got, list) else ():
                a, sep, b = str(step).partition(">")
                if sep and a and b:
                    out.link(area, a, b)
        sections = data.get("sections") if isinstance(data, dict) and bits is not None else None
        for name, row in (sections.items() if isinstance(sections, dict) else ()):
            key = _bit_key(name)
            n = row.get("n") if isinstance(row, dict) else None
            inside = row.get("in") if isinstance(row, dict) else None
            if key is None or not isinstance(n, int) or n < 1 or not isinstance(inside, dict):
                continue
            out.occupied[key] = min(n, MOST_CHANGES)
            out.inside[key] = {b: c for b, c in inside.items() if isinstance(b, str) and b and isinstance(c, int)
                               and 0 < c <= n}
        areas = data.get("section_areas") if isinstance(data, dict) and bits is not None else None
        for area, row in (areas.items() if isinstance(areas, dict) else ()):
            n = row.get("n") if isinstance(row, dict) else None
            inside = row.get("in") if isinstance(row, dict) else None
            if not isinstance(area, str) or not isinstance(n, int) or n < 1 or not isinstance(inside, dict):
                continue
            out.area_occupied[area] = n
            out.area_inside[area] = {b: c for b, c in inside.items() if isinstance(b, str) and b
                                     and isinstance(c, int) and 0 < c <= n}
        return out


def _bit_key(name: str) -> Optional[BitKey]:
    parts = name.split(":")
    if len(parts) != 3 or not parts[0]:
        return None
    try:
        address, bit = int(parts[1], 16), int(parts[2])
    except ValueError:
        return None
    return (parts[0], address, bit) if 0 <= address <= 255 and 0 <= bit <= 7 else None


def store_path() -> str:
    from rstools.livefeed.model import store_dir
    return os.path.join(store_dir(), "signalling-learned.json")


def load(path: Optional[str] = None) -> Learner:
    """The meanings learned so far (a new Learner when none are kept, or the file is damaged or too large)."""
    path = path or store_path()
    if not os.path.isfile(path):
        return Learner()
    from rstools.fsutil import read_json
    try:
        return Learner.from_json(read_json(path, "LIVE_SIGNALLING_MAX_BYTES", "learned signalling file"))
    except (OSError, ValueError):
        return Learner()


def save(learner: Learner, path: Optional[str] = None) -> bool:
    from rstools.fsutil import write_json
    return write_json(path or store_path(), learner.to_json())


# ------------------------------------------------------------------------------------------- the bits now
def _hex(text, size: int) -> Optional[bytes]:
    text = str(text or "").strip()
    if len(text) != 2 * size:
        return None
    try:
        return bytes.fromhex(text)
    except ValueError:
        return None


class Signalling:
    """Every TD area's bytes as last heard (S-class), when each bit last changed, and the berth steps (C-class)
    the changes are learned against. Fed from the feed's thread; read from the window's."""

    def __init__(self, learner: Optional[Learner] = None) -> None:
        self.learner = learner or Learner()
        self.data: Dict[Tuple[str, int], int] = {}                    # (area, address) -> byte
        self.changed: Dict[BitKey, float] = {}                         # bit -> when it last changed (SF)
        self.steps: Dict[str, Deque[Tuple[float, str, str]]] = {}     # area -> (time, from berth, to berth)
        self.waiting: Deque[Tuple[float, BitKey, int]] = deque()      # changes not counted yet: (time, bit, value)
        self.sections_waiting: Deque[Tuple[float, BitKey]] = deque()  # track sections occupied, not counted yet
        self.trains: Dict[str, Dict[str, List[Optional[float]]]] = {}  # area -> berth -> [stepped in, stepped out]
        self.latest = 0.0                                              # the feed's time, as last heard
        self.messages = 0
        self.dirty = False                                             # learned more since last kept
        self.table: Dict[BitKey, Meaning] = {}                         # meanings from the planner's tables
        # what every copy of the app shares (rstools.livefeed.shared): learned meanings and placed sections, under
        # this PC's own; its tables are in `table` for the areas the planner has added none for
        self.shared_meanings: Dict[BitKey, Meaning] = {}
        self.shared_sections: Dict[BitKey, list] = {}
        self._sections: Optional[Tuple[float, Dict[BitKey, list]]] = None     # (when, Learner.section_places)
        self.shared_links: Dict[str, set] = {}
        self._links: Optional[Tuple[int, Dict[str, List[Tuple[str, str]]]]] = None
        self.clock = time.time                                         # this PC's clock (a test sets its own)
        self._lock = threading.RLock()

    def _heard(self, when: float) -> None:
        """The feed's time moved on to `when`, but never more than AHEAD_MOST past this PC's clock. After a break
        in the feed longer than BREAK, what was heard before it is not taken as how things are now: a signal is
        known again once it is heard, and a change across the break is not learned from."""
        now = min(when, self.clock() + AHEAD_MOST)
        if self.latest and now - self.latest > BREAK:
            for held in (self.data, self.changed, self.steps, self.trains, self.waiting, self.sections_waiting):
                held.clear()
        self.latest = max(self.latest, now)

    def take(self, kind: str, m: dict, when: float) -> None:
        """One S-class message (kind 'SF', 'SG' or 'SH') at the feed's time `when` (seconds since 1970)."""
        area = str(m.get("area_id", "")).strip().upper()
        address = _hex(m.get("address"), 1)
        if not area or address is None:
            return
        size = 1 if kind == "SF" else 4
        data = _hex(m.get("data"), size)
        if data is None:
            return
        with self._lock:
            self.messages += 1
            self._heard(when)
            for i, byte in enumerate(data):
                at = address[0] + i
                if at > 255:
                    break
                old = self.data.get((area, at))
                self.data[(area, at)] = byte
                if old is None or old == byte:
                    continue
                for bit in range(8):
                    if (old ^ byte) >> bit & 1:
                        key = (area, at, bit)
                        self.changed[key] = when
                        if kind == "SF":                    # (a refresh's change has no time of its own: not learned)
                            self.waiting.append((when, key, byte >> bit & 1))
                            t = self.table.get(key)
                            if t is not None and t.kind == "section" and byte >> bit & 1 == t.level:
                                self.sections_waiting.append((when, key))
            self._settle()

    def step(self, area: str, a: str, b: str, when: float) -> None:
        """A berth step (CA) from berth a to b."""
        area = (area or "").strip().upper()
        if not area:
            return
        with self._lock:
            self._heard(when)
            got = self.steps.setdefault(area, deque())
            a, b = (a or "").strip(), (b or "").strip()
            got.append((when, a, b))
            if a and b:
                self.learner.link(area, a, b)
            here = self.trains.setdefault(area, {})
            if a in here and here[a][1] is None:
                here[a][1] = when
            if b:
                here[b] = [when, None]
            if len(here) > MOST_LINKS:                   # (berths no train has stepped into for long, let go)
                for berth in [k for k, v in here.items() if v[0] is not None and v[0] < when - INSIDE_MOST]:
                    del here[berth]
            while got and got[0][0] < self.latest - STEPS_KEPT:
                got.popleft()
            self._settle()

    def _settle(self) -> None:
        """Count each change whose later steps have all been heard by now."""
        while self.waiting and self.waiting[0][0] <= self.latest - SETTLE:
            when, key, value = self.waiting.popleft()
            self.learner.count(key, guesses(self.steps.get(key[0], ()), when, value))
            self.dirty = True
        while self.sections_waiting and self.sections_waiting[0][0] <= self.latest - SECTION_SETTLE:
            when, key = self.sections_waiting.popleft()
            self.learner.count_section(key, self.trains_in(key[0], when))
            self.dirty = True

    def trains_in(self, area: str, when: float) -> List[str]:
        """The berths of an area a train had stepped into by `when` (or just after: SECTION_EARLY), within
        INSIDE_MOST, and was still in a while after: a train stepping out of a berth just after the section
        occupies is the one moving on to it, into the next berth."""
        out = []
        for berth, (t_in, t_out) in self.trains.get(area, {}).items():
            if t_in is not None and when - INSIDE_MOST <= t_in <= when + SECTION_EARLY and \
                    (t_out is None or t_out > when + SECTION_EARLY):
                out.append(berth)
        return sorted(out)

    def learned(self) -> Dict[BitKey, Meaning]:
        """Each bit whose meaning is learned (a copy, safe while the feed's thread learns more)."""
        with self._lock:
            return dict(self.learner.known())

    def value(self, key: BitKey) -> Optional[int]:
        byte = self.data.get((key[0], key[1]))
        return None if byte is None else byte >> key[2] & 1

    def known(self, area: Optional[str] = None) -> List[BitState]:
        """Each bit whose meaning is known (from a table, else learned) and whose value has been heard (in one area,
        or all). A table's track section whose berth is learned (Learner.section_berths) is that berth's track
        circuit, named as the table names it (a section on two routes, each berth's)."""
        with self._lock:
            out = []
            meanings = dict(self.shared_meanings)                      # (what is learned here wins)
            meanings.update(self.learner.known())
            meanings.update(self.table)
            also: List[Tuple[BitKey, Meaning]] = []
            now = time.monotonic()
            if self._sections is None or now - self._sections[0] >= SECTIONS_EVERY:
                self._sections = (now, self.learner.section_places(self.table))
            local = self._sections[1]
            for key, m in self.table.items():
                if m.kind != "section":
                    continue
                for n, placed in enumerate(local.get(key) or self.shared_sections.get(key) or []):
                    track = Meaning("track", placed[0], m.level, placed[1], placed[2], placed[3], m.name, True)
                    if n:
                        also.append((key, track))
                    else:
                        meanings[key] = track
            for key, m in list(meanings.items()) + also:
                if area is not None and key[0] != area:
                    continue
                v = self.value(key)
                if v is not None:
                    out.append(BitState(key[0], key[1], key[2], m, v == m.level, self.changed.get(key)))
            return out

    def berth_steps(self) -> Dict[str, List[Tuple[str, str]]]:
        """The berth steps trains make in each area (area -> [(from, to)]), heard here and shared: the same object
        until more are heard (so Live's helper is sent them only then). They place a berth's signal with no place
        of its own (rstools.livefeed.onmap.along_steps)."""
        with self._lock:
            heard = sum(len(v) for v in self.learner.links.values()) + sum(len(v) for v in self.shared_links.values())
            if self._links is None or self._links[0] != heard:
                areas = set(self.learner.links) | set(self.shared_links)
                self._links = (heard, {a: sorted(self.learner.links.get(a, set()) | self.shared_links.get(a, set()))
                                       for a in sorted(areas)})
            return self._links[1]

    def take_sections(self, counted: Learner) -> None:
        """Track sections counted from the recordings (rstools.livefeed.learn.sections_at_start): they hold all
        Live heard, so they take the place of the counts of the same sections and areas."""
        with self._lock:
            got = self.learner
            got.occupied.update(counted.occupied)
            got.inside.update(counted.inside)
            got.area_occupied.update(counted.area_occupied)
            got.area_inside.update(counted.area_inside)
            self.dirty = True
            self._sections = None

    def to_json(self) -> dict:
        with self._lock:
            self.dirty = False
            return self.learner.to_json()

    def adopt(self, kept: Learner, table: Optional[Dict[BitKey, Meaning]] = None, shared=None) -> None:
        """The meanings kept from before (read in a helper thread), with what was learned meanwhile added, the
        signalling tables the planner added, and what every copy shares (rstools.livefeed.shared.Shared: its tables
        are used for the areas the planner has none for)."""
        with self._lock:
            kept.merge(self.learner)
            self.learner = kept
            self._sections = None
            if table is not None or shared is not None:
                own = dict(table if table is not None else self.table)
                if shared is not None:
                    areas = {k[0] for k in own}
                    self.table = {k: m for k, m in shared.tables.items() if k[0] not in areas}
                    self.table.update(own)
                    self.shared_meanings = {k: m for k, m in shared.meanings.items() if k not in self.table}
                    self.shared_sections = dict(shared.sections)
                    self.shared_links = {area: set(steps) for area, steps in shared.links.items()}
                    self._links = None
                else:
                    self.table = own

    def keep(self, path: Optional[str] = None) -> bool:
        """What was learned, kept in the settings folder when there is more than last time; False when nothing was
        kept (nothing new, or the folder cannot be written)."""
        if not self.dirty:
            return False
        from rstools.fsutil import write_json
        return write_json(path or store_path(), self.to_json())


def guesses(steps: Iterable[Tuple[float, str, str]], when: float, value: int) -> List[str]:
    """The meanings a bit's change to `value` at `when` fits, given its area's berth steps (time, from, to)."""
    out = set()
    ordered = sorted(steps)
    cleared_for = {b for t, _a, b in ordered if abs(t - when) <= TOGETHER}     # (entered just then: not cleared for)
    for t, a, b in ordered:
        d = t - when                                     # (the step's time after the change)
        if -REPLACE <= d <= EARLY:
            if a:
                out.add(_guess("signal", a, 1 - value))  # put back to danger as the train passed it
            if b:
                out.add(_guess("track", b, value))       # occupied as the train stepped in
        if CLEAR_FROM <= d <= CLEAR_TO and a and a not in cleared_for:
            cleared_for.add(a)                           # (only the first train out after the change)
            out.add(_guess("signal", a, value))          # cleared for the train before it stepped past
        if -TRACK_CLEARS <= d <= EARLY and a:
            out.add(_guess("track", a, 1 - value))       # cleared as or after its train stepped out
    return sorted(out)


# ------------------------------------------------------------------------------------------- on the maps
def signals_by_berth(states: Iterable[BitState]) -> Dict[Tuple[str, str], List[BitState]]:
    """The known signals by (area, berth), each with its bits: its own and the routes set from it (a learned signal
    may have more than one bit). A signal only routes are known of is left out."""
    out: Dict[Tuple[str, str], List[BitState]] = {}
    for s in states:
        if s.meaning.kind in ("signal", "route"):
            out.setdefault((s.area, s.meaning.berth), []).append(s)
    return {k: v for k, v in out.items() if any(b.meaning.kind == "signal" for b in v)}


def tracks_by_berth(states: Iterable[BitState]) -> Dict[Tuple[str, str], List[BitState]]:
    out: Dict[Tuple[str, str], List[BitState]] = {}
    for s in states:
        if s.meaning.kind == "track":
            out.setdefault((s.area, s.meaning.berth), []).append(s)
    return out


def is_off(bits: List[BitState]) -> bool:
    """A signal is off (cleared) when any of its own bits says so (routes set from it are not counted)."""
    return any(b.on for b in bits if b.meaning.kind == "signal")


def signal_card(name: str, bits: List[BitState], clock=None, where: str = "") -> List[Tuple[str, str]]:
    """The hover card rows of a signal whose state is learned: its state, when it last changed and how sure the
    meaning is, and `where` (how its place was found, when it is not the signal's own). `clock(seconds since 1970)`
    writes a time."""
    import time as _time

    def at(t: float) -> str:
        if clock is not None:
            return clock(t)
        lt = _time.localtime(t)
        return f"{lt.tm_hour:02d}:{lt.tm_min:02d}:{lt.tm_sec:02d}"

    own = [b for b in bits if b.meaning.kind == "signal"]
    rows: List[Tuple[str, str]] = [(f"Signal {name}", "title"),
                                   ("Off (cleared)" if is_off(own) else "On (at danger)", "")]
    routes = sorted(route_words(b.meaning.name) for b in bits if b.meaning.kind == "route" and b.on)
    if routes:
        rows.append((("Route set: " if len(routes) == 1 else "Routes set: ") + ", ".join(routes), ""))
    times = [b.changed for b in own if b.changed is not None]
    rows.append((f"Last changed at {at(max(times))}" if times else "Not changed since Live trains was switched on", ""))
    best = max(own, key=lambda b: (b.meaning.table, b.meaning.confidence))
    if best.meaning.table:
        rows.append(("Meaning from Network Rail's signalling table", ""))
    else:
        from rstools.naming import plural
        how = "Worked out from the recordings" if best.meaning.name == "recordings" else "Meaning learned here"
        rows.append((f"{how}: {best.meaning.sure} ({best.meaning.fits} of "
                     f"{plural(best.meaning.changes, 'change')} fit)", ""))
    rows.append((f"Train describer {own[0].area}, " + ", ".join(f"{b.address:02X} bit {b.bit}" for b in own), ""))
    if where:
        rows.append((where + " (its own place is not known)", ""))
    return rows


# ------------------------------------------------------------------------------------------- signalling tables
_TABLE_ROW = re.compile(r"^\s*([A-Z0-9]{2})([0-9A-F]{2}):([0-7])\s+(\S.*?)\s*$")
_BARE_ROW = re.compile(r"^\s*([0-9A-F]{2}):([0-7])\s+(\S.*?)\s*$")         # (a row without its area: CH's page)
_AREA_TITLE = re.compile(r"^\s*([A-Z0-9]{2})\s+[-–]\s+\S")             # a wiki page's title: 'CH - Chichester'
_SIGNAL = re.compile(r"^S(?:\(([A-Z]{1,3})\)|([A-Z]{1,3}))?(\d{1,5})(BR|[A-Z])?(?:\(OFF\))?$")
_ROUTE = re.compile(r"^R([A-Z]{1,2})?(\d{1,5})([A-Z]{1,2})?(?:-(\d{1,2}))?(?:\(([A-Z/]{1,3})\))?(?:\([A-Z]{1,3}\))?$")
_ROUTE_KIND_FIRST = re.compile(r"^R([A-Z]{1,2})?(\d{1,5})\(([A-Z/]{1,3})\)([A-Z]{1,2})(-\d{1,2})?$")
_SECTION = re.compile(r"^T([A-Z]{1,4}\d{0,4}[A-Z]?(?:[-/][A-Z0-9]{1,3})?)$")
ROUTE_KINDS = {"M": "main", "C": "call-on", "S": "shunt", "W": "warning", "M/C": "main or call-on"}


def table_meaning(identity: str) -> Meaning:
    """What a signalling table's identity means: 'S505(OFF)' or 'SVS283' a signal off, 'R505A(M)' a route set from
    signal 505, 'TCEN' track section CEN occupied; anything else ('L247TRS', a train ready to start) another
    indication."""
    text = identity.strip()
    m = _SIGNAL.match(text)
    if m:
        return Meaning("signal", m.group(3) + (m.group(4) or ""), 1, 0, 0, 1.0, text, True)
    m = _ROUTE.match(_route_text(text))
    if m:
        return Meaning("route", m.group(2), 1, 0, 0, 1.0, text, True)
    m = _SECTION.match(text)
    if m:
        return Meaning("section", m.group(1), 1, 0, 0, 1.0, text, True)
    return Meaning("other", text, 1, 0, 0, 1.0, text, True)


def plate_of(bits: Sequence[BitState]) -> str:
    """The plate of a signal whose bits come from a signalling table, as the table writes it ('S(TW)103' is TW103,
    'S160' is 160: tps.BerthSignals.find with plated), or '' for a learned one (named after its berth). Its
    `berth` keeps the number alone, as its routes give it ('RT103BS' is a route from signal VS103's 103)."""
    for b in bits:
        m = _SIGNAL.match(b.meaning.name) if b.meaning.table and b.meaning.kind == "signal" else None
        if m:
            return (m.group(1) or m.group(2) or "") + m.group(3) + (m.group(4) or "")
    return ""


def _route_text(text: str) -> str:
    """A route written with its kind before its letter ('R123(M)A', 'R123(M)B-2', as XA's table writes them) in
    the usual order ('R123A(M)', 'R123B-2(M)'); anything else as it is."""
    m = _ROUTE_KIND_FIRST.match(text)
    return f"R{m.group(1) or ''}{m.group(2)}{m.group(4)}{m.group(5) or ''}({m.group(3)})" if m else text


def route_words(name: str) -> str:
    """A route as the table writes it in words: 'R505A(M)' is '505A (main)'."""
    m = _ROUTE.match(_route_text(name))
    if not m:
        return name
    kind = ROUTE_KINDS.get(m.group(5) or "", "")
    return (f"{m.group(1) or ''}{m.group(2)}{m.group(3) or ''}" + (f"-{m.group(4)}" if m.group(4) else "")
            + (f" ({kind})" if kind else ""))


class _TableRows(HTMLParser):
    """The rows of a web page's tables (each row's first two cells: address and identity) and its title and main
    heading, from an Open Rail Data wiki page saved from the browser. Text only: nothing in the page is followed."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: List[str] = []
        self.rows: List[List[str]] = []               # (every row's cells, for the wider layouts: _wide_rows)
        self._cells: Optional[List[str]] = None
        self._cell: Optional[List[str]] = None
        self._heading: Optional[List[str]] = None

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag == "tr":
            self._cells = []
        elif tag in ("td", "th") and self._cells is not None:
            self._cell = []
        elif tag in ("title", "h1"):
            self._heading = []

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._cells is not None and self._cell is not None:
            self._cells.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._cells is not None:
            if len(self._cells) >= 2:
                self.lines.append(f"{self._cells[0]} {self._cells[1]}")
                self.rows.append(self._cells)
            self._cells = None
        elif tag in ("title", "h1") and self._heading is not None:
            self.lines.insert(0, " ".join("".join(self._heading).split()))
            self._heading = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)
        elif self._heading is not None:
            self._heading.append(data)


def _table_lines(path: str) -> Tuple[List[str], List[List[str]]]:
    """A table file's lines: a saved web page's table rows (and its title and heading), or a text file's lines (as
    typed, or copied from the browser: cells apart by tabs or '|'); and a web page's rows cell by cell."""
    with open(path, encoding="utf-8-sig", errors="replace") as fh:
        text = fh.read()
    if path.lower().endswith(TABLE_PAGES) or re.match(r"\s*<(!doctype html|html)\b", text, re.I):
        rows = _TableRows()
        rows.feed(text)
        rows.close()
        return rows.lines, rows.rows
    return [line.replace("|", " ").replace(",", " ").replace("\t", " ") for line in text.splitlines()], []


_PLATE = re.compile(r"^([A-Z]{1,3})?(\d{1,5})([A-Z])?$")
_KINDS = {"signal": "S", "route": "R", "track": "T", "track circuit": "T", "track section": "T"}


def _plate_signal(plate: str, route: bool = False) -> str:
    """A signal's plate ('LL1577', '298') as a table's signal ('S(LL)1577') or a route from it ('RLL1577'), else
    ''."""
    m = _PLATE.match(plate)
    if not m:
        return ""
    if route:
        return f"R{m.group(1) or ''}{m.group(2)}{m.group(3) or ''}" if len(m.group(1) or "") <= 2 else ""
    return f"S{'(' + m.group(1) + ')' if m.group(1) else ''}{m.group(2)}{m.group(3) or ''}"


def _wide_rows(rows: List[List[str]]) -> List[Tuple[str, int, int, str]]:
    """Bits from the other layouts the Open Rail Data wiki's pages use, a cell each: (area or '', address, bit,
    identity), for
    - 'TD | Address | bit | Meaning' (M1: 'M1 | 00 | 0 | LL1577 off.', 'Route set LL1577 to LL3572 ...');
    - 'Address:Bit | Element type | Description' (YZ: '0:0 | Signal | 795', the address in hex);
    - 'Byte | Bit | Function | ...' (IN, M7, M8: '18 | 0 | S373', the byte in decimal unless one is written in
      hex; WW: '00 | 01 | R298A | Route ...', the byte in hex and the bit as its value, 01 to 80).
    Rows marked '?' or 'Unused', or left blank, are passed over."""
    out: List[Tuple[str, int, int, str]] = []
    head = next((r for r in rows if r and r[0].strip().lower() in ("td", "address:bit", "byte")), None)
    if head is None:
        return out
    kind = head[0].strip().lower()
    body = rows[rows.index(head) + 1:]
    byte = r"[0-9A-Fa-f]{1,2}"
    if kind == "td":
        for r in body:
            if len(r) < 4 or not re.fullmatch(r"[A-Z0-9]{2}", r[0]) or not re.fullmatch(byte, r[1]) \
                    or not re.fullmatch(r"[0-7]", r[2]):
                continue
            words = r[3].replace("(Position light ground signal.)", "").split()
            ident = ""
            if len(words) == 2 and words[1].lower().rstrip(".") == "off":
                ident = _plate_signal(words[0])
            elif len(words) >= 3 and words[0].lower() == "route" and words[1].lower() == "set":
                ident = _plate_signal(words[2], route=True)
            if ident:
                out.append((r[0], int(r[1], 16), int(r[2]), ident))
    elif kind == "address:bit":
        for r in body:
            m = re.fullmatch(rf"({byte}):([0-7])", r[0]) if len(r) >= 3 else None
            letter = _KINDS.get(r[1].strip().lower(), "") if m else ""
            name = r[2].strip() if m else ""
            if m and letter and name:
                ident = _plate_signal(name, route=letter == "R") if letter in "SR" else "T" + name
                if ident:
                    out.append(("", int(m.group(1), 16), int(m.group(2)), ident))
    else:
        cells = [r for r in body if len(r) >= 3 and re.fullmatch(byte, r[0]) and re.fullmatch(byte, r[1])]
        masks = any(int(r[1], 16) > 7 for r in cells)
        hexed = masks or any(re.search(r"[A-Fa-f]", r[0]) or (len(r[0]) == 2 and r[0][0] == "0") for r in cells)
        for r in cells:
            ident = r[2].strip().rstrip("\u2020").strip()
            if not ident or "?" in ident:
                continue
            value = int(r[1], 16)
            if masks:
                if value not in (1, 2, 4, 8, 16, 32, 64, 128):
                    continue
                bit = value.bit_length() - 1
            elif value <= 7:
                bit = value
            else:
                continue
            out.append(("", int(r[0], 16 if hexed else 10), bit, ident))
    return out


def read_table(path: str) -> Dict[BitKey, Meaning]:
    """A signalling table: each line 'XA0D:3 R505A(M)' (area, address in hex, bit 0-7, identity) is a bit's meaning;
    other lines (headings, page footers, bits with no identity) are passed over. An Open Rail Data wiki page saved
    from the browser (.html), or its table copied into a text file, reads the same; rows written without their area
    ('06:0 110UK', as some pages give them) take it from the page's title or heading ('CH - Chichester') or the
    file's name (CH.txt). Size-checked; OSError for a file that cannot be read."""
    from rstools import limits
    limits.check_size(path, "SETTINGS_CSV_MAX_BYTES", "signalling table")
    out: Dict[BitKey, Meaning] = {}
    bare: List[Tuple[int, int, str]] = []
    area = ""
    lines, rows = _table_lines(path)
    for line in lines:
        m = _TABLE_ROW.match(line)
        if m:
            out.setdefault((m.group(1), int(m.group(2), 16), int(m.group(3))), table_meaning(m.group(4)))
            continue
        b = _BARE_ROW.match(line)
        if b:
            bare.append((int(b.group(1), 16), int(b.group(2)), b.group(3)))
        elif not area:
            t = _AREA_TITLE.match(line)
            area = t.group(1) if t else ""
    wide = _wide_rows(rows) if not out and not bare else []
    if bare or any(not a for a, _addr, _bit, _name in wide):
        area = area or _area_of_name(path)
    if bare and area:
        for addr, bit, name in bare:
            out.setdefault((area, addr, bit), table_meaning(name))
    for own, addr, bit, name in wide:
        if own or area:
            out.setdefault((own or area, addr, bit), table_meaning(name))
    return out


def _area_of_name(path: str) -> str:
    """The train describer area a table file is named after ('CH.txt', 'CH - Chichester.html'), or ''."""
    m = re.match(r"^([A-Z0-9]{2})(?:$|[ _.-])", os.path.splitext(os.path.basename(path))[0])
    return m.group(1) if m else ""


def tables_dir() -> str:
    from rstools.livefeed.model import store_dir
    return os.path.join(store_dir(), "signalling-tables")


TABLE_TAILS = (".txt", ".csv")
TABLE_PAGES = (".html", ".htm")             # a wiki page saved from the browser (read, then kept as text)


def load_tables(folder: Optional[str] = None) -> Dict[BitKey, Meaning]:
    """Every signalling table the planner added (the first meaning of a bit kept); a table that cannot be read is
    passed over."""
    folder = folder or tables_dir()
    out: Dict[BitKey, Meaning] = {}
    if not os.path.isdir(folder):
        return out
    for name in sorted(os.listdir(folder)):
        if name.lower().endswith(TABLE_TAILS):
            try:
                got = read_table(os.path.join(folder, name))
            except OSError:
                continue
            for key, m in got.items():
                out.setdefault(key, m)
    return out


def add_table(path: str, folder: Optional[str] = None) -> Tuple[List[str], int]:
    """A signalling table copied into the tables folder, named after the areas it covers; (its areas, its bits).
    ValueError when no line of it is a table's line; OSError when it cannot be read or kept."""
    got = read_table(path)
    if not got:
        raise ValueError(f"No signalling table lines were found in {os.path.basename(path)} (each line should read "
                         "like 'XA0D:3 R505A(M)', or save the area's Open Rail Data wiki page from the "
                         "browser).")
    areas = sorted({k[0] for k in got})
    folder = folder or tables_dir()
    os.makedirs(folder, exist_ok=True)
    from rstools.fsutil import atomic_new_path, unique_stem
    stem = unique_stem(folder, "-".join(areas)[:60], tails=(".txt",))
    lines = [f"{a}{addr:02X}:{bit} {m.name}" for (a, addr, bit), m in sorted(got.items())]
    with atomic_new_path(os.path.join(folder, stem + ".txt")) as tmp, open(tmp, "x", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return areas, len(got)


def tables_summary(folder: Optional[str] = None) -> Tuple[List[str], int]:
    """(the areas the tables cover, their bits) for Settings."""
    got = load_tables(folder)
    return sorted({k[0] for k in got}), len(got)


AREAS_NAMED = 4                             # more areas than this are counted, not named, so the line stays short


def tables_text(areas: List[str], bits: int) -> str:
    """Settings' line for the tables added: '2 bits for ZZ', or '26,357 bits for 75 areas' (the names then go in
    `areas_tip`), so the page keeps its width however many areas are added."""
    from rstools.naming import plural
    if not areas:
        return "None added"
    where = ", ".join(areas) if len(areas) <= AREAS_NAMED else plural(len(areas), "area")
    return f"{plural(bits, 'bit')} for {where}"


def areas_tip(areas: List[str], per_line: int = 15) -> str:
    """Every area named, a few to a line, for the tooltip of `tables_text`'s line ('' when there are none)."""
    rows = [", ".join(areas[i:i + per_line]) for i in range(0, len(areas), per_line)]
    return "Areas: " + ",\n".join(rows) if rows else ""


def remove_tables(folder: Optional[str] = None) -> int:
    """Every table taken away; how many files were removed."""
    folder = folder or tables_dir()
    n = 0
    if os.path.isdir(folder):
        for name in os.listdir(folder):
            if name.lower().endswith(TABLE_TAILS):
                os.remove(os.path.join(folder, name))
                n += 1
    return n
