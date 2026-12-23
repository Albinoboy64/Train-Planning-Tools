"""Daily backups in the window (rstools/backup.py): the shell's watcher makes the day's backup on a helper thread
once a folder is chosen (looked at a minute after start-up, then every quarter of an hour), and Settings > General >
Restore from a backup... brings back the chosen parts, and Undo the last restore... puts back what was there. A
backup that fails is written to the error log and said across the top of the window once a day, and shown in Settings
and on the track map's status line while Live trains is on."""
from __future__ import annotations

import os
import time
from typing import Any, List, Optional

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QCheckBox, QDialog, QLabel, QMessageBox, QPushButton, QWidget

from tpt_qt import APP_TITLE, workers

EVERY = 15 * 60 * 1000              # ms between looks
FIRST = 60 * 1000                   # ms after start-up (the window is ready by then)


class BackupWatch(QObject):
    done = Signal(str)                  # a backup ended ('' when it was made, else what stopped it)

    def __init__(self, shell: Any) -> None:
        super().__init__(shell)
        self.shell = shell
        self.timer = QTimer(self)
        self.timer.setInterval(EVERY)
        self.timer.timeout.connect(self.check)
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {"done": self._done}, self)
        self.busy = False
        self.failed_on = ""
        self.problem = ""                 # what stopped the last backup tried ('' when it was made)
        self._asked = False               # the one under way was asked for in Settings, which says how it went

    def start(self) -> None:
        if (self.shell.opts.backup_folder or "").strip():
            self.timer.start()
            QTimer.singleShot(FIRST, self.check)
        else:
            self.timer.stop()

    def stop(self) -> None:
        self.timer.stop()

    def check(self, now: bool = False) -> None:
        """Today's backup when it is due; `now` (Back up now): made whether or not there is one of today."""
        from rstools import backup
        folder = (self.shell.opts.backup_folder or "").strip()
        if not folder or not (now or backup.due(folder)):
            return
        self._asked = self._asked or now
        if self.busy:
            return
        self.busy = True

        def work() -> None:
            try:
                self.q.put(("done", backup.make(folder), ""))
            except backup.BackupError as exc:
                self.q.put(("done", "", str(exc)))
            except Exception as exc:                  # else no backup again this session (busy kept)
                from rstools import errorlog
                errorlog.note_once("Today's backup", exc)
                self.q.put(("done", "", "An unexpected problem stopped it. The details are in the error log."))
        workers.start(work, "tpt-backup")

    def _done(self, path: str, problem: str) -> None:
        self.busy = False
        asked, self._asked = self._asked, False
        self.problem = problem
        self.done.emit(problem)
        if not problem:
            return
        today = time.strftime("%Y-%m-%d")
        if self.failed_on != today:                       # (once a day in the log: it is tried every 15 minutes)
            self.failed_on = today
            from rstools import errorlog
            errorlog.write(f"Warning: Today's backup was not made. {problem}")
            if not asked:
                self.shell.banner.say(f"Today's backup was not made. {problem}", "Open Settings...",
                                      lambda: self.shell.open_settings("General"))
        self._show_on_live(f"Today's backup was not made: {problem}")

    def _show_on_live(self, text: str) -> None:
        import sys
        maps = sys.modules.get("tpt_qt.trackmap.window")
        if maps is None:
            return
        from tpt_qt.widgets import alive
        for win in list(maps._OPEN):
            page = getattr(win, "page", None)
            feed = getattr(page, "feed", None)
            if alive(win) and page is not None and feed is not None and getattr(feed, "on", False):
                page.status.setText(text, warn=True)


class RestoreDialog(QDialog):
    """Which parts of a backup to bring back."""

    def __init__(self, got, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        from rstools.naming import plural
        self.setWindowTitle(f"{APP_TITLE} - Restore from a backup")
        self.setMinimumWidth(480)
        from tpt_qt.widgets import dialog_buttons, dialog_layout
        lay = dialog_layout(self)                   # (the look's margins: it had none)
        from rstools import backup
        what = backup.shown_day(got.day) if got.day else os.path.basename(got.path)
        lay.addWidget(QLabel(f"The backup of {what} holds:"))
        self.ticks: List[QCheckBox] = []
        for part, names in got.parts.items():
            tick = QCheckBox(f"{part} ({plural(len(names), 'file')})")
            tick.setChecked(True)
            tick.setProperty("part", part)
            self.ticks.append(tick)
            lay.addWidget(tick)
        note = QLabel("What each part replaces is kept: Undo the last restore... in Settings > General puts it back. "
                      "Passwords and keys on this PC stay as they are. Close the app and open it again afterwards to "
                      "use what was restored.")
        note.setWordWrap(True)
        note.setProperty("role", "note")
        lay.addWidget(note)
        buttons = dialog_buttons(self, ok="Restore")
        self.ok: QPushButton = buttons.main                                             # type: ignore[attr-defined]
        for tick in self.ticks:                                # (nothing ticked: nothing to restore)
            tick.toggled.connect(lambda _on: self.ok.setEnabled(bool(self.chosen())))
        lay.addWidget(buttons)

    def chosen(self) -> List[str]:
        return [str(t.property("part")) for t in self.ticks if t.isChecked()]


def restore_dialog(shell: Any, parent: Optional[QWidget] = None) -> int:
    """Settings > General > Restore from a backup...: a backup chosen, its parts chosen, and brought back. How many
    files were restored (0 when cancelled or refused)."""
    from PySide6.QtWidgets import QFileDialog

    from rstools import backup
    start = (shell.opts.backup_folder or "").strip()
    path, _f = QFileDialog.getOpenFileName(parent or shell, "Restore from a backup", start,
                                           "Train Planning Tools backups (*.zip)")
    if not path:
        return 0
    try:
        got = backup.read(path)
    except backup.BackupError as exc:
        QMessageBox.information(parent or shell, APP_TITLE, str(exc))
        return 0
    dialog = RestoreDialog(got, parent or shell)
    if dialog.exec() != QDialog.DialogCode.Accepted or not dialog.chosen():
        return 0
    parts = dialog.chosen()
    try:
        count = backup.restore(got, parts)
    except (backup.BackupError, OSError) as exc:
        reason = (str(exc) if isinstance(exc, backup.BackupError)
                  else f"The backup could not be restored: {exc.strerror or 'a file could not be written'}.")
        QMessageBox.warning(parent or shell, APP_TITLE, f"{reason} Undo the last restore... takes back what was "
                            "restored before it stopped; each file it replaced is beside it, ending .before-restore.")
        return 0
    if "Settings and lists" in parts:
        shell.save_settings = False                       # (else closing would write today's settings over them)
    from rstools.naming import plural
    if QMessageBox.question(parent or shell, APP_TITLE, f"{plural(count, 'file')} restored. Close the app now, so "
                            "it opens with what was restored?") == QMessageBox.StandardButton.Yes:
        QTimer.singleShot(0, shell.close)
    return count


def undo_dialog(shell: Any, parent: Optional[QWidget] = None) -> int:
    """Settings > General > Undo the last restore...: asked about first, then each file the restore replaced is put
    back. How many files were changed (0 when there is nothing to undo, or it is left)."""
    from rstools import backup
    from rstools.naming import plural
    from tpt_qt.widgets import sure
    last = backup.last_restore()
    if last is None:
        return 0
    when = f" of {backup.shown_day(last.on)}" if last.on else ""
    if not sure(parent or shell, f"Undo the restore{when}?\n\n{plural(len(last.replaced) + len(last.added), 'file')} "
                "will be as before it. Changes made to them since the restore are no longer used."):
        return 0
    try:
        done = backup.undo_restore()
    except backup.BackupError as exc:
        shell.save_settings = False                       # (the settings may be among those put back)
        QMessageBox.warning(parent or shell, APP_TITLE, str(exc))
        return 0
    if any("/" not in name for name in done):
        shell.save_settings = False                       # (else closing would write today's settings over them)
    if QMessageBox.question(parent or shell, APP_TITLE, f"The restore is undone: {plural(len(done), 'file')} put back. "
                            "Close the app now, so it opens with them?") == QMessageBox.StandardButton.Yes:
        QTimer.singleShot(0, shell.close)
    return len(done)
