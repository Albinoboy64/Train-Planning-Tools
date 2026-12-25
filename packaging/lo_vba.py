"""Run the STP macro workbook's VBA modules in LibreOffice, for packaging/macro_check.py on a PC without Excel.

macro_check.py copies this file into LibreOffice's own profile and starts LibreOffice with it, so `run` is called
inside LibreOffice, on its main thread. Until 5.0.46 the macros were called from another program: LibreOffice then
runs them on a second thread while its main one draws the hidden workbooks, and about one run in 30 ended in an
access violation in the middle of a macro (none of 132 this way).

The job (a JSON file, TPT_LO_JOB) names the modules (rstools/stpmacro/vba/*.bas), the calls to make in turn ([module,
sub or function, [arguments]]) and the files the calls save that are to be made .xlsx again (LibreOffice's VBA saves
in the old .xls format, whatever the name): each is saved beside itself as NAME.new, for macro_check.py to put in its
place. The answer goes to the job's name + ".out": each call's result, or the error, and the step it was on.
LibreOffice runs VBA in its VBA support mode, close to Excel's but not the same: a pass here is a check of the macros'
logic, not of how Excel runs them."""
import json
import os
from typing import Any, Dict

import uno
from com.sun.star.beans import PropertyValue


def _pv(name, value):
    return PropertyValue(name, 0, value, 0)          # (Name, Handle, Value, State)


def _url(path):
    return uno.systemPathToFileUrl(os.path.abspath(path))


def _work(desktop, job, out):
    """The job's calls, their results put in `out` as they come."""
    doc = desktop.loadComponentFromURL("private:factory/scalc", "_blank", 0, (_pv("Hidden", True),))
    libs = doc.BasicLibraries
    if not libs.hasByName("Standard"):
        libs.createLibrary("Standard")
    lib = libs.getByName("Standard")
    for path in job["modules"]:
        with open(path, encoding="ascii") as fh:
            code = "\n".join(x for x in fh.read().splitlines() if not x.startswith("Attribute VB_"))
        lib.insertByName(os.path.splitext(os.path.basename(path))[0], "Option VBASupport 1\n" + code)
    provider = doc.getScriptProvider()
    for module, name, args in job["calls"]:
        out["step"] = f"{module}.{name}"
        with open(os.environ["TPT_LO_JOB"] + ".step", "w", encoding="utf-8") as fh:
            fh.write(out["step"])               # (all there is to go on when LibreOffice ends here)
        script = provider.getScript(f"vnd.sun.star.script:Standard.{module}.{name}?language=Basic"
                                    "&location=document")
        got = script.invoke(tuple(args), (), ())[0]
        out["results"].append(got if isinstance(got, (str, int, float, bool)) or got is None else str(got))
    out["step"] = "making the files .xlsx"
    for path in job["convert"]:
        if os.path.isfile(path):
            book = desktop.loadComponentFromURL(_url(path), "_blank", 0, (_pv("Hidden", True),))
            book.storeToURL(_url(path + ".new"), (_pv("FilterName", "Calc MS Excel 2007 XML"),))
            book.close(True)
    out["step"] = "closing"
    doc.close(True)


def run(*_args):
    """What LibreOffice is started to do (macro_check.START)."""
    desktop = XSCRIPTCONTEXT.getDesktop()  # type: ignore[name-defined]  # noqa: F821  (LibreOffice gives it)
    path = os.environ["TPT_LO_JOB"]
    out: Dict[str, Any] = {"results": [], "error": "", "step": "starting"}
    try:
        with open(path, encoding="utf-8") as fh:
            job = json.load(fh)
        _work(desktop, job, out)
    except Exception as exc:                    # reported to the caller
        out["error"] = f"{type(exc).__name__}: {exc}"
    with open(path + ".part", "w", encoding="utf-8") as fh:
        json.dump(out, fh)
    os.replace(path + ".part", path + ".out")   # (whole or not there)
    desktop.terminate()
