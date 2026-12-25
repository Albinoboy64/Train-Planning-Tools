"""The reference a timetable is checked against (the 'print_tt' task): Attune Single Train Report prints, any number,
or one Attune train list. The files' type says which."""
from __future__ import annotations

from typing import List, Sequence

PRINT_EXTS = (".pdf", ".docx", ".docm")
LIST_EXTS = (".xlsx", ".xlsm", ".csv")
ONE_KIND = "The reference is either train prints or one Attune train list. Take the other files out of the box."


def is_list(paths: Sequence[str]) -> bool:
    """The reference is a train list, not train prints."""
    return bool(paths) and all(p.lower().endswith(LIST_EXTS) for p in paths)


def problem(paths: Sequence[str]) -> str:
    """What is wrong with the files chosen ('' for prints only, or one train list)."""
    lists = [p for p in paths if p.lower().endswith(LIST_EXTS)]
    return ONE_KIND if lists and len(paths) > 1 else ""


def added(existing: Sequence[str], new: Sequence[str]) -> List[str]:
    """The box after files are dropped on it: prints join the prints there, a train list (or prints dropped where a
    list was) takes the place of what was there."""
    prints = [p for p in new if not p.lower().endswith(LIST_EXTS)]
    if not prints:
        return list(new[:1])
    return list(dict.fromkeys([p for p in existing if not p.lower().endswith(LIST_EXTS)] + prints))
