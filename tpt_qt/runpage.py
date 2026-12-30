"""What the tool pages that run a job share (Stock Tools, Stats Pack, Timing Tools, Timetables and, since stage 13
of the plan to 5.0, Side by side): starting a run, its progress, Stop, and putting the page back when it ends. One
copy, so a fix to one is a fix to all (4.37.21; each page had its own copy, and only Stock Tools said why its greyed
buttons were greyed). The track map's jobs are started from its menus and use widgets.JobControls, as the dialogs'
jobs do."""
from __future__ import annotations

import time
from typing import Any, Callable, Iterable, List, Optional, Sequence, Tuple, cast

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QScrollArea, QWidget

from rstools import formats, run_texts
from rstools.naming import name_change
from tpt_qt.widgets import FileBox, set_enabled

RUN_GOING = "A run is in progress."
DROP_NOTE_MS = 10000                           # a drop's note leaves the status bar after 10 s
TASK_LOCKED = "A run is in progress. Stop it, or let it finish, to choose another task."
LOOKING = "Looking for the files on the network drive..."


class RunPage:
    """Mixed into a tool page (before QWidget). The page has run_bar (run, stop, bar), task_box, status, log, q (its
    workers.SignalQueue) and window_ (the main window, with host for the taskbar). A page with no log (Side by side,
    whose list is its result) leaves it None; one whose runs are short and refresh by themselves keeps its task
    list free (LOCKS_TASK False)."""
    run_bar: Any
    action_bar: Any
    task_box: Any
    status: Any
    log: Any = None
    q: Any
    LOCKS_TASK = True
    LOCKED_WHY = TASK_LOCKED
    window_: Any
    timetable_line: Any
    running: bool = False
    _started: float = 0.0
    _took: float = 0.0
    _looking: Optional[object] = None         # (the look on a network drive before a run, look_first)
    _look_q: Any = None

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

    def drop_note(self, text: str) -> None:
        """What became of files dropped on the page, in the window's status bar for a while."""
        self.window_.statusBar().showMessage(text, DROP_NOTE_MS)

    def drops_wait(self) -> bool:
        """Files dropped while a run goes are not taken, and the status bar says so (True)."""
        if self.running:
            self.drop_note("Files can be dropped once the run has finished.")
        return self.running

    def offer_samples(self) -> None:
        """The Timetable line's *Try it with sample files* greyed, saying why, on a task with none."""
        from rstools.samplefill import why_none
        why = why_none(self.timetable_line.tool, self.timetable_line.mode())
        set_enabled(self.timetable_line.samples, not why, why)

    def begin_run(self, status: str = "") -> None:
        """The page while a run goes: run and the task list greyed (saying why), Stop ready, the log and progress
        cleared, the taskbar button showing progress."""
        self.running = True
        set_enabled(self.run_bar.run, False, RUN_GOING)
        self._lock(True)
        self.run_bar.stop.setEnabled(True)
        self.run_bar.bar.setValue(0)
        if self.log is not None:
            self.log.clear()
        formats.take()                  # (notes left by a run of another page or a file read for a box)
        card = getattr(self, "out_card", None)
        changed = name_change(card.name.text()) if card is not None and card.name.isEnabled() else ""
        if changed:
            formats.say(f"Note: the output name used is {changed}")
        self.q.reset()
        self._started = time.monotonic()
        self.status.setText(status or "Working...")
        self.window_.host.running(True)
        self.window_.host.progress(0.0)

    def _lock(self, on: bool) -> None:
        """What cannot be changed while a run goes: the task list, on the pages that lock it."""
        if self.LOCKS_TASK:
            set_enabled(self.task_box, not on, self.LOCKED_WHY if on else "")

    # ------------------------------------------------------------------------------------ the checks before a run
    def look_first(self, texts: Iterable[str], check: Callable[[], Any], go: Callable[[Any], None]) -> None:
        """The checks before a run, then the run: `go` gets what `check` found. `texts`: the file boxes' texts. When
        one names a file on a network drive the checks go on a helper thread, as a server that does not answer held
        the window for seconds for each file: the page is as in a run meanwhile (a second press does nothing, Stop
        and closing the window end it). `check` works on what it was given and touches no widget; it and `go` are
        called at once, here, when every file is on this PC."""
        from tpt_qt import widgets, workers
        if not any(widgets.remote(p) for text in texts for p in str(text or "").split(";")):
            go(check())
            return
        if self._look_q is None:
            self._look_q = workers.SignalQueue()
            workers.Dispatcher(self._look_q, {"looked": self._looked}, cast(QWidget, self))
        mine, before, q = object(), self.status.text(), self._look_q
        self.begin_run(LOOKING)
        self._looking = mine

        def work() -> None:
            from rstools import errorlog
            try:
                q.put(("looked", mine, before, go, check(), ""))
            except Exception as exc:               # said on the page (and in the error log)
                q.put(("looked", mine, before, go, None, errorlog.describe(exc)))
        workers.start(work)

    def _looked(self, mine: object, before: str, go: Callable[[Any], None], found: Any, error: str) -> None:
        """The helper's checks are done: on with the run, unless Stop was pressed meanwhile."""
        if mine is not self._looking:
            return
        self._looking = None
        self.running = False
        set_enabled(self.run_bar.run, True)
        self._lock(False)
        self.run_bar.stop.setEnabled(False)
        self.window_.host.running(False)
        self.window_.host.clear()
        self.status.setText(before)
        if error:
            self.refused(error)
        else:
            go(found)

    def _progress(self, fraction, message: str = "") -> None:
        f = min(max(float(fraction or 0.0), 0.0), 1.0)
        self.run_bar.bar.setValue(round(f * 1000))
        self.window_.host.progress(f)
        if message:
            self.status.setText(message)

    def log_line(self, msg: str, tag: Optional[str] = None) -> None:
        self.log.add(msg, tag)

    def stop_run(self) -> None:
        if self._looking is not None:              # (nothing has started: ended here, whatever the drive does)
            self._looking = None
            self._stopped()                        # type: ignore[attr-defined]
            return
        if self.running and not self.q.stopping:
            self.q.stop()
            self.run_bar.stop.setEnabled(False)
            self.status.setText("Stopping...")

    def take_files(self, paths: Sequence[str], target=None) -> None:
        """Files dropped on a box (`target`: its key) or anywhere on the page, a folder giving the files in it: the
        page puts them where its own rules say (`_take_found`). Stock Tools and Side by side have their own."""
        if self.drops_wait():
            return
        import os
        from rstools.dropping import expand_folders
        from tpt_qt import workers
        from tpt_qt.widgets import remote
        key = target if isinstance(target, str) else None
        if any(remote(p) for p in paths):
            # from a network drive: a folder is listed (and each file looked at) on a helper thread, as a server
            # that is slow to answer would hold the window up
            q, dropped = self.q, list(paths)
            workers.start(lambda: q.put(("listed", [os.path.normpath(p) for p in expand_folders(dropped)], key)))
            return
        found = [os.path.normpath(p) for p in expand_folders(list(paths))]
        self._take_found(found, key)           # type: ignore[attr-defined]

    # ------------------------------------------------------------------------------------------- the last run's traces
    def forget_run(self, status: str = run_texts.READY) -> None:
        """Nothing of the last run left on the page: its result, its log (and Details closed), its status and the
        files Open would open. For another task or another set, and for a run that was refused (`status` then says
        so): what is on the page is never another run's."""
        bar = getattr(self, "action_bar", None)
        if self.running or bar is None:               # (a run going, or the page still being built)
            return
        bar.result.hide()
        bar.show_details(False)
        if self.log is not None:
            self.log.clear()
        if bar.open_button is not None:
            bar.open_button.clear_files()
        self.status.setText(status)

    def tell(self, title: str, summary: str, look: Sequence[str] = (), *, details: str = "", failed: bool = False,
             check: bool = False, actions: Sequence[Tuple[str, Any]] = ()) -> str:
        """How a run that ended is said, the same on every page (the rule is rstools.run_texts.result_state's): the
        result bar, the status line and the notification. `look`: what needs looking at, the most important first
        (nothing measured, warnings, things found to check); the first few go before the summary, and the page's log
        holds them all. `check`: the summary itself is of things to check (rules broken, clashes), so it comes
        first. The state shown."""
        look = run_texts.look_lines([*getattr(self, "_cut", ()), *look])        # (a file that looks cut off first)
        state = run_texts.result_state(["check"] if check else look, failed)
        self.status.setText(run_texts.took(self._took, state))
        words = [summary, *look] if check else [*look, summary]
        self.notify_end(title, " ".join([*look[:0 if check else 1], summary]), state != "error")
        self.action_bar.result.say(title, run_texts.result_words([*words, details]), state=state, actions=actions)
        return state

    def notify_end(self, title: str, message: str, ok: bool = True) -> None:
        """The run's end notified (shell.notify_done). The line at the window's foot says it only when another
        page is shown: on this one the result bar has just said it."""
        self.window_.notify_done(title, message, ok)
        if isinstance(self, QWidget) and self.isVisible():
            self.window_.show_status("")

    def stopped_run(self, saved: Sequence[str] = ()) -> None:
        """A run ended by Stop: what it had saved by then is said and Open opens it; else that nothing was saved."""
        self._finish("stopped")
        self.status.setText(run_texts.stopped(saved))
        if self.action_bar.open_button is not None and saved:
            self.action_bar.open_button.set_files(list(saved))
        for path in saved:
            self.log_line("Saved before the stop: " + path, "warn")
        if not saved:
            self.log_line("Stopped: nothing was saved.", "warn")

    def refused(self, text: str, box: str = "") -> None:
        """A run that did not start: nothing of the run before is left on the page, and `text` says why (`box`: the
        box it is about, for a page that puts the cursor there)."""
        self.forget_run(run_texts.NOT_RUN)
        self.say_problem(text, box)

    def say_problem(self, text: str, box: str = "") -> None:
        """What stops a run, or files that cannot be used, said in the result bar and not in a box to close."""
        first, rest = run_texts.problem_parts(text)
        self.action_bar.result.say(first, rest, state="warn")

    def start_run(self, job: Callable[[], None]) -> None:
        """The run's work on a helper thread that answers Stop from its start: one pressed before its first message
        left the page at Stopping... until the job next had something to say (STOP-8)."""
        from rstools import cancel
        from tpt_qt import workers
        q = self.q

        def work() -> None:
            from rstools import quietgc
            cancel.reports_to(q)
            cancel.check()
            with quietgc.fewer():                  # (as a run from the command line: rstools.quietgc)
                job()
        workers.start(work)

    def _finish(self, how: str = "done") -> None:
        """The page after a run: 'done', 'stopped' or 'failed', said in the status line (with the time it took)."""
        self.running = False
        self.window_.setCursor(Qt.CursorShape.ArrowCursor)
        set_enabled(self.run_bar.run, True)
        self._lock(False)
        self.run_bar.stop.setEnabled(False)
        if how == "done":
            self.run_bar.bar.setValue(1000)
        self._cut: List[str] = []
        notes = formats.take()          # what the run's files had that the app does not read (said of a file that was
        if self.log is not None and how == "done":        # read to its end: not after a failure or a stop)
            for note in notes:
                self.log_line(note)
            self._cut = [n.removeprefix("Warning: ") for n in notes if n.startswith("Warning:")]
        self.window_.host.running(False)
        self.window_.host.clear(keep_failed=how == "failed")
        self._took = time.monotonic() - self._started
        self.status.setText({"done": run_texts.took(self._took), "stopped": run_texts.STOPPED,
                             "failed": run_texts.FAILED}[how])
