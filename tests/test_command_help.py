"""UXR-15: the command line's help and its answers to a mistake."""
import argparse
import re
import shlex

import pytest

from rstools.commands import COMMANDS
from rstools.commands.base import EXAMPLES, _Parser

ALL = ["", *(c for c in COMMANDS if c != "selftest")]


class _Parsed(Exception):
    pass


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
    import rstools.commands.base as base
    monkeypatch.setattr(base, "_fail", lambda exc: (_ for _ in ()).throw(exc))
    import TrainPlanningTools as cli
    monkeypatch.setattr(cli, "_fail", lambda exc: (_ for _ in ()).throw(exc))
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
