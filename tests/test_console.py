"""IMP-12: the command line from a Command Prompt (rstools.console, and TrainPlanningTools-cli.exe since 3.42.145)."""
import io
import os
import re
import sys
import types

import pytest

from rstools import console

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_ancestors_nearest_first_and_limited():
    parents = {10: 9, 9: 8, 8: 7, 7: 6, 6: 5, 5: 0}
    assert console.ancestors(10, parents) == [9, 8, 7, 6]
    assert console.ancestors(10, parents, levels=2) == [9, 8]
    assert console.ancestors(5, parents) == []
    assert console.ancestors(42, parents) == []


def test_ancestors_stop_at_a_loop():
    """Windows reuses process numbers, so a parent map can loop: the walk stops instead of going round."""
    assert console.ancestors(3, {3: 2, 2: 1, 1: 2}) == [2, 1]
    assert console.ancestors(3, {3: 3}) == [3]


@pytest.fixture
def streams():
    """A stand-in for the sys module's streams (pytest swaps the real ones while it captures output)."""
    return types.SimpleNamespace(stdout=io.StringIO(), stderr=io.StringIO())


def test_attach_fills_only_the_missing_streams(streams):
    err = streams.stderr
    shown = io.StringIO()
    assert console.attach(True, False, attach_parent=lambda: True, open_console=lambda: shown, streams=streams)
    assert streams.stdout is shown and streams.stderr is err      # stderr was sent to a file: left there


def test_attach_does_nothing_when_both_streams_are_there(streams):
    out, err = streams.stdout, streams.stderr
    asked = []
    assert not console.attach(False, False, attach_parent=lambda: asked.append(1) or True,
                              open_console=io.StringIO, streams=streams)
    assert asked == [] and streams.stdout is out and streams.stderr is err


@pytest.mark.parametrize("joined, opened", [(False, io.StringIO()), (True, None)])
def test_attach_without_a_console_leaves_the_streams(streams, joined, opened):
    """Started from Explorer (no console above it), or the console cannot be opened: nothing changes."""
    out, err = streams.stdout, streams.stderr
    assert not console.attach(True, True, attach_parent=lambda: joined, open_console=lambda: opened,
                              streams=streams)
    assert streams.stdout is out and streams.stderr is err


def test_attach_parent_is_false_off_windows(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    assert console._attach_parent() is False


@pytest.mark.skipif(sys.platform != "win32", reason="Windows process list")
def test_the_process_list_has_this_process_and_its_parent():
    parents = console._parents()
    assert parents.get(os.getpid()) == os.getppid()


def test_the_entry_point_attaches_only_for_a_command(monkeypatch):
    """No arguments opens the window (no console wanted); any command asks for the missing streams."""
    import TrainPlanningTools as tpt
    calls = []
    monkeypatch.setattr("rstools.console.attach", lambda o, e: calls.append((o, e)))
    monkeypatch.setattr(tpt, "_NO_STDOUT", True)
    monkeypatch.setattr(tpt, "_NO_STDERR", False)
    monkeypatch.setattr(tpt, "close_splash", lambda: None)
    monkeypatch.setattr(tpt, "_open_window", lambda: calls.append("window"))
    tpt.main([])
    assert calls == ["window"]
    with pytest.raises(SystemExit):
        tpt.main(["nosuchcommand"])
    assert calls == ["window", (True, False)]


def test_the_console_exe_shows_the_options_and_prints_the_version(monkeypatch, capsys):
    """TrainPlanningTools-cli.exe started with no options shows them (a console program has no window to open), and
    --version prints the version for IT and scripts."""
    import TrainPlanningTools as tpt
    from cwn_compare import __version__
    monkeypatch.setattr(tpt, "close_splash", lambda: None)
    monkeypatch.setattr("rstools.console.attach", lambda o, e: None)
    monkeypatch.setattr(tpt, "_open_window", lambda: pytest.fail("a window was opened"))
    monkeypatch.setattr(sys, "executable",
                        os.path.join("C:\\Apps", "Train Planning Tools", "TrainPlanningTools-cli.exe"))
    with pytest.raises(SystemExit) as stop:
        tpt.main([])
    assert stop.value.code == 0 and "--original" in capsys.readouterr().out
    for flag in ("--version", "-V"):
        tpt.main([flag])
        assert capsys.readouterr().out.strip() == f"Train Planning Tools {__version__}"


def test_the_console_exe_is_built_packaged_and_smoke_tested():
    """Both exes are built from the one spec into the app folder, and both builds run the console exe."""
    with open(os.path.join(ROOT, ".github", "workflows", "build-windows.yml"), encoding="utf-8") as f:
        workflow = f.read()
    with open(os.path.join(ROOT, "build_windows.bat"), encoding="utf-8") as f:
        bat = f.read()
    with open(os.path.join(ROOT, "packaging", "TrainPlanningTools.spec"), encoding="utf-8") as f:
        spec = f.read()
    for text in (workflow, bat):                         # the zip is made by make_portable.py in both builds
        assert re.search(r"python packaging[\\/]make_portable\.py dist\\TrainPlanningTools "
                         r"TrainPlanningTools-portable\.zip", text)
        assert "dist\\TrainPlanningTools\\TrainPlanningTools-cli.exe" in text and "--version" in text
    assert '_exe("TrainPlanningTools-cli", console=True)' in spec
    assert '_exe("TrainPlanningTools", console=False)' in spec
    assert not os.path.exists(os.path.join(ROOT, "packaging", "TrainPlanningTools-cli.cmd"))
