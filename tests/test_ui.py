"""The window's wording, order and responsiveness (3.37 review): plurals, message boxes over the window, the
Live View run row and list, task tips and the shared run rows (synthetic data only)."""
from pathlib import Path
import ast
import os
import sys
import time

import pytest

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


def test_every_help_tip_belongs_to_a_control_that_exists():
    """Tips are found by a control's text: a renamed control leaves its tip behind, never shown."""
    tips_tree = ast.parse(Path(os.path.join(ROOT, "rstools/help_text.py")).read_text(encoding="utf-8"))
    TIPS = next(ast.literal_eval(n.value) for n in tips_tree.body          # read from the source: runs without Tk
                if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "TIPS" for t in n.targets))
    texts = []                                         # every string in the window code (joined parts too)
    for rel in GUI_FILES + ["rstools/live/adapters.py", "rstools/statspack/engine.py",
                            "rstools/timetable/engine.py", "rstools/theme.py"]:
        tree = ast.parse(Path(os.path.join(ROOT, rel)).read_text(encoding="utf-8"))
        texts += [" ".join(n.value.split()) for n in ast.walk(tree)
                  if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    source = "\n".join(texts)
    stale = [k for k in TIPS if k not in source and k.rstrip(":") not in source]
    assert not stale, stale


@pytest.fixture
def app(monkeypatch, tmp_path):
    pytest.importorskip("tkinter")
    import tkinter as tk
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    try:
        import cwn_compare.gui as g
        window = g.App()
    except tk.TclError:
        pytest.skip("no display")
    yield window
    window.destroy()


def test_each_tab_has_the_same_run_row(app):
    """Run | progress bar (stretching) | Stop on one row, the status line under it, on every tab."""
    for tab in (app, app.stats_tab, app.tt_tab, app.live_tab):
        run, stop, bar = tab.run_btn.grid_info(), tab.stop_btn.grid_info(), (tab.prog if hasattr(tab, "prog")
                                                                             else None)
        assert run["row"] == stop["row"] and int(stop["column"]) > int(run["column"])
        if bar is not None and bar.master is tab.stop_btn.master:
            info = bar.grid_info()
            assert (info["row"], info["column"]) != (stop["row"], stop["column"])     # never on top of Stop
            assert int(info["column"]) < int(stop["column"]) and "e" in info["sticky"] and "w" in info["sticky"]
        assert tab.status.grid_info()["row"] != run["row"] or tab.status.master is not tab.run_btn.master


def test_the_task_list_shows_the_tip_of_the_task_chosen(app):
    from rstools.help_text import _TextTip, lookup
    box = app.stats_tab.task_box
    box.show("seats")
    tip = _TextTip(box, box)
    tip.show()
    try:
        assert tip.text == lookup(box.get()) and "headcode group" in tip.text
    finally:
        tip.hide()


def test_choosing_the_same_live_task_keeps_the_results(app):
    from rstools.live.model import CHANGED, LiveItem, LiveResult, LiveRow
    live = app.live_tab
    live.mode_box.show("cwn")
    live._task_picked()
    res = LiveResult("t", ["Field", "a", "b"], [LiveItem("1", "g", "1A01", CHANGED, "Time changed",
                                                         [LiveRow(["Time", "0700", "0705"], CHANGED)])])
    live._loaded("cwn", res, False, {}, None)
    assert live.listv.get_children() == ("1",)
    live.mode_box.show("cwn")
    live._task_picked()                                  # the same task again: nothing is cleared
    assert live.result is not None and live.listv.get_children() == ("1",)
    live.mode_box.show("tprs")
    live._task_picked()                                  # another task: cleared
    assert live.result is None and not live.listv.get_children()


def test_a_long_live_list_fills_in_batches(app):
    """20,000 trains: the first rows (and the selection) at once, the rest between events."""
    from rstools.live import gui_tab
    from rstools.live.model import CHANGED, LiveItem, LiveResult, LiveRow
    live = app.live_tab
    live.mode_box.show("cwn")
    live._task_picked()
    items = [LiveItem(str(i), "g", f"1A{i:05d}", CHANGED, "Time changed", [LiveRow(["Time", "0700", "0705"], CHANGED)])
             for i in range(20000)]
    t0 = time.perf_counter()
    live._loaded("cwn", LiveResult("t", ["Field", "a", "b"], items), False, {}, None)
    first = time.perf_counter() - t0
    assert len(live.listv.get_children()) == gui_tab.LIST_BATCH and live.listv.selection() == ("0",)
    assert first < 5
    end = time.monotonic() + 30
    while len(live.listv.get_children()) < 20000 and time.monotonic() < end:
        app.update()
    assert len(live.listv.get_children()) == 20000 and live.listv.selection() == ("0",)


def test_the_live_stop_button_can_be_seen(app):
    live = app.live_tab
    app.notebook.select(3)
    app.update()
    assert live.stop_btn.winfo_ismapped() and live.prog.winfo_ismapped()
    sx, px = live.stop_btn.winfo_rootx(), live.prog.winfo_rootx()
    assert sx >= px + live.prog.winfo_width()                    # the bar ends before the button starts


def test_f1_opens_the_guide_of_the_tab_shown(app):
    """IMP-27: Help > User guide (F1) opens the guide in the app at the chapter of the tab shown; the Find box keeps
    only the sections that mention a word."""
    app.notebook.select(1)                                        # Stats Pack
    app.update()
    win = app.open_guide()
    assert "Stats Pack" in win.shown().splitlines()[0] and len(win.shown()) > 200
    assert app.open_guide() is win                                # one window, brought to the front
    win.find.set("wash")
    win.update()
    from rstools import guide
    text = {(c, s): (s + " " + " ".join(ps)).casefold() for c, ss in guide.GUIDE for s, ps in ss}
    found = [win.items[i] for i in win.items if win.tree.parent(i)]
    assert found and all("wash" in text[f] for f in found)
    assert len(found) < len(text)                                 # (some sections left out)
    assert win.found.cget("text").endswith(("section", "sections"))
    win.destroy()


def test_f1_opens_the_section_of_the_task_chosen(app):
    """IMP-42: on Timing Tools with the Section 4 check chosen, F1 opens its section, not the chapter's start;
    choosing another task and pressing F1 again moves the open guide to that task's section."""
    app.notebook.select(2)                                        # Timing Tools
    app.tt_tab.mode.set("section4")
    app.update()
    win = app.open_guide()
    try:
        assert win.shown().splitlines()[0] == "Timing Tools - Check an Attune XML against Section 4 possessions"
        app.tt_tab.mode.set("associations")
        app.update()
        assert app.open_guide() is win
        assert win.shown().splitlines()[0] == "Timing Tools - Check associations and RSIDs against the tracker"
    finally:
        win.destroy()


def test_settings_turns_the_copying_of_imported_files_off_and_on(app):
    """IMP-38: Settings > General > Keep a copy of each file brought in sets rstools.imported.ENABLED and is
    remembered with the app's settings."""
    from rstools import imported
    assert imported.ENABLED is True and app.keep_imported_var.get() is True
    try:
        app.keep_imported_var.set(False)
        app._keep_imported_changed()
        assert imported.ENABLED is False and app.opts.keep_imported is False
    finally:
        app.keep_imported_var.set(True)
        app._keep_imported_changed()
    assert imported.ENABLED is True
