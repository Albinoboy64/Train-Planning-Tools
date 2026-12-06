"""Zip the built folder app for the release: TrainPlanningTools-portable.zip, one folder 'Train Planning Tools'
holding the app (TrainPlanningTools.exe, TrainPlanningTools-app) with TrainPlanningTools-cli.cmd, the README, the
licence and the third-party notices beside it. The updater unpacks this zip (rstools/install.py), and the one-file
mover (packaging/TrainPlanningTools-mover.spec) carries it.

    python packaging/make_portable.py dist/TrainPlanningTools TrainPlanningTools-portable.zip

The same build gives the same zip: the files are in name order, with one fixed date and the same permissions."""
from __future__ import annotations

import os
import sys
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from rstools import install  # noqa: E402

STAMP = (2026, 1, 1, 0, 0, 0)


def files(app: str):
    """(path on disk, path in the zip) for the app folder and the documents shipped beside it."""
    for part in install.PARTS:
        if not os.path.lexists(os.path.join(app, part)):
            raise SystemExit(f"{part} is missing from {app}: build the app first (packaging/TrainPlanningTools.spec)")
    extras = {"TrainPlanningTools-cli.cmd": os.path.join(ROOT, "packaging", "TrainPlanningTools-cli.cmd"),
              "README.md": os.path.join(ROOT, "README.md"), "LICENSE.txt": os.path.join(ROOT, "LICENSE"),
              "THIRD_PARTY_NOTICES.txt": os.path.join(ROOT, "build", "notices", "THIRD_PARTY_NOTICES.txt")}
    out = []
    for folder, dirs, names in os.walk(app):
        dirs[:] = [d for d in dirs if d != "TrainPlanningTools-data"]      # a data folder made by a smoke test
        for name in names:
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, app).replace(os.sep, "/")
            if rel not in extras:                    # (the .cmd copied in for its smoke test: added from the repo)
                out.append((path, rel))
    for name, path in extras.items():
        if not os.path.isfile(path):
            raise SystemExit(f"{path} is missing (THIRD_PARTY_NOTICES.txt: python packaging/make_notices.py)")
        out.append((path, name))
    return sorted(out, key=lambda pair: pair[1].lower())


def make(app: str, out: str):
    tmp = out + ".part"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for path, name in files(app):
            info = zipfile.ZipInfo(f"{install.ZIP_FOLDER}/{name}", STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            with open(path, "rb") as src, z.open(info, "w") as dest:
                while chunk := src.read(1024 * 1024):
                    dest.write(chunk)
    os.replace(tmp, out)
    print(f"{out}: {os.path.getsize(out) / 1024 / 1024:.1f} MB")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    make(sys.argv[1], sys.argv[2])
