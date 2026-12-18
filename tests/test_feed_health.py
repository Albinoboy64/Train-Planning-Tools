"""The daily Live feed health check (packaging/feed_health.py): it listens to a fake feed, reads every message as
Live does, and reports only what changed since the days before: a quiet feed, a new kind of message or field, a
TD field gone, unread reports, a weekly speed restrictions file missing, empty or old."""
from __future__ import annotations

import importlib.util
import json
import os

from tests.test_livefeed import TD, TRUST, FakeFeed

from shared_fixtures import ROOT


def _job():
    spec = importlib.util.spec_from_file_location("feed_health", os.path.join(ROOT, "packaging", "feed_health.py"))
    job = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(job)
    return job


GOOD_TSR = {"read": True, "groups": 3, "restrictions": 40, "age_days": 2.0}


def test_it_listens_and_tallies_each_kind_and_its_fields_never_the_messages():
    job = _job()
    feed = FakeFeed(frames=[("TD_ALL_SIG_AREA", TD), ("TRAIN_MVT_ALL_TOC", TRUST)])
    try:
        seen = job.listen("me@example.com", "right", 1.0, host="127.0.0.1", port=feed.port, tick=0.1,
                          say=lambda t: None)
    finally:
        feed.close()
    assert seen["td"]["messages"] == 2 and seen["trust"]["messages"] == 1 and seen["trust"]["unread"] == 0
    assert seen["td"]["kinds"]["CA_MSG"] == ["area_id", "descr", "from", "msg_type", "time", "to"]
    assert "train_id" in seen["trust"]["kinds"]["0003"]
    assert "871A23MZ07" not in json.dumps(seen) and "1A23" not in json.dumps(seen)


def test_only_what_changed_is_reported():
    job = _job()
    before = {"td": {"messages": 900, "kinds": {"CA_MSG": ["area_id", "descr", "from", "time", "to"]}},
              "trust": {"messages": 300, "kinds": {"0003": ["train_id", "loc_stanox"]}}, "trains": 50}
    same = json.loads(json.dumps(before))
    same["tsr"] = GOOD_TSR
    assert job.changes(same, before) == []
    assert job.changes(dict(same, trust={"messages": 300, "kinds": {"0003": ["train_id"]}}), before) == []
    now = {"td": {"messages": 800, "kinds": {"CA_MSG": ["area_id", "descr", "from", "time"], "CX_MSG": ["x"]}},
           "trust": {"messages": 0}, "trains": 0,
           "tsr": {"read": True, "groups": 3, "restrictions": 40, "age_days": 12.0}}
    found = job.changes(now, before)
    assert any("not seen before: CX_MSG" in f for f in found)
    assert any("CA_MSG no longer has: to" in f for f in found)
    assert any(f.startswith("TRUST sent nothing") for f in found)
    assert any("12 days old" in f for f in found)
    assert job.changes(dict(same, tsr={"read": False, "problem": "HTTP 404"}), before)[0].endswith("HTTP 404.")
    unread = dict(same, trust={"messages": 300, "kinds": {"0003": ["train_id"]}, "unread": 20})
    assert "could not read 20 of 300" in job.changes(unread, before)[0]


def test_what_was_seen_builds_up_day_by_day(tmp_path, monkeypatch):
    job = _job()
    before = {"trust": {"kinds": {"0003": ["platform", "train_id"]}}, "td": {"kinds": {"SF_MSG": ["data"]}}}
    now = {"trust": {"kinds": {"0003": ["train_id"]}}, "td": {"kinds": {"CA_MSG": ["to"]}}}
    kept = job.remembered(before, now)
    assert kept["trust"]["kinds"]["0003"] == ["platform", "train_id"] and set(kept["td"]["kinds"]) == {
        "CA_MSG", "SF_MSG"}
    monkeypatch.delenv("NR_FEED_USERNAME", raising=False)
    assert job.main(["--out", str(tmp_path / "seen.json")]) == 2
    monkeypatch.setenv("NR_FEED_USERNAME", "me@example.com")
    monkeypatch.setenv("NR_FEED_PASSWORD", "right")
    monkeypatch.setattr(job, "listen", lambda *a, **k: {"td": {"messages": 0}, "trust": {"messages": 0}})
    monkeypatch.setattr(job, "tsr_state", lambda url="": GOOD_TSR)
    report = tmp_path / "report.md"
    assert job.main(["--out", str(tmp_path / "seen.json"), "--report", str(report)]) == 0
    assert "TD sent nothing" in report.read_text(encoding="utf-8")
    assert json.loads((tmp_path / "seen.json").read_text(encoding="utf-8"))["tsr"] == GOOD_TSR


def test_a_missing_weekly_file_is_not_called_empty():
    """Issue #13 said the file "holds no restrictions" when the tsr-weekly job had never published one (5.0.1)."""
    import feed_health as job
    said = job.changes({"tsr": {"read": True, "groups": 0, "restrictions": 0, "age_days": None}}, {})
    assert any("missing or empty" in line for line in said)
    assert not any("holds no restrictions" in line for line in said)
