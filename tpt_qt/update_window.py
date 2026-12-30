"""Check for updates: the newest release on GitHub (rstools.updater), downloaded, checked and put in place after the
window closes (updater.install_after_close), or saved to Downloads where this copy cannot be updated in place. At
start-up a newer release is only mentioned in a banner, with Update... to open this window. Housekeeping after an
update (the replaced copy, half-done downloads, temporary files of a stopped save) runs in the background at
start-up."""
from __future__ import annotations

import os
import threading
from typing import Callable, Optional

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton, QTextBrowser,
                               QVBoxLayout)

from rstools import updater
from rstools.cancel import Cancelled
from tpt_qt import APP_TITLE, __version__, theme, workers

TITLE = f"{APP_TITLE} - Check for updates"
_DOWNLOADING = threading.Event()     # a download is running (in any update window: one closed while it downloads
#                                      ends at its next piece, and a new window must not start a second before then)
STOPPED = f"The update's download was stopped. You still have version {__version__}."


def _token(window) -> str:
    return updater.unprotect(getattr(window.opts, "github_token", "") or "")


class UpdateWindow(QDialog):
    def __init__(self, window, release: "Optional[updater.Release]" = None) -> None:
        super().__init__(window)
        self.window_ = window
        self.release = release
        self.downloading = False
        self.setWindowTitle(TITLE)
        self.setMinimumSize(540, 360)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(theme.PAGE_PAD, theme.PAGE_PAD, theme.PAGE_PAD, theme.PAGE_PAD)
        lay.setSpacing(theme.GAP)
        self.head = QLabel("Checking GitHub for a newer version...")
        self.head.setFont(theme.section_font(self.font()))
        self.head.setAccessibleName("Update status")
        self.sub = QLabel(f"You have version {__version__}.")
        self.sub.setProperty("role", "subtitle")
        self.sub.setWordWrap(True)
        from tpt_qt.widgets import subheading
        self.notes_head = subheading("What's new")
        self.notes = QTextBrowser()
        self.notes.setAccessibleName("What's new")
        self.notes.setOpenExternalLinks(False)
        self.bar = QProgressBar()                     # (shown only while checking or downloading: idle, it read as a
        self.bar.setRange(0, 0)                       # line across the window)
        self.bar.setTextVisible(False)
        self.bar.setAccessibleName("Progress")
        self.bar.setVisible(release is None)
        buttons = QHBoxLayout()
        self.install_button = QPushButton("Download and install")
        self.install_button.setProperty("role", "primary")
        self.install_button.setEnabled(False)
        self.install_button.hide()                    # (shown only when there is a newer version to download)
        self.again_button = QPushButton("Try again")
        self.again_button.setProperty("role", "primary")
        self.again_button.setToolTip("Check for a newer version again.")
        self.again_button.hide()
        self.cancel_button = QPushButton("Stop download")
        self.cancel_button.setToolTip("Stop the download. The version you have stays as it is.")
        self.cancel_button.hide()
        self.page_button = QPushButton("Open release page")
        self.page_button.setToolTip("Open the release's page on GitHub.")
        close = QPushButton("Close")
        buttons.addWidget(self.page_button)
        buttons.addStretch(1)
        for b in (self.cancel_button, self.again_button, self.install_button, close):
            buttons.addWidget(b)
        for b in (self.install_button, self.again_button, self.cancel_button, self.page_button, close):
            b.setAutoDefault(False)
        for w in (self.head, self.sub):
            lay.addWidget(w)
        lay.addSpacing(theme.GAP // 2)
        lay.addWidget(self.notes_head)
        lay.addWidget(self.notes, 1)
        lay.addWidget(self.bar)
        lay.addLayout(buttons)
        self.install_button.clicked.connect(self.download)
        self.again_button.clicked.connect(self.check)
        self.cancel_button.clicked.connect(self.cancel)
        self.page_button.clicked.connect(self.open_page)
        close.clicked.connect(self.close)
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {"found": self.found, "error": self._then_free(self.failed),
                                                      "progress": self.progress,
                                                      "cancelled": self._then_free(self.cancelled),
                                                      "downloaded": self._then_free(self.downloaded)}, self)
        self.closed_ = False
        self._stop = threading.Event()                # (the download under way is to be cancelled)
        self.finished.connect(self._closed)
        if release is not None:
            self.found(release)
        else:
            self.check()

    def check(self) -> None:
        """Look for the newest release (on a helper thread), when the window opens and with Try again."""
        self.again_button.hide()
        self.head.setText("Checking GitHub for a newer version...")
        self.sub.setText(f"You have version {__version__}.")
        self.bar.setRange(0, 0)
        self.bar.show()
        token, q = _token(self.window_), self.q

        def work() -> None:
            try:
                q.put(("found", updater.latest_release(token)))
            except updater.UpdateError as exc:
                q.put(("error", str(exc)))
            except Exception:                        # anything unexpected still ends the check
                from rstools import errorlog
                errorlog.write("Update check: " + errorlog.format_exc())
                q.put(("error", "Check the internet connection, then press Try again. The details are in the error "
                       "log."))
        workers.start(work, "tpt-update-check")

    def _closed(self) -> None:
        """Closed: the window is freed (Help > Check for updates... makes a new one). A download still going is
        cancelled, as Cancel download does (it went on unseen, then asked to install), the main window's status line
        says so, and this window is freed once it has ended."""
        self.closed_ = True
        if self.downloading:
            self.cancel()
            self.window_.show_status(STOPPED)
        else:
            self.deleteLater()

    def _then_free(self, handler: Callable[..., None]) -> Callable[..., None]:
        def run(*args) -> None:
            handler(*args)
            if self.closed_ and not self.downloading:
                self.deleteLater()
        return run

    # ------------------------------------------------------------------------------------------------ results
    def found(self, rel: "updater.Release") -> None:
        self.release = rel
        self.bar.setRange(0, 1000)
        self.bar.setValue(0)
        self.bar.setVisible(self.downloading)
        self.notes.setMarkdown(rel.notes or "No release notes.")     # (GitHub release notes are Markdown)
        if updater.is_newer(rel.version, __version__):
            self.head.setText(f"Version {rel.version} is available")
            plan = updater.install_plan()             # in place, or saved to Downloads (and why)
            self.install_button.setText(plan.button)
            self.sub.setText(f"You have version {__version__}. {plan.how}")
            self.install_button.show()
            self.install_button.setEnabled(not _DOWNLOADING.is_set())
            if self.install_button.isEnabled():
                self.install_button.setFocus()
            if _DOWNLOADING.is_set() and not self.downloading:       # (the one a closed window was fetching)
                self.sub.setText("The download you stopped is still ending. This takes a few seconds.")
                self._when_free(rel)
        else:
            self.head.setText("You have the latest version")
            self.sub.setText(f"You have version {__version__}; the newest release is {rel.version}."
                             if updater.is_newer(__version__, rel.version) else
                             f"Version {__version__} is the newest release.")

    def _when_free(self, rel: "updater.Release") -> None:
        """The download can be started once the one a closed window was fetching has ended."""
        def look() -> None:
            if self.closed_ or self.release is not rel:
                return
            if _DOWNLOADING.is_set():
                self._when_free(rel)
            else:
                self.found(rel)
        QTimer.singleShot(300, self, look)

    def failed(self, text: str) -> None:
        self.bar.setRange(0, 1000)
        self.bar.setValue(0)
        self.bar.hide()
        self.cancel_button.hide()
        self.head.setText("The download failed" if self.downloading else "Could not check for updates")
        self.again_button.setVisible(not self.downloading)       # (a failed download: its own button starts it again)
        self.downloading = False
        self.sub.setText(text)
        if self.release is not None and updater.is_newer(self.release.version, __version__):
            self.install_button.setEnabled(not _DOWNLOADING.is_set())

    def cancel(self) -> None:
        """Cancel download: it ends at its next piece, or once unpacked, and what it brought is removed."""
        if self.downloading:
            self._stop.set()
            self.cancel_button.setEnabled(False)
            self.sub.setText("Stopping...")

    def cancelled(self) -> None:
        self.downloading = False
        self.cancel_button.hide()
        if self.release is not None:
            self.found(self.release)
        self.sub.setText(f"The download was stopped. You still have version {__version__}.")

    def progress(self, fraction: float) -> None:
        self.bar.setValue(int(max(0.0, min(1.0, fraction)) * 1000))

    def download(self) -> None:
        if self.release is None or _DOWNLOADING.is_set():
            return
        if self.window_.running():
            QMessageBox.information(self, TITLE, "A run is in progress. Wait for it to finish (or stop it), then "
                                                 "update.")
            return
        self.install_button.setEnabled(False)
        self.downloading = True
        _DOWNLOADING.set()
        self.bar.setRange(0, 1000)
        self.bar.setValue(0)
        self.bar.show()
        self.cancel_button.setEnabled(True)
        self.cancel_button.show()
        self.sub.setText("Downloading...")
        self._stop = stop = threading.Event()
        rel, token, q = self.release, _token(self.window_), self.q
        target = updater.download_target(rel)
        again = f"Check the internet connection, then press {self.install_button.text()} again."

        def step(fraction: float) -> None:
            if stop.is_set():
                raise Cancelled()                    # (updater.download then removes what it has so far)
            q.put(("progress", fraction))

        def work() -> None:
            said: tuple = ("cancelled",)
            try:
                path = updater.download(rel, target, token, step)
                if stop.is_set():                    # (cancelled while it was unpacked and checked)
                    updater.discard(path)
                else:
                    said = ("downloaded", path)
            except Cancelled:
                pass
            except updater.UpdateError as exc:
                said = ("error", str(exc))
            except Exception:
                from rstools import errorlog
                errorlog.write("Update download: " + errorlog.format_exc())
                said = ("error", f"{again} The details are in the error log.")
            finally:
                _DOWNLOADING.clear()                 # (before the window hears: its button can start another)
            q.put(said)
        workers.start(work, "tpt-update-download")

    def downloaded(self, path: str) -> None:
        if self._stop.is_set():                      # (Cancel pressed as the last of it came in)
            updater.discard(path)
            self.cancelled()
            return
        self.cancel_button.hide()
        self.bar.setValue(1000)
        self.bar.hide()
        self.downloading = False
        rel = self.release
        if rel is not None and updater.can_replace_in_place() and path == updater.download_target(rel):
            if QMessageBox.question(self, TITLE, f"Install version {rel.version} now?\n\n{APP_TITLE} closes, "
                                                 "updates and opens again. Close any other copies of it that are "
                                                 "open first.") != QMessageBox.StandardButton.Yes:
                self.sub.setText(f"Version {rel.version} is downloaded. Press Download and install to update when "
                                 "you are ready.")
                self.install_button.setEnabled(True)
                return
            from rstools import install
            exe = updater.running_exe()
            others = install.others_running(os.path.dirname(exe)) if exe else 0
            if others:
                QMessageBox.information(self, TITLE, f"{APP_TITLE} is still open in {updater.naming_copies(others)} "
                                                     "from this folder. Close it, then press Download and install.")
                self.install_button.setEnabled(True)
                return
            self.window_.save_app_settings()
            self.window_.pending_update = path          # put in place once the window has closed (app.main)
            self.close()
            if not self.window_.close():                # (changes not saved in the Timetable editor: kept open)
                self.window_.pending_update = None
            return
        self.sub.setText(f"Saved to {path}")
        QMessageBox.information(self, TITLE, updater.install_plan().saved(path))
        from tpt_qt.winhost import open_path
        open_path(os.path.dirname(path))

    def open_page(self) -> None:
        from tpt_qt.dialogs import open_url
        open_url(self.release.page if self.release is not None else updater.RELEASES_PAGE)


def check_now(window, release: "Optional[updater.Release]" = None) -> UpdateWindow:
    """Help > Check for updates (or the banner's Update...): the update window, one at a time."""
    from tpt_qt.widgets import alive
    win = getattr(window, "update_win", None)
    if isinstance(win, UpdateWindow) and alive(win) and win.isVisible():
        win.raise_()
        win.activateWindow()
        return win
    win = UpdateWindow(window, release)
    window.update_win = win
    win.show()
    return win


def startup_check(window) -> None:
    """At start-up, when 'Check for updates' is on: a newer release is mentioned in the banner (never a window that
    takes the focus); offline or no access, nothing is said."""
    if not getattr(window.opts, "check_updates", True):
        return
    token, q = _token(window), workers.SignalQueue()

    def found(rel) -> None:
        if updater.is_newer(rel.version, __version__):
            window.banner.say(f"Version {rel.version} of {APP_TITLE} is available.", "Update...",
                              lambda: check_now(window, rel))
    window.update_dispatcher = workers.Dispatcher(q, {"found": found}, window)

    def work() -> None:
        try:
            q.put(("found", updater.latest_release(token)))
        except Exception:                                # offline / no access: quiet at start-up
            pass
    workers.start(work, "tpt-update-startup")


def tidy_at_start(window) -> None:
    """Remove the temporary files of a save or download stopped by closing the app (in Downloads, the output folder,
    the settings folder and Live's folders, where a timetable half fetched can be hundreds of MB), the working folders
    left in Windows' temporary folder by a task ended half way (rstools.fsutil.remove_stale_folders) and what an
    update left behind, and refresh Windows' icons after an update; in the background."""
    from cwn_compare.options import Options
    from rstools import errorlog
    from rstools.fsutil import downloads_dir, remove_stale_folders, remove_stale_temps
    stamp = os.path.join(os.path.dirname(Options.settings_path()), "installed.txt")
    folders = [downloads_dir()] + [getattr(window.opts, name, "") or "" for name in ("output_root", "output_dir")]

    def work() -> None:
        try:
            from rstools import dataupdates
            from rstools.branding import settings_dir
            from rstools.livefeed import download
            remove_stale_temps(*[f for f in folders if f], settings_dir(), download.store_dir(),
                               dataupdates.pending_dir())
            remove_stale_folders()
        except Exception:
            errorlog.write(errorlog.format_exc())
        updater.after_start(stamp)
    threading.Thread(target=work, name="tpt-tidy", daemon=True).start()


def finish_update(path: Optional[str]) -> None:
    """After the window has closed: put a downloaded update in place and start it (this process then ends), or say
    why it could not be; the current version is then left as it was."""
    if not path:
        return
    from rstools import errorlog
    try:
        updater.install_after_close(path)
    except updater.UpdateInPlace as exc:                 # installed, but the new version did not start
        errorlog.write(f"Update installed, not started: {exc}")
        QMessageBox.critical(None, APP_TITLE, str(exc))
    except (updater.UpdateError, OSError) as exc:
        errorlog.write(f"Update not installed: {exc}")
        why = str(exc) if isinstance(exc, updater.UpdateError) else (errorlog.file_problem(exc)
                                                                     or "A file of the app could not be moved.")
        QMessageBox.critical(None, APP_TITLE, f"The update could not be installed:\n\n{why}\n\nOpen {APP_TITLE} "
                                              "again to carry on with the current version.")
