"""The shared runner for the STP macro workbook's checks (packaging/macro_check_fn1.py to macro_check_fn5.py, one
for each function): it runs the workbook's VBA modules in LibreOffice (packaging/lo_vba.py), and gives back what each
call returned, for the checks to compare with the app's own results. packaging/macro_check_excel.py has the same
checks run in real Excel (TPT_MACRO_IN=excel)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from typing import List, Sequence, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
LO_PYTHON = r"C:\Program Files\LibreOffice\program\python.exe"
HERE = os.path.dirname(os.path.abspath(__file__))


def in_excel() -> bool:
    """Whether the macros run in real Excel here, as packaging/macro_check_excel.py asks."""
    return os.environ.get("TPT_MACRO_IN", "") == "excel"


def available() -> bool:
    return in_excel() or os.path.isfile(LO_PYTHON)


def run_vba(modules: Sequence[str], calls: Sequence[Tuple[str, str, Sequence]], folder: str,
            convert: Sequence[str] = (), timeout: float = 600) -> List:
    """The calls' results, run in LibreOffice with `modules` loaded (lo_vba.py); RuntimeError when it fails."""
    if in_excel():                              # (Excel saves .xlsx itself: nothing to convert)
        import macro_check_excel
        return macro_check_excel.run_vba(modules, calls, folder, timeout)
    job = os.path.join(folder, "job.json")
    with open(job, "w", encoding="utf-8") as fh:
        json.dump({"modules": list(modules), "calls": [list(c) for c in calls], "convert": list(convert),
                   "profile": os.path.join(folder, "lo-profile")}, fh)
    done = subprocess.run([LO_PYTHON, os.path.join(HERE, "lo_vba.py"), job], capture_output=True, text=True,
                          timeout=timeout, check=False)
    lines = [x for x in done.stdout.splitlines() if x.startswith("{")]
    if not lines:
        raise RuntimeError(f"LibreOffice gave no result: {done.stderr.strip()[-500:]}")
    got = json.loads(lines[-1])
    if got["error"]:
        raise RuntimeError(got["error"])
    return got["results"]
