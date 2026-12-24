"""Live's signalling shared by every copy of the app (rstools.livefeed.shared): the built-in file, the weekly file
fetched from GitHub, how they sit under what a PC learns itself, and the weekly job (packaging/signalling_weekly.py).
All synthetic: no real train describer data, and the feed is a fake one on a local port."""
import gzip
import importlib.util
import io
import json
import os
import time
import urllib.error
import urllib.request

from rstools.livefeed import sclass, shared

from shared_fixtures import ROOT


def _sample(made="2026-12-01", fits=10, berth="0101"):
    return shared.Shared(made, {("ZZ", 1, 0): sclass.Meaning("signal", berth, 1, fits, fits + 2, 0.9)},
                         {("ZZ", 2, 0): [(berth, fits, fits + 1, 0.8)]},
                         {("ZZ", 2, 0): sclass.table_meaning("TCEN"), ("ZZ", 3, 1): sclass.table_meaning("S103")})


def test_a_shared_file_is_read_back_as_written_and_the_same_contents_give_the_same_bytes(tmp_path):
    got = _sample()
    a, b = tmp_path / "a.json.gz", tmp_path / "b.json.gz"
    shared.save(got, str(a))
    shared.save(got, str(b))
    assert a.read_bytes() == b.read_bytes()
    back = shared.read(str(a))
    assert back.made == "2026-12-01" and back.meanings == got.meanings and back.sections == got.sections
    assert {k: m.name for k, m in back.tables.items()} == {("ZZ", 2, 0): "TCEN", ("ZZ", 3, 1): "S103"}
    data = json.loads(gzip.decompress(a.read_bytes()))
    assert sorted(data) == ["links", "made", "meanings", "sections", "tables", "version"]   # (never messages)


def test_lines_that_are_not_as_they_should_be_are_left_out(tmp_path):
    data = {"version": 1, "made": "2026-12-01",
            "meanings": {"ZZ:01:0": ["signal", "0101", 1, 3, 5, 0.9], "ZZ:01:9": ["signal", "0101", 1, 3, 5, 0.9],
                         "bad": ["signal", "0101", 1, 3, 5, 0.9], "ZZ:02:0": ["route", "0101", 1, 3, 5, 0.9],
                         "ZZ:03:0": ["track", "", 1, 3, 5, 0.9], "ZZ:04:0": ["track", "0104", 2, 3, 5, 0.9],
                         "ZZ:05:0": ["track", "0105", 0, 3, 5, 7]},
            "sections": {"ZZ:06:0": [["0106", 4, 5, 0.5], ["x"]], "ZZ:07:0": "no"},
            "tables": {"ZZ:08:0": "TCEN", "ZZ:09:0": 5, "ZZ:0A:0": "  "}}
    got = shared.from_data(data)
    assert list(got.meanings) == [("ZZ", 1, 0)]
    assert got.sections == {("ZZ", 6, 0): [("0106", 4, 5, 0.5)]} and list(got.tables) == [("ZZ", 8, 0)]
    assert not shared.from_data(dict(data, version=2)) and not shared.from_data([1])
    path = tmp_path / "x.json.gz"
    path.write_bytes(b"not gzip")
    assert not shared.read(str(path)) and not shared.read(str(tmp_path / "none.json.gz"))


def test_a_few_hours_listening_never_undoes_what_more_listening_found():
    old = _sample(fits=50, berth="0101")
    new = _sample("2026-12-09", fits=5, berth="0199")
    new.meanings[("ZZ", 4, 0)] = sclass.Meaning("track", "0104", 1, 4, 6, 0.8)
    new.tables[("ZZ", 1, 0)] = sclass.table_meaning("S101")          # (a table now names the learned bit)
    got = shared.merged(old, new)
    assert got.made == "2026-12-09"
    assert ("ZZ", 1, 0) not in got.meanings and got.meanings[("ZZ", 4, 0)].berth == "0104"
    assert got.sections[("ZZ", 2, 0)][0][0] == "0101"                 # (50 occupations beat 5)
    assert shared.merged(new, old).sections[("ZZ", 2, 0)][0][0] == "0101"


def test_the_weekly_file_is_fetched_kept_and_used_over_the_built_in_one(tmp_path, monkeypatch):
    weekly = _sample("2026-12-09", fits=99, berth="0199")
    body = gzip.compress(json.dumps(shared.as_data(weekly)).encode())
    asked = []

    class Reply(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def answer(req, timeout=0):
        asked.append(req.full_url)
        if answer.missing:
            raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO())
        return Reply(answer.body)
    answer.missing, answer.body = True, body
    monkeypatch.setattr(urllib.request, "urlopen", answer)
    kept = str(tmp_path / "kept.json.gz")
    assert shared.fetch_weekly(where=kept) is False and not os.path.exists(kept)      # (the job has not run yet)
    answer.missing = False
    assert shared.fetch_weekly(where=kept) is True and os.path.isfile(kept)
    assert shared.fetch_weekly(where=kept) is False and len(asked) == 2           # (not again for six hours)
    assert shared.fetch_weekly(where=kept, now=time.time() + shared.WEEKLY_EVERY + 1) is True
    answer.body = b"not a shared file"
    try:
        shared.fetch_weekly(where=kept, now=time.time() + shared.WEEKLY_EVERY + 1)
        raise AssertionError("a file that is not a shared one was kept")
    except OSError as exc:
        assert "could not be read" in str(exc)
    assert shared.read(kept).meanings == weekly.meanings                          # (the good copy is kept)
    assert asked[0] == shared.WEEKLY_URL and "signalling-weekly" in shared.WEEKLY_URL
    built = tmp_path / "built.json.gz"
    shared.save(_sample("2026-12-01", fits=10), str(built))
    monkeypatch.setattr(shared, "BUILT_IN", str(built))
    monkeypatch.setattr(shared, "kept_path", lambda: kept)
    assert shared.load().meanings[("ZZ", 1, 0)].berth == "0199"
    os.remove(kept)
    assert shared.load().meanings[("ZZ", 1, 0)].berth == "0101"


def test_what_a_pc_learns_and_the_tables_it_adds_win_over_what_is_shared():
    common = _sample()
    common.tables[("YY", 1, 0)] = sclass.table_meaning("S900")
    common.tables[("YY", 2, 0)] = sclass.table_meaning("TABC")
    common.sections[("YY", 2, 0)] = [("0202", 5, 6, 0.8)]
    common.meanings[("ZZ", 5, 0)] = sclass.Meaning("track", "0105", 1, 9, 10, 0.9)
    sig = sclass.Signalling()
    own = {("ZZ", 9, 0): sclass.table_meaning("S555")}                  # (the planner's own table for ZZ)
    sig.adopt(sclass.Learner(), own, common)
    assert ("YY", 1, 0) in sig.table and ("ZZ", 3, 1) not in sig.table and ("ZZ", 9, 0) in sig.table
    learned = sclass.Learner()
    learned.solved[("ZZ", 5, 0)] = sclass.Meaning("track", "0177", 1, 3, 4, 0.7)
    sig.adopt(learned, None, common)
    sig.data[("ZZ", 1)] = 1
    sig.data[("ZZ", 5)] = 1
    sig.data[("ZZ", 2)] = sig.data[("YY", 2)] = 1
    got = {(s.area, s.address, s.bit): s.meaning for s in sig.known()}
    assert got[("ZZ", 5, 0)].berth == "0177"                          # (learned here)
    assert got[("ZZ", 1, 0)].berth == "0101"                          # (shared)
    yy = got[("YY", 2, 0)]
    assert (yy.kind, yy.berth, yy.name) == ("track", "0202", "TABC")      # (a shared section placed)
    assert ("ZZ", 2, 0) not in got                                    # (ZZ's own table has no such section)


def test_the_built_in_file_ships_and_holds_only_what_was_learned():
    got = shared.read(shared.BUILT_IN)
    assert got and got.made and len(got.tables) > 1000 and got.meanings and got.sections
    assert not set(got.meanings) & set(got.tables)
    with gzip.open(shared.BUILT_IN, "rb") as fh:
        data = json.loads(fh.read())
    assert sorted(data) == ["links", "made", "meanings", "sections", "tables", "version"]


def _job():
    spec = importlib.util.spec_from_file_location("signalling_weekly",
                                                  os.path.join(ROOT, "packaging", "signalling_weekly.py"))
    job = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(job)
    return job


def test_the_weekly_job_listens_to_the_train_describer_and_writes_only_what_was_learned(tmp_path, monkeypatch,
                                                                                       capsys):
    from tests.test_livefeed import TD, FakeFeed
    from rstools.livefeed import learn
    job = _job()
    out = tmp_path / "signalling.json.gz"
    monkeypatch.delenv("NR_FEED_USERNAME", raising=False)
    assert job.main(["--out", str(out)]) == 2
    monkeypatch.setenv("NR_FEED_USERNAME", "me@example.com")
    monkeypatch.setenv("NR_FEED_PASSWORD", "right")
    feed = FakeFeed(frames=[("TD_ALL_SIG_AREA", TD)])
    try:
        start = time.time()
        assert job.main(["--out", str(out), "--host", "127.0.0.1", "--port", str(feed.port), "--hours", "0.0005",
                         "--tick", "0.1"]) == 0
        assert time.time() - start < 30 and feed.subscribed == ["/topic/TD_ALL_SIG_AREA"]
    finally:
        feed.close()
    said = capsys.readouterr().out
    assert "Heard " in said and "nothing learned" in said and not out.exists()       # (two steps teach nothing)
    previous = tmp_path / "previous.json.gz"
    shared.save(_sample("2026-12-02", fits=40), str(previous))
    learned = _sample("2026-12-09", fits=4, berth="0199")
    learned.meanings[("ZZ", 4, 0)] = sclass.Meaning("track", "0104", 1, 4, 6, 0.8)
    monkeypatch.setattr(learn, "for_everyone", lambda *a, **k: learned)
    assert job.main(["--out", str(out), "--previous", str(previous)]) == 0
    got = shared.read(str(out))
    assert got.made >= "2026-12-09" and got.meanings[("ZZ", 4, 0)].berth == "0104"
    assert got.sections[("ZZ", 2, 0)][0][0] == "0101"                      # (last week's 40 beat today's 4)
    assert len(got.tables) >= len(shared.read(shared.BUILT_IN).tables)


def test_the_weekly_job_adds_the_owners_shared_learning_checked_line_by_line(tmp_path, monkeypatch):
    from rstools.livefeed import learn
    job = _job()
    monkeypatch.setenv("NR_FEED_USERNAME", "me@example.com")
    monkeypatch.setenv("NR_FEED_PASSWORD", "right")
    monkeypatch.setattr(learn, "for_everyone", lambda *a, **k: shared.Shared())     # (nothing heard this week)
    folder = tmp_path / "contributions"
    folder.mkdir()
    home = _sample("2026-12-10", fits=50, berth="0177")
    shared.save(home, str(folder / "learned-home.json.gz"))
    with gzip.open(folder / "learned-work.json.gz", "wb") as fh:                  # (a bad line is left out)
        fh.write(json.dumps({"version": shared.FILE_VERSION, "made": "2026-12-10",
                             "meanings": {"ZZ:07:0": ["signal", "", 9, -1, 0, 7]}}).encode())
    (folder / "notes.txt").write_text("not ours")
    out = tmp_path / "signalling.json.gz"
    assert job.main(["--out", str(out), "--contributions", str(folder)]) == 0
    got = shared.read(str(out))
    assert got.sections[("ZZ", 2, 0)][0][0] == "0177" and ("ZZ", 7, 0) not in got.meanings
    assert got.meanings[("ZZ", 1, 0)].berth == "0177"
    heard = shared.Shared("2026-12-16", {("ZZ", 1, 0): sclass.Meaning("signal", "0105", 1, 2, 3, 0.6)})
    monkeypatch.setattr(learn, "for_everyone", lambda *a, **k: heard)        # (heard otherwise, if less sure)
    assert job.main(["--out", str(out), "--contributions", str(folder)]) == 0
    assert shared.read(str(out)).meanings[("ZZ", 1, 0)].berth == "0105"


def test_the_berth_steps_are_shared_and_sent_to_lives_helper_only_when_more_are_heard(tmp_path):
    from rstools.livefeed import placing
    got = _sample()
    got.links = {"ZZ": {("0101", "0103"), ("0103", "0105")}}
    path = tmp_path / "s.json.gz"
    shared.save(got, str(path))
    back = shared.read(str(path))
    assert back.links == got.links
    more = shared.merged(back, shared.Shared("2026-12-09", links={"ZZ": {("0105", "0107")}, "YY": {("1", "2")}}))
    assert more.links == {"ZZ": {("0101", "0103"), ("0103", "0105"), ("0105", "0107")}, "YY": {("1", "2")}}
    sig = sclass.Signalling()
    sig.adopt(sclass.Learner(), {}, back)
    first = sig.berth_steps()
    assert first == {"ZZ": [("0101", "0103"), ("0103", "0105")]} and sig.berth_steps() is first
    sig.learner.link("ZZ", "0105", "0107")
    second = sig.berth_steps()
    assert second is not first and ("0105", "0107") in second["ZZ"]
    apart = placing.Apart()
    assert apart.job(None, [], 0.0, {}, None, set(), links=second).links is second
    assert apart.job(None, [], 0.0, {}, None, set(), links=second).links is None      # (as before: not sent)


def test_a_weekly_file_that_unpacks_past_the_limit_is_refused_without_unpacking_it_all(monkeypatch, tmp_path):
    """A small download may unpack to gigabytes: it is unpacked only as far as the limit (audit 4)."""
    from rstools import limits
    body = gzip.compress(b" " * 5_000_000)
    monkeypatch.setitem(limits.DEFAULTS, "LIVE_SIGNALLING_MAX_BYTES", 1_000_000)
    monkeypatch.setattr(limits, "get", lambda key: limits.DEFAULTS[key])

    class Reply(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=0: Reply(body))
    seen = []
    real = gzip.decompress
    monkeypatch.setattr(gzip, "decompress", lambda data, *a, **k: seen.append(1) or real(data, *a, **k))
    kept = str(tmp_path / "kept.json.gz")
    try:
        shared.fetch_weekly(where=kept)
        raise AssertionError("an oversized file was kept")
    except OSError as exc:
        assert "could not be read" in str(exc)
    assert not seen and not os.path.exists(kept)


def test_a_weekly_file_cut_off_part_way_is_an_oserror(monkeypatch, tmp_path):
    """An answer cut off part way raises http.client.IncompleteRead, which is not an OSError: Live expects one."""
    import http.client

    class Reply:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, *_a):
            raise http.client.IncompleteRead(b"partial", 1000)
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=0: Reply())
    kept = str(tmp_path / "kept.json.gz")
    try:
        shared.fetch_weekly(where=kept)
        raise AssertionError("a cut-off answer was not refused")
    except OSError as exc:
        assert "cut short" in str(exc)
    assert not os.path.exists(kept)


def test_audit5_fuzz_a_damaged_shared_file_reads_as_empty_and_a_deep_download_is_refused(tmp_path, monkeypatch):
    """Audit 5 fuzz, shared: a corrupt deflate block (zlib.error) and JSON nested too deeply read as an empty file;
    a weekly download nested too deeply is refused as OSError, as other bad downloads are, and not kept."""
    deep = gzip.compress(b"[" * 200_000 + b"]" * 200_000, mtime=0)
    path = tmp_path / "signalling-shared.json.gz"
    for body in (b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\xff\x07" + b"\x00" * 8, deep):
        path.write_bytes(body)
        assert not shared.read(str(path))

    class Reply(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=0: Reply(deep))
    kept = str(tmp_path / "kept.json.gz")
    try:
        shared.fetch_weekly(where=kept)
        raise AssertionError("a file nested too deeply was kept")
    except OSError as exc:
        assert str(exc) == "the shared signalling file could not be read"
    assert not os.path.exists(kept)


def test_a_table_line_found_wrong_is_dropped_from_every_shared_file_and_the_built_in_tables_win_each_week(
        tmp_path, monkeypatch):
    """Victoria's eleven wiki lines that the recorded feed contradicts are dropped on reading, from the built-in
    file and from a weekly file made before 5.0.18 alike, so Live can learn those bits; and the weekly job lays last
    week's file under the shipped tables, so a table corrected in a release is not put back by last week's copy."""
    from rstools.livefeed import learn
    wrong = ("VC", 0xC3, 6)
    assert wrong in shared.WITHDRAWN
    assert wrong not in shared.read(shared.BUILT_IN).tables and ("VC", 0xC3, 2) not in shared.WITHDRAWN
    old = _sample("2026-12-02")
    old.tables[wrong] = sclass.table_meaning("S267")
    old.tables[("ZZ", 3, 1)] = sclass.table_meaning("S999")          # (last week's copy of an older table line)
    path = tmp_path / "old.json.gz"
    shared.save(old, str(path))
    got = shared.read(str(path))
    assert wrong not in got.tables and got.tables[("ZZ", 3, 1)].berth.endswith("999")
    built = _sample("2026-12-01")                                    # (the shipped table: S103 at ZZ:03:1)
    monkeypatch.setattr(shared, "BUILT_IN", str(tmp_path / "built.json.gz"))
    shared.save(built, shared.BUILT_IN)
    monkeypatch.setattr(learn, "for_everyone", lambda *a, **k: _sample("2026-12-09", fits=4, berth="0199"))
    monkeypatch.setenv("NR_FEED_USERNAME", "me@example.com")
    monkeypatch.setenv("NR_FEED_PASSWORD", "right")
    out = tmp_path / "signalling.json.gz"
    assert _job().main(["--out", str(out), "--previous", str(path)]) == 0
    week = shared.read(str(out))
    assert week.tables[("ZZ", 3, 1)].berth.endswith("103") and wrong not in week.tables


def test_the_weekly_job_hands_on_until_one_can_listen_at_each_of_its_times():
    """(5.0.39) GitHub starts scheduled jobs hours late, so one started before a listening time waits and starts the
    next. Every asked-for start, on time or hours late, leads to its time; each wait fits in the job's timeout."""
    import datetime as dt
    import re
    job = _job()
    with open(os.path.join(ROOT, ".github", "workflows", "signalling-weekly.yml"), encoding="utf-8") as fh:
        text = fh.read()
    limit = int(re.search(r"timeout-minutes: (\d+)", text).group(1)) * 60
    assert job.PASS_AFTER + 600 < limit and 5.5 * 3600 + 600 < limit
    sunday = dt.datetime(2027, 1, 3, tzinfo=dt.timezone.utc)
    led = {}
    for minute, hours, day in re.findall(r'- cron: "(\d+) ([\d,]+) \* \* (\d)"', text):
        for hour in hours.split(","):
            asked = sunday + dt.timedelta(days=int(day), hours=int(hour), minutes=int(minute))
            t = asked
            while (step := job.plan(t))[0] == "pass":
                assert 0 < step[1] <= job.PASS_AFTER
                t += dt.timedelta(seconds=step[1] + 120)              # (the next run begins a little later)
            assert step == ("listen", 0), asked
            led.setdefault((t.weekday(), t.hour), []).append(asked)
    assert sorted(led) == [(2, 5), (3, 15), (5, 7)] and all(len(v) == 4 for v in led.values())

    def at(day, h, m=0):
        return job.plan(sunday + dt.timedelta(days=day, hours=h, minutes=m))[0]
    assert at(3, 5, 30) == at(3, 7, 29) == at(6, 8) == "listen"
    assert at(3, 11, 5) == at(6, 13) == at(1, 12) == "done"           # (once it has listened, and on other days)


def test_the_weekly_job_says_what_a_run_does(capsys):
    assert _job().main(["--plan"]) == 0
    assert capsys.readouterr().out.startswith("step=")
