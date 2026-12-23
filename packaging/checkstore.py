"""What the check scripts share (trackmap_check, trackmap_ink, live_check, output_check, map_pictures,
qt_snapshots): where their results are kept (outside the repository: they are made from real data), saving and
reading a result, and the app's data folders pointed at a temporary one while a check runs from source."""
from __future__ import annotations

import contextlib
import gzip
import json
import os
from typing import Any, Callable, Dict, Iterator

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA_VARS = ("LOCALAPPDATA", "APPDATA")       # both, or a script run from source can reach the owner's data


def default_store(kind: str) -> str:
    """%LOCALAPPDATA%\\TrainPlanningTools-checks\\<kind> (or ~/.local/share/... elsewhere)."""
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "TrainPlanningTools-checks", kind)


def inside_repo(path: str, root: str = ROOT) -> bool:
    """True when path is the repository or inside it (letter case ignored; another drive is outside)."""
    full, top = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(root))
    try:
        return os.path.commonpath([full, top]) == top
    except ValueError:                      # (another drive: os.path.commonpath refuses to compare them)
        return False


def outside_repo(path: str, root: str = ROOT, error: Callable[[str], BaseException] = SystemExit,
                 why: str = "results are made from real data, keep them elsewhere") -> str:
    """The folder, made absolute; `error` raised when it is inside the repository (real data never goes there)."""
    full = os.path.abspath(path)
    if inside_repo(full, root):
        raise error(f"{full} is inside the repository: {why}.")
    return full


def save(result: Dict[str, Any], path: str) -> None:
    """A result as gzipped JSON, put in place only once it is whole."""
    tmp = path + ".part"
    with gzip.open(tmp, "wt", encoding="utf-8") as fh:
        json.dump(result, fh, sort_keys=True, separators=(",", ":"))
    os.replace(tmp, path)


def load(path: str) -> Dict[str, Any]:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


@contextlib.contextmanager
def private_data(folder: str) -> Iterator[str]:
    """LOCALAPPDATA and APPDATA pointed at folder while the block runs (and TPT_DATA_DIR, which would win over
    both, taken out), then put back as they were."""
    old = {k: os.environ.get(k) for k in (*DATA_VARS, "TPT_DATA_DIR")}
    os.environ.update({k: folder for k in DATA_VARS})
    os.environ.pop("TPT_DATA_DIR", None)
    try:
        yield folder
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
