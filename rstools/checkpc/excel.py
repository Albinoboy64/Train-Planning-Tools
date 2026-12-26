"""Opening the app's outputs in Excel and Word, for *Help > Check this PC...* (stage 2 of the plan to 5.0).

A planner runs this on their own work PC from the Help menu, and watches it run. That is the use Microsoft supports
for Office automation: a person at the PC, not a scheduled or unattended job (Office can wait for a dialog nobody
sees). It needs no extra package: Office is driven through its own COM automation from Windows PowerShell 5.1, which
every Windows PC has.

It works in layers, and reports what it finds rather than fighting the PC's settings:

1. `environment()` says what the PC allows before anything is opened: PowerShell's language mode (Constrained
   Language Mode, set by App Control or AppLocker, does not allow Office automation at all), the PowerShell version,
   and whether Excel and Word are installed (the registry, read from Python), can be started (installed but not
   startable means blocked) and which version and build they are.
2. `open_file()` opens one workbook in Excel or one document in Word, read-only, with macros switched off and no
   link updates, in a PowerShell child of its own with a time limit. It says whether the file opened cleanly (with
   the time it took and the number of worksheets), stopped at a prompt (the child ran out of time, almost always
   because Office is showing a repair or security dialog), failed (with Office's own reason) or was blocked.
   `DisplayAlerts` is switched off, but nothing depends on it either hiding or showing a repair prompt.
3. The app's own checks of the files (without Office) live elsewhere in `rstools.checkpc` and run in every case.

Each child notes the Office process it started, by its process number, as soon as it starts it. Only that process is
ever ended, and only when it is still running under the expected name; an Excel or Word the planner already has open
is never touched, and a Word that turns out to be the planner's own (Word can hand a script the copy that is already
running) is not used at all. Reasons from Office have file paths, the Windows user name and the PC name taken out,
so the report holds no paths or names. The file's path reaches the child through an environment variable, never
inside the script's text, and no PowerShell policy or setting is changed.
"""
from __future__ import annotations

import base64
import io
import os
import queue
import re
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from typing import IO, Callable, Dict, List, Optional, Protocol, Sequence, Set, Tuple

PATH_ENV = "TPT_OPEN_PATH"             # the file to open, handed to the child
APPS_ENV = "TPT_CHECK_APPS"            # which Office apps environment() should try ('EXCEL WORD')
FLAGS = 0x08000000 | 0x4000            # CREATE_NO_WINDOW, BELOW_NORMAL_PRIORITY_CLASS
GRACE = 5.0                            # seconds Office has to close by itself after a normal finish
IMAGES = {"EXCEL": "excel.exe", "WORD": "winword.exe"}
PROGIDS = {"EXCEL": "Excel.Application", "WORD": "Word.Application"}
KINDS = {".xlsx": "EXCEL", ".xlsm": "EXCEL", ".docx": "WORD"}


@dataclass
class OfficeEnv:
    language_mode: str      # 'FullLanguage', 'ConstrainedLanguage', ... or '' if PowerShell could not be asked
    powershell: str         # PowerShell version text, '' if unknown
    excel: str              # 'installed' | 'not installed' | 'blocked' | 'unknown'
    excel_version: str      # e.g. '16.0 (build 19127)', '' if not known
    word: str               # same values as excel
    word_version: str
    note: str               # one plain sentence when something is blocked or unknown, else ''


@dataclass
class OpenResult:
    kind: str               # 'workbook' | 'document'
    state: str              # 'opened' | 'prompt' | 'error' | 'blocked' | 'not installed' | 'skipped'
    seconds: float          # time Workbooks.Open/Documents.Open took (0.0 when it did not open)
    detail: str             # 'error': Office's reason, paths and names masked; 'prompt': 'stopped after N s'
    sheets: int = 0         # worksheets in a workbook; 0 for a document


# ---- the PowerShell scripts (plain ASCII; the path comes from the environment) ----

_COMMON = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
function Say([string]$t) { try { [Console]::Out.WriteLine($t); [Console]::Out.Flush() } catch { Write-Output $t } }
function Inner($e) {
    while ($e.InnerException) { $e = $e.InnerException }
    return (($e.Message -replace '\s+', ' ').Trim())
}
function Ids([string]$image) {
    return @(Get-Process -Name $image -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
}
function Release($o) {
    if ($o -ne $null) { try { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($o) } catch {} }
}
"""

_ENVIRONMENT = _COMMON + r"""
Say ('MODE ' + $ExecutionContext.SessionState.LanguageMode)
Say ('PS ' + $PSVersionTable.PSVersion)
foreach ($tag in (-split "$env:TPT_CHECK_APPS")) {
    $progid = 'Word.Application'; $image = 'WINWORD'
    if ($tag -eq 'EXCEL') { $progid = 'Excel.Application'; $image = 'EXCEL' }
    $before = Ids $image
    try { $app = New-Object -ComObject $progid } catch { Say ($tag + ' blocked ' + (Inner $_.Exception)); continue }
    $new = @(Ids $image | Where-Object { $before -notcontains $_ })
    if ($new.Count -eq 1) { Say ('PID ' + $new[0]) }
    $v = ''; $b = ''
    try { $v = [string]$app.Version; $b = [string]$app.Build } catch {}
    Say ($tag + ' installed ' + $v + ' ' + $b)
    if ($new.Count -gt 0) { try { $app.Quit() } catch {} }
    Release $app; $app = $null
}
[GC]::Collect(); [GC]::WaitForPendingFinalizers()
"""

_OPEN = _COMMON + r"""
$p = $env:TPT_OPEN_PATH
$before = Ids '@IMAGE@'
try { $app = New-Object -ComObject '@PROGID@' } catch { Say ('BLOCKED ' + (Inner $_.Exception)); exit 0 }
$new = @(Ids '@IMAGE@' | Where-Object { $before -notcontains $_ })
if ($new.Count -eq 0) { Say 'SHARED'; Release $app; exit 0 }
if ($new.Count -eq 1) { Say ('PID ' + $new[0]) }
$file = $null
try {
    if ($app.Visible) { $app.Visible = $false }     # (hidden already: told again, Excel refuses the next calls)
    $app.DisplayAlerts = @ALERTS_OFF@
    $app.AutomationSecurity = 3
    $watch = [System.Diagnostics.Stopwatch]::StartNew()
    $file = @OPEN@
    $watch.Stop()
    Say ('OPENED ' + $watch.ElapsedMilliseconds + ' ' + (@SHEETS@))
} catch {
    Say ('ERROR ' + (Inner $_.Exception))
} finally {
    if ($file -ne $null) { try { $file.Close(@NO_SAVE@) } catch {}; Release $file; $file = $null }
    try { $app.Quit() } catch {}
    Release $app; $app = $null
    [GC]::Collect(); [GC]::WaitForPendingFinalizers()
}
"""

_PARTS = {
    "EXCEL": {"@IMAGE@": "EXCEL", "@PROGID@": "Excel.Application", "@ALERTS_OFF@": "$false",
              "@OPEN@": "$app.Workbooks.Open($p, 0, $true)", "@SHEETS@": "$file.Worksheets.Count",
              "@NO_SAVE@": "$false"},
    "WORD": {"@IMAGE@": "WINWORD", "@PROGID@": "Word.Application", "@ALERTS_OFF@": "0",
             "@OPEN@": "$app.Documents.Open($p, $false, $true, $false)", "@SHEETS@": "0", "@NO_SAVE@": "0"},
}


def open_script(tag: str) -> str:
    """The child script that opens one file in Excel ('EXCEL') or Word ('WORD')."""
    text = _OPEN
    for key, value in _PARTS[tag].items():
        text = text.replace(key, value)
    return text


# ---- starting and watching a child ----

class Child(Protocol):
    stdout: Optional[IO[str]]

    def kill(self) -> None: ...

    def wait(self, timeout: Optional[float] = None) -> int: ...


def powershell_exe() -> str:
    root = os.environ.get("SystemRoot") or os.environ.get("windir") or r"C:\Windows"
    return os.path.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")


def start(script: str, extra_env: Dict[str, str]) -> Child:
    """Start Windows PowerShell on `script`, hidden and at below-normal priority, with `extra_env` added. Only its
    output is read: what it writes to stderr (progress records, PowerShell's own errors) is not needed and is let go,
    so it can neither fill a pipe nor break into a result line."""
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    return subprocess.Popen([powershell_exe(), "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
                            env=dict(os.environ, **extra_env), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
                            creationflags=FLAGS)


@dataclass
class _Ran:
    lines: List[str]
    pids: List[int]
    timed_out: bool
    started: bool = True
    dialog: str = ""                    # the text of a message box Office stopped at (run(..., dialogs=True))


def _read_lines(stream: Optional[IO[str]], out: "queue.Queue[Optional[str]]") -> None:
    try:
        if stream is not None:
            for line in stream:
                out.put(line.rstrip("\r\n"))
            if isinstance(stream, io.IOBase):       # (the child has no more to say)
                stream.close()
    except (OSError, ValueError):
        pass
    finally:
        out.put(None)


def run(script: str, extra_env: Dict[str, str], timeout: float, dialogs: bool = False,
        expected: str = "") -> _Ran:
    """Run one child, reading its lines as they come so a `PID n` line is known even if Office then hangs. Out of
    time, the child and the Office process it named are ended; after a normal finish, that process gets a few seconds
    to close by itself and is then ended. `dialogs`: (18 Dec 2026) every second, look for a message box the Office
    process is showing (hidden, Office waits on it for ever: a macro's error, say); if there is one, its text goes in
    `dialog` and both are ended at once, as when out of time. `expected`: the start of a message box the script
    means Office to show and deals with itself (the compiler's, when a fault is looked for): it counts only once
    it has stayed up for EXPECTED_FOR seconds."""
    try:
        child = start(script, extra_env)
    except OSError:
        return _Ran([], [], False, started=False)
    lines: "queue.Queue[Optional[str]]" = queue.Queue()
    threading.Thread(target=_read_lines, args=(child.stdout, lines), daemon=True).start()
    ran = _Ran([], [], False)
    deadline = time.monotonic() + timeout
    first_seen = 0.0                    # when the expected message box was first seen
    while True:
        left = max(0.0, deadline - time.monotonic())
        try:
            line = lines.get(timeout=min(left, DIALOG_EVERY) if dialogs else left)
        except queue.Empty:
            if dialogs and time.monotonic() < deadline:
                ran.dialog = next(filter(None, (dialog_text(pid) for pid in ran.pids)), "")
                # (a box caught as it opens has its title and not yet its words)
                if ran.dialog and expected and (ran.dialog.startswith(expected) or expected.startswith(ran.dialog)):
                    first_seen = first_seen or time.monotonic()
                    if time.monotonic() - first_seen < EXPECTED_FOR:
                        ran.dialog = ""
                if not ran.dialog:
                    continue
            ran.timed_out = True
            break
        if line is None:
            break
        ran.lines.append(line)
        if line.startswith("PID ") and line[4:].strip().isdecimal():
            ran.pids.append(int(line[4:]))
    _finish(child, ran.timed_out)
    for pid in ran.pids:
        end_office(pid, grace=0.0 if ran.timed_out else GRACE)
    return ran


def _finish(child: Child, timed_out: bool) -> None:
    if timed_out:
        try:
            child.kill()
        except OSError:
            pass
    try:
        child.wait(timeout=GRACE)
    except subprocess.TimeoutExpired:
        child.kill()


# ---- ending the one Office process the check started ----

def running_office(pid: int) -> bool:
    """True while process `pid` is running and is Excel or Word (so a reused number is never ended)."""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes
    from rstools import winapi
    kernel = winapi.dll("kernel32")
    handle = kernel.OpenProcess(0x1000, False, pid)           # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return False
    try:
        code = wintypes.DWORD()
        if not kernel.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value != 259:    # STILL_ACTIVE
            return False
        size = wintypes.DWORD(1024)
        name = ctypes.create_unicode_buffer(size.value)
        if not kernel.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(size)):
            return False
        return os.path.basename(name.value).lower() in IMAGES.values()
    finally:
        kernel.CloseHandle(handle)


def kill(pid: int) -> None:
    """End process `pid` and anything it started."""
    root = os.environ.get("SystemRoot") or r"C:\Windows"
    try:
        subprocess.run([os.path.join(root, "System32", "taskkill.exe"), "/PID", str(pid), "/T", "/F"],
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=30, creationflags=FLAGS, check=False)
    except (OSError, subprocess.TimeoutExpired):
        pass


DIALOG_EVERY = 1.0                      # seconds between looks for a message box (run(..., dialogs=True))
EXPECTED_FOR = 30.0                     # seconds a message box the script expects may stay up before it counts


def dialog_text(pid: int) -> str:
    """The title and text of a message box process `pid` shows (a top-level dialog window, class #32770, shown or
    not, or one of Office's own, class NUIDialog, on the screen), joined with ': ', or '' when it
    shows none. Windows only."""
    if sys.platform != "win32":
        return ""
    import ctypes
    from ctypes import wintypes
    from rstools import winapi
    user = winapi.dll("user32")
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    found: List[str] = []

    def text_of(hwnd: int) -> str:
        buf = ctypes.create_unicode_buffer(1024)
        user.GetWindowTextW(hwnd, buf, 1024)
        return buf.value.strip()

    def class_of(hwnd: int) -> str:
        buf = ctypes.create_unicode_buffer(64)
        user.GetClassNameW(hwnd, buf, 64)
        return buf.value

    def child(hwnd: int, _l: int) -> bool:
        if class_of(hwnd) == "Static" and text_of(hwnd):
            found.append(text_of(hwnd))
        return True

    def top(hwnd: int, _l: int) -> bool:
        owner = wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        kind = class_of(hwnd) if owner.value == pid and not found else ""
        if kind == "#32770" or (kind == "NUIDialog" and user.IsWindowVisible(hwnd)):   # (Office's own kind has no
            found.append(text_of(hwnd) or "a message")                                 # text to read: its title only)
            user.EnumChildWindows(hwnd, proc(child), 0)
        return True
    user.EnumWindows(proc(top), 0)
    return ": ".join(" ".join(t.split()) for t in found if t)


def end_office(pid: int, grace: float) -> None:
    """Give Office `grace` seconds to close by itself, then end it if it is still there."""
    deadline = time.monotonic() + grace
    while running_office(pid) and time.monotonic() < deadline:
        time.sleep(0.2)
    if running_office(pid):
        kill(pid)


# ---- masking paths and names ----

_QUOTED_PATH = re.compile(r"""(['"])(?:[A-Za-z]:[\\/]|\\\\)[^'"\r\n]*\1""")
_PATH = re.compile(r"""(?:(?<![A-Za-z0-9])[A-Za-z]:[\\/]|\\\\)(?:[^\s'"<>|,;]*[^\s'"<>|,;.])?""")


def mask(text: str, path: str = "") -> str:
    """`text` with the file's path, its folder, anything else that looks like a path, the Windows user name and the
    PC name replaced, so a report carries no paths or names."""
    if path:
        full = os.path.abspath(path)
        for literal in (full, full.replace("\\", "/"), path, os.path.dirname(full), os.path.basename(full)):
            if literal:
                text = re.sub(re.escape(literal), "<file>", text, flags=re.IGNORECASE)
    text = _QUOTED_PATH.sub(lambda m: m.group(1) + "<file>" + m.group(1), text)
    text = _PATH.sub("<file>", text)
    for var in ("USERNAME", "COMPUTERNAME"):
        name = os.environ.get(var, "")
        if len(name) >= 2:
            text = re.sub(r"(?<![A-Za-z0-9])" + re.escape(name) + r"(?![A-Za-z0-9])", "<name>", text,
                          flags=re.IGNORECASE)
    return text


# ---- the environment ----

def registered(progid: str) -> bool:
    """Whether Windows knows the COM class `progid` (HKEY_CLASSES_ROOT\\<progid>\\CLSID), in either registry view."""
    if sys.platform != "win32":
        return False
    import winreg
    for view in (0, winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, progid + r"\CLSID", 0, winreg.KEY_READ | view):
                return True
        except OSError:
            continue
    return False


def _version(rest: str) -> str:
    parts = rest.split()
    if not parts:
        return ""
    return f"{parts[0]} (build {parts[1]})" if len(parts) > 1 else parts[0]


def _app_states(lines: Sequence[str], tags: Set[str]) -> Dict[str, Tuple[str, str]]:
    states: Dict[str, Tuple[str, str]] = {}
    for line in lines:
        tag, _, rest = line.partition(" ")
        word, _, more = rest.partition(" ")
        if tag in tags and word == "installed":
            states[tag] = ("installed", _version(more))
        elif tag in tags and word == "blocked":
            states[tag] = ("blocked", "")
    return states


def _note(env: OfficeEnv, started: bool) -> str:
    if env.language_mode == "ConstrainedLanguage":
        return ("PowerShell runs in Constrained Language Mode on this PC, so Office automation is not allowed and "
                "only the app's own checks of the files run.")
    if not started:
        return "PowerShell could not be started, so Excel and Word could not be tried."
    blocked = [name for name, state in (("Excel", env.excel), ("Word", env.word)) if state == "blocked"]
    if blocked:
        return (f"{' and '.join(blocked)} {'is' if len(blocked) == 1 else 'are'} installed but could not be started "
                "from PowerShell, probably because of a policy on this PC.")
    if "unknown" in (env.excel, env.word) or not env.language_mode:
        return "PowerShell did not answer in time, so part of this could not be checked."
    return ""


def environment(timeout: float = 60.0) -> OfficeEnv:
    """What this PC allows: PowerShell's language mode and version, and Excel's and Word's state and version."""
    if sys.platform != "win32":
        return OfficeEnv("", "", "unknown", "", "unknown", "", "Office can only be checked on Windows.")
    tags = {tag for tag in ("EXCEL", "WORD") if registered(PROGIDS[tag])}
    ran = run(_ENVIRONMENT, {APPS_ENV: " ".join(sorted(tags))}, timeout)
    mode = next((line[5:].strip() for line in ran.lines if line.startswith("MODE ")), "")
    version = next((line[3:].strip() for line in ran.lines if line.startswith("PS ")), "")
    states = _app_states(ran.lines, tags)

    def state(tag: str) -> Tuple[str, str]:
        if tag not in tags:
            return ("not installed", "")
        if mode == "ConstrainedLanguage":
            return ("blocked", "")
        return states.get(tag, ("unknown", ""))

    excel, word = state("EXCEL"), state("WORD")
    env = OfficeEnv(mode, version, excel[0], excel[1], word[0], word[1], "")
    env.note = _note(env, ran.started)
    return env


# ---- opening files ----

def _result(kind: str, ran: _Ran, path: str, timeout: float) -> OpenResult:
    for line in ran.lines:
        word, _, rest = line.partition(" ")
        if word == "OPENED":
            ms, _, sheets = rest.partition(" ")
            return OpenResult(kind, "opened", round(int(ms) / 1000.0, 2) if ms.isdecimal() else 0.0, "",
                              int(sheets) if sheets.strip().isdecimal() else 0)
        if word == "ERROR":
            return OpenResult(kind, "error", 0.0, mask(rest.strip(), path) or "no reason given")
        if word == "BLOCKED":
            return OpenResult(kind, "blocked", 0.0, "")
        if word == "SHARED":
            return OpenResult(kind, "skipped", 0.0, "Word is already open; close it and check again")
    if not ran.started:
        return OpenResult(kind, "blocked", 0.0, "")
    if ran.timed_out:
        return OpenResult(kind, "prompt", 0.0, f"stopped after {timeout:g} s")
    return OpenResult(kind, "error", 0.0, "PowerShell stopped without an answer")


def open_file(path: str, timeout: float = 60.0) -> OpenResult:
    """Open `path` read-only in Excel (.xlsx, .xlsm) or Word (.docx) and say how it went."""
    tag = KINDS.get(os.path.splitext(path)[1].lower())
    kind = "document" if tag == "WORD" else "workbook"
    if tag is None or sys.platform != "win32":
        return OpenResult(kind, "skipped", 0.0, "")
    if not registered(PROGIDS[tag]):
        return OpenResult(kind, "not installed", 0.0, "")
    ran = run(open_script(tag), {PATH_ENV: os.path.abspath(path)}, timeout)
    return _result(kind, ran, path, timeout)


def open_files(paths: Sequence[str], timeout: float = 60.0,
               progress: Callable[[int, int], None] = lambda done, total: None,
               stop: Optional[threading.Event] = None) -> List[OpenResult]:
    """Open each file in turn, one child each; once `stop` is set, the rest are 'skipped'."""
    results: List[OpenResult] = []
    for path in paths:
        if stop is not None and stop.is_set():
            tag = KINDS.get(os.path.splitext(path)[1].lower())
            results.append(OpenResult("document" if tag == "WORD" else "workbook", "skipped", 0.0, ""))
        else:
            results.append(open_file(path, timeout))
        progress(len(results), len(paths))
    return results
