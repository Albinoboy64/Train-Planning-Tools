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

            def do_GET(self):
                self._route("GET")

            def do_POST(self):
                self._route("POST")

            def do_DELETE(self):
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


def test_audit5_a_file_that_cannot_be_opened_does_not_hold_up_the_others(github, tmp_path):
    """LM-4, RW-6, UI-2: files around a bad one arrive once and are kept as fetched; the bad one is said once."""
    for name, passphrase in (("a.txt", "correct horse"), ("b.txt", "another one"), ("c.txt", "correct horse")):
        src = tmp_path / name
        src.write_text(name)
        home = _setup("home")
        home.passphrase = passphrase
        X.send([str(src)], home, github.client())
    work, folder = _setup("work"), tmp_path / "in"
    for _check in range(3):                                              # (the window looks every minute)
        problems: list = []
        got = X.fetch(work, str(folder), github.client(), problems=problems)
        if _check == 0:
            assert sorted(os.path.basename(r.path) for r in got) == ["a.txt", "c.txt"]
            assert len(problems) == 1 and "could not be opened" in problems[0]
        else:
            assert got == [] and problems == []                         # (not fetched again, not said again)
    assert sorted(os.listdir(folder)) == ["a.txt", "c.txt"] and len(work.fetched) == 2
    assert len(github.releases["to-work"]["assets"]) == 3               # (the bad one is left on GitHub)


def test_audit5_a_check_keeps_only_its_own_state(tmp_path):
    """UI-3: a check saving what it fetched keeps a key and passphrase saved in Settings while it ran."""
    X.save(_setup("work"), str(tmp_path))
    check = X.load(str(tmp_path))                                        # (the check starts with these)
    settings = X.load(str(tmp_path))
    settings.passphrase, settings.work_files = "a new one", False
    X.save(settings, str(tmp_path))                                      # (Settings saved meanwhile)
    check.fetched, check.seen_etag, check.shared_on = [7], '"etag"', "2026-12-17"
    X.save_state(check, str(tmp_path))
    kept = X.load(str(tmp_path))
    assert (kept.passphrase, kept.work_files, kept.fetched, kept.seen_etag, kept.shared_on) == (
        "a new one", False, [7], '"etag"', "2026-12-17")


def test_audit5_githubs_answer_that_cannot_be_read_is_said_plainly(github, tmp_path, monkeypatch):
    """LM-7: an answer that is not GitHub's (a network's own page), or a file not encrypted, is an ExchangeError."""
    from rstools import filecrypt

    class Page:
        status = 200
        headers: dict = {}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n=-1):
            return b"<html>Blocked by your network</html>"
    client = github.client()
    monkeypatch.setattr(client, "_open", lambda *a, **k: Page())
    with pytest.raises(X.ExchangeError, match="could not be read"):
        client.inbox("to-work")
    with pytest.raises(X.ExchangeError, match="could not be read"):
        client.assets(1)
    Page.read = lambda self, n=-1: b'[{"name": "no id"}]'               # type: ignore[method-assign]
    with pytest.raises(X.ExchangeError, match="could not be read"):
        client.assets(1)
    src = tmp_path / "a.txt"
    src.write_text("x")

    def refuse(*a, **k):
        raise filecrypt.CryptError("The file name is too long to send.")
    monkeypatch.setattr(filecrypt, "encrypt_file", refuse)
    with pytest.raises(X.ExchangeError, match="too long"):
        X.send([str(src)], _setup("home"), github.client())


def test_audit5_exchange_get_keeps_what_it_fetched_and_warns_of_each_bad_file(monkeypatch, tmp_path, capsys):
    """LM-4 from the command line: exchange get saved nothing when one file failed, so every file came again."""
    import TrainPlanningTools as T
    monkeypatch.setattr(X, "load", lambda where="": _setup("work"))
    kept = []
    monkeypatch.setattr(X, "save_state", lambda setup, where="": kept.append(list(setup.fetched)))

    def fetch(setup, folder, delete=False, say=print, problems=None):
        setup.fetched.append(1)
        problems.append("b.txt could not be opened: it was sent with another passphrase.")
        return [X.Received(str(tmp_path / "a.txt"), None)]
    monkeypatch.setattr(X, "fetch", fetch)
    with pytest.raises(SystemExit) as exc:
        T.main(["exchange", "get", "--out", str(tmp_path)])
    out = capsys.readouterr().out
    assert exc.value.code == 1 and kept == [[1]]
    assert "1 file fetched" in out and "Warning: b.txt could not be opened" in out


def test_audit5_fuzz_wrong_typed_fields_in_the_settings_give_their_defaults(tmp_path):
    """Audit 5 fuzz, exchange.load: {"fetched": null} (TypeError) and JSON nested too deeply give the defaults."""
    path = tmp_path / X.FILE
    path.write_text('{"fetched": null, "repo": "a/b"}', encoding="utf-8")
    got = X.load(str(tmp_path))
    assert got.fetched == [] and got.repo == "a/b"
    path.write_text("[" * 200_000 + "]" * 200_000, encoding="utf-8")
    assert X.load(str(tmp_path)) == X.Setup()


def test_audit5_fuzz_githubs_answer_with_a_number_too_large_is_refused_as_unreadable(github, monkeypatch):
    """Audit 5 fuzz, exchange.Client: "id": 1e999 (OverflowError) or an answer nested too deeply (RecursionError)
    is an answer that could not be read."""
    class Page:
        status = 200
        headers: dict = {}
        body = b""

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n=-1):
            return self.body
    client = github.client()
    monkeypatch.setattr(client, "_open", lambda *a, **k: Page())
    for body in (b'{"id": 5, "assets": [{"id": 1, "size": 1e999}]}', b'{"id": 1e999}', b"[" * 200_000 + b"]" * 200_000):
        Page.body = body
        with pytest.raises(X.ExchangeError, match="could not be read"):
            client.inbox("to-work")
    for body in (b'[{"id": 1e999}]', b"[" * 200_000 + b"]" * 200_000):
        Page.body = body
        with pytest.raises(X.ExchangeError, match="could not be read"):
            client.assets(1)


def test_audit5_fuzz_a_stored_name_windows_refuses_is_left_once_and_the_rest_arrive(github, tmp_path):
    """Audit 5 fuzz, filecrypt through exchange.fetch: a file whose stored name Windows refuses (300 characters) is
    left on GitHub as one that cannot be opened, said once, and the other files arrive."""
    from rstools import filecrypt
    client = github.client()
    box = client.inbox("to-work")
    for name in ("x" * 300 + ".txt", "b.txt"):
        src, sealed = tmp_path / "src.txt", tmp_path / "sealed.tptx"
        src.write_text(name[:5])
        filecrypt.encrypt_file(str(src), str(sealed), "correct horse", name=name, iterations=1000)
        client.upload(box.id, str(sealed))
        sealed.unlink()
    work, folder = _setup("work"), tmp_path / "in"
    for check in range(2):
        problems: list = []
        got = X.fetch(work, str(folder), github.client(), problems=problems)
        if check == 0:
            assert [os.path.basename(r.path) for r in got] == ["b.txt"]
            assert len(problems) == 1 and "Its name cannot be used for a file on this PC." in problems[0]
        else:
            assert got == [] and problems == []                         # (not tried again)
    assert os.listdir(folder) == ["b.txt"]


def test_a_new_passphrase_has_a_least_length_and_one_already_kept_still_works():
    with pytest.raises(X.ExchangeError, match="at least 12 characters"):
        X.check_passphrase("eleven char")
    with pytest.raises(X.ExchangeError):
        X.check_passphrase("short     " + " " * 10)           # (spaces round it do not make it longer)
    assert X.check_passphrase("twelve chars") == "twelve chars"
    assert X.check_passphrase("p", kept="p") == "p"
