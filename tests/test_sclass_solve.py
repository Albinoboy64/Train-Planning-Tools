"""Live signalling worked out from the train describer recordings: the messages recorded day by day, every answer
tried for every bit, the answers scored against a signalling table, and the live-learn command. Every message here
is made up (tests/test_sclass.py's line of five berths)."""
from __future__ import annotations

import gzip
import os
import threading
import time

import pytest

import test_sclass as ts
from rstools.livefeed import learn, model, recording, sclass, solve


def recorded(trains: int = 40, start: float = 1_800_000_000.0, seed: int = 4):
    """The made-up line's messages as recording lines (as Live records them)."""
    live = model.LiveState()
    live.recording = []
    now = [0.0]
    live.clock = lambda: now[0]                         # (this PC's clock at each message: the day is in the future)
    for when, body in ts._line(trains, start, seed):
        now[0] = when
        live.take("TD_ALL_SIG_AREA", body)
    return live.take_recording()


def make_smoke(folder: str) -> None:
    """A recording for the built exe's live-learn smoke test (FOLDER/rec)."""
    recording.append(recorded(), os.path.join(folder, "rec"), keep_days=10 ** 6)


TRUTH = {("ZZ", 0, i): ("signal", b) for i, b in enumerate(ts.BERTHS)} | \
        {("ZZ", 1, i): ("track", b) for i, b in enumerate(ts.BERTHS)}


def test_messages_are_recorded_by_day_and_read_back(tmp_path):
    where = str(tmp_path / "rec")
    lines = recorded(trains=2)
    assert lines[0].split("\t")[1:3] == ["ZZ", "SG"] and any("\tCA\t" in x for x in lines)
    assert recording.line_of("CA", {"area_id": "zz", "from": "0101\t", "to": "01\n03", "descr": "1a00"}, 5) == \
        "5\tZZ\tCA\t0101\t0103\t1A00"
    assert recording.line_of("CT", {"area_id": "ZZ"}, 5) == "" and recording.line_of("SF", {}, 5) == ""
    day_ms = 86_400_000
    old = f"{1_700_000_000_000}\tZZ\tSF\t00\t01"
    assert recording.append(lines + [old], where, now=1_800_100_000) == len(lines)   # (the old day removed at once)
    assert recording.append([f"{1_800_000_000_000 + day_ms}\tZZ\tSF\t00\t02"], where, now=1_800_100_000) == 1
    paths = recording.files(where)
    assert [os.path.basename(p) for p in paths] == ["td-2027-01-15.txt.gz", "td-2027-01-16.txt.gz"]
    back = list(recording.read(paths))
    assert len(back) == len(lines) + 1 and back[0][1:3] == ("ZZ", "SG")
    assert list(recording.read(paths, ["YY"])) == []
    with open(paths[1], "ab") as fh:                      # (a file cut short: what came before is kept)
        fh.write(gzip.compress(b"1800000000999\tZZ\tSF\t00\t03\n")[:-9])
    assert len(list(recording.read(paths))) in (len(back), len(back) + 1)     # (no error)
    assert recording.files(str(tmp_path / "none")) == []


def test_every_answer_is_tried_and_the_right_one_kept():
    found, tried = solve.solve(recording.read([]) or iter(()))
    assert found == {} and tried == {}
    msgs = [(int(p[0]), p[1], p[2], p[3], p[4], p[5] if len(p) > 5 else "") for p in
            (x.split("\t") for x in recorded())]
    found, tried = solve.solve(msgs)
    assert tried == {"ZZ": 11}
    assert {k: (m.kind, m.berth) for k, m in found.items()} == TRUTH      # (the random bit: no answer)
    assert all(m.level == 1 and m.confidence >= 0.8 and m.name == "recordings" for m in found.values())


def test_a_few_trains_give_no_answers():
    msgs = [(int(p[0]), p[1], p[2], p[3], p[4], "") for p in (x.split("\t") for x in recorded(trains=2))]
    assert solve.solve(msgs)[0] == {}


def test_answers_are_scored_against_a_signalling_table():
    found = {k: sclass.Meaning(kind, b, 1, 9, 10, 0.9, "recordings") for k, (kind, b) in TRUTH.items()}
    table = {("ZZ", 0, 0): sclass.table_meaning("S101(OFF)"),       # (berth 0101 is signal 101)
             ("ZZ", 0, 1): sclass.table_meaning("R103A(M)"),        # a route from signal 103: agrees
             ("ZZ", 0, 2): sclass.table_meaning("S999(OFF)"),       # another signal: differs
             ("ZZ", 1, 0): sclass.table_meaning("TAB"),             # a track section: agrees
             ("ZZ", 1, 1): sclass.table_meaning("L5TRS"),           # (not compared)
             ("ZZ", 3, 0): sclass.table_meaning("S111(OFF)")}       # changed often, not worked out
    changed = list(TRUTH) + [("ZZ", 3, 0)]
    s = solve.score(found, table, changed)
    assert (s.areas, s.agree, s.differ) == (["ZZ"], 3, 1)
    assert (s.signals_found, s.signals_wrong, s.signals_missed) == (1, 1, 1)
    words = solve.score_words(s)
    assert words.startswith("Against Network Rail's tables (ZZ): 3 of 4 answers agree (75%);")
    assert solve.score_words(solve.Score()) == "No signalling table covers the areas recorded."


def test_worked_out_answers_are_kept_win_over_counts_and_go_in_a_report(tmp_path):
    rec = str(tmp_path / "rec")
    recording.append(recorded(), rec, keep_days=10 ** 6)
    with pytest.raises(solve.SignallingError):
        learn.work_out(str(tmp_path / "empty"), out=str(tmp_path))
    table = tmp_path / "table.txt"
    table.write_text("ZZ00:0 S101(OFF)\nZZ00:1 S999(OFF)\n", encoding="utf-8")
    sclass.add_table(str(table))
    said: list = []
    res = learn.work_out(rec, out=str(tmp_path), name="learned", said=said.append)
    assert res.summary == "Worked out 10 bits of 11 that changed often enough, in 1 area."
    assert res.score.startswith("Against Network Rail's tables (ZZ): 1 of 2 answers agree")
    assert said[0] == "Reading 1 recording..." and said[1] == "ZZ: 10 of 11 bits worked out"
    assert res.report == str(tmp_path / "learned.csv")
    with open(res.report, encoding="utf-8-sig") as fh:
        rows = fh.read().splitlines()
    assert rows[0].startswith("Area,Address,Bit,Meaning") and rows[1] == \
        "ZZ,00,0,Signal off,0101,1," + rows[1].split(",")[6] + ",80,40,S101(OFF)"
    kept = sclass.load()
    assert {k: (m.kind, m.berth) for k, m in kept.solved.items()} == TRUTH
    kept.count(("ZZ", 0, 0), ["T10107"] * 1)              # (counted: 1 change; the worked-out answer wins)
    assert kept.known()[("ZZ", 0, 0)].kind == "signal"
    rows3 = sclass.signal_card("101", [sclass.BitState("ZZ", 0, 0, kept.solved[("ZZ", 0, 0)], True, None)])
    assert rows3[3][0].startswith("Worked out from the recordings: sure (40 of 80 changes fit)")
    again = learn.work_out(rec, out=str(tmp_path), name="learned", keep=False, said=said.append)
    assert again.report == str(tmp_path / "learned (2).csv") or again.report.endswith(".csv")


def test_listening_learns_and_records_from_a_fake_feed(tmp_path, monkeypatch):
    import json

    import test_livefeed as tl

    from rstools.livefeed import account, stomp
    bodies = [b for _w, b in ts._line(trains=30, start=time.time() - 30 * 400)]
    merged = json.dumps([json.loads(b)[0] for b in bodies]).encode()     # (one frame holding every message)
    feed = tl.FakeFeed(frames=[("TD_ALL_SIG_AREA", merged)])
    monkeypatch.setattr(stomp, "HOST", "127.0.0.1")
    monkeypatch.setattr(stomp, "PORT", feed.port)
    monkeypatch.setattr(learn, "SAVE_EVERY", 0.5)
    with pytest.raises(solve.SignallingError):
        learn.listen(0.001)
    account.save("me@example.com", "right", 30)
    stop = threading.Event()
    said: list = []
    threading.Timer(3.0, stop.set).start()
    try:
        n = learn.listen(1.0, stop=stop, said=said.append)
    finally:
        feed.close()
    assert n == 10 and feed.subscribed == ["/topic/TD_ALL_SIG_AREA"]
    assert any(s.endswith("10 bits learned in 1 area") for s in said)
    assert len(list(recording.read(recording.files()))) == len(bodies)
    assert len(sclass.load().known()) == 10


def test_the_live_learn_command(tmp_path, monkeypatch):
    import test_cli as tc
    rec = tmp_path / "rec"
    recording.append(recorded(), str(rec), keep_days=10 ** 6)
    for argv, says in ((["live-learn"], "either --hours or --work-out"),
                       (["live-learn", "--hours", "2", "--work-out"], "either --hours or --work-out"),
                       (["live-learn", "--hours", "0"], "more than 0"),
                       (["live-learn", "--hours", "1", "--areas", "TB"], "go with --work-out"),
                       (["live-learn", "--work-out", "--no-record"], "goes with --hours"),
                       (["live-learn", "--work-out", "--recordings", str(tmp_path / "none")], "could not be found")):
        code, _out, err = tc._run(argv)
        assert code == 2 and says in err, (argv, err)
    code, out, _err = tc._run(["live-learn", "--hours", "1"])
    assert code == 1 and "Error: Live trains needs your own Network Rail open data account" in out
    code, out, _err = tc._run(["live-learn", "--work-out", "--recordings", str(rec), "--areas", "zz", "--no-keep",
                               "--out", str(tmp_path), "--name", "learned"])
    assert code is None and "Worked out 10 bits of 11" in out and os.path.isfile(tmp_path / "learned.csv")
    assert not sclass.load().solved                       # (--no-keep)


def test_track_sections_are_placed_in_their_berths_from_the_recordings(tmp_path, monkeypatch):
    """The made-up line's track circuits named as a table's track sections: each is placed in its own berth from the
    recordings, by work-out (kept with what was learned) and when Live first starts (once: after that Live counts
    them as it hears them)."""
    rec = str(tmp_path / "rec")
    recording.append(recorded(), rec, keep_days=10 ** 6)
    names = ["TAA", "TBB", "TCC", "TDD", "TEE"]
    table = {("ZZ", 1, i): sclass.table_meaning(n) for i, n in enumerate(names)}
    got = learn.sections(recording.files(rec), table, lambda _t: None)
    assert {k[2]: got.section_berths(k)[0][0] for k in table} == dict(enumerate(ts.BERTHS))
    assert learn.sections(recording.files(rec), table, lambda _t: None, stop=lambda: True) is None
    path = tmp_path / "table.txt"
    path.write_text("".join(f"ZZ01:{i} {n}\n" for i, n in enumerate(names)), encoding="utf-8")
    sclass.add_table(str(path))
    res = learn.work_out(rec, out=str(tmp_path), name="learned", said=lambda _t: None)
    assert res.sections == 5 and res.summary.endswith("Placed 5 track sections of the signalling tables in their "
                                                      "berths.")
    assert sclass.load().section_berths(("ZZ", 1, 0))[0][0] == "0101"
    monkeypatch.setattr(recording, "folder", lambda: rec)
    first = learn.sections_at_start(sclass.Learner(), table)
    assert first is not None and first.section_berths(("ZZ", 1, 4))[0][0] == "0109"
    assert learn.sections_at_start(sclass.load(), table) is None      # (counted already)
    assert learn.sections_at_start(sclass.Learner(), {}) is None      # (no tables with sections)
