"""Help > Check this PC...: opening outputs in Excel and Word (rstools/checkpc/excel.py). The PowerShell child is
faked, so these run without Office; one test opens a real workbook and runs only where Excel is installed."""
from __future__ import annotations

import base64
import os
import sys
import threading
from typing import Dict, List, Optional

import pytest

from rstools.checkpc import excel

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the check works only on Windows")

# the user's own folders, as they are before each test is given its own (conftest._private_folders)
REAL_FOLDERS = {k: os.environ[k] for k in ("LOCALAPPDATA", "APPDATA", "HOME", "USERPROFILE") if k in os.environ}


class FakeStdout:
    """Gives its lines, then either ends or (hang=True) waits until the child is killed."""

    def __init__(self, lines: List[str], hang: bool) -> None:
        self.lines = list(lines)
        self.hang = hang
        self.killed = threading.Event()

    def __iter__(self):
        yield from (line + "\n" for line in self.lines)
        if self.hang:
            self.killed.wait(10)


class FakeChild:
    def __init__(self, lines: List[str], hang: bool = False) -> None:
        self.stdout = FakeStdout(lines, hang)
        self.was_killed = False

    def kill(self) -> None:
        self.was_killed = True
        self.stdout.killed.set()

    def wait(self, timeout: Optional[float] = None) -> int:
        return 0


@pytest.fixture
def fake(monkeypatch):
    """Records what each child was started with and answers with the lines given; nothing is ever ended for real."""
    state: Dict = {"lines": [], "hang": False, "starts": [], "kills": [], "children": [], "registered": True}

    def start(script, extra_env):
        state["starts"].append((script, dict(extra_env)))
        child = FakeChild(state["lines"], state["hang"])
        state["children"].append(child)
        return child

    monkeypatch.setattr(excel, "start", start)
    monkeypatch.setattr(excel, "kill", lambda pid: state["kills"].append(pid))
    monkeypatch.setattr(excel, "running_office", lambda pid: True)
    monkeypatch.setattr(excel, "GRACE", 0.0)
    monkeypatch.setattr(excel, "registered", lambda progid: state["registered"])
    return state


def test_environment_with_full_language_and_both_installed(fake):
    fake["lines"] = ["MODE FullLanguage", "PS 5.1.26100.1", "PID 4100", "EXCEL installed 16.0 19127",
                     "PID 4200", "WORD installed 16.0 16.0.19127.20000"]
    env = excel.environment()
    assert env == excel.OfficeEnv("FullLanguage", "5.1.26100.1", "installed", "16.0 (build 19127)",
                                  "installed", "16.0 (build 16.0.19127.20000)", "")
    script, extra = fake["starts"][0]
    assert extra == {excel.APPS_ENV: "EXCEL WORD"}
    assert "Excel.Application" in script and "ExecutionPolicy" not in script
    assert fake["kills"] == [4100, 4200]        # still running after the grace: ended, and only those two


def test_constrained_language_is_blocked_with_a_note(fake):
    fake["lines"] = ["MODE ConstrainedLanguage", "PS 5.1.19041.1",
                     "EXCEL blocked Cannot create type. Only core types are supported in this language mode.",
                     "WORD blocked Cannot create type."]
    env = excel.environment()
    assert (env.language_mode, env.excel, env.word) == ("ConstrainedLanguage", "blocked", "blocked")
    assert "Constrained Language Mode" in env.note and "not allowed" in env.note


def test_not_installed_is_told_by_the_registry(fake):
    fake["registered"] = False
    fake["lines"] = ["MODE FullLanguage", "PS 5.1.26100.1"]
    env = excel.environment()
    assert (env.excel, env.word, env.excel_version, env.note) == ("not installed", "not installed", "", "")
    assert fake["starts"][0][1] == {excel.APPS_ENV: ""}


def test_installed_but_not_startable_is_blocked(fake):
    fake["lines"] = ["MODE FullLanguage", "PS 5.1", "EXCEL blocked Access is denied.", "WORD installed 16.0 1"]
    env = excel.environment()
    assert (env.excel, env.word) == ("blocked", "installed")
    assert env.note.startswith("Excel is installed but could not be started")


def test_powershell_that_cannot_start(monkeypatch):
    def refuse(script, extra_env):
        raise OSError("blocked by policy")
    monkeypatch.setattr(excel, "start", refuse)
    monkeypatch.setattr(excel, "registered", lambda progid: True)
    env = excel.environment()
    assert (env.language_mode, env.excel, env.word) == ("", "unknown", "unknown")
    assert "could not be started" in env.note
    assert excel.open_file("out.xlsx").state == "blocked"


def test_open_file_opened(fake, tmp_path):
    fake["lines"] = ["PID 5000", "OPENED 1534 3"]
    path = str(tmp_path / "Stats Pack.xlsx")
    result = excel.open_file(path)
    assert result == excel.OpenResult("workbook", "opened", 1.53, "", 3)
    script, extra = fake["starts"][0]
    assert extra == {excel.PATH_ENV: os.path.abspath(path)}
    assert path not in script and str(tmp_path) not in script and "Stats Pack" not in script
    assert "ExecutionPolicy" not in script
    assert "Workbooks.Open($p, 0, $true)" in script and "AutomationSecurity = 3" in script
    assert fake["kills"] == [5000]


def test_open_word_document(fake, tmp_path):
    fake["lines"] = ["PID 6000", "OPENED 900 0"]
    result = excel.open_file(str(tmp_path / "book.DOCX"))
    assert (result.kind, result.state, result.seconds, result.sheets) == ("document", "opened", 0.9, 0)
    script = fake["starts"][0][0]
    assert "Word.Application" in script and "Documents.Open($p, $false, $true, $false)" in script


def test_error_message_has_paths_and_names_masked(fake, tmp_path, monkeypatch):
    monkeypatch.setenv("USERNAME", "jbloggs")
    monkeypatch.setenv("COMPUTERNAME", "WORKPC42")
    path = str(tmp_path / "My Outputs" / "Berth list.xlsx")
    folder = os.path.dirname(path)
    fake["lines"] = ["PID 5100",
                     f"ERROR We found a problem with '{path}'. See {folder} and \\\\server\\share\\x.xlsx, "
                     "or D:\\Data\\jbloggs\\a.xlsx. Asked WORKPC42."]
    result = excel.open_file(path)
    assert result.state == "error"
    assert result.detail == ("We found a problem with '<file>'. See <file> and <file>, or <file>. "
                             "Asked <name>.")
    for leak in ("jbloggs", "WORKPC42", "Berth list", "server", ":\\"):
        assert leak not in result.detail


def test_a_hang_is_a_prompt_and_ends_only_that_office(fake):
    fake["lines"] = ["PID 7777"]
    fake["hang"] = True
    result = excel.open_file("C:\\work\\out.xlsm", timeout=0.3)
    assert result == excel.OpenResult("workbook", "prompt", 0.0, "stopped after 0.3 s")
    assert fake["kills"] == [7777]
    assert fake["children"][0].was_killed


def test_a_hang_with_no_pid_ends_nothing_but_the_child(fake):
    fake["hang"] = True
    result = excel.open_file("C:\\work\\out.xlsx", timeout=0.2)
    assert result.state == "prompt" and fake["kills"] == []
    assert fake["children"][0].was_killed


def test_blocked_shared_and_silent_children(fake):
    fake["lines"] = ["BLOCKED Retrieving the COM class factory failed"]
    assert excel.open_file("a.xlsx").state == "blocked"
    fake["lines"] = ["SHARED"]
    shared = excel.open_file("a.docx")
    assert shared.state == "skipped" and "already open" in shared.detail
    fake["lines"] = []
    assert excel.open_file("a.xlsx").state == "error"
    assert fake["kills"] == []


def test_not_installed_and_unknown_kinds(fake):
    assert excel.open_file("trains.csv") == excel.OpenResult("workbook", "skipped", 0.0, "")
    assert excel.open_file("print.pdf").state == "skipped"
    fake["registered"] = False
    assert excel.open_file("out.xlsx").state == "not installed"
    assert fake["starts"] == []


def test_open_files_stops_partway(fake):
    fake["lines"] = ["PID 1", "OPENED 10 1"]
    stop = threading.Event()
    seen = []

    def progress(done, total):
        seen.append((done, total))
        if done == 2:
            stop.set()

    results = excel.open_files(["a.xlsx", "b.docx", "c.xlsx", "d.docx"], progress=progress, stop=stop)
    assert [r.state for r in results] == ["opened", "opened", "skipped", "skipped"]
    assert [r.kind for r in results] == ["workbook", "document", "workbook", "document"]
    assert seen == [(1, 4), (2, 4), (3, 4), (4, 4)]
    assert len(fake["starts"]) == 2


def test_the_child_is_started_hidden_with_the_script_encoded(monkeypatch):
    seen = {}

    class Popen:
        def __init__(self, args, **kw):
            seen["args"], seen["kw"] = args, kw
    monkeypatch.setattr(excel.subprocess, "Popen", Popen)
    excel.start(excel.open_script("EXCEL"), {excel.PATH_ENV: "C:\\x\\y.xlsx"})
    args, kw = seen["args"], seen["kw"]
    assert args[0].lower().endswith("\\system32\\windowspowershell\\v1.0\\powershell.exe")
    assert args[1:4] == ["-NoProfile", "-NonInteractive", "-EncodedCommand"]
    assert not any("executionpolicy" in a.lower() for a in args)
    assert base64.b64decode(args[4]).decode("utf-16-le") == excel.open_script("EXCEL")
    assert kw["creationflags"] == 0x08000000 | 0x4000
    assert kw["env"][excel.PATH_ENV] == "C:\\x\\y.xlsx"
    for tag in ("EXCEL", "WORD"):
        assert "@" not in excel.open_script(tag).replace("@(", "")


def test_end_office_waits_then_ends(monkeypatch):
    kills: List[int] = []
    alive = iter([True, False, False])
    monkeypatch.setattr(excel, "kill", kills.append)
    monkeypatch.setattr(excel, "running_office", lambda pid: next(alive))
    excel.end_office(42, grace=5.0)
    assert kills == []                         # closed by itself in time
    monkeypatch.setattr(excel, "running_office", lambda pid: True)
    excel.end_office(43, grace=0.0)
    assert kills == [43]


def test_a_hidden_excel_is_never_told_to_hide():
    # (5.0.40) Excel started this way is hidden already; told so again, real Excel refused the calls after it, so
    # Check this PC... said a good file would not open. Two scripts start Excel: this one and the macro workbook's.
    from rstools import stpmacro
    for script in (excel.open_script("EXCEL"), excel.open_script("WORD"), stpmacro._SCRIPT):
        hides = [x.strip() for x in script.splitlines() if "$app.Visible =" in x]
        assert hides and all(x.startswith("if ($app.Visible)") for x in hides)


def test_running_office_is_false_for_this_python():
    assert not excel.running_office(os.getpid())         # running, but not Excel or Word
    assert not excel.running_office(0x7FFFFFF0)


@pytest.mark.skipif(not excel.registered("Excel.Application"), reason="Excel is not installed on this PC")
def test_really_opens_a_workbook(tmp_path, monkeypatch):
    from openpyxl import Workbook
    for name, value in REAL_FOLDERS.items():        # (Excel opens nothing with the suite's stand-in user folders)
        monkeypatch.setenv(name, value)
    book = Workbook()
    book.active["A1"] = "Check"
    path = str(tmp_path / "tiny.xlsx")
    book.save(path)
    result = excel.open_file(path)
    assert (result.state, result.sheets) == ("opened", 1), result


def test_a_message_box_office_stops_at_ends_the_run_at_once(fake, monkeypatch):
    # (18 Dec 2026) hidden, Excel waits on a message box (a macro's error) for ever: the run looks for one and ends
    fake["lines"], fake["hang"] = ["PID 4100"], True
    monkeypatch.setattr(excel, "DIALOG_EVERY", 0.05)
    said = "Microsoft Visual Basic: Compile error: Variable not defined"
    monkeypatch.setattr(excel, "dialog_text", lambda pid: said if pid == 4100 else "")
    ran = excel.run("script", {}, 60.0, dialogs=True)
    assert ran.dialog == "Microsoft Visual Basic: Compile error: Variable not defined"
    assert fake["children"][0].was_killed and fake["kills"] == [4100]


def test_a_message_box_the_script_expects_counts_only_once_it_has_stayed_up(fake, monkeypatch):
    # (5.0.66) the compiler's own box is up until Excel closes: a look that fell on it ended the run before the script
    # had named the faulty line, about one run in five
    fake["lines"], fake["hang"] = ["PID 4100"], True
    monkeypatch.setattr(excel, "DIALOG_EVERY", 0.02)
    monkeypatch.setattr(excel, "EXPECTED_FOR", 0.3)
    looks = []
    said = "Microsoft Visual Basic for Applications: Compile error: ByRef argument type mismatch"
    # (the first look catches the box as it opens, with its title and not yet its words)
    monkeypatch.setattr(excel, "dialog_text", lambda pid: said if looks.append(pid) or len(looks) > 1 else said[:38])
    ran = excel.run("script", {}, 60.0, dialogs=True, expected="Microsoft Visual Basic for Applications: Compile")
    assert len(looks) > 3 and ran.dialog == said and fake["kills"] == [4100]     # (seen many times before it counted)


def test_another_message_box_still_ends_the_run_at_once(fake, monkeypatch):
    fake["lines"], fake["hang"] = ["PID 4100"], True
    monkeypatch.setattr(excel, "DIALOG_EVERY", 0.02)
    looks = []
    monkeypatch.setattr(excel, "dialog_text", lambda pid: looks.append(pid) or "Microsoft Excel: Out of memory")
    ran = excel.run("script", {}, 60.0, dialogs=True, expected="Microsoft Visual Basic for Applications: Compile")
    assert looks == [4100] and ran.dialog == "Microsoft Excel: Out of memory"


def test_without_dialogs_the_run_never_looks_for_one(fake, monkeypatch):
    fake["lines"] = ["PID 4100", "SAVED"]
    monkeypatch.setattr(excel, "dialog_text", lambda pid: pytest.fail("looked for a message box"))
    ran = excel.run("script", {}, 60.0)
    assert ran.lines == ["PID 4100", "SAVED"] and ran.dialog == "" and not ran.timed_out


def test_dialog_text_reads_a_real_message_box_of_a_process():
    # a message box of this process (on run_tests.py's private desktop), read as Excel's would be, then closed
    import ctypes
    import time
    user = ctypes.windll.user32
    title = f"TPT test message {os.getpid()}"
    shown = threading.Thread(target=user.MessageBoxW, args=(None, "Compile error:\n\nVariable  not defined", title, 0),
                             daemon=True)
    shown.start()
    deadline, text = time.monotonic() + 20, ""
    while time.monotonic() < deadline and not text:
        text = excel.dialog_text(os.getpid())
        time.sleep(0.05)
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and shown.is_alive():
        user.PostMessageW(user.FindWindowW("#32770", title), 0x0010, 0, 0)     # WM_CLOSE (an OK box closes)
        shown.join(0.2)
    assert text == f"{title}: Compile error: Variable not defined"
    assert not shown.is_alive() and excel.dialog_text(os.getpid()) == "" and excel.dialog_text(4) == ""
