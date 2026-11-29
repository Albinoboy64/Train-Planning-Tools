"""Write the third-party notices shipped in the exe: rstools/assets/THIRD_PARTY_NOTICES.txt (the summary) followed
by the full licence text of each bundled package, as the MIT, BSD and HPND licences ask.

    python packaging/make_notices.py build/notices/THIRD_PARTY_NOTICES.txt

The texts come from the packages installed for the build (the licence files in each package's .dist-info folder,
pinned in the '# the app' section of build-requirements.txt, and PyInstaller's for the bootloader) and from the
Python running this (its LICENSE file and Tcl/Tk's license.terms, where the installation has them). A pinned
package with no licence file stops the build. The spec bundles the file written here in place of the summary."""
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
            raw = f.locate().read_bytes()
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                text = raw.decode("cp1252", errors="replace")          # an older licence file in Latin text
            if text and text.strip():
                out.append((path.split(".dist-info/", 1)[1], text.strip()))
    return sorted(out)


def python_texts() -> List[Tuple[str, str]]:
    """Python's and Tcl/Tk's licence texts, where this installation has them."""
    out = []
    ver = f"python{sys.version_info.major}.{sys.version_info.minor}"
    for path in (os.path.join(sys.base_prefix, "LICENSE.txt"), os.path.join(sys.base_prefix, "lib", ver, "LICENSE.txt"),
                 os.path.join(sys.base_prefix, "Lib", "LICENSE.txt")):
        if os.path.isfile(path):
            with open(path, encoding="utf-8", errors="replace") as fh:
                out.append(("Python", fh.read().strip()))
            break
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


def build(bootloader: bool = True) -> str:
    with open(SUMMARY, encoding="utf-8") as fh:
        parts = [fh.read().rstrip(), "", "", "Licence texts", "=============", ""]

    def add(title: str, text: str) -> None:
        parts.extend(["-" * 78, title, "-" * 78, "", text, ""])

    for title, text in python_texts():
        add(title, text)
    missing = []
    for name, version in runtime_pins() + ([("pyinstaller", "")] if bootloader else []):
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
    print(f"notices: {out} ({len(text) // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
