"""How long the window takes to draw on this PC (Help > Measure drawing speed..., and packaging/draw_timing.py for
developers): for finding what makes changing tool and clicking round feel slow. Tk draws each control itself, so the
time depends on the PC, its display scaling and the controls.

For each tool: changing to it (the time until the change is made, and until Tk has drawn the page), and drawing it
again by kind of control (each control asked to redraw, as Windows asks after a change of page). Then the same with
the icons taken off the buttons and the tools list. The tool shown and the icons are put back afterwards."""
from __future__ import annotations

import statistics
import sys
import time
from typing import Callable, Dict, List, Optional, Tuple

ROUNDS = 10                         # each measurement is made this many times; the median is shown


def _flush() -> None:
    """Wait for Windows to finish the drawing asked for (GDI batches drawing calls)."""
    if sys.platform.startswith("win"):
        import ctypes
        ctypes.windll.gdi32.GdiFlush()


def _widgets(top) -> list:
    out, stack = [], [top]
    while stack:
        w = stack.pop()
        stack.extend(w.winfo_children())
        out.append(w)
    return out


def _tool_changes(app, rounds: int) -> List[Tuple[List[float], List[float]]]:
    """For each tool: (seconds until the change is made, seconds until the page is drawn), changing to it from
    Stock Tools (and to Stock Tools from Stats Pack)."""
    out = []
    for i in range(len(app.rail_items)):
        made, drawn = [], []
        for _ in range(rounds):
            app.show_page(1 if i == 0 else 0)
            app.update()
            _flush()
            t0 = time.perf_counter()
            app.show_page(i)
            t1 = time.perf_counter()
            app.update()
            _flush()
            made.append(t1 - t0)
            drawn.append(time.perf_counter() - t1)
        out.append((made, drawn))
    return out


def _redraw_by_kind(app, page, rounds: int) -> Dict[str, Tuple[int, List[float]]]:
    """{kind of control: (how many, seconds)}: every control of a kind on the page shown asked to redraw at once."""
    kinds: Dict[str, list] = {}
    for w in _widgets(page):
        if w.winfo_ismapped():
            kinds.setdefault(w.winfo_class(), []).append(w)
    out = {}
    for kind, ws in kinds.items():
        times = []
        for _ in range(rounds):
            for w in ws:
                w.event_generate("<Expose>")
            t0 = time.perf_counter()
            app.update_idletasks()
            _flush()
            times.append(time.perf_counter() - t0)
        out[kind] = (len(ws), times)
    return out


def _icons_off(app) -> list:
    kept = []
    for w in _widgets(app):
        try:
            if "image" in w.keys() and str(w.cget("image")):
                kept.append((w, w.cget("image")))
                w.configure(image="")
        except Exception:                       # a widget without the option, or one closed meanwhile
            pass
    return kept


def measure(app, rounds: int = ROUNDS, step: Optional[Callable[[float], None]] = None) -> str:
    """The measurements as a text table. `step(fraction)` is told how far it has got."""
    from cwn_compare import __version__
    shown = app.notebook.index("current")
    for name in app._TAB_ORDER:                 # every tool built, as it is once the window has opened
        app._make_tab(name)
    app.update()
    pages = [app.notebook.nametowidget(t) for t in app.notebook.tabs()]
    names = [str(item.cget("text")) for item in app.rail_items]
    lines = [f"Train Planning Tools {__version__}, Tk {app.tk.call('info', 'patchlevel')}, {sys.platform}, "
             f"window {app.winfo_width()} x {app.winfo_height()}, scaling {app.winfo_fpixels('1i') / 96:.0%}, "
             f"text size {getattr(app, 'ui_scale', 1.0):.2f}"]
    try:
        for n, (label, strip) in enumerate((("as is", False), ("no icons", True))):
            kept = _icons_off(app) if strip else []
            try:
                app.update()
                changes = _tool_changes(app, rounds)
                kinds = []
                for i, page in enumerate(pages):
                    app.show_page(i)
                    app.update()
                    kinds.append(_redraw_by_kind(app, page, rounds))
                    if step:
                        step((n + (i + 1) / len(pages)) / 2)
            finally:
                for w, image in kept:
                    try:
                        w.configure(image=image)
                    except Exception:
                        pass
            lines += ["", f"== {label} (median of {rounds}, milliseconds)",
                      f"{'Change to':16s} {'show_page':>9s} {'drawn':>9s}   redraw of the page by kind of control"]
            for i, name in enumerate(names):
                made, drawn = changes[i]
                parts = sorted(kinds[i].items(), key=lambda kv: -statistics.median(kv[1][1]))
                total = sum(statistics.median(t) for _n, t in kinds[i].values()) * 1000
                text = ", ".join(f"{k} {c}x {statistics.median(t) * 1000:.1f}" for k, (c, t) in parts[:6])
                lines.append(f"{name:16s} {statistics.median(made) * 1000:9.1f} {statistics.median(drawn) * 1000:9.1f}"
                             f"   all {total:.1f}: {text}")
    finally:
        app.show_page(shown)
        app.update()
    return "\n".join(lines)
