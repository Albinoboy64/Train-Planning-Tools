"""Live trains moved on smoothly from placing to placing (rstools/livefeed/motion.py), the berth or timetable choice
made once a berth, and lateness changes taken up gradually (rstools/livefeed/onmap.py). Synthetic data only."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, List, Optional

import pytest

from rstools.livefeed import motion, onmap
from rstools.livefeed.model import LiveTrain


@dataclass
class Spot:
    x: float
    y: float
    train: Any
    heading: Optional[float] = 0.0
    way_key: Optional[tuple] = None
    way: Optional[List] = None
    gone: float = 0.0


TRAIN = LiveTrain("1A01", 0.0)
BENT = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)]          # 10 units east, then 10 south (network units, y down)


def _along(way, gone, key=("TB", "0001", "0002")):
    x, y, h = _point(way, gone)
    return Spot(x, y, TRAIN, h, key, way, gone)


def _point(way, gone):
    from rstools.livefeed.position import along
    return along(way, gone / motion._length(way))


def _run(mover, spots, start=0.0, every=0.4):
    out = []
    for i, s in enumerate(spots):
        mover.move([s], start + i * every)
        out.append((s.x, s.y))
    return out


def test_a_train_follows_its_berths_way_round_a_bend_never_cutting_the_corner():
    mover = motion.Mover()
    got = _run(mover, [_along(BENT, g) for g in [0.0, 2.0, 9.0, 11.0] + [15.0] * 80])
    for x, y in got:
        assert x == pytest.approx(10.0) or y == pytest.approx(0.0)     # (on the rails: never across the bend)
    assert got[-1] == (pytest.approx(10.0, abs=0.2), pytest.approx(5.0, abs=0.2))   # (caught up)
    gone = [x + y for x, y in got]
    assert gone == sorted(gone)                                          # (only ever forward)


def test_a_train_waits_rather_than_going_back_and_is_taken_back_only_when_it_stays_behind():
    mover = motion.Mover()
    mover.move([Spot(10.0, 0.0, TRAIN, 0.0)], 0.0)
    back = Spot(8.0, 0.0, TRAIN, 0.0)
    mover.move([back], 0.4)
    assert (back.x, back.y) == (10.0, 0.0)                               # (placed 200 m back: it waits)
    later = Spot(8.0, 0.0, TRAIN, 0.0)
    mover.move([later], 0.4 + motion.BACK_WAIT + 1)
    assert later.x < 10.0                                                # (still behind after BACK_WAIT: back)
    side = motion.Mover()
    side.move([Spot(10.0, 0.0, TRAIN, 0.0)], 0.0)
    across = Spot(9.5, 4.0, TRAIN, 0.0)                                  # (on another line beside it: not behind)
    side.move([across], 0.4)
    assert across.y > 0.0


def test_a_train_catches_up_smoothly_and_is_put_in_place_at_once_only_when_far():
    mover = motion.Mover()
    mover.move([Spot(0.0, 0.0, TRAIN, 0.0)], 0.0)
    ahead = Spot(5.0, 0.0, TRAIN, 0.0)                                   # (500 m on at once: caught up over time)
    mover.move([ahead], 0.4)
    assert 0.0 < ahead.x <= motion.FASTEST * motion.FASTEST_SHARE * 0.4 + 5.0 / motion.CATCH_SECS * 0.4
    far = Spot(ahead.x + motion.JUMP + 1, 0.0, TRAIN, 0.0)
    mover.move([far], 0.8)
    assert far.x == pytest.approx(ahead.x + motion.JUMP + 1)            # (kilometres off: put there)


def test_a_train_goes_on_into_its_next_berth_along_the_rails():
    mover = motion.Mover()
    first, second = [(0.0, 0.0), (10.0, 0.0)], [(10.0, 0.0), (10.0, 10.0)]
    mover.move([_along(first, 9.0, ("TB", "0001", "0002"))], 0.0)
    nxt = _along(second, 2.0, ("TB", "0002", "0003"))
    mover.move([nxt], 0.4)
    assert nxt.y == pytest.approx(0.0) or nxt.x == pytest.approx(10.0)  # (round the signal, not across)
    assert nxt.x > 9.0


def test_eased_slows_a_train_nearing_its_signal_without_reaching_it():
    most = 10.0
    assert onmap.eased(5.0, most) == 5.0
    near = [onmap.eased(d, most) for d in (8.5, 9.0, 10.0, 12.0, 20.0, 100.0)]
    assert near == sorted(near) and near[-2] < most and near[-1] <= most and near[0] == pytest.approx(8.5)


def test_a_lateness_change_is_taken_up_gradually_and_never_runs_the_clock_back():
    clocks: dict = {}
    assert onmap.late_eased(clocks, "1A01", 1000.0, 1000.0) == 1000.0
    times, t = [], 1000.0
    for _ in range(400):                                  # (found a minute late: drawn as if 60 s back)
        t += 0.4
        times.append(onmap.late_eased(clocks, "1A01", t, t - 60.0))
    steps = [b - a for a, b in zip([1000.0] + times, times)]
    assert min(steps) >= 0.4 * onmap.LATE_RATE[0] - 1e-9                 # (slows, never goes back)
    assert times[-1] == pytest.approx(t - 60.0)                          # (there in the end)
    assert onmap.late_eased(clocks, "1A01", t + 0.4, t - 5000.0) == t - 5000.0   # (a very big change: at once)


def test_a_trains_berth_or_timetable_is_chosen_once_for_each_berth():
    from rstools.network import model as network

    class Fix:
        def __init__(self, x):
            self.x, self.y, self.heading = x, 0.0, 0.0

    class Pos:
        where = 0.0

        def fix(self, plan, at):
            return Fix(self.where)

    pos = Pos()
    signals = {"0002": (10.0, 0.0, 0.0), "0003": (100.0, 0.0, 0.0)}

    def berth_at(area, berth):
        return signals.get(berth)
    tr = LiveTrain("1A01", 0.0, area="TB", berth="0002", uid="A1")
    chosen: dict = {}
    net = network.Network()

    def how():
        (s,) = onmap.placed(net, [tr], 8 * 3600, {"A1": object()}, pos, berth_at=berth_at, now=0.0, chosen=chosen)
        return s.how
    assert how() == "signal"                              # (the timetable puts it near its berth's signal)
    pos.where = 10.0 + onmap.SNAP_REACH + 5               # (its timetable has moved on: still in that berth)
    assert how() == "signal"
    tr.berth = "0003"                                     # (stepped: chosen afresh)
    pos.where = 100.0 - onmap.SNAP_REACH - 50
    assert how() == "timetable"
    chosen.clear()
    tr.berth, pos.where = "0002", 60.0
    assert math.dist((pos.where, 0.0), signals["0002"][:2]) > onmap.SNAP_REACH
    assert how() == "timetable"                           # (without a choice kept: as before)
