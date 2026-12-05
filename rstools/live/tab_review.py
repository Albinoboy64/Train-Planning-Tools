"""The Live View tab's list and details: filtering and searching, showing a train, stepping between differences and
confirming trains, with their progress saved (a mixin of `gui_tab.LiveTab`)."""
from __future__ import annotations

import time
from typing import Any, Dict, List
from tkinter import filedialog, messagebox

from rstools.naming import plural
from rstools.widgets import restripe, stripe_tag

from .tab_map import MapMixin
from . import listing
from .model import CHANGED, SAME, marked, view
from .specs import (DIFF_FILTERS, EMPTY_HINT, FILES, LIST_BATCH, MAX_LIST, SEP, TICK, TITLE, _split)



class ReviewMixin(MapMixin):
    # ------------------------------------------------------------------ list and detail
    def _search_soon(self):
        if self._search_after:
            self.after_cancel(self._search_after)
        self._search_after = self.after(250, self._fill_list)

    def _view_changed(self):
        """A toggle changed: show the same comparison again with it (no need to read the files again)."""
        if not self.check_var.get() and self.filter_box.get() == "Differences only":
            self.filter_box.set("All")                 # paired trains are what is checked by eye
        elif self.check_var.get() and self.filter_box.get() == "Paired (check by eye)":
            self.filter_box.set("Differences only")
        if self.raw is None:
            return
        self.result = view(self.raw, self.ignore_var.get(), self.check_var.get())
        self.items = {it.key: it for it in self.result.items}
        self.fresh &= set(self.items)
        self._fill_list()

    def _visible(self):
        return listing.visible(self.items.values(), self.filter_box.get(), self.search.get(), self.fresh,
                               self.confirmed, self.reopened)

    def _fill_list(self):
        """List the trains for the filter and search. The first rows go in at once; a long list goes on in
        batches between events, so the window keeps responding (a newer fill replaces one still going)."""
        self._search_after = None
        keep = self.listv.selection()
        self._fill_gen = getattr(self, "_fill_gen", 0) + 1
        self.listv.delete(*self.listv.get_children())
        rows: List[Any]
        rows, total = [], 0
        for it in self._visible():
            total += 1
            if len(rows) < MAX_LIST:
                rows.append(it)
        extra = f" (first {MAX_LIST:,} shown - search to narrow)" if total > len(rows) else ""
        self.count_lbl.configure(text=f"{total:,} shown of {len(self.items):,}{extra}")
        self._progress_text()
        want = keep[0] if keep and any(it.key == keep[0] for it in rows) else None
        self._insert_rows(rows, 0, self._fill_gen, want)

    def _insert_rows(self, rows, start: int, gen: int, want):
        if gen != self._fill_gen or not self.winfo_exists():
            return                                       # a newer fill has started
        end = min(start + LIST_BATCH, len(rows))
        for at, it in enumerate(rows[start:end], start):
            tags = (it.state,) + (("fresh",) if it.key in self.fresh else ()) + stripe_tag(at)
            self.listv.insert("", "end", iid=it.key, values=(self._tick(it.key), it.group,
                                                             ("* " if it.key in self.fresh else "") + it.label,
                                                             it.status), tags=tags, image=self.mark_for(it.state))
        last = end >= len(rows)
        if start == 0 or last:
            target = want if want and self.listv.exists(want) else None
            if start == 0 and target is None and want is None:
                kids = self.listv.get_children()
                target = kids[0] if kids else None
            if target and not (start > 0 and self.listv.selection()):
                self.listv.selection_set(target)
                self.listv.see(target)
            elif start == 0 and not rows:
                self.detail.delete(*self.detail.get_children())
                self.show_empty("Nothing to show" if self.items else EMPTY_HINT)
                self._set_notes([])
                self._confirm_label()                    # nothing to confirm
        if not last:
            self.after(1, lambda: self._insert_rows(rows, end, gen, want))

    # ------------------------------------------------------------------ confirmations (manual checking)
    def _tick(self, key: str) -> str:
        return listing.tick(key, self.confirmed, self.reopened)

    def _progress_text(self):
        self.progress_lbl.configure(text=listing.progress_text(self.items, self.confirmed, self.reopened))

    def _list_click(self, event):
        if self.listv.identify_column(event.x) == "#1" and self.listv.identify_region(event.x, event.y) == "cell":
            row = self.listv.identify_row(event.y)
            if row:
                self.toggle_confirmed(row)

    def toggle_confirmed(self, key: str = ""):
        """Tick (or untick) a train as confirmed: the selected one, or `key`."""
        from .progress import fingerprint
        if not key:
            sel = self.listv.selection()
            key = sel[0] if sel else ""
        it = self.items.get(key)
        if it is None:
            return
        if key in self.confirmed:
            del self.confirmed[key]
        else:
            self.confirmed[key] = fingerprint(it)
            self.reopened.discard(key)
        if self.listv.exists(key):
            self.listv.set(key, "ok", self._tick(key))
        self._progress_text()
        self._confirm_label()
        self._autosave_soon()

    def _confirm_label(self):
        """'Confirm' for a train not yet confirmed, 'Unconfirm' for one that is."""
        sel = self.listv.selection()
        done = bool(sel) and sel[0] in self.confirmed
        self.confirm_btn.configure(text="Unconfirm (Space)" if done else f"{TICK} Confirm (Space)")
        self.confirm_btn.state(["!disabled"] if sel and sel[0] in self.items else ["disabled"])   # a train picked

    def _files_now(self) -> Dict[str, List[str]]:
        return {k: _split(self.vars[k].get()) for k, *_r in FILES[self.mode()] if _split(self.vars[k].get())}

    def _restore_progress(self, mode: str, files: Dict[str, List[str]]):
        """After a comparison: the confirmations for these files (restored from the automatic save the first time),
        checked against what is shown now."""
        from .progress import comparison_id, load_auto, reconcile
        ident = comparison_id(mode, files) if files else ""
        self._ticks_for = (mode, dict(files))
        if self._save_loaded and ident == self._progress_for:     # progress loaded from a file: kept for these
            self._save_loaded = False
            self._autosave_soon()
        if ident != self._progress_for:
            self._progress_for = ident
            saved = load_auto(mode, files) if files else None
            self.confirmed = dict(saved["confirmed"]) if saved else {}
            self.reopened = set(saved["changed"]) if saved else set()
        kept, changed = reconcile(self.confirmed, self.items.values())
        if changed:
            self.confirmed = kept
            self.reopened |= changed
            self._autosave_soon()

    def _autosave_soon(self):
        if self._autosave_after:
            self.after_cancel(self._autosave_after)
        self._autosave_after = self.after(800, lambda: self._autosave(background=True))

    def _autosave(self, background: bool = False):
        """Save the confirmations for these files. On the timer the file is written by a helper thread, so a
        slow drive never holds up the window."""
        from .progress import autosave_path
        self._autosave_after = None
        mode, files = self._ticks_for           # the comparison the ticks belong to, not the task now chosen
        if files and self.items:
            args = (autosave_path(mode, files), mode, files, dict(self.confirmed), self.get_state(),
                    set(self.reopened))
            self._saver.save(*args, wait=not background)

    def save_progress(self):
        """Save the files, options and confirmations to a file (to carry on later or pass to a colleague)."""
        from .progress import save
        if not self.items:
            messagebox.showinfo(TITLE, "Compare first, then save your progress.", parent=self)
            return
        path = filedialog.asksaveasfilename(parent=self, title="Save Live View progress", defaultextension=".json",
                                            initialfile=f"Live View progress {time.strftime('%d-%m-%Y %H%M')}",
                                            filetypes=[("Live View progress", "*.json")])
        if not path:
            return
        from rstools.fsutil import is_network_path, NETWORK_REFUSED
        if is_network_path(path):
            messagebox.showwarning(TITLE, NETWORK_REFUSED, parent=self)
            return
        if save(path, self.mode(), self._files_now(), self.confirmed, self.get_state(), self.reopened):
            self.status.configure(text=f"Progress saved: {path}")
        else:
            messagebox.showerror(TITLE, f"The progress could not be saved to:\n{path}\n\n"
                                        "Check the folder exists and you can save there, "
                                        "or choose another folder.", parent=self)

    def load_progress(self):
        """Load saved progress: the same files and options, compared again, with the confirmations restored."""
        from .progress import comparison_id, load
        if self.running:
            messagebox.showinfo(TITLE, "A run is in progress. Wait for it to finish (or stop it), then load "
                                       "the progress.",
                                parent=self)
            return
        path = filedialog.askopenfilename(parent=self, title="Load Live View progress",
                                          filetypes=[("Live View progress", "*.json"), ("All files", "*.*")])
        if not path:
            return
        try:
            data = load(path)
        except ValueError as exc:
            messagebox.showerror(TITLE, str(exc), parent=self)
            return
        self._clear()                           # the ticks shown now are saved for their own comparison first
        state = dict(data["state"])
        state.setdefault("mode", data["mode"])
        state["files"] = {k: SEP.join(v) for k, v in data["files"].items()}
        self.set_state(state)
        self.confirmed, self.reopened = dict(data["confirmed"]), set(data["changed"])
        self._progress_for = comparison_id(self.mode(), self._files_now())
        self._save_loaded = True                # saved once their comparison is shown (never under another's id)
        self.status.configure(text=f"Progress loaded ({len(self.confirmed)} confirmed, saved {data['saved']}).")
        self.run()

    def _show_selected(self):
        sel = self.listv.selection()
        it = self.items.get(sel[0]) if sel else None
        self.detail.delete(*self.detail.get_children())
        if it is None:
            return
        width = self.right.winfo_width()            # wrapped at the pane's width (UI-8)
        self.show_empty("")
        self.head.configure(text=f"{it.label} ({it.group}): {it.status}", style="Head.TLabel",
                            **({"wraplength": width - 16} if width > 216 else {}))
        self._rows, self._details_iid = {}, ""
        only = self.changed_only.get()
        shown = [r for r in it.rows if not only or r.state not in (SAME, "muted")]
        details = [r for r in it.rows if r.group == "details"]
        if details and (not only or any(r in shown for r in details)):
            # train prints: the train's details under one heading
            self._details_iid = self.detail.insert("", "end", values=self._details_label(details),
                                                   open=self._details_open(), tags=self._details_tags(details))
        width = len(self.result.columns) if self.result else 0
        for row in shown:
            parent = self._details_iid if row.group == "details" else ""
            iid = self.detail.insert(parent, "end", values=marked(row.cells, width, row.state),
                                     tags=(row.state,) if row.state != SAME else ())
            self._rows[iid] = row
        if only and it.rows and not shown:
            self.detail.insert("", "end", values=marked(["(every row is the same on both sides)"], width, SAME),
                               tags=("muted",))
        restripe(self.detail)
        # the status is in the list and the heading already: the notes box keeps only what they don't say (C5)
        notes = [n for n in (it.notes or []) if n.strip() != it.status.strip()]
        self._item_notes = notes or (["No differences."] if it.state == SAME else [])
        self._set_notes(self._item_notes)
        if self.route_var.get():
            self.route_pane.show_item(it)

    # ------------------------------------------------------------------ train details (fold) and picked rows
    def _details_open(self) -> bool:
        return bool(getattr(self.app.opts, "live_details_open", False))

    def _fit(self, options, column: str) -> str:
        """The first of `options` that fits the column (the last, shortest one if none does)."""
        from tkinter import font
        f = font.nametofont("AppBold" if "AppBold" in font.names(self) else "TkDefaultFont", self)
        room = int(self.detail.column(column, "width")) - 2 * self._char_width()
        return next((t for t in options if f.measure(t) <= room), options[-1])

    def _details_label(self, details):
        differ = sum(1 for r in details if r.state not in (SAME, "muted"))
        arrow = "▼ " if self._details_open() else "▶ "
        title = self._fit([arrow + "Train Header Details", arrow + "Header Details", arrow + "Header"], "c0")
        info = (plural(len(details), "item")
                + (f" - {differ} {'differs' if differ == 1 else 'differ'}" if differ else "")
                + ("" if self._details_open() else "   (click to show)"))
        cells = [title] + [""] * (len(self.result.columns) - 1 if self.result else 0)
        if len(cells) > 2:
            cells[2] = info                        # in a wide column: nothing is clipped by the next one
        else:
            cells[0] = title + f" ({len(details)})"
        return marked(cells, len(cells), CHANGED if differ else SAME)

    def _details_tags(self, details):
        return ("dhead",) + ((CHANGED,) if any(r.state not in (SAME, "muted") for r in details) else ())

    def _toggle_details(self):
        self.app.opts.live_details_open = not self._details_open()
        self.app.save_app_settings()
        iid = self._details_iid
        details = [self._rows[k] for k in self.detail.get_children(iid)]
        self.detail.item(iid, open=self._details_open(), values=self._details_label(details))

    def _detail_click(self, event):
        if self._details_iid and self.detail.identify_row(event.y) == self._details_iid:
            self.detail.selection_remove(self._details_iid)
            self._toggle_details()

    def _row_picked(self):
        """A row clicked: highlighted right across (original and updated side by side), with its full values in
        the notes below; the train-details heading folds or unfolds instead."""
        sel = self.detail.selection()
        if not sel:
            return
        if sel[0] == self._details_iid:
            self._set_notes(["Train Header Details: click the heading (or press Enter) to show or hide them.", ""]
                            + list(getattr(self, "_item_notes", [])))
            return
        row = self._rows.get(sel[0])
        if row is None or self.result is None:
            return
        for iid in self.detail.tag_has("picked"):
            self.detail.item(iid, tags=tuple(t for t in self.detail.item(iid, "tags") if t != "picked"))
        self.detail.item(sel[0], tags=tuple(self.detail.item(sel[0], "tags")) + ("picked",))
        cols = self.result.columns
        shown = [f"{c}: {v}" for c, v in zip(cols, row.cells) if str(v).strip()]
        self._set_notes(["Selected row - " + "   |   ".join(shown), ""] + list(getattr(self, "_item_notes", [])))

    def _set_notes(self, lines):
        self.notes.configure(state="normal")
        self.notes.delete("1.0", "end")
        self.notes.insert("end", "\n".join(lines))
        self.notes.configure(state="disabled")

    def _find_key(self):
        if self.winfo_ismapped() or self.out_holder.winfo_ismapped():
            self.find_entry.focus_set()
            self.find_entry.select_range(0, "end")
            return "break"
        return None

    def _f3(self, direction):
        if (self.winfo_ismapped() or self.out_holder.winfo_ismapped()) and self.items:    # the pop-out too
            self.step(direction)

    def step(self, direction: int):
        """Select the next (or previous) train with differences in the list; every train listed when differences
        are not being checked (check by eye) or the filter shows trains without differences."""
        from .model import step_target
        kids = list(self.listv.get_children())
        sel = self.listv.selection()
        every = not self.check_var.get() or self.filter_box.get() not in DIFF_FILTERS
        k = step_target(kids, {k: self.items[k].state for k in kids if k in self.items}, sel[0] if sel else "",
                        direction, every)
        if k is not None:
            self.listv.selection_set(k)
            self.listv.see(k)
            self.listv.focus(k)
