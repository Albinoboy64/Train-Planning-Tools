"""The STP macro workbook checked in real Excel, on made-up files (LibreOffice accepts VBA that Excel's compiler
refuses, so two of the six buttons could not run in Excel from 5.0.0 to 5.0.39).

    python packaging/macro_check_excel.py          the whole check, about four minutes
    python packaging/macro_check_excel.py --quick  only the workbook made, compiled and each button run once

It makes the workbook as the app does, has Excel compile every module (Debug > Compile), presses each button, and
then runs the macros' tests (tests/test_stpmacro_fn*.py) with Excel in LibreOffice's place, so each function's
results are compared with the app's.

Excel is hidden, is a copy of its own that opens only the made-up files, and is the only Excel ended: any other
that is open is left alone. It needs Excel and its setting 'Trust access to the VBA project object model', which
only the PC's owner turns on. packaging/prepush.py runs this check when the macros changed.

Exit code: 0 passed, 1 failed, 2 could not run here (no Excel, or the setting is off).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from typing import List, Optional, Sequence, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _p in (ROOT, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

CANNOT = 2
COMPILE_BOX = "Microsoft Visual Basic for Applications: Compile error"

# A test's profile folders are its own, but Excel started with them can neither save nor open some files.
REAL_FOLDERS = r"""
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$list = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\ProfileList'
$env:USERPROFILE = (Get-ItemProperty "$list\$sid").ProfileImagePath
$env:APPDATA = Join-Path $env:USERPROFILE 'AppData\Roaming'
$env:LOCALAPPDATA = Join-Path $env:USERPROFILE 'AppData\Local'
"""

# The Excel is known by its own window, not by what was not there before: other tests may start one too. $job names
# the modules, the calls and what to open; each call's result goes in the results file.
_SCRIPT = r"""
Add-Type -Namespace TPT -Name Win -MemberDefinition @'
[System.Runtime.InteropServices.DllImport("user32.dll")]
public static extern uint GetWindowThreadProcessId(System.IntPtr h, out uint p);
'@
$job = Get-Content -LiteralPath $env:TPT_MACRO_JOB -Raw -Encoding UTF8 | ConvertFrom-Json
$before = Ids 'EXCEL'
try { $app = New-Object -ComObject 'Excel.Application' } catch { Say 'NO-EXCEL'; exit 0 }
$xl = [uint32]0
[void][TPT.Win]::GetWindowThreadProcessId([IntPtr]$app.Hwnd, [ref]$xl)
if ($xl -eq 0 -or $before -contains [int]$xl) { Say 'SHARED'; Release $app; exit 0 }
Say ('PID ' + $xl)
$book = $null; $code = $null; $got = New-Object System.Collections.ArrayList
try {
    $app.DisplayAlerts = $false
    if ($job.book) { $book = $app.Workbooks.Open($job.book, 0, $true) } else { $book = $app.Workbooks.Add() }
    $project = $null
    try { $project = $book.VBProject; [void]$project.VBComponents.Count } catch { $project = $null }
    if ($project -eq $null) { Say 'NO-ACCESS' } else {
        foreach ($m in $job.modules) { [void]$project.VBComponents.Import($m) }
        if ($job.compile) {
            $code = $app.VBE.CommandBars.FindControl(1, 578)
            if ($code -eq $null) { throw 'Excel has no Debug > Compile command' }
            if ($code.Enabled) { $code.Execute() }
            $pane = $app.VBE.ActiveCodePane
            if ($code.Enabled) {
                [int]$l = 0; [int]$c1 = 0; [int]$m = 0; [int]$c2 = 0
                $pane.GetSelection([ref]$l, [ref]$c1, [ref]$m, [ref]$c2)
                throw ('not compiled: ' + $pane.CodeModule.Name + ': ' + $pane.CodeModule.Lines($l, 1).Trim())
            } else { Say 'COMPILED' }
        }
        foreach ($c in $job.calls) {
            $a = [object[]](@("'" + $book.Name + "'!" + $c[0] + '.' + $c[1]) + @($c[2]))
            for ($i = 1; $i -lt $a.Count; $i++) { if ($a[$i] -is [long]) { $a[$i] = [int]$a[$i] } }
            $r = [System.__ComObject].InvokeMember('Run', [Reflection.BindingFlags]::InvokeMethod, $null, $app, $a)
            if ($r -is [System.__ComObject]) { $r = 'object' }
            [void]$got.Add($r)
        }
        ConvertTo-Json -InputObject @($got) -Compress | Set-Content -LiteralPath $job.results -Encoding UTF8
        Say 'DONE'
    }
} catch {
    Say ('ERROR ' + (Inner $_.Exception))
} finally {
    Release $code
    if ($book -ne $null) { try { $book.Close($false) } catch {}; Release $book; $book = $null }
    try { $app.Quit() } catch {}
    Release $app; $app = $null
    [GC]::Collect(); [GC]::WaitForPendingFinalizers()
}
"""


class CannotRun(Exception):
    """Real Excel cannot be used here, and why."""


def run_vba(modules: Sequence[str], calls: Sequence[Tuple[str, str, Sequence]], folder: str, timeout: float = 600,
            book: str = "", compile_all: bool = False) -> List:
    """macro_check.run_vba in real Excel: the calls' results, with `modules` loaded into a new workbook (or `book`
    opened, with the ones it has); CannotRun where there is no Excel to use, RuntimeError when it fails."""
    from rstools.checkpc import excel
    work = tempfile.mkdtemp(prefix="excel-", dir=folder)
    copies = []
    for path in modules:                        # (Excel's import wants Windows line ends)
        with open(path, encoding="ascii") as fh:
            text = fh.read()
        copies.append(os.path.join(work, os.path.basename(path)))
        with open(copies[-1], "w", encoding="ascii", newline="\r\n") as fh:
            fh.write(text)
    job, results = os.path.join(work, "job.json"), os.path.join(work, "results.json")
    with open(job, "w", encoding="utf-8") as fh:
        json.dump({"modules": copies, "book": os.path.abspath(book) if book else "", "compile": compile_all,
                   "calls": [[m, n, [os.path.abspath(a) if isinstance(a, str) and os.path.isabs(a) else a
                                     for a in args]] for m, n, args in calls], "results": results}, fh)
    # (a function called without its button leaves the macros' step file, Common.TracePath, and the next real run on
    # this PC would say that one before it never ended; Excel's Temp is the real one, as a test's TEMP is)
    step = os.path.join(os.environ.get("TEMP", folder), "tpt-macro-step.txt")
    had = os.path.exists(step)
    # (the compiler's own message about a fault stays up, unseen, until Excel is closed a moment later: it is the
    # script that names the line, so that box is no stop; one look in five once fell on it and lost the line)
    ran = excel.run(excel._COMMON + REAL_FOLDERS + _SCRIPT, {"TPT_MACRO_JOB": job}, timeout, dialogs=True,
                    expected=COMPILE_BOX if compile_all else "")
    if not had and os.path.exists(step):
        os.remove(step)
    if not ran.started or "NO-EXCEL" in ran.lines:
        raise CannotRun("Excel could not be started here.")
    if "SHARED" in ran.lines:
        raise CannotRun("Excel gave a copy that was already open, so it was left alone.")
    if "NO-ACCESS" in ran.lines:
        raise CannotRun("Excel's setting 'Trust access to the VBA project object model' is off. Only the PC's owner "
                        "turns it on (File > Options > Trust Centre > Trust Centre Settings > Macro Settings).")
    if ran.dialog:
        raise RuntimeError(f"Excel stopped at a message: {ran.dialog}")
    bad = next((x for x in ran.lines if x.startswith("ERROR ")), "")
    if bad or "DONE" not in ran.lines or (compile_all and "COMPILED" not in ran.lines):
        raise RuntimeError(bad[6:] or ("Excel took too long" if ran.timed_out else f"No result: {ran.lines}"))
    with open(results, encoding="utf-8-sig") as fh:
        return json.load(fh)


def macro_tests() -> int:
    """The macros' own tests with Excel in LibreOffice's place (macro_check.run_vba reads TPT_MACRO_IN). A test that
    was skipped fails the run: nothing it covers was checked."""
    import glob
    files = sorted(glob.glob(os.path.join(ROOT, "tests", "test_stpmacro*.py")))
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:randomly", "-rs", *files], cwd=ROOT,
                          env={**os.environ, "TPT_MACRO_IN": "excel"}, capture_output=True, text=True, check=False)
    print(done.stdout[-6000:])
    if done.returncode == 0 and re.search(r"\d+ skipped", done.stdout):
        print("Some were skipped, so not every macro was checked.")
        return 1
    return int(done.returncode != 0)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--quick", action="store_true", help="not the functions' own tests")
    args = ap.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="tpt-macro-excel-") as folder:
        try:
            run_vba([], [], folder)
        except CannotRun as exc:
            print(f"The macros could not be checked in Excel: {exc}")
            return CANNOT
    if args.quick:
        os.environ["TPT_MACRO_IN"] = "excel"
        return subprocess.run([sys.executable, "-m", "pytest", "-q", os.path.join("tests", "test_stpmacro_excel.py")],
                              cwd=ROOT, check=False).returncode
    return macro_tests()


if __name__ == "__main__":
    sys.exit(main())
