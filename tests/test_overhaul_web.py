"""Web fetches in plain words, and batches that end at once on a failure every call would meet (the UI overhaul's
fixes): Network Rail's files (rstools.livefeed.download), Data updates, the flood and weather layers, the updater,
the one list of errors written for the user, and the start-up sweep of temporary files. Stand-ins only: the tests
never reach the web."""
from __future__ import annotations

import io
import json
import os
import tempfile
import time
import urllib.error
import urllib.request

import pytest

from rstools import dataupdates as du
from rstools import limits
from rstools.livefeed import download


class _Answer(io.BytesIO):
    """A web answer: its body, and the headers it states."""

    def __init__(self, body: bytes = b"", length=None):
        super().__init__(body)
        self.headers = {} if length is None else {"Content-Length": str(length)}
        self.asked = []

    def read(self, n=-1):
        self.asked.append(n)
        return super().read(n)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()
        return False


def _fetch(tmp_path, limit="LIVE_REFERENCE_MAX_BYTES"):
    return download.fetch("me@example.com", "pw", "https://example.invalid/f", "f.gz", str(tmp_path), limit)


# ------------------------------------------------------------------------------------------- Network Rail's files
@pytest.mark.parametrize("failure", [urllib.error.URLError(OSError(11001, "getaddrinfo failed")),
                                     TimeoutError("timed out"), ConnectionRefusedError(10061, "refused")])
def test_network_rail_not_reached_is_said_plainly_and_gives_up(tmp_path, monkeypatch, failure):
    def offline(req, timeout=None):
        raise failure
    monkeypatch.setattr(urllib.request, "urlopen", offline)
    with pytest.raises(download.GiveUp) as caught:
        _fetch(tmp_path)
    assert str(caught.value) == download.UNREACHABLE
    assert "urlopen" not in str(caught.value) and "11001" not in str(caught.value)
    assert os.listdir(tmp_path) == []


def test_only_a_refused_account_gives_up_the_other_files(tmp_path, monkeypatch):
    def answer(code):
        def refuse(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, code, "no", {}, io.BytesIO(b""))
        return refuse
    monkeypatch.setattr(urllib.request, "urlopen", answer(401))
    with pytest.raises(download.GiveUp, match="refused the download"):
        _fetch(tmp_path)
    monkeypatch.setattr(urllib.request, "urlopen", answer(503))
    with pytest.raises(OSError) as caught:
        _fetch(tmp_path)
    assert not isinstance(caught.value, download.GiveUp) and "did not answer (error 503)" in str(caught.value)


def test_a_file_stated_over_the_limit_is_refused_before_it_is_read(tmp_path, monkeypatch):
    answer = _Answer(b"x" * 50, length=10 ** 12)
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=None: answer)
    with pytest.raises(limits.TooLargeError, match="larger than the File limits allow") as caught:
        _fetch(tmp_path)
    assert "Settings > File limits" in str(caught.value)
    assert answer.asked == [] and os.listdir(tmp_path) == []           # (nothing read, nothing left)


def test_a_connection_dropped_part_way_is_a_download_cut_short(tmp_path, monkeypatch):
    class Dropped(_Answer):
        def read(self, n=-1):
            raise ConnectionResetError(10054, "An existing connection was forcibly closed")
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=None: Dropped())
    with pytest.raises(OSError) as caught:
        _fetch(tmp_path)
    assert str(caught.value) == download.CUT_SHORT and os.listdir(tmp_path) == []


def test_network_rails_files_connect_quickly_through_hsps_opener(tmp_path, monkeypatch):
    """urllib's own urlopen waits the whole read timeout to connect: the download uses HSP's quick-connect opener
    (a stand-in urlopen, as the tests use, is used as it is)."""
    from rstools.livefeed import hsp
    used = []

    class Opener:
        def open(self, req, timeout=None):
            used.append(timeout)
            return _Answer(b"data", length=4)

    def urllibs_own(req, timeout=None):
        raise AssertionError("not used")
    urllibs_own.__module__ = "urllib.request"
    monkeypatch.setattr(urllib.request, "urlopen", urllibs_own)
    monkeypatch.setattr(hsp, "_quick_opener", lambda: Opener())
    path = _fetch(tmp_path)
    with open(path, "rb") as fh:
        assert used == [download.TIMEOUT] and fh.read() == b"data"


def test_a_fetch_failure_in_words():
    assert download.in_words(OSError("Network Rail's server did not answer properly.")) == \
        "Network Rail's server did not answer properly."
    assert download.in_words(ConnectionResetError(10054, "reset")) == download.UNREACHABLE
    assert download.in_words(TimeoutError("timed out")) == download.UNREACHABLE
    full = OSError(28, "No space left on device")
    assert download.in_words(full).startswith("The disk is full")


# ------------------------------------------------------------------------------------------------ Data updates
def test_data_updates_ask_no_more_once_network_rail_cannot_be_reached(monkeypatch):
    asked = []

    def offline(email, password, url, name, folder=None, limit="", progress=None, stop=None):
        asked.append(url)
        raise download.GiveUp(download.UNREACHABLE)
    monkeypatch.setattr(download, "fetch", offline)
    found, problems = du.check("me@example.com", "pw", downloads=[])
    assert len(asked) == 1 and found == []
    assert problems == ["Location codes (CORPUS) and train describer berths (SMART) were not checked: "
                        + download.UNREACHABLE]


def test_data_updates_say_a_dropped_connection_in_words(monkeypatch):
    def dropped(email, password, url, name, folder=None, limit="", progress=None, stop=None):
        raise ConnectionAbortedError(10053, "An established connection was aborted")
    monkeypatch.setattr(download, "fetch", dropped)
    _found, problems = du.check("me@example.com", "pw", downloads=[])
    assert problems == [f"{du.NAMES[du.CORPUS]}: {download.UNREACHABLE}",
                        f"{du.NAMES[du.SMART]}: {download.UNREACHABLE}"]
    assert not any("10053" in p or "Errno" in p for p in problems)


def test_a_stopped_data_updates_check_records_nothing(monkeypatch):
    du._write_state({"checked": 5.0, "found": [{"key": du.CORPUS, "path": "x", "dated": ""}]})
    stopped = []

    def fetch(email, password, url, name, folder=None, limit="", progress=None, stop=None):
        stopped.append(True)
        raise OSError("Stopped.")
    monkeypatch.setattr(download, "fetch", fetch)
    _found, problems = du.check("me@example.com", "pw", downloads=[], stop=lambda: bool(stopped))
    assert problems == [] and du.read_state()["checked"] == 5.0          # (the last check's state kept)


# ------------------------------------------------------------------------------------------ flood and weather
def test_flood_area_lookups_end_once_the_agency_cannot_be_reached(tmp_path):
    from rstools.mapdata import floods
    warnings = {"items": [{"floodAreaID": f"A{n}", "severityLevel": 2, "description": f"Area {n}"}
                          for n in range(20)]}
    asked = []

    def opener(req, timeout=0):
        asked.append(req.full_url)
        if req.full_url == floods.WARNINGS:
            return _Answer(json.dumps(warnings).encode())
        raise urllib.error.URLError(OSError(11001, "getaddrinfo failed"))
    found, centres = floods.fetch(opener, str(tmp_path / "flood_areas.json"))
    assert len(found) == 20 and centres == {} and len(asked) == 2      # (one lookup, not twenty)


def test_flood_area_lookups_stop_when_asked(tmp_path):
    from rstools.mapdata import floods
    warnings = {"items": [{"floodAreaID": f"A{n}", "severityLevel": 2} for n in range(5)]}
    asked = []

    def opener(req, timeout=0):
        asked.append(req.full_url)
        if req.full_url == floods.WARNINGS:
            return _Answer(json.dumps(warnings).encode())
        return _Answer(json.dumps({"items": {"lat": 51.0, "long": 0.0}}).encode())
    floods.fetch(opener, str(tmp_path / "flood_areas.json"), stop=lambda: len(asked) >= 3)
    assert len(asked) == 3


def test_weather_regions_are_not_asked_once_the_met_office_cannot_be_reached():
    from rstools.mapdata import metoffice
    asked = []

    def offline(req, timeout=0):
        asked.append(req.full_url)
        raise urllib.error.URLError(TimeoutError("timed out"))
    with pytest.raises(metoffice.WeatherError, match="could not be reached"):
        metoffice.fetch(offline)
    assert len(asked) == 1


def test_punctuality_reads_the_kept_days_with_a_stop(monkeypatch):
    from rstools.livefeed import model
    from rstools.mapdata import punctuality
    given = []

    def kept_by_day(folder=None, *, stop=lambda: False):
        given.append(stop)
        return iter(())
    monkeypatch.setattr(model, "kept_by_day", kept_by_day)

    def stop():
        return True
    punctuality.tallies(stop)
    assert given == [stop]


# -------------------------------------------------------------------------------------------------- updater
def test_the_updater_says_github_not_reached_in_plain_words(monkeypatch):
    from rstools import updater

    def offline(req, timeout=None):
        raise urllib.error.URLError(OSError(11001, "getaddrinfo failed"))
    monkeypatch.setattr(urllib.request, "urlopen", offline)
    with pytest.raises(updater.UpdateError) as caught:
        updater.latest_release()
    assert "urlopen" not in str(caught.value) and "11001" not in str(caught.value)
    assert str(caught.value).startswith("Could not reach GitHub. Check this PC is online")


def test_the_updater_reads_githubs_reply_only_up_to_a_limit(monkeypatch):
    from rstools import updater
    answer = _Answer(json.dumps({"tag_name": "v1", "body": "x" * 500}).encode())
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=None: answer)
    monkeypatch.setattr(limits, "get", lambda name: 100)
    with pytest.raises(updater.UpdateError, match="could not be read"):
        updater.latest_release()
    assert answer.asked == [101]


def test_a_failed_update_download_keeps_python_s_words_out_of_the_message(tmp_path, monkeypatch):
    from rstools import updater

    class Opener:
        def open(self, req, timeout=None):
            raise ConnectionResetError(10054, "An existing connection was forcibly closed by the remote host")
    monkeypatch.setattr(urllib.request, "build_opener", lambda *a: Opener())
    rel = updater.Release(version="9.9.9", tag="v9.9.9", notes="", page="", asset_api=updater.ASSET_API + "1",
                          asset_size=10, digest="sha256:" + "0" * 64)
    with pytest.raises(updater.UpdateError) as caught:
        updater.download(rel, str(tmp_path / "new.zip"))
    assert str(caught.value) == "The download failed. Check this PC is online, then try again."
    assert os.listdir(tmp_path) == []


# ------------------------------------------------------------------------------------- errors written for the user
def test_one_list_of_errors_written_for_the_user():
    from rstools.errors import own_words, user_errors
    from rstools.fsutil import UnsafeFileError
    from rstools.install import InstallError
    from rstools.isolate import ReaderCrashed
    from rstools.mapdata.delays import DelayFileError
    from rstools.mapdata.floods import FloodError
    from rstools.mapdata.kb import KbError
    from rstools.mapdata.metoffice import WeatherError
    from rstools.mapdata.usage import UsageError
    from rstools.safexml import UnsafeXMLError
    from rstools.timetable.tprcheck import TPRCheckError
    from rstools.trackmap.pdfmap import TrackMapError
    from rstools.trackmap.route import RouteError
    assert {FloodError, KbError, WeatherError, UsageError, DelayFileError, TrackMapError, RouteError, TPRCheckError,
            InstallError} <= set(user_errors())
    assert {limits.TooLargeError, UnsafeFileError, UnsafeXMLError, ReaderCrashed, download.GiveUp} <= set(own_words())


def test_the_timing_tools_say_a_file_check_in_its_own_words(monkeypatch):
    from rstools import errorlog
    from rstools.mapdata.floods import FloodError
    from rstools.timetable.choices import readable_error
    logged = []
    monkeypatch.setattr(errorlog, "write", lambda text: logged.append(text) or "")
    too_large = limits.TooLargeError("'plan.xml' is 9 GB, larger than any real Attune XML.")
    assert readable_error(too_large) == str(too_large)
    assert readable_error(FloodError("The Environment Agency could not be reached.")) == \
        "The Environment Agency could not be reached."
    assert logged == []


def test_the_window_says_a_web_failure_in_its_own_words(monkeypatch):
    pytest.importorskip("PySide6")
    from rstools import errorlog
    from rstools.mapdata.metoffice import WeatherError
    from tpt_qt import workers
    logged = []
    monkeypatch.setattr(errorlog, "write", lambda text: logged.append(text) or "")
    assert workers.problem(download.GiveUp(download.UNREACHABLE)) == download.UNREACHABLE
    assert workers.problem(WeatherError("The Met Office could not be reached.")) == \
        "The Met Office could not be reached."
    assert logged == []


# ---------------------------------------------------------------------------------------- temporary files swept
def test_downloads_killed_with_the_app_are_swept_from_lives_folders(monkeypatch):
    pytest.importorskip("PySide6")
    from types import SimpleNamespace

    from rstools import updater
    from rstools.branding import settings_dir
    from tpt_qt import update_window
    monkeypatch.setattr(updater, "after_start", lambda stamp: None)
    old = time.time() - 3 * 86400
    left = []
    for folder in (settings_dir(), download.store_dir(), du.pending_dir()):
        os.makedirs(folder, exist_ok=True)
        stale, fresh, other = (os.path.join(folder, n) for n in ("~tpt0123456789ab.tmp", "~tptba9876543210.tmp",
                                                                   "~tptkeep.tmp"))
        for path in (stale, fresh, other):
            with open(path, "wb") as fh:
                fh.write(b"x")
        os.utime(stale, (old, old))
        os.utime(other, (old, old))
        left.append((stale, fresh, other))
    # the working folders of a task ended half way (Check this PC's were left for good, 50 files and more), in
    # Windows' temporary folder: only the app's own names, a day old
    temp = tempfile.gettempdir()
    stale_dirs, kept_dirs = [], []
    for name, age, out in (("tpt-pc-check-ab12cd_9", 3, stale_dirs), ("tpt-pc-check-data-ab12cd_9", 3, stale_dirs),
                           ("tpt-periods-ab12cd_9", 3, stale_dirs), ("tpt-macro-ab12cd_9", 3, stale_dirs),
                           ("tpt-learned-ab12cd_9", 3, stale_dirs), ("tpt-pc-check-ab12cd_8", 0, kept_dirs),
                           ("tpt-pc-check-mine", 3, kept_dirs), ("tpt-macro-check-ab12cd_9", 3, kept_dirs),
                           ("tpt_icons_ab12cd_9", 3, kept_dirs), ("tpt-snap-ab12cd_9", 3, kept_dirs)):
        path = os.path.join(temp, name)
        os.makedirs(os.path.join(path, "in"))
        with open(os.path.join(path, "in", "a.xml"), "wb") as fh:
            fh.write(b"x")
        when = time.time() - age * 86400
        os.utime(path, (when, when))
        out.append(path)
    update_window.tidy_at_start(SimpleNamespace(opts=SimpleNamespace(output_dir="")))
    end = time.monotonic() + 10
    while any(os.path.exists(p) for p in [*(s for s, _f, _o in left), *stale_dirs]) and time.monotonic() < end:
        time.sleep(0.05)
    for stale, fresh, other in left:
        assert not os.path.exists(stale) and os.path.exists(fresh) and os.path.exists(other)
    assert not [p for p in stale_dirs if os.path.exists(p)]
    assert all(os.path.exists(os.path.join(p, "in", "a.xml")) for p in kept_dirs)
