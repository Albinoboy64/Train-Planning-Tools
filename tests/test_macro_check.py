"""packaging/macro_check.py: a run LibreOffice itself ends part way is made again once, and says so."""
import os
import subprocess
import sys

import macro_check
import pytest

GOOD = {"results": [1], "error": "", "step": "closing", "ended": ""}
ENDED = {"results": [], "error": "", "ended": "LibreOffice ended (exit code 0xC0000005) in the middle of A.B"}


@pytest.fixture
def runs(monkeypatch, tmp_path):
    """run_vba with each run's answer given by the test: what each run found in the output folder beforehand."""
    monkeypatch.delenv("TPT_MACRO_IN", raising=False)
    out, seen = tmp_path / "out", []
    out.mkdir()
    (out / "input.xlsx").write_text("in")

    def answers(*given):
        left = list(given)

        def one(_job, _folder, _timeout):
            seen.append(sorted(os.listdir(out)))
            (out / "macro copy.xlsx").write_text("half")
            return dict(left.pop(0))
        monkeypatch.setattr(macro_check, "_in_libreoffice", one)
        return lambda: macro_check.run_vba([], [("A", "B", [str(out / "input.xlsx")])], str(tmp_path)), seen
    return answers


def test_a_run_libreoffice_ends_is_made_again_from_the_same_files_with_a_warning(runs):
    run, seen = runs(ENDED, GOOD)
    with pytest.warns(macro_check.LibreOfficeEnded, match="0xC0000005.*A.B, so the run was made again"):
        assert run() == [1]
    assert seen == [["input.xlsx"], ["input.xlsx"]]            # (what the ended run had saved is gone)


def test_a_second_end_fails(runs):
    run, seen = runs(ENDED, ENDED)
    with pytest.warns(macro_check.LibreOfficeEnded), pytest.raises(RuntimeError, match="A.B, twice"):
        run()
    assert len(seen) == 2


def test_a_macros_own_error_is_never_run_again(runs):
    run, seen = runs({"results": [], "error": "BasicErrorException: no", "ended": ""})
    with pytest.raises(RuntimeError, match="BasicErrorException"):
        run()
    assert len(seen) == 1


def test_how_libreoffice_ended_and_the_step_it_was_on_are_said(monkeypatch, tmp_path):
    """A stand-in that ends as LibreOffice did (an access violation in a call), and one that answers."""
    program = tmp_path / "office.py"
    program.write_text("import json, os, sys\njob = os.environ['TPT_LO_JOB']\n"
                       "open(job + '.step', 'w').write('Berthing.BerthingFor')\n"
                       "open(os.path.join(os.environ['TEMP'], 'tpt-macro-step.txt'), 'w').close()\n"
                       "if sys.argv[1] == 'ends':\n    os._exit(5)\n"
                       "json.dump({'results': [7], 'error': '', 'step': 'closing'}, open(job + '.out', 'w'))\n")
    real, how = subprocess.Popen, ["ends"]
    monkeypatch.setattr(macro_check.subprocess, "Popen",
                        lambda _argv, **kw: real([sys.executable, "-W", "ignore", str(program), how[0]], **kw))
    job = {"modules": [], "calls": [], "convert": []}
    assert macro_check._in_libreoffice(job, str(tmp_path), 60)["ended"] == (
        "LibreOffice ended (exit code 0x00000005) in the middle of Berthing.BerthingFor")
    assert (tmp_path / "lo-run" / "temp" / "tpt-macro-step.txt").exists()       # (not in the PC's own Temp folder)
    how[0] = "answers"
    got = macro_check._in_libreoffice(job, str(tmp_path), 60)
    assert (got["results"], got["ended"]) == ([7], "") and not (tmp_path / "lo-run").exists()
