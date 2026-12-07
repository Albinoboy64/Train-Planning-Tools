"""Live data: the STOMP client against a fake feed on this PC, the train describer and train movement messages, the
account kept protected, and the real train times kept day by day. Every message here is made up."""
from __future__ import annotations

import json
import os
import socket
import sys
import threading
import time

import pytest

from rstools.livefeed import model, stomp


# ------------------------------------------------------------------------------------------- a fake feed
class FakeFeed:
    """A STOMP server on a free local port: answers CONNECT (or refuses a wrong passcode), records SUBSCRIBEs and
    sends the frames it is given to each subscriber."""

    def __init__(self, passcode: str = "right", frames=()) -> None:
        self.passcode, self.frames = passcode, list(frames)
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
                        if f.headers.get("passcode") != self.passcode:
                            conn.sendall(stomp.encode(stomp.Frame("ERROR", {"message": "Bad login or passcode"})))
                            conn.close()
                            return
                        conn.sendall(stomp.encode(stomp.Frame("CONNECTED", {"version": "1.2",
                                                                            "heart-beat": "15000,15000"})))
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
    monkeypatch.setattr(stomp, "MOST_FRAME", 100)
    with pytest.raises(stomp.StompError):
        stomp.Reader().feed(b"MESSAGE\n" + b"x" * 200)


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


def test_a_wrong_password_is_reported_once_and_not_tried_again():
    feed = FakeFeed(passcode="right")
    states: list = []
    c = stomp.Client("me@example.com", "wrong", ["TD_ALL_SIG_AREA"], lambda t, b: None, states.append,
                     host="127.0.0.1", port=feed.port)
    try:
        c.start()
        assert _wait(lambda: not c._thread.is_alive())
        assert len(feed.connects) == 1
        assert states and states[0].startswith("Refused") and "passcode" in states[0]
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


def test_addresses_typed_in_settings():
    assert stomp.parse_address("") == (stomp.HOST, stomp.PORT)
    assert stomp.parse_address("example.org") == ("example.org", stomp.PORT)
    assert stomp.parse_address("example.org:61619") == ("example.org", 61619)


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
    model.keep([m], folder, days=90, today=day)
    assert not os.path.exists(old) and os.path.exists(other)
    assert [k.headcode for k in model.kept(folder)] == ["1A23", "1A23"]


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
    places, hours = report.tallies(ms)
    assert places["TESTA"].row() == ["2", "2", "50%", "0", "1", "4.5", "9"]
    assert places["TESTB"].row() == ["1", "1", "0%", "1", "0", "3.0", "3"]
    assert sum(t.reports for t in hours.values()) == 3
    secs = report.sections(ms, {"TESTA": "Test A"}.get)
    assert secs[0].rows[0][:2] == ["Test A", "TESTA"]
    path = report.write(str(tmp_path / "late.xlsx"), ms, lambda t: t)
    assert os.path.getsize(path) > 0
