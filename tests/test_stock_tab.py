"""The Stock Tools tab split out of the window (IMP-01): its jobs and drop routing work without a window, every
message a job sends has a handler, and the window keeps every name it had (synthetic data only)."""
import ast
import os
import queue
import subprocess
import sys
from pathlib import Path

from shared_fixtures import ROOT
sys.path.insert(0, ROOT)


def test_stock_jobs_and_drops_need_no_window():
    """The tab's work and drop routing load without a window toolkit (so they can be tested and reused without a
    display)."""
    code = ("import sys; import cwn_compare.stock_jobs, cwn_compare.stock_drop, cwn_compare.stock_specs; "
            "bad = [m for m in sys.modules if m.split('.')[0] in ('tkinter', 'PySide6', 'shiboken6', 'tpt_qt')]; "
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
    src = Path(ROOT, "tpt_qt", "stock", "tab.py").read_text(encoding="utf-8")
    call = next(n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call)
                and getattr(n.func, "attr", "") == "Dispatcher")
    table = next(a for a in call.args if isinstance(a, ast.Dict))
    handled = {k.value for k in table.keys if isinstance(k, ast.Constant)}
    sent = _kinds_put(os.path.join(ROOT, "cwn_compare", "stock_jobs.py"))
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
    assert route([p["old.xlsx"], p["new.xlsx"]], "compare")[:3] == ("cwns", [p["old.xlsx"], p["new.xlsx"]], "")
    assert route([p["plan.xml"]], "compare").action == "station"           # an XML alone: the station book
    assert route([p["old.xlsx"]], "compare", section="util").action == "reorder"
    assert route([p["old.xlsx"]], "reorder").action == "reorder_file"       # dropped anywhere while reordering
    assert route([p["old.xlsx"]], "reorder", on_box=True).action == "cwns"  # ... but on a comparison box
    assert route(folders, "compare")[:3] == ("batch", folders, "")
    assert route([p["other.vpt"]], "compare").action == "book_merge"
    assert route([p["print.pdf"]], "station").action == "book_merge"        # an F3 print, for the book only
    assert route([p["print.pdf"]], "compare").action == "warn"
    assert route([p["plan.xml"], p["notes.cif"]], "berth_make")[:3] == ("berth", [p["plan.xml"], p["notes.cif"]], "")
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
    assert q.get_nowait() == ("bookops", 1, [], [])


def test_adding_other_operators_trains_needs_their_files(tmp_path):
    """Add other operators' trains cannot run without their files, so the box is required and checked up front."""
    from cwn_compare.options import Options
    from cwn_compare.stock_checks import berthing
    from cwn_compare.stock_specs import BERTH_MODES
    assert BERTH_MODES["add_others"][1][1][0] == "Other operators:"
    cwn = tmp_path / "cwn.xlsx"
    cwn.write_bytes(b"")
    assert berthing(Options(mode="add_others"), [str(cwn), ""]) == "Choose the other operators."
    vpt = tmp_path / "other.vpt"
    vpt.write_bytes(b"")
    assert berthing(Options(mode="add_others"), [str(cwn), str(vpt)]) == ""
