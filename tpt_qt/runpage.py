"""What the tool pages that run a job share (Stock Tools, Stats Pack, Timing Tools, Timetables and, since stage 13
of the plan to 5.0, Side by side): starting a run, its progress, Stop, and putting the page back when it ends. One
copy, so a fix to one is a fix to all (4.37.21; each page had its own copy, and only Stock Tools said why its greyed
buttons were greyed). The track map's jobs are started from its menus and use widgets.JobControls, as the dialogs'
jobs do."""
from __future__ import annotations

import time
from typing import Any, Optional, cast

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QScrollArea, QWidget

from rstools import formats, run_texts
from tpt_qt.widgets import FileBox, set_enabled

RUN_GOING = "A run is in progress."
TASK_LOCKED = "A run is in progress. Stop it, or let it finish, to choose another task."


class RunPage:
    """Mixed into a tool page (before QWidget). The page has run_bar (run, stop, bar), task_box, status, log, q (its
    workers.SignalQueue) and window_ (the main window, with host for the taskbar). A page with no log (Side by side,
    whose list is its result) leaves it None; one whose runs are short and refresh by themselves keeps its task
    list free (LOCKS_TASK False)."""
    run_bar: Any
    task_box: Any
    status: Any
    log: Any = None
    q: Any
    LOCKS_TASK = True
    window_: Any
    running: bool = False
    _started: float = 0.0

    def file_keys(self, output: Optional[FileBox] = None) -> None:
        """Alt+F goes to the first file box the task shows and Alt+O to the output folder (UI-27; the page's own
        keys, in menus.PAGE_SHORTCUTS: the track map uses Alt+F for its own box)."""
        page = cast(QWidget, self)

        def first() -> None:
            shown = [b for b in page.findChildren(FileBox) if b is not output and b.isVisibleTo(page) and b.isEnabled()]
            if shown:                                          # (the highest on the page, then the furthest left)
                at = {b: b.mapTo(page, QPoint(0, 0)) for b in shown}
                self._go_to(min(shown, key=lambda b: (at[b].y(), at[b].x())))
        keys = [("Alt+F", first)]
        if output is not None:
            keys.append(("Alt+O", lambda: self._go_to(output)))
        for key, fn in keys:
            QShortcut(QKeySequence(key), page).activated.connect(fn)

    @staticmethod
    def _go_to(box: FileBox) -> None:
        """The keyboard focus in the box, its text selected as Tab does, scrolled into view."""
        box.edit.setFocus(Qt.FocusReason.ShortcutFocusReason)
        box.edit.selectAll()
        above = box.parentWidget()
        while above is not None:
            if isinstance(above, QScrollArea):
                above.ensureWidgetVisible(box)
            above = above.parentWidget()

    def begin_run(self, status: str = "") -> None:
        """The page while a run goes: run and the task list greyed (saying why), Stop ready, the log and progress
        cleared, the taskbar button showing progress."""
        self.running = True
        set_enabled(self.run_bar.run, False, RUN_GOING)
        if self.LOCKS_TASK:
            set_enabled(self.task_box, False, TASK_LOCKED)
        self.run_bar.stop.setEnabled(True)
        self.run_bar.bar.setValue(0)
        if self.log is not None:
            self.log.clear()
        formats.take()                  # (notes left by a run of another page or a file read for a box)
        self.q.reset()
        self._started = time.monotonic()
        self.status.setText(status or "Working...")
        self.window_.host.running(True)
        self.window_.host.progress(0.0)

    def _progress(self, fraction, message: str = "") -> None:
        f = min(max(float(fraction or 0.0), 0.0), 1.0)
        self.run_bar.bar.setValue(round(f * 1000))
        self.window_.host.progress(f)
        if message:
            self.status.setText(message)

    def log_line(self, msg: str, tag: Optional[str] = None) -> None:
        self.log.add(msg, tag)

    def stop_run(self) -> None:
        if self.running and not self.q.stopping:
            self.q.stop()
            self.run_bar.stop.setEnabled(False)
            self.status.setText("Stopping...")

    def _finish(self, how: str = "done") -> None:
        """The page after a run: 'done', 'stopped' or 'failed', said in the status line (with the time it took)."""
        self.running = False
        self.window_.setCursor(Qt.CursorShape.ArrowCursor)
        set_enabled(self.run_bar.run, True)
        if self.LOCKS_TASK:
            set_enabled(self.task_box, True)
        self.run_bar.stop.setEnabled(False)
        if how == "done":
            self.run_bar.bar.setValue(1000)
        for note in formats.take():     # what the run's files had that the app does not read
            if self.log is not None:
                self.log_line(note)
        self.window_.host.running(False)
        self.window_.host.clear(keep_failed=how == "failed")
        self.status.setText({"done": run_texts.took(time.monotonic() - self._started), "stopped": run_texts.STOPPED,
                             "failed": run_texts.FAILED}[how])
