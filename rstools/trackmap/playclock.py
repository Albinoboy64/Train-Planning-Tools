"""The track map's clock while it plays (no window code): how far the day moves for the time that passed, at a
speed in minutes a second or in real time, the next or previous moment something happens, and a time typed."""
from __future__ import annotations

import re
from typing import Collection, Optional, Sequence, Tuple

from rstools.clock import DAY_SECONDS, typed_secs

DAY_END = 30 * 3600                 # the map's day runs to 06:00 the next morning
FIRST_STEP = 0.1                    # seconds counted for the first picture of a play
LONGEST_STEP = 0.25                 # a stall counts as this long, not a leap
END_TEXT = "The day has ended. Press Play to start it again."
TYPE_TEXT = "is not a time on this map. Type one such as 07:30, or 01:10 +1 for after midnight (up to 06:00 +1)."


class PlayClock:
    """Played at minutes a second: each picture moves the day on by the speed times the time since the last one
    (whole seconds; the part left over carries on and places trains on their way exactly)."""

    def __init__(self) -> None:
        self.last: Optional[float] = None
        self.carry = 0.0

    def reset(self) -> None:
        self.last, self.carry = None, 0.0

    def advance(self, per_second: float, now: float) -> int:
        """Whole seconds of the day to move on (self.carry keeps the part second)."""
        passed = FIRST_STEP if self.last is None else min(LONGEST_STEP, now - self.last)
        self.last = now
        self.carry += per_second * passed
        step = int(self.carry)
        self.carry -= step
        return step


def real_time(last: float, now: float) -> Tuple[int, float, float]:
    """Real time: (whole seconds gone since last, the new last, the part second after it, under 1)."""
    gone = int(now - last)
    if gone > 0:
        last += gone
    return gone, last, min(max(now - last, 0.0), 0.999)


def clamp(t: int) -> int:
    return max(0, min(DAY_END, t))


def past_end(t: int) -> bool:
    return t > DAY_END


def next_day(day: int, days: Collection[int]) -> Optional[int]:
    """The next weekday after `day` (0 = Monday; Sunday runs on to Monday) of those with trains, `days`; None when
    there is no other."""
    return next((d % 7 for d in range(day + 1, day + 7) if d % 7 in days), None)


def turns(t: int, gone: int, day: int, days: Collection[int]) -> Optional[Tuple[int, int]]:
    """Play running from t over the next `gone` seconds goes on into the next day with trains: (that day, its time),
    or None. At midnight when that is tomorrow; played from after midnight, at 06:00 +1, into 06:00 of it. Days
    with no trains between are left out: this day's last trains are run to 06:00 +1, then that day starts at 00:00."""
    nxt = next_day(day, days)
    if nxt is None:
        return None
    if nxt == (day + 1) % 7 and (t < DAY_SECONDS <= t + gone or past_end(t + gone)):
        return nxt, t + gone - DAY_SECONDS
    return (nxt, 0) if past_end(t + gone) else None


def typed_time(text: str) -> Optional[int]:
    """A time typed in the time box as seconds of the map's day: '07:30', '7.30' or '0730' (rstools.clock's typed
    times), with '+1' after it for the next morning, as the box shows it ('01:10 +1'); None for anything else and
    for a time after the day's end."""
    m = re.fullmatch(r"(.*?)\s*(\+\s*1)?\s*", text or "")
    t = typed_secs(m.group(1)) if m else None
    if t is None or m is None:
        return None
    if m.group(2):
        t += DAY_SECONDS
    return t if t <= DAY_END else None


def step_to(events: Sequence[int], t: int, direction: int) -> Optional[int]:
    """The next (direction > 0) or previous moment something happens, or None."""
    nxt = ([x for x in events if x > t][:1] if direction > 0 else [x for x in events if x < t][-1:])
    return nxt[0] if nxt else None
