"""The STP macro workbook (rstools/stpmacro): made by Excel through PowerShell, here with a stand-in for Excel's
run, so no Excel is needed. What Excel itself makes is checked by hand on a PC with Excel (the owner's work PC)."""
import os
from types import SimpleNamespace

import pytest

from rstools import stpmacro


def _excel(lines, save=True, **extra):
    """A stand-in for rstools.checkpc.excel.run: saves a file where it is told (when `save`) and says `lines`."""
    seen: dict = {}

    def run(script, env, timeout):
        seen.update(env=env, script=script)
        if save:
            with open(env["TPT_MACRO_OUT"], "wb") as fh:
                fh.write(b"PK made")
        return SimpleNamespace(lines=lines, started=True, timed_out=False, **extra)
    return run, seen


def test_the_modules_ship_as_plain_ascii_with_their_names():
    found = stpmacro.modules()
    assert [os.path.basename(m) for m in found] == ["Trial.bas"]
    for path in found:
        with open(path, "rb") as fh:
            text = fh.read()
        text.decode("ascii")                                     # (Excel's import reads the PC's code page)
        assert text.startswith(b'Attribute VB_Name = "') and b"Sub SetUp(" in text and b"Sub RunTrial()" in text


def test_it_saves_a_new_xlsm_and_never_over_one_already_there(tmp_path):
    run, seen = _excel(["PID 1", "SAVED"])
    first = stpmacro.build(str(tmp_path), run=run)
    second = stpmacro.build(str(tmp_path), run=run)
    assert os.path.basename(first) == "STP macro workbook.xlsm"
    assert os.path.basename(second) == "STP macro workbook (2).xlsm"
    assert sorted(os.listdir(tmp_path)) == ["STP macro workbook (2).xlsm", "STP macro workbook.xlsm"]
    modules = seen["env"]["TPT_MACRO_MODULES"].split("|")
    assert [os.path.basename(m) for m in modules] == ["Trial.bas"]
    assert not any(os.path.exists(m) for m in modules)           # (the CRLF copies are removed)
    assert seen["env"]["TPT_MACRO_VERSION"] and "SaveAs($out, 52)" in seen["script"]


@pytest.mark.parametrize("lines, words", [
    (["BLOCKED Class not registered"], "Excel could not be started"),
    (["PID 1", "NO-ACCESS"], "Trust access to the VBA project object model"),
    (["PID 1", "ERROR The macro could not be run"], "Excel could not make the STP macro workbook: The macro"),
    (["SHARED"], "Excel is already open"),
])
def test_each_problem_is_said_in_plain_words_and_leaves_no_file(tmp_path, lines, words):
    run, _seen = _excel(lines, save=True)
    with pytest.raises(stpmacro.MacroError, match=words):
        stpmacro.build(str(tmp_path), run=run)
    assert os.listdir(tmp_path) == []                            # (the half-made temporary file is removed)


def test_a_timed_out_excel_is_reported(tmp_path):
    def run(script, env, timeout):
        return SimpleNamespace(lines=["PID 1"], started=True, timed_out=True)
    with pytest.raises(stpmacro.MacroError, match="took too long"):
        stpmacro.build(str(tmp_path), run=run)


def test_the_command_line_check_lists_the_modules(capsys):
    import TrainPlanningTools as tpt
    tpt.stp_macro_cli(["--check"])
    assert capsys.readouterr().out.strip() == "Macro modules: Trial.bas"


def test_audit5_an_excel_already_open_is_left_alone(tmp_path):
    """The script uses only an Excel it started: one already open (the planner's own) is never hidden or used."""
    run, seen = _excel(["SHARED"], save=False)
    with pytest.raises(stpmacro.MacroError, match="Close every Excel window"):
        stpmacro.build(str(tmp_path), run=run)
    assert "if ($new.Count -eq 0) { Say 'SHARED'" in seen["script"]


def test_audit5_excel_s_error_carries_no_path_or_name(tmp_path):
    def run(script, env, timeout):
        return SimpleNamespace(lines=["PID 1", f"ERROR Cannot access '{env['TPT_MACRO_OUT']}'."], started=True,
                               timed_out=False)
    with pytest.raises(stpmacro.MacroError) as err:
        stpmacro.build(str(tmp_path), run=run)
    assert str(tmp_path) not in str(err.value) and "~tpt" not in str(err.value)


def test_audit5_a_name_taken_meanwhile_is_said_in_plain_words(tmp_path, monkeypatch):
    from rstools import fsutil
    run, _seen = _excel(["PID 1", "SAVED"])

    def taken(tmp, final):
        raise FileExistsError(final)
    monkeypatch.setattr(fsutil, "move_new", taken)
    with pytest.raises(stpmacro.MacroError, match="Another file took the name"):
        stpmacro.build(str(tmp_path), run=run)
    assert os.listdir(tmp_path) == []
