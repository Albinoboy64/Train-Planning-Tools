"""Start the window: TrainPlanningTools.exe with no arguments (TrainPlanningTools.py), or python -m tpt_qt.

    python -m tpt_qt               the window
    python -m tpt_qt --selftest    opens the window with every tool, draws a small map scene on the GPU (or Qt's
                                   software renderer) and starts a helper process: exit code 0 when all worked
    python -m tpt_qt --version

The built exe runs the same selftest as 'TrainPlanningTools.exe selftest PRINT.pdf' (with its PDF checks first).

An error no part of the window handled is written to error.log (rstools.errorlog) and shown in a message box."""
from __future__ import annotations

import atexit
import os
import sys
import threading
import time
from typing import Dict, List, Optional, Sequence

# a windowed (no console) build has no stdout/stderr: print() would fail
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

from tpt_qt import APP_TITLE, __version__

ORG = "TrainPlanningTools"


def icon_path() -> str:
    """The app's icon (several sizes): beside the code when run from source, inside the exe's folder when built."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, "packaging", "TrainPlanningTools.ico")


# environment variables that would make Qt load plugins or QML from elsewhere: never followed by the built app
FOREIGN_CODE_PATHS = ("QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH", "QML2_IMPORT_PATH", "QML_IMPORT_PATH",
                      "QT_QPA_PLATFORMTHEME", "QT_QUICK_CONTROLS_STYLE_PATH")


def own_plugins_only() -> None:
    """In the built app, Qt loads its plug-ins only from the app's own folder (TrainPlanningTools-app/PySide6/plugins),
    whatever the PC's environment says; from source, Qt's own search is left as it is. Called before the
    QApplication is made."""
    if not getattr(sys, "frozen", False):
        return
    for name in FOREIGN_CODE_PATHS:
        os.environ.pop(name, None)
    base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    from PySide6.QtCore import QCoreApplication
    QCoreApplication.setLibraryPaths([os.path.join(base, "PySide6", "plugins")])


SWITCH_SECS = 0.001                 # how long a thread keeps Python's lock while another waits (Python's own is
#                                     5 ms): the window waits that long each time it runs Python while a helper thread
#                                     works (Live places trains a third of the time), so a frame took 50 to 250 ms


def finish_deletions() -> None:
    """The windows closed but not yet deleted (deleteLater) deleted now, each with what is in it. Run as the process
    ends, before PySide's own tidying: that deletes a map's drawing surface (QQuickView) first, and Qt then ends the
    process with an access violation as it takes down the window whose container still points at it (5.0.47)."""
    from PySide6.QtCore import QCoreApplication, QEvent
    if QCoreApplication.instance() is not None:
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def make_app(argv: Optional[Sequence[str]] = None, theme_name: str = "system", text_size: str = "normal"):
    """The one QApplication (made once; a test's own is reused), with the app's name, icon and look (the theme and
    text size given: main passes the saved ones, so the look is applied once, before the window is built)."""
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from tpt_qt import theme
    app = QApplication.instance()
    if app is None:
        own_plugins_only()
        app = QApplication([sys.argv[0], *(argv or [])])
        atexit.register(finish_deletions)       # (after PySide's own, registered as it loads: so run before it)
        sys.setswitchinterval(SWITCH_SECS)
    assert isinstance(app, QApplication)
    app.setApplicationName(APP_TITLE)
    app.setApplicationDisplayName(APP_TITLE)
    app.setOrganizationName(ORG)
    app.setApplicationVersion(__version__)
    if os.path.exists(icon_path()):
        app.setWindowIcon(QIcon(icon_path()))
    theme.apply(app, theme_name, text_size)
    return app


SAME_AGAIN = 120.0                  # seconds a fault already shown is not shown (or written to the log) again
_faults: Dict[str, float] = {}      # a fault's kind and place -> when it last happened


def _excepthook(kind, value, tb) -> None:
    """An error nothing handled: written to error.log (errorlog.describe does) and shown; the window carries on. One
    that goes on repeating (a timer, a drawing) is shown and logged once, until it has stopped for SAME_AGAIN."""
    from rstools import errorlog
    last = tb
    while last is not None and last.tb_next is not None:
        last = last.tb_next
    place = f"{kind.__name__} {last.tb_frame.f_code.co_filename}:{last.tb_lineno}" if last is not None else \
        kind.__name__
    now = time.monotonic()
    before = _faults.get(place)
    _faults[place] = now
    if before is not None and now - before < SAME_AGAIN:
        return
    message = errorlog.describe(value, "".join(errorlog._format(value)))
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox
        QMessageBox.critical(QApplication.activeWindow(), APP_TITLE, message)     # over the window in use
    except Exception:            # no window to show it in: the log has it
        print(message, file=sys.stderr)


def _thread_excepthook(args: "threading.ExceptHookArgs") -> None:
    """An error nothing caught on a helper thread: written to error.log (stderr is nowhere in the built app)."""
    if args.exc_value is None or isinstance(args.exc_value, SystemExit):
        return
    from rstools import errorlog
    where = args.thread.name if args.thread is not None else "a helper thread"
    errorlog.write(f"{where}: " + "".join(errorlog._format(args.exc_value)))


def render_check(timeout_ms: int = 10000) -> str:
    """'' when a small scene of map lines draws (on the GPU through Direct3D 11, or with Qt's software renderer),
    else what went wrong. The selftest's check that the built exe has Qt Quick and its graphics plug-ins."""
    from PySide6.QtCore import QElapsedTimer
    from PySide6.QtQuick import QQuickView

    from tpt_qt.trackmap.scene import LineLayer
    view = QQuickView()
    try:
        view.resize(160, 120)
        layer = LineLayer()
        layer.setParentItem(view.contentItem())
        layer.setSize(view.contentItem().size())
        layer.set_lines([(10.0, 10.0, 150.0, 110.0, 6.0, (200, 0, 0))])
        view.show()
        clock = QElapsedTimer()
        clock.start()
        from tpt_qt.trackmap.scene import grab_scene
        image = grab_scene(view, timeout_ms)
        if clock.elapsed() > timeout_ms or image.isNull():
            return "the map scene could not be drawn"
        centre = image.pixelColor(80, 60)
        if not (centre.red() > 150 and centre.green() < 90):
            return f"the map scene drew nothing (centre {centre.name()})"
        return ""
    finally:
        view.close()
        view.deleteLater()


def selftest(report=None) -> int:
    """Open the main window with every tool, draw a map scene and start a helper process: 0 when all worked, 1 when
    not, each finding passed to report (default: stderr). Any error is reported the same way: a windowed exe would
    otherwise wait on PyInstaller's error box for ever."""
    from PySide6.QtCore import qVersion
    say = report or (lambda line: print(line, file=sys.stderr))
    problems: List[str] = []
    try:
        from PySide6.QtWidgets import QApplication

        from tpt_qt.shell import MainWindow
        from cwn_compare.options import Options
        make_app()
        window = MainWindow(Options(), save_settings=False)       # (the selftest writes no settings: it is hidden at
        #                                                          the end, not closed, as closing saves each tab's)
        window.show()
        QApplication.processEvents()
        from tpt_qt.shell import TOOLS               # every tool built, as a click on each would (a tool's code left
        for key, _name, _ready in TOOLS:             # out of the exe fails here, not on a planner's PC: PKG-2)
            window.show_tool(key)
            QApplication.processEvents()
        from tpt_qt import theme
        if theme.base_style() != "windows11":
            problems.append(f"the windows11 style is missing (got {theme.base_style() or 'none'})")
        problem = render_check()
        if problem:
            problems.append(problem)
        window.hide()
        # a helper process, as reading track map PDFs starts one (rstools.isolate): the packaged exe starts it by
        # running itself again, which must run only the helper (__main__'s freeze_support); in 0.6 each helper opened
        # another window instead, and this run would then wait for ever (the build's smoke test times it out)
        from rstools import isolate
        if isolate.run(os.getpid, name="the self-test") == os.getpid():
            problems.append("no helper process was started (track map PDFs would be read in the window's process)")
    except Exception as exc:                 # the selftest reports whatever went wrong
        problems.append(f"{type(exc).__name__}: {exc}")
    for p in problems:
        say(f"Error: {p}")
    if not problems:
        say(f"Window OK: Qt {qVersion()}, every tool built, a track map scene drawn, a helper process started")
    return 1 if problems else 0


def main(argv: Sequence[str] = ()) -> int:
    args = list(argv)
    if "--version" in args:
        print(f"{APP_TITLE} {__version__}")
        return 0
    if "--selftest" in args:
        return selftest()
    from tpt_qt import settings_file
    from tpt_qt.shell import MainWindow
    # the settings first, so the app is styled once, in the saved theme and text size, before the window is built
    # (styling it again once the window was built took 160 ms of the start)
    opts = settings_file.load()
    app = make_app([a for a in args], opts.theme, opts.text_size)
    sys.excepthook = _excepthook
    threading.excepthook = _thread_excepthook
    from tpt_qt.trackmap.renderer import use_renderer
    use_renderer()
    window = MainWindow(opts)
    window.show()
    window.say_settings_problem()
    from PySide6.QtCore import QTimer

    from tpt_qt import update_window
    update_window.tidy_at_start(window)
    QTimer.singleShot(3000, window, lambda: update_window.startup_check(window))
    from tpt_qt import data_window
    QTimer.singleShot(5000, window, lambda: data_window.startup_check(window))
    code = int(app.exec())
    update_window.finish_update(window.pending_update)      # after the window has closed
    return code
