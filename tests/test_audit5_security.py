"""The security findings of the audit of 5.0.24 (SEC-1 to SEC-8): each test fails on 5.0.25. Made-up data only."""
import http.client
import json
import os
import subprocess
import threading
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from rstools import backup, errorlog, exchange, fsutil, limits, safexml, updater

DEEP = "[" * 200_000
_URLOPEN = urllib.request.urlopen              # (the real ones, before tests/conftest.py blocks the network)
_CONNECT = http.client.HTTPConnection.connect


@pytest.fixture
def data(tmp_path, monkeypatch):
    """An app data folder of the test's own."""
    folder = tmp_path / "data"
    folder.mkdir()
    monkeypatch.setattr("rstools.branding.settings_dir", lambda: str(folder))
    limits.reload()
    yield folder
    limits.reload()


def test_audit5_the_exchange_key_is_not_sent_where_a_redirect_points(monkeypatch):
    seen = {}
    monkeypatch.setattr(http.client.HTTPConnection, "connect", _CONNECT)       # (both ends are on this PC, and a
    monkeypatch.setattr(urllib.request, "urlopen", _URLOPEN)                   # socket reaches nowhere else)

    class Other(BaseHTTPRequestHandler):
        def do_GET(self):    # noqa: N802
            seen["auth"] = self.headers.get("Authorization")
            body = b'{"id": 1, "assets": []}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    other = HTTPServer(("127.0.0.1", 0), Other)

    class First(Other):
        def do_GET(self):    # noqa: N802
            seen["first"] = self.headers.get("Authorization")
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{other.server_address[1]}/elsewhere")
            self.send_header("Content-Length", "0")
            self.end_headers()
    first = HTTPServer(("127.0.0.1", 0), First)
    for server in (first, other):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        hub = exchange.Client("made/up", "made-up-key", api=f"http://127.0.0.1:{first.server_address[1]}")
        hub._open(hub._request("GET", hub.api + "/x"), "testing").close()
    finally:
        for server in (first, other):
            server.shutdown()
            server.server_close()
    assert seen == {"first": "Bearer made-up-key", "auth": None}


@pytest.mark.skipif(os.name != "nt", reason="cmd is Windows' own")
@pytest.mark.parametrize("folder", ["Tom&Jerry", "a,b", "Tom Jerry", "a^b", "a(b)", "a;b=c"])
def test_audit5_the_update_script_runs_from_any_profile_folder(tmp_path, folder):
    place = tmp_path / folder
    place.mkdir()
    script, marker = place / "tpt_update_x.cmd", tmp_path / "ran.txt"
    script.write_text(f'@echo off\r\necho ran> "{marker}"\r\n', encoding="ascii")
    subprocess.run(updater._script_command(str(script)), timeout=60, check=True,
                   creationflags=subprocess.CREATE_NO_WINDOW)      # type: ignore[attr-defined]
    assert marker.exists()


def test_audit5_the_error_log_hides_addresses_and_whole_file_names(monkeypatch):
    from rstools.checkpc import probe
    text = ("OSError: Unable to validate user from /81.2.69.142:50412\n"
            "OSError: no route to 2001:db8:85a3:8d3:1319:8a2e:370:7348\n"
            "OSError: The network path was not found: //made-up01/planning/May 27/cwn.xlsx\n"
            "OSError: could not keep a copy of C:\\Users\\made up\\Documents\\SN CWN wk31.xlsx\n")
    shown = errorlog.redact(text)
    assert not [w for w in ("81.2", "2001:db8", "made-up01") if w in shown] and shown.count("<address>") == 2
    assert "v5.0.25" in errorlog.redact("v5.0.25 at 09:15:22") and "09:15:22" in errorlog.redact("v5.0.25 at 09:15:22")
    entry = ("===== 23/12/2026 01:02:03  v5.0.25 =====\nTraceback (most recent call last):\n"
             '  File "rstools\\x.py", line 3, in f\nOSError: could not keep a copy of '
             "C:\\Users\\made up\\Documents\\SN CWN wk31 v3.xlsx\n")
    monkeypatch.setattr(errorlog, "read", lambda: entry)
    assert [k[0] for k in probe.error_kinds()] == ["Could not keep a copy of <file>"]


def _made(data, tmp_path):
    out = tmp_path / "backups"
    out.mkdir(exist_ok=True)
    return backup.make(str(out), str(data), "2026-12-23")


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16"])
def test_audit5_a_backup_never_holds_a_protected_value(data, tmp_path, encoding):
    kept = {"theme": "dark", "github_token": "dpapi:MADEUPSECRET", "other": "dpapi:MADEUPTOO"}
    (data / "settings.json").write_text(json.dumps(kept), encoding=encoding)
    with zipfile.ZipFile(_made(data, tmp_path)) as z:
        body = z.read("settings.json")
    assert b"MADEUP" not in body.replace(b"\0", b"") and b"dark" in body


def test_audit5_restore_takes_only_the_apps_own_kinds_of_file(tmp_path):
    path = tmp_path / "Train Planning Tools backup 2026-12-23.zip"
    with zipfile.ZipFile(path, "w") as z:
        for name in ("settings.json", "rules/a.json.gz", "rules/run.cmd", "trackmaps/x.dll", "trackmaps/m.info.json",
                     "live_progress/a.exe", "livefeed/signalling-tables/zz.txt", "livefeed/signalling-tables/zz.lnk"):
            z.writestr(name, "{}")
    got = backup.read(str(path))
    assert sorted(n for names in got.parts.values() for n in names) == [
        "livefeed/signalling-tables/zz.txt", "rules/a.json.gz", "settings.json", "trackmaps/m.info.json"]


def test_audit5_a_backup_cannot_point_a_key_at_another_address(data, tmp_path):
    addresses = data / "livefeed.json"
    addresses.write_text(json.dumps({"stations_url": "https://bad.invalid/", "status_url": "https://b/"}), "utf-8")
    path = _made(data, tmp_path)
    addresses.write_text(json.dumps({"stations_url": "https://good.invalid/", "stations_key": "dpapi:K"}), "utf-8")
    backup.restore(backup.read(path), ["Settings and lists"], str(data))
    now = json.loads(addresses.read_text(encoding="utf-8"))
    assert now["stations_url"] == "https://good.invalid/" and now["stations_key"] == "dpapi:K"
    assert now["status_url"] == "https://b/"                    # (no key for it here: restored)


def test_audit5_a_declaration_is_found_in_a_part_of_any_name(tmp_path):
    bad = '<!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>'
    for name, text, refused in (("xl/worksheets/sheet1.dat", bad, True), ("xl/worksheets/s.dat", "\ufeff" + bad, True),
                                ("xl/media/picture.svg", bad, False), ("xl/printerSettings/p.bin", "xx" + bad, False)):
        path = tmp_path / "book.xlsx"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("[Content_Types].xml", "<Types/>")
            z.writestr(name, text)
        with zipfile.ZipFile(path) as z:
            if refused:
                with pytest.raises(fsutil.UnsafeFileError):
                    fsutil.check_parts(z)
            else:
                fsutil.check_parts(z)


def test_audit5_json_nested_too_deeply_is_a_damaged_file_like_any_other(data):
    from rstools import rules
    from rstools.berthing import notes, sets
    from rstools.livefeed import rtppm, schedule, tsr
    (data / "limits.json").write_text(DEEP, encoding="utf-8")
    limits.reload()
    assert limits.get("XML_MAX_BYTES") == limits.DEFAULTS["XML_MAX_BYTES"]
    place = data / "notes.json"
    place.write_text(DEEP, encoding="utf-8")
    assert notes.load(str(place)) == {}
    (data / "rules").mkdir()
    (data / "rules" / "rules.json").write_text(DEEP, encoding="utf-8")
    assert rules._load_index() == {}
    assert sets.stored_sheets("SNGX") is None
    import datetime as dt
    body = DEEP.encode()
    assert rtppm.parse(body) is None and tsr.parse(body) == ("", [])
    assert schedule.vstp_plan_from_bytes(body, dt.date(2026, 12, 23)) is None


@pytest.mark.parametrize("encoding", ["UTF-7", "utf-32", "UTF_32LE"])
def test_audit5_an_encoding_the_parser_cannot_read_is_said_plainly(encoding):
    text = f'<?xml version="1.0" encoding="{encoding}"?><x/>'
    for raw in (text.encode("ascii"), text.encode("utf-32")):
        with pytest.raises(safexml.UnsafeXMLError, match="Save it again as UTF-8"):
            safexml.fromstring(raw, "plan.xml")
    assert safexml.fromstring(b'<?xml version="1.0" encoding="utf-16"?><x/>'.decode().encode("utf-16")).tag == "x"
