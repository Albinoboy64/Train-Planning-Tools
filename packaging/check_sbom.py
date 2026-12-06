"""Check the release SBOM: valid CycloneDX JSON listing every runtime package pinned in
packaging/build-requirements.txt at exactly its pinned version, Python and the bundled native libraries (Tcl/Tk,
tkdnd, PDFium, the PyInstaller bootloader) each with a version, and the app at its current version.

    python packaging/check_sbom.py TrainPlanningTools.cdx.json

    python packaging/check_sbom.py --qt TrainPlanningTools-qt.cdx.json      the Qt 6 preview's

Exits with 1 (and says what is wrong) if anything is missing or different."""
from __future__ import annotations

import json
import os
import sys
from typing import List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_sbom import QT_APP, app_version, preview_pins, purl_name, runtime_pins  # noqa: E402

NATIVE = ("python", "tcl-tk", "tkdnd", "pdfium", "pyinstaller-bootloader")
QT_NATIVE = ("python", "pdfium", "pyinstaller-bootloader")


def problems(bom: dict, pins=None, version: str = "", qt: bool = False) -> List[str]:
    out: List[str] = []
    if bom.get("bomFormat") != "CycloneDX" or not str(bom.get("specVersion", "")).startswith("1."):
        out.append("not a CycloneDX 1.x document")
    have = {(purl_name(c.get("name", "")), c.get("version", "")) for c in bom.get("components", [])}
    purls = {c.get("purl", "") for c in bom.get("components", [])}
    for name, ver in pins if pins is not None else (preview_pins() if qt else runtime_pins()):
        if (purl_name(name), ver) not in have:
            out.append(f"{name}=={ver} is not in the SBOM at that version")
        if f"pkg:pypi/{purl_name(name)}@{ver}" not in purls:
            out.append(f"{name}=={ver} has no matching pkg:pypi purl")
    versions = {c.get("name", ""): c.get("version", "") for c in bom.get("components", [])}
    for name in QT_NATIVE if qt else NATIVE:
        if not versions.get(name):
            out.append(f"{name} is not in the SBOM with a version")
    app = bom.get("metadata", {}).get("component", {})
    want = version or app_version(qt)
    name = QT_APP if qt else "TrainPlanningTools"
    if app.get("name") != name or app.get("version") != want:
        out.append(f"the SBOM is not for {name} {want}")
    return out


def main(argv: List[str]) -> int:
    qt = "--qt" in argv
    args = [a for a in argv if a != "--qt"]
    path = args[0] if args else ("TrainPlanningTools-qt.cdx.json" if qt else "TrainPlanningTools.cdx.json")
    try:
        with open(path, encoding="utf-8") as fh:
            bom = json.load(fh)
    except (OSError, ValueError) as exc:
        print(f"SBOM check failed: {path} could not be read ({exc})")
        return 1
    found = problems(bom, qt=qt)
    for p in found:
        print("SBOM check failed:", p)
    if not found:
        print(f"SBOM check passed: {len(bom.get('components', []))} components, every runtime pin present")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
