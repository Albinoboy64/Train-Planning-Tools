"""Saved settings: settings saved by name for each tab, and clearing remembered inputs (a mixin of `gui.App`)."""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import messagebox

from rstools import errorlog, theme, widgets
from rstools.branding import APP_NAME

from .gui_shell import TAB_NAMES
from .gui_dialogs import DialogsMixin
from .stock_specs import DAY_MODES


class SavedMixin(DialogsMixin):
    # Saved settings are stored as {key: {"tab": index, "name": name, "state": {...}}}. The key is
    # "<tab>:<name>", so each tab has its own names; (older entries keyed by name alone are not kept).
    def _saved(self, tab: int) -> list:
        """(key, name) of the settings saved for a tab, by name."""
        out = []
        for key, entry in self.opts.saved.items():
            if isinstance(entry, dict) and entry.get("tab", 0) == tab and isinstance(entry.get("state"), dict):
                out.append((key, entry.get("name") or key))
        return sorted(out, key=lambda kn: kn[1].casefold())

    def _fill_saved_menu(self):
        m = self.saved_menu
        m.delete(0, "end")
        for sub in m.winfo_children():           # the submenus made last time (delete() leaves them behind)
            sub.destroy()
        idx = self.notebook.index("current")
        m.add_command(label=f"Save {TAB_NAMES[idx]} settings as...", command=self._save_settings_as)
        here = self._saved(idx)                  # this tab's settings in the menu itself, the other tabs' below
        m.add_separator()                        # under the tab's own name, so it is clear whose they are (B14)
        m.add_command(label=f"{TAB_NAMES[idx]} (this tab)", state="disabled")
        for key, name in here:
            m.add_cascade(label=name, menu=self._saved_item_menu(m, key))
        if not here:
            m.add_command(label="No saved settings", state="disabled")
        m.add_separator()
        for tab, tab_name in enumerate(TAB_NAMES):
            if tab == idx:
                continue
            items = self._saved(tab)
            sub = tk.Menu(m, tearoff=False)
            for key, name in items:
                sub.add_cascade(label=name, menu=self._saved_item_menu(sub, key))
            if not items:
                sub.add_command(label="No saved settings", state="disabled")
            m.add_cascade(label=tab_name if items else f"{tab_name} (none saved)", menu=sub)
        theme.apply_menu(m, self.palette)

    def _saved_item_menu(self, parent, key) -> tk.Menu:
        one = tk.Menu(parent, tearoff=False)
        one.add_command(label="Load", command=lambda: self._load_saved(key, run=False))
        one.add_command(label="Load and run", command=lambda: self._load_saved(key, run=True))
        one.add_command(label="Replace with the current settings", command=lambda: self._save_settings_as(replace=key))
        one.add_command(label="Rename...", command=lambda: self._rename_saved(key))
        one.add_separator()
        one.add_command(label="Delete", command=lambda: self._delete_saved(key))
        return one

    def _ask_name(self, title: str, prompt: str, initial: str = "") -> str:
        name = widgets.ask_text(self, title, prompt, initial)          # themed (UI-10)
        return " ".join((name or "").split())[:60]

    def _save_settings_as(self, replace: str = ""):
        idx = self.notebook.index("current")
        tab = self._tabs()[idx]
        if replace:
            entry = self.opts.saved.get(replace) or {}
            idx, name = entry.get("tab", idx), entry.get("name") or replace
            tab = self._tabs()[idx]
            if not messagebox.askyesno(APP_NAME, f"Replace '{name}' with the {TAB_NAMES[idx]} tab's current files "
                                                  "and options?", parent=self):
                return
            self.opts.saved.pop(replace, None)
        else:
            name = self._ask_name(f"Save {TAB_NAMES[idx]} settings", f"Name for these {TAB_NAMES[idx]} settings "
                                  "(its files and options, to load or run again later):")
            if not name:
                return
            clash = next((k for k, n in self._saved(idx) if n.casefold() == name.casefold()), None)
            if clash:
                if not messagebox.askyesno(APP_NAME, f"Replace the saved {TAB_NAMES[idx]} settings '{name}'?",
                                           parent=self):
                    return
                self.opts.saved.pop(clash, None)
        self.opts.saved[f"{idx}:{name}"] = {"tab": idx, "name": name, "state": tab.get_state()}
        self.save_app_settings()

    def _rename_saved(self, key: str):
        entry = self.opts.saved.get(key)
        if not entry:
            return
        idx = entry.get("tab", 0)
        new = self._ask_name("Rename saved settings", "New name:", entry.get("name") or key)
        if not new or new == (entry.get("name") or key):
            return
        if any(n.casefold() == new.casefold() for k, n in self._saved(idx) if k != key):
            messagebox.showwarning(APP_NAME, f"There are already {TAB_NAMES[idx]} settings called '{new}'.",
                                   parent=self)
            return
        self.opts.saved.pop(key)
        self.opts.saved[f"{idx}:{new}"] = dict(entry, name=new)
        self.save_app_settings()

    def _load_saved(self, key: str, run: bool):
        widgets.close_popups()
        entry = self.opts.saved.get(key)
        if not isinstance(entry, dict) or not isinstance(entry.get("state"), dict):
            return
        idx, state, name = entry.get("tab", 0), entry["state"], entry.get("name") or key
        if not isinstance(idx, int) or not 0 <= idx < len(TAB_NAMES):
            return
        tab = self._tabs()[idx]
        if getattr(tab, "running", False):
            messagebox.showwarning(APP_NAME, f"{TAB_NAMES[idx]} is still running. Wait for it to finish (or "
                                             "stop it), then load the settings.",
                                   parent=self)
            return
        self.show_page(idx)                          # painted once, with the tab built
        try:
            tab.set_state(state)
        except Exception as exc:                     # a damaged entry must not break the app
            messagebox.showerror(APP_NAME, f"The saved settings '{name}' could not be loaded ({exc}).\n\n"
                                           "Save the settings again, or delete them from Saved settings.", parent=self)
            return
        missing = [p for p in tab.files_in_state(state) if not os.path.exists(p)]
        if missing:
            messagebox.showwarning(APP_NAME, f"Some files of '{name}' are no longer there, so the settings were "
                                              "loaded but not run:\n\n" + "\n".join(missing[:8]), parent=self)
            return
        if run:
            if idx == 0 and state.get("days") and state.get("mode") in DAY_MODES:
                self._run_when_days_known = True          # runs once the CWNs' days have been read
            else:
                self.after(300, tab.run)

    def _delete_saved(self, key: str):
        name = (self.opts.saved.get(key) or {}).get("name") or key
        if messagebox.askyesno(APP_NAME, f"Delete the saved settings '{name}'? (The files are not touched.)",
                               parent=self):
            self.opts.saved.pop(key, None)
            self.save_app_settings()

    def clear_remembered(self, ask: bool = True) -> bool:
        """Settings > Clear remembered inputs: every tab's boxes filled from earlier runs are emptied (files, folders,
        names, stations, locations, recent files); colours, options, operator choices and saved settings are kept
        (see rstools.remembered). False if a run is going on or the question is answered No."""
        from rstools import remembered
        if self.running or any(t.running for t in self.built_tabs()):
            messagebox.showinfo(APP_NAME, "A run is in progress. Wait for it to finish (or stop it), then clear "
                                          "the inputs.", parent=self)
            return False
        if ask and not messagebox.askyesno(APP_NAME, remembered.question(), parent=self):
            return False
        widgets.close_popups()
        remembered.clear_options(self.opts)
        for tab in (self, self.stats_tab, self.tt_tab, self.live_tab):
            try:
                tab.clear_inputs()
            except Exception:                   # one tab's failure must not stop the others being cleared
                errorlog.write(errorlog.format_exc())
        self.__dict__.pop("_exists", None)          # the recent files no longer listed
        self.save_app_settings()
        self._outputs_changed()                     # (the jump list emptied with Recent outputs)
        self._set_status("Remembered inputs cleared")
        return True
