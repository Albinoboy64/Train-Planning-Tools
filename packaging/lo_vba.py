"""Run the STP macro workbook's VBA modules in LibreOffice, for packaging/macro_check.py on a PC without Excel.

Run by LibreOffice's own Python (it has the uno module): `python.exe lo_vba.py JOB.json`. The job names the modules
(rstools/stpmacro/vba/*.bas), the calls to make in turn ([module, sub or function, [arguments]]), the files the
calls save that are to be made .xlsx again (LibreOffice's VBA saves in the old .xls format, whatever the name) and
a folder for LibreOffice's own profile, kept apart from any other copy. It prints one JSON line: each call's
result, or the error. LibreOffice runs VBA in its VBA support mode, close to Excel's but not the same: a pass here
is a check of the macros' logic, not of how Excel runs them."""
import json
import os
import subprocess
import sys
import time
from typing import Any, Dict

import uno
from com.sun.star.beans import PropertyValue

SOFFICE = os.path.join(os.path.dirname(sys.executable), "soffice.exe")
if not os.path.isfile(SOFFICE):                 # (Linux: LibreOffice's soffice on the path)
    SOFFICE = "soffice"


def _pv(name, value):
    return PropertyValue(name, 0, value, 0)          # (Name, Handle, Value, State)


def _url(path):
    return uno.systemPathToFileUrl(os.path.abspath(path))


def main(job_path):
    with open(job_path, encoding="utf-8") as fh:
        job = json.load(fh)
    pipe = f"tptvba{os.getpid()}"
    office = subprocess.Popen([SOFFICE, "-env:UserInstallation=" + _url(job["profile"]), "--headless",
                               "--invisible", "--norestore", "--nologo", f"--accept=pipe,name={pipe};urp;"])
    out: Dict[str, Any] = {"results": [], "error": ""}
    desktop = None
    try:
        local = uno.getComponentContext()
        resolver = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
        ctx = None
        for _ in range(120):
            try:
                ctx = resolver.resolve(f"uno:pipe,name={pipe};urp;StarOffice.ComponentContext")
                break
            except Exception:                   # not listening yet
                time.sleep(0.5)
        if ctx is None:
            raise RuntimeError("LibreOffice did not start")
        desktop = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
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
            script = provider.getScript(f"vnd.sun.star.script:Standard.{module}.{name}?language=Basic"
                                        "&location=document")
            got = script.invoke(tuple(args), (), ())[0]
            out["results"].append(got if isinstance(got, (str, int, float, bool)) or got is None else str(got))
        for path in job.get("convert", []):     # (saved as .xls by LibreOffice's VBA: made .xlsx again)
            if os.path.isfile(path):
                book = desktop.loadComponentFromURL(_url(path), "_blank", 0, (_pv("Hidden", True),))
                book.storeToURL(_url(path + ".new"), (_pv("FilterName", "Calc MS Excel 2007 XML"),))
                book.close(True)
                for wait in range(40, -1, -1):  # (LibreOffice lets go of the file a moment after closing it)
                    try:
                        os.replace(path + ".new", path)
                        break
                    except PermissionError:
                        if not wait:
                            raise
                        time.sleep(0.5)
        doc.close(True)
    except Exception as exc:                    # reported to the caller
        out["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        try:
            if desktop is not None:
                desktop.terminate()
        except Exception:                       # it ends as the bridge closes
            pass
        try:
            office.wait(60)
        except subprocess.TimeoutExpired:
            office.kill()
    print(json.dumps(out))


if __name__ == "__main__":
    main(sys.argv[1])
