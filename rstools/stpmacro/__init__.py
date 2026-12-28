"""The STP macro workbook (17 Dec 2026; the plan is in the owner's TPT plans, *STP macro plan*): a macro workbook the
owner makes with the app and copies to the shared drive for STP planners, who do not have the app. It holds the
trial (vba/Trial.bas: does Excel run its macros from the shared drive), the front sheet (vba/Front.bas), the
shared parts (vba/Common.bas, XmlRead.bas, DiffRead.bas) and the six functions, each the app's own rules: compare
with an earlier CWN or platform workings (vba/Differences.bas), add berthing to platform workings (Berthing.bas),
find missing activities (Missing.bas), check the berthing chart (ChartIssues.bas), check platform workings
(Platforms.bas) and check RSIDs (RsidRules.bas). Each is checked against the app by packaging/macro_check_fn1.py to
fn6.py. What the macros need from the app's lists (TPR platform lengths and re-occupation margins, the fleet's unit
lengths, the berth list, the chart's facilities, the RSID ranges and service codes) is written to a data file the
workbook's SetUp copies into its hidden Data sheet (data_lines), so both follow the same rules.

The macros are plain text modules in vba/, shipped with the app. They are put into a new workbook by the Excel on
the PC the app runs on, through Windows PowerShell's automation (as Help > Check this PC opens files in Excel:
rstools.checkpc.excel), so making the workbook needs Excel, and Excel's *Trust access to the VBA project object
model* ticked (File > Options > Trust Centre > Trust Centre Settings > Macro Settings) on that PC only."""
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
    if ($app.Visible) { $app.Visible = $false }     # (hidden already: told again, Excel refuses the next calls)
    $app.DisplayAlerts = $false
    $book = $app.Workbooks.Add()
    $project = $null
    try { $project = $book.VBProject; [void]$project.VBComponents.Count } catch { $project = $null }
    if ($project -eq $null) {
        Say 'NO-ACCESS'
    } else {
        foreach ($m in ($env:TPT_MACRO_MODULES -split '\|')) { [void]$project.VBComponents.Import($m) }
        [void]$app.Run("'" + $book.Name + "'!SetUp", $env:TPT_MACRO_VERSION, $env:TPT_MACRO_DATA)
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
STOPPED = ("Excel stopped at a message, so the STP macro workbook was not made. Excel said: {}. Send this to "
           "the app's maintainer.")
NO_TPRS = ("Note: no TPRs are added (on the track map, with Maps > Add PDFs...), so the workbook's Check platform "
           "workings does not check platform lengths, and uses the default re-occupation margin everywhere.")
NO_ACCESS = ("Excel did not let the app add the macros. In Excel, tick File > Options > Trust Centre > Trust Centre "
             "Settings > Macro Settings > Trust access to the VBA project object model, then make the workbook again. "
             "This is needed only on the PC that makes it.")


def data_lines() -> List[str]:
    """The Data sheet's lines (tab-separated: kind, key, key, value...): each workings station's TPR platform
    lengths and re-occupation margins (worked out here, by workings_check.margin_for, for each platform a TPR row
    covers), the fleet's unit lengths and the default margin. Plain ASCII, as VBA reads it."""
    from cwn_compare import workings_check as W
    from rstools.statspack.fleet import FleetTable
    from rstools.naming import join_and
    from rstools.trackmap import lengths as TL
    out = [f"setting\tdefault_margin\t{W.DEFAULT_MARGIN:g}"]
    for station, tpr in W.TPR_NAMES.items():
        for plat, metres in sorted(TL.platforms_at(tpr)[0].items()):     # (the check's own look-up: workings_check.run)
            out.append(f"length\t{station}\t{plat}\t{metres:g}")
        rules = W.Margins(tpr)
        plats = {p for st in rules.entries for p in st.platforms} | {str(n) for n in range(1, 31)}
        for plat in sorted(plats, key=lambda p: (len(p), p)):
            minutes, words = W.margin_for(rules.rows(plat), plat)
            if words:
                out.append(f"margin\t{station}\t{plat}\t{minutes:g}")
        if rules.unread():
            out.append(f"unread\t{station}\t*\t{join_and(rules.unread())}")
    for r in FleetTable.load().rows:
        if r.length:
            out.append(f"fleet\t{r.cls}\t{float(r.length):g}\t{r.cars or ''}")
    from rstools.berthing import mapping, nextday
    for sheet, rows in sorted(mapping.load().sheets.items()):     # the berth list, as the chart check reads it
        for label, berth in sorted(rows.items()):
            for code in sorted({nextday.road_of(c) for c in berth.codes}):
                out.append(f"berth\t{berth.tiploc}\t{code}\t{sheet}\t{label}")
    out += _facility_lines()
    from rstools import rsid
    out += rsid.data_lines()
    return [line.encode("ascii", "replace").decode("ascii") for line in out]


def unread_note() -> str:
    """What to say as the workbook is made where the TPRs were kept without their re-occupation margins ('': none)."""
    from cwn_compare import workings_check as W
    names = [n for tpr in W.TPR_NAMES.values() for n in W.Margins(tpr).unread()]
    return W.unread_margins(names, "the workbook's Check platform workings uses its default margin there",
                            ", then make the workbook again") if names else ""


def _facility_lines() -> List[str]:
    """What the missing activities check (vba/Missing.bas) needs to know where CET and washing can be done, as
    rstools.berthing.rules.prepare finds it with no TPR or rule book chosen: the built-in chart's CET roads and
    washers ('facility': kind, place, TIPLOC, codes, cars it reaches), its berths' names ('label': TIPLOC, code,
    sheet, label, as rules.berth_ids), the word lists the place names are matched with ('word': rules.words,
    at_place) and each unit type's cars ('cars', as berthing.chart.Units)."""
    from rstools.berthing import rules as BR
    from rstools.berthing import sets
    from rstools.statspack.fleet import FleetTable
    layout = sets.base_layout("SNGX")
    out = [f"cars\t{r.cls}\t{r.cars}" for r in FleetTable.load().rows if r.cars]
    out += [f"facility\t{r.what}\t{r.place}\t{r.tiploc}\t{';'.join(r.codes)}\t{r.cars}"
            for r in BR.from_layout(layout) if r.what in BR.FACILITY_KINDS and r.tiploc]
    for (sheet, label), (tip, codes) in sorted(BR.berth_ids(layout).items()):
        out += [f"label\t{tip}\t{code}\t{sheet}\t{label}" for code in codes]
    out += [f"word\tsame\t{k}\t{v}" for k, v in sorted(BR._SAME.items())]
    out += [f"word\tnot\t{w}" for w in sorted(BR._NOT_WORDS)]
    out += [f"word\tgeneric\t{w}" for w in sorted(BR._GENERIC)]
    out += [f"word\tside\t{w}" for w in sorted(BR._SIDES | {"sidings"})]
    out += [f"word\tcode\t{k}\t{v}" for k, v in sorted(BR._CODE_WORDS.items())]
    return out


def write_data(folder: str) -> str:
    """data_lines in a file in `folder` (Windows line ends, as VBA's Line Input reads them); its path."""
    path = os.path.join(folder, "data.txt")
    with open(path, "w", encoding="ascii", newline="\r\n") as fh:
        fh.write("\n".join(data_lines()) + "\n")
    return path


def build(out_dir: str = "", name: str = "", log: Optional[Callable[[str], None]] = None,
          run: Optional[Callable] = None) -> str:
    """Make the STP macro workbook in `out_dir` (blank: the app's output folder, as fsutil.output_folder) as
    `name`.xlsm (blank: NAME), never over an existing file, and return its path. Raises MacroError with the reason.
    `run`: rstools.checkpc.excel.run (a test gives its own)."""
    import secrets

    from cwn_compare import __version__
    from rstools import fsutil
    from rstools.checkpc import excel
    from rstools.naming import output_stem
    if os.name != "nt":
        raise MacroError(NOT_WINDOWS)
    found = modules()
    if not found:
        raise MacroError("The app's macro modules are missing, so the STP macro workbook was not made. Install the "
                         "app again.")
    folder = fsutil.output_folder(out_dir)
    stem = fsutil.unique_stem(folder, output_stem(name.removesuffix(".xlsm")) or NAME, (".xlsm",))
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
        data = write_data(work)
        with open(data, encoding="ascii") as fh:
            has_lengths = any(line.startswith("length\t") for line in fh)
        ran = (run or excel.run)(script, {"TPT_MACRO_OUT": tmp, "TPT_MACRO_MODULES": "|".join(copies),
                                          "TPT_MACRO_VERSION": __version__, "TPT_MACRO_DATA": data},
                                 TIMEOUT, dialogs=True)
        lines = ran.lines
        if getattr(ran, "dialog", ""):          # (18 Dec 2026: hidden, Excel would wait on it for TIMEOUT)
            raise MacroError(STOPPED.format(excel.mask(ran.dialog, tmp)))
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
        if log and not has_lengths:
            log(NO_TPRS)
        if log and unread_note():
            log(f"Note: {unread_note()}")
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
