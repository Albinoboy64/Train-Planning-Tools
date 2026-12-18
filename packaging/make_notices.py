"""Write the third-party notices shipped in the exe: rstools/assets/THIRD_PARTY_NOTICES.txt (the summary) followed
by the full licence text of each bundled package, as the MIT, BSD and HPND licences ask.

    python packaging/make_notices.py build/notices/THIRD_PARTY_NOTICES.txt

The texts come from the packages installed for the build (the licence files in each package's .dist-info folder,
pinned in the '# the app' section of build-requirements.txt, and PyInstaller's for the bootloader) and from the
Python running this (its LICENSE file). Qt and Qt for Python come first: they are used under the GNU LGPL version 3,
whose full text is included, with where their source code is. A pinned package with no licence file stops the build.
The spec bundles the file written here in place of the summary."""
from __future__ import annotations

import importlib.metadata as metadata
import os
import re
import sys
import tempfile
from typing import List, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_sbom import ROOT, runtime_pins  # noqa: E402

SUMMARY = os.path.join(ROOT, "rstools", "assets", "THIRD_PARTY_NOTICES.txt")
LICENCE_FILE = re.compile(r"(licen[cs]e|copying|notice|authors)", re.I)


def package_texts(name: str) -> List[Tuple[str, str]]:
    """(file name, text) of each licence file in the installed package's .dist-info folder."""
    dist = metadata.distribution(name)
    out = []
    for f in dist.files or []:
        path = str(f).replace("\\", "/")
        if ".dist-info/" in path and LICENCE_FILE.search(path.split(".dist-info/", 1)[1]):
            with open(f.locate(), "rb") as fh:
                raw = fh.read()
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                text = raw.decode("cp1252", errors="replace")          # an older licence file in Latin text
            if text and text.strip():
                out.append((path.split(".dist-info/", 1)[1], text.strip()))
    return sorted(out)


def python_texts() -> List[Tuple[str, str]]:
    """Python's licence text (an error, as for a package's, when this installation has none)."""
    out = []
    ver = f"python{sys.version_info.major}.{sys.version_info.minor}"
    for path in (os.path.join(sys.base_prefix, "LICENSE.txt"), os.path.join(sys.base_prefix, "lib", ver, "LICENSE.txt"),
                 os.path.join(sys.base_prefix, "Lib", "LICENSE.txt")):
        if os.path.isfile(path):
            with open(path, encoding="utf-8", errors="replace") as fh:
                out.append(("Python", fh.read().strip()))
            break
    if not out:
        raise SystemExit(f"Python's LICENSE.txt was not found under {sys.base_prefix}")
    return out


QT_SUMMARY = """Qt and Qt for Python
====================

The window is built with Qt {qt} and Qt for Python (PySide6-Essentials and shiboken6 {qt}), used under the GNU
Lesser General Public License version 3 (its full text is below, followed by the GNU General Public License version
3 it adds to). Qt's libraries are separate files in the TrainPlanningTools-app\\PySide6 folder and may be replaced
with your own build of the same Qt version. The source code of Qt and of Qt for Python is available from
The Qt Company at https://download.qt.io/official_releases/qt/ and
https://download.qt.io/official_releases/QtForPython/ (version {qt}). Qt contains third-party code, listed with its
licences at https://doc.qt.io/qt-6/licenses-used-in-qt.html.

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


def build(bootloader: bool = True) -> str:
    with open(SUMMARY, encoding="utf-8") as fh:
        summary = fh.read().rstrip()
    packages = runtime_pins()
    version = dict(packages).get("PySide6-Essentials", "")
    if not version:
        raise ValueError("PySide6-Essentials is not pinned in the '# the app' section")
    summary = QT_SUMMARY.format(qt=version) + summary
    parts = [summary, "", "", "Licence texts", "=============", ""]

    def add(title: str, text: str) -> None:
        parts.extend(["-" * 78, title, "-" * 78, "", text, ""])

    for title, text in qt_licence_texts():
        add(title, text)
    for title, text in python_texts():
        add(title, text)
    missing = []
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
    out = argv[0] if argv else os.path.join(ROOT, "build", "notices", "THIRD_PARTY_NOTICES.txt")
    text = build()
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".notices-", suffix=".tmp", dir=os.path.dirname(os.path.abspath(out)))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp, out)
    except BaseException:
        os.remove(tmp)
        raise
    print(f"notices: {out} ({len(text) // 1000} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
