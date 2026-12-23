"""Pictures of the window for checking a change to its look: every tool page and every dialog, in light, dark and
high contrast, at 100% and 150%, as PNG files.

    python packaging/qt_snapshots.py OUT [--label before] [--quick | --theme light|dark|contrast]
    python packaging/qt_snapshots.py compare A B [--threshold 0.0001]

OUT must be outside the repository. Each theme and scale runs in a process of its own (Qt's scale is set before the
window opens), with its own settings folder, on a private desktop of its own (packaging/run_tests.run_hidden), so
nothing shows on the screen. --quick takes light at 100% only; --theme one theme at both scales. The track map's
drawing (Qt Quick) is captured apart from its page (a page picture shows the map area empty): <name>-map.png.
Every tool page is also taken in the smallest window it allows (small-<tool>), and there with Extra large text
(small-xlarge-<tool>).
compare lists the pictures of two sets that differ and the share of their pixels changed, whatever each set's label:
the made-up error log entries have a fixed time, and no box has the keyboard's ring or a blinking caret, so two sets
of the same code differ only where something changed."""
from __future__ import annotations

import os
import re
import sys
import time
from typing import Dict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
THEMES = ("light", "dark", "contrast")
SCALES = ("1", "1.5")
THRESHOLD = 0.0001                         # compare: a share of the pixels changed above this differs
STILL_SECS = 0.4                           # each picture waits this long, for Qt's animations to end
PAGE_SECS = 1.2                            # a tool page looks at its boxes half a second after it is shown
_LABEL = re.compile(r"^.*?-(?=(?:light|dark|contrast)-\d)")
_WRITTEN = re.compile(r"(?m)^===== \d\d/\d\d/\d{4} \d\d:\d\d:\d\d")


def shoot(out: str, label: str, theme_name: str, scale: str) -> None:
    """In this process: open the window in the theme and take every picture."""
    sys.path.insert(0, ROOT)
    from PySide6.QtWidgets import QApplication

    from cwn_compare.options import Options
    from tpt_qt import app as qt_app
    from tpt_qt import dialogs, settings_window, theme, workers
    from tpt_qt.shell import TOOLS, MainWindow
    app = qt_app.make_app()
    app.setCursorFlashTime(0)                       # (a caret drawn or not by the clock)
    opts = Options()
    opts.theme = theme_name
    theme.apply(app, theme_name, opts.text_size)
    window = MainWindow(opts, save_settings=False)
    window.resize(1280, 820)
    window.show()
    tag = f"{label}-{theme_name}-{scale.replace('.', '_')}x"

    def settle(n: int = 6) -> None:
        for _ in range(n):
            QApplication.processEvents()

    def still(secs: float = STILL_SECS) -> None:
        """Until Qt's own animations are over (a chosen radio button's dot grows for about a fifth of a second)."""
        end = time.monotonic() + secs
        while time.monotonic() < end:
            QApplication.processEvents()
            time.sleep(0.005)

    def save(widget, name: str) -> None:
        settle()
        held = widget.window().focusWidget()        # (its ring shows only while Windows calls the window active)
        if held is not None:
            held.clearFocus()
        still()
        widget.grab().save(os.path.join(out, f"{tag}-{name}.png"))

    for key, _name, _ready in TOOLS:
        window.show_tool(key)
        still(PAGE_SECS)
        workers.wait()                              # (what its helper threads found is shown before the picture)
        save(window, f"tool-{key}")
        if key == "trackmap":
            page = window.page(key)
            view = getattr(page, "quick", None)
            if view is not None:
                image = view.grabWindow()
                if not image.isNull():
                    image.save(os.path.join(out, f"{tag}-tool-{key}-map.png"))
    window.show_tool("stock")
    win = settings_window.open_settings(window, "General")
    for page_name in settings_window.PAGES:
        win.show_page(page_name) if hasattr(win, "show_page") else None
        save(win, "settings-" + page_name.lower().replace(" ", "-"))
    win.close()
    from rstools import errorlog                    # (made-up entries, in this set's own settings folder)
    errorlog.write("Traceback (most recent call last):\n  File \"rstools\\livefeed\\download.py\", line 46, in "
                   "fetch\nOSError: Network Rail refused the download (401).")
    errorlog.write("Traceback (most recent call last):\n  File \"tpt_qt\\trackmap\\window.py\", line 1, in "
                   "_draw\nIndexError: list index out of range")
    with open(errorlog.log_path(), encoding="utf-8") as fh:
        entries = fh.read()
    with open(errorlog.log_path(), "w", encoding="utf-8") as fh:        # (the time of day is not part of the look)
        fh.write(_WRITTEN.sub("===== 23/12/2026 09:00:00", entries))
    for name, make in (("about", dialogs.about), ("shortcuts", dialogs.shortcuts), ("licences", dialogs.licences),
                       ("guide", dialogs.guide_window), ("error-log", dialogs.error_log)):
        dlg = make(window)
        if dlg is not None:
            save(dlg, name)
            dlg.close()
    # last, so the pictures above stay as they were: each page in the smallest window it allows, then with the
    # largest text (the window keeps its settings to itself: save_settings=False)
    for size, name in (("normal", "small"), ("xlarge", "small-xlarge")):
        if size != "normal":
            window.set_text_size(size)
        for key, _name, _ready in TOOLS:
            window.show_tool(key)
            settle()
            window.resize(1, 1)                         # (Qt stops at the least the page shown allows)
            still(PAGE_SECS)
            workers.wait()
            window.resize(1, 1)                         # (rows laid out again for the width can allow less)
            save(window, f"{name}-{key}")
    window.hide()


def pictures_in(folder: str) -> Dict[str, str]:
    """A set's pictures by name, less its label (before-light-1x-about: light-1x-about) -> file path."""
    return {_LABEL.sub("", n[:-4]): os.path.join(folder, n) for n in sorted(os.listdir(folder))
            if n.lower().endswith(".png")}


def main(argv) -> int:
    if argv[:1] == ["--shoot"]:
        shoot(*argv[1:5])
        return 0
    if argv[:1] == ["compare"]:
        import map_pictures
        rest = list(argv[1:])
        threshold = THRESHOLD
        if "--threshold" in rest[:-1]:
            i = rest.index("--threshold")
            threshold = float(rest[i + 1])
            del rest[i:i + 2]
        if len(rest) != 2:
            raise SystemExit(__doc__)
        return map_pictures.show_compare(rest[0], rest[1], threshold, pictures_in=pictures_in)
    args = [a for a in argv if not a.startswith("--")]
    if not args:
        raise SystemExit(__doc__)
    out = os.path.abspath(args[0])
    sys.path.insert(0, os.path.join(ROOT, "packaging"))
    from checkstore import inside_repo
    from run_tests import run_hidden
    if inside_repo(out):                            # (letter case ignored; another drive is outside)
        raise SystemExit("OUT must be outside the repository")
    os.makedirs(out, exist_ok=True)
    label = argv[argv.index("--label") + 1] if "--label" in argv else "now"
    combos = [("light", "1")] if "--quick" in argv else [(t, s) for t in THEMES for s in SCALES]
    if "--theme" in argv:                            # one theme, at both scales
        combos = [(t, s) for t in THEMES for s in SCALES if t == argv[argv.index("--theme") + 1]]
    failed = 0
    for theme_name, scale in combos:
        env = dict(QT_SCALE_FACTOR=scale, QSG_RHI_BACKEND="d3d11", QSG_RHI_PREFER_SOFTWARE_RENDERER="1",
                   QSG_RENDER_LOOP="basic")
        code = run_hidden([sys.executable, os.path.abspath(__file__), "--shoot", out, label, theme_name, scale],
                          cwd=ROOT, env=env, home="tpt_shots_")
        failed += code != 0
        print(f"{theme_name} at {scale}x: {'done' if code == 0 else f'failed ({code})'}")
    print(f"pictures in {out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
