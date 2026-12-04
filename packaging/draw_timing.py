"""How long the window takes to draw, measured on this PC: for finding what makes changing tool and clicking round
feel slow (Tk draws each control itself, so the time depends on the PC, the display scaling and the controls).

    python packaging/draw_timing.py [--rounds 10]

Opens the app on your own desktop (drawing on a hidden desktop is not the same), with a settings folder of its own so
your settings are not touched, and for each tool measures:

* changing to it: the time until the change is made (show_page) and until Tk has drawn the page (its queue empty);
* drawing it again, by kind of control (each control asked to redraw, as Windows asks after a change of page);
* the same with the icons taken off the buttons and the tools list (icons with see-through edges are blended by Tk
  pixel by pixel on Windows, which can make them slow to draw).

The window opens and changes tool by itself for about half a minute; leave the mouse and keyboard alone until it
closes. Then copy the table it prints. Nothing is saved."""
from __future__ import annotations

import argparse
import os
import statistics
import sys
import tempfile
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _flush() -> None:
    """Wait for Windows to finish the drawing asked for (GDI batches drawing calls)."""
    if sys.platform.startswith("win"):
        import ctypes
        ctypes.windll.gdi32.GdiFlush()


def _widgets(top):
    out, stack = [], [top]
    while stack:
        w = stack.pop()
        stack.extend(w.winfo_children())
        out.append(w)
    return out


def _ms(times) -> str:
    return f"{statistics.median(times) * 1000:7.1f}"


def tool_changes(app, rounds: int) -> dict:
    """{tool: (show_page s, drawn s)}: each tool shown from Stock Tools (and Stock Tools from Stats Pack)."""
    names = [item.cget("text") for item in app.rail_items]
    out = {}
    for i, name in enumerate(names):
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
            t2 = time.perf_counter()
            made.append(t1 - t0)
            drawn.append(t2 - t1)
        out[name] = (made, drawn)
    return out


def redraw_by_kind(app, page, rounds: int) -> dict:
    """{kind of control: (count, seconds)}: every control of a kind on the page shown asked to redraw at once."""
    kinds: dict = {}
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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--rounds", type=int, default=10, help="times each measurement is made (the median is shown)")
    args = ap.parse_args(argv)
    os.environ["LOCALAPPDATA"] = os.environ["HOME"] = tempfile.mkdtemp(prefix="tpt-draw-")   # own settings
    sys.path.insert(0, ROOT)
    from cwn_compare import __version__, gui
    from rstools import theme
    theme.enable_dpi_awareness()
    gui.App._startup_update_check = lambda self: None          # type: ignore[method-assign]
    app = gui.App()
    try:
        for name in app._TAB_ORDER:
            app._make_tab(name)
        app.lift()
        app.update()
        time.sleep(0.5)
        app.update()
        print(f"Train Planning Tools {__version__}, Tk {app.tk.call('info', 'patchlevel')}, "
              f"{sys.platform}, window {app.winfo_width()} x {app.winfo_height()}, "
              f"scaling {app.winfo_fpixels('1i') / 96:.0%}, text size {getattr(app, 'ui_scale', 1.0):.2f}")
        pages = [app.notebook.nametowidget(t) for t in app.notebook.tabs()]
        results = []
        for label, strip in (("as is", False), ("no icons", True)):
            kept = []
            if strip:
                for w in _widgets(app):
                    try:
                        if "image" in w.keys() and str(w.cget("image")):
                            kept.append((w, w.cget("image")))
                            w.configure(image="")
                    except Exception:
                        pass
                app.update()
            changes = tool_changes(app, args.rounds)
            kinds = {}
            for i, page in enumerate(pages):
                app.show_page(i)
                app.update()
                kinds[i] = redraw_by_kind(app, page, args.rounds)
            for w, image in kept:
                w.configure(image=image)
            results.append((label, changes, kinds))
        names = [item.cget("text") for item in app.rail_items]
        for label, changes, kinds in results:
            print(f"\n== {label} (median of {args.rounds}, milliseconds)")
            print(f"{'Change to':16s} {'show_page':>9s} {'drawn':>9s}   redraw of the page by kind of control")
            for i, name in enumerate(names):
                made, drawn = changes[name]
                parts = sorted(kinds[i].items(), key=lambda kv: -statistics.median(kv[1][1]))
                total = sum(statistics.median(t) for _n, t in kinds[i].values()) * 1000
                text = ", ".join(f"{k} {n}x {statistics.median(t) * 1000:.1f}" for k, (n, t) in parts[:6])
                print(f"{name:16s} {_ms(made):>9s} {_ms(drawn):>9s}   all {total:.1f}: {text}")
    finally:
        app._on_close(ask=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
