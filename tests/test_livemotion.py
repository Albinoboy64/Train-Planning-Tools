"""Live trains moved on smoothly from placing to placing (rstools/livefeed/motion.py), the berth or timetable choice
made once a berth, and lateness changes taken up gradually (rstools/livefeed/onmap.py). Synthetic data only."""
from __future__ import annotations

import math
from dataclasses import dataclass
from types import SimpleNamespace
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


def _speeds(points, every=0.4):
    return [math.dist(p, q) / every for p, q in zip(points, points[1:])]


def test_a_train_follows_its_berths_way_round_a_bend_never_cutting_the_corner():
    mover = motion.Mover()
    placings = [min(i * 0.12, 18.0) for i in range(200)]                 # (30 m/s, then it stands at 1.8 km)
    got = _run(mover, [_along(BENT, g) for g in placings])
    for x, y in got:
        assert x == pytest.approx(10.0) or y == pytest.approx(0.0)     # (on the rails: never across the bend)
    assert got[-1] == (pytest.approx(10.0, abs=0.05), pytest.approx(8.0, abs=0.05))   # (stopped where placed)
    gone = [x + y for x, y in got]
    assert gone == sorted(gone)                                          # (only ever forward)


def test_a_train_keeps_its_pace_and_changes_speed_gradually_when_its_placing_leaps_and_stands():
    """The placing runs at 30 m/s, leaps 300 m on (its berth stepped sooner than thought), then stands at the next
    signal: the train drawn neither races nor stops dead; it speeds up a little, then slows to stop at the signal."""
    mover = motion.Mover()
    way = [(0.0, 0.0), (100.0, 0.0)]
    placings = [i * 0.12 for i in range(60)]                             # (7.2 units in 24 s)
    placings += [placings[-1] + 3.0 + i * 0.12 for i in range(1, 30)]    # (300 m on: under JUMP, caught up)
    placings += [placings[-1] + 0.12 * i - 0.006 * i * i for i in range(1, 11)]   # (slowing to the signal, as a
    #                                                                       berth's placing does: onmap.eased)
    placings += [placings[-1]] * 250                                     # (stands)
    got = _run(mover, [_along(way, g, ("TB", "0001", "0002")) for g in placings])
    speeds = [v * 100 for v in _speeds(got)]                             # (m/s)
    steady = 0.3 * 100
    assert max(speeds) <= max(steady * motion.MORE, steady + motion.MORE_AT_LEAST * 100) + 1.0   # (never races)
    every2 = [v * 100 for v in _speeds(got[::5], 2.0)]                 # (over 2 s: m/s)
    changes = [(b - a) / 2.0 for a, b in zip(every2[1:], every2[2:])]    # (m/s each second)
    assert max(changes) <= motion.ACCEL * 100 + 0.2                     # (speeds up gently)
    assert min(changes) >= -2.5                                          # (brakes evenly: its placing stood ahead;
    assert min(changes[:16]) >= -motion.BRAKE * 100 - 0.2               # no harder while it ran on)
    assert got[-1][0] == pytest.approx(placings[-1], abs=0.05)                                 # (at the signal)
    assert all(x <= placings[-1] + 1e-6 for x, _y in got)                                       # (never past it)


def test_a_train_placed_on_another_stretch_of_rails_moves_along_it_not_across_the_land():
    """Drawn on its timetable's way, then placed by its berth on rails 30 m beside it that turn off south: it goes
    across to them and along them round the corner, never in a straight line over the land."""
    mover = motion.Mover()
    leg = [(-20.0, 0.0), (40.0, 0.0)]
    for i in range(30):
        mover.move([_along(leg, 20.0 + i * 0.12, ("leg", "A", "B", 0))], i * 0.4)
    berth = [(0.0, 0.3), (10.0, 0.3), (10.0, 20.0)]
    on = [_along(berth, 15.0 + i * 0.12) for i in range(150)]
    got = _run(mover, on, start=30 * 0.4)
    for x, y in got:
        assert y <= 0.3 + 1e-6 or x == pytest.approx(10.0)              # (along the rails round the corner)
    assert got[-1][1] > 5.0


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
    assert 0.0 < ahead.x <= motion.FASTEST * 0.4 + 1e-9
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
            self.way_key, self.way, self.gone = None, None, 0.0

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
    chosen.clear()
    pos.near_route = lambda plan, p, reach: math.dist(p, (10.0, 0.0)) <= reach    # (its journey passes 0002)
    assert how() == "signal"                              # (running early or late: its berth is used)
    del pos.near_route
    chosen.clear()
    net.places = {"TESTA": (12.0, 0.0)}
    tr.tiploc = "TESTA"                                   # (last reported beside that signal: its berth is used)
    assert how() == "signal"


def test_a_place_near_a_trains_booked_journey():
    from rstools.livefeed import position
    places = {"TESTA": (0.0, 0.0), "TESTJ": (50.0, 0.0), "TESTB": (50.0, 50.0)}
    plan = SimpleNamespace(calls=[SimpleNamespace(tiploc=t) for t in ("TESTA", "TESTJ", "NOWHERE", "TESTB")])
    pos = position.Positioner(places.get, lambda *a: None)
    assert pos.near_route(plan, (25.0, 2.0), 3.0) and pos.near_route(plan, (52.0, 30.0), 3.0)
    assert not pos.near_route(plan, (25.0, 20.0), 3.0) and not pos.near_route(plan, (-5.0, 0.0), 3.0)


def test_trains_are_shown_only_where_reported_unless_moved_smoothly():
    """Not smooth (the default): a train in a berth is drawn just before its signal, never run along toward it or
    placed by its timetable; a train whose berth's signal is far from its timetable (matched wrongly), or with no
    berth, is at the place last reported. Smooth: as before, placed by its timetable or along its berth's run."""
    from rstools.network import model as network

    class Fix:
        def __init__(self, x):
            self.x, self.y, self.heading = x, 0.0, 0.0
            self.way_key, self.way, self.gone = None, None, 0.0

    class Pos:
        where = 50.0
        asked = 0

        def fix(self, plan, at):
            self.asked += 1
            return Fix(self.where)

    pos = Pos()
    signals = {"0002": (60.0, 0.0, 0.0)}
    net = network.Network()
    net.places = {"TESTA": (5.0, 5.0)}
    run = [(0.0, 0.0), (60.0, 0.0)]
    tr = LiveTrain("1A01", 0.0, area="TB", berth="0002", uid="A1", tiploc="TESTA", came_from="0001",
                   stepped=990.0)

    def placed(smooth, **kw):
        return onmap.placed(net, [tr], 8 * 3600, {"A1": object()}, pos, berth_at=lambda a, b: signals.get(b),
                            berth_way=lambda a, b, c: run, now=1000.0, smooth=smooth, **kw)
    (s,) = placed(False)
    assert s.how == "signal" and s.x == pytest.approx(60.0 - onmap.BEHIND_SIGNAL) and s.way is None
    (s,) = placed(True)
    assert s.how == "step" and s.x < 60.0 - onmap.BEHIND_SIGNAL                 # (smooth: on its way to it)
    pos.where = 60.0 + onmap.SNAP_REACH + 5                                     # (its berth matched wrongly)
    (s,) = placed(False)
    assert s.how == "place" and (s.x, s.y) == (5.0, 5.0)
    (s,) = placed(True)
    assert s.how == "timetable"
    tr.berth, asked = "", pos.asked                                             # (no berth: at its place, its
    (s,) = placed(False)                                                        #  timetable not even asked)
    assert s.how == "place" and pos.asked == asked


def test_a_train_heard_of_twice_is_placed_by_its_timetable_once():
    """Two records of one train (one train describer record lingering, say), both matched to its timetable: only
    one is placed by it (the one in a berth whose signal is known, else the newest); the other is where it was
    reported, not drawn on top of it."""
    from rstools.network import model as network

    class Fix:
        def __init__(self):
            self.x, self.y, self.heading = 40.0, 0.0, 0.0
            self.way_key, self.way, self.gone = ("leg", "A", "B", 0), [(0.0, 0.0), (100.0, 0.0)], 40.0

    class Pos:
        def fix(self, plan, at):
            return Fix()

    net = network.Network()
    net.places = {"TESTA": (5.0, 5.0)}
    old = LiveTrain("1A01", 100.0, uid="A1", tiploc="TESTA", key="1A01-1")
    new = LiveTrain("1A01", 200.0, uid="A1", key="1A01-2")
    got = {s.train.key: s for s in onmap.placed(net, [old, new], 8 * 3600, {"A1": object()}, Pos(), smooth=True)}
    assert got["1A01-2"].how == "timetable" and got["1A01-1"].how == "place"
    assert (got["1A01-1"].x, got["1A01-1"].y) == (5.0, 5.0)
    signals = {"0002": (60.0, 0.0, 0.0)}
    old.area, old.berth = "TB", "0002"                    # (the older one in a known berth: that one is used)
    got = {s.train.key: s for s in onmap.placed(net, [old, new], 8 * 3600, {"A1": object()}, Pos(),
                                                   berth_at=lambda a, b: signals.get(b), smooth=True)}
    assert got["1A01-1"].how == "signal" and "1A01-2" not in got


def test_trains_waiting_at_a_signal_queue_back_along_the_run_they_came_in_by():
    """A signal whose facing in TPS is the wrong way round (pi, against the trains): two trains waiting at it are
    drawn short of it along the run they came in by, the second further back, never beyond the signal."""
    from rstools.network import model as network
    run = [(0.0, 0.0), (60.0, 0.0)]
    signals = {"0002": (60.0, 0.0, math.pi)}
    first = LiveTrain("1A01", 0.0, area="TB", berth="0002", came_from="0001", stepped=10.0, key="a")
    second = LiveTrain("2B02", 0.0, area="TB", berth="0002", came_from="0001", stepped=20.0, key="b")
    for smooth in (False, True):
        got = {s.train.key: s for s in onmap.placed(network.Network(), [first, second], 8 * 3600, None, None,
                                                       berth_at=lambda a, b: signals.get(b),
                                                       berth_way=lambda a, b, c: run, now=1000.0, smooth=smooth)}
        assert got["a"].x == pytest.approx(60.0 - onmap.BEHIND_SIGNAL) and got["a"].y == 0.0
        assert got["b"].x == pytest.approx(60.0 - onmap.BEHIND_SIGNAL - onmap.SPREAD * 0.5)
        assert got["b"].heading == pytest.approx(0.0)                    # (the way the trains run)


def test_a_train_stepping_into_a_longer_berth_brakes_for_the_new_signal_not_the_old():
    """The run's length the Mover brakes by is the berth it is in now: from a 400 m berth into a 1 km one, it keeps
    running past where the first berth's signal was."""
    from types import SimpleNamespace as NS
    short, long_ = [(0.0, 0.0), (4.0, 0.0)], [(4.0, 0.0), (14.0, 0.0)]
    mover = motion.Mover()
    s = NS(train=LiveTrain("1A01", 0.0, key="k"), x=2.0, y=0.0, heading=0.0, way_key=("TB", "0001", "0002"),
           way=short, gone=2.0, how="step", top=0.0)
    mover.move([s], 0.0)
    run = mover._runs["k"]
    s2 = NS(train=s.train, x=8.0, y=0.0, heading=0.0, way_key=("TB", "0002", "0003"), way=long_, gone=4.0,
            how="step", top=0.0)
    mover.move([s2], 1.0)
    assert run.way is long_ and run.way_len == pytest.approx(10.0)


def test_a_short_berths_queue_carries_on_back_past_the_start_of_its_run():
    """Three trains in a 100 m berth: each drawn further back than the one in front, none on top of another."""
    from rstools.network import model as network
    run = [(0.0, 0.0), (1.0, 0.0)]
    signals = {"0002": (1.0, 0.0, 0.0)}
    trains = [LiveTrain(h, 0.0, area="TB", berth="0002", came_from="0001", stepped=float(i), key=h)
              for i, h in enumerate(("1A01", "2B02", "3C03"))]
    got = onmap.placed(network.Network(), trains, 8 * 3600, None, None, berth_at=lambda a, b: signals.get(b),
                       berth_way=lambda a, b, c: run, now=1000.0)
    xs = sorted(s.x for s in got)
    assert len(set(xs)) == 3 and xs[0] < 0.0


def test_the_speed_over_the_last_berth_is_known_when_trains_are_shown_where_reported():
    """Not smooth: the hover card still has the train's speed through the berth before (from TPS's timing)."""
    from rstools.network import model as network
    run = [(0.0, 0.0), (10.0, 0.0)]
    signals = {"0002": (10.0, 0.0, 0.0)}
    tr = LiveTrain("1A01", 0.0, area="TB", berth="0002", came_from="0001", before="0000", stepped=990.0,
                   step_secs=30.0, key="k")
    got = onmap.placed(network.Network(), [tr], 8 * 3600, None, None, berth_at=lambda a, b: signals.get(b),
                       berth_way=lambda a, b, c: run, now=1000.0, smooth=False,
                       berth_time=lambda a, b, c: ([0.0, 1000.0], [0.0, 30.0]))
    assert got[0].how == "signal" and got[0].speed > 0
