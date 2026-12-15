"""Live's trains placed in a helper process (rstools/livefeed/placing.py): it is told only what changed, reads the
kept day's timetable itself, and places the trains as the window's own process does. Synthetic data only."""
from __future__ import annotations

import datetime as dt
import json
import os

import pytest

from rstools.livefeed import model, placing, schedule
from test_livefeed import TRUST, _schedule  # noqa: E402


def _world():
    from rstools.network import model as net_model
    net = net_model.Network()
    net.places = {"TESTA": (0.0, 0.0), "TESTJ": (50.0, 0.0), "TESTB": (100.0, 0.0)}
    plan = schedule.day_plans([_schedule("A1", "P")], dt.date(2026, 12, 7))[0]
    live = model.LiveState(model.Reference())
    act = [{"header": {"msg_type": "0001"}, "body": {"train_id": "871A23MZ07", "train_uid": "A1",
                                                    "creation_timestamp": "1765100000000"}}]
    live.take("TRAIN_MVT_ALL_TOC", json.dumps(act).encode())
    live.take("TRAIN_MVT_ALL_TOC", TRUST)
    return net, plan, live.now(at=1765100100)


def _as_tuples(spots):
    return [(s.train.headcode, round(s.x, 6), round(s.y, 6), s.heading, s.planned, s.plan is not None)
            for s in spots]


def test_the_helpers_step_places_trains_as_placing_here_does():
    net, plan, trains = _world()
    t = 8 * 3600 + 165 + 180
    for smooth in (True, False):                     # (moved smoothly by its timetable; or only where reported:
        here = placing.Placing().spots(net, list(trains), t, {"A1": plan}, None, set(), smooth=smooth)
        apart = placing.Apart()                      #  no place known for its last report here, so not shown)
        job = apart.job(net, trains, t, {"A1": plan}, None, set(), smooth=smooth)
        got = placing.step(job)
        rebuilt = placing.rebuilt(got, list(trains), {"A1": plan})
        assert _as_tuples(rebuilt) == _as_tuples(here) and len(here) == int(smooth)


def test_each_job_carries_only_what_changed():
    net, plan, trains = _world()
    apart = placing.Apart()
    plans = {"A1": plan}
    first = apart.job(net, trains, 0.0, plans, None, set())
    assert first.net is not None and first.plans == [("A1", plan)] and first.ref_files is None
    again = apart.job(net, trains, 1.0, plans, None, apart._bad)
    assert again.net is None and again.plans is None and again.changed is None and again.bad is None
    other = schedule.day_plans([_schedule("B2", "P", head="2B02")], dt.date(2026, 12, 7))[0]
    more = apart.job(net, trains, 2.0, {"B2": other}, None, apart._bad)
    assert more.changed == [("B2", other)] and more.dropped == ["A1"] and more.plans is None


def test_a_kept_days_timetables_are_read_by_the_helper_not_sent(tmp_path):
    net, plan, trains = _world()
    day = dt.date(2026, 12, 7)
    schedule.save_day([plan], day, str(tmp_path))
    kept = schedule.load_day(day, str(tmp_path))
    apart = placing.Apart()
    apart.kept_day(day.isoformat(), kept, str(tmp_path))
    job = apart.job(net, trains, 0.0, {p.uid: p for p in kept}, None, set())
    assert job.plans == [("A1", ("2026-12-07", "A1"))]               # (a name, not the timetable)
    placing._STATE.clear()
    placing.step(job)
    assert placing._STATE["plans"]["A1"].uid == "A1"


@pytest.mark.skipif(os.environ.get("TPT_NO_HELPERS") == "1", reason="helper processes are not allowed here")
def test_the_helper_process_places_the_trains_once_it_is_ready():
    import time
    net, plan, trains = _world()
    t = 8 * 3600 + 165 + 180
    apart = placing.Apart()
    try:
        apart.warm_up(apart.job(net, trains, t, {"A1": plan}, None, set()))
        assert apart.warming
        apart.warm_up(apart.job(net, trains, t, {"A1": plan}, None, set()))     # (once only)
        end = time.monotonic() + 60
        while not apart.ready() and time.monotonic() < end:
            time.sleep(0.05)
        assert apart.ready()
        got = apart.place(apart.job(net, trains, t, {"A1": plan}, None, set(), smooth=True))
        here = placing.Placing().spots(net, list(trains), t, {"A1": plan}, None, set(), smooth=True)
        assert _as_tuples(placing.rebuilt(got, list(trains), {"A1": plan})) == _as_tuples(here) and here
    finally:
        apart.close()


def test_a_failed_helper_is_told_everything_again_then_given_up():
    net, plan, trains = _world()
    apart = placing.Apart()
    apart.job(net, trains, 0.0, {"A1": plan}, None, set())
    apart._failed()
    again = apart.job(net, trains, 0.0, {"A1": plan}, None, set())
    assert again.net is not None and again.plans is not None and not apart.gave_up
    apart._failed()
    assert apart.gave_up and not apart.ready()


def test_a_failed_helper_is_started_again_after_a_pause(monkeypatch):
    """One failure (a placing that took too long under load, say) ended the helper for the rest of the session, so
    every train was placed in the window's own process: it is started again at a warm_up RESTART_AFTER later."""
    import threading
    net, plan, trains = _world()
    apart = placing.Apart()
    started = threading.Event()
    monkeypatch.setattr(apart, "_start", lambda: started.set() or False)       # (no process started here)
    apart._failed()
    assert not apart.gave_up and not apart._closed
    apart.warm_up(apart.job(net, trains, 0.0, {"A1": plan}, None, set()))
    assert not started.wait(0.3)                                               # (failed just now: not yet)
    monkeypatch.setattr(placing, "RESTART_AFTER", 0.0)
    apart.warm_up(apart.job(net, trains, 0.0, {"A1": plan}, None, set()))
    assert started.wait(5)


def test_a_closed_helper_stays_closed():
    """Live off ends the helper for good: a placing thread still running can neither start it again nor use it."""
    net, plan, trains = _world()
    apart = placing.Apart()
    apart.close()
    apart.warm_up(apart.job(net, trains, 0.0, {"A1": plan}, None, set()))
    assert not apart.warming and apart._pool is None and not apart.ready()
    with pytest.raises(placing.HelperClosed):                       # (an OSError the window does not log)
        apart.place(apart.job(net, trains, 0.0, {"A1": plan}, None, set()))
    assert apart.fails == 0                                          # (not counted as a failure)


def test_a_timetable_matched_in_the_helper_is_the_trains_here_too():
    net, plan, trains = _world()
    (tr,) = trains
    tr.uid = "VSTP1"                                                 # (a UID the timetables do not have)
    got = placing.Placed([(0, 1.0, 0.0, None, None, 0.0)], [(0, "A1")], None)
    (spot,) = placing.rebuilt(got, [tr], {"A1": plan})
    assert tr.uid == "A1" and spot.plan is not None
