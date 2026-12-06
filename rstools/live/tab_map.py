"""The Live View tab's train route pane, right-click menu, track map and own window (a mixin of `gui_tab.LiveTab`)."""
from __future__ import annotations

import os
import tkinter as tk
from typing import Dict, Optional, Tuple

from rstools import icons, theme

from . import routeview
from .specs import EMPTY_HINT, EMPTY_HINT_OUT
from .tab_layout import LayoutMixin



class MapMixin(LayoutMixin):
    # ------------------------------------------------------------------ train route and right-click menu
    def selected_item(self):
        sel = self.listv.selection()
        return self.items.get(sel[0]) if sel else None

    def _route_toggled(self, save: bool = True):
        """'Train route' ticked: the selected train's planned journey below the list and details."""
        on = self.route_var.get()
        if save:
            self.app.opts.live_route = on
            self.app.save_app_settings()
        if on:
            self.route_pane.pack(side="bottom", fill="both", before=self.pane)
            self.route_pane.show_item(self.selected_item())
        else:
            self.route_pane.stop()
            self.route_pane.pack_forget()

    def _list_menu(self, event):
        """Right-click on a train: its route, the track map, confirming and copying (routeview.list_menu)."""
        row = self.listv.identify_row(event.y) if event is not None else (self.listv.selection() or ("",))[0]
        if not row:
            return
        if self.listv.selection() != (row,):
            self.listv.selection_set(row)
        self.listv.focus(row)
        it = self.items.get(row)
        if it is None:
            return
        if getattr(self, "_list_menu_w", None) is None:
            self._list_menu_w = tk.Menu(self, tearoff=0)      # made once, filled for the row each time
        menu = self._list_menu_w
        menu.delete(0, "end")
        actions = {"route": self._show_route, "show": lambda: self._item_to_map(it, False),
                   "follow": lambda: self._item_to_map(it, True), "compare": lambda: self._compare_on_map(it),
                   "choose": lambda: self._compare_on_map(it, True), "confirm": lambda: self.toggle_confirmed(row),
                   "copy_name": lambda: self._copy(it.label),
                   "copy_differences": lambda: self._copy(routeview.differences_text(it)),
                   "next": lambda: self.step(1), "previous": lambda: self.step(-1)}
        for entry in routeview.list_menu(it, row in self.confirmed, self.route_pane.xml_path(),
                                         self.task_xmls() is not None):
            if entry.separator:
                menu.add_separator()
            else:
                menu.add_command(label=entry.label, state="normal" if entry.enabled else "disabled",
                                 command=actions[entry.action])
        if event is not None:
            x, y = event.x_root, event.y_root
        else:
            box = self.listv.bbox(row) or (0, 0, 0, 0)
            x, y = self.listv.winfo_rootx() + 40, self.listv.winfo_rooty() + box[1] + box[3]
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def _show_route(self):
        if not self.route_var.get():
            self.route_var.set(True)
            self._route_toggled()
        else:
            self.route_pane.show_item(self.selected_item())

    def _item_to_map(self, it, follow: bool):
        """Open the track map view at the place the train is: at the time the route pane shows when it shows this
        train, else just before it leaves its first station."""
        from rstools.trackmap.route import item_hint
        pane = self.route_pane
        if self.route_var.get() and pane.route is not None and pane._want[1:] == (it.label, it.key):
            pane.to_map(follow)
            return
        code, days, near = item_hint(it.label, it.key)
        xml = pane.xml_path()
        if not code or not xml:
            return
        from rstools.trackmap.window import open_view
        win = open_view(self.app)
        day = min(days) if days else None
        if follow and pane.live_var.get():          # Real time in the route pane: the map plays at real speed too
            win.play_real_time()
        win.show_train(xml, code, day, None, follow=follow, near=near)

    def task_xml_files(self) -> Dict[str, str]:
        """The task's own Attune XMLs that are there: {'xa': the original's first, 'xb': the updated's first}."""
        mode = self.mode()
        return routeview.task_xml_files(mode, {k: v.get() for k, v in self.vars.items()})

    def task_xmls(self) -> Optional[Tuple[str, str]]:
        """The task's own original and updated Attune XMLs (the first of each), else None."""
        mode = self.mode()
        return routeview.task_xmls(mode, {k: v.get() for k, v in self.vars.items()})

    def _compare_xmls(self, choose: bool = False):
        """The two XMLs to compare a train between: the task's own, else the two chosen before (asked for once,
        or again with `choose`). None when the user cancels."""
        own = self.task_xmls()
        if own and not choose:
            return own
        opts = self.app.opts
        pair = [getattr(opts, "live_compare_xa", ""), getattr(opts, "live_compare_xb", "")]
        if choose or not all(p and os.path.isfile(p) for p in pair):
            from tkinter import filedialog
            for i, which in enumerate(("ORIGINAL", "UPDATED")):
                start = os.path.dirname(pair[i] or pair[0] or "") or None
                path = filedialog.askopenfilename(parent=self, title=f"Choose the {which} Attune XML to compare",
                                                  initialdir=start,
                                                  filetypes=[("Attune diagram XML", "*.xml"), ("All files", "*.*")])
                if not path:
                    return None
                pair[i] = os.path.normpath(path)
            opts.live_compare_xa, opts.live_compare_xb = pair
            self.app.save_app_settings()
        return pair[0], pair[1]

    def _compare_on_map(self, it, choose: bool = False):
        """Show the train's original and updated versions together on the track map (the original as a ghost),
        played from just before it starts, with what changed beside the map."""
        from rstools.trackmap.route import item_hint
        code, days, near = item_hint(it.label, it.key)
        if not code and not any(it.versions):
            return
        day = min(days) if days else None
        notes = routeview.compare_notes(it)
        if not choose and not self.task_xmls() and any(it.versions):     # both trains are in the Live View:
            from rstools.trackmap.window import open_view                    # no XML needed
            open_view(self.app).compare_versions(it.versions[0], it.versions[1], day, routeview.version_names(it),
                                                 notes)
            return
        pair = self._compare_xmls(choose)
        if pair is None:
            return
        from rstools.trackmap.window import open_view
        win = open_view(self.app)
        win.compare_train(pair[0], pair[1], code, day, near, ("Original", "Updated"), notes)

    def _copy(self, text: str):
        from rstools.fsutil import clean_cell
        self.clipboard_clear()
        self.clipboard_append(clean_cell(text))

    # ------------------------------------------------------------------ comparing
    # ------------------------------------------------------------------ own window
    def _track_map(self):
        """The track map, showing the Attune XML compared here (the newer one) when there is one (C7)."""
        from rstools.trackmap.window import open_view
        open_view(self.app, xml=routeview.map_xml(self._files_now()))

    def toggle_window(self):
        if self.window is not None:
            self.window.toggle()

    def window_changed(self, out: bool):
        """The Live View was moved into its own window (out) or back into its tab: show the window's controls."""
        self.pop_btn.configure(text="Bring back" if out else "Pop out")
        if self.empty.winfo_manager() and self.empty_text.cget("text") in (EMPTY_HINT, EMPTY_HINT_OUT):
            self.show_empty(EMPTY_HINT)                 # the hint says where the files are chosen
        icons.refresh_button(self.pop_btn)          # 'Bring back' has no pop-out arrow
        if out:
            self.pop_strip.pack(side="bottom", fill="x", pady=(4, 0), before=self.toolbar)
            theme.scale_spacing(self.pop_strip, getattr(self.app, "ui_scale", 1.0))   # its gap, as the others'
        else:
            self.pop_strip.pack_forget()
        if out and self.window is not None:
            self.top_cb.configure(variable=self.window.on_top)
            self.full_btn.configure(text="Leave full screen (Esc)" if self.window.fullscreen else "Full screen (F11)")
            self.full_btn.grid()
            self.top_cb.grid()
        else:
            self.full_btn.grid_remove()
            self.top_cb.grid_remove()

    def display_changed(self):
        """The main window is on a display with other scaling: the list and details follow it."""
        self.rescale()
        if self.window is not None and self.window.out:       # the popped-out window's display, against the new one
            self.window._rescale_for_display()

    def output_place(self, back: bool):
        """The output goes out into its window (the tab keeps a note in its place) or comes back."""
        if back:
            self.out_holder.grid(row=3, column=0, sticky="nsew")
        else:
            self.out_holder.grid_remove()
