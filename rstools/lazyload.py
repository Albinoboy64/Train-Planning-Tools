"""Python 3.15's lazy imports (PEP 810) for the app's own code (4.37.25, the owner's choice): an import made by
the app's own modules (cwn_compare, rstools, tpt_qt, the command line) loads its module only when a name from it is
first used, so start-up skips what it never touches (about 20 ms and 14 modules fewer from source). Qt's own
modules are always loaded at once: shiboken ends the process when PySide6 is imported lazily, and its imports are
left alone (the filter answers only for the app's own). Switched on by TrainPlanningTools.py only; the tests run
it too when TPT_LAZY_IMPORTS is 1 (tests/conftest.py)."""
from __future__ import annotations

import sys
from typing import Optional, Sequence

OWN = ("cwn_compare", "rstools", "tpt_qt", "TrainPlanningTools", "__main__")
NEVER = ("PySide6", "shiboken6")


def _lazy(importer: Optional[str], name: str, _fromlist: Optional[Sequence[str]]) -> bool:
    """Whether one import may be lazy: one the app's own code makes, of anything but Qt."""
    own = (importer or "").split(".")[0] in OWN
    return own and not name.startswith(NEVER)


def switch_on() -> bool:
    """Every import the app's own code makes lazy where _lazy allows; False on a Python without lazy imports."""
    if not hasattr(sys, "set_lazy_imports_filter"):
        return False
    sys.set_lazy_imports_filter(_lazy)
    sys.set_lazy_imports("all")
    return True
