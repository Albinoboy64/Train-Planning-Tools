"""The one list of file kinds the boxes take (rstools/filetypes.py, stage 10): every Browse... dialog builds its
filter there, so a kind has one name and the same extensions everywhere."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools import filetypes as FT  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# save dialogs, and the files only one task reads, keep their own filters
OWN = ("backups (*.zip)", "progress (*.json", "Excel workbook (*.xlsx);;PDF (*.pdf);;Word document (*.docx)",
       "PNG picture (*.png)", "CORPUS (*.json", "SMART (*.json", "Train service codes (*.xml")


def test_a_filter_names_each_kind_once_and_ends_with_all_files():
    assert FT.dialog_filter("xml") == "Attune XML (*.xml);;All files (*.*)"
    assert FT.dialog_filter("xml", "vpt", name="Plan") == (
        "Plan (*.xml *.vpt);;Attune XML (*.xml);;Attune VPT export (*.vpt);;All files (*.*)")
    assert FT.dialog_filter("prints", "f3").startswith("Train prints or Attune F3 print (*.pdf *.docx *.docm);;")
    assert FT.exts("workbook", "loadings", "xml") == (".xlsx", ".xlsm", ".xml")


def test_no_open_dialog_writes_its_own_filter():
    found, read = [], 0
    for top in ("tpt_qt", "rstools", "cwn_compare"):
        for folder, _dirs, files in os.walk(os.path.join(ROOT, top)):
            for name in files:
                path = os.path.join(folder, name)
                if not name.endswith(".py") or path.endswith(os.path.join("rstools", "filetypes.py")):
                    continue
                read += 1
                with open(path, encoding="utf-8") as fh:
                    for n, line in enumerate(fh, 1):
                        if re.search(r"\(\*\.[a-z]", line) and not any(o in line for o in OWN):
                            found.append(f"{os.path.relpath(path, ROOT)}:{n}")
    assert read > 100                       # (a walk that finds no files must not pass)
    assert found == []
