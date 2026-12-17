"""The STP macro workbook (17 Dec 2026; the plan is in the owner's TPT plans, *STP macro plan*): a macro workbook the
owner makes with the app and copies to the shared drive for STP planners, who do not have the app. For now it holds
the trial only (vba/Trial.bas): it checks that Excel runs its macros from the shared drive.

The macros are plain text modules in vba/, shipped with the app. They are put into a new workbook by the Excel on
the PC the app runs on, through Windows PowerShell's automation (as Help > Check this PC opens files in Excel:
rstools.checkpc.excel), so making the workbook needs Excel, and Excel's *Trust access to the VBA project object
model* ticked (File > Options > Trust Center > Trust Center Settings > Macro Settings) on that PC only."""
from __future__ import annotations

import glob
import os
import shutil
import tempfile
import time
from typing import Callable, List, Optional

VBA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vba")
NAME = "STP macro workbook"
TIMEOUT = 300.0                         # seconds Excel has to make and save it


class MacroError(ValueError):
    """The STP macro workbook could not be made, with the reason and what to do."""


def modules() -> List[str]:
    """The macro modules the workbook gets, in name order."""
    return sorted(glob.glob(os.path.join(VBA, "*.bas")))


# plain ASCII; the paths come from the environment
_SCRIPT = r"""
$out = $env:TPT_MACRO_OUT
$before = Ids 'EXCEL'
try { $app = New-Object -ComObject 'Excel.Application' } catch { Say ('BLOCKED ' + (Inner $_.Exception)); exit 0 }
$new = @(Ids 'EXCEL' | Where-Object { $before -notcontains $_ })
if ($new.Count -eq 0) { Say 'SHARED'; Release $app; exit 0 }
if ($new.Count -eq 1) { Say ('PID ' + $new[0]) }
$book = $null
try {
    $app.Visible = $false
    $app.DisplayAlerts = $false
    $book = $app.Workbooks.Add()
    $project = $null
    try { $project = $book.VBProject; [void]$project.VBComponents.Count } catch { $project = $null }
    if ($project -eq $null) {
        Say 'NO-ACCESS'
    } else {
        foreach ($m in ($env:TPT_MACRO_MODULES -split '\|')) { [void]$project.VBComponents.Import($m) }
        [void]$app.Run("'" + $book.Name + "'!SetUp", $env:TPT_MACRO_VERSION)
        $book.SaveAs($out, 52)
        Say 'SAVED'
    }
} catch {
    Say ('ERROR ' + (Inner $_.Exception))
} finally {
    if ($book -ne $null) { try { $book.Close($false) } catch {}; Release $book; $book = $null }
    if ($new.Count -gt 0) { try { $app.Quit() } catch {} }
    Release $app; $app = $null
    [GC]::Collect(); [GC]::WaitForPendingFinalizers()
}
"""

NOT_WINDOWS = "The STP macro workbook is made with Excel on Windows, so it cannot be made on this computer."
NO_EXCEL = ("Excel could not be started on this PC, so the STP macro workbook was not made. Make it on a PC with "
            "Excel (the work PC).")
SHARED = ("Excel is already open on this PC, so the app did not use it to make the STP macro workbook. Close "
          "every Excel window, then make the workbook again.")
NO_ACCESS = ("Excel did not let the app add the macros. In Excel, tick File > Options > Trust Center > Trust Center "
             "Settings > Macro Settings > Trust access to the VBA project object model, then make the workbook again. "
             "This is needed only on the PC that makes it.")


def build(out_dir: str = "", name: str = "", log: Optional[Callable[[str], None]] = None,
          run: Optional[Callable] = None) -> str:
    """Make the STP macro workbook in `out_dir` (blank: the app's output folder, as fsutil.output_folder) as
    `name`.xlsm (blank: NAME), never over an existing file, and return its path. Raises MacroError with the reason.
    `run`: rstools.checkpc.excel.run (a test gives its own)."""
    import secrets

    from cwn_compare import __version__
    from rstools import fsutil
    from rstools.checkpc import excel
    if os.name != "nt":
        raise MacroError(NOT_WINDOWS)
    found = modules()
    if not found:
        raise MacroError("The app's macro modules are missing, so the STP macro workbook was not made. Install the "
                         "app again.")
    folder = fsutil.output_folder(out_dir)
    stem = fsutil.unique_stem(folder, fsutil.safe_stem(name) if name else NAME, (".xlsm",))
    final = os.path.join(folder, stem + ".xlsm")
    tmp = os.path.join(folder, f"~tpt{secrets.token_hex(6)}.xlsm")
    work = tempfile.mkdtemp(prefix="tpt-macro-")
    try:
        copies = []
        for path in found:                      # (Excel's import wants Windows line ends)
            with open(path, encoding="ascii") as fh:
                text = fh.read().replace("\r\n", "\n").replace("\n", "\r\n")
            copy = os.path.join(work, os.path.basename(path))
            with open(copy, "w", encoding="ascii", newline="") as fh:
                fh.write(text)
            copies.append(copy)
        if log:
            log("Making the STP macro workbook with Excel...")
        script = excel._COMMON + _SCRIPT
        ran = (run or excel.run)(script, {"TPT_MACRO_OUT": tmp, "TPT_MACRO_MODULES": "|".join(copies),
                                          "TPT_MACRO_VERSION": __version__}, TIMEOUT)
        lines = ran.lines
        if not getattr(ran, "started", True):
            raise MacroError(NO_EXCEL)
        if any(x.startswith("BLOCKED") for x in lines):
            raise MacroError(NO_EXCEL)
        if "SHARED" in lines:
            raise MacroError(SHARED)
        if "NO-ACCESS" in lines:
            raise MacroError(NO_ACCESS)
        if getattr(ran, "timed_out", False):
            raise MacroError("Excel took too long to make the STP macro workbook, so it was stopped. Close any "
                             "Excel window that is asking something, then try again.")
        problem = excel.mask(next((x[6:] for x in lines if x.startswith("ERROR ")), ""), tmp)
        if "SAVED" not in lines or not os.path.isfile(tmp):
            raise MacroError("Excel could not make the STP macro workbook" + (f": {problem}" if problem else ".")
                             + " Try again with no other Excel window asking something.")
        try:
            fsutil.move_new(tmp, final)         # (never over an existing file)
        except FileExistsError:
            raise MacroError(f"Another file took the name {os.path.basename(final)} while the workbook was being "
                             "made, so it was not saved. Make it again.") from None
        return final
    finally:
        shutil.rmtree(work, ignore_errors=True)
        for _ in range(10):                     # (an Excel stopped at the time limit may hold it a moment)
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
                break
            except OSError:
                time.sleep(0.5)
