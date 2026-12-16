"""The file exchange between the owner's PCs (rstools/exchange.py), against a fake GitHub on a local port: inboxes
made once, files encrypted with random names, fetched and decrypted under their own names, deleted only when asked,
an unchanged inbox costing nothing, GitHub's limits obeyed, and reports only until work files are allowed."""
from __future__ import annotations

import http.client
import json
import os
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, List

import pytest

from rstools import exchange as X

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the key and passphrase are kept by Windows")
REPO = "someone/tpt-exchange"
_URLOPEN = urllib.request.urlopen              # (the real ones, before tests/conftest.py blocks the network)
_CONNECT = http.client.HTTPConnection.connect


class FakeGitHub:
    """Releases and their attachments as GitHub's REST API serves them (the parts the exchange uses)."""

    def __init__(self) -> None:
        self.releases: Dict[str, dict] = {}
        self.blobs: Dict[int, bytes] = {}
        self.next_id = 100
        self.calls: List[str] = []
        self.keys: List[str] = []
        self.limit_once = False
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, code, body=None, headers=None):
                data = json.dumps(body).encode() if body is not None else b""
                self.send_response(code)
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _route(self, method):
                fake.calls.append(f"{method} {self.path}")
                fake.keys.append(self.headers.get("Authorization", ""))
                if fake.limit_once:
                    fake.limit_once = False
                    return self._send(403, {"message": "rate limit"}, {"x-ratelimit-remaining": "0",
                                                                     "x-ratelimit-reset": "9999999999"})
                base = f"/repos/{REPO}/releases"
                p = self.path
                if method == "GET" and p.startswith(base + "/tags/"):
                    rel = fake.releases.get(p.rsplit("/", 1)[1])
                    return self._send(200, rel) if rel else self._send(404, {"message": "Not Found"})
                if method == "POST" and p == base:
                    n = int(self.headers["Content-Length"])
                    body = json.loads(self.rfile.read(n))
                    rel = {"id": fake._id(), "tag_name": body["tag_name"], "assets": []}
                    fake.releases[body["tag_name"]] = rel
                    return self._send(201, rel)
                if method == "GET" and "/assets?" in p:
                    rid = int(p.split("/releases/")[1].split("/")[0])
                    rel = next(r for r in fake.releases.values() if r["id"] == rid)
                    etag = f'"{len(rel["assets"])}-{sum(a["id"] for a in rel["assets"])}"'
                    if self.headers.get("If-None-Match") == etag:
                        return self._send(304, None, {"ETag": etag})
                    return self._send(200, rel["assets"], {"ETag": etag})
                if method == "POST" and p.startswith("/up" + base):
                    rid = int(p.split("/releases/")[1].split("/")[0])
                    name = p.split("name=")[1]
                    n = int(self.headers["Content-Length"])
                    data = self.rfile.read(n)
                    rel = next(r for r in fake.releases.values() if r["id"] == rid)
                    asset = {"id": fake._id(), "name": name, "size": len(data), "state": "uploaded",
                             "created_at": "2026-12-01T09:00:00Z"}
                    rel["assets"].append(asset)
                    fake.blobs[asset["id"]] = data
                    return self._send(201, asset)
                if method == "GET" and p.startswith(base + "/assets/"):
                    aid = int(p.rsplit("/", 1)[1])
                    return self._send(302, None, {"Location": f"{fake.url}/signed/{aid}"})
                if method == "GET" and p.startswith("/signed/"):
                    data = fake.blobs[int(p.rsplit("/", 1)[1])]
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return None
                if method == "DELETE" and p.startswith(base + "/assets/"):
                    aid = int(p.rsplit("/", 1)[1])
                    for rel in fake.releases.values():
                        rel["assets"] = [a for a in rel["assets"] if a["id"] != aid]
                    fake.blobs.pop(aid, None)
                    return self._send(204)
                return self._send(404, {"message": "Not Found"})

            def do_GET(self):        # noqa: N802
                self._route("GET")

            def do_POST(self):       # noqa: N802
                self._route("POST")

            def do_DELETE(self):     # noqa: N802
                self._route("DELETE")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def _id(self) -> int:
        self.next_id += 1
        return self.next_id

    def client(self) -> X.Client:
        return X.Client(REPO, "the-key", api=self.url, uploads=self.url + "/up")

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def github(monkeypatch):
    """The fake GitHub, with real HTTP allowed to this PC's own address only."""
    def local_connect(conn):
        if conn.host not in ("127.0.0.1", "localhost"):
            raise OSError(f"network blocked in tests ({conn.host})")
        return _CONNECT(conn)
    monkeypatch.setattr(http.client.HTTPConnection, "connect", local_connect)
    monkeypatch.setattr(urllib.request, "urlopen", _URLOPEN)
    fake = FakeGitHub()
    yield fake
    fake.close()


def _setup(side: str, work_files: bool = True) -> X.Setup:
    return X.Setup(repo=REPO, side=side, work_files=work_files, token="the-key", passphrase="correct horse")


def test_a_file_sent_from_home_arrives_at_work_under_its_own_name(github, tmp_path):
    src = tmp_path / "SN December plan.xml"
    src.write_bytes(b"<plan>made up</plan>" * 500)
    home, work = _setup("home"), _setup("work")
    assert X.send([str(src)], home, github.client()) == 1
    rel = github.releases["to-work"]
    assert len(rel["assets"]) == 1
    up = rel["assets"][0]
    assert up["name"].endswith(".tptx") and "December" not in up["name"]
    assert b"made up" not in github.blobs[up["id"]]                      # GitHub holds only scrambled copies
    waiting = X.waiting(work, github.client())
    assert waiting is not None and [a.id for a in waiting] == [up["id"]]
    got = X.fetch(work, str(tmp_path / "in"), github.client())
    assert [os.path.basename(r.path) for r in got] == ["SN December plan.xml"]
    with open(got[0].path, "rb") as fh:
        assert fh.read() == src.read_bytes()
    assert github.releases["to-work"]["assets"] and work.fetched == [up["id"]]     # kept until confirmed
    assert X.waiting(work, github.client()) in (None, [])                # (fetched files are not offered again)
    assert X.fetch(work, str(tmp_path / "in"), github.client(), delete=True) == []
    assert github.releases["to-work"]["assets"] == [] and work.fetched == []
    assert os.listdir(tmp_path / "in") == ["SN December plan.xml"]


def test_the_key_never_goes_to_the_signed_download_link(github, tmp_path):
    src = tmp_path / "report.txt"
    src.write_text("hello")
    X.send([str(src)], _setup("work"), github.client())
    X.fetch(_setup("home"), str(tmp_path / "in"), github.client())
    signed = [k for c, k in zip(github.calls, github.keys) if "/signed/" in c]
    assert signed == [""] and all(k == "Bearer the-key" for c, k in zip(github.calls, github.keys)
                                  if "/signed/" not in c)


def test_an_unchanged_inbox_is_asked_with_its_etag(github, tmp_path):
    work = _setup("work")
    assert X.waiting(work, github.client()) == []
    assert work.seen_etag
    assert X.waiting(work, github.client()) is None                     # GitHub's 304: nothing new, nothing spent


def test_only_reports_go_until_work_files_are_allowed(github, tmp_path):
    plan = tmp_path / "plan.xml"
    plan.write_text("<x/>")
    report = tmp_path / "Train Planning Tools – PC check – 2026-12-16.txt"
    report.write_text("report")
    log = tmp_path / "error log 2026-12-16 (2).txt"
    log.write_text("log")
    home = _setup("home", work_files=False)
    with pytest.raises(X.ExchangeError, match="Only check reports and error logs"):
        X.send([str(report), str(plan)], home, github.client())
    assert "to-work" not in github.releases                              # nothing went
    assert X.send([str(report), str(log)], home, github.client()) == 2


def test_a_wrong_passphrase_leaves_nothing_and_says_so(github, tmp_path):
    src = tmp_path / "a.txt"
    src.write_text("secret")
    X.send([str(src)], _setup("home"), github.client())
    wrong = _setup("work")
    wrong.passphrase = "not it"
    with pytest.raises(X.ExchangeError, match="could not be opened"):
        X.fetch(wrong, str(tmp_path / "in"), github.client())
    assert os.listdir(tmp_path / "in") == [] and github.releases["to-work"]["assets"]


def test_githubs_limit_pauses_the_exchange(github, tmp_path):
    client = github.client()
    github.limit_once = True
    with pytest.raises(X.ExchangeError, match="paused until"):
        X.waiting(_setup("work"), client)
    calls = len(github.calls)
    with pytest.raises(X.ExchangeError, match="paused until"):
        X.waiting(_setup("work"), client)
    assert len(github.calls) == calls                                    # nothing asked while paused


def test_setup_is_kept_with_the_key_and_passphrase_protected(tmp_path):
    s = _setup("home")
    s.fetched = [5, 6]
    X.save(s, str(tmp_path))
    raw = (tmp_path / X.FILE).read_text()
    assert "the-key" not in raw and "correct horse" not in raw and "dpapi:" in raw
    back = X.load(str(tmp_path))
    assert (back.repo, back.side, back.token, back.passphrase, back.fetched) == (REPO, "home", "the-key",
                                                                                 "correct horse", [5, 6])
    assert X.load(str(tmp_path / "none")).ready() is False


def test_the_repository_name_is_read_from_what_was_typed():
    assert X.check_repo(" https://github.com/someone/tpt-exchange.git/ ") == REPO
    assert X.check_repo(REPO) == REPO
    with pytest.raises(X.ExchangeError):
        X.check_repo("not a repo")
    assert X.Setup(repo=REPO).missing() == ["which PC this is", "the GitHub key", "the passphrase"]


def test_files_left_unfetched_for_two_weeks_are_listed(github, tmp_path):
    src = tmp_path / "a.txt"
    src.write_text("x")
    home = _setup("home")
    X.send([str(src)], home, github.client())
    old = X.stale(home, github.client(), days=14)
    assert len(old) == 1
    assert X.remove(old, home, github.client()) == 1 and github.releases["to-work"]["assets"] == []


def test_githubs_refusals_name_the_repository_and_are_not_faults_in_the_app():
    from rstools import errorlog, exchange
    shared = exchange._plain_http(403, "sharing", "the learned signalling repository")
    assert "the learned signalling repository" in shared and "exchange" not in shared
    assert "the exchange repository" in exchange._plain_http(404, "sending")
    for line in (f"ExchangeError: {shared}", f"RuntimeError: {exchange._plain_http(404, 'sending')}"):
        assert errorlog._advice(line, "4.40.0", "4.40.0")[1] is False
    assert errorlog._advice("KeyError: 'x'", "4.40.0", "4.40.0")[1] is True
