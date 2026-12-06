"""Check the Tk app's build holds no part of the Qt window (the Qt 6 preview is built apart, by its own spec).

    python packaging/check_no_qt.py dist/TrainPlanningTools

Fails (exit 1, listing them) when a file named for Qt (tpt_qt, PySide6, shiboken6, Qt6*.dll) is in the folder, or
a Qt module is packed into either exe's Python code."""
from __future__ import annotations

import os
import sys
from typing import List

QT_TOP = ("tpt_qt", "pyside6", "shiboken6")             # (matched in lower case: pyside6.abi3.dll too)


def files(folder: str) -> List[str]:
    out = []
    for base, dirs, names in os.walk(folder):
        for name in dirs + names:
            if name.lower().startswith(QT_TOP) or name.lower().startswith("qt6"):
                out.append(os.path.relpath(os.path.join(base, name), folder))
    return sorted(out)


def packed(exe: str) -> List[str]:
    """The Qt modules packed into an exe's Python code (its PYZ archive)."""
    from PyInstaller.archive.readers import CArchiveReader
    archive = CArchiveReader(exe)
    names: List[str] = []
    for name in archive.toc:
        if name.lower().endswith(".pyz") or name == "PYZ-00.pyz":
            names += list(archive.open_embedded_archive(name).toc)
    return sorted(n for n in names if n.split(".")[0] in QT_TOP)


def main(argv: List[str]) -> int:
    folder = argv[0] if argv else os.path.join("dist", "TrainPlanningTools")
    found = files(folder)
    exes = [os.path.join(folder, n) for n in os.listdir(folder) if n.lower().endswith(".exe")]
    if not exes:
        print(f"no exe in {folder}")
        return 1
    for exe in exes:
        found += [f"{os.path.basename(exe)}: {m}" for m in packed(exe)]
    for f in found:
        print("Qt in the Tk app:", f)
    if not found:
        print(f"No part of the Qt window in {folder} ({len(exes)} exes checked)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
