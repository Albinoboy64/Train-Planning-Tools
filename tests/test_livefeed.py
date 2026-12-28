"""Live data: the STOMP client against a fake feed on this PC, the train describer and train movement messages, the
account kept protected, and the real train times kept day by day. Every message here is made up."""
from __future__ import annotations

import datetime as dt
import json
import os
import socket
import sys
import threading
import time

import pytest

from rstools.livefeed import model, schedule, stomp, tsr


# ------------------------------------------------------------------------------------------- a fake feed
class FakeFeed:
    """A STOMP server on a free local port: answers CONNECT (or refuses a wrong passcode, or the first `busy`
    connections as a client still connected), records SUBSCRIBEs and sends the frames it is given to each
    subscriber."""

    def __init__(self, passcode: str = "right", frames=(), busy: int = 0,
                 refusal: str = "Bad login or passcode", then_error: str = "") -> None:
        self.passcode, self.frames, self.busy, self.refusal = passcode, list(frames), busy, refusal
        self.then_error = then_error                   # (an ERROR sent straight after CONNECTED, then closed)
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(4)
        self.port = self.srv.getsockname()[1]
        self.connects: list = []
        self.subscribed: list = []
        self.conns: list = []
        self._stop = threading.Event()
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self) -> None:
        self.srv.settimeout(0.2)
        while not self._stop.is_set():
            try:
                conn, _ = self.srv.accept()
            except OSError:
                continue
            self.conns.append(conn)
            threading.Thread(target=self._talk, args=(conn,), daemon=True).start()

    def _talk(self, conn: socket.socket) -> None:
        reader = stomp.Reader()
        try:
            while not self._stop.is_set():
                data = conn.recv(65536)
                if not data:
                    return
                for f in reader.feed(data):
                    if f.command == "CONNECT":
                        self.connects.append(f.headers)
                        if self.busy > 0:
                            self.busy -= 1
                            conn.sendall(stomp.encode(stomp.Frame("ERROR", {"message": "Client ID already in use"})))
                            conn.close()
                            return
                        if f.headers.get("passcode") != self.passcode:
                            conn.sendall(stomp.encode(stomp.Frame("ERROR", {"message": self.refusal})))
                            conn.close()
                            return
                        conn.sendall(stomp.encode(stomp.Frame("CONNECTED", {"version": "1.2",
                                                                            "heart-beat": "15000,15000"})))
                        if self.then_error:
                            conn.sendall(stomp.encode(stomp.Frame("ERROR", {"message": self.then_error})))
                            conn.close()
                            return
                    elif f.command == "SUBSCRIBE":
                        self.subscribed.append(f.headers["destination"])
                        for topic, body in self.frames:
                            if f.headers["destination"].endswith(topic):
                                conn.sendall(stomp.encode(stomp.Frame(
                                    "MESSAGE", {"destination": f"/topic/{topic}", "content-length": str(len(body))},
                                    body)))
        except OSError:
            return

    def close(self) -> None:
        self._stop.set()
        for c in self.conns:
            try:
                c.close()
            except OSError:
                pass
        self.srv.close()
        self.thread.join(2)


def _wait(cond, secs: float = 5.0) -> bool:
    end = time.monotonic() + secs
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return cond()


TD = json.dumps([{"CA_MSG": {"time": "1765100000000", "area_id": "ZZ", "msg_type": "CA", "from": "0101",
                             "to": "0103", "descr": "1A23"}},
                 {"CC_MSG": {"time": "1765100001000", "area_id": "ZZ", "msg_type": "CC", "to": "0200",
                             "descr": "2B45"}}]).encode()
TRUST = json.dumps([{"header": {"msg_type": "0003"},
                     "body": {"train_id": "871A23MZ07", "loc_stanox": "99001", "actual_timestamp": "1765100060000",
                              "planned_timestamp": "1765099880000", "timetable_variation": "3",
                              "variation_status": "LATE", "platform": "2", "event_type": "DEPARTURE"}}]).encode()


def test_frames_are_read_back_as_sent_in_any_pieces():
    frames = [stomp.Frame("MESSAGE", {"destination": "/topic/A", "odd:key": "a\nb"}, b"body one"),
              stomp.Frame("MESSAGE", {"content-length": "5"}, b"a\x00b\x00c")]
    raw = b"\n".join(stomp.encode(f) for f in frames) + b"\n\n"          # heart-beats between frames
    for size in (1, 3, len(raw)):
        r, got = stomp.Reader(), []
        for i in range(0, len(raw), size):
            got += r.feed(raw[i:i + size])
        assert [(f.command, f.body) for f in got] == [("MESSAGE", b"body one"), ("MESSAGE", b"a\x00b\x00c")]
        assert got[0].headers["odd:key"] == "a\nb"


def test_a_frame_too_long_is_refused(monkeypatch):
    from rstools import limits
    monkeypatch.setattr(limits, "_cache", {**limits.DEFAULTS, "STOMP_FRAME_MAX_BYTES": 100})
    with pytest.raises(stomp.StompError):
        stomp.Reader().feed(b"MESSAGE\n" + b"x" * 200)
    with pytest.raises(stomp.StompError):                  # (a stated length over the limit: not waited for)
        stomp.Reader().feed(b"MESSAGE\ncontent-length:999999999\n\nabc")
    assert len(stomp.Reader().feed(b"MESSAGE\ncontent-length:3\n\nabc\x00")) == 1


def test_a_tls_connection_takes_nothing_below_1_2(monkeypatch):
    """The least version is set by the client itself, whatever Python's default, and the host's name is checked."""
    import ssl
    wrapped = []

    class Context:
        minimum_version = ssl.TLSVersion.MINIMUM_SUPPORTED            # (as if Python's own default were lower)

        def wrap_socket(self, raw, server_hostname):
            wrapped.append((raw, server_hostname, self.minimum_version))
            return raw

    monkeypatch.setattr(ssl, "create_default_context", Context)
    monkeypatch.setattr(socket, "create_connection", lambda address, timeout: address)
    feed = stomp.Client("me", "right", [], lambda t, b: None, host="feed.example", port=61619, tls=True)
    assert feed._open() == ("feed.example", 61619)
    assert wrapped == [(("feed.example", 61619), "feed.example", ssl.TLSVersion.TLSv1_2)]


def test_the_client_connects_subscribes_and_hands_on_each_message():
    feed = FakeFeed(frames=[("TD_ALL_SIG_AREA", TD), ("TRAIN_MVT_ALL_TOC", TRUST)])
    got, states = [], []
    c = stomp.Client("me@example.com", "right", stomp.topics_for(True, True), lambda t, b: got.append((t, b)),
                     states.append, host="127.0.0.1", port=feed.port)
    try:
        c.start()
        assert _wait(lambda: len(got) == 2)
        assert sorted(t for t, _ in got) == ["TD_ALL_SIG_AREA", "TRAIN_MVT_ALL_TOC"]
        assert feed.subscribed == ["/topic/TD_ALL_SIG_AREA", "/topic/TRAIN_MVT_ALL_TOC"]
        head = feed.connects[0]
        assert head["login"] == "me@example.com" and head["client-id"] and head["accept-version"] == "1.2"
        assert "Connected" in states
    finally:
        c.stop()
        feed.close()
    assert not c._thread.is_alive()


def test_a_message_handler_that_fails_is_logged_once_and_the_feed_carries_on(monkeypatch):
    """A reader's fault on a message is in the error log once, not hidden; the next messages are still handed on."""
    from rstools import errorlog
    logged: list = []
    monkeypatch.setattr(errorlog, "write", lambda text: logged.append(text) or "")
    monkeypatch.setattr(errorlog, "_NOTED", set())
    feed = FakeFeed(frames=[("TD_ALL_SIG_AREA", TD), ("TD_ALL_SIG_AREA", TD), ("TRAIN_MVT_ALL_TOC", TRUST)])
    got = []

    def handler(topic, body):
        if topic == "TD_ALL_SIG_AREA":
            raise KeyError("area")
        got.append(topic)
    c = stomp.Client("me@example.com", "right", stomp.topics_for(True, True), handler, lambda s: None,
                     host="127.0.0.1", port=feed.port)
    try:
        c.start()
        assert _wait(lambda: got == ["TRAIN_MVT_ALL_TOC"])
    finally:
        c.stop()
        feed.close()
    assert len(logged) == 1 and "TD_ALL_SIG_AREA" in logged[0] and "KeyError" in logged[0]

def test_a_wrong_password_is_reported_once_and_not_tried_again():
    feed = FakeFeed(passcode="right")
    states: list = []
    c = stomp.Client("me@example.com", "wrong", ["TD_ALL_SIG_AREA"], lambda t, b: None, states.append,
                     host="127.0.0.1", port=feed.port)
    try:
        c.start()
        assert _wait(lambda: not c._thread.is_alive())
        assert len(feed.connects) == 1
        assert states and states[0].startswith("Account refused") and "passcode" in states[0]
        assert "wrong" not in " ".join(states)                         # (the password is never repeated)
    finally:
        c.stop()
        feed.close()


def test_a_dropped_connection_is_made_again(monkeypatch):
    monkeypatch.setattr(stomp, "WAITS", (0.05,))
    feed = FakeFeed()
    c = stomp.Client("me@example.com", "right", ["TD_ALL_SIG_AREA"], lambda t, b: None, host="127.0.0.1",
                     port=feed.port)
    try:
        c.start()
        assert _wait(lambda: len(feed.connects) == 1 and feed.conns)
        feed.conns[0].close()
        assert _wait(lambda: len(feed.connects) >= 2)
    finally:
        c.stop()
        feed.close()


# ------------------------------------------------------------------------------------------- the messages
def _ref():
    ref = model.Reference()
    ref.steps[("ZZ", "0101", "0103")] = ("99001", "2")
    ref.berths[("ZZ", "0200")] = "99002"
    ref.tiplocs.update({"99001": "TESTA", "99002": "TESTB"})
    return ref


def test_berth_steps_put_trains_at_their_places():
    live = model.LiveState(_ref())
    live.take("TD_ALL_SIG_AREA", TD)
    trains = {t.headcode: t for t in live.now(at=1765100002)}
    assert trains["1A23"].berth == "0103" and trains["1A23"].tiploc == "TESTA" and trains["1A23"].platform == "2"
    assert trains["2B45"].tiploc == "TESTB" and trains["2B45"].event == "berth"
    assert live.berths == {("ZZ", "0103"): "1A23", ("ZZ", "0200"): "2B45"}
    cancel = json.dumps([{"CB_MSG": {"time": "1765100003000", "area_id": "ZZ", "from": "0200", "descr": "2B45"}}])
    live.take("TD_ALL_SIG_AREA", cancel.encode())
    assert ("ZZ", "0200") not in live.berths
    assert live.now(at=1765100000 + model.STALE + 10) == []              # (not heard of for too long)


def test_train_movements_give_lateness_and_are_kept():
    live = model.LiveState(_ref())
    live.take("TRAIN_MVT_ALL_TOC", TRUST)
    (t,) = live.now(at=1765100100)
    assert (t.headcode, t.tiploc, t.late, t.event, t.platform) == ("1A23", "TESTA", 3, "departure", "2")
    (m,) = live.take_movements()
    assert (m.planned, m.actual, m.late) == (1765099880, 1765100060, 3)
    assert live.take_movements() == []
    early = TRUST.replace(b'"LATE"', b'"EARLY"')
    live.take("TRAIN_MVT_ALL_TOC", early)
    assert live.now(at=1765100100)[0].late == -3
    assert [model.lateness_band(x) for x in (None, 0, 3, 9, -2)] == [0, 0, 1, 2, 3]


def test_trains_heard_of_before_the_reference_files_are_placed_once_they_are_read():
    live = model.LiveState()
    live.take("TD_ALL_SIG_AREA", TD)
    live.take("TRAIN_MVT_ALL_TOC", TRUST.replace(b'"871A23MZ07"', b'"872C99MZ07"'))
    assert all(not t.tiploc for t in live.now(at=1765100100))
    live.set_ref(_ref())
    got = {t.headcode: t.tiploc for t in live.now(at=1765100100)}
    assert got == {"1A23": "TESTA", "2B45": "TESTB", "2C99": "TESTA"}


def test_a_test_of_the_account_connects_once_and_ends():
    feed = FakeFeed()
    states: list = []
    c = stomp.Client("me@example.com", "right", [], lambda t, b: None, states.append, host="127.0.0.1",
                     port=feed.port, once=True)
    try:
        c.start()
        assert _wait(lambda: not c._thread.is_alive())
        assert states == ["Connected"] and len(feed.connects) == 1 and feed.subscribed == []
    finally:
        c.stop()
        feed.close()


def test_the_account_tests_answer_is_said_in_plain_words():
    """Settings > Accounts and keys' Test the account: the client's states in the planner's words, here rather than in
    the window (audit 4, item 19)."""
    from rstools.livefeed import account
    assert account.tested_text("Connected") == "Connected: the account works."
    assert account.tested_text("Account refused: bad login") == ("Network Rail refused the account. Check the email "
                                                                 "and password above.")
    assert account.tested_text("") == "Network Rail did not answer. Check the internet connection and try again."
    assert account.tested_text("Connection lost: reset") == "Connection lost: reset"


def test_bad_messages_are_left_out():
    live = model.LiveState()
    for body in (b"not json", b"[1, 2]", b'[{"header": {"msg_type": "0001"}, "body": {}}]',
                 b'[{"CA_MSG": {"area_id": "ZZ"}}]'):
        live.take("X", body)
    assert live.now() == [] and live.take_movements() == []


def test_reference_files_are_read(tmp_path):
    import gzip
    smart = tmp_path / "SMARTExtract.json"
    smart.write_text(json.dumps({"BERTHDATA": [{"TD": "ZZ", "FROMBERTH": "0101", "TOBERTH": "0103",
                                                "STANOX": "99001", "PLATFORM": "2"}]}), encoding="utf-8")
    corpus = tmp_path / "CORPUSExtract.json.gz"
    with gzip.open(corpus, "wt", encoding="utf-8") as fh:
        json.dump({"TIPLOCDATA": [{"STANOX": "99001", "TIPLOC": "TESTA"}]}, fh)
    ref = model.Reference.read(str(smart), str(corpus))
    assert ref.steps[("ZZ", "0101", "0103")] == ("99001", "2") and ref.tiploc("99001") == "TESTA"
    assert model.Reference.read(None, str(tmp_path / "missing.json")).tiplocs == {}


def test_times_are_kept_by_day_and_old_days_removed(tmp_path):
    folder = str(tmp_path / "kept")
    day = 1765100000
    m = model.Movement("871A23MZ07", "1A23", "TESTA", "99001", "departure", day, day - 180, 3, "2")
    assert model.keep([m], folder, days=90, today=day) == 1
    old = os.path.join(folder, "trust-2020-01-01.jsonl")
    open(old, "w").close()
    other = os.path.join(folder, "notes.txt")
    open(other, "w").close()
    later = model.Movement("871A23MZ07", "1A23", "TESTB", "99002", "arrival", day + 600, day + 420, 3, "1")
    model.keep([m, later], folder, days=90, today=day)
    assert not os.path.exists(old) and os.path.exists(other)
    assert [k.tiploc for k in model.kept(folder)] == ["TESTA", "TESTB"]     # (the same report twice counts once)
    days = list(model.kept_by_day(folder))                                  # (a day at a time, for the report)
    assert [[k.tiploc for k in d] for d in days] == [["TESTA", "TESTB"]]


def _movement(n: int, when: float, tiploc: str = "TESTA") -> model.Movement:
    return model.Movement(f"87{n:04d}MZ07", f"1A{n % 100:02d}", tiploc, "99001", "departure", when, when - 60, 1)



def test_audit5_fuzz_kept_reports_of_the_wrong_types_are_skipped(tmp_path):
    """Audit 5 fuzz: a kept line with a list for its place, text for its time or JSON nested too deeply reached
    the reports (or ended the read); such lines are skipped and the good ones kept."""
    import gzip
    import json
    folder = str(tmp_path / "kept")
    day = 1765100000
    model.keep([_movement(1, day)], folder, days=90, today=day)
    good = json.loads(json.dumps(vars(_movement(2, day + 60))))
    bad = [dict(good, tiploc=["X"]), dict(good, actual="soon"), dict(good, late=[1]), dict(good, actual=1e999)]
    lines = [json.dumps(b) for b in bad] + ["[" * 100_000 + "]" * 100_000]
    path = next(os.path.join(folder, f) for f in os.listdir(folder))
    with open(path, "ab") as fh:
        fh.write(gzip.compress(("\n".join(lines) + "\n").encode(), mtime=0))
    assert [k.train_id for k in model.kept(folder)] == ["870001MZ07"]

def test_kept_days_are_gzipped_a_member_a_minute_and_plain_days_still_read(tmp_path):
    """The kept TRUST day files are gzipped, each keep a member of its own; days kept plain by earlier versions are
    read as before, a plain day already started is added to, and both kinds age out."""
    import gzip
    folder = str(tmp_path / "kept")
    day = 1765100000                                                        # (2025-12-07)
    model.keep([_movement(1, day)], folder, days=90, today=day)
    model.keep([_movement(2, day + 60)], folder, days=90, today=day + 60)
    packed = os.path.join(folder, "trust-2025-12-07.jsonl.gz")
    assert sorted(os.listdir(folder)) == ["trust-2025-12-07.jsonl.gz"]
    with open(packed, "rb") as fh:
        assert fh.read().count(b"\x1f\x8b\x08") == 2                        # (two members, one each keep)
    with gzip.open(packed, "rt", encoding="utf-8") as fh:                   # (and readable as one gzip file)
        assert [json.loads(line)["train_id"] for line in fh] == ["870001MZ07", "870002MZ07"]
    plain_day = os.path.join(folder, "trust-2025-12-06.jsonl")              # (a day kept plain before)
    with open(plain_day, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(vars(_movement(3, day - 86400))) + "\n")
    today_plain = os.path.join(folder, "trust-2025-12-08.jsonl")            # (a plain day started before the update)
    with open(today_plain, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(vars(_movement(4, day + 86400))) + "\n")
    model.keep([_movement(5, day + 86460)], folder, days=90, today=day + 86460)
    assert not os.path.exists(today_plain + ".gz")                          # (added to the plain file, not split)
    assert [m.train_id[:6] for m in model.kept(folder)] == ["870003", "870001", "870002", "870004", "870005"]
    assert [m.train_id[:6] for m in model.kept(folder, since=day + 86400)] == ["870004", "870005"]
    assert [[m.train_id[:6] for m in d] for d in model.kept_by_day(folder)] == \
        [["870003"], ["870001", "870002"], ["870004", "870005"]]
    later = day + 92 * 86400                                                # (every day above now past 90 days)
    model.keep([_movement(6, later)], folder, days=90, today=later)
    assert sorted(os.listdir(folder)) == ["trust-2026-03-09.jsonl.gz"]


def test_a_day_kept_both_plain_and_gzipped_reads_as_one_day(tmp_path):
    folder = str(tmp_path / "kept")
    os.makedirs(folder)
    day = 1765100000
    first = _movement(1, day)
    fixed = model.Movement(**{**vars(first), "actual": day + 30})          # (a correction of the same report)
    with open(os.path.join(folder, "trust-2025-12-07.jsonl"), "w", encoding="utf-8") as fh:
        fh.write(json.dumps(vars(first)) + "\n")
    import gzip
    with gzip.open(os.path.join(folder, "trust-2025-12-07.jsonl.gz"), "wt", encoding="utf-8") as fh:
        fh.write(json.dumps(vars(fixed)) + "\n")
    days = list(model.kept_by_day(folder))
    assert len(days) == 1 and [m.actual for m in days[0]] == [day + 30]


def test_a_kept_day_cut_short_by_a_crash_still_reads_the_later_minutes(tmp_path):
    folder = str(tmp_path / "kept")
    day = 1765100000
    model.keep([_movement(1, day)], folder, today=day)
    packed = os.path.join(folder, "trust-2025-12-07.jsonl.gz")
    whole = os.path.getsize(packed)
    model.keep([_movement(2, day + 60)], folder, today=day + 60)
    with open(packed, "r+b") as fh:                                         # (the second minute cut short)
        fh.truncate(whole + (os.path.getsize(packed) - whole) // 2)
    model.keep([_movement(3, day + 120)], folder, today=day + 120)
    assert [m.train_id[:6] for m in model.kept(folder)] == ["870001", "870003"]


def test_the_days_limit_counts_kept_times_unpacked(tmp_path, monkeypatch):
    """LIVE_KEPT_MAX_BYTES is counted on the unpacked lines, both when adding and when reading, so a small gzip that
    unpacks to far more (a gzip bomb, or a day grown past the limit) is never read whole."""
    import gzip

    from rstools import limits
    folder = str(tmp_path / "kept")
    day = 1765100000
    batch = [_movement(n, day) for n in range(20)]
    one = len(json.dumps(vars(batch[0]), separators=(",", ":"))) + 1
    monkeypatch.setattr(limits, "_cache", {**limits.DEFAULTS, "LIVE_KEPT_MAX_BYTES": 50 * one})
    assert model.keep(batch, folder, today=day) == 20
    assert model.keep(batch, folder, today=day) == 20                       # (40 lines, under 50)
    packed = os.path.join(folder, "trust-2025-12-07.jsonl.gz")
    assert os.path.getsize(packed) < 10 * one                               # (far under the limit packed...)
    assert model.keep(batch, folder, today=day) == 0                        # (...but 60 lines unpacked is over it)
    model._UNPACKED.clear()                                                 # (counted again from the file)
    assert model.keep(batch, folder, today=day) == 0
    assert len(model.kept(folder)) == 20                                    # (the same 20 reports, kept twice)
    bomb = os.path.join(folder, "trust-2025-12-08.jsonl.gz")
    with gzip.open(bomb, "wb") as fh:                                       # (a line far longer than the limit)
        fh.write(b'{"train_id": "' + b"9" * (1000 * one) + b'"}\n')
        fh.write((json.dumps(vars(_movement(99, day + 86400))) + "\n").encode())
    read = []
    monkeypatch.setattr(model, "_read_kept", lambda path, out, since, wanted: read.append(
        sum(len(line) for line in model._kept_lines(path, limits.get("LIVE_KEPT_MAX_BYTES")))))
    model.kept(folder)
    assert read[-1] <= 50 * one                                             # (no more than the limit unpacked)


def test_a_bounded_read_never_returns_more_than_the_limit_and_one(tmp_path):
    import io

    from rstools.fsutil import read_most
    assert read_most(io.BytesIO(b"x" * 10), 100) == b"x" * 10
    assert read_most(io.BytesIO(b"x" * 3_000_000), 2_500_000) == b"x" * 2_500_001     # (over: one byte past)


def test_heart_beats_are_sent_while_the_feed_is_busy(monkeypatch):
    sent = []

    class Sock:
        def sendall(self, data):
            sent.append(data)
    client = stomp.Client("me", "pw", [], lambda t, b: None)
    clock = [1000.0]
    monkeypatch.setattr(stomp.time, "monotonic", lambda: clock[0])
    client._beat_at = clock[0]
    client._beat(Sock())
    assert sent == []                                                       # (just sent: not yet)
    clock[0] += stomp.HEARTBEAT / 1000 / 2
    client._beat(Sock())
    assert sent == [b"\n"]


# ------------------------------------------------------------------------------------------- the account
@pytest.mark.skipif(sys.platform != "win32", reason="the password is kept with Windows' own protection")
def test_the_account_is_kept_protected(tmp_path):
    from rstools.livefeed import account
    where = str(tmp_path / "livefeed.json")
    account.save("me@example.com", "s3cret pass", 30, where=where)
    with open(where, encoding="utf-8") as fh:
        text = fh.read()
    assert "s3cret" not in text and "me@example.com" in text
    assert account.load(where) == ("me@example.com", "s3cret pass") and account.keep_days(where) == 30
    account.save("me@example.com", None, where=where)                   # (the password kept)
    assert account.load(where)[1] == "s3cret pass"
    account.forget(where)
    assert account.load(where) == ("", "") and account.keep_days(where) == 30


def test_late_running_by_place_and_hour(tmp_path):
    from rstools.livefeed import report
    day = 1765100000
    ms = [model.Movement("871A23MZ07", "1A23", "TESTA", "1", "departure", day, day, 0),
          model.Movement("872B45MZ07", "2B45", "TESTA", "1", "departure", day + 60, day, 9),
          model.Movement("873C67MZ07", "3C67", "TESTB", "2", "arrival", day + 120, day, 3),
          model.Movement("874D89MZ07", "4D89", "", "3", "pass", day, day, 2),          # (no place: left out)
          model.Movement("875E01MZ07", "5E01", "TESTB", "2", "pass", day, None, None)]  # (no lateness)
    got = report.tally(ms)
    places, hours = got.places, got.hours
    assert places["TESTA"].row() == [2, 2, "50%", 0, 1, 4.5, 9]
    assert places["TESTB"].row() == [1, 1, "0%", 1, 0, 3.0, 3]
    assert sum(t.reports for t in hours.values()) == 3
    secs = report.sections(got, {"TESTA": "Test A"}.get)
    assert secs[0].rows[0][:2] == ["Test A", "TESTA"]
    path = report.write(str(tmp_path / "late.xlsx"), secs)
    assert os.path.getsize(path) > 0


def _kept(folder, day, rows):
    """A day's kept reports: (train ID, headcode, TIPLOC, hour, minutes late, operator)."""
    os.makedirs(folder, exist_ok=True)
    noon = time.mktime((*day, 12, 0, 0, 0, 0, -1))
    with open(os.path.join(folder, "trust-%04d-%02d-%02d.jsonl" % day), "w", encoding="utf-8") as fh:
        for tid, head, tip, hour, late, toc in rows:
            at = int(noon) + (hour - 12) * 3600
            fh.write(json.dumps(vars(model.Movement(tid, head, tip, "1", "arrival", at + late * 60, at, late, "",
                                                    toc))) + "\n")


def test_late_running_by_train_service_group_and_day(tmp_path):
    """5.0.52: three tabs after the two there were, which stay as they are; dates and days choose the reports."""
    import datetime as dt

    import openpyxl
    from rstools.livefeed import report
    kept = str(tmp_path / "kept")
    _kept(kept, (2026, 12, 7), [("871A01MB07", "1A01", "BRGHTN", 8, 4, "88"),
                                ("841A01MB07", "1A01", "SURBITN", 8, 0, "84"),
                                ("871A03MB07", "1A03", "BRGHTN", 9, 10, "88")])
    _kept(kept, (2026, 12, 8), [("871A01MB08", "1A01", "BRGHTN", 8, 0, "88")])
    got = report.run(str(tmp_path), folder=kept)
    assert got.summary == "4 reports from 2 days at 2 locations, 2 of them late."
    wb = openpyxl.load_workbook(got.path)
    assert wb.sheetnames == ["By place", "By hour", "By train", "By service group", "By day of the week"]

    def rows(sheet, first):
        said = [[c.value for c in r] for r in wb[sheet].iter_rows()]
        return said[next(i for i, r in enumerate(said) if r[0] == first) + 1:]
    assert [r[:5] for r in rows("By train", "Train")] == [
        ["1A03", "GTR (88)", 1, 1, "0%"], ["1A01", "GTR (88)", 2, 2, "50%"], ["1A01", "84", 1, 1, "100%"]]
    assert [(r[0], r[1], r[2], r[7]) for r in rows("By service group", "Service group")] == [
        ("1A", "GTR (88)", 3, 4.7), ("1A", "84", 1, 0)]
    assert [(r[0], r[1]) for r in rows("By day of the week", "Day")] == [("Monday", 3), ("Tuesday", 1)]
    assert rows("By place", "Place")[0][:2] == ["Brighton", "BRGHTN"]
    one = report.run(str(tmp_path), dates=(dt.date(2026, 12, 8), dt.date(2026, 12, 9)), folder=kept)
    assert one.path != got.path and one.summary.startswith("1 report from 1 day at 1 location, 0 of them late")
    assert report.run(str(tmp_path), weekdays=[0], folder=kept).summary.startswith("3 reports from 1 day")
    assert report.kept_dates(kept) == (dt.date(2026, 12, 7), dt.date(2026, 12, 8))
    for more, said in (({"weekdays": [6]}, "for the dates and days chosen"), ({"weekdays": []}, "at least one day"),
                       ({"dates": (dt.date(2026, 12, 9), dt.date(2026, 12, 8))}, "wrong way round")):
        with pytest.raises(report.LateRunningError, match=said):
            report.run(str(tmp_path), folder=kept, **more)
    with pytest.raises(report.LateRunningError, match="No live times are kept yet"):
        report.run(str(tmp_path), folder=str(tmp_path / "none"))


# ------------------------------------------------------------------------------------------- the timetable
def _schedule(uid, stp, days="1111111", start="2020-01-01", end="2099-12-31", head="1A23", calls=None):
    calls = calls or [{"location_type": "LO", "tiploc_code": "TESTA", "departure": "0800", "platform": "2",
                       "public_departure": "0800"},
                      {"location_type": "LI", "tiploc_code": "TESTJ", "pass": "0805H"},
                      {"location_type": "LT", "tiploc_code": "TESTB", "arrival": "0812", "public_arrival": "0812"}]
    return {"JsonScheduleV1": {"CIF_train_uid": uid, "CIF_stp_indicator": stp, "schedule_start_date": start,
                               "schedule_end_date": end, "schedule_days_runs": days, "atoc_code": "SN",
                               "schedule_segment": {"signalling_id": head, "CIF_train_category": "OO",
                                                    "CIF_power_type": "EMU", "schedule_location": calls}}}


def test_the_days_trains_from_network_rails_timetable(tmp_path):
    import datetime as dt

    from rstools.livefeed import schedule
    day = dt.date(2026, 12, 7)                                         # a Monday
    objects = [_schedule("A1", "P"), _schedule("A1", "O", head="2A23"),          # an overlay wins
               _schedule("B2", "P"), _schedule("B2", "C"),                       # a cancellation: not shown
               _schedule("C3", "P", days="0000011"),                             # weekends only
               _schedule("D4", "P", end="2025-01-01"),                           # ended
               {"JsonTimetableV1": {}}, {"TiplocV1": {"tiploc_code": "TESTA"}}]
    plans = schedule.day_plans(objects, day)
    assert [(p.uid, p.headcode) for p in plans] == [("A1", "2A23")]
    p = plans[0]
    assert [c.tiploc for c in p.calls] == ["TESTA", "TESTJ", "TESTB"] and p.start == 8 * 3600
    assert p.calls[1].passes == 8 * 3600 + 5 * 60 + 30 and p.calls[2].arr == 8 * 3600 + 12 * 60
    assert p.calls[0].public and not p.calls[1].public and p.calls[0].platform == "2" and p.operator == "SN"
    late = _schedule("E5", "P", calls=[{"tiploc_code": "TESTA", "departure": "2350"},
                                       {"tiploc_code": "TESTB", "arrival": "0010"}])
    (night,) = schedule.day_plans([late], day)
    assert night.end == 24 * 3600 + 600                                # (carried past midnight)
    folder = str(tmp_path / "kept")
    schedule.save_day(plans, day, folder)
    again = schedule.load_day(day, folder)
    assert again is not None and again[0].calls[1].passes == p.calls[1].passes and again[0].headcode == "2A23"
    assert schedule.load_day(dt.date(2026, 12, 8), folder) is None
    path = tmp_path / "full.json"
    path.write_text("\n".join(json.dumps(o) for o in objects) + "\nnot json\n", encoding="utf-8")
    assert [p.uid for p in schedule.day_plans(schedule.lines_of(str(path)), day)] == ["A1"]
    vstp = {"VSTPCIFMsgV1": {"schedule": dict(_schedule("V9", "N")["JsonScheduleV1"],
                                              schedule_segment=[{"signalling_id": "5V99", "schedule_location": [
                                                  {"tiploc_code": "TESTA", "departure": "091500"},
                                                  {"tiploc_code": "TESTB", "arrival": "093000"}]}])}}
    v = schedule.vstp_plan(vstp, day)
    assert v is not None and v.short_notice and v.headcode == "5V99" and v.end == 9 * 3600 + 1800
    raw = schedule.vstp_plan_from_bytes(json.dumps(vstp).encode("utf-8"), day)   # (as the feed sends it: audit 4)
    assert raw is not None and raw.headcode == "5V99" and raw.end == v.end
    assert schedule.vstp_plan_from_bytes(b"not json", day) is None
    assert schedule.vstp_plan_from_bytes(bytes([0xFF]) + b"{", day) is None


def test_the_stock_a_train_is_timed_for_from_network_rails_timetable(tmp_path):
    import datetime as dt

    from rstools.livefeed import schedule
    day = dt.date(2026, 12, 7)
    obj = _schedule("A1", "P")
    obj["JsonScheduleV1"]["schedule_segment"].update(CIF_timing_load="377", CIF_speed="100")
    (p,) = schedule.day_plans([obj], day)
    assert (p.timing_load, p.top_speed) == ("377", 100)
    assert schedule.stock_text(p) == "Booked as Class 377, timed at 100 mph"
    schedule.save_day([p], day, str(tmp_path))
    (again,) = schedule.load_day(day, str(tmp_path)) or []
    assert (again.timing_load, again.top_speed) == ("377", 100)
    words = [schedule.stock_text(schedule.Plan("X", "1A01", "SN", power=power, timing_load=load, top_speed=speed))
             for power, load, speed in [("DMU", "S", 75), ("D", "1600", 60), ("EMU", "", 0), ("", "", 90),
                                        ("", "", 0)]]
    assert words == ["Booked as Class 150, 153, 155 or 156, timed at 75 mph",
                     "Booked as diesel locomotive, 1,600 tonnes behind it, timed at 60 mph",
                     "Booked as electric unit", "Timed at 90 mph", ""]
    old = tmp_path / "old"                                              # (a day kept by an older version)
    old.mkdir()
    import gzip
    with gzip.open(old / f"timetable-{day.isoformat()}.json.gz", "wt", encoding="utf-8") as fh:
        json.dump({"day": day.isoformat(), "trains": [["A1", "1A23", "SN", "OO", "EMU", 0,
                                                       [["TESTA", None, 0, None, "", "", 1]]]]}, fh)
    (kept,) = schedule.load_day(day, str(old)) or []
    assert (kept.timing_load, kept.top_speed) == ("", 0)


def test_the_timetable_is_fetched_with_the_account_from_a_server_on_this_pc(tmp_path, monkeypatch):
    import base64
    import gzip
    import http.client
    import http.server
    import urllib.request

    from rstools.livefeed import schedule

    def local_only(self):                                              # (the tests block the web: this PC only)
        assert self.host == "127.0.0.1"
        self.sock = socket.create_connection((self.host, self.port), self.timeout)
    monkeypatch.setattr(http.client.HTTPConnection, "connect", local_only)
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda req, timeout=None: urllib.request.build_opener().open(req, timeout=timeout))
    body = gzip.compress(json.dumps(_schedule("A1", "P")).encode())
    seen = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen["auth"] = self.headers.get("Authorization", "")
            if seen["auth"] != "Basic " + base64.b64encode(b"me@example.com:right").decode():
                self.send_response(401)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/ntrod"
        got = schedule.fetch("me@example.com", "right", str(tmp_path), url)
        assert [p.uid for p in schedule.day_plans(schedule.lines_of(got), schedule.today())] == ["A1"]
        with pytest.raises(OSError):
            schedule.fetch("me@example.com", "wrong", str(tmp_path), url)
    finally:
        srv.shutdown()
        srv.server_close()
        t.join(2)


def test_trains_move_along_their_timetabled_way():
    from rstools.livefeed import position, schedule
    places = {"TESTA": (0.0, 0.0), "TESTJ": (50.0, 0.0), "TESTB": (100.0, 0.0)}
    asked = []

    def way(a, b):
        asked.append((a, b))
        return [a, ((a[0] + b[0]) / 2, 10.0), b]                       # (a bend, to tell it from straight)
    pos = position.Positioner(places.get, way)
    plan = schedule.day_plans([_schedule("A1", "P")], __import__("datetime").date(2026, 12, 7))[0]
    h = 8 * 3600
    assert pos.fix(plan, h - position.BEFORE_START - 1) is None
    first = pos.fix(plan, h - 60)
    assert first is not None and first.standing and (first.x, first.y) == (0.0, 0.0)
    mid = pos.fix(plan, h + 165)                                       # half way from A to J in time (330 s):
    assert mid is not None and not mid.standing and 20.0 < mid.x < 25.0 and mid.y == 0.0   # still picking up speed
    assert pos.wanted and not asked                                    # (straight until its way is found)
    assert pos.warm(1.0) >= 1 and asked
    bent = pos.fix(plan, h + 165)
    assert bent is not None and 5.0 < bent.y < 10.0                    # along the rails now (short of the bend)
    end = pos.fix(plan, h + 12 * 60 + 30)
    assert end is not None and end.standing and end.x == 100.0
    assert pos.fix(plan, h + 12 * 60 + position.AFTER_END + 1) is None


def test_a_way_that_doubles_back_on_itself_has_the_retraced_part_cut():
    import math

    from rstools.livefeed import position
    spur = [(0.0, 0.0), (5.0, 0.0), (8.0, 0.0), (6.0, 0.0), (6.0, 4.0), (6.0, 9.0)]    # (on to 8, back to 6, off)
    assert position.unspurred(spur) == [(0.0, 0.0), (5.0, 0.0), (6.0, 0.0), (6.0, 4.0), (6.0, 9.0)]
    curve = [(math.cos(a / 10), math.sin(a / 10)) for a in range(30)]                   # (a real curve: kept)
    assert position.unspurred(curve) == curve
    assert position.unspurred([(0.0, 0.0), (3.0, 0.0), (1.0, 0.0)]) == [(0.0, 0.0), (1.0, 0.0)]


def test_a_train_whose_way_is_not_known_is_kept_on_the_nearest_track():
    """Placed by its timetable on a leg whose way along the rails is not found (drawn straight), or standing at a
    timing point beside the railway, a train is drawn on the nearest track (within SNAP_REACH), not on the land;
    on a leg whose way is known it carries that way for the Mover."""
    from rstools.livefeed import position, schedule
    places = {"TESTA": (0.0, 1.0), "TESTJ": (50.0, 1.0), "TESTB": (100.0, 1.0)}   # (100 m off the track at y 0)

    def snap(p):
        return (p[0], 0.0) if abs(p[1]) <= position.SNAP_REACH else None
    pos = position.Positioner(places.get, lambda *a: None, snap=snap)
    plan = schedule.day_plans([_schedule("A1", "P")], __import__("datetime").date(2026, 12, 7))[0]
    h = 8 * 3600
    first = pos.fix(plan, h - 60)
    assert first is not None and first.standing and (first.x, first.y) == (0.0, 0.0)
    pos.warm(1.0)
    mid = pos.fix(plan, h + 165)
    assert mid is not None and not mid.standing and mid.y == 0.0 and mid.way is None
    bent = position.Positioner(places.get, lambda a, b, exact=False: [a, ((a[0] + b[0]) / 2, 0.5), b], snap=snap)
    bent.fix(plan, h + 165)
    bent.warm(1.0)
    along = bent.fix(plan, h + 165)
    assert along is not None and along.way is not None and along.way_key == ("leg", "TESTA", "TESTJ", 0)
    hills = {"TESTA": (0.0, 0.0), "TESTJ": (50.0, 50.0), "TESTB": (100.0, 0.0)}   # (the straight way: over the land)
    waits = position.Positioner(hills.get, lambda *a: None, snap=snap)
    held = waits.fix(plan, h + 165)
    assert held is not None and (held.x, held.y) == (0.0, 0.0)          # (while its way is looked for: where it
    waits.warm(1.0)                                                      # set off, not out on the land)
    assert waits.fix(plan, h + 165).y > 5.0                              # (none found: drawn straight after all)


def test_live_trains_placed_by_their_timetable_with_their_journey():
    import datetime as dt

    from rstools.livefeed import onmap, position, schedule
    from rstools.network import model as net_model
    net = net_model.Network()
    net.places = {"TESTA": (0.0, 0.0), "TESTJ": (50.0, 0.0), "TESTB": (100.0, 0.0)}
    net.names = {"TESTA": "Test A", "TESTJ": "Test Jn", "TESTB": "Test B"}
    plan = schedule.day_plans([_schedule("A1", "P")], dt.date(2026, 12, 7))[0]
    live = model.LiveState(_ref())
    act = [{"header": {"msg_type": "0001"}, "body": {"train_id": "871A23MZ07", "train_uid": "A1",
                                                    "creation_timestamp": "1765100000000"}}]
    live.take("TRAIN_MVT_ALL_TOC", json.dumps(act).encode())
    live.take("TRAIN_MVT_ALL_TOC", TRUST)                              # left TESTA 3 late
    (tr,) = live.now(at=1765100100)
    assert tr.uid == "A1" and tr.late == 3
    pos = position.Positioner(net.places.get, lambda a, b: None)
    got = onmap.placed(net, [tr], 8 * 3600 + 165 + 180, {"A1": plan}, pos)   # 3 late: half way to the junction
    assert len(got) == 1 and 20.0 < got[0].x < 25.0 and got[0].heading == pytest.approx(0.0)   # (from a stop)
    assert got[0].plan is plan
    hhmm = lambda s: f"{s // 3600:02d}{s % 3600 // 60:02d}"
    rows = onmap.journey(plan, live.reports_of("871A23MZ07"), net.names.get, hhmm)
    assert rows[0][0] == "Test A" and rows[0][1] == "2" and rows[0][4] == "3 min late" and rows[0][3]
    assert rows[1][2].startswith("pass") and rows[1][3] == ""
    title, lines, at = onmap.summary(got[0], net.names.get, str)
    assert title.startswith("1A23 Test A") and lines[0] == "Southern" and at == 0
    cancel = [{"header": {"msg_type": "0002"}, "body": {"train_id": "871A23MZ07", "canx_timestamp": "1765100090000"}}]
    live.take("TRAIN_MVT_ALL_TOC", json.dumps(cancel).encode())
    assert onmap.placed(net, live.now(at=1765100100), 8 * 3600, {"A1": plan}, pos) == []


def test_every_timing_point_of_great_britain_from_bplan(tmp_path):
    from rstools.network import places
    geo = tmp_path / "Geography_test.txt"
    geo.write_text("\n".join(["LOC\tA\tTESTA\tTest A\t01-01-1995 00:00:00\t\t530000\t180000\tT\t1\t99001\tN\t ",
                              "LOC\tA\tGONE\tGone\t01-01-1995 00:00:00\t01-01-2000 00:00:00\t530000\t180000\tT"
                              "\t1\t9\tN\t ",
                              "LOC\tA\tNOWHERE\tNowhere\t01-01-1995 00:00:00\t\t0\t0\tO\t1\t\tN\t ",
                              "NWK\tA\tTESTA\tTESTB\tFL"]), encoding="latin-1")
    got = places.from_geography(str(geo), {})
    assert list(got) == ["TESTA"] and got["TESTA"] == places.Place("Test A", 530000, 180000, "99001")
    out = str(tmp_path / "places.json.zst")
    places.write(got, out)
    assert places.load(out) == got and places.by_stanox(got) == {"99001": "TESTA"}
    assert places.load(str(tmp_path / "missing.json.gz")) == {}
    assert len(places.load()) > 5000                                   # (the shipped list: all of GB)


def test_bplan_places_far_from_their_links_or_naptan_are_put_right_or_left_out(tmp_path):
    """BPLAN gives some junctions the place of one of the same name elsewhere (Norwood Jn hundreds of kilometres
    out), a few stations a place far from the station, and one a placeholder (333333, 222222): a station is put at
    its NaPTAN place, a point whose links are mostly far longer than BPLAN's distances at TPS's place for it, or
    left out, and a placeholder is no place."""
    from rstools.network import places

    def loc(tip, e, n):
        return f"LOC\tA\t{tip}\t{tip.title()}\t01-01-1995 00:00:00\t\t{e}\t{n}\tT\t1\t\tN\t "

    def nwk(a, b, metres):
        return f"NWK\tA\t{a}\t{b}\tFL\t\t01-01-1995 00:00:00\t\tU\tU\t{metres:05d}\tN\tN\tN\t4\tN\t \t0\t"
    geo = tmp_path / "Geography_test.txt"
    geo.write_text("\n".join([
        loc("AAA", 530000, 180000), loc("BBB", 532000, 180000), loc("JNC", 431000, 280000),
        loc("JN2", 600000, 300000), loc("MRKSTGB", 333333, 222222), loc("STN", 400000, 400000), loc("STN2", 0, 0),
        nwk("AAA", "JNC", 1000), nwk("JNC", "BBB", 1000), nwk("AAA", "BBB", 2000), nwk("AAA", "JN2", 500),
        nwk("JN2", "BBB", 500)]), encoding="latin-1")
    known = {"STN": (450000.0, 300000.0), "STN2": (451000.0, 301000.0)}
    got = places.from_geography(str(geo), {}, known, {"JNC": (531000.4, 180020.0), "JN2": (700000.0, 100000.0)})
    assert sorted(got) == ["AAA", "BBB", "JNC", "STN", "STN2"]
    assert (got["JNC"].east, got["JNC"].north) == (531000, 180020)           # (TPS's place agrees with its links)
    assert all((got[t].east, got[t].north) == known[t] for t in ("STN", "STN2"))   # (NaPTAN's: far off, or none)
    assert (got["AAA"].east, got["AAA"].north) == (530000, 180000)           # (beside a misplaced one: kept)
    assert places._placeholder(333333) and places._placeholder(22222) and not places._placeholder(530000)


# ------------------------------------------------------------------------------------------- restrictions, PPM
TSR = json.dumps({"TSRBatchMsgV1": {"TSRBatchMsg": {"routeGroup": "Sussex", "publishDate": "1765100000000", "tsr": [
    {"TSRID": "1", "RouteGroupName": "Sussex", "TSRReference": "SX/1", "FromLocation": "Test A",
     "ToLocation": "Test B Stn", "LineName": "Up Fast", "Direction": "Up", "PassengerSpeed": "50",
     "FreightSpeed": "40", "ValidFromDate": "1765000000000", "ValidToDate": "1766000000000", "Reason": "Track"},
    {"TSRID": "2", "FromLocation": "Nowhere", "ToLocation": "", "PassengerSpeed": "20",
     "ValidFromDate": "1700000000000", "ValidToDate": "1700000001000"}]}}}).encode()


def test_temporary_speed_restrictions_read_kept_and_placed(tmp_path):
    from rstools.livefeed import tsr
    from rstools.network import model as net_model
    route, rows = tsr.parse(TSR)
    assert route == "Sussex" and [r.tsr_id for r in rows] == ["1", "2"]
    r = rows[0]
    assert (r.passenger, r.freight, r.line, r.reason) == (50, 40, "Up Fast", "Track")
    assert r.speed_text == "50 mph (freight 40 mph)" and r.in_force(1765100000) and not rows[1].in_force(1765100000)
    store = tsr.Restrictions()
    assert store.take(TSR) == 2 and store.take(b"not json") == 0
    assert [x.tsr_id for x in store.now(1765100000)] == ["1"]
    path = str(tmp_path / "tsr.json")
    store.save(path)
    again = tsr.Restrictions()
    again.load(path)
    assert [x.tsr_id for x in again.now(1765100000)] == ["1"]
    net = net_model.Network()
    net.places = {"TESTA": (0.0, 0.0), "TESTB": (10.0, 0.0)}
    net.names = {"TESTA": "Test A", "TESTB": "Test B"}
    names = tsr.place_names(net)
    assert names("Test A") == "TESTA" and names("Test B Stn") == "TESTB" and names("Nowhere at all") is None
    got, lost = tsr.placed(net, rows, net.places.get, lambda a, b, *_line: [a, (5.0, 1.0), b])
    assert len(got) == 1 and lost == 1 and got[0].way[1] == (5.0, 1.0) and got[0].how == tsr.NAMED
    card = tsr.card(r)
    assert card[0] == ("Speed restriction 50 mph (freight 40 mph)", "title")
    assert "Reason: Track" in [c for c, _k in card]
    assert tsr.card(r, tsr.NAMED)[-1] == (tsr.NOT_EXACT, "") and tsr.card(r, tsr.NEAR)[-1] == (tsr.NEAR_ONLY, "")
    assert not any(t.startswith("Network Rail's comment") for t, _k in card)          # (none sent: no row)
    r.comments = "An acceleration board\n is  provided."
    assert ("Network Rail's comment: An acceleration board is provided.", "") in tsr.card(r)
    r.comments = "word " * 200
    long = next(t for t, _k in tsr.card(r) if t.startswith("Network Rail's comment: "))
    assert long.endswith("word...") and len(long) <= len("Network Rail's comment: ") + tsr.COMMENT_MOST + 3


def _tsr_rows(*rows) -> bytes:
    """A made-up batch for the route group Testshire: (id, from, to, miles from, chains, miles to, chains[, more])."""
    out = []
    for i, start, end, m1, c1, m2, c2, *more in rows:
        out.append({"TSRID": str(i), "RouteGroupName": "Testshire", "RouteCode": "TS101", "FromLocation": start,
                    "ToLocation": end, "LineName": "Up Slow", "Direction": "up", "PassengerSpeed": "30",
                    "SubunitType": "chains", "MileageFrom": m1, "SubunitFrom": c1, "MileageTo": m2,
                    "SubunitTo": c2, **(more[0] if more else {})})
    return json.dumps({"TSRBatchMsgV1": {"TSRBatchMsg": {"routeGroup": "Testshire", "tsr": out}}}).encode()


def test_a_restrictions_mileages_are_read_and_kept_where_older_versions_do_not_trip(tmp_path):
    """The feed's mileages (miles with chains or yards) and route code are read. A saved file keeps them apart
    from the rows, as a version before 5.0.71 drops a route group whose rows have a field it does not know, and
    every version reads the weekly file; a file without them still loads."""
    from rstools.livefeed import tsr
    body = _tsr_rows((1, "Test A", "Test B", "12", "40", "13", "0"),
                     (2, "Test A", "Test A", "3", "880", "3", "880", {"SubunitType": "yards"}),
                     (3, "Test A", "Test B", None, None, "x", "1"), (4, "Test A", "Test B", "5", "9999", "-1", "0"))
    rows = tsr.parse(body)[1]
    assert [(r.miles_from, r.miles_to) for r in rows] == [(12.5, 13.0), (3.5, 3.5), (None, None), (None, None)]
    assert rows[0].route_code == "TS101"
    store = tsr.Restrictions()
    store.take(body, at=5.0)
    data = store.as_data()
    assert all(set(row) == {"tsr_id", "route", "reference", "start", "end", "line", "direction", "passenger",
                            "freight", "valid_from", "valid_to", "reason", "comments"}
               for row in data["routes"]["Testshire"])               # (the fields every version knows, no more)
    assert data["miles"]["Testshire"][:2] == [[12.5, 13.0, "TS101"], [3.5, 3.5, "TS101"]]     # (row by row)
    path = str(tmp_path / "tsr.json")
    store.save(path)
    again = tsr.Restrictions()
    again.load(path)
    assert [(r.miles_from, r.miles_to, r.route_code) for r in again.by_route["Testshire"]][:2] == [
        (12.5, 13.0, "TS101"), (3.5, 3.5, "TS101")] and list(again.by_route) == ["Testshire"]
    older = tsr.Restrictions()
    assert older.merge({"routes": data["routes"], "received": data["received"]}) == ["Testshire"]
    assert older.by_route["Testshire"][0].miles_from is None and len(older.by_route["Testshire"]) == 4
    by_id = tsr.Restrictions()                                       # (as 5.0.71 wrote them: by TSRID)
    by_id.merge(dict(data, miles={"Testshire": {"1": [12.5, 13.0, "TS101"]}}))
    assert [r.miles_from for r in by_id.by_route["Testshire"]] == [12.5, None, None, None]
    odd = tsr.Restrictions()             # (mileages that are no mileages: the restriction kept, without them)
    odd.merge(dict(data, miles={"Testshire": [["far", 13.0, "TS101"], [1.0], [1.0, 2.0, 7], [True, 2.0, "x"]]}))
    assert [(r.tsr_id, r.miles_from) for r in odd.by_route["Testshire"]] == [("1", None), ("2", None), ("3", None),
                                                                              ("4", None)]
    for bad in ({"Testshire": 7}, {"Testshire": {"1": 7}}, [1], {"Testshire": [[1e9, 2.0, "x"]]}):
        again = tsr.Restrictions()
        assert again.merge(dict(data, miles=bad)) == ["Testshire"] and len(again.by_route["Testshire"]) == 4
    assert ("12m 40ch to 13m 00ch", "") in tsr.card(rows[0]) and ("3m 40ch", "") in tsr.card(rows[1])


def test_restrictions_with_one_id_keep_their_own_mileages_and_odd_files_never_raise(tmp_path):
    """Two restrictions of a route group with the same TSRID (or none) each keep their own mileages through a
    save. A file of any shape is read without an error: a time of receipt too big for a number or not finite
    counts as not known, a date past the year 3000 leaves its row out (it cannot be written on the card), a row
    whose ID is a list is left out alone, and a message nested too deep to walk reads as none."""
    from rstools.livefeed import tsr
    store = tsr.Restrictions()
    store.take(_tsr_rows((7, "Test A", "Test B", "1", "0", "2", "0"), (7, "Test A", "Test B", "50", "0", "51", "0"),
                         ("", "Test A", "Test B", "9", "0", "9", "40")), at=5.0)
    path = str(tmp_path / "tsr.json")
    store.save(path)
    again = tsr.Restrictions()
    again.load(path)
    assert [(r.miles_from, r.miles_to) for r in again.by_route["Testshire"]] == [(1.0, 2.0), (50.0, 51.0), (9.0, 9.5)]
    data = store.as_data()
    row = dict(data["routes"]["Testshire"][0])
    for when, want in ((10 ** 400, 0.0), (float("inf"), 0.0), (float("nan"), 0.0), (-5, 0.0), ("soon", 0.0),
                       (2000.5, 2000.5)):
        got = tsr.Restrictions()
        assert got.merge({"routes": {"Testshire": [row]}, "received": {"Testshire": when}}) == ["Testshire"]
        assert got.received["Testshire"] == want
    odd = tsr.Restrictions()
    odd.merge({"routes": {"Testshire": [dict(row, tsr_id="a", valid_to=4e10), dict(row, tsr_id=[1]),
                                        dict(row, tsr_id="b", valid_to=1.9e9), "text", dict(row, miles_from="x")]}})
    assert [r.tsr_id for r in odd.by_route["Testshire"]] == ["b", "7"]
    for r in odd.by_route["Testshire"]:
        assert tsr.card(r)                                           # (a card can be written for every row kept)
    deep = ("[" * 3000 + "]" * 3000).encode()
    assert tsr.parse(deep) == ("", []) and tsr.parse(b'{"a":' * 3000 + b"1" + b"}" * 3000) == ("", [])


def test_a_restrictions_line_and_direction_read_as_one_plain_row():
    from rstools.livefeed import tsr
    said = lambda line, direction: tsr._line_text(line, direction)
    assert said("Down Main", "down") == "Down Main line" and said("Single", "both") == "Single line, both"
    assert said("Up Direction Single Line", "up") == "Up Direction Single Line"
    assert said("", "up") == "up" and said("Reversible", "") == "Reversible line"


def test_a_restrictions_named_locations_are_found_as_the_feed_writes_them():
    """The feed's names against the map's: brackets, Jn and Junction, a level crossing by its name, and a name
    found only in part ('Test A Tunnel' at Test A, 'Fenby South Jn' at Fenby Jn), which is said not to be whole."""
    from rstools.livefeed import tsr
    from rstools.network import model as net_model
    net = net_model.Network()
    net.places = {"TESTA": (0.0, 0.0), "FENBYJ": (40.0, 0.0), "LEIGHA": (80.0, 0.0), "LEIGHB": (900.0, 0.0),
                  "LNDNX": (120.0, 0.0)}
    net.names = {"TESTA": "Test A (Testshire)", "FENBYJ": "Fenby Junction", "LEIGHA": "Leighford (North)",
                 "LEIGHB": "Leighford (South)", "LNDNX": "London Exampleton"}
    find = tsr.Finder(net, net.places.get, [((60.0, 0.0), "Drovers Lane"), ((61.0, 0.0), "")]).find
    assert find("Test A") == ([(0.0, 0.0)], True) and find("Test A (Testshire)") == ([(0.0, 0.0)], True)
    assert find("Fenby Jn") == ([(40.0, 0.0)], True) and find("Exampleton Stn") == ([(120.0, 0.0)], True)
    assert find("Drovers Lane LC (AHB)") == ([(60.0, 0.0)], True)
    assert find("Leighford") == ([(80.0, 0.0), (900.0, 0.0)], True)          # (two of the name: both given)
    assert find("Test A Tunnel (Up portal)") == ([(0.0, 0.0)], False)
    assert find("Fenby South Jn") == ([(40.0, 0.0)], False)
    assert find("Leighford-on-Sea Viaduct")[1] is False and find("Nowhere at all") == ([], False)
    net.places["NORTHX"], net.names["NORTHX"] = (300.0, 0.0), "North Exampleton"
    find = tsr.Finder(net, net.places.get).find
    assert find("North Nowhere Jn") == ([], False)       # (a compass word alone finds no 'North ...' place)


def test_a_restriction_is_drawn_at_its_mileages_else_between_or_near_its_locations():
    """With mileages held, a restriction is put at them on the route by its named locations, whichever of two
    places of a name that is; without, between the two locations, or as a short mark at the one location; one
    named only by a name two places have is not placed. The card says when it is not at its mileages."""
    from rstools.livefeed import tsr
    from rstools.network import mileage
    from rstools.network import model as net_model
    net = net_model.Network()
    net.north = 100000.0
    U = net_model.UNIT
    net.places = {"TESTA": (0.0, 0.0), "TESTB": (160.0, 0.0), "LEIGHA": (80.0, 0.0), "LEIGHB": (80.0, 500.0),
                  "OTHER": (80.0, 2000.0)}
    net.names = {"TESTA": "Test A", "TESTB": "Test B", "LEIGHA": "Leighford (North)", "LEIGHB": "Leighford (South)",
                 "OTHER": "Otherton"}
    # one made-up route, TST: 10 miles at Test A, a mile every 1,600 m east, through Leighford (North) to Test B
    miles = mileage.Mileages([("TST", [(0.0, 100000.0, 10.0), (16000.0, 100000.0, 20.0)]),
                              ("FAR", [(8000.0, 50000.0, 70.0), (8000.0, 40000.0, 80.0)])])
    asked: list = []

    def way(a, b, direction, line):
        asked.append((direction, line))
        return [a, b]
    around = lambda p, direction, line, each: [(p[0] - each, p[1]), (p[0] + each, p[1])]
    rows = tsr.parse(_tsr_rows((1, "Test A", "Test B", "12", "0", "13", "40"),       # at its mileages
                               (2, "Leighford", "Leighford", "15", "0", "15", "0"),    # ... which tell which Leighford
                               (3, "Test A", "Test B", "55", "0", "56", "0"),          # mileages of nowhere near
                               (4, "Test A Tunnel", "Test A Tunnel", None, None, None, None),
                               (5, "Leighford", "Leighford", None, None, None, None),  # two of the name: not placed
                               (6, "Nowhere at all", "Test B", None, None, None, None),
                               (7, "Leighford", "Otherton", None, None, None, None),   # too far apart: neither
                               (8, "Test B", "Test B Tunnel", None, None, None, None)))[1]  # both names one place
    got, lost = tsr.placed(net, rows, net.places.get, way, around, miles)
    by = {g.restriction.tsr_id: g for g in got}
    assert lost == 2 and sorted(by) == ["1", "2", "3", "4", "6", "8"]
    assert by["8"].how == tsr.NEAR and by["8"].way == [(160.0 - tsr.MARK, 0.0), (160.0 + tsr.MARK, 0.0)]
    assert by["1"].how == tsr.MILEAGE and by["1"].way == [(3200.0 / U, 0.0), (5600.0 / U, 0.0)]
    assert by["2"].how == tsr.MILEAGE and by["2"].way == [(80.0 - tsr.MARK, 0.0), (80.0 + tsr.MARK, 0.0)]
    assert by["3"].how == tsr.NAMED and by["3"].way == [(0.0, 0.0), (160.0, 0.0)]
    assert by["4"].how == tsr.NEAR and by["4"].way == [(-tsr.MARK, 0.0), (tsr.MARK, 0.0)]
    assert by["6"].how == tsr.NEAR and by["6"].way == [(160.0 - tsr.MARK, 0.0), (160.0 + tsr.MARK, 0.0)]
    assert set(asked) == {("up", "Up Slow")}                         # (the way is asked for its direction and line)
    assert tsr.card(by["1"].restriction, by["1"].how)[-1][0].startswith(("Network Rail reference", "12m 00ch"))
    assert tsr.card(by["3"].restriction, by["3"].how)[-1] == (tsr.NOT_EXACT, "")
    assert tsr.card(by["4"].restriction, by["4"].how)[-1] == (tsr.NEAR_ONLY, "")


def test_a_comment_says_where_a_restriction_is(tmp_path):
    """(5.0.76, the owner; every comment invented) Where the feed sends no mileages, the comment is read: its two
    mileages, the one it starts at, the one it is at, a route code, never what it says of boards."""
    from rstools.livefeed import tsr
    said = lambda text: tsr.noted(tsr.parse(_tsr_rows((1, "Test A", "Test B", None, None, None, None,
                                                       {"Comments": text})))[1][0])
    got = said("30 MPH TSR REQUIRED 12M 40CH - 13M 00CH, 2100, TST DUE TO TRACK CONDITION.")
    assert (got.kind, got.miles_from, got.miles_to) == (tsr.RANGE, 12.5, 13.0) and "TST" in got.routes
    got = said("TST UP SLOW 13m 20c to 12m 60c at 12:00")
    assert (got.kind, got.miles_from, got.miles_to) == (tsr.RANGE, 13.25, 12.75)
    assert said("Mileage 3 miles 880 yards to 4 miles 0 yards").miles_from == 3.5
    got = said("Actual location is Made-up Gate Crossing - 14m 40ch")
    assert (got.kind, got.miles_from, got.miles_to) == (tsr.AT, 14.5, 14.5)
    got = said("Repeater warning boards are ahead of Test A for the restriction commencing at 12 miles 20 chains.")
    assert (got.kind, got.miles_from, got.miles_to) == (tsr.START, 12.25, None)
    got = said("Speed indicator on Up Slow line at 12 miles 20 chains is situated to the right of the track.")
    assert (got.kind, got.miles_from) == (tsr.START, 12.25)
    # a board's own mileage is not the restriction's, nor are two mileages in a sentence about boards
    for text in ("The warning board on the Up Slow line at 11 miles 40 chains applies to trains to the Up Fast.",
                 "Warning boards at 11m 40ch to 11m 60ch are provided.", "An acceleration board is provided.", "",
                 "A termination board is at 13 miles 10 chains.", "Speed 30/40mph from 02:00 on the 16th"):
        assert said(text).kind == "", text
    r = tsr.parse(_tsr_rows((1, "Test A", "Test B", "12", "0", "13", "40", {"Comments": "TSR 15M 0CH - 16M 0CH"})
                  ))[1][0]
    assert tsr.mileages(r)[:2] == (12.0, 13.5) and tsr.mileages(r)[3] == "feed"      # (the feed's own come first)


def test_a_restriction_is_placed_by_what_its_comment_says():
    """(5.0.76; invented) With no mileages from the feed: at the comment's two mileages (on the route it names
    where two are there); from the mileage it starts at to its second location; at a place it names within the
    stretch. The card says which, and a comment about boards moves nothing."""
    from rstools.livefeed import tsr
    from rstools.network import mileage
    from rstools.network import model as net_model
    net = net_model.Network()
    net.north = 100000.0
    U = net_model.UNIT
    net.places = {"TESTA": (0.0, 0.0), "TESTB": (160.0, 0.0), "MIDWAY": (60.0, 0.0), "OTHER": (80.0, 2000.0)}
    net.names = {"TESTA": "Test A", "TESTB": "Test B", "MIDWAY": "Midwayford", "OTHER": "Otherton"}
    # two made-up routes side by side from Test A: TST counts from 10 miles, TSX from 12 (a mile every 1,600 m)
    miles = mileage.Mileages([("TST", [(0.0, 100000.0, 10.0), (16000.0, 100000.0, 20.0)]),
                              ("TSX", [(0.0, 100000.0, 12.0), (16000.0, 100000.0, 22.0)])])
    way = lambda a, b, direction, line: [a, b]
    around = lambda p, direction, line, each: [(p[0] - each, p[1]), (p[0] + each, p[1])]
    none = (None, None, None, None)
    rows = tsr.parse(_tsr_rows(
        (1, "Test A", "Test B", *none, {"Comments": "30 MPH TSR REQUIRED 13M 0CH - 13M 40CH, 2100, TST"}),
        (2, "Test A", "Test B", *none, {"Comments": "TSR REQUIRED 13M 0CH - 13M 40CH ON THE TSX"}),
        (3, "Test A", "Test B", *none, {"Comments": "Up Slow restriction commencing at 14 miles 0 chains, TST"}),
        (4, "Test A", "Test B", *none, {"Comments": "RAIL DEFECT AT MIDWAYFORD 123456"}),
        (5, "Test A", "Test B", *none, {"Comments": "A repeater warning board is provided ahead of Midwayford"}),
        (6, "Test A", "Test B", *none, {"Comments": "Tamping at Otherton"}),            # (nowhere near the stretch)
        (7, "Test A", "Test B", *none, {"Comments": "TSR REQUIRED 70M 0CH - 70M 40CH"})))[1]   # (not here)
    got, lost = tsr.placed(net, rows, net.places.get, way, around, miles)
    by = {g.restriction.tsr_id: g for g in got}
    assert lost == 0
    assert by["1"].how == tsr.MILEAGE and by["1"].way == [(4800.0 / U, 0.0), (5600.0 / U, 0.0)]
    assert by["2"].how == tsr.MILEAGE and by["2"].way == [(1600.0 / U, 0.0), (2400.0 / U, 0.0)]     # (on TSX)
    assert by["3"].how == tsr.STARTS and by["3"].way == [(6400.0 / U, 0.0), (160.0, 0.0)]
    assert by["4"].how == tsr.NOTED_AT and by["4"].at == "MIDWAYFORD"
    assert by["4"].way == [(60.0 - tsr.MARK, 0.0), (60.0 + tsr.MARK, 0.0)]
    for i in ("5", "6", "7"):
        assert by[i].how == tsr.NAMED and by[i].way == [(0.0, 0.0), (160.0, 0.0)], i
    last = lambda i: tsr.card(by[i].restriction, by[i].how, by[i].at)[-1][0]
    assert last("1") == tsr.BY_COMMENT and last("3") == tsr.FROM_START
    assert last("4") == "Drawn at MIDWAYFORD, which Network Rail's comment names: its exact place is not held."
    assert last("5") == tsr.NOT_EXACT


def test_a_restriction_runs_along_the_track_of_its_direction_and_line(monkeypatch):
    """Between two places the restriction follows a track of its own direction, and of its line where the track
    model tells main from slow; with none said, or no such track, the nearest."""
    from rstools.livefeed import position
    from rstools.network import model as net_model
    from rstools.network import tracks
    # three tracks side by side, 4 m apart, 2 km long: Up main, Down main, Up slow (made-up track IDs)
    graph = {"nodes": [[0, 1000], [2000, 1000], [0, 1004], [2000, 1004], [0, 1008], [2000, 1008]],
             "edges": [[0, 1, []], [2, 3, []], [4, 5, []]],
             "info": [("TST", "1100", 0, 0.0, 1.2), ("TST", "2100", 0, 0.0, 1.2), ("TST", "1200", 0, 0.0, 1.2)]}
    monkeypatch.setattr(tracks, "load", lambda *a: graph)
    net = net_model.Network()
    net.north = 2000.0
    way, around = position.restriction_ways(net)
    y = lambda northing: (net.north - northing) / net_model.UNIT
    a, b = (5.0, y(1003)), (15.0, y(1003))                           # (both nearest the Down main)
    assert {p[1] for p in way(a, b)} == {y(1004)}
    assert {p[1] for p in way(a, b, "up", "Up Main")} == {y(1000)}
    assert {p[1] for p in way(a, b, "up", "Up Slow")} == {y(1008)}
    assert {p[1] for p in way(a, b, "down", "Down Fast")} == {y(1004)}
    assert around(a, "up", "Up Relief", 1.0) == [(4.0, y(1008)), (6.0, y(1008))]
    assert around((0.5, y(1000)), "up", "", 1.0) == [(0.0, y(1000)), (1.5, y(1000))]     # (no further than its end)
    assert way(a, a) is None and around((5.0, y(90000)), "up", "", 1.0) is None


def test_the_weekly_speed_restrictions_are_merged_newest_first(tmp_path):
    """A route group's batch is taken from the weekly file only where it is newer than the one held; a file kept
    by an older version ({route: rows}) still loads."""
    from rstools.livefeed import tsr
    held = tsr.Restrictions()
    held.take(TSR, at=1000.0)
    weekly = tsr.Restrictions()
    weekly.take(TSR.replace(b'"SX/1"', b'"SX/9"'), at=2000.0)
    weekly.take(TSR.replace(b'"routeGroup": "Sussex"', b'"routeGroup": "Kent"').replace(b'"Sussex"', b'"Kent"'),
                at=500.0)
    data = weekly.as_data()
    assert sorted(held.merge(data)) == ["Kent", "Sussex"]
    assert held.by_route["Sussex"][0].reference == "SX/9" and held.received["Sussex"] == 2000.0
    assert held.merge(data) == []                                       # (nothing newer the second time)
    older = tsr.Restrictions()
    older.take(TSR, at=3000.0)
    assert older.merge(data) == ["Kent"]                                # (its own Sussex is newer)
    old_file = tmp_path / "tsr.json"
    old_file.write_text(json.dumps({"Sussex": data["routes"]["Sussex"]}))
    again = tsr.Restrictions()
    again.load(str(old_file))
    assert [r.reference for r in again.by_route["Sussex"]] == ["SX/9", ""]


def test_the_weekly_file_is_fetched_from_a_web_address(monkeypatch):
    """fetch_weekly reads the file from the project's own release (the web answered here by a stand-in), merges it,
    takes nothing while there is no file yet, and raises OSError when it cannot be had or is too large; nothing of
    the planner's goes in the request."""
    import io
    import urllib.error
    import urllib.request
    from rstools import limits, updater
    from rstools.livefeed import tsr
    assert tsr.WEEKLY_URL == f"https://github.com/{updater.REPO}/releases/download/tsr-weekly/tsr.json"
    weekly = tsr.Restrictions()
    weekly.take(TSR, at=2000.0)
    body = json.dumps(weekly.as_data()).encode()
    asked = []

    def answer(req, timeout=0):
        asked.append(req)
        if req.full_url.endswith("/missing.json"):
            raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b""))
        if req.full_url.endswith("/down.json"):
            raise urllib.error.HTTPError(req.full_url, 503, "Unavailable", {}, io.BytesIO(b""))
        return io.BytesIO(body)
    monkeypatch.setattr(urllib.request, "urlopen", answer)
    into = tsr.Restrictions()
    assert tsr.fetch_weekly(into) == ["Sussex"] and len(into.by_route["Sussex"]) == 2
    assert asked[0].full_url == tsr.WEEKLY_URL and not asked[0].has_header("Authorization")
    assert tsr.fetch_weekly(into, "https://example.invalid/missing.json") == []
    with pytest.raises(OSError, match="HTTP 503"):
        tsr.fetch_weekly(into, "https://example.invalid/down.json")
    monkeypatch.setattr(limits, "get", lambda name: 10)
    with pytest.raises(OSError, match="larger than the .* the File limits allow"):
        tsr.fetch_weekly(tsr.Restrictions())


def test_the_weekly_job_collects_the_batches_and_writes_them(tmp_path, monkeypatch):
    """packaging/tsr_weekly.py listens to the TSR topic alone, stops once the batches have stopped, and writes them;
    with no batch it writes nothing; with no account it refuses."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("tsr_weekly", os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "packaging", "tsr_weekly.py"))
    job = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(job)
    out = tmp_path / "tsr.json"
    monkeypatch.delenv("NR_FEED_USERNAME", raising=False)
    assert job.main(["--out", str(out)]) == 2
    monkeypatch.setenv("NR_FEED_USERNAME", "me@example.com")
    monkeypatch.setenv("NR_FEED_PASSWORD", "right")
    feed = FakeFeed(frames=[("TSR_ALL_ROUTE", TSR), ("TD_ALL_SIG_AREA", TD)])
    try:
        from rstools.livefeed import tsr
        start = time.time()
        got = tsr.collect("me@example.com", "right", start + 30, quiet=0.5, host="127.0.0.1", port=feed.port,
                          tick=0.05)
        assert time.time() - start < 10 and list(got.by_route) == ["Sussex"]
        assert feed.subscribed == ["/topic/TSR_ALL_ROUTE"]
        assert job.main(["--out", str(out), "--host", "127.0.0.1", "--port", str(feed.port), "--quiet", "0.5",
                         "--until", "23:59"]) == 0
        data = json.loads(out.read_text())
        assert list(data["routes"]) == ["Sussex"] and data["received"]["Sussex"] > 0
    finally:
        feed.close()
    quiet = FakeFeed()
    try:
        out.unlink()
        start = time.time()
        got = tsr.collect("me@example.com", "right", start + 1.0, quiet=0.5, host="127.0.0.1", port=quiet.port,
                          tick=0.05)
        assert got.by_route == {} and time.time() - start < 5
    finally:
        quiet.close()



def test_tsr_weekly_stops_at_once_when_its_time_has_passed():
    """A late or manual start does not wait for tomorrow's hh:mm (the job would only hit its timeout)."""
    import datetime as dt
    import importlib.util
    spec = importlib.util.spec_from_file_location("tsr_weekly", os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "packaging", "tsr_weekly.py"))
    job = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(job)
    utc = dt.timezone.utc
    early = dt.datetime(2026, 12, 11, 5, 5, tzinfo=utc)
    assert job.deadline("07:50", early) == dt.datetime(2026, 12, 11, 7, 50, tzinfo=utc).timestamp()
    late = dt.datetime(2026, 12, 11, 9, 30, tzinfo=utc)
    assert job.deadline("07:50", late) == late.timestamp()


def test_tsr_weekly_runs_hand_on_until_one_can_listen_at_six():
    """Runs from Thursday wait and start the next run until Friday 02:15, then one listens until 07:50; other days,
    and Friday after 07:50, end at once. Each wait and the listening fit in the job's timeout."""
    import datetime as dt
    import importlib.util
    import re
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    spec = importlib.util.spec_from_file_location("tsr_weekly", os.path.join(root, "packaging", "tsr_weekly.py"))
    job = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(job)
    with open(os.path.join(root, ".github", "workflows", "tsr-weekly.yml"), encoding="utf-8") as fh:
        limit = int(re.search(r"timeout-minutes: (\d+)", fh.read()).group(1)) * 60
    utc = dt.timezone.utc

    def at(day, h, m=0):
        return job.plan(dt.datetime(2026, 12, day, h, m, tzinfo=utc))
    assert at(24, 3, 35) == ("pass", job.PASS_AFTER)                    # Thursday morning: wait the longest
    assert at(25, 0, 10) == ("pass", 125 * 60)                          # just after midnight: wait until 02:15
    assert at(25, 2, 15) == ("listen", 0) and at(25, 5, 59) == ("listen", 0)
    assert at(25, 7, 50) == ("done", 0) and at(25, 21, 52) == ("done", 0)   # (a start hours late)
    assert at(23, 12) == ("done", 0) and at(26, 4) == ("done", 0)       # (Wednesday, Saturday)
    assert job.PASS_AFTER + 600 < limit                                 # (set-up included)
    assert (job.LISTEN_UNTIL - job.LISTEN_FROM).total_seconds() + 600 < limit
    t = dt.datetime(2026, 12, 24, 3, 35, tzinfo=utc)                    # follow the chain from the first start
    while (step := job.plan(t))[0] == "pass":
        t += dt.timedelta(seconds=step[1] + 120)                        # (the next run begins a little later)
    assert step[0] == "listen" and t < dt.datetime(2026, 12, 25, 5, 30, tzinfo=utc)

RTPPM = json.dumps({"RTPPMDataMsgV1": {"RTPPMData": {
    "snapshotTStamp": "1765100000000",
    "NationalPage": {"NationalPPM": {"Total": "12000", "OnTime": "10800", "Late": "1000", "CancelVeryLate": "200",
                                     "PPM": {"rag": "G", "text": "90"}, "RollingPPM": {"rag": "A", "text": "87"}}},
    "OperatorPage": [{"Operator": {"code": "88", "name": "Southern", "Total": "900", "OnTime": "800", "Late": "80",
                                   "CancelVeryLate": "20", "PPM": {"rag": "A", "text": "89"},
                                   "RollingPPM": {"rag": "R", "text": "80"}},
                      "OprServiceGrp": [{"name": "Sussex Coast", "Total": "300", "PPM": {"text": "85"}}]},
                     {"Operator": {"code": "21", "name": "Avanti West Coast", "Total": "200",
                                   "PPM": {"text": "-1"}}, "OprServiceGrp": {"name": "Lone group", "Total": "1"}}]}}})


def test_punctuality_today_from_rtppm():
    from rstools.livefeed import rtppm
    snap = rtppm.parse(RTPPM.encode())
    assert snap is not None and snap.at == 1765100000 and snap.national is not None
    assert (snap.national.ppm, snap.national.rolling, snap.national.total) == (90, 87, 12000)
    assert [o.name for o in snap.operators] == ["Avanti West Coast", "Southern"]
    south = snap.operators[1]
    assert (south.ppm, south.rag, south.late, south.cancelled) == (89, "A", 80, 20) and south.groups[0].ppm == 85
    assert snap.operators[0].ppm is None and len(snap.operators[0].groups) == 1
    rows = rtppm.table(snap)
    assert rows[0][:2] == ("Great Britain", "90%") and ("    Sussex Coast", "85%") == rows[-1][:2]
    assert rtppm.summary(snap) == "Punctuality today: 90% of 12,000 trains on time (on target), 87% lately"
    assert rtppm.parse(b"[]") is None and rtppm.parse(b"nope") is None


def test_reference_files_fetched_with_the_account_only_when_old(tmp_path, monkeypatch):
    import os

    from rstools.livefeed import download
    asked = []
    monkeypatch.setattr(download, "fetch", lambda e, p, url, name, folder, limit, stop=None: asked.append(url) or
                        os.path.join(folder, name))
    folder = str(tmp_path)
    assert download.reference("me@example.com", "pw", "SMART", folder).endswith("smart.json.gz")
    assert asked == [download.REFERENCE_URL.format(kind="SMART")]
    (tmp_path / "corpus.json.gz").write_bytes(b"x")
    download.reference("me@example.com", "pw", "CORPUS", folder)
    assert len(asked) == 1                                             # (a week old at most: kept)
    download.reference("me@example.com", "pw", "CORPUS", folder, now=__import__("time").time() + 8 * 86400)
    assert len(asked) == 2


def test_a_refusal_that_is_not_about_the_account_is_tried_again(monkeypatch):
    """Network Rail refusing a connection for another reason (a client it still holds from before a drop) is tried
    again, and Live stays on; each connection has a client ID of its own."""
    monkeypatch.setattr(stomp, "WAITS", (0.05,))
    feed = FakeFeed(busy=1)
    states: list = []
    c = stomp.Client("me@example.com", "right", ["TD_ALL_SIG_AREA"], lambda t, b: None, states.append,
                     host="127.0.0.1", port=feed.port)
    try:
        c.start()
        assert _wait(lambda: "Connected" in states)
        assert states[0].startswith("Refused: ") and "trying again" in states[0] and c._thread.is_alive()
        assert len(feed.connects) == 2
    finally:
        c.stop()
        feed.close()
    other = stomp.Client("me@example.com", "right", [], lambda t, b: None)
    assert other.client_id != c.client_id and other.client_id.startswith("me@example.com-tpt-")


def test_the_login_goes_to_network_rail_only_not_where_it_redirects(tmp_path, monkeypatch):
    """Network Rail answers a file request with a redirect to the file's own store, which refuses a request carrying
    a login (error 400): the login is sent to Network Rail and not carried on."""
    import http.client
    import http.server
    import urllib.request

    from rstools.livefeed import download

    def local_only(self):
        assert self.host == "127.0.0.1"
        self.sock = socket.create_connection((self.host, self.port), self.timeout)
    monkeypatch.setattr(http.client.HTTPConnection, "connect", local_only)
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda req, timeout=None: urllib.request.build_opener().open(req, timeout=timeout))
    seen = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            auth = self.headers.get("Authorization")
            seen.append((self.path, bool(auth)))
            if self.path.startswith("/ntrod"):
                self.send_response(302)
                self.send_header("Location", "/store/file.gz")
                self.end_headers()
            elif auth:
                self.send_response(400)
                self.end_headers()
            else:
                self.send_response(200)
                self.send_header("Content-Length", "4")
                self.end_headers()
                self.wfile.write(b"data")

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/ntrod/x"
        path = download.fetch("me@example.com", "pw", url, "got.gz", str(tmp_path), "LIVE_REFERENCE_MAX_BYTES")
        with open(path, "rb") as fh:
            assert fh.read() == b"data"
        assert seen == [("/ntrod/x", True), ("/store/file.gz", False)]
    finally:
        srv.shutdown()
        srv.server_close()
        t.join(2)


def test_a_busy_server_is_said_in_words():
    assert "could not open a session" in stomp.plain("AMQ339009 Exception getting session")
    assert stomp.plain("something else") == "Refused: something else"


def test_a_train_not_activated_while_live_was_on_finds_its_timetable():
    """A train called before Live was on (no activation heard) finds its timetable by headcode and time, allowing
    for lateness; of two, the one calling where it was reported, then the one starting where its TRUST ID says."""
    import datetime as dt

    from rstools.livefeed import onmap, schedule
    day = dt.date(2026, 12, 7)
    early = schedule.day_plans([_schedule("A1", "P")], day)[0]                      # 08:00 TESTA - 08:12 TESTB
    late = schedule.day_plans([_schedule("A2", "P", calls=[
        {"tiploc_code": "TESTC", "departure": "0805"}, {"tiploc_code": "TESTD", "arrival": "0830"}])], day)[0]
    late.headcode = early.headcode
    index = onmap.by_headcode({"A1": early, "A2": late})
    tr = model.LiveTrain("1A23", 0.0, tiploc="TESTD")
    assert onmap.match_plan(tr, index, 8 * 3600 + 600).uid == "A2"               # (it calls where it was seen)
    tr2 = model.LiveTrain("1A23", 0.0, train_id="991A23MZ07")
    assert onmap.match_plan(tr2, index, 8 * 3600 + 600, {"TESTC": "99001"}.get).uid == "A2"   # (its origin)
    tr3 = model.LiveTrain("1A23", 0.0, late=30)
    assert onmap.match_plan(tr3, index, 8 * 3600 + 30 * 60 + 300).uid in ("A1", "A2")
    assert onmap.match_plan(model.LiveTrain("1A23", 0.0), index, 15 * 3600) is None   # (none running then)
    assert onmap.match_plan(model.LiveTrain("9Z99", 0.0), index, 8 * 3600) is None


def test_summer_time_and_trusts_times_an_hour_fast_in_it():
    """In British Summer Time TRUST's planned and actual times arrive an hour fast (the Open Rail Data wiki): the hour
    is taken off, unless a movement's actual time agrees with its queue time (Network Rail has put it right)."""
    import calendar
    utc = lambda *a: calendar.timegm(a + (0,) * (6 - len(a)))
    assert not model.summer_time(utc(2026, 3, 29, 0, 59, 59)) and model.summer_time(utc(2026, 3, 29, 1))
    assert model.summer_time(utc(2026, 10, 25, 0, 59)) and not model.summer_time(utc(2026, 10, 25, 1))
    assert not model.summer_time(utc(2026, 12, 8, 12)) and model.summer_time(utc(2027, 7, 1))

    def movement(queued, actual, planned):
        return json.dumps([{"header": {"msg_type": "0003", "msg_queue_timestamp": str(queued * 1000)},
                            "body": {"train_id": "871A23MZ07", "loc_stanox": "99001",
                                     "actual_timestamp": str(actual * 1000), "planned_timestamp": str(planned * 1000),
                                     "timetable_variation": "3", "variation_status": "LATE",
                                     "event_type": "DEPARTURE"}}]).encode()
    noon = utc(2026, 7, 1, 12)
    live = model.LiveState(_ref())
    live.take("TRAIN_MVT_ALL_TOC", movement(noon + 30, noon + 3600, noon + 3420))       # (an hour fast)
    (m,) = live.take_movements()
    assert (m.actual, m.planned) == (noon, noon - 180) and live.summer_fast
    assert live.now(at=noon + 60)[0].seen == noon
    live.take("TRAIN_MVT_ALL_TOC", movement(noon + 90, noon + 60, noon - 120))          # (put right: kept as sent)
    (m,) = live.take_movements()
    assert (m.actual, m.planned) == (noon + 60, noon - 120) and not live.summer_fast
    winter = utc(2026, 12, 8, 12)
    live = model.LiveState(_ref())
    live.take("TRAIN_MVT_ALL_TOC", movement(winter + 30, winter, winter - 180))
    assert live.take_movements()[0].actual == winter


def test_reinstatements_changes_of_origin_and_changes_of_location():
    """TRUST's reinstatement (0005), change of origin (0006) and change of location (0008): the train runs again,
    starts where it now starts, and calls where it now calls, on the map and in its journey."""
    import datetime as dt

    from rstools.livefeed import onmap, position, schedule
    from rstools.network import model as net_model
    ref = _ref()
    ref.tiplocs.update({"99003": "TESTJ", "99004": "TESTC"})
    live = model.LiveState(ref)
    plan = schedule.day_plans([_schedule("A1", "P")], dt.date(2026, 12, 7))[0]       # TESTA, TESTJ, TESTB

    def trust(kind, **body):
        live.take("TRAIN_MVT_ALL_TOC", json.dumps([{"header": {"msg_type": kind},
                                                     "body": {"train_id": "871A23MZ07", **body}}]).encode())
    trust("0001", train_uid="A1", creation_timestamp="1765100000000")
    trust("0002", canx_timestamp="1765100010000")
    assert live.now(at=1765100100)[0].cancelled
    trust("0006", loc_stanox="99003", coo_timestamp="1765100020000")                  # starts at the junction
    trust("0005", loc_stanox="99003", reinstatement_timestamp="1765100030000")        # and runs again
    trust("0008", loc_stanox="99004", original_loc_stanox="99002", event_timestamp="1765100040000")
    (tr,) = live.now(at=1765100100)
    assert not tr.cancelled and tr.origin == "TESTJ" and tr.tiploc == "TESTJ" and tr.swaps == (("TESTB", "TESTC"),)
    run = onmap.as_run(plan, tr)
    assert [c.tiploc for c in run.calls] == ["TESTJ", "TESTC"] and [c.tiploc for c in plan.calls][0] == "TESTA"
    assert onmap.as_run(plan, tr) is run                                               # (made once)
    assert onmap.as_run(plan, model.LiveTrain("1A23", 0.0)) is plan and onmap.as_run(None, tr) is None
    net = net_model.Network()
    net.places = {"TESTA": (0.0, 0.0), "TESTJ": (50.0, 0.0), "TESTB": (100.0, 0.0), "TESTC": (100.0, 40.0)}
    pos = position.Positioner(net.places.get, lambda a, b: None)
    got = onmap.placed(net, [tr], 8 * 3600 + 9 * 60, {"A1": plan}, pos)       # (its first call 08:05)
    assert len(got) == 1 and got[0].plan.calls[-1].tiploc == "TESTC" and got[0].y > 0   # (on its way to TESTC)


def test_the_line_and_platform_a_train_is_really_on():
    """SMART's line for a berth step and TRUST's platform put the train on the track it is really on; arriving, a
    timetabled train is put on the line it arrives by (the timetable's path), not the one it leaves by."""
    import datetime as dt
    import tempfile

    from rstools.livefeed import onmap, position, schedule
    smart = {("ZZ", "0101", "0103"): "SL"}
    ref = _ref()
    ref.lines.update(smart)
    live = model.LiveState(ref)
    live.take("TD_ALL_SIG_AREA", TD)
    trains = {t.headcode: t for t in live.now(at=1765100002)}
    assert (trains["1A23"].tiploc, trains["1A23"].platform, trains["1A23"].line) == ("TESTA", "2", "SL")
    live.take("TRAIN_MVT_ALL_TOC", TRUST.replace(b'"99001"', b'"99002"').replace(b'"2"', b'""'))
    t = {t.headcode: t for t in live.now(at=1765100100)}["1A23"]
    assert (t.tiploc, t.platform, t.line) == ("TESTB", "", "")                        # (not the last place's)
    calls = [{"location_type": "LO", "tiploc_code": "TESTA", "departure": "0800", "platform": "2", "line": "FL"},
             {"location_type": "LT", "tiploc_code": "TESTB", "arrival": "0812", "platform": "1", "path": "SL"}]
    plan = schedule.day_plans([_schedule("A1", "P", calls=calls)], dt.date(2026, 12, 7))[0]
    assert (plan.calls[0].line, plan.calls[1].path) == ("FL", "SL")
    tr = model.LiveTrain("1A23", 0.0, tiploc="TESTA", platform="4", line="SL")
    run = onmap.as_run(plan, tr)
    assert (run.calls[0].platform, run.calls[0].line) == ("4", "SL") and run.calls[1] is plan.calls[1]
    assert onmap.as_run(plan, model.LiveTrain("1A23", 0.0, tiploc="TESTA", platform="2")) is plan
    pos = position.Positioner({"TESTA": (0.0, 0.0), "TESTB": (100.0, 0.0)}.get, lambda *a: None,
                              track=lambda *key: None)
    pos.fix(plan, 8 * 3600 + 360)
    assert ("TESTB", "1", "SL", "TESTA", "") in pos.wanted_spots                      # (arriving by the slow line)
    assert ("TESTA", "2", "FL", "", "TESTB") in pos.wanted_spots
    with tempfile.TemporaryDirectory() as folder:
        schedule.save_day([plan], dt.date(2026, 12, 7), folder)
        (back,) = schedule.load_day(dt.date(2026, 12, 7), folder)
        assert back.calls[1].path == "SL"


def _trust_to(live, kind, train_id="871A23MZ07", **body):
    live.take("TRAIN_MVT_ALL_TOC", json.dumps([{"header": {"msg_type": kind},
                                                 "body": {"train_id": train_id, **body}}]).encode())


def test_a_train_cancelled_part_way_runs_as_far_as_it_goes():
    """TRUST's cancellation says how: at its origin (it does not run), en route (it runs as far as the place it is
    cancelled from) or out of plan (it ends where it is, off its route)."""
    import datetime as dt

    from rstools.livefeed import onmap, schedule
    ref = _ref()
    ref.tiplocs["99003"] = "TESTJ"
    live = model.LiveState(ref)
    plan = schedule.day_plans([_schedule("A1", "P")], dt.date(2026, 12, 7))[0]       # TESTA, TESTJ, TESTB
    _trust_to(live, "0001", train_uid="A1", creation_timestamp="1765100000000")
    _trust_to(live, "0002", canx_type="EN ROUTE", loc_stanox="99003", canx_timestamp="1765100010000")
    (tr,) = live.now(at=1765100100)
    assert not tr.cancelled and tr.cut_at == "TESTJ"
    assert [c.tiploc for c in onmap.as_run(plan, tr).calls] == ["TESTA", "TESTJ"]
    _trust_to(live, "0005", loc_stanox="99001", reinstatement_timestamp="1765100020000")   # (put back in full)
    (tr,) = live.now(at=1765100100)
    assert tr.cut_at == "" and onmap.as_run(plan, tr) is plan
    _trust_to(live, "0002", canx_type="AT ORIGIN", loc_stanox="99001", canx_timestamp="1765100030000")
    assert live.now(at=1765100100)[0].cancelled
    _trust_to(live, "0002", "871B11MZ07", canx_type="OUT OF PLAN", loc_stanox="99002",
              canx_timestamp="1765100040000")
    assert "1B11" in {t.headcode for t in live.now(at=1765100040 + model.ENDED_SHOWN)}
    assert "1B11" not in {t.headcode for t in live.now(at=1765100041 + model.ENDED_SHOWN)}


def test_corrected_reports_count_once_and_finished_trains_go():
    def movement(when, **more):
        body = {"loc_stanox": "99001", "actual_timestamp": str(when * 1000), "planned_timestamp": "1765099880000",
                "timetable_variation": "3", "variation_status": "LATE", "event_type": "DEPARTURE", **more}
        return body
    live = model.LiveState(_ref())
    _trust_to(live, "0003", **movement(1765100060))
    _trust_to(live, "0003", **movement(1765100030, correction_ind="true"))           # (it left at :30 after all)
    assert [m.actual for m in live.reports_of("871A23MZ07")] == [1765100030]
    assert [m.actual for m in live.take_movements()] == [1765100030]
    _trust_to(live, "0003", **movement(1765100600, loc_stanox="99002", event_type="ARRIVAL",
                                       planned_timestamp="1765100420000", train_terminated="true"))
    assert [t.headcode for t in live.now(at=1765100600 + model.ENDED_SHOWN)] == ["1A23"]
    assert live.now(at=1765100601 + model.ENDED_SHOWN) == []
    _trust_to(live, "0001", "871A23MZ08", train_uid="A9", creation_timestamp="1765101000000")   # (a new 1A23)
    (tr,) = live.now(at=1765101000)
    assert (tr.train_id, tr.uid, tr.ended) == ("871A23MZ08", "A9", 0.0)


def test_audit5_a_report_heard_late_never_moves_a_train_back():
    """LIV-1: TRUST can send a report long after its time. It moved the train back to that place, and its last-heard
    time with it, so a running train could be dropped from the map."""
    base = 1765100000
    ref = _ref()
    ref.tiplocs["99003"] = "TESTC"
    live = model.LiveState(ref)

    def report(stanox, at, late="0", **more):
        _trust_to(live, "0003", loc_stanox=stanox, actual_timestamp=str(at * 1000), timetable_variation=late,
                  variation_status="LATE", **{"event_type": "DEPARTURE", **more})
        (tr,) = live.now(at=base + 420)
        return tr.tiploc, tr.event, tr.late, tr.seen - base
    assert report("99001", base, "1") == ("TESTA", "departure", 1, 0)
    assert report("99003", base + 360, "3") == ("TESTC", "departure", 3, 360)
    assert report("99002", base + 180, "2") == ("TESTC", "departure", 3, 360)          # heard late: kept, not shown
    assert report("99003", base + 330, "2", event_type="ARRIVAL") == ("TESTC", "departure", 3, 360)
    assert [m.tiploc for m in live.reports_of("871A23MZ07")] == ["TESTA", "TESTC", "TESTB", "TESTC"]
    assert report("99003", base + 350, "2", correction_ind="true") == ("TESTC", "departure", 2, 360)   # put right
    assert report("99002", base + 100, "9", train_terminated="true")[:3] == ("TESTC", "departure", 2)
    assert live.now(at=base + 420)[0].ended == 0.0


def test_audit5_the_train_describers_newer_step_is_kept_and_a_report_far_ahead_counts_as_now():
    base = 1765100000
    live = model.LiveState(_ref())
    live.clock = lambda: base + 60.0
    live.take("TD_ALL_SIG_AREA", TD)                                  # 1A23 at TESTA, 2B45 at TESTB (base)

    def report(train_id, stanox, at):
        _trust_to(live, "0003", train_id, loc_stanox=stanox, actual_timestamp=str(at * 1000), timetable_variation="4",
                  variation_status="LATE", event_type="DEPARTURE")
        return {t.headcode: t for t in live.now(at=base + 60)}[train_id[2:6]]
    tr = report("991A23MZ07", "99001", base - 20)                     # what the step showed: now it has left
    assert (tr.tiploc, tr.event, tr.late, tr.at_place()) == ("TESTA", "departure", 4, base - 20)
    assert tr.seen >= base and tr.berth == "0103"
    tr = report("991A23MZ07", "99002", base + 3600)                   # an hour ahead: heard now, not in an hour
    assert (tr.tiploc, tr.seen) == ("TESTB", base + 60)
    tr = report("991A23MZ07", "99001", base + 90)                     # (so the next report still counts)
    assert tr.tiploc == "TESTA"


def test_train_describer_messages_a_day_out_and_the_test_area():
    """A TD message sent just before midnight can be dated a day out (the wiki's cross-midnight fault); area Z1 is a
    test train describer and is left out."""
    live = model.LiveState(_ref())
    live.clock = lambda: 1765100010.0
    live.take("TD_ALL_SIG_AREA", TD)                                                   # (at 1765100000)
    late = json.dumps([{"CA_MSG": {"time": str((1765100005 + 86400) * 1000), "area_id": "ZZ", "from": "0103",
                                   "to": "0105", "descr": "1A23"}},
                       {"CA_MSG": {"time": "1765100006000", "area_id": "Z1", "from": "0001", "to": "0002",
                                   "descr": "9Z99"}}])
    live.take("TD_ALL_SIG_AREA", late.encode())
    trains = {t.headcode: t for t in live.now(at=1765100010)}
    assert trains["1A23"].berth == "0105" and trains["1A23"].seen == 1765100005 and "9Z99" not in trains
    assert ("Z1", "0002") not in live.berths


def test_a_train_with_no_timetable_runs_on_to_where_trust_expects_it_next():
    from rstools.livefeed import onmap, position
    from rstools.network import model as net_model
    live = model.LiveState(_ref())
    _trust_to(live, "0003", loc_stanox="99001", actual_timestamp="1765100060000", event_type="DEPARTURE",
              next_report_stanox="99002", next_report_run_time="10")
    (tr,) = live.now(at=1765100100)
    assert (tr.next_tiploc, tr.next_secs) == ("TESTB", 600.0)
    net = net_model.Network()
    net.places = {"TESTA": (0.0, 0.0), "TESTB": (100.0, 0.0)}
    pos = position.Positioner(net.places.get, lambda *a: None)
    lt = __import__("time").localtime(1765100060)
    left = lt.tm_hour * 3600 + lt.tm_min * 60 + lt.tm_sec
    (spot,) = onmap.placed(net, [tr], left + 300, {}, pos)
    assert spot.x == pytest.approx(50.0, abs=1.0) and spot.plan is None               # (half way, 5 of 10 minutes)
    _trust_to(live, "0003", loc_stanox="99002", actual_timestamp="1765100700000", event_type="ARRIVAL",
              next_report_stanox="99001", next_report_run_time="10")
    assert live.now(at=1765100700)[0].next_tiploc == ""                               # (standing: not moving on)


def test_open_ended_speed_restrictions_and_the_feeds_weekly_break():
    import time as _time

    from rstools.livefeed import tsr
    body = json.dumps({"TSRBatchMsgV1": {"TSRBatchMsg": {"routeGroup": "Sussex", "tsr": [
        {"TSRID": "1", "FromLocation": "Test A", "ToLocation": "Test B", "PassengerSpeed": "20",
         "ValidFromDate": "1700000000000", "ValidToDate": "64060502400000"}]}}})            # (in the year 3999)
    (r,) = tsr.parse(body.encode())[1]
    assert r.valid_to is None and r.in_force() and any("further notice" in t for t, _k in tsr.card(r))
    sunday = _time.mktime((2026, 12, 13, 2, 5, 0, 0, 0, -1))
    assert "weekly break" in stomp.weekly_break(sunday)
    assert stomp.weekly_break(sunday + 3600) == "" and stomp.weekly_break(sunday - 86400) == ""


def test_a_change_of_identity_keeps_the_train_under_its_new_headcode():
    """TRUST's change of identity (0007): a freight train given a new headcode keeps its timetable, and reports
    under either train ID find it."""
    live = model.LiveState(_ref())
    _trust_to(live, "0001", "876V17MZ07", train_uid="F1", creation_timestamp="1765100000000")
    _trust_to(live, "0007", "876V17MZ07", revised_train_id="870V17MZ07", event_timestamp="1765100010000")
    (tr,) = live.now(at=1765100100)
    assert (tr.headcode, tr.uid, tr.train_id) == ("0V17", "F1", "876V17MZ07")
    _trust_to(live, "0003", "876V17MZ07", loc_stanox="99001", actual_timestamp="1765100060000",
              event_type="DEPARTURE", timetable_variation="2", variation_status="LATE")
    _trust_to(live, "0003", "870V17MZ07", loc_stanox="99002", actual_timestamp="1765100090000",
              event_type="ARRIVAL", timetable_variation="4", variation_status="LATE")
    (tr,) = live.now(at=1765100100)
    assert (tr.headcode, tr.tiploc, tr.late, tr.uid) == ("0V17", "TESTB", 4, "F1")
    assert [m.tiploc for m in live.reports_of("876V17MZ07")] == ["TESTA", "TESTB"]


def test_a_diverted_train_and_the_way_it_runs():
    """TRUST's off-route reports (not placed by its timetable, and said in its card), its line and direction, and
    SMART's up or down for a berth step."""
    import datetime as dt

    from rstools.livefeed import onmap, position, schedule
    from rstools.network import model as net_model
    ref = _ref()
    ref.ways[("ZZ", "0101", "0103")] = "down"
    live = model.LiveState(ref)
    live.take("TD_ALL_SIG_AREA", TD)
    assert {t.headcode: t for t in live.now(at=1765100002)}["1A23"].direction == "down"
    plan = schedule.day_plans([_schedule("A1", "P")], dt.date(2026, 12, 7))[0]
    _trust_to(live, "0001", train_uid="A1", creation_timestamp="1765100000000")
    _trust_to(live, "0003", loc_stanox="99002", actual_timestamp="1765100060000", event_type="DEPARTURE",
              offroute_ind="true", line_ind="S", direction_ind="UP")
    tr = {t.headcode: t for t in live.now(at=1765100100)}["1A23"]
    assert tr.off_route and tr.line == "S" and tr.direction == "up"
    net = net_model.Network()
    net.places = {"TESTA": (0.0, 0.0), "TESTJ": (50.0, 0.0), "TESTB": (100.0, 0.0)}
    pos = position.Positioner(net.places.get, lambda *a: None)
    (spot,) = onmap.placed(net, [tr], 8 * 3600 + 165, {"A1": plan}, pos)             # (not half way to TESTJ)
    assert (spot.x, spot.y) == (100.0, 0.0)
    rows = [t for t, _k in onmap.card(spot, net)]
    assert "Off its timetabled route (diverted)" in rows and "Running in the up direction" in rows
    _trust_to(live, "0003", loc_stanox="99001", actual_timestamp="1765100160000", event_type="DEPARTURE",
              offroute_ind="false")
    assert not {t.headcode: t for t in live.now(at=1765100200)}["1A23"].off_route


# ------------------------------------------------------------------------------------------- audit fixes (4.35)
def _ca(when: float, a: str, b: str, head: str = "1A23", area: str = "ZZ") -> bytes:
    return json.dumps([{"CA_MSG": {"time": str(int(when * 1000)), "area_id": area, "from": a, "to": b,
                                   "descr": head}}]).encode()


def _one(live, head: str):
    (t,) = [t for t in live.trains.values() if t.headcode == head]
    return t


def test_a_td_time_a_day_out_is_judged_against_this_pcs_clock():
    """A TD message's wrong day is judged against this PC's clock, not the latest time heard: after a gap of more
    than a day, or one message dated a day ahead, the times after it are still right."""
    now = [1765100000.0]
    live = model.LiveState(_ref())
    live.clock = lambda: now[0]
    live.recording = []
    live.take("TD_ALL_SIG_AREA", _ca(now[0] + 86400 + 5, "0101", "0103"))      # dated a day ahead: a day off
    assert _one(live, "1A23").seen == now[0] + 5
    live.take("TD_ALL_SIG_AREA", _ca(now[0] + 10, "0103", "0105"))             # (the next is right as it is)
    assert _one(live, "1A23").seen == now[0] + 10
    now[0] += 2 * 86400                                                        # two days without the feed
    live.take("TD_ALL_SIG_AREA", _ca(now[0], "0105", "0107"))
    assert _one(live, "1A23").seen == now[0]
    live.take("TD_ALL_SIG_AREA", _ca(now[0] - 86400 + 30, "0107", "0109"))     # dated a day early: a day on
    assert _one(live, "1A23").seen == now[0] + 30
    live.take("TD_ALL_SIG_AREA", _ca(now[0] - 5 * 86400, "0109", "0111"))      # (old, not near now: as it is)
    assert _one(live, "1A23").seen == now[0] - 5 * 86400
    first = live.take_recording()[0].split("\t")                               # (recorded at the corrected time)
    assert int(first[0]) == int((1765100000 + 5) * 1000)


def test_a_signalling_time_a_day_out_is_put_right_and_never_runs_ahead_of_the_clock():
    """S-class times are put right as the berth steps' are, and the signalling's own clock never runs more than a
    few minutes past this PC's, so one message dated in the future cannot empty the steps it learns from."""
    from rstools.livefeed import sclass
    now = 1765100000.0
    live = model.LiveState(_ref())
    live.clock = lambda: now
    live.signalling = sclass.Signalling()
    live.signalling.clock = lambda: now
    live.take("TD_ALL_SIG_AREA", _ca(now, "0101", "0103"))
    sf = {"time": str(int((now + 86400 + 2) * 1000)), "area_id": "ZZ", "address": "00", "data": "00"}
    live.take("TD_ALL_SIG_AREA", json.dumps([{"SF_MSG": sf}]).encode())
    sf = dict(sf, data="01")
    live.take("TD_ALL_SIG_AREA", json.dumps([{"SF_MSG": sf}]).encode())
    assert live.signalling.changed[("ZZ", 0, 0)] == now + 2                    # (a day off, as the berth steps)
    live.signalling.take("SF", {"area_id": "ZZ", "address": "00", "data": "00"}, now + 10 * 86400)
    assert live.signalling.latest <= now + sclass.AHEAD_MOST
    assert len(live.signalling.steps["ZZ"]) == 1                               # (the step is still there)


def test_an_account_refused_in_artemis_words_is_not_tried_again():
    feed = FakeFeed(passcode="right", refusal="AMQ229031: Unable to validate user from /127.0.0.1. Username: x")
    states: list = []
    c = stomp.Client("me@example.com", "wrong", ["TD_ALL_SIG_AREA"], lambda t, b: None, states.append,
                     host="127.0.0.1", port=feed.port)
    try:
        c.start()
        assert _wait(lambda: not c._thread.is_alive())
        assert len(feed.connects) == 1 and states[0].startswith("Account refused")
    finally:
        c.stop()
        feed.close()


def test_a_drop_after_a_good_connection_is_tried_again_soon(monkeypatch):
    """The wait before connecting again starts short once a connection has lasted (SETTLED), however many failed
    before."""
    monkeypatch.setattr(stomp, "WAITS", (0.05, 30))
    monkeypatch.setattr(stomp, "SETTLED", 0.3)
    feed = FakeFeed(busy=1)                                                    # (the first is refused)
    c = stomp.Client("me@example.com", "right", ["TD_ALL_SIG_AREA"], lambda t, b: None, host="127.0.0.1",
                     port=feed.port)
    try:
        c.start()
        assert _wait(lambda: c.connected and len(feed.conns) == 2)
        time.sleep(0.4)                                                        # (it has lasted)
        feed.conns[1].close()
        assert _wait(lambda: len(feed.connects) >= 3, 3.0)                     # (not after 30 seconds)
    finally:
        c.stop()
        feed.close()


def test_a_reference_file_that_unpacks_too_large_is_refused(tmp_path, monkeypatch):
    import gzip

    from rstools import limits
    path = tmp_path / "SMART.json.gz"
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump({"BERTHDATA": [{"TD": "ZZ", "FROMBERTH": "0101", "TOBERTH": "0103", "STANOX": "9" * 5}] * 5000}, fh)
    monkeypatch.setattr(limits, "_cache", {**limits.DEFAULTS, "LIVE_REFERENCE_UNPACKED_MAX_BYTES": 10_000})
    with pytest.raises(limits.TooLargeError):
        model.Reference.read(str(path), None)
    monkeypatch.setattr(limits, "_cache", dict(limits.DEFAULTS))
    assert model.Reference.read(str(path), None).steps[("ZZ", "0101", "0103")] == ("99999", "")


def test_timetable_times_roll_past_midnight_only_when_hours_earlier():
    """A time a little earlier than the one before (a damaged or odd timetable) stays on the same day; only one
    more than six hours earlier is after midnight (rstools.clock.unroll). VSTP's times to the second are read."""
    from rstools import clock
    from rstools.livefeed import schedule
    assert clock.feed_secs("091530") == 9 * 3600 + 15 * 60 + 30 and clock.feed_secs("0915H") == 9 * 3600 + 930
    assert clock.feed_secs("") is None and clock.feed_secs(None) is None and clock.feed_secs("ab12") is None
    s = _schedule("F6", "P", calls=[{"tiploc_code": "TESTA", "departure": "1000"},
                                    {"tiploc_code": "TESTJ", "pass": "0959H"},
                                    {"tiploc_code": "TESTB", "arrival": "1010"}])["JsonScheduleV1"]
    plan = schedule._plan_of(s)
    assert plan is not None and [c.at for c in plan.calls] == [36000, 35970, 36600]


def test_an_account_that_cannot_be_saved_says_so(tmp_path, monkeypatch):
    from rstools import fsutil, limits
    from rstools.livefeed import account
    where = str(tmp_path / "livefeed.json")
    monkeypatch.setattr(fsutil, "write_json", lambda path, data: False)
    with pytest.raises(OSError):
        account.save("me@example.com", None, 30, where=where)
    with pytest.raises(OSError):
        account.set_files("a", "b", where=where)
    monkeypatch.setattr(limits, "_cache", {**limits.DEFAULTS, "SETTINGS_CSV_MAX_BYTES": 50})
    with open(where, "w", encoding="utf-8") as fh:
        json.dump({"email": "me@example.com", "keep_days": 5, "pad": "x" * 100}, fh)
    assert account.keep_days(where) == account.KEEP_DAYS                    # (too large: not read)


def test_kept_times_are_read_a_line_at_a_time_with_only_those_wanted(tmp_path):
    folder = str(tmp_path / "kept")
    day = 1765100000
    a = model.Movement("871A23MZ07", "1A23", "TESTA", "1", "departure", day, day - 60, 1)
    b = model.Movement("872B45MZ07", "2B45", "TESTB", "2", "departure", day + 60, day, 9)
    old = model.Movement("873C67MZ07", "3C67", "TESTA", "1", "departure", day - 5 * 86400, day - 5 * 86400, 2)
    model.keep([old], folder, days=90, today=day - 5 * 86400)
    model.keep([a, b], folder, days=90, today=day)
    assert [m.headcode for m in model.kept(folder)] == ["3C67", "1A23", "2B45"]
    assert [m.headcode for m in model.kept(folder, since=day - 86400)] == ["1A23", "2B45"]
    assert [m.headcode for m in model.kept(folder, wanted=lambda m: m.tiploc == "TESTA")] == ["3C67", "1A23"]
    fixed = model.Movement("871A23MZ07", "1A23", "TESTB", "1", "departure", day + 30, day - 60, 2)  # (a correction
    model.keep([fixed], folder, days=90, today=day)                           # ... now at another place)
    assert [m.headcode for m in model.kept(folder, wanted=lambda m: m.tiploc == "TESTA")] == ["3C67"]
    assert [m.headcode for m in model.kept(folder, stop=lambda: True)] == []


def test_trains_running_past_midnight_carry_over_to_the_new_day(tmp_path):
    """After midnight (the map's clock starts again from 0) the day before's trains still running are matched and
    placed, moved a day back; the new day's timetable of the same UID waits until the one carried over ends."""
    import datetime as dt

    from rstools.livefeed import onmap, schedule
    from rstools.livefeed.model import LiveTrain
    from rstools.livefeed.schedule import Call, Plan
    late = Plan("N1", "1N23", "SN", calls=[Call("TESTA", None, 23 * 3600 + 50 * 60, None),
                                          Call("TESTB", 86400 + 20 * 60, None, None)])
    done = Plan("D1", "1D00", "SN", calls=[Call("TESTA", None, 20 * 3600, None), Call("TESTB", 21 * 3600, None, None)])
    t = 5 * 60                                                                # 00:05 on the new day
    carried = onmap.carried_over({"N1": late, "D1": done}, t)
    assert list(carried) == ["N1"] and carried["N1"].start == -600 and carried["N1"].end == 20 * 60
    index = onmap.by_headcode(carried)
    assert onmap.match_plan(LiveTrain("1N23", 0.0), index, t) is carried["N1"]
    tonight = Plan("N1", "1N23", "SN", calls=[Call("TESTA", None, 23 * 3600 + 50 * 60, None),
                                             Call("TESTB", 86400 + 20 * 60, None, None)])
    fresh = Plan("M1", "1M00", "SN", calls=[Call("TESTA", None, 3600, None), Call("TESTB", 7200, None, None)])
    first = dict(carried)
    plans, waiting = onmap.add_plans(first, carried, {}, {"N1": tonight, "M1": fresh})
    assert first == carried and plans["N1"] is carried["N1"] and plans["M1"] is fresh and waiting == {"N1": tonight}
    same = onmap.let_go(plans, {"N1"}, waiting, t)
    assert same[0] is plans                                                   # (still running: nothing changes)
    plans, still, waiting = onmap.let_go(plans, {"N1"}, waiting, 20 * 60 + onmap.MATCH_AFTER + 1)
    assert plans["N1"] is tonight and still == set() and waiting == {}
    folder = str(tmp_path / "tt")                                             # the day before's file is kept
    day = dt.date(2026, 12, 8)
    schedule.save_day([late], day - dt.timedelta(days=2), folder)
    schedule.save_day([late], day - dt.timedelta(days=1), folder)
    schedule.save_day([fresh], day, folder)
    assert schedule.load_day(day - dt.timedelta(days=1), folder) is not None
    assert schedule.load_day(day - dt.timedelta(days=2), folder) is None


# ------------------------------------------------------------------------------------------- trains by region (4.35)
def _two_regions(monkeypatch):
    """Area AA in region 87 (TESTA), BB next to it in region 88 (TESTB, 10 km away), FF far off in region 12."""
    ref = model.Reference()
    ref.steps.update({("AA", "0001", "0002"): ("87001", "1"), ("BB", "0001", "0002"): ("88001", "1"),
                      ("FF", "0001", "0002"): ("12001", "1")})
    ref.regions.update({"AA": "87", "BB": "88", "FF": "12"})
    ref.spread.update({"AA": ("87001",), "BB": ("88001",), "FF": ("12001",)})
    ref.tiplocs.update({"87001": "TESTA", "88001": "TESTB", "12001": "TESTF"})
    ref.use_places = False
    monkeypatch.setattr(model, "_PLACES", {"TESTA": (500000.0, 100000.0), "TESTB": (510000.0, 100000.0),
                                           "TESTF": (300000.0, 800000.0)})
    return model.LiveState(ref)


def test_two_trains_with_one_headcode_far_apart_stay_apart(monkeypatch):
    """Headcodes repeat across Great Britain: 2C12 in the south and 2C12 in Scotland are two trains, each with its
    own place, and TRUST's reports go to the right one by train ID (its first two digits: where it started)."""
    live = _two_regions(monkeypatch)
    live.take("TD_ALL_SIG_AREA", _ca(1765100000, "0001", "0002", "2C12", "AA"))
    live.take("TD_ALL_SIG_AREA", _ca(1765100001, "0001", "0002", "2C12", "FF"))
    both = sorted(live.now(at=1765100002), key=lambda t: t.tiploc)
    assert [t.tiploc for t in both] == ["TESTA", "TESTF"] and len({t.key for t in both}) == 2
    _trust_to(live, "0003", train_id="122C12MZ07", loc_stanox="12001", actual_timestamp="1765100010000",
              planned_timestamp="1765099890000", event_type="DEPARTURE",
              timetable_variation="2", variation_status="LATE")
    _trust_to(live, "0003", train_id="872C12MX07", loc_stanox="87001", actual_timestamp="1765100011000",
              planned_timestamp="1765100011000", event_type="DEPARTURE",
              timetable_variation="0", variation_status="ON TIME")
    got = {t.tiploc: t for t in live.now(at=1765100020)}
    assert set(got) == {"TESTA", "TESTF"}
    assert (got["TESTF"].train_id, got["TESTF"].late) == ("122C12MZ07", 2)
    assert (got["TESTA"].train_id, got["TESTA"].late) == ("872C12MX07", 0)
    _trust_to(live, "0002", train_id="122C12MZ07", canx_type="ON CALL", canx_timestamp="1765100030000")
    got = {t.tiploc: t for t in live.now(at=1765100040)}
    assert got["TESTF"].cancelled and not got["TESTA"].cancelled          # (one cancelled, not the other)


def test_a_train_crossing_into_the_next_region_stays_one_train(monkeypatch):
    """A train stepping from one area into the next region's (10 km on) is the same train, its TRUST link kept."""
    live = _two_regions(monkeypatch)
    live.take("TD_ALL_SIG_AREA", _ca(1765100000, "0001", "0002", "2C12", "AA"))
    _trust_to(live, "0003", train_id="872C12MX07", loc_stanox="87001", actual_timestamp="1765100005000",
              planned_timestamp="1765099945000", event_type="DEPARTURE",
              timetable_variation="1", variation_status="LATE")
    live.take("TD_ALL_SIG_AREA", _ca(1765100300, "0001", "0002", "2C12", "BB"))
    (t,) = live.now(at=1765100301)
    assert (t.tiploc, t.region, t.train_id, t.late) == ("TESTB", "88", "872C12MX07", 1)
    _trust_to(live, "0003", train_id="872C12MX07", loc_stanox="88001", actual_timestamp="1765100310000",
              planned_timestamp="1765100190000", event_type="ARRIVAL",
              timetable_variation="2", variation_status="LATE")
    (t,) = live.now(at=1765100320)
    assert t.late == 2 and len(live.trains) == 1


def test_a_train_long_gone_from_the_next_region_is_not_taken_for_a_new_one(monkeypatch):
    """The same headcode in the next region an hour later is another train."""
    live = _two_regions(monkeypatch)
    live.take("TD_ALL_SIG_AREA", _ca(1765100000, "0001", "0002", "2C12", "AA"))
    live.take("TD_ALL_SIG_AREA", _ca(1765103600, "0001", "0002", "2C12", "BB"))
    assert len(live.trains) == 2


def _booked(*calls):
    """A booked journey of 4E11 (as rstools.livefeed.schedule.Plan): (TIPLOC, seconds since 1970) for each call."""
    from types import SimpleNamespace
    return SimpleNamespace(headcode="4E11", calls=[SimpleNamespace(tiploc=tip, at=model._of_day(when))
                                                   for tip, when in calls])


def test_a_train_out_of_the_describers_reach_is_joined_by_its_booked_journey(monkeypatch):
    """A freight train silent for 40 minutes (no train describer on the way) and heard of next far on is the same
    train where one booked journey of its headcode passes both places at about those times; not where the
    journey's times are far off, or with no journey."""
    for journeys, trains in (([_booked(("TESTA", 1765100000), ("TESTF", 1765102400))], 1),
                             ([_booked(("TESTA", 1765100000 - 7200), ("TESTF", 1765102400 - 7200))], 2), ([], 2)):
        live = _two_regions(monkeypatch)
        live.journeys = model.Journeys(journeys)
        live.take("TD_ALL_SIG_AREA", _ca(1765100000, "0001", "0002", "4E11", "AA"))
        live.take("TD_ALL_SIG_AREA", _ca(1765102400, "0001", "0002", "4E11", "FF"))
        assert len(live.trains) == trains, journeys


def test_a_train_first_heard_where_no_place_is_known_is_joined_once_it_reaches_one(monkeypatch):
    """Heard of again first in a berth with no place, a train becomes a new one; once it reaches a timing point
    its booked journey shows it is the earlier train, which takes its place (the earlier key kept)."""
    live = _two_regions(monkeypatch)
    live.journeys = model.Journeys([_booked(("TESTA", 1765100000), ("TESTF", 1765102400))])
    live.take("TD_ALL_SIG_AREA", _ca(1765100000, "0001", "0002", "4E11", "AA"))
    first = _one(live, "4E11").key
    live.take("TD_ALL_SIG_AREA", _ca(1765102300, "0005", "0006", "4E11", "FF"))   # (no place for these berths)
    assert len(live.trains) == 2
    live.take("TD_ALL_SIG_AREA", _ca(1765102400, "0001", "0002", "4E11", "FF"))
    (t,) = live.now(at=1765102401)
    assert (t.key, t.tiploc, t.region, t.area, t.berth) == (first, "TESTF", "12", "FF", "0002")


def test_times_kept_before_live_was_on_are_recalled(monkeypatch):
    """Live switched on mid-journey: the reports kept earlier today give a train in the describers its times and
    lateness at once (by headcode, in its own region, within the hour); another region's, or an old one, does not."""
    live = _two_regions(monkeypatch)
    kept = [model.Movement("872C12MX07", "2C12", "TESTA", "87001", "departure", 1765099000, 1765098880, 2, "1"),
            model.Movement("872C12MX07", "2C12", "TESTA", "87001", "arrival", 1765098900, 1765098820, 1, "1"),
            model.Movement("122C12MZ07", "2C12", "TESTF", "12001", "departure", 1765099500, 1765099500, 9, ""),
            model.Movement("872D34MX07", "2D34", "TESTA", "87001", "departure", 1765090000, 1765090000, 5, "")]
    live.recall(kept)
    live.take("TD_ALL_SIG_AREA", _ca(1765100000, "0001", "0002", "2C12", "AA"))
    live.take("TD_ALL_SIG_AREA", _ca(1765100000, "0001", "0002", "2D34", "AA"))
    got = {t.headcode: t for t in live.now(at=1765100002)}
    assert (got["2C12"].train_id, got["2C12"].late) == ("872C12MX07", 2)
    assert [m.event for m in live.reports_of("872C12MX07")] == ["arrival", "departure"]
    assert got["2D34"].train_id == "" and got["2D34"].late is None          # (kept nearly three hours before)
    _trust_to(live, "0003", train_id="872C12MX07", loc_stanox="87001", actual_timestamp="1765100010000",
              planned_timestamp="1765099890000", event_type="ARRIVAL",
              timetable_variation="2", variation_status="LATE")
    (t,) = [t for t in live.now(at=1765100020) if t.headcode == "2C12"]
    assert t.key == got["2C12"].key and len(live.reports_of("872C12MX07")) == 3
    assert live.movements and all(m.actual >= 1765100000 for m in live.movements)    # (the recalled not kept again)


def test_a_live_trains_next_stop_and_when_it_is_expected():
    from rstools.livefeed import onmap, schedule
    calls = [schedule.Call("TESTA", None, 8 * 3600, None, "1"), schedule.Call("TESTJ", None, None, 8 * 3600 + 300),
             schedule.Call("TESTB", 8 * 3600 + 600, 8 * 3600 + 660, None, "2"),
             schedule.Call("TESTC", 8 * 3600 + 1200, None, None, "1")]
    plan = schedule.Plan("A1", "1A23", "SN", calls=calls)
    hhmm = lambda s: f"{s // 3600:02d}:{s % 3600 // 60:02d}"
    tr = model.LiveTrain("1A23", 0.0, tiploc="TESTA", event="departure", late=3)
    assert onmap.next_stop(plan, tr) == ("TESTB", 8 * 3600 + 600, 8 * 3600 + 780)
    assert onmap.next_text(plan, tr, str.lower, hhmm) == "Next stop testb at 08:10, expected 08:13"
    tr = model.LiveTrain("1A23", 0.0, tiploc="TESTB", event="arrival", late=0)     # (standing there: the next)
    assert onmap.next_text(plan, tr, str, hhmm) == "Next stop TESTC at 08:20"
    tr = model.LiveTrain("1A23", 0.0, late=0)                                      # (not placed on its way)
    assert onmap.next_stop(plan, tr)[0] == "TESTA"
    tr = model.LiveTrain("1A23", 0.0, tiploc="TESTJ", event="pass", late=None)
    assert onmap.next_stop(plan, tr) == ("TESTB", 8 * 3600 + 600, None)
    tr = model.LiveTrain("1A23", 0.0, tiploc="TESTC", event="arrival", late=1)
    assert onmap.next_stop(plan, tr) is None                                       # (its journey's end)


# ------------------------------------------------------------------------------------------- audit 4
def _local_web(monkeypatch, handler):
    """A web server on this PC answering with `handler` (a BaseHTTPRequestHandler's do_GET); its address and a
    function that closes it. urllib is let through to this PC only."""
    import http.client
    import http.server
    import urllib.request

    def local_only(self):
        assert self.host == "127.0.0.1"
        self.sock = socket.create_connection((self.host, self.port), self.timeout)
    monkeypatch.setattr(http.client.HTTPConnection, "connect", local_only)
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda req, timeout=None: urllib.request.build_opener().open(req, timeout=timeout))

    class Handler(http.server.BaseHTTPRequestHandler):
        do_GET = handler

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()

    def close():
        srv.shutdown()
        srv.server_close()
        t.join(2)
    return f"http://127.0.0.1:{srv.server_address[1]}/ntrod", close


def test_a_download_cut_short_never_takes_the_files_name(tmp_path, monkeypatch):
    """A connection that closes early gives no error in http.client: a SMART file cut short must not be kept (for a
    week) as if whole. The stated length is checked, and a gzipped file must unpack to its end."""
    import gzip

    from rstools.livefeed import download
    whole = gzip.compress(json.dumps({"TIPLOCDATA": [{"n": i} for i in range(20000)]}).encode())
    how = {}

    def answer(self):
        mode = how["mode"]
        self.send_response(200)
        if mode != "unstated":
            self.send_header("Content-Length", str(len(whole)))
        self.end_headers()
        self.wfile.write(whole if mode == "whole" else whole[:len(whole) // 2])
    url, close = _local_web(monkeypatch, answer)
    try:
        for mode in ("short", "unstated"):                 # (unstated: no length, so the gzip's own end tells)
            how["mode"] = mode
            with pytest.raises(OSError, match="cut short"):
                download.fetch("me@example.com", "pw", url, "smart.json.gz", str(tmp_path),
                               "LIVE_REFERENCE_MAX_BYTES")
            assert os.listdir(tmp_path) == [], mode       # (nothing kept, not even the temporary file)
        how["mode"] = "whole"
        path = download.fetch("me@example.com", "pw", url, "smart.json.gz", str(tmp_path), "LIVE_REFERENCE_MAX_BYTES")
        with open(path, "rb") as fh:
            assert fh.read() == whole
    finally:
        close()


def test_a_kept_reference_file_that_cannot_be_read_to_its_end_is_fetched_again(tmp_path, monkeypatch):
    import gzip

    from rstools.livefeed import download
    asked = []
    monkeypatch.setattr(download, "fetch", lambda e, p, url, name, folder, limit, stop=None: asked.append(url) or
                        os.path.join(folder, name))
    whole = gzip.compress(json.dumps({"TIPLOCDATA": [{"n": i} for i in range(5000)]}).encode())
    kept = tmp_path / "smart.json.gz"
    kept.write_bytes(whole[:len(whole) // 2])                          # (cut short by an older version)
    download.reference("me@example.com", "pw", "SMART", str(tmp_path))
    assert len(asked) == 1                                             # (not reused for a week)
    kept.write_bytes(whole)
    download.reference("me@example.com", "pw", "SMART", str(tmp_path))
    assert len(asked) == 1                                             # (a whole one is kept)


class _CutOff:
    """A web answer whose body is cut off part way (http.client's IncompleteRead, which is not an OSError)."""
    headers: dict = {}

    def read(self, n=-1):
        import http.client
        raise http.client.IncompleteRead(b"{")

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_an_answer_cut_off_part_way_is_said_as_an_oserror(tmp_path, monkeypatch):
    import urllib.request

    from rstools.livefeed import download, tsr
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=None: _CutOff())
    with pytest.raises(OSError, match="cut short"):
        download.fetch("me@example.com", "pw", "https://example.invalid/f", "f.gz", str(tmp_path),
                       "LIVE_REFERENCE_MAX_BYTES")
    assert os.listdir(tmp_path) == []
    with pytest.raises(OSError, match="weekly speed restrictions could not be fetched"):
        tsr.fetch_weekly(tsr.Restrictions(), "https://example.invalid/tsr.json")


def test_an_error_just_after_connecting_is_waited_out_longer_each_time(monkeypatch):
    """A feed that accepts the login and then sends ERROR at once (a topic the account lacks, a session clash) was
    asked again every 2 seconds for as long as Live was on: the wait now grows, as for any failure."""
    monkeypatch.setattr(stomp, "WAITS", (0.05, 30))
    feed = FakeFeed(then_error="AMQ229213: no permission='CONSUME' on address RTPPM_ALL")
    states: list = []
    c = stomp.Client("me@example.com", "right", ["TD_ALL_SIG_AREA"], lambda t, b: None, states.append,
                     host="127.0.0.1", port=feed.port)
    try:
        c.start()
        assert _wait(lambda: len(feed.connects) == 2)
        time.sleep(0.5)
        assert len(feed.connects) == 2 and c._thread.is_alive()           # (now waiting 30 seconds, still on)
        assert states.count("Connected") == 2
    finally:
        c.stop()
        feed.close()


def test_the_account_test_does_not_say_it_will_try_again():
    feed = FakeFeed(busy=1)
    states: list = []
    c = stomp.Client("me@example.com", "right", [], lambda t, b: None, states.append, host="127.0.0.1",
                     port=feed.port, once=True)
    try:
        c.start()
        assert _wait(lambda: not c._thread.is_alive())
        assert len(feed.connects) == 1 and states and "trying again" not in states[0]
    finally:
        c.stop()
        feed.close()


def test_trains_long_gone_are_let_go_every_minute_while_nothing_reads_them():
    """The window reads the trains only while a view shows them; the reports are taken every minute whatever it
    shows, so what is long gone is let go there too."""
    live = model.LiveState(_ref())
    later = 1765100000 + model.FORGET_AFTER + 600

    def step(at, descr, to):
        return json.dumps([{"CA_MSG": {"time": str(at * 1000), "area_id": "ZZ", "msg_type": "CA", "from": "0101",
                                       "to": to, "descr": descr}}]).encode()
    live.take("TD_ALL_SIG_AREA", step(1765100000, "1A23", "0103"))
    live.take("TD_ALL_SIG_AREA", step(later, "2B45", "0200"))
    assert {t.headcode for t in live.trains.values()} == {"1A23", "2B45"}
    live.take_movements()
    assert {t.headcode for t in live.trains.values()} == {"2B45"}


def test_a_malformed_train_movement_does_not_drop_the_rest_of_its_batch():
    from rstools.livefeed import rtppm
    good = json.loads(TRUST)[0]
    live = model.LiveState(_ref())
    live.take("TRAIN_MVT_ALL_TOC", json.dumps([{"header": "x", "body": {}},
                                               {"header": {"msg_type": "0003"}, "body": [1]}, good]).encode())
    assert [t.headcode for t in live.now(at=1765100100)] == ["1A23"]
    snap = rtppm.parse(RTPPM.replace('"text": "90"', '"text": "inf"').encode())
    assert snap is not None and snap.national is not None and snap.national.ppm is None


def test_a_damaged_minute_in_a_recording_does_not_hide_the_rest_of_the_day(tmp_path):
    """Live adds a gzip member a minute to the day's recording: one cut short by a crash, with later minutes added
    after it, is passed over and the rest of the day still read."""
    import gzip

    from rstools.livefeed import recording

    def minute(first):
        rows = [f"{1765100000000 + (first + i) * 1000}\tZZ\tCA\t0101\t0103\t1A{i % 100:02d}" for i in range(100)]
        return gzip.compress(("\n".join(rows) + "\n").encode()), {1765100000000 + (first + i) * 1000
                                                                   for i in range(100)}
    (a, at_a), (b, at_b), (c, at_c), (d, at_d) = minute(0), minute(100), minute(200), minute(300)
    path = tmp_path / "td-2025-12-07.txt.gz"
    path.write_bytes(a + b[:len(b) // 2] + c + d)
    got = list(recording.read([str(path)]))
    times = [m[0] for m in got]
    assert at_a | at_c | at_d <= set(times) <= at_a | at_b | at_c | at_d     # (only whole lines, each once)
    assert len(times) == len(set(times)) and all(m[1:5] == ("ZZ", "CA", "0101", "0103") for m in got)
    path.write_bytes(a + c)                                                     # (an undamaged day, as before)
    assert [m[0] for m in recording.read([str(path)])] == sorted(at_a | at_c)


def test_audit5_reports_of_trains_long_gone_are_let_go_in_a_day_of_many():
    """LIV-6: they were let go only once there were twice as many as trains held, so a day's stayed: 500 MB."""
    live = model.LiveState(_ref())
    start = 1765100000
    live.clock = lambda: start + 3 * 3600
    for n in range(40):
        _trust_to(live, "0003", train_id=f"871A{n:02d}MZ07", loc_stanox="87001", event_type="DEPARTURE",
                  actual_timestamp=str((start + n) * 1000), planned_timestamp=str((start + n) * 1000),
                  timetable_variation="0", variation_status="ON TIME")
    _trust_to(live, "0003", train_id="872B45MZ07", loc_stanox="87001", event_type="DEPARTURE",
              actual_timestamp=str((start + 3 * 3600) * 1000), planned_timestamp=str((start + 3 * 3600) * 1000),
              timetable_variation="0", variation_status="ON TIME")
    assert len(live.take_movements()) == 41
    assert list(live.actuals) == ["872B45MZ07"]


def test_audit5_what_cannot_be_kept_is_given_back():
    """LIV-12: a minute's reports were lost when the day's file could not be written."""
    live = model.LiveState(_ref())
    live.recording = ["b"]
    live.movements = [_movement(2, 1765100060)]
    live.give_back([_movement(1, 1765100000)], [], ["a"])
    assert [m.actual for m in live.take_movements()] == [1765100000, 1765100060] and live.take_recording() == ["a", "b"]


def test_audit5_any_fault_in_the_feeds_thread_is_tried_again(monkeypatch):
    """LIV-9: one that was not a connection error ended the thread, with Live still saying Connected."""
    from rstools import errorlog
    said, noted, tries = [], [], []
    monkeypatch.setattr(errorlog, "note_once", lambda words, exc: noted.append(words))
    monkeypatch.setattr(stomp, "WAITS", (0,))
    client = stomp.Client("a", "b", [], lambda t, b: None, said.append)

    def session():
        tries.append(1)
        if len(tries) == 2:
            client._stop.set()
        raise RuntimeError("odd")
    monkeypatch.setattr(client, "_session", session)
    client._run()
    assert len(tries) == 2 and said == ["Connection lost; trying again" + stomp.weekly_break()] and len(noted) == 2


def test_audit5_stopping_while_connecting_waits_for_nothing(monkeypatch):
    """LIV-13: switching Live off while it was connecting held the window for two seconds."""
    client = stomp.Client("a", "b", [], lambda t, b: None)
    gone = threading.Event()
    monkeypatch.setattr(client, "_open", lambda: gone.wait(20) and None)
    joined = []
    client.start()
    monkeypatch.setattr(client._thread, "join", lambda wait=None: joined.append(wait))
    client.stop(wait=2.0)
    gone.set()
    assert joined == []


def _bad_block(path, body: bytes):
    """A gzip file whose compressed data is damaged: Python raises a bare zlib.error for it."""
    import gzip
    raw = bytearray(gzip.compress(body, mtime=0))
    raw[10] = 0xFF                                          # (a block type there is none of)
    path.write_bytes(bytes(raw))
    return str(path)


def test_audit5_damaged_gzip_files_are_said_in_words(tmp_path):
    """LIV-10: a bare zlib.error; for the day's timetable that meant none all day."""
    from rstools.livefeed import reasons, servicecodes
    from rstools.network import bplan
    day = dt.date(2026, 12, 21)
    _bad_block(tmp_path / "timetable-2026-12-21.json.gz", b'{"day":"x","trains":[]}' * 50)
    assert schedule.load_day(day, str(tmp_path)) is None
    bad = _bad_block(tmp_path / "x.gz", b"{}" * 100)
    with pytest.raises(OSError, match="damaged"):
        list(schedule.lines_of(bad))
    with pytest.raises(OSError, match="damaged"):
        model.reference_rows(bad, "BERTHDATA")
    with pytest.raises(OSError):
        servicecodes.read(bad)
    with pytest.raises(OSError, match="damaged"), bplan.open_geography(bad) as fh:
        fh.read()
    assert reasons.names(bad) == {}


def test_audit5_a_timetable_fetched_before_it_is_published_is_early(tmp_path):
    """LIV-3: the file fetched just after midnight is the day before's, and it was kept all day."""
    day = dt.date(2026, 12, 21)
    path = schedule.save_day([], day, str(tmp_path))
    for hour, early in ((0, True), (6, True), (7, False)):
        at = dt.datetime(2026, 12, 21, hour, 5).timestamp()
        os.utime(path, (at, at))
        assert schedule.early(day, str(tmp_path)) is early
    assert schedule.early(day + dt.timedelta(1), str(tmp_path)) is False           # (none kept)


def test_audit5_a_restriction_with_a_bad_date_is_left_out(tmp_path):
    """LIV-15: a date that was text stopped the whole layer from being drawn."""
    good = dict(tsr_id="1", route="Sussex", reference="SX/1", start="A", end="B", line="Up", direction="Up",
                passenger=20, freight=20, valid_from=1765000000.0, valid_to=None, reason="", comments="")
    held = tsr.Restrictions()
    held.merge({"Sussex": [good, {**good, "tsr_id": "2", "valid_from": "soon"},
                           {**good, "tsr_id": "3", "valid_to": [1]}]})
    assert [r.tsr_id for r in held.now(1765100000.0)] == ["1"]
    _route, rows = tsr.parse(json.dumps({"r": [{"TSRID": "1", "ValidFromDate": "1e400", "ValidToDate": "9" * 30,
                                                "PassengerSpeed": "inf"}]}).encode())
    assert (rows[0].valid_from, rows[0].valid_to, rows[0].passenger) == (None, None, None)


def test_audit5_only_one_copy_records_the_train_describers(tmp_path):
    """LIV-19: two copies of the app with Live on each kept every message."""
    import subprocess
    from rstools.livefeed import recording
    now = 1797000000
    line = f"{now * 1000}\tXX\tCA\t0001\t0002\t1A23"
    assert recording.append([line], str(tmp_path), now=now) == 1
    code = ("import sys; from rstools.livefeed import recording; "
            f"print(recording.append([sys.argv[2]], sys.argv[1], now={now}))")
    got = subprocess.run([sys.executable, "-c", code, str(tmp_path), line], capture_output=True, text=True,
                         cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), check=False)
    if sys.platform == "win32":
        assert got.stdout.strip() == "0", got.stderr
    assert recording.append([line], str(tmp_path), now=now) == 1
    recording.let_go(str(tmp_path))                  # NEW-5: Live turned off here, the other copy records
    got = subprocess.run([sys.executable, "-c", code, str(tmp_path), line], capture_output=True, text=True,
                         cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), check=False)
    assert got.stdout.strip() == "1", got.stderr


def test_audit5_only_timetables_past_midnight_are_held_for_the_next_day():
    """LIV-8: the whole of the day before's timetables were held, hundreds of MB."""
    from rstools.livefeed import onmap
    plans = [schedule.Plan(uid, "1A01", "", "", "", [schedule.Call("A", None, dep, None),
                                                     schedule.Call("B", dep + 600, None, None)])
             for uid, dep in (("day", 36000), ("late", 86000), ("next", 88000))]
    kept = onmap.past_midnight(plans)
    assert [p.uid for p in kept] == ["late", "next"]
    assert set(onmap.carried_over({p.uid: p for p in plans}, 0)) == {p.uid for p in kept}


def test_a_restrictions_card_says_the_most_a_train_would_lose():
    """Drawn at its mileages with the line speed held, the card says the most a train would lose; not where it is
    drawn by its names, where the line speed is not held, or where it is no slower than the line (5.0.81)."""
    from rstools.livefeed import tsr
    def made(tsr_id: str, to: float) -> tsr.Restriction:
        return tsr.Restriction(tsr_id, "Test Route", "TR/1", "Aford", "Beeton", "Main", "Up", 20, 20, None, None,
                               miles_from=10.0, miles_to=to)
    r = made("T1", 10.5)
    rows = [text for text, _kind in tsr.card(r, tsr.MILEAGE, "", 60)]
    assert "A train at the line speed (60 mph) loses about 85 seconds here at most." in rows
    for how, line in ((tsr.NAMED, 60), (tsr.MILEAGE, 0), (tsr.MILEAGE, 20)):
        assert not any("loses about" in text for text, _kind in tsr.card(r, how, "", line))
    long = made("T2", 12.0)
    assert "loses about 4.4 minutes" in " ".join(text for text, _kind in tsr.card(long, tsr.MILEAGE, "", 60))


def test_kept_lines_read_together_are_those_read_one_by_one():
    from rstools.livefeed import model
    good = [b'{"n": %d}\n' % n for n in range(1100)]
    assert [r["n"] for r in model._kept_rows(iter(good))] == list(range(1100))
    damaged = [*good[:3], b'{"n": 3', b"", b"[1, 2]\n", b'{"n": 4}, {"n": 5}\n', *good[6:9]]
    assert [r["n"] for r in model._kept_rows(iter(damaged))] == [0, 1, 2, 6, 7, 8]
