"""'Live View' tab: any comparison in the app, browsed train by train inside the window.

Pick a comparison and its files, press Compare or Check (F5): every train (or stats row) is listed on the left
and the selected one is shown side by side on the right, differences coloured and described. With
'Refresh when a file is saved' ticked, the files are watched: saving either one (e.g. after fixing a
time in Excel) re-runs the comparison within a couple of seconds, keeps the train selected, and
marks the trains that changed since the last refresh.
"""
from __future__ import annotations

import os
import queue
import time
import tkinter as tk
from typing import Any, Dict, List, Tuple
from tkinter import ttk, filedialog, messagebox

from rstools import errorlog, icons
from rstools.notify import failed_box
from rstools.widgets import FAILED, box_of, drop_cue
from rstools.naming import file_label, plural

from .tab_review import ReviewMixin
from . import watch
from .listing import detail_width
from .model import DIFF_STATES, view
from .specs import *  # noqa: F401,F403  (the public names of specs are kept here too)
from .specs import (CHECK_MODES, DROP_EXTS, EMPTY_HINT, FILES, OPTIONAL, PASSENGER_MODES, POLL_MS, PREFERRED, READY,
                    STATS_MODES, run_label, TITLE, UNPAIRED_MODES, _TYPE_NAMES, _join, _split)


class LiveTab(ReviewMixin):
    """The Live View tab: the task and its files, running the comparison, watching the files and exporting (the
    layout, the route and track map, and the list and details are its mixins)."""

    def __init__(self, master, app):
        for _step in self.init_steps(master, app):
            pass

    def init_steps(self, master, app):
        """Build the tab, pausing (yield) between its parts: just after start-up the app builds it a part at a time
        between other events, so the window answers at once (gui.App._make_rest)."""
        super().__init__(master, padding=(12, 8, 12, 10))
        self.app = app
        from rstools.cancel import StopQueue
        self.q: StopQueue = StopQueue()
        self.running = False
        self.result = None
        self.raw = None                 # the comparison as computed; self.result is it as shown (toggles)
        self.items = {}                 # key -> LiveItem
        self.fresh = set()              # keys changed by the last refresh
        self.watch = {}                 # path -> (mtime, size) when last compared
        self._pending_change = None     # (path, mtime, size) seen changing, waiting to settle
        self._started = 0.0
        self._dnd = ""
        self._days_known = set()
        self.confirmed: Dict[str, str] = {}      # key -> fingerprint when ticked as confirmed (see progress.py)
        self.reopened: set = set()               # confirmed, then changed by a refresh: the tick was taken off
        self._progress_for = ""                  # the comparison the confirmations belong to
        self._ticks_for: Tuple[str, Dict[str, List[str]]] = ("", {})   # (task, files) the ticks are saved under
        self._save_loaded = False                # ticks loaded from a file: saved once their comparison is shown
        self._autosave_after = None
        from .progress import Saver
        self._saver = Saver()                    # every save written in order, one at a time
        self._mode_now = ""
        self._again = False                      # an option changed during a refresh: refresh once more after it
        yield from self._build_steps()
        yield
        self._mode_changed()
        self.bind("<Map>", lambda _e: self._borrow_files(), add="+")    # the tab shown: the files just used (C7)
        app.pump.add(self.q, self._poll, lambda: self.running)
        self._watch_id = None                # the saved-file check runs only while there is something to watch

    # ------------------------------------------------------------------ mode and files
    def mode(self) -> str:
        return self.mode_box.picked() or "cwn"          # a group heading counts as its first task

    def _task_picked(self):
        """A task chosen in the list: only a different task clears what is shown (a heading picks its group's
        first task)."""
        mode = self.mode()
        self.mode_box.show(mode)
        if mode != self._mode_now:
            self._mode_changed()

    def _mode_changed(self):
        from rstools.widgets import close_popups
        close_popups()                          # lists and tips of the last task's boxes
        mode = self._mode_now = self.mode()
        try:
            self.app.opts.live_mode = mode
        except AttributeError:
            pass
        run = run_label(self.mode_box.label_of(mode))      # the run button says what the task does
        if str(self.run_btn.cget("text")) != run:
            self.run_btn.configure(text=run)
            icons.refresh_button(self.run_btn)
        spec = FILES[mode]
        shown = {k for k, *_ in spec}
        for key, (lab, box, btn) in self.rows.items():
            if key in shown:
                r = next(i for i, s in enumerate(spec) if s[0] == key)
                lab.configure(text=spec[r][1])
                lab.grid(row=r + 1, column=0, sticky="w", pady=1)          # (row 0: the task)
                box.grid(row=r + 1, column=1, sticky="ew", padx=4, pady=1)
                btn.grid(row=r + 1, column=2, pady=1)
                many = spec[r][3]
                btn.configure(text="Add..." if many else "Browse...")       # several prints: each adds to the list
                icons.refresh_button(btn)
                if many:
                    self.clear_btns[key].grid(row=r + 1, column=3, padx=(4, 0), pady=1)
                else:
                    self.clear_btns[key].grid_remove()
                exts = spec[r][2]
                if self.vars[key].get() and not all(p.lower().endswith(exts) for p in _split(self.vars[key].get())):
                    self.vars[key].set("")
            else:
                lab.grid_remove()
                box.grid_remove()
                btn.grid_remove()
                self.clear_btns[key].grid_remove()
        for key, *_s in spec:                       # the Tab key follows the rows in the order shown
            for w in (*self.rows[key], self.clear_btns[key]):
                w.lift()
        for w in (self.days_label, self.days_frame, self.ctl_frame, self.opts_frame):    # ... then the rest
            w.lift()
            if w in (self.days_label, self.days_frame):
                (w.grid if mode == "cwn" else w.grid_remove)()
        (self.pax_cb.grid if mode in PASSENGER_MODES else self.pax_cb.grid_remove)()
        for cb in (self.hdr_cb, self.tim_cb):
            (cb.grid if mode in CHECK_MODES else cb.grid_remove)()
        paired = mode not in UNPAIRED_MODES          # C6: no pairing options where nothing is paired ...
        for cb in (self.ignore_cb, self.check_cb):
            (cb.grid if paired else cb.grid_remove)()
        any_opt = paired or mode in PASSENGER_MODES or mode in CHECK_MODES
        (self.opts_frame.grid if any_opt else self.opts_frame.grid_remove)()     # ... and no blank row left
        self._clear()
        self._borrow_files()

    def _files_elsewhere(self, mode: str) -> Dict[str, str]:
        """The files of the same check on Stock Tools or Timing Tools (box key -> text), for a task whose boxes
        here are empty (UI audit C7). Only tabs already built are asked (nothing is built for it)."""
        app = self.app
        try:
            if mode == "cwn" and app.mode.get() == "compare":
                return {"a": app.orig.get(), "b": app.upd.get()}
            tt = app.__dict__.get("_made", {}).get("timing")
            if tt is None:
                return {}
            if mode == "associations":
                return {"a": tt.as_vars["base"].get(), "xa": tt.as_vars["xml"].get(), "xb": tt.as_vars["vpt"].get()}
            if mode == "s4check":
                v = tt.s4_vars
                return {"xa": v["xml"].get(), "a": v["pdf"].get(), "xb": v["vpt"].get(), "tb": v["others"].get()}
            if mode == tt._cmp_mode():
                return {"a": tt.vars["a"].get(), "b": tt.vars["b"].get()}
        except (AttributeError, KeyError, tk.TclError):
            pass
        return {}

    def _borrow_files(self):
        """Fill this task's boxes, when they are all empty, with the files the same check last used on another tab
        (the boxes' own file types still apply). Nothing is compared until Compare is pressed."""
        if self.running:
            return
        mode = self.mode()
        keys = [k for k, *_s in FILES[mode]]
        if any(self.vars[k].get().strip() for k in keys):
            return
        exts = {k: e for k, _l, e, _m in FILES[mode]}
        for key, text in self._files_elsewhere(mode).items():
            paths = _split(text or "")
            if key in exts and paths and all(p.lower().endswith(exts[key]) for p in paths):
                self.vars[key].set(text)

    def _files_changed(self):
        self._days_known = set()
        self.watch = {}
        for cb in self.day_cbs:
            cb.state(["disabled"])

    def _browse(self, key):
        mode = self.mode()
        _k, label, exts, many = next(s for s in FILES[mode] if s[0] == key)
        if (mode, key) in PREFERRED:
            from rstools.dropping import filetypes
            by_name: Dict[str, List[str]] = {}
            for e in exts:
                by_name.setdefault(_TYPE_NAMES.get(e, e), []).append(e)
            types = filetypes(*[(name, *es) for name, es in by_name.items()])
        else:
            kinds = " or ".join(dict.fromkeys(_TYPE_NAMES.get(e, e) for e in exts))
            types = [(kinds + " files", " ".join("*" + e for e in exts)), ("All files", "*.*")]
        chosen: Any
        kw: Dict[str, Any] = dict(parent=self, title="Choose the " + file_label(label), filetypes=types)
        start = os.path.dirname(self.vars[key].get().split(";")[0].strip().strip('"')) or self._last_folder()
        if start and os.path.isdir(start):
            kw["initialdir"] = start
        if many:                                      # added to the files already in the box
            chosen = filedialog.askopenfilenames(**kw)
            if chosen:
                self.vars[key].set(_join(self.vars[key].get(), (os.path.normpath(p) for p in chosen)))
                self._remember_folder(chosen[0])
        else:
            chosen = filedialog.askopenfilename(**kw)
            if chosen:
                self.vars[key].set(os.path.normpath(chosen))
                self._remember_folder(chosen)

    def _last_folder(self) -> str:
        return getattr(self.app.opts, "live_folder", "") or ""

    def _remember_folder(self, path: str):
        try:
            self.app.opts.live_folder = os.path.dirname(os.path.normpath(path))
        except AttributeError:
            pass

    def enable_drag_and_drop(self, dnd_files: str):
        self._dnd = dnd_files
        self._add_drop_target(self)

    def _add_drop_target(self, widget):
        if not self._dnd or isinstance(widget, (tk.Text, ttk.Treeview)):
            return
        box = box_of(widget)
        key = next((k for k, row in self.rows.items() if box in row), None)          # a box's whole row
        try:
            widget.drop_target_register(self._dnd)
            widget.dnd_bind("<<Drop>>", lambda e, k=key: self._on_drop(e, k))
        except (tk.TclError, AttributeError):
            return
        drop_cue(widget, self.rows.get(key) if key else None)
        for child in widget.winfo_children():
            self._add_drop_target(child)

    def _on_drop(self, event, key=None):
        paths = [os.path.normpath(p) for p in self.tk.splitlist(event.data) if os.path.isfile(p)]
        self.place_files(paths, key)
        return event.action

    def place_files(self, paths, key=None):
        """Dropped on a box: the files go in that box (a box taking several train prints adds them all).
        Dropped anywhere else: they fill this comparison's boxes in order, each by its file type."""
        spec = FILES[self.mode()]
        target = next((s for s in spec if s[0] == key), None)
        if target is not None:
            _k, label, exts, many = target
            fits = [p for p in paths if p.lower().endswith(exts)]
            if fits:
                self.vars[key].set(_join(self.vars[key].get(), fits) if many else fits[0])
                if not many and len(fits) > 1:
                    self.status.configure(text=f"{label.rstrip(':')} takes one file - the first was used.")
                return
            messagebox.showwarning(TITLE, f"The {file_label(label)} box takes {' / '.join(exts)} files.",
                                   parent=self)
            return
        from rstools.dropping import Slot, route_drop
        mode = self.mode()
        slots = [Slot(self.vars[k], lambda p, e=DROP_EXTS.get((mode, k), exts): p.lower().endswith(e),  # type: ignore[misc]  # noqa: B008
                      multi=many) for k, _l, exts, many in spec]
        _placed, left = route_drop(paths, slots, join=lambda fs: _join("", fs))
        if left:
            self.status.configure(text=f"{plural(len(left), 'file')} did not fit a box for this task and "
                                       + ("was" if len(left) == 1 else "were") + " left out.")

    def _files(self):
        out = {}
        mode = self.mode()
        for key, label, exts, many in FILES[mode]:
            paths = _split(self.vars[key].get())
            what = file_label(label)
            if not paths and (mode, key) in OPTIONAL:
                continue
            if not paths:
                raise ValueError(f"Choose the {what}.")
            if not many and len(paths) > 1:
                raise ValueError(f"Choose one file for the {what}.")
            for p in paths:
                if not os.path.isfile(p):
                    raise ValueError(f"This file could not be found:\n{p}")
                if not p.lower().endswith(exts):
                    raise ValueError(f"The {what} should be a {' / '.join(exts)} file:\n{p}")
            out[key] = paths
        return out

    # ------------------------------------------------------------------ saved comparisons
    def get_state(self) -> dict:
        keys = [k for k, *_r in FILES[self.mode()]]
        return {"mode": self.mode(), "files": {k: self.vars[k].get() for k in keys}, "auto": self.auto_var.get(),
                "ignore_source_only": self.ignore_var.get(), "check": self.check_var.get(),
                "passenger_only": self.pax_var.get(), "check_header": self.hdr_var.get(),
                "check_timing": self.tim_var.get()}

    def set_state(self, s: dict):
        if s.get("mode") in self.mode_names:
            self.mode_box.show(s["mode"])
            self._mode_changed()
        for k, v in (s.get("files") or {}).items():
            if k in self.vars and isinstance(v, str):
                self.vars[k].set(v)
        self.auto_var.set(bool(s.get("auto", True)))
        self.ignore_var.set(bool(s.get("ignore_source_only", False)))
        self.check_var.set(bool(s.get("check", True)))
        if isinstance(s.get("passenger_only"), bool):
            self.pax_var.set(s["passenger_only"])
        self.hdr_var.set(s.get("check_header") is not False)
        self.tim_var.set(s.get("check_timing") is not False)
        self._view_changed()

    @staticmethod
    def files_in_state(s: dict) -> list:
        return [p for v in (s.get("files") or {}).values() for p in _split(v)]

    # ------------------------------------------------------------------ days (CWN)
    def _days(self):
        if self.mode() != "cwn" or not self._days_known:
            return None
        ticked = {i for i, v in enumerate(self.day_vars) if v.get()} & self._days_known
        return None if ticked == self._days_known else sorted(ticked)

    def _pick_days(self, test):
        if not self._days_known:
            return
        for i, var in enumerate(self.day_vars):
            var.set(i in self._days_known and test(i))
        self._days_changed()

    def _days_changed(self):
        if self._days_known and not any(v.get() for i, v in enumerate(self.day_vars) if i in self._days_known):
            return
        if self.result is not None:
            self.run(refresh=True)

    def _learn_days(self, files):
        """Days the CWNs cover (for the day tickboxes), once per pair of files."""
        from cwn_compare.days import days_of_files
        return days_of_files(files[key][0] for key in ("a", "b"))

    def stop(self):
        if self._autosave_after:                      # closing: save the confirmations now
            try:
                self.after_cancel(self._autosave_after)
            except tk.TclError:
                pass
            self._autosave()
        self._saver.close()                           # the saves still being written finish first
        if hasattr(self, "route_pane"):
            self.route_pane.stop()
        for job in (self._watch_id, getattr(self, "_search_after", None)):
            if not job:
                continue
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass

    def run(self, refresh: bool = False):
        if self.running:
            if refresh:
                self._again = True               # compared again with the new option once this run ends
            return
        try:
            files = self._files()
        except ValueError as exc:
            if not refresh:
                messagebox.showwarning(TITLE, str(exc), parent=self)
            return
        mode = self.mode()
        if not refresh:
            for key, paths in files.items():
                self.app.add_recent(f"live_{key}", *paths[:1])
        self.running = True
        self.run_btn.state(["disabled"])
        self.pop_stop.state(["!disabled"])
        self.progress.begin()
        self.progress.set(0.05)
        self._started = time.monotonic()
        self.status.configure(text="Refreshing..." if refresh else "Comparing...")
        self.app.set_busy(True)
        days = self._days()
        stamps = {p: self._stamp(p) for ps in files.values() for p in ps}
        extra = dict(passenger_only=mode in PASSENGER_MODES and self.pax_var.get(),
                     header=self.hdr_var.get() or mode not in CHECK_MODES,
                     timing=self.tim_var.get() or mode not in CHECK_MODES,
                     loose=self._ignore_spacing())
        tab = getattr(self.app, "stats_tab", None)
        if mode == "capacity":                       # the group / corridor / window chosen on the Stats Pack tab
            extra["seats"] = tab._seat_state() if tab is not None and hasattr(tab, "_seat_state") else {}
        if mode in STATS_MODES and tab is not None and hasattr(tab, "pack_state"):
            extra["pack"] = tab.pack_state()          # its days, operators, fleets, reports and mileage flag
        self.app.pump.start(self._work, mode, files, days, refresh, stamps, extra)
        self.app.pump.kick()

    @staticmethod
    def _stamp(path):
        return watch.stamp(path)

    def _work(self, mode, files, days, refresh, stamps, extra=None):
        from .adapters import compute
        try:
            res = compute(mode, files, days, log=lambda m: self.q.put(("step", m)), **(extra or {}))
            known = self._learn_days(files) if mode == "cwn" and not self._days_known else None
            self.q.put(("done", mode, res, refresh, stamps, known, files))
        except Exception as exc:                  # readable messages from the readers; anything else logged
            from rstools.errors import user_errors
            msg = str(exc) if isinstance(exc, user_errors()) else errorlog.describe(exc)
            self.q.put(("error", msg, refresh, stamps))

    def _ignore_spacing(self) -> bool:
        """Stock Tools' 'Ignore spacing' tick box as it is shown now (not only as last saved by a run)."""
        var = getattr(self.app, "loose_var", None)
        try:
            return bool(var.get()) if var is not None else bool(getattr(self.app.opts, "ignore_spacing", True))
        except Exception:                          # the window is closing
            return bool(getattr(self.app.opts, "ignore_spacing", True))

    def stop_run(self, _event=None):
        """Stop the running task at its next step (Stop button or Esc)."""
        if getattr(self, "running", False) and not self.q.stopping:
            self.q.stop()
            self.stop_btn.state(["disabled"])
            self.pop_stop.state(["disabled"])
            self.status.configure(text="Stopping...")
        return "break"

    def _finished(self):
        self.running = False
        self.run_btn.state(["!disabled"])
        self.pop_stop.state(["disabled"])
        self.app.set_busy(False)
        if self._again:
            self._again = False
            self.after(50, lambda: self.run(refresh=True))

    def _loaded(self, mode, res, refresh, stamps, known, files=None):
        self._finished()
        if mode != self.mode():                     # the task was changed while it ran: not shown
            self.status.configure(text=READY)
            return
        if files and files != self._files_now():   # the files were changed while it ran: not these files' result
            self._clear()
            self.status.configure(text="The files were changed - press F5 to run again.")
            return
        old = {k: it.signature() for k, it in self.items.items()} if refresh else {}
        self._result_files = dict(files or {})       # confirmations are saved against the files compared
        self.raw = res
        paired = self.mode() not in UNPAIRED_MODES       # options not shown for the task are not applied
        self.result = res = view(res, paired and self.ignore_var.get(), self.check_var.get() or not paired)
        self.items = {it.key: it for it in res.items}
        self._restore_progress(mode, files or {})
        self.fresh = {k for k, it in self.items.items() if refresh and old.get(k) != it.signature()}
        self.watch = dict(stamps)
        self._keep_watching()
        if known is not None:
            self._days_known = known
            for i, (cb, var) in enumerate(zip(self.day_cbs, self.day_vars)):
                cb.state(["!disabled"] if i in known else ["disabled"])
                var.set(i in known)
            for b in self.day_btns:
                b.state(["!disabled"] if known else ["disabled"])
            from cwn_compare.days import label
            self.days_note.configure(text=f"The CWNs cover {label(known)}. Untick days to show only trains "
                                          "running on the ticked days.")
        diffs = sum(1 for it in res.items if it.state in DIFF_STATES)
        stamp = time.strftime("%H:%M:%S")
        took = time.monotonic() - self._started
        if refresh:
            self.status.configure(text=f"Refreshed {stamp} ({took:.1f} s): {plural(len(self.fresh), 'item')} "
                                       f"changed since the last refresh; {plural(diffs, 'difference')} in all.")
        else:
            self.status.configure(text=f"Compared {stamp} ({took:.1f} s): {plural(len(res.items), 'item')}, "
                                       f"{diffs:,} with differences."
                                       + (f" {plural(len(res.warnings), 'note')}." if res.warnings else "")
                                       + (f" {len(self.confirmed)} confirmed earlier (restored)." if self.confirmed
                                          else ""))
        cols = list(res.columns)
        seen: List[List[int]] = [[] for _c in cols]     # columns sized to what they hold
        step = max(1, len(res.items) // 400)           # a spread of up to ~400 items is enough to size by
        for it in res.items[::step]:
            for row in it.rows:
                cap = 24 if row.state == "muted" else 200      # long train details (operator name...) may be
                for i, cell in enumerate(row.cells[:len(cols)]):   # cut short rather than widen every column
                    seen[i].append(min(cap, len(str(cell))))
        widths = [detail_width(c, s, last=i == len(cols) - 1) for i, (c, s) in enumerate(zip(cols, seen))]
        names = [f"c{i}" for i in range(len(cols))]
        # the change mark (~ + - ?) is the last value but shown first, so colour is not the only cue (IMP-15)
        self.detail.configure(columns=names + ["mark"], displaycolumns=["mark"] + names)
        self.detail.heading("mark", text="")
        for i, name in enumerate(cols):
            self.detail.heading(f"c{i}", text=name)
        self._detail_chars = widths
        self._size_detail()
        self._fill_list()
        self.export_btn.state(["!disabled"] if res.items else ["disabled"])
        self.filter_box.state(["!disabled", "readonly"])
        self.find_entry.state(["!disabled"])
        if not refresh:
            self.app.notify_done("Live View comparison finished",
                                 f"{plural(len(res.items), 'item')}, {diffs:,} with differences.")

    # ------------------------------------------------------------------ export
    def export(self):
        """Save the trains listed (filter and search applied) and their differences."""
        if not self.items or self.result is None:
            return
        path = filedialog.asksaveasfilename(
            parent=self, title="Export the Live View", defaultextension=".xlsx",
            initialfile=f"Live View {time.strftime('%d-%m-%Y %H%M')}", initialdir=self._export_folder(),
            filetypes=[("Excel workbook", "*.xlsx"), ("PDF", "*.pdf"), ("Word document", "*.docx")],
            confirmoverwrite=False)                     # an existing file is never written over (export_path)
        if not path:
            return
        from rstools.fsutil import NETWORK_REFUSED, is_network_path
        from .export import export_path
        if is_network_path(path):                       # outputs are only ever saved on this PC
            messagebox.showwarning(TITLE, NETWORK_REFUSED, parent=self)
            return
        path = export_path(path)
        items = list(self._visible())
        res, filt, find = self.result, self.filter_box.get(), self.search.get().strip()
        confirmed = set(self.confirmed) & set(self.items)
        self.status.configure(text="Exporting...")

        def work():
            try:
                from .export import export
                export(path, res, items, filt, find, confirmed)
                self.q.put(("exported", path, ""))
            except Exception as exc:
                self.q.put(("exported", path, errorlog.file_problem(exc) or f"The export failed: {exc}"))
        self.app.pump.start(work)
        self.app.pump.kick()

    def _export_folder(self) -> str:
        """The app's output folder (the 'Save to folder' chosen, else Downloads)."""
        from rstools.fsutil import output_folder
        try:
            return output_folder(getattr(self.app.opts, "output_dir", "") or "")
        except Exception:
            return ""

    def clear_inputs(self):
        """Settings > Clear remembered inputs: every file box emptied and the comparison shown cleared; the task and
        the view options kept."""
        for var in self.vars.values():
            var.set("")
        self._clear()

    def _clear(self):
        if getattr(self, "_autosave_after", None):          # ticks made just before: saved, not lost
            self.after_cancel(self._autosave_after)
            self._autosave(background=True)
        self._fill_gen = getattr(self, "_fill_gen", 0) + 1   # a list still being filled stops
        self.result, self.raw, self.items, self.fresh, self.watch = None, None, {}, set(), {}
        self.confirmed, self.reopened, self._progress_for = {}, set(), ""
        self._result_files = {}
        self._ticks_for, self._save_loaded = ("", {}), False
        if hasattr(self, "days_note"):
            self.days_note.configure(text="Days can be picked after Compare.")
        if hasattr(self, "progress_lbl"):
            self.progress_lbl.configure(text="")
        self._days_known = set()
        for cb in (*self.day_cbs, *self.day_btns):
            cb.state(["disabled"])
        self.export_btn.state(["disabled"])
        self.confirm_btn.state(["disabled"])
        for w in (self.filter_box, self.find_entry):         # nothing to filter or find until a comparison
            w.state(["disabled"])
        self.listv.delete(*self.listv.get_children())
        self.detail.delete(*self.detail.get_children())
        self.show_empty(EMPTY_HINT)
        self._set_notes([])
        self.count_lbl.configure(text="")
        if hasattr(self, "route_pane"):
            self.route_pane.show_item(None)
        if not self.running:
            self.status.configure(text=READY)

    def _checks_changed(self):
        self.app.opts.live_check_header = self.hdr_var.get()
        self.app.opts.live_check_timing = self.tim_var.get()
        self.app.save_app_settings()
        if self.result is not None:
            self.run(refresh=True)

    def _pax_changed(self):
        self.app.opts.live_passenger_only = self.pax_var.get()
        self.app.save_app_settings()
        if self.result is not None:
            self.run(refresh=True)

    # ------------------------------------------------------------------ watching the files
    def _watch_files(self):
        """Re-run the comparison when a compared file has been saved (and has stopped changing)."""
        self._watch_id = None
        if not (self.auto_var.get() and self.result is not None and not self.running and self.watch):
            return self._keep_watching()
        paths = list(self.watch)

        def look():                                      # the file times are read by a helper thread
            self.q.put(("stamps", watch.read_stamps(paths)))
        self._watch_id = "looking"                      # no second timer while this look is going
        self.app.pump.start(look)
        self.app.pump.kick()

    def _stamps_read(self, stamps):
        """The file times read by _watch_files: compare again once a changed file has stopped changing."""
        self._watch_id = None
        try:
            if self.auto_var.get() and self.result is not None and not self.running and self.watch:
                due, self._pending_change = watch.settled(self.watch, stamps, self._pending_change)
                if due:
                    self.run(refresh=True)              # unchanged since the last check: the save is complete
        finally:
            self._keep_watching()

    def _keep_watching(self):
        """Look for saved files every POLL_MS while a comparison is shown with 'Refresh when a file is saved'
        ticked; otherwise no timer runs."""
        if self._watch_id is None and self.auto_var.get() and self.result is not None and self.watch:
            self._watch_id = self.after(POLL_MS, self._watch_files)

    def _poll(self):
        try:
            while True:
                item = self.q.get_nowait()
                if item[0] == "stamps":                  # file times read for 'Refresh when a file is saved'
                    self._stamps_read(item[1])
                elif item[0] == "step":                  # each step read or compared moves the bar on
                    self.progress.set(self.progress.value + (0.9 - self.progress.value) * 0.3)
                elif item[0] == "done":
                    self.progress.finish()
                    self._loaded(*item[1:])
                elif item[0] == "exported":
                    _k, path, err = item
                    if err:
                        self.status.configure(text=err)
                        messagebox.showerror(TITLE, err, parent=self)
                    else:
                        from rstools.fsutil import excel_warning
                        warn = excel_warning([path])
                        self.status.configure(text=f"Exported to {path}")
                        if warn:
                            messagebox.showwarning(TITLE, warn, parent=self)
                        self.app.open_outputs([path])
                elif item[0] == "stopped":
                    self._again = False
                    self._finished()
                    self.progress.finish(False)
                    self.status.configure(text="Stopped")
                elif item[0] == "error":
                    _k, msg, refresh, stamps = item
                    self._finished()
                    if refresh:                          # e.g. a file saved while half-written: try later
                        self.watch.update(stamps)
                        self._keep_watching()
                        first = (msg.splitlines() or ["Failed"])[0]
                        self.status.configure(text=f"Refresh failed at {time.strftime('%H:%M:%S')}: {first} - "
                                                   "will try again when the file is saved.")
                    else:
                        self.status.configure(text=FAILED)
                        self.app.notify_done("Live View failed", (msg.splitlines() or ["Failed"])[0], False)
                        if self.window is not None and self.window.out:     # seen over its own window, not in
                            messagebox.showerror(TITLE, msg[:1500], parent=self.window.holder)  # the main one's bar
                        else:
                            failed_box(self.app, TITLE, msg, parent=self)
        except queue.Empty:
            pass


