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
    monkeypatch.setattr("rstools.console.attach", lambda o, e: None)
    monkeypatch.setattr(tpt, "_open_window", lambda: pytest.fail("a window was opened"))
    monkeypatch.setattr(tpt, "_FROM_CLI", True)              # (started by the console launcher)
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
        assert re.search(r"python packaging[\\/]smoke\.py dist\\TrainPlanningTools", text)
    with open(os.path.join(ROOT, "packaging", "smoke.py"), encoding="utf-8") as f:
        smoke = f.read()                                 # (the console exe's checks: piped and sent to a file)
    assert '"TrainPlanningTools-cli.exe"' in smoke and 'run("--version")' in smoke
    assert 'run("--version", to_file=True)' in smoke
    assert '_exe("TrainPlanningTools-cli", cli_pyz, cli.scripts, console=True)' in spec
    assert "cli_launcher.py" in spec
    assert '_exe("TrainPlanningTools", pyz, a.scripts, console=False)' in spec
    assert not os.path.exists(os.path.join(ROOT, "packaging", "TrainPlanningTools-cli.cmd"))


def test_the_console_launcher_passes_on_output_arguments_and_exit_code(tmp_path):
    """TrainPlanningTools-cli.exe (packaging/cli_launcher.py) runs the app with its arguments and the marker, passes
    on what it prints (UTF-8 across chunk ends: en dashes and the like arrive whole) and ends with its exit code."""
    sys.path.insert(0, os.path.join(ROOT, "packaging"))
    import io

    import cli_launcher
    app = tmp_path / "app.py"                            # (a stand-in for the app: this Python runs it)
    app.write_text("import os, sys\n"
                   "sys.stdout.reconfigure(encoding='utf-8', newline='\\n')\n"
                   "sys.stderr.reconfigure(encoding='utf-8', newline='\\n')\n"
                   "print('args', sys.argv[1:], os.environ.get('TPT_CLI_PIPE'))\n"
                   "print('Saved: Berthing Chart \u2013 Brighton')\n"
                   "sys.stderr.write('error: wrong\\n')\nsys.exit(2)\n", encoding="utf-8")
    out, err = io.StringIO(), io.StringIO()
    assert cli_launcher.run([str(app), "berthing", "--blank"], sys.executable, out, err) == 2
    assert "args ['berthing', '--blank'] 1" in out.getvalue()
    assert "Saved: Berthing Chart \u2013 Brighton" in out.getvalue() and err.getvalue() == "error: wrong\n"


def test_the_console_launcher_says_when_the_app_is_missing(tmp_path):
    sys.path.insert(0, os.path.join(ROOT, "packaging"))
    import io

    import cli_launcher
    err = io.StringIO()
    assert cli_launcher.run([], str(tmp_path / "TrainPlanningTools.exe"), io.StringIO(), err) == 1
    assert err.getvalue().startswith("Error: TrainPlanningTools.exe is missing")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows jobs")
def test_the_console_launcher_ends_the_app_and_its_helpers_with_it():
    """The app runs in a Windows job that ends every process in it when the launcher's handle closes (Ctrl+C,
    closing the console window, the launcher ending), helper processes included, as when the app was the console
    exe itself."""
    import ctypes
    import subprocess
    sys.path.insert(0, os.path.join(ROOT, "packaging"))
    import cli_launcher
    child = ("import subprocess, sys, time;"
             " h = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']);"
             " print(h.pid, flush=True); time.sleep(60)")
    proc = subprocess.Popen([sys.executable, "-c", child], stdout=subprocess.PIPE)
    try:
        job = cli_launcher._job_for(proc)
        assert job
        assert proc.stdout is not None
        helper = int(proc.stdout.readline())
        kernel = ctypes.WinDLL("kernel32")
        kernel.OpenProcess.restype = ctypes.c_void_p
        held = kernel.OpenProcess(0x00100000, False, helper)          # SYNCHRONIZE: to wait for it to end
        kernel.CloseHandle(ctypes.c_void_p(job))
        proc.wait(10)                                                 # (it would sleep a minute)
        assert kernel.WaitForSingleObject(ctypes.c_void_p(held), 10000) == 0      # the helper ended too
        kernel.CloseHandle(ctypes.c_void_p(held))
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.stdout.close()
