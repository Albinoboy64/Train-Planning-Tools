"""packaging/live_check.py, the saved check of Live's train and signal placing (run by hand on real Live recordings,
which never come into the repository). Here only its comparison, its refusal of a store in the repository, its TRUST
messages and a tiny made-up recording played through the same replay."""
import gzip
import importlib.util
import json
import os

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture(scope="module")
def lc():
    spec = importlib.util.spec_from_file_location("live_check", os.path.join(ROOT, "packaging", "live_check.py"))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_results_stay_outside_the_repository(lc, tmp_path):
    with pytest.raises(lc.CheckError):
        lc.outside_repo(os.path.join(ROOT, "build", "checks"))
    with pytest.raises(lc.CheckError):
        lc.outside_repo(ROOT)
    assert lc.outside_repo(str(tmp_path)) == str(tmp_path)
    assert lc.main(["accept", "--store", os.path.join(ROOT, "build", "live")]) == 2


def _train(e, n, berth="0102", how="signal"):
    return [[e, n], how, [e, n], how, "QQ", berth, "MADEUP"]


def _result(trains, signals, when="2026-01-05 10:00Z"):
    return {"samples": {when: {"trains": trains, "signals": signals}}, "every": 15, "counts": {"td": 3, "trust": 1}}


def test_moved_appeared_vanished_changed_and_unchanged(lc):
    old = _result({"1A01 - QQ": _train(1000, 2000), "1A02 - QQ": _train(5000, 5000),
                   "1A03 - QQ": _train(7000, 7000), "1A04 - QQ": _train(9000, 9000),
                   "1A05 - QQ": _train(100, 100)},
                  {"signal QQ 0102": [[10, 10], False, ""], "signal QQ 0104": [[20, 20], True, ""],
                   "track QQ 0106": [[30, 30], True, ""]})
    new = _result({"1A01 - QQ": _train(1003, 2004),                 # 5 m: not moved
                   "1A02 - QQ": _train(5006, 5000),                 # 6 m: moved
                   "1A03 - QQ": _train(7000, 7000, berth="0104"),   # same place, another berth: changed
                   "1A06 - QQ": _train(1, 1),                       # appeared
                   "1A05 - QQ": [None, "", None, "", "QQ", "", ""]},  # no longer placed: moved
                  {"signal QQ 0102": [[10, 10], True, ""],           # cleared: changed
                   "signal QQ 0104": [[20, 40], True, ""],           # moved
                   "signal QQ 0108": [[50, 50], False, "QQ108"]})    # appeared (and the track circuit vanished)
    diff = lc.compare(old, new)
    keys = {k: [row[1] for row in diff["trains"][k]] for k in lc.KINDS}
    assert keys == {"moved": ["1A02 - QQ", "1A05 - QQ"], "changed": ["1A03 - QQ"], "appeared": ["1A06 - QQ"],
                    "vanished": ["1A04 - QQ"]}
    sigs = {k: [row[1] for row in diff["signals"][k]] for k in lc.KINDS}
    assert sigs == {"moved": ["signal QQ 0104"], "changed": ["signal QQ 0102"], "appeared": ["signal QQ 0108"],
                    "vanished": ["track QQ 0106"]}
    assert lc.differs(diff)
    lines = lc.report(diff)
    assert lines[0] == "Trains: 2 moved, 1 changed, 1 appeared, 1 vanished"
    assert lines[1] == "Signals: 1 moved, 1 changed, 1 appeared, 1 vanished"
    assert "   2026-01-05 10:00Z: 5 trains, 4 signals" in lines
    assert any("1A02 - QQ" in line and "[6 m]" in line for line in lines)


def test_the_same_result_has_no_differences_and_other_samples_are_said(lc):
    a = _result({"1A01 - QQ": _train(1, 2)}, {"signal QQ 0102": [[1, 1], False, ""]})
    assert not lc.differs(lc.compare(a, json.loads(json.dumps(a))))
    assert lc.report(lc.compare(a, a)) == []
    b = _result({"1A01 - QQ": _train(1, 2)}, {}, when="2026-01-05 10:15Z")
    diff = lc.compare(a, b)
    assert diff["only_old"] == ["2026-01-05 10:00Z"] and diff["only_new"] == ["2026-01-05 10:15Z"]
    assert lc.differs(diff)
    assert lc.report(diff)[0].startswith("Samples only in the accepted result: 1; only in this check: 1")


def test_many_differences_are_cut_short_unless_shown_in_full(lc):
    old = _result({f"1A{i:02} - QQ": _train(1000 * i, 0) for i in range(30)}, {})
    new = _result({f"1A{i:02} - QQ": _train(1000 * i + 50, 0) for i in range(30)}, {})
    short, full = lc.report(lc.compare(old, new)), lc.report(lc.compare(old, new), full=True)
    assert "   ... and 18 more (show lists them all)" in short
    assert sum("1A" in line for line in full) == 30


def test_a_kept_trust_report_is_read_as_the_feed_would_give_it(lc):
    from rstools.livefeed import model
    ref = model.Reference()
    ref.tiplocs["99901"] = "MADEUP"
    live = model.LiveState(ref)
    kept = {"train_id": "871A23MZ10", "headcode": "1A23", "tiploc": "MADEUP", "stanox": "99901", "event": "departure",
            "actual": 1767607200, "planned": 1767606960, "late": 4, "platform": "2"}
    live.clock = lambda: 1767607200.0
    live.take("REPLAY", json.dumps([lc.trust_item(kept)]).encode())
    (t,) = live.now(1767607200.0)
    assert (t.headcode, t.train_id, t.tiploc, t.late, t.event, t.platform) == ("1A23", "871A23MZ10", "MADEUP", 4,
                                                                               "departure", "2")
    early = dict(kept, late=-3, event="pass")
    assert lc.trust_item(early)["body"]["variation_status"] == "EARLY"
    assert lc.trust_item(early)["body"]["event_type"] == "PASS"
    assert lc.trust_item({"train_id": "1A", "actual": 1}) is None


def test_sample_times_fall_on_the_boundaries_after_the_start(lc):
    assert lc.sample_times(1767607200 + 30, 1767607200 + 3600, 15) == [1767607200 + 900 * k for k in (1, 2, 3, 4)]


def _made_up_inputs(tmp_path):
    """A made-up SMART and CORPUS (berths of an area no describer uses, at a real station's TIPLOC) and a short
    recording written by Live's own recording code, with one kept TRUST report."""
    from rstools.livefeed import recording
    smart = {"BERTHDATA": [{"TD": "QQ", "FROMBERTH": "0101", "TOBERTH": "0102", "STANOX": "99901", "PLATFORM": "1",
                            "EVENT": "A"},
                           {"TD": "QQ", "FROMBERTH": "0102", "TOBERTH": "0104", "STANOX": "99902", "PLATFORM": "",
                            "EVENT": "A"}]}
    corpus = {"TIPLOCDATA": [{"STANOX": "99901", "TIPLOC": "PADTON"}, {"STANOX": "99902", "TIPLOC": "RDNGSTN"}]}
    for name, data in (("smart.json.gz", smart), ("corpus.json.gz", corpus)):
        with gzip.open(tmp_path / name, "wt", encoding="utf-8") as fh:
            json.dump(data, fh)
    start = 1767607200 * 1000                            # (5 January 2026, 10:00 UTC)
    lines = [f"{start + 10_000}\tQQ\tCC\t\t0101\t1A01",
             f"{start + 70_000}\tQQ\tCA\t0101\t0102\t1A01",
             f"{start + 80_000}\tQQ\tSF\t01\t04",
             f"{start + 400_000}\tQQ\tCC\t\t0101\t2B02",
             f"{start + 1_000_000}\tQQ\tCA\t0102\t0104\t1A01",
             f"{start + 1_900_000}\tQQ\tSF\t01\t00",
             f"{start + 2_000_000}\tQQ\tCB\t0101\t\t2B02"]
    recording.append(lines, str(tmp_path / "td-recordings"), now=start / 1000)
    kept = {"train_id": "871A01MZ10", "headcode": "1A01", "tiploc": "PADTON", "stanox": "99901", "event": "departure",
            "actual": 1767607200 + 75, "planned": 1767607200, "late": 1, "platform": "1"}
    (tmp_path / "trust-2026-01-05.jsonl").write_text(json.dumps(kept) + "\nnot json\n", encoding="utf-8")
    return tmp_path


def test_a_made_up_recording_is_replayed_the_same_each_time(lc, tmp_path):
    data = _made_up_inputs(tmp_path)
    inputs = lc.find_inputs(str(data))
    assert [os.path.basename(p) for p in inputs["td"]] == ["td-2026-01-05.txt.gz"]
    first = lc.replay(inputs, every=15, log=lambda _s: None)
    assert sorted(first["samples"]) == ["2026-01-05 10:15Z", "2026-01-05 10:30Z"]
    assert first["counts"] == {"td": 7, "trust": 1}
    early = first["samples"]["2026-01-05 10:15Z"]["trains"]
    assert sorted(early) == ["1A01 871A01MZ10 QQ", "2B02 - QQ"]
    assert early["1A01 871A01MZ10 QQ"][4:] == ["QQ", "0102", "PADTON"]
    assert early["1A01 871A01MZ10 QQ"][0] is not None    # (placed: at its berth's signal, else at Paddington)
    late = first["samples"]["2026-01-05 10:30Z"]["trains"]
    assert late["1A01 871A01MZ10 QQ"][4:] == ["QQ", "0104", "RDNGSTN"]
    assert "2B02 - QQ" not in late                       # (not heard of for 20 minutes: no longer shown)
    again = lc.replay(inputs, every=15, log=lambda _s: None)
    assert json.dumps(again, sort_keys=True) == json.dumps(first, sort_keys=True)
    assert not lc.differs(lc.compare(first, again))
    assert lc.summary(again) == lc.summary(first)
    assert lc.summary(first)[0].startswith("2 samples every 15 minutes, 2026-01-05 10:15Z to 2026-01-05 10:30Z, "
                                           "from 7 train describer messages and 1 TRUST reports")
    shorter = lc.replay(inputs, every=15, hours=0.3, log=lambda _s: None)
    assert sorted(shorter["samples"]) == ["2026-01-05 10:15Z"]


def test_a_day_with_no_recording_is_refused(lc, tmp_path):
    data = _made_up_inputs(tmp_path)
    with pytest.raises(lc.CheckError):
        lc.find_inputs(str(data), "2026-01-06")
