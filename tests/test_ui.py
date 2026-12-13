"""The window's wording, order and responsiveness (3.37 review): plurals, message boxes over the window, the
Side by side run row and list, task tips and the shared run rows (synthetic data only)."""
from pathlib import Path
import ast
import os
import sys


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from rstools.naming import file_label, plural  # noqa: E402


def _window_files():
    """Every module of the window (found, so a new window or dialog is never left out)."""
    found = []
    for dirpath, _dirs, files in os.walk(os.path.join(ROOT, "tpt_qt")):
        found += [os.path.relpath(os.path.join(dirpath, f), ROOT).replace(os.sep, "/") for f in files
                  if f.endswith(".py")]
    return sorted(found)


WINDOW_FILES = _window_files()
# message boxes shown when no window is left to open over (an update put in place after the window closed)
NO_WINDOW = {"tpt_qt/update_window.py"}


def test_plurals_and_box_names_read_as_words():
    assert plural(1, "train") == "1 train" and plural(2, "train") == "2 trains" and plural(0, "train") == "0 trains"
    assert plural(1, "clash") == "1 clash" and plural(3, "clash") == "3 clashes"
    assert plural(1200, "difference") == "1,200 differences"
    assert plural(2, "more file", "more files") == "2 more files"
    assert file_label("Original TRENT VL29 print(s):") == "original TRENT VL29 print"
    assert file_label("Section 4 PDF(s) (optional):") == "Section 4 PDF"
    assert file_label("Train print(s) - reference:") == "train print"
    assert file_label("Updated TRENT VL29 prints:") == "updated TRENT VL29 print"
    assert file_label("Original Attune XMLs:") == "original Attune XML"


def test_every_message_box_opens_over_the_window():
    """A message box or file dialog with no parent can open behind the Side by side window or on another display."""
    missing = []
    for rel in WINDOW_FILES:
        tree = ast.parse(Path(os.path.join(ROOT, rel)).read_text(encoding="utf-8"))
        for n in ast.walk(tree):
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                    and isinstance(n.func.value, ast.Name) and n.func.value.id in ("QMessageBox", "QFileDialog",
                                                                                   "QInputDialog", "QColorDialog")
                    and n.args and isinstance(n.args[0], ast.Constant) and n.args[0].value is None
                    and rel not in NO_WINDOW):
                missing.append(f"{rel}:{n.lineno}")
    assert WINDOW_FILES and not missing, missing
