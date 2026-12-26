"""UXR-15: the command line's help and its answers to a mistake."""
import argparse
import re
import shlex

import pytest

from rstools.commands import COMMANDS
from rstools.commands.base import EXAMPLES, _Parser

ALL = ["", *(c for c in COMMANDS if c != "selftest")]


class _Parsed(BaseException):
    """The options were read: not an Exception, so nothing on the way out answers it as an error of a run."""


def _run(argv):
    import TrainPlanningTools as cli
    with pytest.raises(SystemExit) as stop:
        cli.main(argv)
    return stop.value.code


@pytest.mark.parametrize("command", ALL)
def test_every_command_has_help_with_a_whole_example_that_parses(command, monkeypatch, capsys):
    assert _run([command, "--help"] if command else ["--help"]) == 0
    text = capsys.readouterr().out
    line = next(row for row in text.splitlines() if row.startswith("example: "))
    assert line.endswith(EXAMPLES[command])
    assert not re.findall(r"\b[A-Z]+_[A-Z_]+\b", text), "a placeholder is the code's own name"

    def parsed(self, args=None, namespace=None):
        argparse.ArgumentParser.parse_args(self, args, namespace)
        raise _Parsed
    monkeypatch.setattr(_Parser, "parse_args", parsed)
    import TrainPlanningTools as cli
    with pytest.raises(_Parsed):
        cli.main(shlex.split(line)[2:])


def test_a_mistyped_command_is_answered_with_the_nearest(capsys):
    assert _run(["berthng"]) == 2
    err = capsys.readouterr().err
    assert "Did you mean berthing?" in err and "stationbook" not in err
    assert _run(["zzzz"]) == 2 and "Did you mean" not in capsys.readouterr().err


def test_a_mistake_is_said_without_the_usage_block(capsys):
    assert _run(["statspack", "--xml", "a.xml", "--trnt", "t.docx"]) == 2
    err = capsys.readouterr().err
    assert "Did you mean --trent?" in err and "usage:" not in err and len(err.splitlines()) == 2
    assert "Run TrainPlanningTools statspack --help" in err


@pytest.mark.parametrize("argv, says", [
    (["tovr", "a.xml"], "unknown command 'tovr': it is now changes-sheet."),
    (["day-merge", "a.vpt"], "unknown command 'day-merge': it is now merge-check."),
    (["timetable", "--s4-check", "a.xml", "--s4", "s4.pdf"], "--s4-check is now the section4 command"),
    (["timetable", "--s4", "s4.pdf", "--vpt", "a.vpt", "--s4-check=a.xml"], "section4 --vpt"),
    (["timetable", "--tpr-check", "a.xml", "--others", "b.vpt", "c.pdf"], "--others is now section4 --other-vpt."),
    (["section4", "--xml", "a.xml", "--other", "b.vpt"], "--other is now --other-vpt."),
    (["berthing", "--blank", "--operator", "TLGN"], "--operator is now --chart-operator."),
    (["stationbook", "--xml", "a.xml", "--station", "X", "--operator", "SNGX"], "--operator is now --title-operator."),
    (["stationbook", "--xml", "a.xml", "--station", "X", "--others", "b.xml"], "--others is now --merge."),
    (["stationbook", "--xml", "a.xml", "--station", "X", "--merge-xml", "b.xml"], "--merge-xml is now --merge."),
    (["statspack", "--xml", "a.xml", "--seats-corridor", "Brighton"], "--seats-corridor is now --capacity-corridor."),
])
def test_a_name_taken_out_in_5048_says_what_replaced_it(argv, says, capsys):
    """5.0.58: they were 'unknown command' with no hint, or suggested another option altogether (--operators for a
    berthing chart's --operator)."""
    assert _run(argv) == 2
    err = capsys.readouterr().err
    assert says in err and "Did you mean" not in err and "is required" not in err
    assert len(err.splitlines()) == 2 and "--help" in err


def test_the_names_taken_out_are_listed_nowhere_and_their_replacements_exist(capsys):
    from rstools import retired
    assert not set(retired.COMMANDS) & set(COMMANDS) and set(retired.COMMANDS.values()) <= set(COMMANDS)
    for command, gone in retired.OPTIONS.items():
        _run([command, "--help"])
        listed = set(re.findall(r"--[a-z0-9-]+", capsys.readouterr().out))
        assert not set(gone) & listed, command
        assert {now for now in gone.values() if now.startswith("--")} <= listed, command
