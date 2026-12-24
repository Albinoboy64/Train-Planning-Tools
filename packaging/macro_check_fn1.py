"""The STP macro workbook's function 1 (compare a CWN or platform workings with an earlier one, vba/Differences.bas)
against the app's own comparison (cwn_compare.engine with its default choices): both run on the same two files,
and the changes each found and the cells each marked compared, so the VBA copy of the rules cannot drift.

    python packaging/macro_check_fn1.py NEW.xlsx OLD.xlsx [NEW.xlsx OLD.xlsx ...] [--out FOLDER]

The macros run in LibreOffice (packaging/lo_vba.py), the PC having no Excel. The macro reports what it found and
marked through DifferencesLastChanges and DifferencesLastMarks, not through the copy LibreOffice saves (which keeps
neither sheet names nor notes). Real files give counts only; the outputs stay in --out (default: a temporary
folder, removed after). Exit code 0 when the two agree on every pair, 1 when not, 2 when LibreOffice is missing."""
from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import tempfile
from collections import Counter
from typing import List, Optional, Sequence, Set, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (ROOT, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)
from macro_check import available, run_vba  # noqa: E402

FIELDS = ("category", "sheet_title", "block_key", "train", "field", "target", "target_key", "old", "new",
          "description", "note", "kind", "sort_time", "hide_old")


def _app_changes(new: str, old: str) -> List[Tuple[str, ...]]:
    """The app's changes, as the macro's DifferencesLastChanges gives them (the comparison's own order)."""
    from cwn_compare.compare import compare_models
    from cwn_compare.days import coverage
    from cwn_compare.engine import load_model
    from cwn_compare.model import leave_out_unread
    m_old, m_new = load_model(old), load_model(new)
    m_old, m_new, _ = leave_out_unread(m_old, m_new)
    base_old, _ = coverage(m_old, old)
    base_new, _ = coverage(m_new, new)
    changes = compare_models(m_old, m_new, loose=True, cover_old=base_old, cover_new=base_new)
    out = []
    for c in changes:
        d = c.to_dict()
        row = []
        for f in FIELDS:
            v = d[f]
            if f == "sort_time":
                v = "" if v is None else str(v)
            elif f == "hide_old":
                v = "1" if v else "0"
            row.append("" if v is None else str(v))
        out.append(tuple(row))
    return out


def _first_said(new: str, old: str) -> str:
    """What the app says before anything else when the two files have nothing to compare ('' when they have)."""
    from cwn_compare.engine import _nothing_matched, load_model
    return _nothing_matched(load_model(old), load_model(new))


def _app_marks(path: str, colour: str = "FFFF00") -> Set[Tuple[str, ...]]:
    """What the app marked on its copy, as DifferencesLastMarks gives it: fills of the highlight colour, struck previous
    values, the change notes column, the tab colours and the cover line."""
    import openpyxl
    from cwn_compare.model import parse_workbook
    wb = openpyxl.load_workbook(path, rich_text=True)
    model = parse_workbook(openpyxl.load_workbook(path))
    marks: Set[Tuple[str, ...]] = set()
    tabs = {sh.title: sh for sh in model.sheets.values()}
    for ws in wb.worksheets:
        if ws.sheet_state != "visible":
            continue
        sh = tabs.get(ws.title)
        if sh is None:
            for row in ws.iter_rows(max_row=40):
                for c in row:
                    if isinstance(c.value, str) and c.value.strip().lower().startswith("updates highlighted in"):
                        marks.add(("cover", ws.title, str(c.row), str(c.column), c.value))
            continue
        if ws.sheet_properties.tabColor is not None and ws.sheet_properties.tabColor.rgb:
            marks.add(("tab", ws.title, "0", "0", str(ws.sheet_properties.tabColor.rgb)[-6:].upper()))
        notes_col = next((c.column for c in ws[sh.header_row][max(sh.cols.values()):] if c.value == "Change notes"),
                         max(sh.cols.values()) + 1)
        for row in ws.iter_rows(min_row=sh.header_row + 1, max_col=notes_col):
            for c in row:
                fill = c.fill.fgColor.rgb if c.fill and c.fill.fill_type == "solid" else None
                if isinstance(fill, str) and fill[-6:].upper() == colour:
                    marks.add(("fill", ws.title, str(c.row), str(c.column), ""))
                if c.column == notes_col and c.value not in (None, ""):
                    marks.add(("note", ws.title, str(c.row), str(c.column), str(c.value)))
        head = ws.cell(sh.header_row, notes_col).value
        if head == "Change notes":
            marks.add(("note", ws.title, str(sh.header_row), str(notes_col), "Change notes"))
        for row in ws.iter_rows(min_row=sh.header_row + 1):
            for c in row:
                v = c.value
                if hasattr(v, "__iter__") and not isinstance(v, str):     # rich text: struck previous values
                    struck = "".join(str(getattr(p, "text", "")) for p in v
                                     if getattr(getattr(p, "font", None), "strike", False))
                    text = "".join(str(getattr(p, "text", p)) for p in v)
                    if struck:
                        marks.add(("struck", ws.title, str(c.row), str(c.column),
                                   (struck + "||" + text).replace("\n", "\\n")))
                elif c.font is not None and c.font.strike and v not in (None, ""):
                    from rstools.cells import cell_text
                    marks.add(("strike", ws.title, str(c.row), str(c.column), cell_text(v)))
    return marks


def _compare(new: str, old: str, folder: str, said: Sequence[object], marks: bool) -> List[str]:
    """One pair's differences: what the macro said (CompareWith, DifferencesLastChanges, DifferencesLastMarks)
    against the app."""
    from cwn_compare import engine
    from cwn_compare.options import Options
    diffs: List[str] = []
    look, words = _first_said(new, old), str(said[0] or "")
    if look and not words.startswith(look):
        diffs.append(f"said first only by the app: {look}")
    words = words[len(look):].lstrip() if look and words.startswith(look) else words
    if not re.match(r"[\d,]+ changes? found on ", words):                 # (else it says why it could not compare them)
        diffs.append(f"macro: {said[0]!r}")
    mine = [tuple(x.split("\t")) for x in str(said[1] or "").split("\n") if x]
    theirs = _app_changes(new, old)
    if Counter(mine) != Counter(theirs):
        extra = list((Counter(mine) - Counter(theirs)).elements())
        gone = list((Counter(theirs) - Counter(mine)).elements())
        diffs += [f"only the app: {dict(zip(FIELDS, a))}" for a in gone]
        diffs += [f"only the macro: {dict(zip(FIELDS, m))}" for m in extra]
    elif [m[1:2] + m[12:13] for m in mine] != [t[1:2] + t[12:13] for t in theirs]:
        # (by tab and time only: the app's order among equals comes from a set, so it is not fixed)
        diffs.append("the same changes in another order")
    if marks:
        out = os.path.join(folder, "app")
        os.makedirs(out, exist_ok=True)
        res = engine.run(Options(original=os.path.abspath(old), updated=os.path.abspath(new), output_dir=out))
        app = _app_marks(res["cwn"])
        got = {tuple(x.split("\t")) for x in str(said[2] or "").split("\n") if x}
        diffs += [f"marked only by the app: {m}" for m in sorted(app - got)]
        diffs += [f"marked only by the macro: {m}" for m in sorted(got - app)]
    return diffs


def check_pairs(pairs: Sequence[Tuple[str, str]], folder: str, marks: bool = True) -> List[List[str]]:
    """Each pair's differences between the app's and the macro's comparison of the newer file with the older ([]
    when none): every change found, in order, and (with `marks`) every cell marked on the copy. The macro runs
    once in LibreOffice for every pair."""
    from cwn_compare import __version__
    from rstools import stpmacro
    os.makedirs(folder, exist_ok=True)
    calls: List[Tuple[str, str, List[object]]] = [("Front", "SetUp", [__version__, stpmacro.write_data(folder)])]
    for i, (new, old) in enumerate(pairs, 1):
        os.makedirs(os.path.join(folder, str(i)), exist_ok=True)
        made = os.path.join(folder, str(i), "macro copy.xlsx")
        calls += [("Differences", "CompareWith", [os.path.abspath(new), os.path.abspath(old), made]),
                  ("Differences", "DifferencesLastChanges", []), ("Differences", "DifferencesLastMarks", [])]
    said = run_vba(stpmacro.modules(), calls, folder)
    return [_compare(new, old, os.path.join(folder, str(i)), said[3 * i - 2:3 * i + 1], marks)
            for i, (new, old) in enumerate(pairs, 1)]


def check(new: str, old: str, folder: str, marks: bool = True) -> List[str]:
    """The differences between the app's and the macro's comparison of `new` with `old` ([] when none)."""
    return check_pairs([(new, old)], folder, marks)[0]


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("files", nargs="+", help="pairs of files: the newer, then the one to compare it with")
    ap.add_argument("--out", default="", help="keep the outputs in this folder (outside the repository)")
    a = ap.parse_args(argv)
    if len(a.files) % 2:
        ap.error("give the files in pairs: the newer, then the one to compare it with")
    if not available():
        print("LibreOffice is not installed here, so the macros cannot be run.")
        return 2
    folder = a.out or tempfile.mkdtemp(prefix="tpt-macro-check-")
    bad = 0
    try:
        pairs = [(a.files[i], a.files[i + 1]) for i in range(0, len(a.files), 2)]
        for i, diffs in enumerate(check_pairs(pairs, folder), 1):
            print(f"Pair {i}: " + ("the app and the macro agree" if not diffs else f"{len(diffs)} differences"))
            for d in diffs[:20]:
                print("  " + d)
            bad += bool(diffs)
    finally:
        if not a.out:
            shutil.rmtree(folder, ignore_errors=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
