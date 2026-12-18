"""The data files the app ships with (layouts, default tables, the built-in lists): every file under rstools/ that
is not Python, as git tracks it, for packaging/TrainPlanningTools.spec. Only tracked files: a stray real workbook,
.bak or .orig left in a local checkout is never bundled into a build (git ignores real planning files, so a walk
of the disk would have taken them). Without git (an exported copy of the source) the folder is walked as before."""
from __future__ import annotations

import os
import subprocess
from typing import List, Tuple


def _tracked(root: str) -> List[str]:
    """rstools/'s tracked files, relative to root with / separators; [] when git cannot say."""
    try:
        done = subprocess.run(["git", "-C", root, "ls-files", "-z", "--", "rstools"], capture_output=True,
                              timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        return []
    if done.returncode != 0:
        return []
    return [p for p in done.stdout.decode("utf-8", "replace").split("\0") if p]


def _walked(root: str) -> List[str]:
    out: List[str] = []
    for folder, _dirs, files in os.walk(os.path.join(root, "rstools")):
        out.extend(os.path.relpath(os.path.join(folder, n), root).replace(os.sep, "/") for n in files)
    return out


def data_files(root: str) -> List[Tuple[str, str]]:
    """(source path, folder inside the app) for each data file under rstools/, sorted."""
    names = _tracked(root) or _walked(root)
    out = []
    for rel in sorted(names):
        if rel.endswith((".py", ".pyc")) or "__pycache__" in rel.split("/"):
            continue
        src = os.path.join(root, *rel.split("/"))
        if os.path.isfile(src):                 # (a tracked file deleted in the working copy is not there to ship)
            out.append((src, os.path.dirname(rel).replace("/", os.sep)))
    return out
