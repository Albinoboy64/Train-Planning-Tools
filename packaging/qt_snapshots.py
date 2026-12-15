"""Pictures of the window for checking a change to its look: every tool page and every dialog, in light, dark and
high contrast, at 100% and 150%, as PNG files.

    python packaging/qt_snapshots.py OUT [--label before] [--quick | --theme light|dark|contrast]

OUT must be outside the repository. Each theme and scale runs in a process of its own (Qt's scale is set before the
window opens), with its own settings folder, on a private desktop of its own (packaging/run_tests.run_hidden), so
nothing shows on the screen. --quick takes light at 100% only; --theme one theme at both scales. The track map's
drawing (Qt Quick) is captured apart from its page (a page picture shows the map area empty): <name>-map.png.
Compare two sets made with --label before and --label after."""
from __future__ import annotations

import os
import shutil
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
THEMES = ("light", "dark", "contrast")
SCALES = ("1", "1.5")


def shoot(out: str, label: str, theme_name: str, scale: str) -> None:
    """In this process: open the window in the theme and take every picture."""
    sys.path.insert(0, ROOT)
    from PySide6.QtWidgets import QApplication

    from cwn_compare.options import Options
    from tpt_qt import app as qt_app
    from tpt_qt import dialogs, settings_window, theme
    from tpt_qt.shell import TOOLS, MainWindow
    app = qt_app.make_app()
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

    def save(widget, name: str) -> None:
        settle()
        widget.grab().save(os.path.join(out, f"{tag}-{name}.png"))

    for key, _name, _ready in TOOLS:
        window.show_tool(key)
        settle(12)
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
    for page in settings_window.PAGES:
        win.show_page(page) if hasattr(win, "show_page") else None
        save(win, "settings-" + page.lower().replace(" ", "-"))
    win.close()
    from rstools import errorlog                    # (made-up entries, in this set's own settings folder)
    errorlog.write("Traceback (most recent call last):\n  File \"rstools\\livefeed\\download.py\", line 46, in "
                   "fetch\nOSError: Network Rail refused the download (401).")
    errorlog.write("Traceback (most recent call last):\n  File \"tpt_qt\\trackmap\\window.py\", line 1, in "
                   "_draw\nIndexError: list index out of range")
    for name, make in (("about", dialogs.about), ("shortcuts", dialogs.shortcuts), ("licences", dialogs.licences),
                       ("guide", dialogs.guide_window), ("error-log", dialogs.error_log)):
        dlg = make(window)
        if dlg is not None:
            save(dlg, name)
            dlg.close()
    window.hide()


def main(argv) -> int:
    if argv[:1] == ["--shoot"]:
        shoot(*argv[1:5])
        return 0
    args = [a for a in argv if not a.startswith("--")]
    if not args:
        raise SystemExit(__doc__)
    out = os.path.abspath(args[0])
    if os.path.commonpath([out, ROOT]) == ROOT:
        raise SystemExit("OUT must be outside the repository")
    os.makedirs(out, exist_ok=True)
    label = argv[argv.index("--label") + 1] if "--label" in argv else "now"
    combos = [("light", "1")] if "--quick" in argv else [(t, s) for t in THEMES for s in SCALES]
    if "--theme" in argv:                            # one theme, at both scales
        combos = [(t, s) for t in THEMES for s in SCALES if t == argv[argv.index("--theme") + 1]]
    sys.path.insert(0, os.path.join(ROOT, "packaging"))
    from run_tests import run_hidden
    failed = 0
    for theme_name, scale in combos:
        home = tempfile.mkdtemp(prefix="tpt_shots_")
        env = dict(os.environ, LOCALAPPDATA=home, APPDATA=home, QT_SCALE_FACTOR=scale,
                   QSG_RHI_BACKEND="d3d11", QSG_RHI_PREFER_SOFTWARE_RENDERER="1", QSG_RENDER_LOOP="basic")
        old = dict(os.environ)
        os.environ.update(env)
        try:
            code = run_hidden([sys.executable, os.path.abspath(__file__), "--shoot", out, label, theme_name, scale],
                              cwd=ROOT)
        finally:
            os.environ.clear()
            os.environ.update(old)
            shutil.rmtree(home, ignore_errors=True)
        failed += code != 0
        print(f"{theme_name} at {scale}x: {'done' if code == 0 else f'failed ({code})'}")
    print(f"pictures in {out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
