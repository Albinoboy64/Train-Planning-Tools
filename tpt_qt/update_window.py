"""Check for updates: the newest release on GitHub (rstools.updater), downloaded, checked and put in place after the
window closes (updater.install_after_close), or saved to Downloads where this copy cannot be updated in place. At
start-up a newer release is only mentioned in a banner, with Update... to open this window. Housekeeping after an
update (the replaced copy, half-done downloads, temporary files of a stopped save) runs in the background at
start-up."""
from __future__ import annotations

import os
import threading
from typing import Callable, Optional

from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton, QTextBrowser,
                               QVBoxLayout)

from rstools import updater
from tpt_qt import APP_TITLE, __version__, theme, workers

TITLE = f"{APP_TITLE} - Check for updates"
_DOWNLOADING = threading.Event()     # a download is running (in any update window: one closed while it downloads
#                                      leaves its download going, and a new window must not start a second)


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
        self.page_button = QPushButton("Open release page")
        self.page_button.setToolTip("Open the release's page on GitHub.")
        close = QPushButton("Close")
        buttons.addWidget(self.page_button)
        buttons.addStretch(1)
        for b in (self.install_button, close):
            buttons.addWidget(b)
        for b in (self.install_button, self.page_button, close):
            b.setAutoDefault(False)
        for w in (self.head, self.sub):
            lay.addWidget(w)
        lay.addSpacing(theme.GAP // 2)
        lay.addWidget(self.notes_head)
        lay.addWidget(self.notes, 1)
        lay.addWidget(self.bar)
        lay.addLayout(buttons)
        self.install_button.clicked.connect(self.download)
        self.page_button.clicked.connect(self.open_page)
        close.clicked.connect(self.close)
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {"found": self.found, "error": self._then_free(self.failed),
                                                      "progress": self.progress,
                                                      "downloaded": self._then_free(self.downloaded)}, self)
        self.closed_ = False
        self.finished.connect(self._closed)
        if release is not None:
            self.found(release)
        else:
            token, q = _token(window), self.q

            def work() -> None:
                try:
                    q.put(("found", updater.latest_release(token)))
                except updater.UpdateError as exc:
                    q.put(("error", str(exc)))
                except Exception:                        # noqa: BLE001 - anything unexpected still ends the check
                    from rstools import errorlog
                    errorlog.write("Update check: " + errorlog.format_exc())
                    q.put(("error", "Check the internet connection, then try again (Help > Check for updates...). "
                                    "Details are in the error log."))
            workers.start(work, "tpt-update-check")

    def _closed(self) -> None:
        """Closed: the window is freed (Help > Check for updates... makes a new one), unless its download is still
        going: then it still gets 'downloaded' or 'error', and is freed once that has been dealt with."""
        self.closed_ = True
        if not self.downloading:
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
            self.install_button.setEnabled(not _DOWNLOADING.is_set())
            if self.install_button.isEnabled():
                self.install_button.setFocus()
            if _DOWNLOADING.is_set() and not self.downloading:
                self.sub.setText("The new version is already being downloaded.")
        else:
            self.head.setText("You have the latest version")
            self.sub.setText(f"You have version {__version__}; the newest release is {rel.version}."
                             if updater.is_newer(__version__, rel.version) else
                             f"Version {__version__} is the newest release.")

    def failed(self, text: str) -> None:
        self.bar.setRange(0, 1000)
        self.bar.setValue(0)
        self.bar.hide()
        self.head.setText("The download failed" if self.downloading else "Could not check for updates")
        self.downloading = False
        self.sub.setText(text)
        if self.release is not None and updater.is_newer(self.release.version, __version__):
            self.install_button.setEnabled(not _DOWNLOADING.is_set())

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
        self.bar.show()
        self.sub.setText("Downloading...")
        rel, token, q = self.release, _token(self.window_), self.q
        target = updater.download_target(rel)
        again = f"Check the internet connection, then press {self.install_button.text()} again."

        def work() -> None:
            try:
                q.put(("downloaded", updater.download(rel, target, token, lambda f: q.put(("progress", f)))))
            except updater.UpdateError as exc:
                q.put(("error", str(exc)))
            except Exception:                            # noqa: BLE001
                from rstools import errorlog
                errorlog.write("Update download: " + errorlog.format_exc())
                q.put(("error", f"{again} Details are in the error log."))
            finally:
                _DOWNLOADING.clear()
        workers.start(work, "tpt-update-download")

    def downloaded(self, path: str) -> None:
        self.bar.setValue(1000)
        self.bar.hide()
        self.downloading = False
        rel = self.release
        if rel is not None and updater.can_replace_in_place() and path == updater.download_target(rel):
            if QMessageBox.question(self, TITLE, f"Version {rel.version} is ready.\n\n{APP_TITLE} closes, updates "
                                                 "and opens again. Close any other copies of it that are open "
                                                 "first.") != QMessageBox.StandardButton.Yes:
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
            self.window_.close()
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
        except Exception:                                # noqa: BLE001 - offline / no access: quiet at start-up
            pass
    workers.start(work, "tpt-update-startup")


def tidy_at_start(window) -> None:
    """Remove the temporary files of a save or download stopped by closing the app (in Downloads, the output folder,
    the settings folder and Live's folders, where a timetable half fetched can be hundreds of MB) and what an update
    left behind, and refresh Windows' icons after an update; in the background."""
    from cwn_compare.options import Options
    from rstools import errorlog
    from rstools.fsutil import downloads_dir, remove_stale_temps
    stamp = os.path.join(os.path.dirname(Options.settings_path()), "installed.txt")
    folders = [downloads_dir()] + [getattr(window.opts, name, "") or "" for name in ("output_root", "output_dir")]

    def work() -> None:
        try:
            from rstools import dataupdates
            from rstools.branding import settings_dir
            from rstools.livefeed import download
            remove_stale_temps(*[f for f in folders if f], settings_dir(), download.store_dir(),
                               dataupdates.pending_dir())
        except Exception:                                # noqa: BLE001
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
