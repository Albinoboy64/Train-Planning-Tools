"""What the tool pages that run a job share (Stock Tools, Stats Pack, Timing Tools): starting a run, its progress,
Stop, and putting the page back when it ends. One copy, so a fix to one is a fix to all (4.37.21; each page had its
own copy, and only Stock Tools said why its greyed buttons were greyed)."""
from __future__ import annotations

import time
from typing import Any, Optional

from PySide6.QtCore import Qt

from rstools import formats, run_texts
from tpt_qt.widgets import set_enabled

RUN_GOING = "A run is in progress."
TASK_LOCKED = "A run is in progress. Stop it, or let it finish, to choose another task."


class RunPage:
    """Mixed into a tool page (before QWidget). The page has run_bar (run, stop, bar), task_box, status, log, q (its
    workers.SignalQueue) and window_ (the main window, with host for the taskbar)."""
    run_bar: Any
    task_box: Any
    status: Any
    log: Any
    q: Any
    window_: Any
    running: bool = False
    _started: float = 0.0

    def begin_run(self, status: str = "") -> None:
        """The page while a run goes: run and the task list greyed (saying why), Stop ready, the log and progress
        cleared, the taskbar button showing progress."""
        self.running = True
        set_enabled(self.run_bar.run, False, RUN_GOING)
        set_enabled(self.task_box, False, TASK_LOCKED)
        self.run_bar.stop.setEnabled(True)
        self.run_bar.bar.setValue(0)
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
        set_enabled(self.task_box, True)
        self.run_bar.stop.setEnabled(False)
        if how == "done":
            self.run_bar.bar.setValue(1000)
        for note in formats.take():     # what the run's files had that the app does not read
            self.log_line(note)
        self.window_.host.running(False)
        self.window_.host.clear(keep_failed=how == "failed")
        self.status.setText({"done": run_texts.took(time.monotonic() - self._started), "stopped": run_texts.STOPPED,
                             "failed": run_texts.FAILED}[how])
