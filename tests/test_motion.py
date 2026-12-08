"""Trains pick up speed leaving a stop and slow into one (rstools.network.motion), and keep to their own side of
the railway on the network view (rstools.network.model._left_track). Synthetic tracks only."""
import pytest

from rstools.network import model, motion, paths


def test_a_train_from_a_stop_starts_slowly_and_then_runs_faster_than_an_even_pace():
    secs = 300.0
    assert motion.gone(0.2, secs, True, False) < 0.2
    assert motion.gone(0.9, secs, True, False) - motion.gone(0.8, secs, True, False) > 0.1
    assert motion.gone(0.0, secs, True, True) == 0.0 and motion.gone(1.0, secs, True, True) == 1.0


def test_a_train_passing_both_ends_runs_at_an_even_pace():
    assert motion.gone(0.37, 200.0, False, False) == pytest.approx(0.37)


def test_the_share_of_the_way_only_ever_grows_and_when_is_its_opposite():
    last = -1.0
    for i in range(101):
        d = motion.gone(i / 100, 240.0, True, True, 3000.0)
        assert d >= last
        last = d
        assert motion.when(d, 240.0, True, True, 3000.0) == pytest.approx(i / 100, abs=1e-6)


def test_with_its_length_known_the_cruising_speed_sets_how_long_it_takes_to_pick_up_speed():
    ta, tb = motion.phases(120.0, True, True, 1500.0)          # 1.5 km in 2 minutes, from a stop to a stop
    v = ta * motion.ACCEL
    assert 1500.0 == pytest.approx(v * (120.0 - ta / 2 - tb / 2), rel=1e-6)
    assert tb == pytest.approx(v / motion.BRAKE)


def test_a_leg_too_short_for_its_time_still_ends_at_the_far_end():
    assert motion.gone(1.0, 30.0, True, True, 5000.0) == 1.0   # (no cruising speed fits: speeding up and slowing)
    assert 0.0 < motion.gone(0.5, 30.0, True, True, 5000.0) < 1.0


def _two_tracks() -> paths.Railway:
    """Two tracks running east, 5 m apart: the north one (y smaller, as the screen) and the south one."""
    graph = {"nodes": [[0, 1005], [10000, 1005], [0, 1000], [10000, 1000]], "edges": [[0, 1, []], [2, 3, []]]}
    return paths.Railway(graph, lambda e, n: (e / model.UNIT, (2000 - n) / model.UNIT))


def test_with_no_booked_track_a_train_keeps_to_the_left_of_the_way_it_runs():
    rail = _two_tracks()
    p = (50.0, 9.975)                                          # between the two tracks
    east = model._left_track(rail, p, (0.0, 9.975), (100.0, 9.975), True)
    west = model._left_track(rail, p, (100.0, 9.975), (0.0, 9.975), True)
    assert east is not None and west is not None
    assert east[1] == pytest.approx(9.95)                      # eastbound: the north track (on its left)
    assert west[1] == pytest.approx(10.0)                      # westbound: the south one


def test_a_train_from_the_day_before_is_on_its_way_after_midnight():
    from types import SimpleNamespace
    net = model.Network()
    net.routes = [SimpleNamespace(runs=lambda d: d == 0)]                 # Monday's 23:50 to 00:20
    net.timelines = [([23 * 3600 + 50 * 60, 24 * 3600 + 20 * 60], [(0.0, 0.0), (30.0, 0.0)])]
    assert [s.index for s in model.trains_at(net, 5 * 60, day=1)] == [0]  # Tuesday 00:05: half way
    assert model.trains_at(net, 5 * 60, day=0) == []                       # (not Monday 00:05)
    assert model.trains_at(net, 5 * 60, day=2) == []
