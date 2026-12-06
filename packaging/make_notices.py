"""Write the third-party notices shipped in the exe: rstools/assets/THIRD_PARTY_NOTICES.txt (the summary) followed
by the full licence text of each bundled package, as the MIT, BSD and HPND licences ask.

    python packaging/make_notices.py build/notices/THIRD_PARTY_NOTICES.txt

The texts come from the packages installed for the build (the licence files in each package's .dist-info folder,
pinned in the '# the app' section of build-requirements.txt, and PyInstaller's for the bootloader) and from the
Python running this (its LICENSE file and Tcl/Tk's license.terms, where the installation has them). A pinned
package with no licence file stops the build. The spec bundles the file written here in place of the summary.

    python packaging/make_notices.py build/notices-qt/THIRD_PARTY_NOTICES.txt --qt

writes the Qt 6 preview's: Qt and Qt for Python first (used under the GNU LGPL version 3, whose full text is
included, with where their source code is), then the same as above for the packages the preview bundles."""
from __future__ import annotations

import importlib.metadata as metadata
import os
import re
import sys
import tempfile
from typing import List, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_sbom import QT_SPEC, ROOT, qt_pins, runtime_pins  # noqa: E402

SUMMARY = os.path.join(ROOT, "rstools", "assets", "THIRD_PARTY_NOTICES.txt")
LICENCE_FILE = re.compile(r"(licen[cs]e|copying|notice|authors)", re.I)


def package_texts(name: str) -> List[Tuple[str, str]]:
    """(file name, text) of each licence file in the installed package's .dist-info folder."""
    dist = metadata.distribution(name)
    out = []
    for f in dist.files or []:
        path = str(f).replace("\\", "/")
        if ".dist-info/" in path and LICENCE_FILE.search(path.split(".dist-info/", 1)[1]):
            raw = f.locate().read_bytes()
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                text = raw.decode("cp1252", errors="replace")          # an older licence file in Latin text
            if text and text.strip():
                out.append((path.split(".dist-info/", 1)[1], text.strip()))
    return sorted(out)


def python_texts(tcl: bool = True) -> List[Tuple[str, str]]:
    """Python's and (unless tcl is False) Tcl/Tk's licence texts, where this installation has them."""
    out = []
    ver = f"python{sys.version_info.major}.{sys.version_info.minor}"
    for path in (os.path.join(sys.base_prefix, "LICENSE.txt"), os.path.join(sys.base_prefix, "lib", ver, "LICENSE.txt"),
                 os.path.join(sys.base_prefix, "Lib", "LICENSE.txt")):
        if os.path.isfile(path):
            with open(path, encoding="utf-8", errors="replace") as fh:
                out.append(("Python", fh.read().strip()))
            break
    if not tcl:
        return out
    try:
        import tkinter
        interp = tkinter.Tcl()
        tcl = str(interp.eval("info library"))                 # .../tcl9.0; Tk's library is beside it
        tk = os.path.join(os.path.dirname(tcl), "tk" + str(interp.eval("info tclversion")))
        folders = (("Tcl", tcl), ("Tk", tk))
    except Exception:                                          # noqa: BLE001 - no Tcl here: the summary still names it
        folders = ()
    for name, folder in folders:
        path = os.path.join(folder, "license.terms")
        if os.path.isfile(path):
            with open(path, encoding="utf-8", errors="replace") as fh:
                out.append((name, fh.read().strip()))
    return out


QT_SUMMARY = """Train Planning Tools Qt 6 (preview)
===================================

This preview's window is built with Qt {qt} and Qt for Python (PySide6-Essentials and shiboken6 {qt}), used under
the GNU Lesser General Public License version 3 (its full text is below, followed by the GNU General Public License
version 3 it adds to). Qt's libraries are separate files in the TrainPlanningTools-qt-app\\PySide6 folder and may be
replaced with your own build of the same Qt version. The source code of Qt and of Qt for Python is available from
The Qt Company at https://download.qt.io/official_releases/qt/ and
https://download.qt.io/official_releases/QtForPython/ (version {qt}). Qt contains third-party code, listed with its
licences at https://doc.qt.io/qt-6/licenses-used-in-qt.html.

The rest of the app is as in Train Planning Tools:

"""


def qt_licence_texts() -> List[Tuple[str, str]]:
    """The LGPL version 3 and the GPL version 3 it adds to, from a package installed for the build that carries both
    texts in full (pyxlsb, an LGPL package the app already bundles): nothing is downloaded."""
    texts = dict(package_texts("pyxlsb"))
    lesser, general = texts.get("COPYING.LESSER", ""), texts.get("COPYING", "")
    if "LESSER GENERAL PUBLIC LICENSE" not in lesser or "Version 3" not in general:
        raise ValueError("the LGPL and GPL version 3 texts were not found (pyxlsb's COPYING.LESSER and COPYING)")
    return [("Qt and Qt for Python: GNU Lesser General Public License version 3", lesser),
            ("GNU General Public License version 3 (which the LGPL above adds to)", general)]


def build(bootloader: bool = True, qt: bool = False) -> str:
    with open(SUMMARY, encoding="utf-8") as fh:
        summary = fh.read().rstrip()
    if qt:
        version = dict(qt_pins()).get("PySide6-Essentials", "")
        summary = QT_SUMMARY.format(qt=version) + summary
    parts = [summary, "", "", "Licence texts", "=============", ""]

    def add(title: str, text: str) -> None:
        parts.extend(["-" * 78, title, "-" * 78, "", text, ""])

    if qt:
        for title, text in qt_licence_texts():
            add(title, text)
    for title, text in python_texts(tcl=not qt):
        add(title, text)
    missing = []
    packages = runtime_pins(spec=QT_SPEC) + qt_pins() if qt else runtime_pins()
    for name, version in packages + ([("pyinstaller", "")] if bootloader else []):
        texts = package_texts(name)
        if not texts:
            missing.append(name)
        for file_name, text in texts:
            label = f"{name} {version}".strip() if name != "pyinstaller" else "PyInstaller (the bootloader)"
            add(f"{label}: {file_name}", text)
    if missing:
        raise ValueError(f"no licence file found for: {', '.join(missing)}")
    return "\n".join(parts).rstrip() + "\n"


def main(argv: List[str]) -> int:
    qt = "--qt" in argv
    args = [a for a in argv if a != "--qt"]
    out = args[0] if args else os.path.join(ROOT, "build", "notices-qt" if qt else "notices", "THIRD_PARTY_NOTICES.txt")
    text = build(qt=qt)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".notices-", suffix=".tmp", dir=os.path.dirname(os.path.abspath(out)))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp, out)
    except BaseException:
        os.remove(tmp)
        raise
    print(f"notices: {out} ({len(text) // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
