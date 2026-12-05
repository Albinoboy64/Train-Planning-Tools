"""The Help menu's windows and messages, Settings, update checks and the rules note (a mixin of `gui.App`)."""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from rstools import errorlog, theme, updater
from rstools.branding import APP_NAME
from rstools.theme import place_over
from rstools.update_dialog import UpdateDialog

from . import __version__
from .gui_shell import ASSETS, TAB_NAMES, _open_path
from .gui_shell import ShellMixin


class DialogsMixin(ShellMixin):
    def _shortcuts(self):
        keys = (("F5 or Ctrl+Enter", "run the current tab"), ("Esc", "stop the run"),
                ("Ctrl+1, 2, 3, 4", "Stock Tools, Stats Pack, Timing Tools, Live View"),
                ("Ctrl+Tab, Ctrl+Shift+Tab", "next or previous tab"),
                ("Ctrl+F", "Live View: find a train"), ("Space", "Live View: confirm or unconfirm the train"),
                ("F3, Shift+F3", "Live View: next or previous difference"),
                ("Ctrl+Shift+P", "Live View in its own window, and back"), ("F11", "Live View window: full screen"),
                ("Ctrl++, Ctrl+-, Ctrl+0", "larger, smaller or normal text"),
                ("Ctrl+,", "Settings"), ("Alt+S, Alt+A, Alt+H", "the Settings, Saved settings and Help menus"),
                ("F1", "user guide"))
        # a table, keys on the left (C12), and drag and drop under it; one window only
        if self._raise_open("shortcuts_win"):
            return
        win = tk.Toplevel(self, background=self.palette["bg"])
        win.withdraw()
        win.title(f"{APP_NAME} - Shortcuts and drag and drop")
        win.transient(self)
        win.resizable(False, False)
        body = ttk.Frame(win, padding=16)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Keyboard shortcuts", style="Head.TLabel").grid(row=0, column=0, columnspan=2,
                                                                            sticky="w", pady=(0, 6))
        for r, (k, what) in enumerate(keys, 1):
            ttk.Label(body, text=k, font="AppBold").grid(row=r, column=0, sticky="w", padx=(0, 18), pady=1)
            ttk.Label(body, text=what[:1].upper() + what[1:]).grid(row=r, column=1, sticky="w", pady=1)
        r = len(keys) + 1
        ttk.Label(body, text="Drag and drop", style="Head.TLabel").grid(row=r, column=0, columnspan=2, sticky="w",
                                                                       pady=(14, 6))
        ttk.Label(body, text="Drop files anywhere on a tab and each goes to the box it belongs in (the older of two "
                             "CWNs becomes the original); drop one on a box to replace what it holds. An Attune XML "
                             "dropped on Stock Tools makes a station working book; a VPT adds another operator's "
                             "trains.", wraplength=theme.px(body, 520), justify="left").grid(
            row=r + 1, column=0, columnspan=2, sticky="w")
        ok = ttk.Button(body, text="Close", command=win.destroy)
        ok.grid(row=r + 2, column=0, columnspan=2, sticky="e", pady=(14, 0))
        for seq in ("<Escape>", "<Return>"):
            win.bind(seq, lambda _e: win.destroy())
        place_over(win, self)
        win.deiconify()
        ok.focus_set()
        self.shortcuts_win = win

    def _raise_open(self, attr: str) -> bool:
        """The small window kept in `attr`, brought to the front if it is still open (True)."""
        win = getattr(self, attr, None)
        try:
            if win is not None and win.winfo_exists():
                win.deiconify()
                win.lift()
                win.focus_set()
                return True
        except tk.TclError:
            pass
        return False

    def open_settings(self, page: str = "General", **kw):
        """The Settings window, on `page`."""
        from rstools.settings_dialog import open_settings
        return open_settings(self, page, **kw)

    def _auto_update_changed(self):
        self.opts.check_updates = self.auto_update_var.get()
        self.save_app_settings()

    def _token(self) -> str:
        return updater.unprotect(self.opts.github_token)

    def check_for_updates(self, release=None):
        """One update window at a time: asking again brings the open one to the front."""
        win = getattr(self, "_update_win", None)
        try:
            if win is not None and win.winfo_exists():
                win.deiconify()
                win.lift()
                win.focus_force()
                return
        except tk.TclError:
            pass
        self._update_win = UpdateDialog(self, __version__, self._token(), release)

    def _startup_update_check(self):
        if not self.opts.check_updates:
            return

        def work():
            try:
                rel = updater.latest_release(self._token())
            except Exception:
                return                              # offline / no access: stay quiet at start-up
            if updater.is_newer(rel.version, __version__):
                self.q.put(("update", rel))
        self.pump.start(work)
        self.pump.kick()

    def refresh_rules_note(self):
        """The header's line saying which TPRs and Section 4 rule set are in use (marked when one needs a look)."""
        from rstools import rules
        try:
            text, stale = rules.in_use()
        except Exception:                    # the rule list could not be read: say nothing rather than fail
            text, stale = "", False
        self.rules_note.configure(text=text, style="Warn.TLabel" if stale else "Small.TLabel")

    def show_rules(self):
        self.open_settings("Rules")

    def rules_reminder(self, start: str):
        """The first time a timetable (from Dec 27) is used: remind to check the latest rules are loaded."""
        from rstools import rules
        try:
            text = rules.new_timetable_reminder(start)
        except Exception:                  # only a reminder: never interrupt the run, but keep the details
            errorlog.write(errorlog.format_exc())
            return
        if text and messagebox.askyesno(f"{APP_NAME} - New timetable", text + "\n\nOpen Settings > Rules now?",
                                        parent=self):
            self.show_rules()

    def open_guide(self):
        """Help > User guide (F1): the guide in the app, at the section for the task chosen on the tab shown
        (IMP-27, IMP-42), else the tab's chapter."""
        from rstools import guide
        from rstools.guide_window import open_guide
        try:
            tab = TAB_NAMES[self.notebook.index("current")]
        except (tk.TclError, IndexError):
            tab = ""
        return open_guide(self, *guide.place_for(tab, self._guide_task(tab)))

    def _guide_task(self, tab: str) -> str:
        """The task chosen on the tab shown ('' for Live View, whose guide is one chapter)."""
        try:
            if tab == "Stock Tools":
                return self.mode.get()
            if tab == "Stats Pack":
                return self.stats_tab.mode.get()
            if tab == "Timing Tools":
                return self.tt_tab.mode.get()
        except (AttributeError, tk.TclError):
            pass
        return ""

    def _about(self):
        """The version, what the app is, and its project page as a link (B10); one window only."""
        import webbrowser
        if self._raise_open("about_win"):
            return
        win = tk.Toplevel(self, background=self.palette["bg"])
        win.withdraw()
        win.title(f"About {APP_NAME}")
        win.transient(self)
        win.resizable(False, False)
        body = ttk.Frame(win, padding=16)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=f"{APP_NAME} v{__version__}", style="Head.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(body, text="Stock Tools, Stats Pack, Timing Tools and Live View for GTR Train Planning.").grid(
            row=1, column=0, sticky="w", pady=(6, 10))
        url = f"https://github.com/{updater.REPO}"
        link = ttk.Label(body, text=url, style="Link.TLabel", cursor="hand2", takefocus=True)
        link.grid(row=2, column=0, sticky="w")
        for seq in ("<Button-1>", "<space>"):
            link.bind(seq, lambda _e: webbrowser.open(url))
        ok = ttk.Button(body, text="OK", style="Accent.TButton", command=win.destroy)
        ok.grid(row=3, column=0, sticky="e", pady=(14, 0))
        win.bind("<Escape>", lambda _e: win.destroy())
        win.bind("<Return>", lambda _e: win.destroy())
        place_over(win, self)
        win.deiconify()
        ok.focus_set()
        self.about_win = win

    def _open_error_log(self):
        """The log of unexpected errors, to send with a support request: previewed with file paths, user and
        computer names and quoted file contents hidden (each can be shown), then copied or exported."""
        path = errorlog.log_path()
        raw = errorlog.read()
        if not raw.strip():
            messagebox.showinfo(APP_NAME, "No errors have been recorded.\n\nIf one happens, its details are "
                                           f"saved to:\n{path}", parent=self)
            return
        win = tk.Toplevel(self, background=self.palette["bg"])     # no light strips in dark mode
        win.title(f"{APP_NAME} - Error log")
        win.transient(self)
        hide = {k: tk.BooleanVar(value=True) for k in ("paths", "user", "content")}
        ticks = ttk.Frame(win, padding=(10, 8, 10, 0))
        ticks.grid(row=0, column=0, columnspan=2, sticky="ew")
        for i, (key, label) in enumerate((("paths", "Hide file paths"), ("user", "Hide user and computer names"),
                                          ("content", "Hide text quoted from files"))):
            ttk.Checkbutton(ticks, text=label, variable=hide[key], command=lambda: show()).grid(
                row=0, column=i, sticky="w", padx=(0, 14))
        ttk.Label(ticks, text="Only what is shown here is copied or exported. The log never holds the contents of "
                              "your XML, workbook or PDF files.", style="Small.TLabel").grid(
            row=1, column=0, columnspan=3, sticky="w", pady=(4, 0))
        box = tk.Text(win, wrap="none", width=110, height=30, relief="flat", padx=10, pady=8, font="TkFixedFont",
                      background=self.palette["field"], foreground=self.palette["fg"])
        sb = ttk.Scrollbar(win, orient="vertical", command=box.yview)
        box.configure(yscrollcommand=sb.set)
        box.grid(row=1, column=0, sticky="nsew", padx=(10, 0), pady=6)
        sb.grid(row=1, column=1, sticky="ns", pady=6)

        def shown() -> str:
            return errorlog.redact(raw, **{k: v.get() for k, v in hide.items()})

        def show():
            box.configure(state="normal")
            box.delete("1.0", "end")
            box.insert("1.0", shown())
            box.configure(state="disabled")
            box.see("end")

        def copy():
            self.clipboard_clear()
            self.clipboard_append(shown())

        def export():
            folder = filedialog.askdirectory(parent=win, title="Save the error log in",
                                             initialdir=self.opts.output_dir or None) or ""
            if not folder:
                return
            try:
                saved = errorlog.export(shown(), folder)
            except OSError as exc:
                messagebox.showerror(APP_NAME, f"The error log could not be saved:\n{exc}", parent=win)
                return
            messagebox.showinfo(APP_NAME, f"Saved:\n{saved}", parent=win)

        def clear():
            if messagebox.askyesno(APP_NAME, "Delete every entry in the error log?", parent=win):
                errorlog.clear()
                win.destroy()

        bar = ttk.Frame(win, padding=(10, 0, 10, 10))
        bar.grid(row=2, column=0, columnspan=2, sticky="ew")
        ttk.Button(bar, text="Export...", command=export).grid(row=0, column=0)
        ttk.Button(bar, text="Copy", command=copy).grid(row=0, column=1, padx=6)
        ttk.Button(bar, text="Open log folder", command=lambda: _open_path(os.path.dirname(path))).grid(row=0,
                                                                                                     column=2)
        ttk.Button(bar, text="Clear log", command=clear).grid(row=0, column=3, padx=6)
        ttk.Button(bar, text="Close", command=win.destroy).grid(row=0, column=4)
        win.columnconfigure(0, weight=1)
        win.rowconfigure(1, weight=1)
        win.bind("<Escape>", lambda _e: win.destroy())
        show()
        place_over(win, self)
        self._error_log_win = win

    def _measure_drawing(self):
        """Help > Measure drawing speed...: times changing tool and drawing each page on this PC (gui_timing) and
        shows the table, to copy into a support request."""
        from . import gui_timing
        if getattr(self, "_measuring", False):     # BUG-4: chosen again while it runs (it handles events)
            return
        if self.running or any(t.running for t in self.built_tabs()):
            messagebox.showinfo(APP_NAME, "A run is in progress. Wait for it to finish (or stop it), then "
                                          "measure the drawing speed.",
                                parent=self)
            return
        if not messagebox.askokcancel(
                APP_NAME, "The app will change tools by itself for about half a minute to time how long this PC "
                "takes to draw each page.\n\nLeave the mouse and keyboard alone until the results show.",
                parent=self):
            return
        self.configure(cursor="watch")
        self._measuring = True
        try:
            text = gui_timing.measure(self)
        except Exception:
            if not self._still_open():             # closed while measuring: nothing went wrong, nothing to say
                return
            errorlog.write("Measuring the drawing speed:\n" + errorlog.format_exc())
            messagebox.showerror(APP_NAME, "The drawing speed could not be measured. The details are in "
                                 "Help > Error log...", parent=self)
            return
        finally:
            self._measuring = False
            if self._still_open():
                self.configure(cursor="")
        if self._still_open():
            self._show_timing(text)

    def _still_open(self) -> bool:
        try:
            return bool(self.winfo_exists())
        except tk.TclError:                         # the whole window has been closed
            return False

    def _show_timing(self, text: str):
        win = tk.Toplevel(self, background=self.palette["bg"])
        win.title(f"{APP_NAME} - Drawing speed")
        win.transient(self)
        lines = text.splitlines()
        box = tk.Text(win, wrap="none", width=min(140, max(60, max(map(len, lines)) + 2)), height=len(lines) + 1,
                      relief="flat", padx=10, pady=8, font="TkFixedFont",
                      background=self.palette["field"], foreground=self.palette["fg"])
        hsb = ttk.Scrollbar(win, orient="horizontal", command=box.xview)
        box.configure(xscrollcommand=hsb.set)
        box.insert("1.0", text)
        box.configure(state="disabled")
        box.grid(row=0, column=0, sticky="nsew")
        hsb.grid(row=1, column=0, sticky="ew")

        def copy():
            self.clipboard_clear()
            self.clipboard_append(text)

        bar = theme.Frame(win)
        bar.grid(row=2, column=0, pady=6)
        ttk.Button(bar, text="Copy", command=copy).grid(row=0, column=0, padx=6)
        ttk.Button(bar, text="Close", command=win.destroy).grid(row=0, column=1, padx=6)
        win.columnconfigure(0, weight=1)
        win.rowconfigure(0, weight=1)
        win.bind("<Escape>", lambda _e: win.destroy())
        place_over(win, self)
        return win

    def _licences(self):
        """The open-source software the app is built with, and its licences (shipped with the app)."""
        try:
            with open(os.path.join(ASSETS, "THIRD_PARTY_NOTICES.txt"), encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            text = "The licence notices could not be found. See the project page on GitHub."
        win = tk.Toplevel(self, background=self.palette["bg"])     # no light strips in dark mode
        win.title(f"{APP_NAME} - Third-party software and licences")
        win.transient(self)
        # the notices are laid out line by line already: wrapped again by the box they broke raggedly (UI-9)
        box = tk.Text(win, wrap="none", width=112, height=34, relief="flat", padx=10, pady=8,
                      background=self.palette["field"], foreground=self.palette["fg"])
        sb = ttk.Scrollbar(win, orient="vertical", command=box.yview)
        hsb = ttk.Scrollbar(win, orient="horizontal", command=box.xview)
        box.configure(yscrollcommand=sb.set, xscrollcommand=hsb.set)
        box.insert("1.0", text)
        box.configure(state="disabled")
        box.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        ttk.Button(win, text="Close", command=win.destroy).grid(row=2, column=0, columnspan=2, pady=6)
        win.columnconfigure(0, weight=1)
        win.rowconfigure(0, weight=1)
        win.bind("<Escape>", lambda _e: win.destroy())
        place_over(win, self)
