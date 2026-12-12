"""Which box a dropped file goes to - the same rule on every tab."""
from __future__ import annotations

import os
from typing import Callable, List, Optional, Sequence, Tuple


# --------------------------------------------------------------------------- #
class Slot:
    """A file box files can be dropped on: its text now, the files it takes, and whether it holds several. `key`
    names the box for the caller. route_drop sets `text`, and `touched` once it has (even to the same text: the
    window reads the file again)."""

    def __init__(self, text: str, accepts: Callable[[str], bool], multi: bool = False, prefer=None,
                 key: object = None):
        self.text, self.accepts, self.multi, self.key = text or "", accepts, multi, key
        self.prefer = prefer or (lambda p: False)       # a file this box is the natural home of (when all full)
        self.touched = False

    def empty(self) -> bool:
        return not self.text.strip()

    def set(self, text: str) -> None:
        self.text, self.touched = text, True

    def files(self) -> List[str]:
        return [] if self.empty() else [p.strip() for p in self.text.split(";") if p.strip()]


def route_drop(files: Sequence[str], slots: Sequence[Slot], target: Optional[Slot] = None,
               join: Callable[[List[str]], str] = lambda fs: " ; ".join(fs)) -> Tuple[int, List[str]]:
    """Put dropped files into their boxes. Dropped on a box that takes the file: it replaces what is there (a
    box holding several files adds them). Dropped elsewhere: each file goes to the first empty box that takes
    it; when every such box is full, it replaces the one that is its natural home, else the last one. Two
    files for the same pair of boxes go in date order (the older first). Returns (files placed, files left
    over)."""
    files = list(files)
    if target is not None:
        mine = [f for f in files if target.accepts(f)]
        if mine:
            if target.multi:
                have = target.files()
                target.set(join(have + [f for f in mine if f not in have]))
            else:
                target.set(mine[0])
                mine = mine[:1]
            rest = [f for f in files if f not in mine]
            if not rest:
                return len(mine), []
            placed, left = route_drop(rest, [s for s in slots if s is not target])
            return len(mine) + placed, left
    placed, left = 0, []
    used: set = set()
    groups: dict = {}
    for f in files:                                   # files of one kind together (e.g. two CWNs: date order)
        kinds = tuple(i for i, s in enumerate(slots) if s.accepts(f))
        groups.setdefault(kinds, []).append(f)
    for kinds, fs in groups.items():
        fit = [slots[i] for i in kinds]
        if not fit:
            left += fs
            continue
        multi = [s for s in fit if s.multi]
        if multi and len(fit) == 1:
            s = multi[0]
            have = s.files()
            s.set(join(have + [f for f in fs if f not in have]))
            placed += len(fs)
            continue
        if len(fs) >= 2:
            fs = sorted(fs, key=_mtime)
            if len(fs) > len(fit):
                left += fs[len(fit):]
                fs = fs[:len(fit)]
            if len(fs) == len(fit):                   # a full set: replace them all, oldest first
                for s, f in zip(fit, fs):
                    s.set(f)
                    used.add(id(s))
                placed += len(fs)
                continue
        for f in fs:
            free = [s for s in fit if s.empty() and id(s) not in used]
            home = [s for s in fit if s.prefer(f) and id(s) not in used]
            choice = (home and home[0].empty() and home[0]) or (free and free[0]) or (home and home[0]) \
                or next((s for s in reversed(fit) if id(s) not in used), None)
            if choice is None:
                left.append(f)
                continue
            choice.set(f)
            used.add(id(choice))
            placed += 1
    return placed, left


DROPPED_FOLDER_MAX = 200       # files taken from one dropped folder (its own files, not its subfolders)


def expand_folders(paths: Sequence[str]) -> List[str]:
    """The dropped files, with each dropped folder replaced by the files directly in it (sorted; hidden and
    temporary Office '~$' files left out). Subfolders are not opened. A folder is read in one listing, which says
    which entries are files (on a network drive, looking at each file again cost a round trip to the server)."""
    out: List[str] = []
    for p in paths:
        if os.path.isdir(p):
            try:
                with os.scandir(p) as listing:
                    entries = sorted((e for e in listing if not e.name.startswith((".", "~$"))), key=lambda e: e.name)
                    files = [os.path.join(p, e.name) for e in entries if _is_file(e)]
            except OSError:
                continue
            out += files[:DROPPED_FOLDER_MAX]
        elif os.path.isfile(p):
            out.append(p)
    return out


def _is_file(entry: "os.DirEntry[str]") -> bool:
    try:
        return entry.is_file()
    except OSError:
        return False


def _mtime(path: str) -> float:
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


def filetypes(preferred: Sequence[str], *others: Sequence[str]) -> List[Tuple[str, str]]:
    """File-dialog filters for a box that takes several kinds of file, the preferred kind marked: each kind is
    (name, extension, ...), e.g. filetypes(("Attune XML", ".xml"), ("Attune VPT export", ".vpt")) ->
    [('Attune XML (preferred) or Attune VPT export', '*.xml *.vpt'), ('Attune XML (preferred)', '*.xml'),
    ('Attune VPT export', '*.vpt'), ('All files', '*.*')]."""
    def pats(kind: Sequence[str]) -> str:
        return " ".join("*" + e for e in kind[1:])

    kinds = [preferred, *others]
    first = f"{preferred[0]} (preferred)" if others else preferred[0]       # (one kind: nothing to prefer it to)
    out = [(first + "".join(f" or {k[0]}" for k in others) if others else first, " ".join(pats(k) for k in kinds))]
    if others:
        out.append((first, pats(preferred)))
        out += [(k[0], pats(k)) for k in others]
    return out + [("All files", "*.*")]
