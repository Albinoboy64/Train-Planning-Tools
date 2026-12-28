"""The file exchange in the window (rstools/exchange.py): while the app is open and the exchange is set up, the inbox
is looked at every minute on a helper thread; files that arrived are decrypted into *From my other PC*, a Windows
notification says so, and a small window offers to open the folder and to delete them from GitHub. Sending runs on a
helper thread too, from Recent outputs > Send to my other PC..., the Open menu and the PC check."""
from __future__ import annotations

import os
import time
from typing import Any, List, Optional, Sequence

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QMessageBox, QWidget

from rstools.plainerror import sentence
from tpt_qt import APP_TITLE, workers

DELETE_RETRY_MS = 2000          # a delete asked for while the inbox is being checked waits this long, then tries


class ExchangeWatch(QObject):
    """The shell's one watcher. start() (again after Settings changes) looks now and then every minute; a check
    already under way is never doubled."""

    said = Signal(str)                               # what the status line says, for Settings (in front of it)

    def __init__(self, shell: Any) -> None:
        super().__init__(shell)
        from rstools import exchange
        self.shell = shell
        self.timer = QTimer(self)
        self.timer.setInterval(exchange.POLL_SECONDS * 1000)
        self.timer.timeout.connect(self.check)
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {"arrived": self._arrived, "sent": self._sent,
                                                      "deleted": self._deleted, "said": self._say}, self)
        self.busy = False
        self._asked = False                         # (Check now pressed while busy: answered when that ends)
        self._told: set = set()                     # files left in the inbox, said once a session
        self.box: Optional[QMessageBox] = None
        self._ready, self._ready_at = False, -1e9

    def start(self) -> None:
        self._ready_at = -1e9                        # (Settings may have changed it)
        from rstools import exchange
        from rstools.livefeed import sharing
        setup = exchange.load()
        if setup.ready() or not sharing.problem(setup):
            self.timer.start()
            QTimer.singleShot(0, self.check)
        else:
            self.timer.stop()

    def ready(self) -> bool:
        """The exchange is set up (read from its file at most every few seconds: the Open menu asks often)."""
        now = time.monotonic()
        if now - self._ready_at > 5:
            from rstools import exchange
            self._ready, self._ready_at = exchange.load().ready(), now
        return self._ready

    def stop(self) -> None:
        self.timer.stop()

    def _say(self, text: str) -> None:
        status = getattr(self.shell, "show_status", None)
        if status is not None:
            status(text)
        self.said.emit(text)

    def check(self, quiet: bool = True) -> None:
        """Look in the inbox (on a helper thread); anything there is fetched and decrypted."""
        if self.busy:
            self._asked = self._asked or not quiet
            return
        from rstools import exchange
        from rstools.livefeed import sharing
        setup = exchange.load()
        share = sharing.due(setup)
        if not setup.ready() and not share:
            if not quiet:
                self._say("Set up the file exchange first in Settings > Accounts and keys: "
                          f"{', '.join(setup.missing())} still needed.")
            return
        folder = exchange.received_folder(self.shell.opts.save_folder())
        self.busy = True

        def work() -> None:
            got: List[Any] = []
            problems: List[str] = []
            problem = ""
            try:
                if share:                        # (once a day: Share what Live learns)
                    try:
                        sharing.share(setup)
                    except (exchange.ExchangeError, OSError) as exc:
                        from rstools import errorlog
                        errorlog.note_once("Sharing what Live trains learns", exc)
                        setup.shared_on = time.strftime("%Y-%m-%d")  # (tried again tomorrow, not every minute)
                try:
                    if setup.ready():
                        found = exchange.waiting(setup)
                        got = exchange.fetch(setup, folder, problems=problems) if found else []
                finally:
                    exchange.save_state(setup)   # (files that did arrive are not fetched again)
            except (exchange.ExchangeError, OSError) as exc:
                problem = sentence(exc)
            except Exception as exc:             # else the check would never run again this session
                from rstools import errorlog
                errorlog.note_once("The file exchange", exc)
                problem = "The file exchange stopped on an unexpected problem. The details are in the error log."
            finally:
                self.q.put(("arrived", [r.path for r in got], problem, quiet, " ".join(problems)))
        workers.start(work, "tpt-exchange-check")

    def _arrived(self, paths: List[str], problem: str, quiet: bool, files_left: str = "") -> None:
        """`problem`: the check failed (shown only when asked for); `files_left`: files in the inbox that could not
        be fetched or opened (shown once a session, as the rest still arrive)."""
        self.busy = False
        quiet, self._asked = quiet and not self._asked, False
        from rstools import errorlog
        from rstools.exchange import ExchangeError
        for text in (problem, files_left):
            if text:
                errorlog.note_once("The file exchange", ExchangeError(text))
        if problem:
            if not quiet:
                self._say(problem)
            return
        left = files_left if files_left and (not quiet or files_left not in self._told) else ""
        if files_left:
            self._told.add(files_left)
        if not paths:
            if left or not quiet:
                self._say(left or "Nothing new from your other PC.")
            return
        from rstools import exchange
        from rstools.naming import plural
        folder = os.path.dirname(paths[0])
        words = f"{plural(len(paths), 'file')} arrived from your other PC, in {exchange.FOLDER}."
        host = getattr(self.shell, "host", None)
        if host is not None:
            host.notify("Files from your other PC", words)
        self._say(f"{words} {left}".strip())
        self.ask_delete(len(paths), folder)

    def ask_delete(self, count: int, folder: str) -> None:
        """A small window (not blocking the app): open the folder (the window stays), delete the files from GitHub, or
        keep them there for now (they are not fetched again; the next arrival asks again, and Settings > Accounts and
        keys deletes them at any time)."""
        from rstools.naming import plural
        if self.box is not None:
            self.box.close()
        box = QMessageBox(QMessageBox.Icon.Information, APP_TITLE,
                          f"{plural(count, 'file')} from your other PC {'is' if count == 1 else 'are'} saved in:\n"
                          f"{folder}\n\nDelete {'it' if count == 1 else 'them'} from GitHub now? Only encrypted "
                          "copies are kept there.", parent=self.shell)
        delete = box.addButton("Delete from GitHub", QMessageBox.ButtonRole.AcceptRole)
        opener = box.addButton("Open folder", QMessageBox.ButtonRole.ActionRole)
        box.addButton("Keep for now", QMessageBox.ButtonRole.RejectRole)
        box.setModal(False)

        def show_folder() -> None:
            from tpt_qt.winhost import open_path
            problem = open_path(folder)
            if problem:
                self._say(problem)
        opener.clicked.disconnect()                  # (else the box closes, as it does for every button of its own)
        opener.clicked.connect(show_folder)

        def done(_result: int) -> None:
            if box.clickedButton() is delete:
                self.delete_fetched()
            self.box = None
            box.deleteLater()                        # (else each arrival leaves a hidden box on the window)
        box.finished.connect(done)
        self.box = box
        box.show()

    def delete_fetched(self) -> None:
        """The files fetched, deleted from GitHub on a helper thread. Never beside the inbox check (each saves the
        exchange's state: the one saved last would lose the other's), so it waits for a check under way."""
        from rstools import exchange
        if self.busy:
            QTimer.singleShot(DELETE_RETRY_MS, self.delete_fetched)
            return
        self.busy = True

        def work() -> None:
            setup = exchange.load()
            try:
                client = exchange.Client(setup.repo, setup.token)
                box = client.inbox(exchange.INBOX[setup.side])
                got, _e = client.assets(box.id)
                gone = exchange.remove([a for a in got or [] if a.id in setup.fetched], setup, client)
                exchange.save_state(setup)
            except (exchange.ExchangeError, OSError) as exc:
                self.q.put(("deleted", 0, sentence(exc)))
            except Exception as exc:                 # said, not left unanswered
                from rstools import errorlog
                errorlog.note_once("The file exchange", exc)
                self.q.put(("deleted", 0, "The files could not be deleted from GitHub because of an unexpected "
                                          "problem. The details are in the error log."))
            else:
                self.q.put(("deleted", gone, ""))
        workers.start(work, "tpt-exchange-delete")

    def _deleted(self, count: int, problem: str) -> None:
        self.busy = False
        from rstools.naming import plural
        self._say(problem or (f"{plural(count, 'file')} deleted from GitHub." if count else
                              "None of the files already fetched were left on GitHub."))
        if self._asked:
            self._asked = False
            self.check(quiet=False)

    # ------------------------------------------------------------------------------------------------- sending
    def send(self, paths: Sequence[str], parent: Optional[QWidget] = None) -> bool:
        """Send files (on a helper thread); False, with the reason shown, when they cannot go."""
        from rstools import exchange
        setup = exchange.load()
        paths = [p for p in paths if p and os.path.isfile(p)]
        problem = ""
        if not setup.ready():
            problem = ("Set up the file exchange first in Settings > Accounts and keys: "
                       f"{', '.join(setup.missing())} still needed.")
        elif not paths:
            problem = "There is no file to send."
        elif not all(exchange.may_send(p, setup) for p in paths):
            problem = ("Only check reports and error logs can be sent until you confirm, in Settings > Accounts and "
                       "keys, that your employer allows work files on the exchange.")
        if problem:
            QMessageBox.information(parent or self.shell, APP_TITLE, problem)
            return False
        self._say("Sending to your other PC...")

        def work() -> None:
            try:
                sent = exchange.send(list(paths), setup, say=lambda t: self.q.put(("said", t)))
            except (exchange.ExchangeError, OSError) as exc:
                self.q.put(("sent", 0, sentence(exc)))
            except Exception as exc:                 # else the status would say "Sending..." for good
                from rstools import errorlog
                errorlog.note_once("The file exchange", exc)
                self.q.put(("sent", 0, "Nothing more was sent because of an unexpected problem. The details are in "
                                       "the error log."))
            else:
                self.q.put(("sent", sent, ""))
        workers.start(work, "tpt-exchange-send")
        return True

    def _sent(self, count: int, problem: str) -> None:
        from rstools.naming import plural
        self._say(problem or f"Sent {plural(count, 'file')} to your other PC.")


def choose_and_send(shell: Any) -> None:
    """Recent outputs > Send to my other PC...: files chosen, from the output folder."""
    from PySide6.QtWidgets import QFileDialog

    from rstools.fsutil import output_folder
    paths, _f = QFileDialog.getOpenFileNames(shell, "Send to my other PC", output_folder(shell.opts.save_folder()))
    watch = getattr(shell, "exchange_watch", None)
    if paths and watch is not None:
        watch.send(paths)
