"""The user guide window (Help > User guide, F1): the chapters and their sections on the left, the section's text on
the right, and a box to find the sections that mention a word. The text is rstools.guide."""
from __future__ import annotations

import tkinter as tk
from tkinter import font, ttk
from typing import Dict, Optional, Tuple

from rstools.branding import APP_NAME
from rstools.theme import place_over, px
from rstools.widgets import watch

from . import guide

TITLE = f"{APP_NAME} - User guide"


class GuideWindow(tk.Toplevel):
    def __init__(self, master, chapter: Optional[str] = None, section: Optional[str] = None):
        palette = getattr(master, "palette", {}) or {}
        super().__init__(master, background=palette.get("bg", "#F3F3F3"))
        self.title(TITLE)
        self.transient(master)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(1, weight=1)
        bar = ttk.Frame(self, padding=(10, 8, 10, 4))
        bar.grid(row=0, column=0, columnspan=2, sticky="ew")
        ttk.Label(bar, text="Find:").pack(side="left")
        self.find = tk.StringVar()
        entry = ttk.Entry(bar, textvariable=self.find, width=30)
        entry.pack(side="left", padx=(6, 0))
        self.found = ttk.Label(bar, text="", style="Small.TLabel")
        self.found.pack(side="left", padx=(8, 0))
        ttk.Button(bar, text="Close", command=self.destroy).pack(side="right")
        self.tree = ttk.Treeview(self, show="tree", selectmode="browse", height=24)
        self.tree.column("#0", width=px(self, 300))        # narrower: the text has the room (C13)
        self.tree.grid(row=1, column=0, sticky="ns", padx=(10, 6), pady=(0, 10))
        self.text = tk.Text(self, wrap="word", width=90, height=34, relief="flat", padx=12, pady=8,
                            background=palette.get("field", "white"), foreground=palette.get("fg", "black"),
                            cursor="arrow", font="TkDefaultFont")
        sb = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        self.text.grid(row=1, column=1, sticky="nsew", pady=(0, 10))
        sb.grid(row=1, column=2, sticky="ns", padx=(0, 10), pady=(0, 10))
        self.text.tag_configure("head", font="AppBold", spacing3=6)
        self.text.tag_configure("para", spacing3=8)
        bullet = font.nametofont("TkDefaultFont", self).measure("• ")
        self.text.tag_configure("bullet", lmargin2=bullet)       # wrapped lines start under the text, not the dot
        self.text.tag_configure("lead", font="AppBold")         # a bullet's name ('Station:') in bold (C13)
        self.items: Dict[str, Tuple[str, str]] = {}           # tree item -> (chapter, section)
        self._fill()
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._show())
        watch(self.find, self, self._fill)
        self.bind("<Escape>", lambda _e: self.destroy())
        self.show_chapter(chapter, section)
        entry.focus_set()
        place_over(self, master)

    def _fill(self):
        """The chapters and sections, only those that mention the word looked for (if any)."""
        word = self.find.get().strip().casefold()
        self.tree.delete(*self.tree.get_children())
        self.items = {}
        hits = 0
        for chapter, sections in guide.GUIDE:
            shown = [(s, ps) for s, ps in sections
                     if not word or word in (s + " " + " ".join(ps)).casefold() or word in chapter.casefold()]
            if not shown:
                continue
            top = self.tree.insert("", "end", text=chapter, open=bool(word) or len(guide.GUIDE) == 1)
            self.items[top] = (chapter, shown[0][0])
            for s, _ps in shown:
                item = self.tree.insert(top, "end", text=s)
                self.items[item] = (chapter, s)
                hits += 1
        self.found.configure(text=(f"{hits} section{'s' if hits != 1 else ''}" if word else ""))
        first = next(iter(self.items), None)
        if word and first:
            self.tree.selection_set(first)

    def show_chapter(self, chapter: Optional[str], section: Optional[str] = None):
        """Open at `chapter`'s `section` (IMP-42: the task chosen on the tab), else the chapter's first section,
        else the first chapter."""
        top = next((i for i, (c, _s) in self.items.items() if c == chapter and not self.tree.parent(i)), None)
        item = next((i for i in (self.tree.get_children(top) if top else ())
                     if self.items.get(i) == (chapter, section)), None) or top or next(iter(self.items), None)
        if item:
            if self.tree.parent(item):
                self.tree.item(self.tree.parent(item), open=True)
            self.tree.item(item, open=True)
            self.tree.selection_set(item)
            self.tree.see(item)
            self._show()

    def _show(self):
        sel = self.tree.selection()
        if not sel or sel[0] not in self.items:
            return
        chapter, section = self.items[sel[0]]
        paras = next((ps for s, ps in guide.sections(chapter) if s == section), [])
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("end", (section if section == chapter else f"{chapter} - {section}") + "\n", "head")
        for p in paras:
            lead, rest = guide.lead_in(p)
            tags: Tuple[str, ...] = ("para", "bullet") if p.startswith("•") else ("para",)
            if lead:
                self.text.insert("end", lead, tags + ("lead",))
            self.text.insert("end", rest + "\n", tags)
        self.text.configure(state="disabled")
        self.text.yview_moveto(0)

    def shown(self) -> str:
        return self.text.get("1.0", "end").strip()


def open_guide(master, chapter: Optional[str] = None, section: Optional[str] = None) -> GuideWindow:
    """One guide window at a time: asking again brings it to the front at `chapter` (and `section`)."""
    win = getattr(master, "_guide_win", None)
    try:
        if win is not None and win.winfo_exists():
            win.deiconify()
            win.lift()
            win.show_chapter(chapter, section)
            return win
    except tk.TclError:
        pass
    win = GuideWindow(master, chapter, section)
    master._guide_win = win
    return win
