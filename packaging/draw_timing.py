"""How long the window takes to draw, measured on this PC: for finding what makes changing tool and clicking round
feel slow (Tk draws each control itself, so the time depends on the PC, the display scaling and the controls).

    python packaging/draw_timing.py [--rounds 10]

The same measurement as Help > Measure drawing speed... in the app (cwn_compare/gui_timing.py), for a PC with
Python. Opens the app on your own desktop (drawing on a hidden desktop is not the same), with a settings folder of
its own so your settings are not touched, and for each tool measures:

* changing to it: the time until the change is made (show_page) and until Tk has drawn the page (its queue empty);
* drawing it again, by kind of control (each control asked to redraw, as Windows asks after a change of page);
* the same with the icons taken off the buttons and the tools list.

The window opens and changes tool by itself for about half a minute; leave the mouse and keyboard alone until it
closes. Then copy the table it prints. Nothing is saved."""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--rounds", type=int, default=10, help="times each measurement is made (the median is shown)")
    args = ap.parse_args(argv)
    os.environ["LOCALAPPDATA"] = os.environ["HOME"] = tempfile.mkdtemp(prefix="tpt-draw-")   # own settings
    sys.path.insert(0, ROOT)
    from cwn_compare import gui, gui_timing
    from rstools import theme
    theme.enable_dpi_awareness()
    gui.App._startup_update_check = lambda self: None          # type: ignore[method-assign]
    app = gui.App()
    try:
        app.lift()
        app.update()
        time.sleep(0.5)
        app.update()
        print(gui_timing.measure(app, rounds=args.rounds))
    finally:
        app._on_close(ask=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
