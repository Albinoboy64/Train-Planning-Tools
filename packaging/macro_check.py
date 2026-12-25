"""The shared runner for the STP macro workbook's checks (packaging/macro_check_fn1.py to macro_check_fn5.py, one
for each function): it runs the workbook's VBA modules in LibreOffice (packaging/lo_vba.py), and gives back what each
call returned, for the checks to compare with the app's own results. packaging/macro_check_excel.py has the same
checks run in real Excel (TPT_MACRO_IN=excel)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import warnings
from pathlib import Path
from typing import Any, Dict, List, Sequence, Set, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
SOFFICE = r"C:\Program Files\LibreOffice\program\soffice.exe"
START = "vnd.sun.star.script:lo_vba.py$run?language=Python&location=user"       # (lo_vba.run, on its main thread)
HERE = os.path.dirname(os.path.abspath(__file__))


def in_excel() -> bool:
    """Whether the macros run in real Excel here, as packaging/macro_check_excel.py asks."""
    return os.environ.get("TPT_MACRO_IN", "") == "excel"


def available() -> bool:
    return in_excel() or os.path.isfile(SOFFICE)


class LibreOfficeEnded(UserWarning):
    """LibreOffice itself ended in the middle of a run, which was run again."""


def run_vba(modules: Sequence[str], calls: Sequence[Tuple[str, str, Sequence]], folder: str,
            convert: Sequence[str] = (), timeout: float = 600) -> List:
    """The calls' results, run in LibreOffice with `modules` loaded (lo_vba.py); RuntimeError when it fails. When
    LibreOffice itself ends part way (not a macro's error), what it had saved is taken away and the run made once
    more, with a warning that says so; a second end is a failure."""
    if in_excel():                              # (Excel saves .xlsx itself: nothing to convert)
        import macro_check_excel
        return macro_check_excel.run_vba(modules, calls, folder, timeout)
    job = {"modules": [os.path.abspath(m) for m in modules], "calls": [list(c) for c in calls],
           "convert": list(convert)}
    where = _folders(calls, folder)
    before = _files(where)
    got = _in_libreoffice(job, folder, timeout)
    if got["ended"]:
        warnings.warn(f"{got['ended']}, so the run was made again.", LibreOfficeEnded, stacklevel=2)
        for path in _files(where) - before:
            os.remove(path)
        got = _in_libreoffice(job, folder, timeout)
        if got["ended"]:
            raise RuntimeError(f"{got['ended']}, twice.")
    if got["error"]:
        raise RuntimeError(got["error"])
    return got["results"]


def _folders(calls: Sequence[Tuple[str, str, Sequence]], folder: str) -> List[str]:
    """Where the calls may save: the run's folder, each folder they are given and that of each file."""
    given = [a for _module, _name, args in calls for a in args if isinstance(a, str) and os.path.isabs(a)]
    return sorted({folder, *(d for a in given for d in (a, os.path.dirname(a)) if os.path.isdir(d))})


def _files(folders: Sequence[str]) -> Set[str]:
    """Every file directly in the folders."""
    return {e.path for d in folders for e in os.scandir(d) if e.is_file()}


def _in_libreoffice(job: Dict[str, Any], folder: str, timeout: float) -> Dict[str, Any]:
    """One run of the job in a LibreOffice of its own, with a new profile: its results, error and step (lo_vba.py),
    and `ended`, how LibreOffice ended when that was before it gave them ('' when it did not)."""
    work = os.path.join(os.path.abspath(folder), "lo-run")
    shutil.rmtree(work, ignore_errors=True)
    scripts = os.path.join(work, "profile", "user", "Scripts", "python")
    os.makedirs(scripts)
    shutil.copy(os.path.join(HERE, "lo_vba.py"), scripts)
    path = os.path.join(work, "job.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(job, fh)
    # (the macros keep their step file and working copies in Temp: in the PC's own, the next real run would say this
    # one never ended. A Temp folder the test made in its own folder is used as it is.)
    temp = os.environ.get("TEMP", "")
    if Path(os.path.abspath(folder)) not in Path(temp).parents:
        temp = os.path.join(work, "temp")
        os.makedirs(temp)
    office = subprocess.Popen(
        [SOFFICE, "-env:UserInstallation=" + Path(work, "profile").as_uri(), "--headless", "--invisible",
         "--norestore", "--nologo", START],
        env={**os.environ, "TPT_LO_JOB": path, "TEMP": temp, "TMP": temp},
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        code = office.wait(timeout)
    except subprocess.TimeoutExpired:           # (soffice.exe only starts soffice.bin: both are ended)
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(office.pid)], capture_output=True, check=False)
        office.wait()
        raise RuntimeError(f"LibreOffice had not finished after {timeout:.0f} s") from None
    if not os.path.isfile(path + ".out"):
        step = Path(path + ".step").read_text(encoding="utf-8") if os.path.isfile(path + ".step") else "its start"
        return {"results": [], "error": "", "ended": f"LibreOffice ended (exit code 0x{code & 0xFFFFFFFF:08X}) in "
                                                     f"the middle of {step}"}
    with open(path + ".out", encoding="utf-8") as fh:
        got = json.load(fh)
    if not got["error"]:
        for name in job["convert"]:             # (LibreOffice lets go of them only as it ends)
            if os.path.isfile(name + ".new"):
                os.replace(name + ".new", name)
        shutil.rmtree(work, ignore_errors=True)
    return {**got, "ended": ""}
