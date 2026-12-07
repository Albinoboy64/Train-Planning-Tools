"""The window's wording, order and responsiveness (3.37 review): plurals, message boxes over the window, the
Live View run row and list, task tips and the shared run rows (synthetic data only)."""
from pathlib import Path
import ast
import os
import sys


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from rstools.naming import file_label, plural  # noqa: E402


def _gui_files():
    """Every module of the app that uses tkinter (found, so a new window or dialog is never left out)."""
    found = []
    for folder in ("cwn_compare", "rstools"):
        for dirpath, _dirs, files in os.walk(os.path.join(ROOT, folder)):
            for f in sorted(files):
                if f.endswith(".py"):
                    path = os.path.join(dirpath, f)
                    with open(path, encoding="utf-8") as fh:
                        if "tkinter" in fh.read():
                            found.append(os.path.relpath(path, ROOT).replace(os.sep, "/"))
    return sorted(found)


GUI_FILES = _gui_files()


def test_plurals_and_box_names_read_as_words():
    assert plural(1, "train") == "1 train" and plural(2, "train") == "2 trains" and plural(0, "train") == "0 trains"
    assert plural(1, "clash") == "1 clash" and plural(3, "clash") == "3 clashes"
    assert plural(1200, "difference") == "1,200 differences"
    assert plural(2, "more file", "more files") == "2 more files"
    assert file_label("Original TRENT VL29 print(s):") == "original TRENT VL29 print"
    assert file_label("Section 4 PDF(s) (optional):") == "Section 4 PDF"
    assert file_label("Train print(s) - reference:") == "train print"


def test_every_message_box_opens_over_the_window():
    """A message box without parent= can open behind the Live View window or on another display."""
    missing = []
    for rel in GUI_FILES:
        tree = ast.parse(Path(os.path.join(ROOT, rel)).read_text(encoding="utf-8"))
        for fn in ast.walk(tree):
            if not isinstance(fn, ast.FunctionDef) or not fn.args.args or fn.args.args[0].arg != "self":
                continue
            for n in ast.walk(fn):
                if not isinstance(n, ast.Call) or any(k.arg in ("parent", None) for k in n.keywords):
                    continue                    # parent= given (or passed in **kw)
                funcs = [n.func.body, n.func.orelse] if isinstance(n.func, ast.IfExp) else [n.func]
                if any(isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name)
                       and f.value.id in ("messagebox", "filedialog", "colorchooser", "simpledialog")
                       for f in funcs):          # (showwarning if ... else showinfo)(...) counts too
                    missing.append(f"{rel}:{n.lineno}")
    assert not missing, missing
