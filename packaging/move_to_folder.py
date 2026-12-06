"""The single TrainPlanningTools.exe published with each release since 3.42.143, built by
packaging/TrainPlanningTools-mover.spec with the release's TrainPlanningTools-portable.zip inside it.

Copies of the app from before 3.42.143 were one exe, and their updater downloads 'TrainPlanningTools.exe', puts it
in place of itself and starts it. This exe then moves that copy to the folder app: it unpacks the zip it carries
beside itself, puts the folder app in place (rstools.install.swap: this exe becomes TrainPlanningTools.exe.old, which
the folder app deletes when it starts) and opens it, passing on any command-line options and, for a command, its exit
code. The TrainPlanningTools-data folder (settings, saved work) is left where it is, beside the app.

If the folder cannot be written to, nothing is changed and a message says to download the zip instead."""
from __future__ import annotations

import os
import subprocess
import sys

from rstools import install

PAGE = "https://github.com/Albinoboy64/Train-Planning-Tools/releases/latest"
TITLE = "Train Planning Tools"


def _message(text: str):
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, TITLE, 0x10)        # MB_ICONERROR
    except Exception:
        sys.stderr.write(text + "\n")


def move(here: str, carried: str) -> str:
    """Unpack the carried zip beside this exe and put the folder app in place; the path of its exe."""
    install.clean(here, stale_after=0)               # what an earlier update left, and any half-made unpacking
    staging = install.unpack(carried, os.path.join(here, install.STAGING))
    install.swap(staging, here)
    return os.path.join(here, install.EXE)


def main(argv) -> int:
    here = os.path.dirname(os.path.abspath(sys.executable))
    carried = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))),
                           "TrainPlanningTools-portable.zip")
    try:
        exe = move(here, carried)
    except (OSError, install.InstallError) as exc:
        _message("Train Planning Tools could not be set up in this folder, so nothing was changed.\n\n"
                 f"{exc}\n\nDownload TrainPlanningTools-portable.zip from the release page ({PAGE}), unzip it "
                 "and keep the TrainPlanningTools-data folder beside the app, so your settings stay with it.")
        return 1
    env = dict(os.environ)
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"      # the folder app is a program of its own, not part of this one
    if not argv:                                     # opened by an older version's updater, or from Explorer
        subprocess.Popen([exe], cwd=here, env=env, close_fds=True,
                         creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
        return 0
    # a command: run where it was started (its paths may be relative to there) and pass on its exit code
    return subprocess.call([exe, *argv], env=env)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
