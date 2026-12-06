"""'Check for updates' window: finds the latest release on GitHub, downloads and installs it."""
from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
import webbrowser
from typing import Any, Callable, Dict, cast
from tkinter import messagebox, ttk

from . import theme, updater
from .branding import APP_NAME

TITLE = f"{APP_NAME} - Check for updates"


class UpdateDialog(tk.Toplevel):
    def __init__(self, app, current: str, token: str, release: "updater.Release | None" = None):
        super().__init__(app)
        self.app, self.current, self.token = app, current, token
        self.release = release
        self._downloading = False
        self.q: "queue.Queue" = queue.Queue()
        self.title(TITLE)
        self.transient(app)
        self.resizable(True, True)
        self.minsize(520, 300)
        p = getattr(app, "palette", theme.PALETTES["light"])
        self.configure(background=p["bg"])
        body = ttk.Frame(self, padding=14)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(2, weight=1)
        self.head = ttk.Label(body, text="Checking GitHub for a newer version...", style="Head.TLabel")
        self.head.grid(row=0, column=0, sticky="w")
        self.sub = ttk.Label(body, text=f"You have version {current}.", style="Small.TLabel",
                             wraplength=theme.px(body, 480),
                             justify="left")
        self.sub.grid(row=1, column=0, sticky="w", pady=(2, 8))
        self.notes = tk.Text(body, height=10, wrap="word", font="TkTextFont")
        theme.style_text(self.notes, p)
        self.notes.grid(row=2, column=0, sticky="nsew")
        self.prog = ttk.Progressbar(body, mode="indeterminate", maximum=1.0)
        self.prog.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        buttons = theme.Frame(body)
        buttons.grid(row=4, column=0, sticky="e", pady=(10, 0))
        self.install_btn = ttk.Button(buttons, text="Download and install", style="Accent.TButton",
                                      command=self._download)
        self.page_btn = ttk.Button(buttons, text="Open release page", command=self._open_page)
        ttk.Button(buttons, text="Close", command=self.destroy).grid(row=0, column=2, padx=(6, 0))
        self.page_btn.grid(row=0, column=1, padx=(6, 0))
        self.install_btn.grid(row=0, column=0)
        self.install_btn.state(["disabled"])
        self.bind("<Escape>", lambda _e: self.destroy())
        self._poll_id = self.after(100, self._poll)
        self.bind("<Destroy>", self._stop, add="+")
        theme.place_over(self, app)
        if release:
            self._found(release)
        else:
            self.prog.start(12)
            threading.Thread(target=self._check, daemon=True).start()

    # ----------------------------------------------------------------- work (background threads)
    def _check(self):
        try:
            self.q.put(("found", updater.latest_release(self.token)))
        except updater.UpdateError as exc:
            self.q.put(("error", str(exc)))
        except Exception as exc:                    # anything unexpected still ends the 'Checking...' state
            self.q.put(("error", f"The update check failed: {exc}"))

    def _download(self):
        if any(getattr(t, "running", False) for t in (self.app, getattr(self.app, "stats_tab", None),
                                                       getattr(self.app, "tt_tab", None),
                                                       getattr(self.app, "live_tab", None))):
            messagebox.showinfo(TITLE, "A run is in progress. Wait for it to finish (or stop it), then "
                                       "update.", parent=self)
            return
        self.install_btn.state(["disabled"])
        self.prog.stop()
        self.prog.configure(mode="determinate", value=0)
        self.sub.configure(text="Downloading...")
        self._downloading = True
        target = updater.download_target(cast(updater.Release, self.release))

        def work():
            try:
                path = updater.download(cast(updater.Release, self.release), target, self.token,
                                        lambda f: self.q.put(("progress", f)))
                self.q.put(("downloaded", path))
            except updater.UpdateError as exc:
                self.q.put(("error", str(exc)))
            except Exception as exc:
                self.q.put(("error", f"The download failed: {exc}"))
        threading.Thread(target=work, daemon=True).start()

    # ----------------------------------------------------------------- results (UI thread)
    def _found(self, rel: "updater.Release"):
        self.release = rel
        self.prog.stop()
        self.prog.configure(mode="determinate", value=0)
        self._set_notes(rel.notes or "(No release notes.)")
        if updater.is_newer(rel.version, self.current):
            self.head.configure(text=f"Version {rel.version} is available")
            how = ("It will be downloaded, checked, and the app will restart on the new version."
                   if updater.can_replace_in_place() else
                   "It will be downloaded to your Downloads folder (this copy's folder cannot be updated "
                   "in place, or the app is running from source).")
            self.sub.configure(text=f"You have version {self.current}. {how}")
            self.install_btn.state(["!disabled"])
        else:
            self.head.configure(text="You have the latest version")
            self.sub.configure(text=f"Version {self.current} is the newest release.")

    def _downloaded(self, path: str):
        self.prog.configure(value=1.0)
        self._downloading = False
        if self.release is not None and updater.can_replace_in_place() \
                and path == updater.download_target(self.release):
            busy = any(getattr(t, "running", False) for t in (self.app, getattr(self.app, "stats_tab", None),
                                                              getattr(self.app, "tt_tab", None),
                                                              getattr(self.app, "live_tab", None)))
            warn = ("\n\nA run has started since the download began: it will be stopped and its output not saved."
                    if busy else "")
            if messagebox.askokcancel(TITLE, f"Version {self.release.version} is ready.\n\n"
                                      f"{APP_NAME} will close, update and reopen. Close any other "
                                      f"copies of {APP_NAME} that are open first.{warn}", parent=self):
                from rstools import install
                exe = updater.running_exe()
                others = install.others_running(os.path.dirname(exe)) if exe else 0
                if others:
                    messagebox.showinfo(TITLE, f"{APP_NAME} is still open in {updater.naming_copies(others)} "
                                        "from this folder. Close it, then press Install.", parent=self)
                    self.sub.configure(text=f"Version {self.release.version} is downloaded. Press Install to "
                                            "update when you are ready.")
                    self.install_btn.state(["!disabled"])
                    return
                self.app.save_app_settings()            # before the new version starts and reads them
                # the files are swapped only after the window has closed (see updater.install_after_close):
                # closing first saves Live View progress and stops helpers while this version's exe is in place
                self.app.pending_update = path
                closing = getattr(self.app, "_on_close", None)
                if closing:
                    closing(ask=False)
                else:
                    self.app.destroy()
            else:                                       # kept for later: Install again when ready
                self.sub.configure(text=f"Version {self.release.version} is downloaded. Press Install to update "
                                        "when you are ready.")
                self.install_btn.state(["!disabled"])
            return
        self.sub.configure(text=f"Saved to {path}")
        messagebox.showinfo(TITLE, f"The new version was saved to:\n{path}\n\nClose this app and "
                            "unzip the new file, then copy what is in its Train Planning Tools folder over your "
                            "copy, so the TrainPlanningTools-data folder (your settings) stays beside it.", parent=self)
        try:
            os.startfile(os.path.dirname(path))  # type: ignore[attr-defined]
        except (AttributeError, OSError):
            pass

    def _error(self, text: str):
        self.prog.stop()
        self.prog.configure(mode="determinate", value=0)
        self.head.configure(text="The download failed" if self._downloading else "Could not check for updates")
        self._downloading = False
        self.sub.configure(text=text)
        if self.release and updater.is_newer(self.release.version, self.current):
            self.install_btn.state(["!disabled"])

    def _set_notes(self, text: str):
        self.notes.configure(state="normal")
        self.notes.delete("1.0", "end")
        self.notes.insert("end", text)
        self.notes.configure(state="disabled")

    def _open_page(self):
        webbrowser.open(self.release.page if self.release else updater.RELEASES_PAGE)

    def _poll(self):
        try:
            while True:
                kind, value = self.q.get_nowait()
                cast(Dict[str, Callable[[Any], Any]], {
                    "found": self._found, "error": self._error, "downloaded": self._downloaded,
                    "progress": lambda f: self.prog.configure(value=f)})[kind](value)
        except queue.Empty:
            pass
        except Exception:                           # a handler failed: log it and keep the dialog working
            import traceback

            from rstools import errorlog
            errorlog.write(traceback.format_exc())
        try:
            if self.winfo_exists():
                self._poll_id = self.after(100, self._poll)
        except tk.TclError:
            pass                                    # the window (or the app) has closed

    def _stop(self, event):
        if event.widget is self:
            try:
                self.after_cancel(self._poll_id)
            except (tk.TclError, ValueError):
                pass
