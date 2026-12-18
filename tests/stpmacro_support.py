"""What the STP macro workbook's tests share (tests/test_stpmacro*.py): the packaging folder on the path for the
checkers (packaging/macro_check*.py), one skip for a PC without LibreOffice, and the test's own data folders."""
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGING = os.path.join(os.path.dirname(HERE), "packaging")
for _p in (HERE, PACKAGING):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import macro_check  # noqa: E402

NEEDS_LIBREOFFICE = pytest.mark.skipif(
    not macro_check.available(),
    reason="LibreOffice runs the macros here; without it the owner's Excel check covers them")


def own_folders(monkeypatch, tmp_path) -> None:
    """The app's data and settings folders inside the test's own folder, away from the owner's."""
    for var in ("TPT_DATA_DIR", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(var, str(tmp_path / var.lower()))
