"""The Stock Tools tab split out of the window (IMP-01): its jobs and drop routing work without a window, every
message a job sends has a handler, and the window keeps every name it had (synthetic data only)."""
import ast
import os
import queue
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def test_stock_jobs_and_drops_need_no_window():
    """The tab's work and drop routing load without tkinter (so they can be tested and reused without a display)."""
    code = ("import sys; import cwn_compare.stock_jobs, cwn_compare.stock_drop, cwn_compare.stock_specs; "
            "bad = [m for m in sys.modules if m == 'tkinter' or m.startswith('tkinter.')]; "
            "assert not bad, bad")
    subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=True)


def _kinds_put(path: str) -> set:
    """The message kinds a module puts on the queue: q.put(("kind", ...))."""
    tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    kinds = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "put"
                and node.args and isinstance(node.args[0], ast.Tuple) and node.args[0].elts
                and isinstance(node.args[0].elts[0], ast.Constant)):
            kinds.add(node.args[0].elts[0].value)
    return kinds


def test_every_job_message_has_a_handler():
    """Each kind of message the jobs send is shown by the tab: a kind with no handler would be dropped silently."""
    src = Path(ROOT, "cwn_compare", "stock_tab.py").read_text(encoding="utf-8")
    poll = next(n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.FunctionDef) and n.name == "_poll")
    table = next(n for n in ast.walk(poll) if isinstance(n, ast.Dict))
    handled = {k.value for k in table.keys if isinstance(k, ast.Constant)}
    sent = _kinds_put(os.path.join(ROOT, "cwn_compare", "stock_jobs.py"))
    sent |= _kinds_put(os.path.join(ROOT, "cwn_compare", "gui_dialogs.py"))      # the update check
    assert sent and sent <= handled, sorted(sent - handled)


def test_drops_are_routed_without_a_window(tmp_path):
    from cwn_compare.stock_drop import route
    names = ("old.xlsx", "new.xlsx", "plan.xml", "other.vpt", "print.pdf", "notes.cif")
    p = {}
    for n in names:
        p[n] = str(tmp_path / n)
        Path(p[n]).touch()
    (tmp_path / "A").mkdir()
    (tmp_path / "B").mkdir()
    folders = [str(tmp_path / "A"), str(tmp_path / "B")]
    assert route([p["old.xlsx"], p["new.xlsx"]], "compare") == ("cwns", [p["old.xlsx"], p["new.xlsx"]], "")
    assert route([p["plan.xml"]], "compare").action == "station"           # an XML alone: the station book
    assert route([p["old.xlsx"]], "compare", section="util").action == "reorder"
    assert route([p["old.xlsx"]], "reorder").action == "reorder_file"       # dropped anywhere while reordering
    assert route([p["old.xlsx"]], "reorder", on_box=True).action == "cwns"  # ... but on a comparison box
    assert route(folders, "compare") == ("batch", folders, "")
    assert route([p["other.vpt"]], "compare").action == "book_merge"
    assert route([p["print.pdf"]], "station").action == "book_merge"        # an F3 print, for the book only
    assert route([p["print.pdf"]], "compare").action == "warn"
    assert route([p["plan.xml"], p["notes.cif"]], "berth_make") == ("berth", [p["plan.xml"], p["notes.cif"]], "")
    gone = str(tmp_path / "gone.xlsx")
    assert route([gone, p["plan.xml"]], "berth_round", section="berth").paths == [p["plan.xml"]]
    warn = route([str(tmp_path / "x.zip")], "compare", section="util")
    assert warn.action == "warn" and "Attune XML" in warn.message


class _Q(queue.Queue):
    stopping = False


def test_jobs_report_through_the_queue(tmp_path):
    from cwn_compare import stock_jobs
    from cwn_compare.options import Options
    q = _Q()
    stock_jobs.previous_rounds(str(tmp_path / "missing.xlsx"), 7, q)
    kind, token, text, colours = q.get_nowait()
    assert (kind, token, colours) == ("previnfo", 7, []) and text
    stock_jobs.folder_pairs(str(tmp_path / "no"), str(tmp_path / "none"), 3, q)
    assert q.get_nowait() == ("pairs", 3, None)
    o = Options(original=str(tmp_path / "a.xlsx"), updated=str(tmp_path / "b.xlsx"), output_dir=str(tmp_path))
    stock_jobs.compare(o, q)                     # the files are not there: an error message, never an exception
    items = []
    while not q.empty():
        items.append(q.get_nowait())
    assert items and items[-1][0] == "error"
    stock_jobs.book_operators([], 1, q)
    assert q.get_nowait() == ("bookops", 1, [])


def test_the_window_keeps_its_names():
    """Names other modules and tests take from `cwn_compare.gui` are still there after the split."""
    pytest.importorskip("tkinter")
    from cwn_compare import gui
    for name in ("App", "main", "finish_update", "STOCK_TASKS", "STOCK_GROUPS", "BERTH_MODES", "APP_WIDE",
                 "TAB_NAMES", "ColourPicker", "MenuBar", "_open_path", "messagebox", "theme", "errorlog"):
        assert hasattr(gui, name), name
    for method in ("_run", "_poll", "_on_drop", "_collect", "_mode_changed", "_on_close", "_open_error_log",
                   "_load_saved", "_run_berthing", "_run_station_book", "get_state", "set_state", "clear_inputs"):
        assert callable(getattr(gui.App, method)), method
