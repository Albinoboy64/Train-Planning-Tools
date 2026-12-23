"""Focused tests for small fixes and for refusing damaged, truncated or hostile input: the .xlsb archive check, the
day-detection helper process, the built-in rule set's summary file, the cached Section 4 XML, the reorder flag
checks, the updater's download folder / downloads / install recovery, and every reader's behaviour on cut-off files.
Everything is synthetic; the network, the clock and the real app folder are never used."""
from pathlib import Path
import contextlib
import io
import itertools
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import Future
from email.message import Message

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def set_limits(monkeypatch, **values):
    """Lower (or raise) rstools.limits for one test."""
    from rstools import limits
    monkeypatch.setattr(limits, "_cache", {**limits.DEFAULTS, **values})

def make_zip(path, parts):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in parts.items():
            z.writestr(name, data)
    return str(path)


# --------------------------------------------------------------------------- 2. .xlsb goes through the archive check
def test_xlsb_is_checked_before_it_is_opened(tmp_path, monkeypatch):
    import openpyxl
    from cwn_compare import loader
    p = make_zip(tmp_path / "book.xlsb", {"[Content_Types].xml": "<Types/>", "xl/workbook.bin": b"\0" * 64})
    seen = []
    real = __import__("rstools.fsutil", fromlist=["check_office_file"]).check_office_file
    monkeypatch.setattr("rstools.fsutil.check_office_file", lambda path: seen.append(("check", path)) or real(path))
    monkeypatch.setattr(loader, "_load_xlsb", lambda path: seen.append(("load", path)) or openpyxl.Workbook())
    wb = loader.load_any(p)
    assert isinstance(wb, openpyxl.Workbook)
    assert [kind for kind, _p in seen] == ["check", "load"]          # the check comes first, on the same file


def test_oversized_xlsb_is_refused_like_xlsx(tmp_path, monkeypatch):
    """The same part and total limits apply to every zip-based CWN format; the unpacker is never reached."""
    from cwn_compare import loader
    called = []
    monkeypatch.setattr(loader, "_load_xlsb", lambda path: called.append(path))
    set_limits(monkeypatch, ZIP_PART_LIMIT=1000)                         # a few KB stand in for 600 MB
    for ext in (".xlsb", ".xlsx", ".xlsm"):
        p = make_zip(tmp_path / f"big{ext}", {"[Content_Types].xml": "<Types/>", "xl/part.bin": os.urandom(5000)})
        with pytest.raises(loader.LoadError, match="unrealistic size"):
            loader.load_any(p)
    assert called == []
    set_limits(monkeypatch, ZIP_PART_LIMIT=10 ** 9, ZIP_TOTAL_LIMIT=3000)  # many small parts add up
    p = make_zip(tmp_path / "many.xlsb", {f"xl/p{i}.bin": os.urandom(1200) for i in range(4)})
    with pytest.raises(loader.LoadError, match="unpacks to over"):
        loader.load_any(p)
    assert called == []


# --------------------------------------------------------------------------- 3. day detection: one helper process
class FakePool:
    """Stands in for ProcessPoolExecutor: counts pools, records what is submitted, runs the job at once."""
    created = 0
    events = []
    broken = False

    def __init__(self, max_workers=None, mp_context=None, initializer=None, initargs=()):
        FakePool.created += 1
        FakePool.workers = max_workers
        if FakePool.broken:
            raise OSError("no helper process")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def submit(self, fn, *args):
        FakePool.events.append(("submit", args[0]))
        fut = Future()
        try:
            fut.set_result(fn(*args))
        except Exception as exc:
            fut.set_exception(exc)
        return fut


@pytest.fixture
def pool(monkeypatch):
    FakePool.created, FakePool.events, FakePool.broken = 0, [], False
    monkeypatch.setattr("concurrent.futures.ProcessPoolExecutor", FakePool)
    return FakePool


def day_files(tmp_path):
    from cwn_compare.days import LARGE_CWN
    small = tmp_path / "small.xlsx"
    small.write_bytes(b"x" * 1024)
    big = []
    for n in (1, 2):
        f = tmp_path / f"big{n}.xlsx"
        with open(f, "wb") as fh:
            fh.truncate(LARGE_CWN)                                   # a sparse file of exactly the threshold
        big.append(str(f))
    return str(small), big


def test_every_large_cwn_goes_to_one_helper_process(tmp_path, monkeypatch, pool):
    from cwn_compare import days
    small, (big1, big2) = day_files(tmp_path)
    reads = []
    monkeypatch.setattr(days, "read_days", lambda path: reads.append(path) or ([0, 1], False))
    found = days.read_days_cached([big1, small, big2], {})
    assert pool.created == 1 and pool.workers == 2                   # one pool, however many large files
    assert [p for kind, p in pool.events if kind == "submit"] == [big1, big2]    # every large file, none small
    assert list(found) == [big1, small, big2]                       # the caller's order
    assert all(v[1] == [0, 1] and v[2] is False for v in found.values())
    assert found[big1][0] == os.path.getmtime(big1)
    assert reads.count(small) == 1 and reads.count(big1) == 1       # nothing was read twice


def test_no_helper_process_for_small_files_or_cached_results(tmp_path, monkeypatch, pool):
    from cwn_compare import days
    small, (big1, big2) = day_files(tmp_path)
    monkeypatch.setattr(days, "read_days", lambda path: ([2], True))
    assert days.read_days_cached([small], {})[small][1:] == ([2], True) and pool.created == 0
    cache = {big1: (os.path.getmtime(big1), [4], False)}
    found = days.read_days_cached([big1, big2], cache)
    assert found[big1] == cache[big1] and [p for _k, p in pool.events] == [big2]      # only the changed/new one
    stale = {big1: (os.path.getmtime(big1) - 5, [4], False)}
    assert days.read_days_cached([big1], stale)[big1][1] == [2]                        # changed file: read again
    assert days.read_days_cached([str(tmp_path / "gone.xlsx")], {}) == {str(tmp_path / "gone.xlsx"): None}


def test_day_detection_fallbacks(tmp_path, monkeypatch, pool):
    from cwn_compare import days
    _small, (big1, big2) = day_files(tmp_path)
    monkeypatch.setattr(days, "read_days", lambda path: ([0], False))
    pool.broken = True                                              # the helper process cannot start
    found = days.read_days_cached([big1, big2], {})
    assert pool.created == 1 and found[big1][1] == [0] and found[big2][1] == [0]
    pool.created, pool.broken = 0, False
    calls = []

    def flaky(path):                                                # big1 fails in the helper, then works here
        calls.append(path)
        if path == big1 and calls.count(big1) == 1:
            raise RuntimeError("helper died")
        return ([1], False)
    monkeypatch.setattr(days, "read_days", flaky)
    found = days.read_days_cached([big1, big2], {})
    assert pool.created == 1 and found[big1][1] == [1] and found[big2][1] == [1]
    assert calls.count(big1) == 2 and calls.count(big2) == 1       # only the failed file was read again
    monkeypatch.setattr(days, "read_days", lambda path: (_ for _ in ()).throw(ValueError("unreadable")))
    assert days.read_days_cached([big1], {}) == {big1: None}       # the fallback fails too: shown as unread


def test_a_real_helper_process_gives_the_same_days(tmp_path, monkeypatch):
    """No fakes: two real CWNs sent together to one real helper process (the size threshold lowered so the small
    synthetic files count as large) give what reading them here gives."""
    import test_compare as tc
    from cwn_compare import days
    a, b = str(tmp_path / "a.xlsx"), str(tmp_path / "b.xlsx")
    tc.make(a, tc.BTN_ORIG, tc.VIC_ORIG)
    tc.make_multi_day(b)
    here = {p: days.read_days(p) for p in (a, b)}
    monkeypatch.setattr(days, "LARGE_CWN", 1)
    found = days.read_days_cached([a, b], {})
    assert {p: (v[1], v[2]) for p, v in found.items()} == {p: (list(d), assumed) for p, (d, assumed) in here.items()}
    assert all(v[0] == os.path.getmtime(p) for p, v in found.items())


# --------------------------------------------------------------------------- 4. the built-in rule set's summary file
def test_rebuilt_builtin_rule_set_has_its_summary_file(tmp_path, monkeypatch):
    import json
    import test_timetable as tt
    from rstools import rules
    gz, info = str(tmp_path / "s4.json.gz"), str(tmp_path / "s4.info.json")
    monkeypatch.setattr(rules, "BUILT_IN_S4_FILE", gz)
    monkeypatch.setattr(rules, "BUILT_IN_S4_INFO", info)
    rules._builtin_cache.clear()
    old, new = str(tmp_path / "s4_old.pdf"), str(tmp_path / "s4_new.pdf")
    tt.write_s4_pdf(old, tt.S4_ROWS)
    tt.write_s4_pdf(new, tt.S4_ROWS_NEW)
    summary = rules.build_builtin_set([old, new], out=gz, log=lambda m: None)
    with open(info, encoding="utf-8") as fh:
        stored = json.load(fh)
    assert stored == {"gz_size": os.path.getsize(gz), "info": summary, "files": ["s4_old.pdf", "s4_new.pdf"]}
    assert summary["possessions"] == 4 and summary["sections"] == 3
    assert summary["from"] == "2026-12-13" and summary["to"] == "2027-02-14"
    assert rules._builtin_summary() == stored                       # the fast path accepts it
    built = rules._builtin_info()
    assert built["name"] == rules.BUILT_IN_S4 and built["files"] == ["s4_old.pdf", "s4_new.pdf"]
    assert (built["from"], built["to"], built["possessions"]) == ("2026-12-13", "2027-02-14", 4)
    sets = rules.list_sets()
    assert [s["name"] for s in sets] == [rules.BUILT_IN_S4] and sets[0]["built_in"] and sets[0]["active"]
    from datetime import date
    line, stale = rules.in_use(date(2026, 12, 20))
    assert rules.BUILT_IN_S4 in line and not stale                  # within the rules' dates
    assert rules.in_use(date(2027, 3, 1))[1]                        # the dates ended in February 2027
    with open(gz, "ab") as fh:
        fh.write(b"x")                                              # no longer the file the summary describes
    assert rules._builtin_summary() is None


def test_summary_file_sits_beside_any_output_name(tmp_path):
    import test_timetable as tt
    from rstools import rules
    pdf = str(tmp_path / "a.pdf")
    tt.write_s4_pdf(pdf, tt.S4_ROWS)
    rules.build_builtin_set([pdf], out=str(tmp_path / "custom.bin"), log=lambda m: None)
    assert (tmp_path / "custom.bin.info.json").exists()
    assert rules.BUILT_IN_S4_INFO == rules.BUILT_IN_S4_FILE.replace(".json.gz", ".info.json")   # the shipped pair


# --------------------------------------------------------------------------- 5. Section 4 check: cached XML
def test_repeated_section4_checks_read_the_xml_once(tmp_path, monkeypatch):
    import openpyxl
    import test_timetable as tt
    from rstools import filecache, stationbook as SB
    from rstools.timetable import section4 as S4
    xml, pdf = str(tmp_path / "plan.xml"), str(tmp_path / "s4.pdf")
    tt.write_s4_xml(xml)
    tt.write_s4_pdf(pdf, tt.S4_ROWS)
    filecache.clear()
    reads = []
    real = SB.read_plan
    monkeypatch.setattr(SB, "read_plan", lambda path, *rest: reads.append(path) or real(path, *rest))

    def run(name):
        path, res, st, start = S4.run_check(xml, [pdf], str(tmp_path), name)
        sheets = {ws.title: [[c.value for c in row] for row in ws.iter_rows()]
                  for ws in openpyxl.load_workbook(path).worksheets}
        clashes = [(c.possession.number, c.train, c.day, c.at_a, c.at_b) for c in res.clashes]
        return clashes, res.trains, start, sheets
    first, second = run("first"), run("second")
    assert len(reads) == 1                                          # the second check reused the plan
    assert first == second and first[0]                             # identical output, and it found clashes
    with open(xml, "a", encoding="utf-8") as fh:
        fh.write("<!-- the timetable was saved again -->")
    run("third")
    assert len(reads) == 2                                          # a changed file is read again


def test_section4_check_reports_a_cut_off_xml_every_time(tmp_path, monkeypatch):
    import test_timetable as tt
    from rstools import filecache, stationbook as SB
    from rstools.timetable import section4 as S4
    xml, pdf = str(tmp_path / "plan.xml"), str(tmp_path / "s4.pdf")
    tt.write_s4_xml(xml)
    tt.write_s4_pdf(pdf, tt.S4_ROWS)
    data = Path(xml).read_bytes()
    with open(xml, "wb") as fh:
        fh.write(data[: len(data) // 2])
    filecache.clear()
    reads = []
    real = SB.read_plan
    monkeypatch.setattr(SB, "read_plan", lambda path, *rest: reads.append(path) or real(path, *rest))
    for _ in range(2):
        with pytest.raises(S4.Section4Error, match="could not be read"):
            S4.run_check(xml, [pdf], str(tmp_path), "cut")
    assert len(reads) == 2 and filecache.get(*filecache.key_of(SB.plan_of, xml)) is None   # failed: never kept


# --------------------------------------------------------------------------- 6. reorder flag checks
FLAGS = ("--merge", "--merge-diagrams", "--merge-berths", "--merge-berth-diagrams")


def _combo_valid(merge, diagrams, berths, berth_diagrams):
    return (berths or not berth_diagrams) and (merge or not (diagrams or berths))


def _reorder(monkeypatch, *flags):
    import TrainPlanningTools as cli
    seen = []
    monkeypatch.setattr("cwn_compare.reorder.reorder_cwn",
                        lambda path, out, name, by_time, **kw: seen.append(kw) or {"trains": 0})
    out, code = io.StringIO(), None
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            cli.reorder_cli(["missing.xlsx", *flags])               # the file need not exist: flags are checked first
        except SystemExit as exc:
            code = exc.code
    return seen, code, out.getvalue()


def test_every_reorder_flag_combination(monkeypatch):
    from cwn_compare.reorder import MergeRules
    valid = invalid = 0
    for combo in itertools.product((False, True), repeat=4):
        flags = [f for f, on in zip(FLAGS, combo) if on]
        seen, code, text = _reorder(monkeypatch, *flags)
        if _combo_valid(*combo):
            valid += 1
            merge, diagrams, berths, berth_diagrams = combo
            assert code is None and len(seen) == 1, flags
            assert seen[0]["merge"] is merge
            assert seen[0]["rules"] == MergeRules(diagrams, berths, berths and berth_diagrams)
        else:
            invalid += 1
            assert code == 2 and seen == [] and "error: --merge-" in text, (flags, text)     # a usage error
            wanted = "--merge-berths" if combo[3] and not combo[2] else "go with --merge"
            assert wanted in text, (flags, text)
    assert (valid, invalid) == (7, 9)


def test_reorder_flag_check_raises_instead_of_exiting():
    import argparse
    from rstools.commands import cwn as cli
    from cwn_compare.reorder import ReorderError
    ns = lambda **kw: argparse.Namespace(**dict(dict(merge=False, merge_diagrams=False, merge_berths=False,
                                                    merge_berth_diagrams=False), **kw))
    cli._reorder_flags(ns())
    cli._reorder_flags(ns(merge=True, merge_berths=True, merge_berth_diagrams=True))
    with pytest.raises(ReorderError, match="--merge-berths"):
        cli._reorder_flags(ns(merge=True, merge_berth_diagrams=True))
    with pytest.raises(ReorderError, match="--merge-berths"):                       # the more specific message first
        cli._reorder_flags(ns(merge_berth_diagrams=True))
    with pytest.raises(ReorderError, match="go with --merge"):
        cli._reorder_flags(ns(merge_diagrams=True))


# --------------------------------------------------------------------------- 7. updater: where downloads are saved
def _release(version="9.9.9", **kw):
    from rstools import updater
    base = dict(version=version, tag="v" + version, notes="", page="", asset_api="https://api/asset", asset_size=0,
                digest="")
    return updater.Release(**dict(base, **kw))


def test_download_target_uses_the_real_downloads_folder(tmp_path, monkeypatch, real_downloads_dir):
    from rstools import updater
    home = tmp_path / "home"
    (home / "Downloads").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    if os.name != "nt":                                             # (Windows asks the shell, not HOME)
        assert real_downloads_dir() == str(home / "Downloads")
    monkeypatch.setattr("rstools.fsutil.downloads_dir", lambda: str(home / "Downloads"))
    monkeypatch.setattr(updater, "running_exe", lambda: None)
    assert updater.download_target(_release()) == str(home / "Downloads" / "TrainPlanningTools-9.9.9.zip")
    assert updater.download_target(_release("")).endswith("TrainPlanningTools-latest.zip")
    moved = tmp_path / "D" / "My Downloads"                         # IT redirected the folder
    moved.mkdir(parents=True)
    monkeypatch.setattr("rstools.fsutil.downloads_dir", lambda: str(moved))
    assert updater.download_target(_release()) == str(moved / "TrainPlanningTools-9.9.9.zip")


def test_an_update_in_place_is_unpacked_beside_the_app(tmp_path, monkeypatch):
    from rstools import updater
    exe = str(tmp_path / "TrainPlanningTools.exe")
    monkeypatch.setattr(updater, "running_exe", lambda: exe)
    monkeypatch.setattr(updater, "can_replace_in_place", lambda: True)
    monkeypatch.setattr("rstools.fsutil.downloads_dir", lambda: pytest.fail("Downloads is not used in place"))
    assert updater.download_target(_release()) == str(tmp_path / "TrainPlanningTools-update")


# --------------------------------------------------------------------------- 8. updater downloads and installs
class Stream:
    """A download body: chunks, then (optionally) an error, as a network connection might."""

    def __init__(self, chunks, then=None):
        self.chunks, self.then = list(chunks), then

    def read(self, n=-1):
        if self.chunks:
            return self.chunks.pop(0)
        if self.then is not None:
            raise self.then
        return b""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def serve(monkeypatch, stream=None, error=None):

    class Opener:
        def open(self, req, timeout=None):
            if error is not None:
                raise error
            return stream
    monkeypatch.setattr(urllib.request, "build_opener", lambda *a: Opener())


def sha(data):
    import hashlib
    return hashlib.sha256(data).hexdigest()


def test_interrupted_and_short_downloads_leave_nothing_behind(tmp_path, monkeypatch):
    from rstools import updater
    dest = tmp_path / "TrainPlanningTools-9.9.9.zip"
    dest.write_bytes(b"previous download")
    body = b"PK" + b"\0" * 5000
    serve(monkeypatch, Stream([body[:2000]], then=ConnectionResetError("reset by peer")))
    with pytest.raises(updater.UpdateError, match="download failed"):
        updater.download(_release(asset_size=len(body), digest="sha256:" + sha(body)), str(dest))
    assert sorted(os.listdir(tmp_path)) == [dest.name] and dest.read_bytes() == b"previous download"
    serve(monkeypatch, Stream([body[:3000]]))                          # the connection simply ends early
    with pytest.raises(updater.UpdateError, match="incomplete"):
        updater.download(_release(asset_size=len(body), digest="sha256:" + sha(body)), str(dest))
    assert sorted(os.listdir(tmp_path)) == [dest.name] and dest.read_bytes() == b"previous download"


def test_checksums_must_be_valid_and_match(tmp_path, monkeypatch):
    from rstools import updater
    from test_install import app_zip
    body = app_zip()
    good, notes = sha(body), f"Checked with SHA-256 {sha(body).upper()} for IT"
    dest = str(tmp_path / "new.zip")
    cases = [("", "", "no checksum"), ("sha256:abc", "", "no checksum"), ("md5:" + "a" * 32, "", "no checksum"),
             ("sha256:" + "z" * 64, "", "no checksum"), ("sha256:" + "0" * 64, notes, "did not match"),   # digest wins
             ("sha256:" + "f" * 63, "SHA-256 " + "e" * 64, "did not match")]
    for digest, text, says in cases:
        serve(monkeypatch, Stream([body]))
        with pytest.raises(updater.UpdateError, match=says):
            updater.download(_release(asset_size=len(body), digest=digest, notes=text), dest)
        assert os.listdir(tmp_path) == [], (digest, text)
    for digest, text in (("sha256:" + good.upper(), ""), ("sha256:short", notes), ("", notes)):    # accepted forms
        serve(monkeypatch, Stream([body]))
        assert updater.download(_release(asset_size=len(body), digest=digest, notes=text), dest) == dest
        os.remove(dest)


def test_downloads_that_are_not_a_whole_copy_of_the_app_are_refused(tmp_path, monkeypatch):
    from rstools import updater
    from test_install import app_zip
    zipped = str(tmp_path / "new.zip")                               # saved in Downloads
    for body in (b"", b"M", b"<html>Not found</html>", b'{"message": "Bad credentials"}', b"MZ program"):
        serve(monkeypatch, Stream([body] if body else []))
        with pytest.raises(updater.UpdateError, match="not a readable zip"):
            updater.download(_release(asset_size=len(body), digest="sha256:" + sha(body)), zipped)
        assert os.listdir(tmp_path) == [], body
    staging = str(tmp_path / "TrainPlanningTools-update")            # unpacked beside the app
    for body, says in ((b"<html>Not found</html>", "not a readable zip"),
                       (app_zip(leave_out=["TrainPlanningTools.exe"]), "not a whole copy"),
                       (app_zip(extra={"Train Planning Tools/../evil.exe": b"x"}), "unsafe name")):
        serve(monkeypatch, Stream([body]))
        with pytest.raises(updater.UpdateError, match=says):
            updater.download(_release(asset_size=len(body), digest="sha256:" + sha(body)), staging)
        assert os.listdir(tmp_path) == [], says
    body = app_zip()
    serve(monkeypatch, Stream([body]))
    assert updater.download(_release(asset_size=len(body), digest="sha256:" + sha(body)), staging) == staging
    assert os.listdir(tmp_path) == ["TrainPlanningTools-update"]     # the zip itself is not kept
    assert (tmp_path / "TrainPlanningTools-update" / "TrainPlanningTools.exe").read_bytes() == b"exe new"


def _copy_at(monkeypatch, folder, shared=False, writable=True):
    """The folder app running from `folder`, on a network share or not, its folder writable or not."""
    from rstools import branding, fsutil, install, updater
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(updater, "running_exe", lambda: os.path.join(folder, "TrainPlanningTools.exe"))
    monkeypatch.setattr(install, "is_folder_app", lambda: True)
    monkeypatch.setattr(fsutil, "is_network_path", lambda p: shared and os.path.abspath(p).startswith(folder))

    def write_test(path):
        assert not shared, "no test file is written on a share"
        return writable
    monkeypatch.setattr(branding, "_writable", write_test)


def test_a_copy_on_a_network_share_is_never_updated_in_place(tmp_path, monkeypatch):
    """Audit 4: a copy run from a team share the user could write to was updated in place, renaming the app's parts
    under colleagues still running it on other PCs (which this PC cannot see). Now its update is saved to Downloads,
    with the same size and checksum checks, for whoever looks after the shared copy."""
    from rstools import install, updater
    from test_install import app_zip
    share, downloads = str(tmp_path / "share" / "Train Planning Tools"), tmp_path / "Downloads"
    downloads.mkdir()
    _copy_at(monkeypatch, share, shared=True)
    monkeypatch.setattr("rstools.fsutil.downloads_dir", lambda: str(downloads))
    assert updater.on_network_share() and not updater.can_replace_in_place()
    plan = updater.install_plan()
    assert plan.shared and not plan.in_place and plan.button == "Save to Downloads"
    assert "network share, where colleagues may be using it" in plan.how
    target = updater.download_target(_release())
    assert target == str(downloads / "TrainPlanningTools-9.9.9.zip")
    said = plan.saved(target)
    assert target in said and "whoever looks after the shared copy" in said and "nobody has the app open" in said

    body = app_zip()                                                   # the zip's checks are kept
    serve(monkeypatch, Stream([body]))
    with pytest.raises(updater.UpdateError, match="did not match"):
        updater.download(_release(asset_size=len(body), digest="sha256:" + "0" * 64), target)
    serve(monkeypatch, Stream([body]))
    with pytest.raises(updater.UpdateError, match="larger than expected"):
        updater.download(_release(asset_size=10, digest="sha256:" + sha(body)), target)
    assert os.listdir(downloads) == []
    serve(monkeypatch, Stream([body]))
    assert updater.download(_release(asset_size=len(body), digest="sha256:" + sha(body)), target) == target

    monkeypatch.setattr(install, "swap", lambda *a: pytest.fail("a copy on a share is never swapped"))
    with pytest.raises(updater.UpdateError, match="network share"):    # and a last check before any rename
        updater.install_and_restart(str(tmp_path / "TrainPlanningTools-update"))


def test_how_a_copy_takes_an_update(tmp_path, monkeypatch):
    """A local copy the user can write to updates in place; one they cannot (or a run from source) saves the zip to
    Downloads, saying why."""
    from rstools import updater
    _copy_at(monkeypatch, str(tmp_path / "local"))
    plan = updater.install_plan()
    assert plan.in_place and not plan.shared and plan.button == "Download and install"
    assert not updater.on_network_share() and "closes, updates and opens again" in plan.how
    _copy_at(monkeypatch, str(tmp_path / "local"), writable=False)
    plan = updater.install_plan()
    assert not plan.in_place and not plan.shared and plan.button == "Save to Downloads"
    assert "cannot be updated where it is" in plan.how and "TrainPlanningTools-data" in plan.saved("x.zip")
    monkeypatch.setattr(updater, "running_exe", lambda: None)
    assert not updater.on_network_share() and not updater.install_plan().in_place


def test_a_download_redirected_to_plain_http_is_refused(tmp_path, monkeypatch):
    from rstools import updater
    headers = Message()
    headers["Location"] = "http://downloads.example/exe"
    serve(monkeypatch, error=urllib.error.HTTPError("https://api/asset", 302, "Found", headers, None))
    with pytest.raises(updater.UpdateError, match="not secure"):
        updater.download(_release(asset_size=10, digest="sha256:" + "0" * 64), str(tmp_path / "new.exe"))
    assert os.listdir(tmp_path) == []
    serve(monkeypatch, error=urllib.error.HTTPError("https://api/asset", 500, "Server Error", Message(), None))
    with pytest.raises(updater.UpdateError, match="download failed"):
        updater.download(_release(asset_size=10, digest="sha256:" + "0" * 64), str(tmp_path / "new.exe"))
    assert os.listdir(tmp_path) == []


def test_the_size_github_states_is_capped_by_the_file_limits(tmp_path, monkeypatch):
    """A reply claiming a huge download is refused before anything is downloaded, and a download is never let grow
    past the File limits whatever size GitHub states."""
    from rstools import limits, updater
    monkeypatch.setattr(limits, "_cache", {**limits.DEFAULTS, "UPDATE_MAX_BYTES": 1000})
    serve(monkeypatch, error=AssertionError("nothing is asked for"))
    with pytest.raises(updater.UpdateError, match="larger than the .* the File limits allow"):
        updater.download(_release(asset_size=50 * 1024 ** 3, digest="sha256:" + "0" * 64), str(tmp_path / "a.zip"))
    assert os.listdir(tmp_path) == []
    serve(monkeypatch, Stream([b"x" * 600, b"x" * 600]))                 # (no size stated: the limit alone)
    with pytest.raises(updater.UpdateError, match="larger than expected"):
        updater.download(_release(asset_size=0, digest="sha256:" + "0" * 64), str(tmp_path / "a.zip"))
    assert os.listdir(tmp_path) == []


def test_the_access_token_is_never_carried_on_to_a_redirect():
    """urllib copies a request's ordinary headers onto the request a redirect makes: the token is kept to the
    address it was meant for."""
    from rstools import updater
    req = updater._request(updater.API, "secret-token")
    assert req.unredirected_hdrs.get("Authorization") == "Bearer secret-token"
    assert "Authorization" not in req.headers and "secret-token" not in str(req.headers)


def test_unexpected_release_replies_become_update_errors(monkeypatch):
    import json
    from rstools import updater

    class Reply(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def reply(payload):
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: Reply(data))
    exe = updater.ASSET
    for payload, says in (({"tag_name": "v1", "assets": []}, "no TrainPlanningTools-portable.zip"),
                          ({"tag_name": "v1", "assets": [{"name": "TrainPlanningTools.exe", "url": "u"}]},
                           "no TrainPlanningTools-portable.zip"),
                          ({"tag_name": "v1", "assets": None}, "could not be read"),
                          ({"tag_name": "v1", "assets": [{"name": exe}]}, "could not be read"),
                          ({"tag_name": "v1", "assets": [{"name": exe, "url": updater.ASSET_API + "1", "size": "x"}]},
                           "could not be read"),
                          # the access token is sent to the asset address: never to another host (LOW-36)
                          ({"tag_name": "v1", "assets": [{"name": exe, "url": "https://evil.example/a", "size": 5}]},
                           "outside this app's releases"),
                          ({"tag_name": "v1", "assets": [{"name": exe, "size": 5,
                                                          "url": "https://api.github.com/repos/other/repo/releases/assets/1"}]},
                           "outside this app's releases"),
                          (b"<html>Service unavailable</html>", "Could not reach GitHub"),
                          ([], "could not be read")):
        reply(payload)
        with pytest.raises(updater.UpdateError, match=says):
            updater.latest_release()
    good = {"tag_name": "v2.0.1", "body": "notes", "html_url": "page",
            "assets": [{"name": exe, "url": updater.ASSET_API + "7", "size": 5, "digest": "sha256:" + "a" * 64}]}
    reply(good)
    rel = updater.latest_release()
    assert (rel.version, rel.asset_size, rel.asset_api) == ("2.0.1", 5, updater.ASSET_API + "7")
    for code, says in ((404, "did not allow access"), (403, "did not allow access"), (500, "HTTP 500")):
        def boom(*a, code=code, **k):
            raise urllib.error.HTTPError("u", code, "x", Message(), None)
        monkeypatch.setattr(urllib.request, "urlopen", boom)
        with pytest.raises(updater.UpdateError, match=says):
            updater.latest_release()
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda *a, **k: (_ for _ in ()).throw(urllib.error.URLError("offline")))
    with pytest.raises(updater.UpdateError, match="Could not reach GitHub"):
        updater.latest_release()


@pytest.fixture
def install(tmp_path, monkeypatch):
    """The folder app 'installed' and a downloaded update unpacked beside it, with starting programs and the Windows
    check mocked: (exe, staging, started, icons, scripts)."""
    from rstools import updater
    from test_install import app_zip, installed
    installed(str(tmp_path))
    z = tmp_path / "rel.zip"
    z.write_bytes(app_zip())
    from rstools import install as inst
    staging = tmp_path / inst.STAGING
    inst.unpack(str(z), str(staging))
    z.unlink()
    exe = tmp_path / "TrainPlanningTools.exe"
    started, icons, scripts = [], [], []
    monkeypatch.setattr(updater, "running_exe", lambda: str(exe))
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(updater.subprocess, "Popen", lambda *a, **k: started.append(a[0]))
    monkeypatch.setattr(updater, "refresh_icons", lambda e=None: icons.append(e))
    monkeypatch.setattr(updater, "_install_with_script", lambda n, e: scripts.append((n, e)))
    return exe, staging, started, icons, scripts


def test_install_puts_the_new_version_in_place_and_starts_it(install):
    from rstools import updater
    exe, staging, started, icons, scripts = install
    (exe.parent / (exe.name + ".old")).write_bytes(b"left from an earlier update")
    updater.install_and_restart(str(staging))
    assert exe.read_bytes() == b"exe new" and (exe.parent / (exe.name + ".old")).read_bytes() == b"exe old"
    assert (exe.parent / "TrainPlanningTools-app" / "python315.dll").read_bytes() == b"dll new"
    assert (exe.parent / "TrainPlanningTools-data" / "settings.json").read_text() == "{}"      # never touched
    assert not staging.exists() and started == [[str(exe)]] and scripts == []
    assert icons == []              # the new version refreshes the icons when it starts: nothing runs after the swap


class _Exited(Exception):
    pass


def test_install_after_close_swaps_starts_and_ends_the_old_process_at_once(install, monkeypatch):
    """Once the new version is in place, the old process must run nothing more: a module loaded then is read from
    the new version's files (with the old one-file exe that gave 'Error -3 while decompressing data')."""
    from rstools import updater
    exe, staging, started, icons, scripts = install
    codes = []

    def exit_now(code):
        codes.append(code)
        raise _Exited
    monkeypatch.setattr(updater.os, "_exit", exit_now)
    with pytest.raises(_Exited):
        updater.install_after_close(str(staging))
    assert exe.read_bytes() == b"exe new" and started == [[str(exe)]] and codes == [0]


def test_install_after_close_that_fails_keeps_the_current_version_and_does_not_exit(install, monkeypatch):
    from rstools import updater
    exe, staging, started, icons, scripts = install
    monkeypatch.setattr(updater.os, "_exit", lambda code: (_ for _ in ()).throw(AssertionError("exited")))
    (staging / "TrainPlanningTools.exe").unlink()                       # the unpacked update went missing
    with pytest.raises(updater.UpdateError, match="no longer there"):
        updater.install_after_close(str(staging))
    assert exe.read_bytes() == b"exe old" and started == []


def test_when_windows_refuses_a_rename_the_script_takes_over(install, monkeypatch):
    """A file in the app folder still open (antivirus, say): every rename already made is undone and a script does
    the swap once the app has ended."""
    from rstools import install as inst
    from rstools import updater
    exe, staging, started, icons, scripts = install
    real = os.rename

    def refuses(src, dst):
        if os.path.basename(src) == "TrainPlanningTools.exe" and os.path.dirname(src) == str(exe.parent):
            raise PermissionError("in use")
        return real(src, dst)
    monkeypatch.setattr(inst.os, "rename", refuses)
    updater.install_and_restart(str(staging))
    assert scripts == [(str(staging), str(exe.parent))] and started == []
    assert exe.read_bytes() == b"exe old" and (exe.parent / "TrainPlanningTools-app" / "python315.dll").read_bytes() \
        == b"dll old" and (staging / "TrainPlanningTools.exe").read_bytes() == b"exe new"


def test_the_update_script_swaps_each_part_after_the_app_has_ended(install, monkeypatch, tmp_path):
    from rstools import updater
    exe, staging, *_ = install
    monkeypatch.undo()                                                   # the real script, not the mock
    launched = []
    monkeypatch.setattr(updater.subprocess, "Popen", lambda argv, **k: launched.append(argv))
    script_path = str(tmp_path / "s.cmd")
    monkeypatch.setattr(updater.tempfile, "mkstemp",
                        lambda **k: (os.open(script_path, os.O_CREAT | os.O_WRONLY), script_path))
    updater._install_with_script(str(staging), str(exe.parent))
    script = (tmp_path / "s.cmd").read_text(encoding="oem")           # the code page cmd reads a batch file in
    root = str(exe.parent)
    for part in ("TrainPlanningTools-app", "TrainPlanningTools.exe", "README.md"):
        assert f'move /y "{root}\\{part}" "{root}\\{part}.old"' in script
        assert f'move /y "{staging}\\{part}" "{root}\\{part}"' in script
    assert script.index("TrainPlanningTools-app.old") < script.index('start ""')
    assert f'"%SystemRoot%\\System32\\tasklist.exe" /FI "PID eq {os.getpid()}"' in script     # Windows' own tools,
    assert '| "%SystemRoot%\\System32\\find.exe"' in script         # never another 'find' on PATH (Git's)
    cmd = os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "System32", "cmd.exe")
    assert launched == [f'"{cmd}" /d /s /c ""{tmp_path / "s.cmd"}""']   # (cmd by its full path; no AutoRun)
    assert script.splitlines()[1] == "setlocal DisableDelayedExpansion"
    raw = (tmp_path / "s.cmd").read_bytes()
    assert b"\r\n" in raw and b"\r\r\n" not in raw                 # each line ends CR LF once


_POPEN = subprocess.Popen          # the real one: the install fixture mocks subprocess.Popen for the updater


def _run_update_script(updater, monkeypatch, tmp_path, staging, root, tries, cmd=("cmd.exe", "/c")):
    """Write the real update script for an app that has already ended, with its 'start' lines recorded in a log
    in place of starting the app, and run it to the end."""
    hidden = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    gone = _POPEN(["cmd.exe", "/c", "exit"], creationflags=hidden)       # (Popen itself is mocked below)
    gone.wait()
    written = []
    monkeypatch.setattr(updater.subprocess, "Popen", lambda line, **k: written.append(line.split('""')[1]))
    updater._install_with_script(str(staging), str(root), pid=gone.pid, tries=tries)
    log = tmp_path / "started.log"
    with open(written[0], encoding="oem", newline="") as fh:
        script = fh.read()
    script = re.sub(r'start "" ("[^"]*")', lambda m: f'echo {m.group(1)}>>"{log}"', script)
    script = script.replace(":again\r\n", f':again\r\necho retry>>"{tmp_path / "retries.log"}"\r\n')
    with open(written[0], "w", encoding="oem", newline="") as fh:
        fh.write(script)
    _POPEN([*cmd, written[0]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
           creationflags=hidden).wait(120)
    return log.read_text(encoding="oem").split() if log.exists() else []


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="cmd.exe")
def test_the_update_script_tries_a_locked_part_again_and_moves_nothing_twice(install, monkeypatch, tmp_path):
    """The CLI exe is held open for the first tries: the app folder is moved once, the script tries the CLI again
    until it is free (never moving the app folder a second time, which would put the new one aside as '.old'),
    and the new version is then in place and started."""
    import threading

    from rstools import updater
    exe, staging, *_ = install
    monkeypatch.undo()
    root = exe.parent
    held = open(root / "TrainPlanningTools-cli.exe", "rb")
    threading.Timer(2.5, held.close).start()
    try:
        started = _run_update_script(updater, monkeypatch, tmp_path, staging, root, tries=30)
    finally:
        held.close()
    assert started == [f'"{exe}"']
    assert (tmp_path / "retries.log").read_text().split().count("retry") >= 1     # it did try again
    assert exe.read_bytes() == b"exe new" and (root / "TrainPlanningTools-cli.exe").read_bytes() == b"cli new"
    assert (root / "TrainPlanningTools-app" / "python315.dll").read_bytes() == b"dll new"
    assert (root / "TrainPlanningTools-app.old" / "python315.dll").read_bytes() == b"dll old"
    assert not staging.exists()


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="cmd.exe")
def test_the_update_script_works_in_a_folder_named_with_marks_cmd_reads(monkeypatch, tmp_path):
    """A folder named with '!', '%', '&' (and an accent where the console's code page has it) is still updated,
    even where delayed expansion is switched on for cmd in the registry (run here with /v:on): '!x!' was read as a
    variable and every move failed."""
    from test_install import app_zip, installed

    from rstools import install as inst
    from rstools import updater
    name = "Tools!x!y & 50%"
    try:
        name += " café" if "café".encode("oem") else ""
    except (UnicodeError, LookupError):
        pass
    root = tmp_path / name
    installed(str(root))
    z = tmp_path / "rel.zip"
    z.write_bytes(app_zip())
    staging = root / inst.STAGING
    inst.unpack(str(z), str(staging))
    _run_update_script(updater, monkeypatch, tmp_path, staging, root, tries=2, cmd=("cmd.exe", "/v:on", "/d", "/c"))
    assert (root / "TrainPlanningTools.exe").read_bytes() == b"exe new" and not staging.exists()
    assert (root / "TrainPlanningTools-app" / "python315.dll").read_bytes() == b"dll new"
    assert (tmp_path / "started.log").read_text(encoding="oem").strip() == f'"{root / "TrainPlanningTools.exe"}"'


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="cmd.exe")
def test_an_update_script_that_gives_up_puts_the_old_version_back(install, monkeypatch, tmp_path):
    from rstools import updater
    exe, staging, *_ = install
    monkeypatch.undo()
    root = exe.parent
    with open(root / "TrainPlanningTools-cli.exe", "rb"):                 # held for the whole run
        started = _run_update_script(updater, monkeypatch, tmp_path, staging, root, tries=2)
    assert started == [f'"{exe}"']                                       # the version in use is started again
    assert exe.read_bytes() == b"exe old" and (root / "TrainPlanningTools-cli.exe").read_bytes() == b"cli old"
    assert (root / "TrainPlanningTools-app" / "python315.dll").read_bytes() == b"dll old"
    assert (staging / "TrainPlanningTools-app" / "python315.dll").read_bytes() == b"dll new"   # kept to try again
    assert (staging / "TrainPlanningTools.exe").read_bytes() == b"exe new"
    assert not (root / "TrainPlanningTools-app.old").exists()


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="cmd.exe")
def test_an_old_copy_that_cannot_be_removed_is_never_moved_into(install, monkeypatch, tmp_path):
    """An app folder left from an earlier update ('.old') with a file in it still open: 'move' would put the app
    folder inside it and say it worked. The script waits for it instead, and gives up with nothing moved."""
    from rstools import updater
    exe, staging, *_ = install
    monkeypatch.undo()
    root = exe.parent
    old = root / "TrainPlanningTools-app.old"
    old.mkdir()
    (old / "held.dll").write_bytes(b"x")
    with open(old / "held.dll", "rb"):
        started = _run_update_script(updater, monkeypatch, tmp_path, staging, root, tries=2)
    assert started == [f'"{exe}"']
    assert (root / "TrainPlanningTools-app" / "python315.dll").read_bytes() == b"dll old"
    assert not (old / "TrainPlanningTools-app").exists() and exe.read_bytes() == b"exe old"


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="Windows processes")
def test_an_update_waits_while_another_copy_runs_from_the_folder(install, tmp_path):
    """Another copy of the app open from the same folder (here a copy of Windows' ping named as the app's exe)
    stops the update before anything moves, and says so. The app's own helper processes do not count."""
    import shutil

    from rstools import install as inst
    from rstools import updater
    exe, staging, started, icons, scripts = install
    other = tmp_path / "other"
    other.mkdir()
    ping = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "PING.EXE")
    copy = exe.parent / "TrainPlanningTools-cli.exe"
    copy.unlink()
    shutil.copy(ping, copy)
    shutil.copy(ping, other / "TrainPlanningTools-cli.exe")
    hidden = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    own = _POPEN([str(copy), "-n", "30", "127.0.0.1"], stdout=subprocess.DEVNULL, creationflags=hidden)
    # the others are started by a helper that ends at once, so this process is not their parent (the app's own
    # helper processes, started from its exe, are not other copies)
    starter = ("import subprocess, sys; print(*(subprocess.Popen([p, '-n', '30', '127.0.0.1'], "
               "stdout=subprocess.DEVNULL, creationflags=0x08000000).pid for p in sys.argv[1:]))")
    helper = _POPEN([sys.executable, "-c", starter, str(copy), str(other / "TrainPlanningTools-cli.exe")],
                    stdout=subprocess.PIPE, creationflags=hidden, text=True)
    pids = [int(p) for p in helper.communicate(timeout=30)[0].split()]
    try:
        assert inst.others_running(str(exe.parent)) == 1     # not its own helper, nor the one in another folder
        with pytest.raises(updater.UpdateError, match="Another copy of the app is open from this folder"):
            updater.install_and_restart(str(staging))
        assert exe.read_bytes() == b"exe old" and started == [] and scripts == []
    finally:
        own.kill()
        own.wait()
        for pid in pids:
            with contextlib.suppress(OSError):
                os.kill(pid, 9)                               # (TerminateProcess)
    for _ in range(50):                                        # (a process ended goes from the list a moment later)
        if inst.others_running(str(exe.parent)) == 0:
            break
        import time
        time.sleep(0.05)
    assert inst.others_running(str(exe.parent)) == 0


def test_a_new_version_that_cannot_be_started_is_still_reported_in_place(install, monkeypatch):
    from rstools import updater
    exe, staging, *_ = install
    monkeypatch.setattr(updater.subprocess, "Popen", lambda *a, **k: (_ for _ in ()).throw(OSError("refused")))
    with pytest.raises(updater.UpdateInPlace, match="in place but could not be started"):
        updater.install_and_restart(str(staging))
    assert exe.read_bytes() == b"exe new"


def test_install_only_works_for_the_windows_app(install, monkeypatch):
    from rstools import updater
    exe, staging, *_ = install
    monkeypatch.setattr(sys, "platform", "linux")
    with pytest.raises(updater.UpdateError, match="only works for the Windows app"):
        updater.install_and_restart(str(staging))
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(updater, "running_exe", lambda: None)
    with pytest.raises(updater.UpdateError, match="only works for the Windows app"):
        updater.install_and_restart(str(staging))
    assert exe.read_bytes() == b"exe old"


# --------------------------------------------------------------------------- 8. oversized and truncated inputs
def test_zip_limits_refuse_oversized_parts_before_unpacking(tmp_path, monkeypatch):
    from rstools import fsutil
    set_limits(monkeypatch, ZIP_PART_LIMIT=1000)
    p = make_zip(tmp_path / "x.zip", {"small.xml": b"<a/>", "big.xml": os.urandom(4000)})
    with zipfile.ZipFile(p) as z:
        assert fsutil.zip_read(z, "small.xml") == b"<a/>"
        with pytest.raises(fsutil.UnsafeFileError, match="unrealistic size"):
            fsutil.zip_read(z, "big.xml")
        with pytest.raises(fsutil.UnsafeFileError):
            fsutil.check_zip(z)
        fsutil.check_zip(z, "small.xml")                                  # one part can be checked on its own
    with pytest.raises(fsutil.UnsafeFileError):
        fsutil.check_office_file(p)
    plain = tmp_path / "plain.xlsb"
    plain.write_bytes(b"not a zip at all")
    fsutil.check_office_file(str(plain))                                  # not a zip: left to the reader to report


def hostile_and_cut(tmp_path):
    """Each reader with its own file type, the exception it must raise, and a make-the-file function."""
    import test_compare as tc
    import test_statspack as ts
    import test_stationbook as tsb
    import test_timetable as tt
    from cwn_compare.loader import LoadError, load_any
    from rstools.berthing.layout import read_chart
    from rstools.berthing.xmlread import BerthingError, read_xml
    from rstools.stationbook import StationBookError, read_plan
    from rstools.statspack.attune import AttuneError, parse_attune_xml
    from rstools.statspack.compare import PackReadError, read_pack
    from rstools.statspack.trent import TrentFormatError, parse_vehicle_layout
    from rstools.timetable.parse import TimetableError, read_timetable
    from rstools.timetable.prints import PrintError, read_print
    from rstools.timetable.section4 import Section4Error, read_statement
    from rstools.timetable.tpr import TPRError, read_tpr
    from rstools.timetable.trainlist import TrainListError, read_train_list
    from openpyxl import Workbook

    def xlsx(path):
        tc.make(path, tc.BTN_ORIG, tc.VIC_ORIG)

    def docx(path):
        ts.write_docx(path, ts.plan_lines())
    import test_associations as ta
    import others_fixture as of
    from rstools.associations.find import AssociationsError, find
    from rstools.associations.tracker import TrackerError
    from rstools.associations.tracker import read as read_tracker
    from rstools.timetable import vpt
    from rstools.timetable.cif import CifError
    from rstools.timetable.cif import read_plan as read_cif
    return {
        "xml": (tsb.write_xml, ".xml", [("stationbook", read_plan, StationBookError),
                                        ("statspack", parse_attune_xml, AttuneError),
                                        ("berthing", read_xml, BerthingError),
                                        ("associations", find, AssociationsError)]),
        "xlsx": (xlsx, ".xlsx", [("CWN", load_any, LoadError), ("timetable", read_timetable, TimetableError),
                                 ("train list", read_train_list, TrainListError),
                                 ("berthing chart", read_chart, BerthingError),
                                 ("stats pack", read_pack, PackReadError),
                                 ("associations tracker", read_tracker, TrackerError)]),
        # audit 2 (TEST-52): the VPT and CIF readers (a cut-off text file may be read as far as it goes)
        "vpt": (ta.write_vpt, ".vpt", [("VPT", vpt.read_vpt, PrintError), ("VPT headers", vpt.headers, PrintError)]),
        "cif": (of.southeastern_cif, ".cif", [("CIF", read_cif, CifError)]),
        "docx": (docx, ".docx", [("TRENT print", parse_vehicle_layout, TrentFormatError),
                                 ("train print", read_print, PrintError)]),
        "pdf": (lambda p: tt.write_s4_pdf(p, tt.S4_ROWS, notes=tt.S4_NOTES), ".pdf",
                [("Section 4", lambda p: read_statement([p]), Section4Error),
                 ("TPR", lambda p: read_tpr([p]), TPRError), ("train print", read_print, PrintError)]),
    }, Workbook


def test_empty_files_are_reported_by_every_reader(tmp_path):
    kinds, _wb = hostile_and_cut(tmp_path)
    for kind, (_make, ext, readers) in kinds.items():
        empty = tmp_path / f"empty{ext}"
        empty.write_bytes(b"")
        for name, read, error in readers:
            with pytest.raises(error):
                read(str(empty))
            assert str(empty) not in {str(p) for p in tmp_path.iterdir() if p != empty}, (kind, name)
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(f"empty{ext}" for _m, ext, _r in kinds.values())


def test_cut_off_files_never_end_in_a_traceback(tmp_path):
    """A download or copy that stopped half way: XML, Excel and Word files are reported in the reader's own words;
    a cut-off PDF is either reported or read as far as it goes, and no reader writes anything."""
    kinds, _wb = hostile_and_cut(tmp_path)
    for kind, (make, ext, readers) in kinds.items():
        whole = tmp_path / f"whole{ext}"
        make(str(whole))
        cut = tmp_path / f"cut{ext}"
        cut.write_bytes(whole.read_bytes()[: whole.stat().st_size // 2])
        before = sorted(os.listdir(tmp_path))
        for name, read, error in readers:
            try:
                read(str(cut))
            except error as exc:
                assert str(exc), (kind, name)
            else:
                assert kind in ("pdf", "vpt", "cif"), f"{name} read a cut-off {kind} file without complaint"
        assert sorted(os.listdir(tmp_path)) == before, kind               # nothing was written or left behind


def test_oversized_archives_are_refused_by_every_zip_based_reader(tmp_path, monkeypatch):
    kinds, _wb = hostile_and_cut(tmp_path)
    set_limits(monkeypatch, ZIP_PART_LIMIT=1000)                          # a few KB stand in for hundreds of MB
    for kind in ("xlsx", "docx"):
        _make, ext, readers = kinds[kind]
        parts = {"[Content_Types].xml": "<Types/>", "xl/workbook.xml": os.urandom(4000),
                 "word/document.xml": os.urandom(4000)}
        path = make_zip(tmp_path / f"hostile{ext}", parts)
        for name, read, error in readers:
            with pytest.raises(error) as caught:
                read(path)
            assert "unrealistic size" in str(caught.value), (kind, name, str(caught.value))


def test_sheet_titles_are_valid_and_unique(tmp_path):
    import openpyxl
    from rstools.fsutil import sheet_title
    assert sheet_title("A/B [1]: x?") == "A-B (1). x"
    assert sheet_title("'") == "Sheet" and sheet_title("") == "Sheet"
    assert len(sheet_title("x" * 50)) == 31
    taken = ["Brighton", "brighton (2)"]
    assert sheet_title("BRIGHTON", taken) == "BRIGHTON (3)"
    long = "y" * 31
    assert len(sheet_title(long, [long])) == 31 and sheet_title(long, [long]) != long
    from rstools.stationbook import write_book
    path = str(tmp_path / "b.xlsx")
    write_book(path, [("East/West [TLGN] SX", []), ("East-West (TLGN) SX", [])], "head")
    names = openpyxl.load_workbook(path).sheetnames
    assert len(names) == len({n.lower() for n in names}) == 2
    from rstools.statspack.xlsxw import Workbook
    wb = Workbook()
    for n in ("Totals: A", "Totals. A"):
        wb.add(n, wb.new_sheet(), [], [])
    assert len({n.lower() for n, _x in wb.sheets}) == 2


# --------------------------------------------------------------------------- 9. central limits and XML guards
LOL = ('<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "aaaaaaaaaa">' + "".join(
    f'<!ENTITY {chr(98 + i)} "' + ("&" + chr(97 + i) + ";") * 10 + '">' for i in range(9)) + ']><l>&j;</l>')


def test_every_xml_reader_refuses_declarations_and_external_entities(tmp_path):
    """Billion laughs, an external SYSTEM entity, a DOCTYPE hidden behind a long comment, and a DOCTYPE in UTF-16:
    every Attune XML reader refuses them in its own words, before anything is expanded or fetched."""
    kinds, _wb = hostile_and_cut(tmp_path)
    secret = tmp_path / "secret.txt"
    secret.write_text("TOPSECRET")
    hostile = {
        "lol": LOL.encode(),
        "xxe": f'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x SYSTEM "file://{secret}">]><r>&x;</r>'.encode(),
        "long_prolog": b'<?xml version="1.0"?><!--' + b"x" * 70000 + b'--><!DOCTYPE r [<!ENTITY x "y">]><r>&x;</r>',
        "utf16": '﻿<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE r [<!ENTITY x "y">]><r>&x;</r>'.encode(
            "utf-16-le"),
        "behind_comment": b'<?xml version="1.0"?><!-- <a> --><!DOCTYPE r [<!ENTITY x "y">]><r>&x;</r>',
        "behind_pi": b'<?xml version="1.0"?><?note <a>?><!DOCTYPE r [<!ENTITY x "y">]><r>&x;</r>',
    }
    _make, _ext, readers = kinds["xml"]
    for label, data in hostile.items():
        path = tmp_path / f"{label}.xml"
        path.write_bytes(data)
        for name, read, error in readers:
            with pytest.raises(error) as caught:
                read(str(path))
            assert "TOPSECRET" not in str(caught.value), (label, name)
            assert label != "lol" or "declaration" in str(caught.value), (name, str(caught.value))


# every zip-based reader: the four that open Excel files through openpyxl rely on check_office_file (MED-34)
_DECL_CASES = [("xlsx", r) for r in ("CWN", "timetable", "train list", "berthing chart", "stats pack")] + [
    ("docx", r) for r in ("TRENT print", "train print")]


@pytest.mark.parametrize("part", ["main", "sheet"])
@pytest.mark.parametrize("kind,reader", _DECL_CASES)
def test_office_parts_with_declarations_are_refused(tmp_path, kind, reader, part):
    """A real (synthetic) Word or Excel file whose main XML part has had a DOCTYPE put in front of it is refused by
    every zip-based reader, in words that say why (not as a damaged file or one of the wrong layout)."""
    import zipfile
    kinds, _wb = hostile_and_cut(tmp_path)
    make, ext, readers = kinds[kind]
    read, error = next((rd, e) for n, rd, e in readers if n == reader)
    whole = tmp_path / f"whole{ext}"
    make(str(whole))
    with zipfile.ZipFile(whole) as z:
        parts = {i.filename: z.read(i.filename) for i in z.infolist()}
    if part == "main":
        part = "xl/workbook.xml" if kind == "xlsx" else "word/document.xml"
    else:                                               # a part only some readers parse (a sheet, the styles)
        part = "xl/worksheets/sheet1.xml" if kind == "xlsx" else "word/styles.xml"
        if part not in parts:
            part = "[Content_Types].xml"
    data = parts[part]
    at = data.index(b"?>") + 2 if data.startswith(b"<?xml") else 0
    parts[part] = data[:at] + b'<!DOCTYPE r [<!ENTITY a "aaaaaaaaaa">]>' + data[at:]
    path = make_zip(tmp_path / f"decl{ext}", parts)
    with pytest.raises(error) as caught:
        read(path)
    assert "declaration" in str(caught.value), str(caught.value)


def test_normal_files_pass_the_guards(tmp_path):
    """Ordinary (synthetic) files of every kind are read with the default limits: none is refused."""
    import test_stationbook as tsb
    from rstools import limits, safexml
    limits.reload()
    p = str(tmp_path / "plan.xml")
    tsb.write_xml(p)
    assert safexml.check_file(p) == p
    assert safexml.fromstring(b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<!-- a note --><a/>').tag \
        == "a"
    kinds, _wb = hostile_and_cut(tmp_path)
    for kind, (make, ext, readers) in kinds.items():
        good = tmp_path / f"good{ext}"
        make(str(good))
        for name, read, error in readers:
            try:
                read(str(good))
            except error as exc:                            # e.g. a CWN read as a stats pack: not a guard
                text = str(exc)
                assert not any(w in text for w in ("declaration", "limit is", "unrealistic size", "Office file part",
                                                   "start like an XML")), (kind, name, text)


def test_size_and_page_limits_refuse_oversized_files(tmp_path, monkeypatch):
    import test_stationbook as tsb
    import test_timetable as tt
    from rstools.stationbook import StationBookError, read_plan
    from rstools.timetable.prints import PrintError, read_print
    from rstools.timetable.section4 import Section4Error, read_statement
    p = str(tmp_path / "plan.xml")
    tsb.write_xml(p)
    set_limits(monkeypatch, XML_MAX_BYTES=100)
    with pytest.raises(StationBookError, match="'Attune XML' in Settings > File limits"):
        read_plan(p)
    vpt = str(tmp_path / "a.vpt")
    tt.write_vpt(vpt, [tt.vpt_1h05()])
    set_limits(monkeypatch, VPT_MAX_BYTES=100)
    with pytest.raises(PrintError, match="'VPT' in Settings > File limits"):
        read_print(vpt)
    pdf = str(tmp_path / "s4.pdf")
    tt.write_s4_pdf(pdf, tt.S4_ROWS, notes=tt.S4_NOTES)
    set_limits(monkeypatch, PDF_MAX_BYTES=100)
    with pytest.raises(Section4Error, match="'PDF' in Settings > File limits"):
        read_statement([pdf])
    with pytest.raises(PrintError, match="'PDF' in Settings > File limits"):
        read_print(pdf)
    set_limits(monkeypatch, PDF_MAX_PAGES=0)
    with pytest.raises(Section4Error, match="PDF pages' in Settings > File limits"):
        read_statement([pdf])


def test_limits_json_overrides_known_keys_only(tmp_path, monkeypatch):
    import json
    from rstools import limits
    monkeypatch.setattr("rstools.branding.settings_dir", lambda: str(tmp_path))
    (tmp_path / limits.FILE_NAME).write_text(json.dumps({"XML_MAX_BYTES": 123, "PDF_MAX_PAGES": -5,
                                                         "VPT_MAX_BYTES": "big", "ZIP_RATIO_LIMIT": True,
                                                         "SOMETHING_ELSE": 9}))
    limits.reload()
    try:
        assert limits.get("XML_MAX_BYTES") == 123                                   # used
        assert limits.get("PDF_MAX_PAGES") == limits.DEFAULTS["PDF_MAX_PAGES"]      # not positive: ignored
        assert limits.get("VPT_MAX_BYTES") == limits.DEFAULTS["VPT_MAX_BYTES"]      # not a number: ignored
        assert limits.get("ZIP_RATIO_LIMIT") == limits.DEFAULTS["ZIP_RATIO_LIMIT"]  # true / false: ignored
        (tmp_path / limits.FILE_NAME).write_text("{not json")
        limits.reload()
        assert limits.get("XML_MAX_BYTES") == limits.DEFAULTS["XML_MAX_BYTES"]      # a damaged file: defaults
        assert limits.size_text(2 * limits.GB) == "2 GB" and limits.size_text(1536 * limits.MB) == "1.5 GB"
        assert limits.size_text(500 * limits.MB) == "500 MB" and limits.size_text(10) == "1 KB"
    finally:
        limits.reload()


def test_bad_characters_and_cut_off_xml_are_reported(tmp_path):
    import test_stationbook as tsb
    from rstools.stationbook import StationBookError, read_plan
    p = tmp_path / "plan.xml"
    tsb.write_xml(str(p))
    data = p.read_bytes()
    bad = tmp_path / "bad.xml"
    bad.write_bytes(data.replace(b"<trainList>", b"<trainList>\x01\x02", 1))     # control characters
    with pytest.raises(StationBookError, match="could not be read"):
        read_plan(str(bad))
    cut = tmp_path / "cut.xml"
    cut.write_bytes(data[: len(data) - 40])
    with pytest.raises(StationBookError, match="could not be read|complete Attune"):
        read_plan(str(cut))


def test_xls_and_csv_size_limits(tmp_path, monkeypatch):
    from cwn_compare import loader
    from rstools.timetable.trainlist import TrainListError, read_train_list
    xls = tmp_path / "big.xls"
    xls.write_bytes(b"x" * 5000)
    csv_file = tmp_path / "big.csv"
    csv_file.write_text("a,b\n" + "1,2\n" * 2000)
    set_limits(monkeypatch, XLS_MAX_BYTES=1000, CSV_MAX_BYTES=1000)
    with pytest.raises(loader.LoadError, match="'Older Excel \\(.xls\\) CWN' in Settings > File limits"):
        loader.load_any(str(xls))
    with pytest.raises(TrainListError, match="'Train list \\(CSV\\)' in Settings > File limits"):
        read_train_list(str(csv_file))
    from rstools import limits
    assert limits.DEFAULTS["XLS_MAX_BYTES"] > 0 and limits.DEFAULTS["CSV_MAX_BYTES"] > 0


def test_xls_workbook_is_read_with_values_and_formatting():
    """A (synthetic, made-up) .xls: numbers, times, text and formatting come through as an .xlsx workbook; a
    formula-looking text stays text."""
    pytest.importorskip("xlrd")
    from cwn_compare import loader
    path = os.path.join(os.path.dirname(__file__), "fixtures", "synthetic_cwn.xls")
    wb = loader.load_any(path)
    ws = wb["Synthetic CWN"]
    assert [c.value for c in ws[1]][:3] == ["Train", "Dep", "Note"]
    assert ws["A2"].value == "1A00" and ws["B2"].value == 5 and isinstance(ws["B2"].value, int)
    import datetime
    assert ws["B3"].value == datetime.time(5, 37)
    assert ws["A1"].font.bold and ws["A1"].fill.fgColor.rgb not in (None, "00000000")
    assert str(ws["C2"].value).startswith("=")                      # kept as text: the output code makes it safe
    assert ws["C2"].data_type == "s"


def test_xlsb_values_are_read_through_pyxlsb(tmp_path, monkeypatch):
    """.xlsb goes through pyxlsb (faked here: no .xlsb can be written): whole numbers become ints, empty cells are
    skipped, and sheet names stay unique."""
    import sys
    import types
    import zipfile
    from cwn_compare import loader

    class Cell:
        def __init__(self, r, c, v):
            self.r, self.c, self.v = r, c, v

    class Sheet:
        def __init__(self, rows):
            self._rows = rows

        def rows(self):
            return self._rows

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class Book:
        sheets = ["Sheet1", "sheet1"]

        def get_sheet(self, name):
            return Sheet([[Cell(0, 0, "Train"), Cell(0, 1, None)], [Cell(1, 0, "1A00"), Cell(1, 1, 5.0)]])

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setitem(sys.modules, "pyxlsb", types.SimpleNamespace(open_workbook=lambda path: Book()))
    path = tmp_path / "x.xlsb"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
    wb = loader.load_any(str(path))
    assert len(wb.sheetnames) == 2 and len(set(n.lower() for n in wb.sheetnames)) == 2
    ws = wb[wb.sheetnames[0]]
    assert ws["A1"].value == "Train" and ws["B2"].value == 5 and ws["B1"].value is None


# --------------------------------------------------------------------------- inputs shared with the file cache
def test_leaving_out_an_unread_tab_never_changes_the_models_given():
    """Models may come from the file cache (Side by side re-compares): leaving a tab out works on copies."""
    from cwn_compare.model import CWNModel, SheetModel, leave_out_unread
    sat = SheetModel("SAT", "Sat", 2, {}, 1, [])
    mon = SheetModel("MON", "Mon", 2, {}, 1, [])
    old = CWNModel({"SAT": sat, "MON": mon}, [])
    new = CWNModel({"MON": mon}, [], unread=["Sat"])
    old2, new2, warnings = leave_out_unread(old, new)
    assert set(old2.sheets) == {"MON"} and len(warnings) == 1
    assert set(old.sheets) == {"SAT", "MON"}                 # the cached original still has its Saturday tab
    assert leave_out_unread(old, CWNModel({"MON": mon}, []))[0] is old      # nothing left out: no copy needed


# --------------------------------------------------------------------------- audit 2: the fuzz run's finds
def test_a_damaged_coupled_position_is_read_as_no_position(tmp_path):
    """Audit 2: <coupled position="-"> ended the station book, berthing and Stats Pack readers in a ValueError (an
    unexpected error); only the order of coupled units uses it, so it now reads as 0."""
    import test_stationbook as tsb
    from rstools.berthing.xmlread import read_xml
    from rstools.stationbook import read_plan
    from rstools.statspack.attune import parse_attune_xml
    path = tmp_path / "plan.xml"
    tsb.write_xml(str(path))
    text = path.read_text(encoding="utf-8")
    assert '<coupled position="1">' in text
    path.write_text(text.replace('<coupled position="1">', '<coupled position="-">', 1), encoding="utf-8")
    from rstools.errors import user_errors
    from rstools.statspack.attune import AttuneError
    for read in (read_plan, read_xml, parse_attune_xml):
        try:
            read(str(path))
        except user_errors() + (AttuneError,):
            pass                                     # (berthing wants trains this XML lacks): its own words


def test_an_office_part_that_will_not_unpack_is_reported_as_damaged(tmp_path):
    """Audit 2: a part whose compressed data is damaged gave a raw zlib error from fsutil.check_parts (the Stats
    Pack comparison showed it as an unexpected error); it is an UnsafeFileError, an OSError every reader reports."""
    from rstools import fsutil
    from rstools.statspack.compare import PackReadError, read_pack
    good = make_zip(tmp_path / "pack.xlsx", {"[Content_Types].xml": "<Types/>" * 200,
                                             "xl/workbook.xml": "<workbook>" + "<sheet/>" * 500 + "</workbook>"})
    data = bytearray(Path(good).read_bytes())
    at = data.index(b"xl/workbook.xml") + len("xl/workbook.xml") + 4      # into that part's compressed data
    data[at:at + 8] = b"\xff" * 8
    bad = tmp_path / "bad.xlsx"
    bad.write_bytes(bytes(data))
    with pytest.raises(fsutil.UnsafeFileError, match="damaged"):
        fsutil.check_office_file(str(bad))
    with pytest.raises(PackReadError):
        read_pack(str(bad))


def test_a_stats_pack_tab_that_fails_its_checksum_is_reported(tmp_path):
    """Found by fuzzing: a tab whose data no longer matches its checksum (a damaged copy) raised zipfile's own
    BadZipFile from the Stats Pack reader, shown as an unexpected error; it is the reader's own message now."""
    import zipfile
    from rstools import fsutil
    from rstools.statspack import xlsxw
    from rstools.statspack.compare import PackReadError, read_pack
    from rstools.statspack.stats import Row, Table
    wb = xlsxw.Workbook()
    xlsxw.render_table(wb, "Diagram Summary", "Diagram Summary",
                       Table("Diagram Summary", [Row([f"A{i}", i, 6], "body") for i in range(4000)]))
    made = tmp_path / "made.xlsx"
    wb.save(str(made))
    stored = tmp_path / "stored.xlsx"
    with zipfile.ZipFile(made) as src, zipfile.ZipFile(stored, "w", zipfile.ZIP_STORED) as dst:
        for item in src.infolist():
            dst.writestr(item.filename, src.read(item.filename))
    data = bytearray(stored.read_bytes())
    at = data.index(b"</sheetData>")                 # a stored (uncompressed) tab: one byte of its data changed,
    data[at - 20] = ord("7") if data[at - 20] != ord("7") else ord("8")   # past what the first safety check reads
    bad = tmp_path / "bad.xlsx"
    bad.write_bytes(bytes(data))
    with pytest.raises((PackReadError, fsutil.UnsafeFileError)):
        read_pack(str(bad))


def test_a_timetable_sheet_openpyxl_cannot_read_is_reported(tmp_path):
    """Audit 2: a sheet view with an attribute openpyxl does not know (a damaged sheet) gave openpyxl's TypeError
    from the timetable reader; it is a TimetableError now."""
    import test_compare as tc
    from rstools.timetable.parse import TimetableError, read_timetable
    src = tmp_path / "tt.xlsx"
    tc.make(str(src), tc.BTN_ORIG, tc.VIC_ORIG)
    out = tmp_path / "bad.xlsx"
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = zin.read(info)
            if info.filename.startswith("xl/worksheets/sheet"):
                text = data.decode("utf-8")
                text = text.replace("<sheetView ", '<sheetView><selection bogus="1"/></sheetView><sheetView ', 1) \
                    if "<sheetView " in text else text.replace("<sheetData", '<sheetViews><sheetView workbookViewId='
                                                               '"0"><selection bogus="1"/></sheetView></sheetViews>'
                                                               '<sheetData', 1)
                data = text.encode("utf-8")
            zout.writestr(info, data)
    with pytest.raises(TimetableError):
        read_timetable(str(out))


@pytest.mark.parametrize("module, error", [("section4", "Section4Error"), ("tpr", "TPRError")])
def test_a_pdf_page_pdfium_cannot_load_is_reported_in_the_readers_words(monkeypatch, module, error):
    """Audit 2: PDFium's 'Failed to load page' came out of the Section 4 and TPR helpers as PdfiumError (an
    unexpected error); it is the reader's own error now."""
    import importlib
    import pypdfium2 as pdfium
    mod = importlib.import_module(f"rstools.timetable.{module}")

    def damaged(_path, _into):
        raise pdfium.PdfiumError("Failed to load page.")
    monkeypatch.setattr(mod, "_read_pdf", damaged)
    with pytest.raises(getattr(mod, error), match="page that could not be read"):
        mod._read_one("book.pdf")


def test_a_superscript_digit_is_not_a_digit_to_any_reader(tmp_path):
    """Audit 2 (fuzz): '1¹'.isdigit() is True but int('1¹') fails, so a CIF time with a superscript digit ended the
    reader in a ValueError. Every reader uses isdecimal() (what int() reads) now."""
    import pathlib
    from rstools.clock import cif_secs
    assert cif_secs("1¹00") is None and cif_secs("0534H") == 5 * 3600 + 34 * 60 + 30
    root = pathlib.Path(__file__).resolve().parent.parent
    files = [f for folder in ("rstools", "cwn_compare") for f in (root / folder).rglob("*.py")]
    assert len(files) > 50                                      # (finds the modules)
    for f in files:
        for line in f.read_text(encoding="utf-8").splitlines():       # (bytes.isdigit is ASCII only: marked '# bytes')
            assert ".isdigit()" not in line or line.rstrip().endswith("# bytes"), (f, line)


def test_an_xml_naming_an_encoding_that_does_not_exist_is_reported(tmp_path):
    """Audit 2: encoding="utf-9" in a damaged Attune XML or Office part gave a LookupError (an unexpected error);
    it is a parse error now, which every reader reports in its own words."""
    import test_stationbook as tsb
    from rstools import safexml
    from rstools.errors import user_errors
    from rstools.associations.find import find
    from rstools.berthing.xmlread import read_xml
    from rstools.stationbook import read_plan
    from rstools.statspack.attune import AttuneError, parse_attune_xml
    import xml.etree.ElementTree as ET
    with pytest.raises(ET.ParseError):
        safexml.fromstring(b'<?xml version="1.0" encoding="utf-9"?><a/>', "part")
    path = tmp_path / "plan.xml"
    tsb.write_xml(str(path))
    text = path.read_text(encoding="utf-8")
    text = text[text.index("?>") + 2:] if text.startswith("<?xml") else text
    path.write_text('<?xml version="1.0" encoding="utf-9"?>' + text, encoding="utf-8")
    for read in (read_plan, read_xml, find, parse_attune_xml):
        with pytest.raises(user_errors() + (AttuneError,)):
            read(str(path))


def test_helpers_ended_by_the_window_closing_stop_the_read_rather_than_read_in_the_window(monkeypatch):
    from concurrent.futures import Future
    from concurrent.futures.process import BrokenProcessPool

    from rstools import pools
    from rstools.cancel import Cancelled
    from rstools.timetable import engine

    class Pool:
        def __init__(self, *a, **k):
            pass

        def submit(self, fn, *args):
            fut: Future = Future()
            fut.set_exception(BrokenProcessPool("ended"))
            return fut

        def shutdown(self, *a, **k):
            pass

    read_here = []
    monkeypatch.setattr(engine, "ProcessPoolExecutor", Pool)
    monkeypatch.setattr(engine, "_workers", lambda paths, pdfs=False: 2)
    monkeypatch.setattr(pools, "_CLOSING", __import__("threading").Event())
    jobs = [(read_here.append, "a"), (read_here.append, "b")]
    assert engine._read_jobs(jobs) == [None, None] and read_here == ["a", "b"]   # a helper that died: read here
    read_here.clear()
    pools._CLOSING.set()                                                          # the window is closing
    with pytest.raises(Cancelled):
        engine._read_jobs(jobs)
    assert read_here == []


def test_a_cancelled_download_leaves_nothing_behind(tmp_path, monkeypatch):
    """UXD-13: a download cancelled part way, or as it is about to be unpacked, leaves no file and no folder."""
    from rstools import updater
    from rstools.cancel import Cancelled
    from test_install import app_zip
    body = app_zip()
    for stop_at in (0.0, 1.0):
        for dest in ("TrainPlanningTools-update", "new.zip"):
            seen = []

            def progress(fraction, stop_at=stop_at, seen=seen):
                seen.append(fraction)
                if fraction >= stop_at:
                    raise Cancelled()
            serve(monkeypatch, Stream([body[:100], body[100:]]))
            with pytest.raises(Cancelled):
                updater.download(_release(asset_size=len(body), digest="sha256:" + sha(body)), str(tmp_path / dest),
                                 "", progress)
            assert seen and os.listdir(tmp_path) == [], (stop_at, dest)
    folder = tmp_path / "TrainPlanningTools-update"
    (folder / "a").mkdir(parents=True)
    (tmp_path / "x.zip").write_bytes(b"x")
    for path in (folder, tmp_path / "x.zip", tmp_path / "gone.zip"):
        updater.discard(str(path))
    assert os.listdir(tmp_path) == []
