"""Help > Check this PC... and check-pc (rstools/checkpc): the built-in sample files, their verdicts, the report
(no names or paths in it), the fingerprints and their comparison, the network and save probes."""
from __future__ import annotations

import os
import subprocess
import sys

import pytest

from rstools.checkpc import check, probe
from rstools.checkpc import samples as S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_the_samples_and_their_expected_results_ship_together():
    pack = S.load()
    runs = S.runs_of(pack)
    want = S.expected_data()["fingerprints"]
    assert len(runs) >= 70 and len(pack["inputs"]) >= 40
    assert {r.name for r in runs} == set(want), "every sample run has its expected results (make_samples.py)"
    for r in runs:
        assert set(r.outs) == set(want[r.name]) and all(want[r.name].values()), r.name
    assert any(check.BIG_CHART in r.name for r in runs)
    # nothing in them is real: the inputs are the smoke tests' made-up files, small
    assert os.path.getsize(S.SAMPLES) + os.path.getsize(S.EXPECTED) < 400_000


def test_the_samples_unpack_into_a_folder_of_their_own(tmp_path):
    pack = S.load()
    assert S.unpack(pack, str(tmp_path)) == len(pack["inputs"])
    for name in pack["inputs"]:
        assert (tmp_path / name).is_file()
    assert S.expand(["--xml", "{s}\\split.xml"], str(tmp_path)) == ["--xml", os.path.join(str(tmp_path), "split.xml")]


def test_each_run_waits_for_the_runs_it_needs():
    runs = [S.SampleRun("01 a", ["a", "--out", "{s}", "--name", "x"], ["x.xlsx"]),
            S.SampleRun("02 b", ["b", "{s}\\x.xlsx"], ["y.xlsx"]),
            S.SampleRun("03 c", ["c", "--out", "{s}", "--name", "x"], ["x (2).xlsx"]),
            S.SampleRun("04 d", ["d"], ["z.xlsx"])]
    needs = [r.needs for r in S.order(runs)]
    assert needs == [[], [0], [0], [0]]
    runs[3] = S.SampleRun("04 d", ["d", "{s}\\y.xlsx"], ["z.xlsx"])
    assert S.order(runs)[3].needs == [0, 1]


def test_verdicts_tell_same_from_different_missing_and_failed():
    want = {"a": {"x.xlsx": "1"}, "b": {"y.xlsx": "2"}, "c": {"z.xlsx": "3"}, "d": {"w.xlsx": "4"}}
    got = [S.RunResult("a", 0, 1.0, {"x.xlsx": "1"}), S.RunResult("b", 0, 1.0, {"y.xlsx": "9"}),
           S.RunResult("c", 0, 1.0, {"z.xlsx": ""}), S.RunResult("d", 1, 1.0, {}),
           S.RunResult("e", 0, 1.0, {"v.xlsx": "5"})]
    states = {v["name"]: (v["state"], v["outputs"]) for v in S.verdicts(got, want)}
    assert states == {"a": ("same", []), "b": ("different", ["y.xlsx"]), "c": ("missing", ["z.xlsx"]),
                      "d": ("failed", []), "e": ("not expected", [])}


def test_a_real_files_run_leaves_out_an_optional_file_not_given():
    real = {"xml": "C:\\p\\plan.xml"}
    args = check.REAL_RUNS[0][3]
    assert check._expand_real(args, real, ("vpt",)) == ["merge-check", "C:\\p\\plan.xml"]
    real["vpt"] = "C:\\p\\plan.vpt"
    assert check._expand_real(args, real, ("vpt",)) == ["merge-check", "C:\\p\\plan.xml", "--vpt", "C:\\p\\plan.vpt"]


def test_your_files_names_are_masked_in_their_fingerprints(tmp_path):
    mask = check._real_mask(str(tmp_path), {"xml": "D:\\Plans\\SN December 2026.xml"})
    text = mask("Made from SN December 2026.xml in D:\\Plans")
    assert "December" not in text and "Plans" not in text


def _outcome() -> check.Outcome:
    from rstools.checkpc.excel import OfficeEnv, OpenResult
    res = check.Outcome(when="16/12/2026 09:00", version="4.39.0", facts=[("Windows", "11"), ("Memory", "16 GB")])
    res.samples = [{"name": "01 cwn a", "state": "same", "outputs": [], "seconds": 1.0, "code": 0},
                   {"name": "02 statspack b", "state": "different", "outputs": ["b.xlsx"], "seconds": 1.0,
                    "code": 0}]
    res.sample_prints = {"01 cwn a": {"a.xlsx": "0123456789abcdef"}, "02 statspack b": {"b.xlsx": "fedcba9876543210"}}
    res.office_env = OfficeEnv("ConstrainedLanguage", "5.1", "installed", "16.0", "not installed", "", "")
    res.opened = [("01 cwn a/a.xlsx", OpenResult("excel", "opened", 1.2, "")),
                  ("02 statspack b/b.xlsx", OpenResult("excel", "prompt", 3.0, "repair"))]
    res.big_chart = OpenResult("excel", "opened", 4.5, "")
    res.real = [{"name": "merge check", "code": 0, "seconds": 12.0, "files": ["C:\\Users\\someone\\x.xlsx"],
                 "prints": {"merge check/xlsx 1": "00112233445566ff"}, "megabytes": 0.4}]
    res.start_seconds, res.save_seconds = 2.5, 0.012
    res.reach = [probe.Reach("Updates (GitHub)", True, 0.3, ""), probe.Reach("Live's feeds", False, 15, "timed out"),
                 probe.Reach("Quick", True, 0.01, "")]
    res.errors = [("A file could not be read: <file>", 2, "4.38.0", False)]
    res.map_text = "playing 60 frames a second"
    return res


def test_the_report_holds_no_names_or_paths_and_compares_by_fingerprint():
    text = check.report_text(_outcome())
    assert "someone" not in text and "C:\\" not in text and os.environ.get("USERNAME", "zz-none") not in text
    assert "1 of 2 runs gave the expected result" in text
    assert "- 02 statspack b: different: b.xlsx" in text
    assert "Berthing chart with every option on: opened in 4.5 s" in text
    assert "1 prompt" in text and "merge check: passed, 1 output, 0.4 MB" in text
    assert "- Quick: reached (under 0.1 s)" in text and "Updates (GitHub): reached (0.3 s)" in text
    assert "not reached: timed out" in text and "Saving to the output folder: 12 ms" in text
    prints = check.fingerprints(text)
    assert prints["sample 01 cwn a/a.xlsx"] == "0123456789abcdef"
    assert prints["your files merge check/xlsx 1"] == "00112233445566ff"
    assert check.compare(text, text) == []
    other = text.replace("fedcba9876543210", "fedcba9876543211").replace("your files merge check/xlsx 1: ", "x: ")
    assert check.compare(text, other) == ["Different: sample 02 statspack b/b.xlsx",
                                          "Only in the first report: your files merge check/xlsx 1"]


def test_the_report_is_saved_under_a_new_name_each_time(tmp_path):
    a = check.save_report("one\n", str(tmp_path))
    b = check.save_report("two\n", str(tmp_path))
    assert a != b and os.path.basename(a).startswith(check.TITLE)
    with open(a, encoding="utf-8") as fh:
        assert fh.read() == "one\n"


def test_a_save_is_timed_and_leaves_nothing_behind(tmp_path):
    src = tmp_path / "src.bin"
    src.write_bytes(b"x" * 5000)
    folder = tmp_path / "out"
    folder.mkdir()
    (folder / "keep.txt").write_text("mine")
    took = probe.save_seconds(str(folder), str(src))
    assert took is not None and took >= 0
    assert sorted(os.listdir(folder)) == ["keep.txt"] and (folder / "keep.txt").read_text() == "mine"
    assert probe.save_seconds(str(tmp_path / "not here"), str(src)) is None


def test_the_network_check_says_what_was_reached(monkeypatch):
    monkeypatch.setattr(probe, "targets", lambda: [("A", lambda t: (True, "")),
                                                   ("B", lambda t: (False, "the connection was refused"))])
    found = probe.network(timeout=1)
    assert [(r.what, r.ok, r.detail) for r in found] == [("A", True, ""), ("B", False, "the connection was refused")]
    assert probe._plain(ConnectionRefusedError()) == "the connection was refused"
    assert probe._plain(OSError(10051, "x")) == "the connection failed (Windows error 10051)"
    assert probe._plain("odd") == "the connection failed"
    assert [w for w, _ in probe.targets()]      # the app's own addresses, in words


def test_the_error_log_is_summed_up_without_paths(monkeypatch, tmp_path):
    from rstools import errorlog
    raw = ("\n===== 16/12/2026 09:00:00  v4.38.0 =====\nTraceback (most recent call last):\n"
           "PermissionError: [Errno 13] Permission denied: 'C:\\\\Users\\\\someone\\\\Plans\\\\secret plan.xlsx'\n")
    monkeypatch.setattr(errorlog, "read", lambda: raw)
    kinds = probe.error_kinds()
    assert kinds and all("someone" not in w and "secret" not in w for w, *_ in kinds)
    assert kinds[0][0].startswith("[Errno 13] Permission denied"), kinds      # no 'PermissionError: ' (16 Dec)


def test_pc_facts_name_neither_the_user_nor_the_pc():
    text = repr(probe.pc_facts())
    for name in (os.environ.get("USERNAME"), os.environ.get("COMPUTERNAME")):
        if name:
            assert name not in text


@pytest.mark.skipif(sys.platform != "win32", reason="the app runs on Windows")
def test_check_pc_compare_on_the_command_line(tmp_path):
    text = check.report_text(_outcome())
    a, b = tmp_path / "a.txt", tmp_path / "b.txt"
    a.write_text(text, encoding="utf-8")
    b.write_text(text.replace("0123456789abcdef", "0123456789abcde0"), encoding="utf-8")
    env = dict(os.environ, APPDATA=str(tmp_path), LOCALAPPDATA=str(tmp_path), TPT_DATA_DIR=str(tmp_path / "d"))
    done = subprocess.run([sys.executable, os.path.join(ROOT, "TrainPlanningTools.py"), "check-pc", "--compare",
                           str(a), str(b)], capture_output=True, text=True, env=env, timeout=120)
    assert done.returncode == 1 and "Different: sample 01 cwn a/a.xlsx" in done.stdout
    same = subprocess.run([sys.executable, os.path.join(ROOT, "TrainPlanningTools.py"), "check-pc", "--compare",
                           str(a), str(a)], capture_output=True, text=True, env=env, timeout=120)
    assert same.returncode == 0 and "same fingerprint" in same.stdout


def test_the_data_folder_can_be_set_for_a_run(monkeypatch, tmp_path):
    from rstools import branding
    monkeypatch.setenv(branding.DATA_DIR_ENV, str(tmp_path / "own"))
    assert branding.settings_dir() == str(tmp_path / "own") and (tmp_path / "own").is_dir()


def test_a_fingerprint_follows_the_content_not_the_file(tmp_path):
    from rstools.outputread import fingerprint
    a, b, c = tmp_path / "a.txt", tmp_path / "b.txt", tmp_path / "c.txt"
    a.write_text("one\ntwo\n")
    b.write_text("one\ntwo\n")
    c.write_text("one\nthree\n")
    keep = S.masker_for(str(tmp_path))
    assert fingerprint(str(a), keep) == fingerprint(str(b), keep) != fingerprint(str(c), keep)
    assert len(fingerprint(str(a), keep)) == 16


def test_a_pdfs_fingerprint_is_the_same_from_a_long_folder(tmp_path):
    """A PDF names the files it was made from, and its lines break where the page is full: from a longer folder (a
    work PC's own temp folder) they break elsewhere, which must not change the fingerprint."""
    pack = S.load()
    runs = S.runs_of(pack)
    pdfs = [r for r in runs if any(o.endswith(".pdf") for o in r.outs) and r.needs == [0]][:2]
    assert pdfs
    want = S.expected_data()["fingerprints"]
    work = tmp_path / ("a folder with spaces " + "a" * 50) / ("b" * 40)
    work.mkdir(parents=True)
    data = tmp_path / "data"
    S.unpack(pack, str(work))
    mask = S.masker_for(str(work))
    first = S.run_one(runs[0], str(work), str(data), mask)
    assert first.code == 0, first.log
    for run in pdfs:
        got = S.run_one(run, str(work), str(data), mask)
        assert got.code == 0 and got.got == want[run.name], (run.name, got.log[-2000:])


def test_a_day_that_is_one_of_a_samples_own_dates_still_checks(tmp_path, monkeypatch):
    """17/12/2026 is a count date of the crowding sample: checked that day, it read as today's date and the sample
    looked changed (stage 13). The expected results keep each output's dates and a fingerprint with them masked."""
    import datetime as real
    import sys

    class Day(real.date):
        now = real.date(2026, 12, 16)

        @classmethod
        def today(cls):
            return cls.now

    class Clock:
        date = Day
    monkeypatch.setattr(S, "datetime", Clock)
    out = tmp_path / "out.txt"
    run = S.SampleRun("1 crowding", [], ["out.txt"])
    noop = [sys.executable, "-c", "pass"]

    def made_on(day, counts_to="17/12/2026"):
        Day.now = day
        out.write_text(f"Created {day:%d/%m/%Y}. Counts from 14/12/2026 to {counts_to}.\n")

    def check(want):
        mask, for_run = S._dated(str(tmp_path), want)
        r = S.run_one(run, str(tmp_path), str(tmp_path / "data"), mask, noop, for_run(run.name))
        return S.verdicts([r], want["fingerprints"], want.get("loose"))[0]["state"]

    made_on(real.date(2026, 12, 16))
    mask, for_run = S._dated(str(tmp_path), None)
    r = S.run_one(run, str(tmp_path), str(tmp_path / "data"), mask, noop, for_run(run.name))
    assert "2026-12-17" in r.dates["out.txt"] and r.loose["out.txt"]
    want = {"made_on": "2026-12-16", "fingerprints": {run.name: r.got}, "dates": {run.name: r.dates},
            "loose": {run.name: r.loose}}
    for day in (16, 17, 18):
        made_on(real.date(2026, 12, day))
        assert check(want) == "same", day
    made_on(real.date(2026, 12, 17), counts_to="15/12/2026")       # (a real change is still found that day)
    assert check(want) == "different"
    made_on(real.date(2026, 12, 14))            # (made on one of its own dates: masked as made, found later)
    mask, for_run = S._dated(str(tmp_path), None)
    r = S.run_one(run, str(tmp_path), str(tmp_path / "data"), mask, noop, for_run(run.name))
    want = {"made_on": "2026-12-14", "fingerprints": {run.name: r.got}, "dates": {run.name: r.dates},
            "loose": {run.name: r.loose}}
    made_on(real.date(2026, 12, 20))
    assert check(want) == "same"
