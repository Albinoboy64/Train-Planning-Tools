"""A small STOMP 1.2 client of the app's own (no other package), enough for Network Rail's feeds: connect with the
account, keep the connection alive with heart-beats, subscribe to topics, and hand each message's body to a function.
It runs in a thread of its own and connects again (waiting longer each time) when the connection drops, until stop().

Network Rail's feeds: host publicdatafeeds.networkrail.co.uk, port 61618 (STOMP), the account's email and password as
the login, a client-id and only the topics switched on for the account."""
from __future__ import annotations

import socket
import ssl
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence

from rstools import limits

HOST, PORT = "publicdatafeeds.networkrail.co.uk", 61618
HEARTBEAT = 15000                   # milliseconds each way
WAITS = (2, 5, 10, 30, 60, 120)     # seconds before connecting again, longer each time it fails
SETTLED = 60.0                      # seconds a session must last before a drop counts as fresh (the wait starts short)
REFUSALS = ("login", "password", "passcode", "auth", "credential", "amq229031", "validate user", "security")
#                                     words of a refused account (ActiveMQ Artemis: 'AMQ229031: Unable to validate
#                                     user from ...'), which is not tried again


class StompError(OSError):
    """The feed refused the connection or the account (the server's own words where it gave them)."""


@dataclass
class Frame:
    command: str
    headers: Dict[str, str] = field(default_factory=dict)
    body: bytes = b""


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("\r", "\\r").replace("\n", "\\n").replace(":", "\\c")


def _unescape(text: str) -> str:
    out, i = [], 0
    while i < len(text):
        c = text[i]
        if c == "\\" and i + 1 < len(text):
            out.append({"\\": "\\", "r": "\r", "n": "\n", "c": ":"}.get(text[i + 1], text[i + 1]))
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def encode(frame: Frame) -> bytes:
    """A frame as STOMP 1.2 sends it (the CONNECT frame's headers are not escaped, as the standard says)."""
    head = [frame.command]
    for k, v in frame.headers.items():
        head.append(f"{k}:{v}" if frame.command == "CONNECT" else f"{_escape(k)}:{_escape(v)}")
    return ("\n".join(head) + "\n\n").encode("utf-8") + frame.body + b"\x00"


class Reader:
    """Frames out of the bytes a connection gives (heart-beats, lone newlines, are left out)."""

    def __init__(self) -> None:
        self.buf = b""

    def feed(self, data: bytes) -> List[Frame]:
        self.buf += data
        out: List[Frame] = []
        most = limits.get("STOMP_FRAME_MAX_BYTES")         # (a frame longer than this is not a feed's: refused)
        while True:
            self.buf = self.buf.lstrip(b"\r\n")
            end = self.buf.find(b"\n\n")
            if end < 0:
                if len(self.buf) > most:
                    raise StompError("The feed sent a frame too long to be one of its messages.")
                return out
            head = self.buf[:end].decode("utf-8", "replace").replace("\r", "").split("\n")
            headers: Dict[str, str] = {}
            for line in head[1:]:
                k, _, v = line.partition(":")
                if k and _unescape(k) not in headers:          # (the first of a repeated header counts)
                    headers[_unescape(k)] = _unescape(v)
            start = end + 2
            length = headers.get("content-length", "")
            if length.isascii() and length.isdecimal():
                if int(length) > most:
                    raise StompError("The feed sent a frame too long to be one of its messages.")
                stop = start + int(length)
                if len(self.buf) < stop + 1:
                    return out
                body = self.buf[start:stop]
                self.buf = self.buf[stop + 1:]
            else:
                stop = self.buf.find(b"\x00", start)
                if stop < 0:
                    if len(self.buf) > most:
                        raise StompError("The feed sent a frame too long to be one of its messages.")
                    return out
                body = self.buf[start:stop]
                self.buf = self.buf[stop + 1:]
            out.append(Frame(head[0].strip(), headers, body))



def weekly_break(at: Optional[float] = None) -> str:
    """Words added to a lost connection's message during Network Rail's weekly break in the train movements feeds
    (early on Sunday mornings, usually some five minutes between 02:00 and 02:15), else ''."""
    lt = time.localtime(at if at is not None else time.time())
    if lt.tm_wday == 6 and (lt.tm_hour == 1 and lt.tm_min >= 55 or lt.tm_hour == 2 and lt.tm_min < 30):
        return ". Network Rail's feeds have a short weekly break about now (usually between 02:00 and 02:15 on Sunday)"
    return ""

class Client:
    """One connection to the feed, in a thread of its own. on_message(topic, body) is called (in that thread) for
    each message; on_state(text) as it connects, is refused or drops. stop() closes it. `once`: a test of the
    account, which connects, says so and disconnects, and is not tried again."""

    def __init__(self, login: str, passcode: str, topics: Sequence[str], on_message: Callable[[str, bytes], None],
                 on_state: Callable[[str], None] = lambda s: None, host: str = "", port: int = 0,
                 tls: bool = False, client_id: str = "", once: bool = False) -> None:
        self.login, self.passcode, self.topics = login, passcode, list(topics)
        self.on_message, self.on_state = on_message, on_state
        self.host, self.port, self.tls = host or HOST, port or PORT, tls
        import secrets
        self.client_id = client_id or f"{login}-tpt-{secrets.token_hex(4)}"   # (its own each time: a connection
        #                                                 Network Rail still holds from before a drop never clashes)
        self.once = once                                 # only a test: connect once, then disconnect
        self._stop = threading.Event()
        self._sock: Optional[socket.socket] = None
        self._thread: Optional[threading.Thread] = None
        self.received = 0
        self.connected = False
        self.tries = 0                                   # failed connections in a row (the wait grows with them)
        self._beat_at = 0.0                              # when a heart-beat was last sent
        self._connected_at = 0.0                         # when the session was last opened (CONNECTED)

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="tpt-livefeed", daemon=True)
        self._thread.start()

    def stop(self, wait: float = 5.0) -> None:
        self._stop.set()
        sock = self._sock
        if sock is not None:
            try:
                sock.sendall(encode(Frame("DISCONNECT", {"receipt": "bye"})))
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
        if self._thread is not None and sock is not None:    # (still connecting: nothing to wait for; the login
            self._thread.join(wait)                          # is never sent once stopped)

    def _run(self) -> None:
        self.tries = 0
        while not self._stop.is_set():
            try:
                self._session()
            except StompError as e:
                words = str(e).lower()
                if any(w in words for w in REFUSALS):
                    self.on_state(f"Account refused: {e}")
                    return                              # (a wrong account is not tried again and again)
                if self.once:                           # (the account test: not tried again)
                    self.on_state(plain(str(e)))
                else:
                    self._settle()
                    wait = WAITS[min(self.tries, len(WAITS) - 1)]
                    self.on_state(f"{plain(str(e))}; trying again in {wait} seconds" + weekly_break())
            except OSError as e:
                if self._stop.is_set():
                    return
                self.on_state(f"Could not connect ({e.strerror or e})" if self.once else
                              f"Connection lost ({e.strerror or e}); trying again" + weekly_break())
            except Exception as e:                      # audit 5: any other fault ended the feed's
                from rstools import errorlog            # thread, with Live still saying Connected
                errorlog.note_once("Live trains' connection to the feed failed", e)
                if self._stop.is_set():
                    return
                self.on_state("Could not connect" if self.once else "Connection lost; trying again" + weekly_break())
            finally:
                self._close()
            if self.once:
                return
            self._settle()
            wait = WAITS[min(self.tries, len(WAITS) - 1)]
            self.tries += 1
            if self._stop.wait(wait):
                return

    def _settle(self) -> None:
        """After a session ends: one that lasted SETTLED seconds starts the waits short again; one refused just after
        CONNECTED (an ERROR at once: a topic the account lacks, a session clash) keeps them growing, so the feed is
        not asked every 2 seconds for as long as Live is on."""
        if self.connected and time.monotonic() - self._connected_at >= SETTLED:
            self.tries = 0
        self.connected = False

    def _close(self) -> None:
        sock, self._sock = self._sock, None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    def _open(self) -> socket.socket:
        raw = socket.create_connection((self.host, self.port), timeout=30)
        if self.tls:
            context = ssl.create_default_context()
            context.minimum_version = ssl.TLSVersion.TLSv1_2    # (Python's own least today; said here as well)
            return context.wrap_socket(raw, server_hostname=self.host)
        return raw

    def _session(self) -> None:
        sock = self._sock = self._open()
        if self._stop.is_set():                         # (switched off while connecting: the login is never sent)
            raise OSError("stopped")
        self._beat_at = time.monotonic()
        sock.settimeout(HEARTBEAT / 1000 / 2)           # (woken to send a heart-beat while the feed is quiet)
        sock.sendall(encode(Frame("CONNECT", {"accept-version": "1.2", "host": self.host, "login": self.login,
                                              "passcode": self.passcode, "client-id": self.client_id,
                                              "heart-beat": f"{HEARTBEAT},{HEARTBEAT}"})))
        reader = Reader()
        first = self._next(sock, reader)
        if first.command == "ERROR":
            raise StompError(first.headers.get("message") or first.body.decode("utf-8", "replace")[:200] or
                             "the feed gave no reason")
        if first.command != "CONNECTED":
            raise StompError(f"the feed answered {first.command}")
        self.connected = True
        self._connected_at = time.monotonic()           # (a drop after it has lasted is tried again soon: _settle)
        self.on_state("Connected")
        if self.once:
            sock.sendall(encode(Frame("DISCONNECT", {"receipt": "bye"})))
            return
        for n, topic in enumerate(self.topics):
            sock.sendall(encode(Frame("SUBSCRIBE", {"destination": f"/topic/{topic}", "id": str(n), "ack": "auto"})))
        pending: List[Frame] = []
        while not self._stop.is_set():
            frame = pending.pop(0) if pending else self._next(sock, reader, pending)
            if frame.command == "MESSAGE":
                self.received += 1
                topic = frame.headers.get("destination", "").rsplit("/", 1)[-1]
                try:
                    self.on_message(topic, frame.body)
                except Exception as exc:                # one bad message never ends the feed
                    from rstools import errorlog        # (a reader's fault is in the log once, not hidden)
                    errorlog.note_once(f"A Live trains message on {topic} could not be read", exc)
            elif frame.command == "ERROR":
                raise StompError(frame.headers.get("message") or "the feed ended the connection")

    def _beat(self, sock: socket.socket) -> None:
        """A heart-beat, as agreed when connecting, at least every HEARTBEAT / 2 ms whether or not the feed is busy."""
        now = time.monotonic()
        if now - self._beat_at >= HEARTBEAT / 1000 / 2:
            sock.sendall(b"\n")
            self._beat_at = now

    def _next(self, sock: socket.socket, reader: Reader, pending: Optional[List[Frame]] = None) -> Frame:
        heard = time.monotonic()
        while True:
            try:
                data = sock.recv(65536)
            except socket.timeout:
                if self._stop.is_set():
                    raise OSError("stopped") from None
                self._beat(sock)
                if time.monotonic() - heard > HEARTBEAT / 1000 * 3:
                    raise OSError("the feed went quiet") from None
                continue
            heard = time.monotonic()
            self._beat(sock)                            # (a busy feed never times out: the beat is still sent)
            if not data:
                raise OSError("the feed closed the connection")
            got = reader.feed(data)
            if got:
                if pending is not None:
                    pending.extend(got[1:])
                return got[0]


def plain(reason: str) -> str:
    """Network Rail's server's reason for refusing a connection, in words (its own text kept for the log)."""
    words = reason.lower()
    if "amq339009" in words or "getting session" in words or "amq229" in words:
        return ("Network Rail's feed could not open a session for the account (it may be connected elsewhere, "
                "such as live-learn or another copy of the app, or the feed is busy)")
    return f"Refused: {reason}"


def topics_for(td: bool, trust: bool, extra: Sequence[str] = ()) -> List[str]:
    """The topics Live subscribes to: the train describer's (all areas) and train movements' (all operators)."""
    return (["TD_ALL_SIG_AREA"] if td else []) + (["TRAIN_MVT_ALL_TOC"] if trust else []) + list(extra)
