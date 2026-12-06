"""Settings > Rules: the Network Rail rules built into the app, the Section 4 rule sets added (add, remove, choose
the one in use) and where to download the latest rules."""
from __future__ import annotations

import os
import threading
import webbrowser
from typing import Any, Dict
from datetime import date
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from rstools import rules
from rstools.branding import APP_NAME
from rstools import theme
from rstools.theme import px
from rstools.widgets import stripe_tag, table_colours, table_look

TITLE = f"{APP_NAME} - Rules"


class RulesPanel(ttk.Frame):
    """Settings > Rules: the rules built into the app and the Section 4 rule sets added."""

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        pad: Dict[str, Any] = dict(pady=(10, 0))       # (lined up with the other Settings pages)
        intro = ttk.Label(self, wraplength=px(self, 600), justify="left", text=rules.INTRO)
        intro.grid(row=0, column=0, sticky="w")
        bf = ttk.LabelFrame(self, text="Built into the app", padding=8)
        bf.grid(row=1, column=0, sticky="ew", **pad)
        bf.columnconfigure(0, weight=1)
        for i, line in enumerate(rules.built_in_lines(date.today())):
            ttk.Label(bf, text=line, wraplength=px(self, 580), justify="left").grid(row=i, column=0, sticky="w")
        sf = ttk.LabelFrame(self, text="Section 4 rule sets", padding=8)
        sf.grid(row=2, column=0, sticky="nsew", **pad)
        sf.columnconfigure(0, weight=1)
        sf.rowconfigure(0, weight=1)
        cols = tuple(c for c, _t, _w in rules.SET_COLUMNS)
        self.tree = ttk.Treeview(sf, columns=cols, show="headings", height=6, selectmode="browse")
        table_look(self.tree)
        table_colours(self.tree, theme.CURRENT or theme.PALETTES["light"])
        for c, text, w in rules.SET_COLUMNS:
            self.tree.heading(c, text=text, anchor="w")
            self.tree.column(c, width=px(self, w), anchor="w", stretch=c in ("name", "files"))
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(sf, orient="vertical", command=self.tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=sb.set)
        btns = theme.Frame(sf)
        btns.grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.add_btn = ttk.Button(btns, text="Add Section 4 rule set...", command=self._add)
        self.add_btn.grid(row=0, column=0)
        self.use_btn = ttk.Button(btns, text="Use this set", command=self._use)
        self.use_btn.grid(row=0, column=1, padx=6)
        self.del_btn = ttk.Button(btns, text="Remove", command=self._remove)
        self.del_btn.grid(row=0, column=2)
        self.status = ttk.Label(sf, text="", style="Small.TLabel", wraplength=px(self, 580), justify="left")
        self.status.grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))
        lf = theme.Frame(self)
        lf.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        ttk.Label(lf, text="Latest rules (Timetable Planning Rules, Engineering Access Statement):").grid(
            row=0, column=0, sticky="w")
        link = ttk.Label(lf, text="Network Rail's operational rules page", style="Link.TLabel", cursor="hand2")
        link.grid(row=1, column=0, sticky="w")                 # short link text; the address in its tip (B9)
        from rstools.widgets import Tooltip
        Tooltip(link, rules.RULES_URL)
        link.bind("<Button-1>", lambda _e: webbrowser.open(rules.RULES_URL))
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._buttons())
        self._fill()

    def _fill(self, select: str = ""):
        self.tree.delete(*self.tree.get_children())
        for at, s in enumerate(rules.list_sets()):
            self.tree.insert("", "end", iid=s["name"], tags=stripe_tag(at), values=rules.set_row(s))
        if select and self.tree.exists(select):
            self.tree.selection_set(select)
        if not self.tree.get_children():
            self.status.configure(text=rules.NO_SETS)
        self._buttons()

    def _buttons(self):
        sel = self.tree.selection()
        builtin = bool(sel) and sel[0] == rules.BUILT_IN_S4
        self.use_btn.state(["!disabled"] if sel else ["disabled"])
        self.del_btn.state(["!disabled"] if sel and not builtin else ["disabled"])     # built in: cannot be removed

    def _add(self):
        pdfs = filedialog.askopenfilenames(parent=self, title="Section 4 PDF(s) - one per route",
                                           filetypes=[("PDF", "*.pdf"), ("All files", "*.*")])
        if not pdfs:
            return
        from rstools.widgets import ask_text
        name = ask_text(self, "Rule set name", "Name for this rule set (e.g. EAS 2028 v1):",
                        os.path.splitext(os.path.basename(pdfs[0]))[0][:40])
        if not name or not name.strip():
            return
        stored = rules.stored_name(name)                  # the name it is kept under ('/' and the like replaced)
        if stored in {s["name"] for s in rules.list_sets()} and not messagebox.askyesno(
                TITLE, f"Replace the rule set '{stored}'?", parent=self):
            return
        self.add_btn.state(["disabled"])
        self.status.configure(text="Reading the Section 4 PDF(s)...")

        box: list = []                       # the helper thread's result, picked up here (Tk is not thread-safe)

        def work():
            try:
                box.append((rules.add_section4_set(name.strip(), [os.path.normpath(p) for p in pdfs]), ""))
            except Exception as exc:
                box.append((None, str(exc)))
        threading.Thread(target=work, daemon=True).start()

        def wait():
            try:
                if not self.winfo_exists():
                    return                   # the window was closed: the set is still saved by the thread
            except tk.TclError:
                return
            if box:
                self._added(*box[0])
            else:
                self.after(150, wait)
        self.after(150, wait)

    def _added(self, info, error):
        if not self.winfo_exists():
            return
        self.add_btn.state(["!disabled"])
        if error:
            self.status.configure(text="")
            messagebox.showerror(TITLE, error, parent=self)
            return
        self.status.configure(text=rules.added_text(info))
        self._fill(info["name"])
        self._refresh_tabs()

    def _use(self):
        sel = self.tree.selection()
        if sel:
            rules.use_set(sel[0])
            self._fill(sel[0])
            self.status.configure(text=f"'{sel[0]}' is now the Section 4 rule set in use.")
            self._refresh_tabs()

    def _remove(self):
        sel = self.tree.selection()
        if not sel or sel[0] == rules.BUILT_IN_S4:          # the built-in set cannot be removed
            return
        if messagebox.askyesno(TITLE, f"Remove the rule set '{sel[0]}'? The PDFs it was read from are not "
                                      "touched.", parent=self):
            rules.remove_set(sel[0])
            self._fill()
            self._refresh_tabs()

    def _refresh_tabs(self):
        tab = getattr(self.app, "tt_tab", None)
        if tab is not None and hasattr(tab, "show_rule_set"):
            tab.show_rule_set()
        if hasattr(self.app, "refresh_rules_note"):
            self.app.refresh_rules_note()        # the header's 'Rules: ...' line
