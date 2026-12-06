"""Write the release's software bill of materials (SBOM) in CycloneDX 1.6 JSON.

    python packaging/make_sbom.py TrainPlanningTools.cdx.json

It lists what is inside TrainPlanningTools.exe: the app itself, the Python it is built with, every package in the
'# the app' section of packaging/build-requirements.txt at its exact pinned version (with a pkg:pypi purl), and the
native parts bundled with them: Tcl/Tk, the tkdnd drag-and-drop library, PDFium and the PyInstaller bootloader.
Test and build tools (pytest, ruff, the rest of PyInstaller...) are not shipped, so they are not listed. Versions
are read from the Python running this (the build's own) and its installed packages, the requirements file and the
app's version: never settings, the data folder or any planning file. The same build always gives the same SBOM
(apart from its timestamp and serial number).

    python packaging/make_sbom.py --qt TrainPlanningTools-qt.cdx.json

does the same for the Qt 6 preview (TrainPlanningTools-qt.exe): the runtime packages its spec bundles (not Tk's drag
and drop), PySide6-Essentials and shiboken6 from packaging/qt-requirements.txt (Qt's own libraries come inside
them), Python, PDFium and the bootloader."""
from __future__ import annotations

import datetime
import json
import os
import platform
import re
import sys
import uuid
from typing import Dict, List, Sequence, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pins as pinfile  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REQUIREMENTS = os.path.join(ROOT, "packaging", "build-requirements.txt")
APP_SECTION = "# the app"


SPEC = os.path.join(ROOT, "packaging", "TrainPlanningTools.spec")
QT_SPEC = os.path.join(ROOT, "packaging", "TrainPlanningTools-qt.spec")
QT_SECTION = "# qt for python"          # packaging/qt-requirements.txt: the packages the preview ships (not pytest-qt)


def runtime_pins(path: str = REQUIREMENTS, spec: str = SPEC) -> List[Tuple[str, str]]:
    """(name, version) of each package in the requirements file's '# the app' section, in file order, less the
    packages the spec leaves out."""
    pins = [(p.name, p.version) for p in pinfile.read(path) if p.section.lower().startswith(APP_SECTION)]
    if not pins:
        raise ValueError(f"No '{APP_SECTION}' packages found in {path}")
    left_out = excluded_packages(spec)
    return [(n, v) for n, v in pins if n.lower().replace("-", "_") not in left_out]


def qt_pins(path: str = pinfile.QT) -> List[Tuple[str, str]]:
    """(name, version) of the Qt packages the preview ships: qt-requirements.txt's '# Qt for Python' section."""
    pins = [(p.name, p.version) for p in pinfile.read(path) if p.section.lower().startswith(QT_SECTION)]
    if not pins:
        raise ValueError(f"No '# Qt for Python' packages found in {path}")
    return pins


def preview_pins() -> List[Tuple[str, str]]:
    """Every pinned package inside the Qt preview: the backend's runtime packages and the Qt ones."""
    return runtime_pins(spec=QT_SPEC) + qt_pins()


def excluded_packages(path: str = SPEC) -> set:
    """Top-level packages the spec leaves out of the exe (its EXCLUDES list, read as text: the spec needs
    PyInstaller to run). A package installed for the build but not bundled is not in the bill of materials."""
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return set()
    m = re.search(r"^EXCLUDES = \[(.*?)^\]", text, re.S | re.M)
    names = re.findall(r'"([A-Za-z0-9_.]+)"', m.group(1)) if m else []
    return {n.lower() for n in names if "." not in n}


def python_version() -> str:
    """The Python this runs on: the build's own, so the one PyInstaller bundles."""
    return platform.python_version()


def bootloader_version(path: str = REQUIREMENTS) -> str:
    """The PyInstaller version pinned for the build: its bootloader starts the exe, so it is shipped."""
    for pin in pinfile.read(path):
        if pinfile.norm(pin.name) == "pyinstaller":
            return pin.version
    raise ValueError(f"PyInstaller is not pinned in {path}")


def native_parts(qt: bool = False) -> List[Tuple[str, str, str, str]]:
    """(name, version, purl, description) of each native library bundled beside the Python packages, read from
    the Python and packages installed for the build. ValueError if one cannot be found (an incomplete build). The Qt
    preview has no Tcl/Tk or tkdnd (Qt's libraries are inside the PySide6-Essentials package)."""
    if qt:
        try:
            from pypdfium2.version import PDFIUM_INFO
            pdfium = str(getattr(PDFIUM_INFO, "build", "") or "")
        except Exception as exc:             # noqa: BLE001 - any failure means the build is incomplete
            raise ValueError(f"a bundled native library could not be identified: {exc}") from exc
        if not pdfium:
            raise ValueError("PDFium has no version")
        boot = bootloader_version()
        return [("pdfium", pdfium, f"pkg:generic/pdfium@{pdfium}",
                 "PDFium (Chromium build number), bundled by pypdfium2"),
                ("pyinstaller-bootloader", boot, f"pkg:pypi/pyinstaller@{boot}",
                 "the PyInstaller bootloader that starts the exe (compiled from source)")]
    try:
        import tkinter
        tcl = str(tkinter.Tcl().eval("info patchlevel"))
        import tkinterdnd2
        folder = os.path.join(os.path.dirname(os.path.abspath(tkinterdnd2.__file__)), "tkdnd")
        tkdnd = ""
        for sub in sorted(os.listdir(folder)):
            index = os.path.join(folder, sub, "pkgIndex.tcl")
            if os.path.isfile(index):
                with open(index, encoding="utf-8", errors="replace") as fh:
                    m = re.search(r"package ifneeded tkdnd ([0-9][\w.]*)", fh.read())
                if m:
                    tkdnd = m.group(1)
                    break
        from pypdfium2.version import PDFIUM_INFO
        pdfium = str(getattr(PDFIUM_INFO, "build", "") or "")
    except Exception as exc:                 # noqa: BLE001 - any failure means the build is incomplete
        raise ValueError(f"a bundled native library could not be identified: {exc}") from exc
    if not (tcl and tkdnd and pdfium):
        raise ValueError(f"a bundled native library has no version (Tcl/Tk {tcl!r}, tkdnd {tkdnd!r}, "
                         f"PDFium {pdfium!r})")
    boot = bootloader_version()
    return [("tcl-tk", tcl, f"pkg:generic/tcl-tk@{tcl}", "Tcl/Tk, bundled with Python's tkinter"),
            ("tkdnd", tkdnd, f"pkg:github/petasis/tkdnd@{tkdnd}", "drag and drop for Tk, bundled by tkinterdnd2"),
            ("pdfium", pdfium, f"pkg:generic/pdfium@{pdfium}", "PDFium (Chromium build number), bundled by pypdfium2"),
            ("pyinstaller-bootloader", boot, f"pkg:pypi/pyinstaller@{boot}",
             "the PyInstaller bootloader that starts the exe (compiled from source)")]


def app_version(qt: bool = False) -> str:
    """cwn_compare.__version__ (the Tk app), or tpt_qt.__version__ (the Qt preview), read as text."""
    package = "tpt_qt" if qt else "cwn_compare"
    with open(os.path.join(ROOT, package, "__init__.py"), encoding="utf-8") as fh:
        m = re.search(r'__version__\s*=\s*"([^"]+)"', fh.read())
    if not m:
        raise ValueError(f"__version__ not found in {package}/__init__.py")
    return m.group(1)


QT_APP = "TrainPlanningTools-qt"


def purl_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()        # PEP 503 normalised, as the pypi purl type expects


def build(pins: List[Tuple[str, str]], python: str, version: str,
          native: Sequence[Tuple[str, str, str, str]] = (), app: str = "TrainPlanningTools") -> Dict:
    components = [{"type": "framework", "bom-ref": f"python@{python}", "name": "python", "version": python,
                   "purl": f"pkg:generic/python@{python}", "description": "CPython, bundled by PyInstaller"}]
    for name, ver, purl, about in native:
        components.append({"type": "library", "bom-ref": f"{name}@{ver}", "name": name, "version": ver,
                           "purl": purl, "description": about})
    for name, ver in pins:
        components.append({"type": "library", "bom-ref": f"pkg:pypi/{purl_name(name)}@{ver}", "name": name,
                           "version": ver, "purl": f"pkg:pypi/{purl_name(name)}@{ver}"})
    app_ref = f"{app}@{version}"
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "version": 1,
        "metadata": {
            "timestamp": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "tools": {"components": [{"type": "application", "name": "make_sbom.py",
                                      "description": "Train Planning Tools packaging script"}]},
            "component": {"type": "application", "bom-ref": app_ref, "name": app, "version": version,
                          "description": "Train Planning Tools Qt 6 preview" if app == QT_APP
                          else "Train Planning Tools portable Windows app"},
        },
        "components": components,
        "dependencies": [{"ref": app_ref, "dependsOn": [c["bom-ref"] for c in components]}],
    }


def main(argv: List[str]) -> int:
    qt = "--qt" in argv
    args = [a for a in argv if a != "--qt"]
    out = args[0] if args else ("TrainPlanningTools-qt.cdx.json" if qt else "TrainPlanningTools.cdx.json")
    if qt:
        bom = build(preview_pins(), python_version(), app_version(qt=True), native_parts(qt=True), app=QT_APP)
    else:
        bom = build(runtime_pins(), python_version(), app_version(), native_parts())
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(bom, fh, indent=2)
        fh.write("\n")
    print(f"SBOM: {out} ({len(bom['components'])} components)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
