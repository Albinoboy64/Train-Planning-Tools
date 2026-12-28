"""The command line's contract (synthetic data only; no file here is ever read): exit code 2 for a command given
wrongly, before any input is read; 1 with an Error: line for a run that fails, an unexpected error also saved to
error.log; options spelt in full; --help without loading the engines; --out on a network drive refused by every
command; the other names of the options that differ between commands (TEST-23, MED-22, LOW-81, LOW-82, LOW-90,
LOW-91, IMP-13, IMP-24)."""
import contextlib
import io
import subprocess
import sys

import pytest

import TrainPlanningTools as T

from shared_fixtures import ROOT


def _run(argv):
    """(exit code or None, stdout, stderr) of one command."""
    out, err, code = io.StringIO(), io.StringIO(), None
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            T.main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


@pytest.fixture
def no_reads(monkeypatch):
    """Any input read fails the test: a refusal must come first."""
    def read(*_a, **_k):
        raise AssertionError("an input was read")
    for target in ("rstools.statspack.engine.load_plan", "rstools.statspack.engine.compare_packs",
                   "cwn_compare.engine.run", "cwn_compare.batch.run_batch", "rstools.timetable.section4.run_check",
                   "rstools.timetable.engine.run", "rstools.berthing.engine.generate",
                   "rstools.berthing.engine.add_round", "rstools.berthing.engine.compare_charts",
                   "cwn_compare.reorder.reorder_cwn", "rstools.stationbook.make_book"):
        monkeypatch.setattr(target, read)


# --------------------------------------------------------------------------- #
# MED-22: the original plan's XML and TRENT print go together, checked before the new plan is read
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("extra, says", [
    (["--old-xml", "old.xml"], "--old-xml goes with --old-trent"),
    (["--old-trent", "old.docx"], "--old-trent goes with --old-xml"),
    (["--old-trent", "old.docx", "--capacity-group", "1A"], "--old-trent goes with --old-xml"),
])
def test_statspack_original_plan_pair_is_checked_first(extra, says, no_reads):
    code, _out, err = _run(["statspack", "--xml", "new.xml", "--trent", "new.docx", *extra])
    assert code == 2 and says in err, err


def test_statspack_unit_reports_may_compare_with_a_trent_print_alone(monkeypatch):
    seen = []
    monkeypatch.setattr("rstools.statspack.engine.load_plan", lambda inputs, *a, **k: seen.append(inputs) or
                        (_ for _ in ()).throw(RuntimeError("stop here")))
    monkeypatch.setattr("rstools.errorlog.write", lambda text: "")
    code, out, err = _run(["statspack", "--trent", "new.docx", "--old-trent", "old.docx", "--unit-reports", "washes"])
    assert code == 1 and "error:" not in err and len(seen) == 1, (out, err)     # got past the checks


# --------------------------------------------------------------------------- #
# LOW-81, LOW-90: every option mistake is a usage error (exit code 2) on stderr, before any input is read
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("argv, says", [
    (["reorder", "a.xlsx", "--merge-diagrams"], "go with --merge"),
    (["statspack", "--xml", "a.xml", "--trent", "t.docx", "--days", "MO,XX"], "unknown day"),
    (["statspack", "--xml", "a.xml", "--trent", "t.docx", "--between", "07:00-10:00", "--at", "X"],
     "are for a capacity report"),
    (["statspack", "--xml", "a.xml"], "--trent (the TRENT unit print) is needed"),
    (["berthing", "--compare", "a.xlsx", "b.xlsx", "--colour", "Plaid"], "is not a colour"),
    (["berthing", "--chart", "c.xlsx", "--original", "a.xml"], "--chart needs --original XML and --updated XML"),
    (["section4", "--xml", "missing.xml"], "could not be found"),
    (["--original-folder", "nowhere", "--updated", "nowhere either"], "The folder nowhere could not be found"),
    (["--original", "a.xlsx", "--updated", "b.xlsx", "--acw"], "unrecognized arguments: --acw"),    # in full
    (["statspack", "--xml", "a.xml", "--trent", "t.docx", "--capacity-gr", "1A"], "unrecognized arguments"),
    (["workings-berthing", "--workings", "w.xlsx", "--xml"], "expected at least one argument"),
    (["associations", "--base", "t.xlsx", "--xml", "p.xml"], "the following arguments are required: --vpt"),
    (["associations", "--base", "missing.xlsx", "--xml", "p.xml", "--vpt", "p.vpt"], "could not be found"),
    (["changes-sheet", "--vpt", "p.vpt"], "the following arguments are required: --report"),
    (["changes-sheet", "--report", "missing.pdf"], "could not be found"),
    (["nonsense"], "unknown command"),
    (["--original", "a.xlsx", "--updated", "b.xlsx", "--no-report", "--report-format", "pdf"],
     "leave it out with --no-report"),
    (["statspack", "--xml", "a.xml", "--trent", "t.docx", "--flag-miles", "3"], "--flag-miles used with a comparison"),
    (["statspack", "--xml", "a.xml", "--trent", "t.docx", "--days", ""], "--days needs at least one day"),
    (["stationbook", "--xml", "a.xml", "--station", "Alpha", "--sheets", "sx,XX"], "unknown XX"),
])
def test_option_mistakes_are_usage_errors(argv, says, no_reads):
    code, out, err = _run(argv)
    assert code == 2 and says in err and "Error:" not in out, (code, out, err)


def test_section4_documents_must_be_pdfs(tmp_path, no_reads):
    """LOW-90: a Word file given as a Section 4 document is a usage error."""
    xml, doc = tmp_path / "plan.xml", tmp_path / "s4.docx"
    xml.write_text("<x/>")
    doc.write_text("not a PDF")
    code, _out, err = _run(["section4", "--xml", str(xml), "--pdf", str(doc), "--out", str(tmp_path)])
    assert code == 2 and "takes Section 4 PDF files" in err, err


def test_an_other_operators_word_print_may_be_docm(tmp_path, monkeypatch):
    """LOW-90: a .docm F3 print is accepted as --other-vpt, and the message says so."""
    xml, docm, bad = tmp_path / "plan.xml", tmp_path / "f3.docm", tmp_path / "f3.txt"
    for p in (xml, docm, bad):
        p.write_text("x")
    seen = []
    monkeypatch.setattr("rstools.commands.timetable._run_section4", lambda a: seen.append(a.other_vpt))
    assert _run(["section4", "--xml", str(xml), "--other-vpt", str(docm), "--out", str(tmp_path)])[0] is None
    assert seen == [[str(docm)]]
    code, _out, err = _run(["section4", "--xml", str(xml), "--other-vpt", str(bad), "--out", str(tmp_path)])
    assert code == 2 and ".docm" in err


@pytest.mark.parametrize("argv", [
    ["--original", "a.xlsx", "--updated", "b.xlsx"],
    ["--original-folder", "a", "--updated", "b"],
    ["stationbook", "--xml", "a.xml", "--station", "Alpha"],
    ["reorder", "a.xlsx"],
    ["cwn-split", "a.xlsx", "--xml", "a.xml"],
    ["cwn-check", "a.xlsx", "a.xml"],
    ["date-splits", "a.xml"],
    ["merge-check", "a.xml"],
    ["change-summary", "--old", "a.xml", "--new", "b.xml"],
    ["crew-changes", "--old", "a.xml", "--new", "b.xml"],
    ["timetable-work", "a.xml", "b.xml"],
    ["workings-check", "w.xlsx"],
    ["crew-reliefs", "--xml", "a.xml"],
    ["crew-check", "--xml", "a.xml", "--prints", "p.docx"],
    ["schedule-check", "--xml", "a.xml"],
    ["crew-cancellations", "--dates", "2026-12-01:2026-12-14"],
    ["change-check", "--summary", "s.docx", "--old", "a.xml", "--new", "b.xml", "--before", "2026-09-07:2026-11-27",
     "--after", "2027-01-04:2027-03-26"],
    ["crowding", "--xml", "a.xml", "--loadings", "l.xlsx"],
    ["robustness", "--check", "turnarounds", "--xml", "a.xml"],
    ["statspack", "--xml", "a.xml", "--trent", "t.docx"],
    ["timetable", "--gtr", "a.xlsx", "--nr", "b.xlsx"],
    ["section4", "--xml", "a.xml"],
    ["berthing", "--xml", "a.xml"],
    ["workings-berthing", "--workings", "w.xlsx"],
    ["other-trains", "--file", "f.xlsx", "--others", "o.cif"],
    ["associations", "--base", "t.xlsx", "--xml", "p.xml", "--vpt", "p.vpt"],
    ["live-learn", "--work-out"],
    ["changes-sheet", "--report", "c.pdf"],
    ["running", "--from", "BTN", "--to", "VIC", "--times", "0700-1000", "--dates", "2026-11-02:2026-11-06"],
    ["delays", "a.xml", "--trains", "1F", "--dates", "2026-11-02:2026-11-06"],
    ["trains-at", "a.xml", "--places", "Brighton", "--dates", "2026-11-02"],
    ["late-running"],
    ["map-coverage", "--xml", "a.xml"],
    ["stretch-seats", "--xml", "a.xml", "--from", "BTN", "--to", "HHE"],
    ["speed-restrictions", "--xml", "a.xml"],
    ["signal-waits", "--xml", "a.xml"],
    ["check-pc"],
    ["stp-macro"],
])
def test_a_network_out_folder_is_refused_by_every_command(argv, no_reads):
    from rstools.fsutil import NETWORK_REFUSED
    code, _out, err = _run(argv + ["--out", r"\\server\share\plans"])
    assert code == 2 and NETWORK_REFUSED.split(".")[0] in err, err


def test_every_command_with_files_takes_out():
    """The list above covers every command that saves a file (selftest saves none; crew-rules saves only the data
    folder's lists; exchange get and timetable-set check take --out after their action, tested in
    tests/test_exchange.py and tests/test_ttset.py)."""
    saving = set(T.COMMANDS) - {"selftest", "crew-rules", "exchange", "timetable-set"}
    assert saving <= {"stationbook", "reorder", "cwn-split", "cwn-build", "cwn-check", "cwn-periods", "date-splits",
                      "merge-check", "change-summary", "crew-changes", "crew-reliefs", "crew-cancellations",
                      "crew-check", "schedule-check", "change-check", "crowding", "robustness", "statspack",
                                              "timetable", "section4", "berthing", "workings-berthing", "other-trains",
                                              "associations", "live-learn", "running", "delays", "check-pc",
                                              "trains-at", "stp-macro", "timetable-work", "rsid-check",
                                              "workings-check", "changes-sheet", "late-running",
                                              "map-coverage", "stretch-seats", "speed-restrictions",
                                              "signal-waits"}


# --------------------------------------------------------------------------- #
# LOW-82: a run that fails: Error: and exit code 1; an unexpected error is also saved to error.log
# --------------------------------------------------------------------------- #
@pytest.fixture
def log(monkeypatch, tmp_path):
    path = tmp_path / "error.log"
    monkeypatch.setattr("rstools.errorlog.log_path", lambda: str(path))
    return path


def test_an_unexpected_error_in_a_run_goes_in_error_log(monkeypatch, log, tmp_path):
    def boom(*_a, **_k):
        raise RuntimeError("something nobody expected")
    monkeypatch.setattr("cwn_compare.engine.run", boom)
    code, out, _err = _run(["--original", "a.xlsx", "--updated", "b.xlsx", "--out", str(tmp_path)])
    assert code == 1 and out.startswith("Error: Unexpected error: something nobody expected")
    assert str(log) in out
    text = log.read_text(encoding="utf-8")
    assert "RuntimeError: something nobody expected" in text and "Traceback" in text


def test_an_unexpected_error_outside_a_run_goes_in_error_log(monkeypatch, log):
    def boom(argv):
        raise KeyError("no such thing")
    monkeypatch.setattr(T, "other_trains_cli", boom)
    code, out, _err = _run(["other-trains"])
    assert code == 1 and out.startswith("Error: Unexpected error:") and "KeyError" in log.read_text(encoding="utf-8")


def test_an_explained_error_is_shown_as_it_is_and_not_logged(monkeypatch, log, tmp_path):
    from cwn_compare.engine import RunError

    def explained(*_a, **_k):
        raise RunError("The two files selected are the same file.")
    monkeypatch.setattr("cwn_compare.engine.run", explained)
    code, out, _err = _run(["--original", "a.xlsx", "--updated", "b.xlsx", "--out", str(tmp_path)])
    assert (code, out) == (1, "Error: The two files selected are the same file.\n")
    assert not log.exists()


def test_a_locked_file_is_a_file_problem_not_unexpected(monkeypatch, log, tmp_path):
    def locked(*_a, **_k):
        raise PermissionError(13, "Permission denied", str(tmp_path / "out.xlsx"))
    monkeypatch.setattr("cwn_compare.engine.run", locked)
    code, out, _err = _run(["--original", "a.xlsx", "--updated", "b.xlsx", "--out", str(tmp_path)])
    assert code == 1 and out.startswith("Error: ") and "Unexpected" not in out and not log.exists()


# --------------------------------------------------------------------------- #
# IMP-13: --help and a usage error answer without loading the engines
# --------------------------------------------------------------------------- #
ENGINES = ("openpyxl", "cwn_compare.engine", "rstools.statspack.engine", "rstools.timetable.engine",
           "rstools.stationbook", "rstools.berthing.engine", "cwn_compare.reorder", "cwn_compare.workings_berthing",
           "cwn_compare.other_trains", "rstools.associations.engine", "tkinter")


@pytest.mark.parametrize("argv", [["--help"], ["statspack", "--help"], ["timetable", "--help"],
                                  ["stationbook", "--help"], ["berthing", "--help"], ["reorder", "--help"],
                                  ["workings-berthing", "--help"], ["other-trains", "--help"], ["section4", "--help"],
                                  ["associations", "--help"], ["live-learn", "--help"],
                                  ["changes-sheet", "--help"], ["merge-check", "--help"],
                                  ["change-summary", "--help"], ["change-check", "--help"],
                                  ["crowding", "--help"], ["robustness", "--help"],
                                  ["--original", "a.xlsx"]])
def test_help_loads_no_engine(argv):
    code = ("import sys, io, contextlib, TrainPlanningTools as T\n"
            "with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):\n"
            "    try:\n        T.main(sys.argv[1:])\n    except SystemExit:\n        pass\n"
            f"print(','.join(m for m in {ENGINES!r} if m in sys.modules))")
    res = subprocess.run([sys.executable, "-c", code, *argv], cwd=ROOT, capture_output=True, text=True, timeout=60,
                         check=False)
    assert res.returncode == 0 and res.stdout.strip() == "", (res.stdout, res.stderr)


def test_statspack_output_choices_match_the_engine():
    from rstools.commands.statspack import STATSPACK_OUTPUTS
    from rstools.statspack.engine import OUTPUTS
    assert STATSPACK_OUTPUTS == tuple(sorted(OUTPUTS))


# --------------------------------------------------------------------------- #
# 5.0.48: retired names of commands and options (the owner's choice, 25 Dec 2026)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("argv, gone", [
    (["timetable", "--gtr", "a.xlsx", "--nr", "b.xlsx", "--s4-check", "a.xml"], "--s4-check"),
    (["section4", "--xml", "a.xml", "--other", "x.vpt"], "--other"),
    (["section4", "--xml", "a.xml", "--others", "x.vpt"], "--others"),
    (["stationbook", "--xml", "a.xml", "--station", "Alpha", "--operator", "GTR(TLGN)"], "--operator"),
    (["stationbook", "--xml", "a.xml", "--station", "Alpha", "--merge-xml", "o.xml"], "--merge-xml"),
    (["stationbook", "--xml", "a.xml", "--station", "Alpha", "--others", "o.xml"], "--others"),
    (["berthing", "--xml", "a.xml", "--operator", "tlgn"], "--operator"),
    (["statspack", "--xml", "a.xml", "--trent", "t.docx", "--seats-group", "1W"], "--seats-group"),
])
def test_retired_option_names_are_refused(argv, gone, no_reads):
    """Refused by name, never taken as part of another option."""
    code, _out, err = _run(argv)
    assert code == 2 and gone in err, err


def test_the_retired_commands_are_unknown(no_reads):
    for name in ("tovr", "day-merge"):
        code, _out, err = _run([name, "--report", "c.pdf"])
        assert code == 2 and "unknown command" in err, err


@pytest.mark.parametrize("old, files", [("--base-prints", ["a.pdf", "b.pdf"]), ("--base-list", ["l.xlsx"])])
def test_the_old_reference_options_still_work_and_say_so(old, files, monkeypatch, tmp_path):
    """--base-prints and --base-list became --reference in 5.0.48: the old names run the same check."""
    from types import SimpleNamespace
    seen = []
    monkeypatch.setattr("rstools.timetable.engine.run", lambda *a, **k: seen.append(a[:3]) or SimpleNamespace(
        lines=[], summary="", path="x.xlsx"))
    for flag in (old, "--reference"):
        code, out, err = _run(["timetable", flag, *files, "--check", "tt.xlsx", "--out", str(tmp_path)])
        assert code in (None, 0), err
        note = f"Note: {old} is now --reference. The old name still works for now."
        assert (note in err) == (flag == old) and "Note:" not in out
    assert seen == [("print_tt", files, ["tt.xlsx"])] * 2
    assert old not in _run(["timetable", "--help"])[1]


def test_reorder_summary_counts_the_merged_variants(monkeypatch, tmp_path):
    """reorder --merge: the last line says how many variants were merged, as the window's message does."""
    monkeypatch.setattr("cwn_compare.reorder.reorder_cwn", lambda *a, **k: {
        "path": "x.xlsx", "trains": 4, "merged": 8, "tabs": 1, "warnings": [], "apart": []})
    code, out, err = _run(["reorder", str(tmp_path / "a.xlsx"), "--merge"])
    assert code in (None, 0), err
    assert out.strip().splitlines()[-1] == ("4 trains on 1 tab had their day variants put in order or merged; 8 "
                                            "variants were merged into another that differs only in its days.")


@pytest.mark.parametrize("argv, says", [
    (["timetable", "--gtr", "a.xlsx", "--nr", "b.xlsx", "--tpr-pdf", "tpr.pdf"], "--tpr-pdf is used with --tpr-check"),
    (["statspack", "--xml", "a.xml", "--timetable-summary", "--output", "totals"],
     "--output cannot be used with --timetable-summary"),
    (["statspack", "--xml", "a.xml", "--timetable-summary", "--possible", "over", "--wash-carry"],
     "--possible, --wash-carry cannot be used with --timetable-summary"),
])
def test_flags_another_task_would_ignore_are_refused_first(argv, says, no_reads):
    """--tpr-pdf is never dropped by another comparison, and a timetable summary refuses the stats pack's own flags."""
    code, out, err = _run(argv)
    assert code == 2 and says in err and "Error:" not in out, (code, out, err)


def test_a_missing_statspack_xml_is_named_not_asked_for(no_reads):
    """A given --xml that is not there said 'Choose the Attune XML file.', as if none had been given."""
    for argv in (["--xml", "missing.xml", "--trent", "t.docx"],
                 ["--xml", "missing.xml", "--trent", "t.docx", "--old-xml", "old.xml", "--old-trent", "o.docx"]):
        code, out, _err = _run(["statspack", *argv])
        assert code == 1 and "The Attune XML could not be found:\nmissing.xml\nCheck the path" in out, out


def test_day_lists_are_read_in_any_case_with_suo_or_su(tmp_path, monkeypatch):
    """statspack --days took 'tho' but refused 'SuO' (the CWN command takes both); stationbook --sheets refused 'sx'.
    Both now read days as the CWN command does, each keeping its own choices."""
    seen = []
    monkeypatch.setattr("rstools.statspack.engine.run_task", lambda mode, files, o, *a, **k: seen.append(o.days)
                        or (_ for _ in ()).throw(SystemExit(0)))
    xml, trent = tmp_path / "a.xml", tmp_path / "t.docx"
    xml.write_text("x")
    trent.write_text("x")
    code, _out, err = _run(["statspack", "--xml", str(xml), "--trent", str(trent), "--days", "SuO,tho,mo",
                            "--out", str(tmp_path)])
    assert code == 0 and seen == [[0, 3, 6]], (code, _out, err)
    books = []
    monkeypatch.setattr("rstools.stationbook.make_book", lambda *a, **k: books.append(list(a[9]))
                        or (_ for _ in ()).throw(SystemExit(0)))
    code, _out, err = _run(["stationbook", "--xml", str(xml), "--station", "Alpha", "--sheets", "sx,so,SuO",
                            "--out", str(tmp_path)])
    assert code == 0 and books == [["SX", "SO", "Su"]], (code, _out, err)


def test_the_berthing_highlight_flags(monkeypatch, tmp_path):
    """--mark-activities and --mark-splits reach the chart with the colours kept in the app; --mark-splits needs
    --split-dates and --mark-all-splits needs --mark-splits; none is for a list or a blank chart."""
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    seen = {}

    class Res:
        summary, warnings, chart, report = "", [], "c.xlsx", ""
    monkeypatch.setattr("rstools.berthing.engine.generate", lambda *a, **k: seen.update(k) or Res())
    assert _run(["berthing", "--xml", "a.xml", "--split-dates", "--mark-activities", "--mark-splits",
                 "--mark-all-splits", "--out", str(tmp_path)])[0] is None
    assert seen["activity_colours"]["cet"] and seen["split_colours"] == {} and seen["split_all"]
    for argv, said in ((["--mark-splits"], "--mark-splits needs --split-dates"),
                       (["--split-dates", "--mark-all-splits"], "--mark-all-splits needs --mark-splits"),
                       (["--next-list", "--mark-activities"], "cannot be used with --next-list")):
        code, _out, err = _run(["berthing", "--xml", "a.xml", "--out", str(tmp_path)] + argv)
        assert code == 2 and said in err, err


def test_the_berthing_rule_flags(monkeypatch, tmp_path):
    """--mark-rules reaches the chart with the rule colours and --rules its files; --rules reaches the next-day list;
    --rules needs one of them and takes only TPRs and rule books."""
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    seen = {}

    class Res:
        summary, warnings, chart, report = "", [], "c.xlsx", ""
    monkeypatch.setattr("rstools.berthing.engine.generate", lambda *a, **k: seen.update(k) or Res())
    monkeypatch.setattr("rstools.berthing.engine.next_day_list", lambda *a, **k: seen.update(k) or Res())
    assert _run(["berthing", "--xml", "a.xml", "--mark-rules", "--rules", "t.pdf", "b.docx", "--out",
                 str(tmp_path)])[0] is None
    assert seen["rule_colours"]["over"] and seen["rule_files"] == ["t.pdf", "b.docx"]
    seen.clear()
    assert _run(["berthing", "--xml", "a.xml", "--next-list", "--rules", "t.pdf", "--out", str(tmp_path)])[0] is None
    assert seen["rule_files"] == ["t.pdf"]
    for argv, said in ((["--rules", "t.pdf"], "--rules needs --mark-rules or --next-list"),
                       (["--mark-rules", "--rules", "t.txt"], "not t.txt"),
                       (["--next-list", "--mark-rules"], "cannot be used with --next-list")):
        code, _out, err = _run(["berthing", "--xml", "a.xml", "--out", str(tmp_path)] + argv)
        assert code == 2 and said in err, err


def test_the_short_weeks_flag(monkeypatch, tmp_path):
    """--short-weeks reaches the chart, the next-day list and the CWN split; it is not for --blank."""
    seen = {}

    class Res:
        summary, warnings, chart, report = "", [], "c.xlsx", ""
    monkeypatch.setattr("rstools.berthing.engine.generate", lambda *a, **k: seen.update(k) or Res())
    monkeypatch.setattr("rstools.berthing.engine.next_day_list", lambda *a, **k: seen.update(k) or Res())
    for extra in ([], ["--next-list"]):
        seen.clear()
        assert _run(["berthing", "--xml", "a.xml", "--short-weeks", "--out", str(tmp_path)] + extra)[0] is None
        assert seen["short_weeks"] is True
    code, _out, err = _run(["berthing", "--blank", "--short-weeks", "--out", str(tmp_path)])
    assert code == 2 and "--short-weeks" in err
    (tmp_path / "c.xlsx").write_text("x")
    (tmp_path / "a.xml").write_text("x")
    monkeypatch.setattr("cwn_compare.datesplit.split_cwn",
                        lambda *a, **k: seen.update(k) or {"summary": "", "warnings": [], "path": ""})
    seen.clear()
    _run(["cwn-split", str(tmp_path / "c.xlsx"), "--xml", str(tmp_path / "a.xml"), "--short-weeks", "--out",
          str(tmp_path)])
    assert seen["short_weeks"] is True


def test_the_maint_flag(monkeypatch, tmp_path):
    """--maint passes maint=True to the chart; it is refused where no chart of units is made."""
    seen = {}

    class Res:
        summary, warnings, chart, report = "", [], "c.xlsx", ""
    monkeypatch.setattr("rstools.berthing.engine.generate", lambda *a, **k: seen.update(k) or Res())
    assert _run(["berthing", "--xml", "a.xml", "--out", str(tmp_path)])[0] is None
    assert seen["maint"] is False
    assert _run(["berthing", "--xml", "a.xml", "--maint", "--out", str(tmp_path)])[0] is None
    assert seen["maint"] is True
    for args in (["--blank"], ["--xml", "a.xml", "--next-list"], ["--compare", "a.xlsx", "b.xlsx"]):
        code, _out, err = _run(["berthing", *args, "--maint", "--out", str(tmp_path)])
        assert code == 2 and "--maint" in err


def test_the_each_split_flag(monkeypatch, tmp_path):
    """--each-split runs the chart or list once for each part (engine.each_part); it needs --xml."""
    parts = []

    class Res:
        summary, warnings, chart, report, look, notes = "", [], "c.xlsx", "", [], []
        check = False
    monkeypatch.setattr("rstools.berthing.engine.part_dates", lambda *a, **k: ["a", "b"])
    monkeypatch.setattr("rstools.berthing.engine.generate", lambda *a, **k: parts.append(k["part"]) or Res())
    monkeypatch.setattr("rstools.berthing.engine.next_day_list", lambda *a, **k: parts.append(k["part"]) or Res())
    for extra in ([], ["--next-list"]):
        parts.clear()
        assert _run(["berthing", "--xml", "a.xml", "--each-split", "--out", str(tmp_path)] + extra)[0] is None
        assert parts == ["a", "b"]
    code, _out, err = _run(["berthing", "--blank", "--each-split", "--out", str(tmp_path)])
    assert code == 2 and "--each-split" in err
    (tmp_path / "c.xlsx").write_text("x")
    (tmp_path / "a.xml").write_text("x")
    seen = {}
    monkeypatch.setattr("cwn_compare.datesplit.split_cwn",
                        lambda *a, **k: seen.update(k) or {"summary": "", "warnings": [], "path": ""})
    _run(["cwn-split", str(tmp_path / "c.xlsx"), "--xml", str(tmp_path / "a.xml"), "--each-split", "--out",
          str(tmp_path)])
    assert seen["separate"] is True


def test_the_date_splits_command(monkeypatch, tmp_path):
    """date-splits saves the report (splitcheck.check) and prints what to check; at most two XMLs."""
    from rstools.berthing import engine
    (tmp_path / "a.xml").write_text("x")
    seen = {}
    monkeypatch.setattr("rstools.berthing.splitcheck.check", lambda *a, **k: seen.update(paths=a[0]) or engine.Result(
        "r.xlsx", "", "2 date splits", ["Two timetable periods overlap"]))
    code, out, _err = _run(["date-splits", str(tmp_path / "a.xml"), "--out", str(tmp_path)])
    assert code is None and seen["paths"] == [str(tmp_path / "a.xml")]
    assert "Note: Two timetable periods overlap" in out and "Saved: r.xlsx" in out
    code, _out, err = _run(["date-splits", "a", "b", "c", "--out", str(tmp_path)])
    assert code == 2 and "at most two" in err


def test_the_merge_check_command(monkeypatch, tmp_path):
    """merge-check saves the check (merges.run) with its day groups, operators and the XML after the merges."""
    (tmp_path / "a.xml").write_text("x")
    (tmp_path / "b.xml").write_text("x")
    seen = {}
    monkeypatch.setattr("rstools.statspack.merges.run", lambda *a, **k: seen.update(args=a) or ("m.xlsx", "2 found."))
    code, out, _err = _run(["merge-check", str(tmp_path / "a.xml"), "--after", str(tmp_path / "b.xml"), "--any-days",
                            "--operators", "sngx", "--out", str(tmp_path)])
    assert code is None and "2 found." in out and "Saved: m.xlsx" in out
    assert seen["args"][3:6] == ("any", ["SNGX"], str(tmp_path / "b.xml"))
    code, _out, err = _run(["merge-check", str(tmp_path / "a.xml"), "--operators", "GWR"])
    assert code == 2 and "--operators takes SNGX, TLGN, Other" in err


def test_the_change_check_command(monkeypatch, tmp_path):
    """change-check runs the check (changecheck.run) with the summary, both timetables, the two date ranges, the
    days and source; dates the wrong way round or a file of the wrong kind are refused before anything is read."""
    import datetime as dt
    for n in ("s.docx", "o.xml", "n.xml", "l1.xlsx", "l2.xlsx"):
        (tmp_path / n).write_text("x")
    f = {n: str(tmp_path / n) for n in ("s.docx", "o.xml", "n.xml", "l1.xlsx", "l2.xlsx")}
    seen = {}

    def run(*a, **k):
        seen.update(args=a, kw=k)
        from rstools.changecheck import Done
        return Done("c.docx", None, "1 reason checked (improved 1).")
    monkeypatch.setattr("rstools.changecheck.run", run)
    base = ["change-check", "--summary", f["s.docx"], "--old", f["o.xml"], "--new", f["n.xml"]]
    code, out, _err = _run(base + ["--before", "2026-09-07:2026-11-27", "--after", "04/01/2027:26/03/2027",
                                   "--days", "SO", "--source", "live", "--old-loadings", f["l1.xlsx"],
                                   "--new-loadings", f["l2.xlsx"], "--out", str(tmp_path)])
    assert code is None and "1 reason checked (improved 1)." in out and "Saved: c.docx" in out
    a = seen["args"]
    assert a[0] == f["s.docx"] and a[1] == [f["o.xml"]] and a[2] == [f["n.xml"]] and a[6] == "live"
    assert a[3].before == (dt.date(2026, 9, 7), dt.date(2026, 11, 27)) and a[3].weekdays == (5,)
    assert a[3].after == (dt.date(2027, 1, 4), dt.date(2027, 3, 26)) and a[9] == ([f["l1.xlsx"]], [f["l2.xlsx"]])
    code, _out, err = _run(base + ["--before", "2027-01-04:2027-03-26", "--after", "2026-09-07:2026-11-27",
                                   "--source", "live"])
    assert code == 2 and "The after range must start after the before range ends." in err
    code, _out, err = _run(["change-check", "--summary", f["o.xml"], "--old", f["o.xml"], "--new", f["n.xml"],
                            "--before", "2026-09-07:2026-11-27", "--after", "2027-01-04:2027-03-26"])
    assert code == 2 and "is not a change summary (.docx)" in err


def test_the_crowding_command(monkeypatch, tmp_path):
    """crowding runs the check (crowdreport.run) with the XML, the loadings, the days, the running source and dates;
    dates the wrong way round, an unknown operator or a file of the wrong kind are refused before anything is
    read."""
    import datetime as dt
    for n in ("p.xml", "l1.xlsx", "l2.xlsx"):
        (tmp_path / n).write_text("x")
    f = {n: str(tmp_path / n) for n in ("p.xml", "l1.xlsx", "l2.xlsx")}
    seen = {}

    def run(*a, **k):
        seen.update(args=a, kw=k)
        from rstools.crowdreport import Done
        return Done("c.docx", "c.xlsx", None, "2 trains checked.")
    monkeypatch.setattr("rstools.crowdreport.run", run)
    base = ["crowding", "--xml", f["p.xml"], "--loadings", f["l1.xlsx"], f["l2.xlsx"]]
    code, out, _err = _run(base + ["--days", "SO", "--source", "none", "--running", "2026-10-18:2026-11-14",
                                   "--operators", "SNGX", "--out", str(tmp_path)])
    assert code is None and "2 trains checked." in out and "Saved: c.docx" in out and "Saved: c.xlsx" in out
    q = seen["args"][0]
    assert q.xmls == (f["p.xml"],) and q.loadings == (f["l1.xlsx"], f["l2.xlsx"]) and q.weekdays == (5,)
    assert q.source == "none" and q.dates == (dt.date(2026, 10, 18), dt.date(2026, 11, 14))
    assert q.operators == ("SNGX",)
    code, _out, err = _run(base + ["--operators", "GWR"])
    assert code == 2 and "--operators takes SNGX, TLGN, Other, not GWR" in err
    code, _out, err = _run(["crowding", "--xml", f["l1.xlsx"], "--loadings", f["l1.xlsx"]])
    assert code == 2 and "is not an Attune XML (.xml)" in err


def test_the_robustness_command(monkeypatch, tmp_path):
    """robustness runs the check (robustreport.run) with the plan, a new plan, the days, the source, the dates and
    the TPRs; the replay with HSP, dates the wrong way round or a file of the wrong kind are refused before anything
    is read."""
    import datetime as dt
    for n in ("p.xml", "n.xml", "t.pdf"):
        (tmp_path / n).write_text("x")
    f = {n: str(tmp_path / n) for n in ("p.xml", "n.xml", "t.pdf")}
    seen = {}

    def run(*a, **k):
        seen.update(args=a, kw=k)
        from rstools.robustreport import Done
        return Done("r.docx", "r.xlsx", None, "3 turnarounds checked.")
    monkeypatch.setattr("rstools.robustreport.run", run)
    base = ["robustness", "--check", "turnarounds", "--xml", f["p.xml"]]
    code, out, _err = _run(base + ["--new", f["n.xml"], "--tpr", f["t.pdf"], "--days", "SO", "--running",
                                   "2026-10-18:2026-11-14", "--records", str(tmp_path), "--out", str(tmp_path)])
    assert code is None and "3 turnarounds checked." in out and "Saved: r.docx" in out and "Saved: r.xlsx" in out
    q = seen["args"][0]
    assert q.xmls == (f["p.xml"],) and q.new_xmls == (f["n.xml"],) and q.tprs == (f["t.pdf"],)
    assert q.weekdays == (5,) and q.source == "live" and q.dates == (dt.date(2026, 10, 18), dt.date(2026, 11, 14))
    code, _out, err = _run(["robustness", "--check", "replay", "--xml", f["p.xml"], "--source", "hsp"])
    assert code == 2 and "choose Live records" in err
    code, _out, err = _run(base + ["--running", "2026-11-14:2026-10-18"])
    assert code == 2 and "wrong way round" in err
    code, _out, err = _run(["robustness", "--check", "platforms", "--xml", f["t.pdf"]])
    assert code == 2 and "is not an Attune XML (.xml)" in err


def test_the_change_summary_command(monkeypatch, tmp_path):
    """change-summary saves the summary (changesummary.run) with both timetables' XMLs, the TPRs and Section 4
    of both, loadings and earlier summaries; one side's TPRs alone, or a file of the wrong kind, is refused before
    anything is read."""
    for n in ("o.xml", "o2.xml", "n.xml", "t1.pdf", "t2.pdf", "l.xlsx", "r.docx"):
        (tmp_path / n).write_text("x")
    seen = {}

    def run(*a, **k):
        seen.update(args=a, kw=k)
        from rstools.changesummary import Result
        return Result("s.docx", "4 groups of changes found (9 trains).", 4)
    monkeypatch.setattr("rstools.changesummary.run", run)
    f = {n: str(tmp_path / n) for n in ("o.xml", "o2.xml", "n.xml", "t1.pdf", "t2.pdf", "l.xlsx", "r.docx")}
    code, out, _err = _run(["change-summary", "--old", f["o.xml"], f["o2.xml"], "--new", f["n.xml"], "--old-tprs",
                            f["t1.pdf"], "--new-tprs", f["t2.pdf"], "--loadings", f["l.xlsx"], "--reasons-from",
                            f["r.docx"], "--no-real-running", "--operators", "sngx", "--out", str(tmp_path)])
    assert code is None and "4 groups of changes found" in out and "Saved: s.docx" in out
    a = seen["args"]
    assert a[0] == [f["o.xml"], f["o2.xml"]] and a[1] == [f["n.xml"]] and a[4] == ["SNGX"]
    assert a[5] == ([f["t1.pdf"]], [f["t2.pdf"]]) and a[6] == ([], []) and a[7] == [f["l.xlsx"]]
    assert a[8] == [f["r.docx"]] and a[9] is False
    code, _out, err = _run(["change-summary", "--old", f["o.xml"], "--new", f["n.xml"], "--old-tprs", f["t1.pdf"]])
    assert code == 2 and "give the TPRs of both timetables" in err
    code, _out, err = _run(["change-summary", "--old", f["t1.pdf"], "--new", f["n.xml"]])
    assert code == 2 and "is not an Attune XML or VPT (.xml / .vpt)" in err
    from rstools import changesummary as CS                 # (5.0.8: what the summary shows)
    (tmp_path / "o.vpt").write_text("x")
    code, _out, _err = _run(["change-summary", "--old", f["o.xml"], str(tmp_path / "o.vpt"), "--new", f["n.xml"],
                             "--passenger-only", "--major-only", "--service-groups", "1a, 2H", "--simple",
                             "--by-service-group", "--out", str(tmp_path)])
    assert code is None and seen["kw"]["view"] == CS.View(True, True, ("1A", "2H"), CS.SIMPLE, CS.BY_GROUP)


def test_the_delays_command(monkeypatch, tmp_path):
    """delays saves the check (delays.run) with its trains, dates, days, source, options and second range; a bad
    days code or range is refused before the XML is read."""
    (tmp_path / "a.xml").write_text("x")
    seen = {}

    def run(q, out, name, key, **kw):
        seen.update(q=q, key=key, records=kw.get("records"))
        from rstools.livefeed.delays import Result
        return Result("d.xlsx", "3 trains, 9 runs.")
    monkeypatch.setattr("rstools.livefeed.delays.run", run)
    code, out, _err = _run(["delays", str(tmp_path / "a.xml"), "--trains", "1F23, 2H", "--dates",
                            "02/11/2026:06/11/2026", "--days", "MSX", "--source", "live", "--late-daily",
                            "--sections", "--compare", "2026-10-05:2026-10-09", "--records", str(tmp_path),
                            "--operators", "tlgn,sngx", "--out", str(tmp_path)])
    assert code is None and "3 trains, 9 runs." in out and "Saved: d.xlsx" in out
    q = seen["q"]
    assert (q.picks, q.weekdays, q.source, q.late_daily, q.sections) == ("1F23, 2H", (1, 2, 3, 4), "live", True,
                                                                         True)
    assert str(q.d1) == "2026-11-02" and q.compare and str(q.compare[1]) == "2026-10-09"
    assert seen["key"] == "" and seen["records"] == str(tmp_path) and q.operators == ("TLGN", "SNGX")
    code, _out, err = _run(["delays", str(tmp_path / "a.xml"), "--trains", "1F", "--dates", "2026-11-02:2026-11-06",
                            "--days", "Q"])
    assert code == 2 and "--days" in err
    code, _out, err = _run(["delays", str(tmp_path / "a.xml"), "--trains", "1F", "--dates", "2026-11-06:2026-11-02"])
    assert code == 2 and "the wrong way round" in err


def test_date_splits_refuses_an_unknown_operator(tmp_path):
    xml = tmp_path / "x.xml"
    xml.write_text("<x/>")
    code, _out, err = _run(["date-splits", str(xml), "--operators", "SNGX,GWR"])
    assert code == 2 and "--operators takes SNGX, TLGN, Other" in err


def test_a_typed_output_name_is_the_name_every_command_saves_under(tmp_path, capsys):
    """--name with '.xlsx' typed, or too long, is made the name the note gives before any engine sees it (5.0.74:
    most engines saved 'name.xlsx.xlsx', or a longer name than the note said)."""
    import argparse

    from rstools import naming
    from rstools.commands.base import _local_out
    ap = argparse.ArgumentParser()
    for typed in ("My check.xlsx", "x" * 150, "plain", "a:b", ""):
        a = _local_out(ap, argparse.Namespace(out=str(tmp_path), name=typed))
        assert a.name == naming.output_stem(typed)
    assert _local_out(ap, argparse.Namespace(out="")).out == ""            # (a command with no --name)
    assert "My check.xlsx" not in capsys.readouterr().out.replace("My check.xlsx.", "")
