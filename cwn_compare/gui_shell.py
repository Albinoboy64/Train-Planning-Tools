"""The main window's frame: sizing and display scaling, theme and text size, the menu bar, the status bar,
busy state and closing (a mixin of `gui.App`)."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
import tkinter as tk
import webbrowser
from functools import partial
from tkinter import messagebox, ttk
from typing import List

from rstools import errorlog, theme, updater, widgets
from rstools.branding import APP_NAME

from .options import Options
from .gui_base import AppBase

TAB_NAMES = ("Stock Tools", "Stats Pack", "Timing Tools", "Live View")
ASSETS = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                      "rstools", "assets")
OPENABLE = (".xlsx", ".xlsm", ".xls", ".pdf", ".docx", ".csv", ".txt", ".log")





def _open_path(path: str, parent=None):
    """Open an output (or a folder) as if double-clicked. Only folders and document files: never a program
    or script, whatever a path ends up holding. `parent`: the window any message belongs to."""
    if not (os.path.isdir(path) or os.path.splitext(path)[1].lower() in OPENABLE):
        messagebox.showerror(APP_NAME, "This kind of file is not opened from the app (only folders, workbooks, "
                                       f"PDF, Word and text files):\n{path}", parent=parent)
        return
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception as exc:
        messagebox.showerror(APP_NAME, f"This could not be opened:\n{path}\n\n{exc}", parent=parent)


class MenuBar(ttk.Frame):
    """A menu bar of themed labels that open drop-down menus (Alt+S / Alt+A / Alt+H, or a click)."""

    def __init__(self, master):
        super().__init__(master, style="Bar.TFrame", padding=(2, 1))
        self._items = []

    def add(self, label: str, menu: tk.Menu, key: int = 0, also: tuple = ()):
        """A menu, opened by a click or Alt with its underlined letter (`key`: its place in the label), or Alt with
        any letter in `also` (a menu's older letter, kept when it was renamed)."""
        item = ttk.Label(self, text=label, style="Bar.TLabel", underline=key, takefocus=False)
        item.pack(side="left")
        item.bind("<Button-1>", lambda _e: self.open(item, menu))
        item.bind("<Enter>", lambda _e: item.configure(style="BarHot.TLabel"))
        item.bind("<Leave>", lambda _e: item.configure(style="Bar.TLabel"))
        for letter in (label[key].lower(),) + tuple(also):
            self.winfo_toplevel().bind(f"<Alt-{letter}>", lambda _e: self.open(item, menu) or "break")
        self._items.append((item, menu))

    @staticmethod
    def open(item, menu: tk.Menu):
        try:
            menu.tk_popup(item.winfo_rootx(), item.winfo_rooty() + item.winfo_height())
        finally:
            menu.grab_release()




class ShellMixin(AppBase):
    def _needed_size(self):
        """The window size that shows a whole tab without scrolling (after the layout is up to date)."""
        bodies = [self.outer] + [t for n, t in self._made.items() if n != "live"]     # those built so far
        width = max(b.winfo_reqwidth() for b in bodies) + 40 + self.rail.winfo_reqwidth()     # the tools list too
        chrome = self.winfo_reqheight() - self.notebook.winfo_reqheight() + 40     # header, tabs, status bar
        height = max(b.winfo_reqheight() for b in bodies) + chrome
        return width, height

    def _fit_to_screen(self, grow_only: bool = False):
        """Open big enough to show a whole tab without scrolling, but never larger than the screen. grow_only:
        keep the window's size unless the content no longer fits."""
        self.update_idletasks()
        width, height = self._needed_size()
        if grow_only:
            if width <= self.winfo_width() and height <= self.winfo_height():
                return
            width, height = max(width, self.winfo_width()), max(height, self.winfo_height())
        area = theme.work_area(self)
        screen_w, screen_h = ((area[2] - area[0], area[3] - area[1]) if area else
                              (self.winfo_screenwidth() - 40, self.winfo_screenheight() - 80))
        width = min(max(width, theme.px(self, 1080)), screen_w)
        height = min(max(height, theme.px(self, 720)), screen_h)
        if not grow_only and self._restore_place(area, width, height):
            return
        if area and not grow_only:
            # placed here, in the middle of the screen's free area: left to Windows, a window nearly the screen's
            # height opened partly under the taskbar, its place was then refused at the next start, and each start
            # opened it further down and right (a 1366 x 768 laptop: 78, 156, 182, 286 pixels in)
            left, top = area[0] + (screen_w - width) // 2, area[1] + (screen_h - height) // 2
            self.geometry(f"{width}x{height}+{left}+{top}")
        else:
            self.geometry(f"{width}x{height}")

    def _restore_place(self, area, need_w: int, need_h: int) -> bool:
        """Open where the window was last time, if that is still fully on screen (a display may have gone)."""
        import re
        m = re.fullmatch(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", self.opts.window or "")
        if not m or not area:
            return False
        w, h, x, y = map(int, m.groups())
        found = theme.pick_display((x + w // 2, y + h // 2), theme.displays())   # the display it was on last
        if found is not None:                                                     # time, if still there
            area = found[0]
        left, top, right, bottom = area
        if w < 200 or h < 200 or x < left - 8 or y < top - 8 or x + w > right + 8 or y + h > bottom + 8:
            return False
        # at least the size the layout needs now (the text size or scaling may have grown since), kept on screen
        w, h = max(w, min(need_w, right - left)), max(h, min(need_h, bottom - top))
        x, y = max(left, min(x, right - w)), max(top, min(y, bottom - h))
        self.geometry(f"{w}x{h}+{x}+{y}")
        return True

    def _set_minsize(self):
        """The smallest window that keeps the layout usable, but never larger than the display it is on (a big
        minimum on a small, high-scaling screen would push the window off it)."""
        left, top, right, bottom = theme.screen_area(self)
        self.minsize(min(theme.px(self, 1080), right - left - 20),
                     min(theme.px(self, 560 if self.compact else 720), bottom - top - 60))

    # ------------------------------------------------------------ moving between displays
    def _moved(self, event):
        """The window moved or resized: if it is now on a display with other scaling, rescale as soon as it
        settles (a moment later). Moving within a display only reads its scaling - one quick system call."""
        if event.widget is not self:
            return
        widgets.close_popups()                  # a suggestion list or tip would stay where the window was
        if self._dpi_after:
            self.after_cancel(self._dpi_after)
            self._dpi_after = None
        self._rescale_guard.mouse(theme.mouse_held())
        if self._display_dpi() != self.dpi:
            self._dpi_after = self.after(80, self._check_dpi)

    def _display_dpi(self) -> int:
        """The scaling of the display the centre of the window is on (so a window sticking out over two displays is
        not taken for each of them in turn); the window's own scaling where the displays cannot be read."""
        found = theme.display_of_window(self)
        return found[1] if found else theme.window_dpi(self)

    def _check_dpi(self):
        self._dpi_after = None
        dpi = self._display_dpi()
        if dpi == self.dpi:
            return
        if theme.mouse_held():              # still being dragged: rescale once it is let go, in one step
            self._rescale_guard.mouse(True)
            self._dpi_after = self.after(60, self._check_dpi)
            return
        if not self._rescale_guard.allow():  # just rescaled: Windows still settling the window onto its display
            if self._rescale_guard.refused == 1:
                errorlog.write("The window kept changing display scaling while it was moved; it was left as it is.")
            self._dpi_after = self.after(700, self._check_dpi)
            return
        self.dpi_changed(dpi)

    def _prewarm_displays(self):
        """Once the window is up and idle: draw icons and tick boxes for the other displays' scaling now, so a
        move between displays only has to lay the window out again."""
        try:
            others = [d for d in theme.monitor_dpis() if d != self.dpi]
            if others:
                theme.prewarm(self, others)
        except Exception:                   # a nicety only: never in the way of using the app
            pass

    def dpi_changed(self, dpi: int):
        """Redraw for a display with other scaling: text, spacing and the logo sized for it, and the window kept
        the same physical size and wholly on the display. Any failure is logged and the window left usable (never
        half rescaled, never with painting held)."""
        self._rescale_guard.done()
        before = (self.dpi, self.dpi_scale)
        ratio = dpi / self.dpi
        try:
            self.dpi, self.dpi_scale = dpi, dpi / theme.BASE_DPI
            with theme.freeze_redraw(self):             # Windows: one repaint at the end, not piece by piece
                self.tk.call("tk", "scaling", dpi / 72.0)
                width, height = self.winfo_width(), self.winfo_height()
                self.set_text_size(self.size_var.get(), fit=False, save=False, rescale_only=True)
                self._set_minsize()
                self.update_idletasks()                 # the content's new size, worked out while painting is held
                if self.state() != "zoomed":
                    # the same physical size, grown if the content needs more room, and wholly on the display the
                    # window's centre is on
                    found = theme.display_of_window(self)
                    area = found[0] if found else theme.screen_area(self)
                    w, h = theme.rescaled_size(width, height, ratio, area)
                    frame = (max(0, 2 * (self.winfo_rootx() - self.winfo_x())),
                             max(0, self.winfo_rooty() - self.winfo_y() + (self.winfo_rootx() - self.winfo_x())))
                    need_w, need_h = self._needed_size()
                    x, y, w, h = theme.place_window(self.winfo_x(), self.winfo_y(), w, h, need_w, need_h, area,
                                                    frame)
                    self.geometry(f"{w}x{h}+{x}+{y}")
                    self.update_idletasks()             # lay the window out at its new size while painting is held
            self.live_tab.display_changed()             # the Live View's text follows the scaling
        except Exception:
            errorlog.write(errorlog.format_exc())
            self.dpi, self.dpi_scale = before
            try:
                self.tk.call("tk", "scaling", before[0] / 72.0)
            except tk.TclError:
                pass
        if self.state() != "zoomed":
            self.after_idle(self._keep_on_screen)   # check again once painting is back on (Windows can delay
            self.after(400, self._keep_on_screen)   # or adjust a move made while it was held), and once more
            #                                         when it has settled: a slow PC once kept the old position

    def _keep_on_screen(self):
        """Move the window back fully onto its display if any part of it is off the edge (not while it is
        maximised, or being dragged again: a window part-way across two displays is not off the screen)."""
        try:
            if self.state() == "zoomed" or theme.mouse_held():
                return
            found = theme.display_of_window(self)
            area = found[0] if found else theme.screen_area(self)
            frame = (max(0, 2 * (self.winfo_rootx() - self.winfo_x())),
                     max(0, self.winfo_rooty() - self.winfo_y() + (self.winfo_rootx() - self.winfo_x())))
            w, h = self.winfo_width(), self.winfo_height()
            x, y, w2, h2 = theme.place_window(self.winfo_x(), self.winfo_y(), w, h, 0, 0, area, frame)
            if (w2, h2) != (w, h):
                self.geometry(f"{w2}x{h2}+{x}+{y}")
            elif (x, y) != (self.winfo_x(), self.winfo_y()):
                self.geometry(f"+{x}+{y}")
        except tk.TclError:
            pass

    # ------------------------------------------------------------ settings shared by both tabs
    def apply_theme(self, mode: str):
        self.opts.theme = mode if mode in theme.MODES else "system"
        self.palette = theme.apply(self, self.opts.theme)
        self.theme_var.set(self.opts.theme)
        live = getattr(self, "live_tab", None)
        if live is not None:
            live.retheme(self.palette)

    def set_text_size(self, size: str, fit: bool = True, save: bool = True, rescale_only: bool = False):
        """Resize all text in the window (and table rows) to one of theme.TEXT_SIZES. Only sizes are re-applied
        (the colours are the same). `rescale_only`: a move to a display with other scaling, which already holds
        the window's painting."""
        size = size if size in theme.TEXT_SIZES else "normal"
        self.size_var.set(size)
        self.opts.text_size = size
        import contextlib  # (a display change already holds the painting)
        with contextlib.nullcontext() if rescale_only else theme.freeze_redraw(self):   # one repaint at the end
            scale = theme.setup_fonts(self, size)
            self.ui_scale = scale * self.dpi_scale
            theme.apply_sizes(self)         # the colours are unchanged: only tick boxes, arrows, icons and rows
            self._show_logo()
            self._size_columns(self.ui_scale)
            live = getattr(self, "live_tab", None)
            if live is not None and hasattr(live, "rescale"):
                live.rescale()
            if fit and self.state() != "zoomed":
                self._fit_to_screen(grow_only=True)
        if save:
            self.save_app_settings()

    def _size_columns(self, scale: float, part=None):
        """Two-column tabs keep room for their text at the chosen text size. part: only that part of the window
        (a tab built after start-up)."""
        frames = [self.outer] + [t for n, t in self._made.items() if n != "live"]
        for frame in frames:
            if part is None or str(frame).startswith(str(part) + "."):
                for col, width in enumerate((510, 475)):
                    frame.columnconfigure(col, minsize=round(width * scale))
        stack: List[tk.Misc] = [part or self]
        while stack:                                         # wrapped text keeps the same number of words a line
            w = stack.pop()
            stack.extend(w.winfo_children())
            if isinstance(w, ttk.Label):
                base = getattr(w, "_base_wrap", None)
                if base is None:
                    try:
                        base = int(str(w.cget("wraplength")) or 0)
                    except (tk.TclError, ValueError):
                        base = 0
                    setattr(w, "_base_wrap", base)       # the label's own wrap at 100%, kept for rescaling
                if base:
                    w.configure(wraplength=round(base * scale))
            theme.scale_spacing(w, scale)                    # gaps and paddings grow with it too (IMP-16)

    def step_text_size(self, step: int):
        sizes = list(theme.TEXT_SIZES)
        i = sizes.index(self.size_var.get()) if self.size_var.get() in sizes else 1
        self.set_text_size("normal" if step == 0 else sizes[max(0, min(len(sizes) - 1, i + step))])

    def _theme_chosen(self):
        self.apply_theme(self.theme_var.get())
        self.save_app_settings()

    # ------------------------------------------------------------ menu bar
    def _build_menu(self):
        """Settings / Saved settings / Help bar, drawn with themed widgets (a native Windows menu bar ignores the
        theme)."""
        bar = MenuBar(self)
        opt = tk.Menu(bar, tearoff=False)
        opt.add_command(label="Settings...", accelerator="Ctrl+,", command=lambda: self.open_settings())
        opt.add_separator()
        themes = tk.Menu(opt, tearoff=False)
        for key, label in theme.MODES.items():
            themes.add_radiobutton(label=label, value=key, variable=self.theme_var, command=self._theme_chosen)
        opt.add_cascade(label="Theme", menu=themes)
        sizes = tk.Menu(opt, tearoff=False)
        for key, (label, _scale) in theme.TEXT_SIZES.items():
            sizes.add_radiobutton(label=label, value=key, variable=self.size_var,
                                  command=lambda: self.set_text_size(self.size_var.get()))
        sizes.add_separator()
        sizes.add_command(label="Larger", accelerator="Ctrl++", command=lambda: self.step_text_size(1))
        sizes.add_command(label="Smaller", accelerator="Ctrl+-", command=lambda: self.step_text_size(-1))
        sizes.add_command(label="Back to normal", accelerator="Ctrl+0", command=lambda: self.step_text_size(0))
        opt.add_cascade(label="Text size", menu=sizes)
        opt.add_separator()
        for label, page in (("Fleet data...", "Fleet data"), ("Depots...", "Depots"),
                            ("Stabling locations...", "Stabling locations"), ("Corridors...", "Corridors"),
                            ("Berthing locations...", "Berthing locations"), ("Berthing notes...", "Berthing notes"),
                            ("Track map names...", "Track map names"), ("Rules...", "Rules")):
            opt.add_command(label=label, command=lambda p=page: self.open_settings(p))  # type: ignore[misc]
        opt.add_separator()
        opt.add_command(label="Open settings folder", command=lambda: _open_path(
            os.path.dirname(Options.settings_path())))
        opt.add_command(label="Clear remembered inputs...", command=self.clear_remembered)
        self.notify_var = tk.BooleanVar(value=self.opts.notify_done)
        self.full_path_var = tk.BooleanVar(value=self.opts.recent_full_path)
        self.keep_imported_var = tk.BooleanVar(value=self.opts.keep_imported)
        self.auto_update_var = tk.BooleanVar(value=self.opts.check_updates)
        bar.add("Settings", opt)
        self.bind("<Control-comma>", lambda _e: self.open_settings() or "break")
        self.saved_menu = tk.Menu(bar, tearoff=False, postcommand=self._fill_saved_menu)
        self._fill_saved_menu()
        bar.add("Saved settings", self.saved_menu, key=1, also=("l",))      # once 'Load/Save' (Alt+L): B14
        self.outputs_menu = tk.Menu(bar, tearoff=False, postcommand=self._fill_outputs_menu)
        self._fill_outputs_menu()
        bar.add("Recent outputs", self.outputs_menu)
        help_menu = tk.Menu(bar, tearoff=False)
        help_menu.add_command(label="User guide", accelerator="F1", command=self.open_guide)
        help_menu.add_command(label="Project page on GitHub",
                              command=lambda: webbrowser.open(f"https://github.com/{updater.REPO}"))
        help_menu.add_command(label="Shortcuts and drag and drop", command=self._shortcuts)
        help_menu.add_separator()
        help_menu.add_command(label="Check for updates...", command=self.check_for_updates)
        help_menu.add_separator()
        help_menu.add_command(label="Error log...", command=self._open_error_log)
        help_menu.add_command(label="Measure drawing speed...", command=self._measure_drawing)
        help_menu.add_command(label="Third-party software and licences", command=self._licences)
        help_menu.add_command(label=f"About {APP_NAME}", command=self._about)
        bar.add("Help", help_menu)
        bar.pack(fill="x", before=self._head)

    def _next_tab(self, step: int):
        self.show_page((self.notebook.index("current") + step) % len(self.notebook.tabs()))
        return "break"

    def notify_done(self, title: str, message: str, ok: bool = True):
        """Flash the taskbar and show a corner notice when a run ends while the app is in the background."""
        at = time.monotonic()
        self.after_idle(lambda: self._status_done(title, message, ok, at))      # after its outputs are known
        from rstools.notify import app_in_front
        if not ok and not app_in_front(self):
            self.after_idle(self._taskbar_failed)    # (after the run's end has cleared the bar)
        if self.opts.notify_done:
            from rstools.notify import notify
            notify(self, title, message, ok)

    def _join_shell(self):
        """The window's place in the Windows shell (rstools.winshell): its taskbar preview's Stop button and Windows'
        notifications. What the shell asks of the window comes through a queue the pump reads."""
        import queue
        from rstools import winshell
        self._shell_q: "queue.Queue[str]" = queue.Queue()
        try:
            hwnd = int(self.wm_frame(), 16)
        except (tk.TclError, ValueError):
            return
        if winshell.install(hwnd, self._shell_q.put):
            self.pump.add(self._shell_q, self._shell_events)

    def _shell_events(self):
        import queue
        while True:
            try:
                what = self._shell_q.get_nowait()
            except queue.Empty:
                return
            if what == "stop":                       # the taskbar preview's Stop button
                for tab in self._stop_target():
                    tab.stop_run()

    def _stop_target(self) -> list:
        """The run the taskbar preview's Stop button stops: the one whose progress the button shows (a tool's run),
        not a Live View refresh going at the same time; a refresh only when nothing else runs."""
        running = [t for t in (self, *self.built_tabs()) if getattr(t, "running", False)]
        shown = [t for t in running if getattr(getattr(t, "progress", None), "taskbar", False)]
        return (shown or running)[:1]

    def _taskbar_failed(self):
        """The taskbar button full and red after a run failed in the background, until the window is used again."""
        from rstools import taskbar
        taskbar.failed(self)
        if not self.__dict__.get("_taskbar_watch"):
            self._taskbar_watch = True

            def seen(_e=None):
                if taskbar.has_failed(self):         # (not a run going on: its progress stays)
                    taskbar.clear(self)
            self.bind("<FocusIn>", seen, add="+")

    def _notify_changed(self):
        self.opts.notify_done = self.notify_var.get()
        self.save_app_settings()

    def _full_path_changed(self):
        self.opts.recent_full_path = bool(self.full_path_var.get())
        self.save_app_settings()

    def _keep_imported_changed(self):
        """Settings > General: copy files brought in into Imported files, or not (IMP-38)."""
        from rstools import imported
        self.opts.keep_imported = imported.ENABLED = bool(self.keep_imported_var.get())
        self.save_app_settings()

    # ------------------------------------------------------------ saved comparisons
    def _tabs(self):
        return (self, self.stats_tab, self.tt_tab, self.live_tab)

    def _follow_windows_theme(self, again: bool = True):
        if self.opts.theme == "system" and theme.resolve("system") != self.palette["name"]:
            self.apply_theme("system")
        if again:
            self._theme_id = self.after(60000, self._follow_windows_theme)

    def recent(self, kind: str, exts: tuple = ()) -> list:
        """The recently used files of this kind (of these types, if given), as suggestions: by file name (or full path,
        as chosen in Settings), with files no longer there marked. Whether a file exists is remembered for half a
        minute, so typing in a box never waits on a slow or offline drive."""
        from rstools.recent_choices import recent_choices
        now = time.monotonic()
        seen = self.__dict__.setdefault("_exists", {})
        stale = [p for p in self.opts.recent.get(kind, []) if p not in seen or now - seen[p][1] > 30]
        if stale:                       # looked up by a helper thread: an offline drive never holds up typing
            def look(paths=tuple(stale)):
                for p in paths:
                    try:
                        seen[p] = (os.path.exists(p), time.monotonic())
                    except Exception:
                        seen[p] = (True, time.monotonic())
            threading.Thread(target=look, daemon=True).start()

        def exists(p: str) -> bool:
            hit = seen.get(p)
            return True if hit is None else hit[0]     # not known yet: shown as there (marked once known)

        paths = [p for p in self.opts.recent.get(kind, []) if not exts or p.lower().endswith(exts)]
        return list(recent_choices(paths, bool(self.opts.recent_full_path), exists))

    def add_recent(self, kind: str, *paths: str):
        lst = [p for p in self.opts.recent.get(kind, []) if p not in paths]
        self.opts.recent[kind] = ([os.path.normpath(p) for p in paths if p] + lst)[:8]

    def save_app_settings(self):
        self.opts.open_when_done = self.open_var.get()
        try:
            if self.state() == "normal" and self.winfo_ismapped():
                self.opts.window = f"{self.winfo_width()}x{self.winfo_height()}+{self.winfo_x()}+{self.winfo_y()}"
        except tk.TclError:
            pass
        try:
            self.opts.last_tab = self.notebook.index("current")
        except tk.TclError:
            pass
        self.opts.save()

    def open_outputs(self, paths, force: bool = False, saved=None):
        """'Open when finished' (or an Open button, with force): open the output, or its folder for many files.
        `saved` is the files the run saved where `paths` is only their folder (for Recent outputs)."""
        if not force and paths:
            self._outputs_at = (time.monotonic(), list(paths))       # a run just finished: for the status bar
            self._remember_outputs(saved or paths)
        if not (force or self.open_var.get()) or not paths:
            return
        for p in (paths if len(paths) <= 3 else [os.path.dirname(paths[0])]):
            _open_path(p)

    def _remember_outputs(self, paths):
        """A run's outputs go first in Recent outputs (and the taskbar button's jump list)."""
        from rstools import recent_outputs
        self.opts.recent_outputs = recent_outputs.add(paths, self.opts.recent_outputs)
        self.save_app_settings()
        self.after_idle(self._outputs_changed)

    def _outputs_changed(self):
        """The jump list follows the Recent outputs menu (Windows; it does nothing elsewhere)."""
        from rstools import jumplist
        jumplist.update(self.opts.recent_outputs)

    def _fill_outputs_menu(self):
        """Recent outputs: each output saved lately (a click opens it), newest first; one moved or deleted since is
        greyed; then its folder, and Clear list."""
        from rstools import recent_outputs
        m = self.outputs_menu
        m.delete(0, "end")
        found = recent_outputs.entries(self.opts.recent_outputs)
        if not found:
            m.add_command(label="No outputs yet", state="disabled")
            return
        for label, path, there in found:
            m.add_command(label=label if there else f"{label} (moved or deleted)",
                          state="normal" if there else "disabled",
                          command=partial(_open_path, path))
        m.add_separator()
        newest = found[0][1]
        m.add_command(label="Open the newest output's folder", command=lambda: _open_path(os.path.dirname(newest)),
                      state="normal" if os.path.isdir(os.path.dirname(newest)) else "disabled")
        m.add_command(label="Clear list", command=self._clear_outputs)

    def _clear_outputs(self):
        self.opts.recent_outputs = []
        self.save_app_settings()
        self._outputs_changed()

    def file_box(self, master, var: tk.StringVar, kind: str, exts=None) -> ttk.Combobox:
        """A file box that lists the recently used files of this kind (by name, or with their whole paths when
        chosen in Settings) when its drop-down arrow is clicked, when it is clicked while empty, or as a path is
        typed. `exts()`, if given, gives the file types the box takes now."""
        from rstools.autocomplete import Suggest
        box = ttk.Combobox(master, textvariable=var)
        Suggest(box, lambda: self.recent(kind, tuple(exts()) if exts else ()), paths=True)
        if getattr(self, "_dnd", ""):                   # drops work: say so while the box is empty
            from rstools.widgets import Placeholder
            box.drop_hint = Placeholder(box, "Drop a file here", fill=False)   # type: ignore[attr-defined]
        return box

    # ------------------------------------------------------------ window
    def _current_tab(self):
        """The tool shown (built if it was not yet), and only that one: Esc or F5 in the first second after start-up
        no longer builds every tool at once (IMP-43)."""
        i = self.notebook.index("current")
        return self if i == 0 else self._make_tab(self._TAB_ORDER[i - 1])

    def _stop_current_tab(self, _event=None):
        tab = self._current_tab()
        if getattr(tab, "running", False):
            return tab.stop_run()
        return None

    def _run_current_tab(self, _event=None):
        if not getattr(self, "_measuring", False):   # (Help > Measure drawing speed is changing the tools)
            self._current_tab().run()
        return "break"

    def set_busy(self, busy: bool):
        """Busy cursor while either tab is working; each tab's Stop button is on only while that tab runs."""
        for tab in (self, *self.built_tabs()):
            running = bool(getattr(tab, "running", False))
            if running and not getattr(tab, "_was_running", False):
                tab.q.reset()                          # a new run: an earlier Stop no longer applies
            tab._was_running = running
            btn = getattr(tab, "stop_btn", None)
            if btn is not None:
                try:
                    btn.state(["!disabled"] if running and not tab.q.stopping else ["disabled"])
                except tk.TclError:
                    pass
        busy = busy or self.running or any(t.running for t in self.built_tabs())
        if not busy:
            from rstools import taskbar
            taskbar.clear(self, keep_failed=True)    # every run has ended: no progress on the taskbar button
        from rstools import winshell
        winshell.thumb_stop(bool(busy))              # the Stop button in the taskbar preview, while a run goes
        try:
            self.configure(cursor="watch" if busy else "")
            if busy:
                self._set_status("Working...", "")
            elif str(self.status_text.cget("text")) == "Working...":
                self.after_idle(self._status_ready)
        except tk.TclError:
            pass

    # ------------------------------------------------------------ status bar (the last result, whichever tab)
    def _build_status_bar(self):
        bar = self.status_bar = ttk.Frame(self, padding=(12, 4, 12, 4))
        bar.pack(side="bottom", fill="x")
        ttk.Separator(self, orient="horizontal").pack(side="bottom", fill="x")
        bar.columnconfigure(0, weight=1)
        self.status_text = ttk.Label(bar, text=" ", style="Small.TLabel", anchor="w")   # (blank while idle)
        self.status_text.grid(row=0, column=0, sticky="ew")
        self.status_open = ttk.Label(bar, text="Open output", style="Link.TLabel", cursor="hand2")
        self.status_dir = ttk.Label(bar, text="Open folder", style="Link.TLabel", cursor="hand2")
        self.status_open.bind("<Button-1>", lambda _e: self.open_outputs(self._status_paths, force=True))
        self.status_dir.bind("<Button-1>", lambda _e: self.open_outputs(
            [os.path.dirname(self._status_paths[0])], force=True))
        self._status_paths: list = []
        self._outputs_at = (0.0, [])

    def _set_status(self, text: str, style: str = "", paths=()):
        # blank is a space: an empty label takes no height, and the bar would jump when a message comes
        self.status_text.configure(text=text or " ", style=style or "Small.TLabel")
        self._status_paths = [p for p in paths if p]
        for col, link in enumerate((self.status_open, self.status_dir), start=1):
            if self._status_paths:
                link.grid(row=0, column=col, padx=(12, 0))
            else:
                link.grid_remove()

    def _status_ready(self):
        if str(self.status_text.cget("text")) == "Working...":       # a run stopped without a result
            self._set_status("")

    def _status_done(self, title: str, message: str, ok: bool, at: float):
        when, paths = self._outputs_at
        paths = paths if ok and abs(when - at) < 5 else []         # the outputs of this run, not an earlier one
        line = f"{time.strftime('%H:%M')} {title}" + (f" - {message}" if message else "")
        self._set_status(line, "" if ok else "Warn.TLabel", paths)

    def _output_folders(self) -> list:
        """Downloads and the output folders chosen on the tabs (to tidy at start-up)."""
        from rstools.fsutil import downloads_dir
        folders = [downloads_dir()]
        for tab in (self, self.stats_tab, self.tt_tab):
            var = getattr(tab, "out_dir", None)
            if var is not None:
                folders.append(var.get().strip().strip('"'))
        return folders

    @staticmethod
    def _tidy_at_start(stamp: str, folders: list):
        """Remove the temporary files of a save stopped by closing the app, and what an update left behind (and
        refresh the icons after an update)."""
        from rstools.fsutil import remove_stale_temps
        try:
            remove_stale_temps(*folders)
        except Exception:
            errorlog.write(errorlog.format_exc())
        updater.after_start(stamp)

    def _on_close(self, ask: bool = True):
        """Close the app: asks first about a run in progress and unsaved Settings tables (unless `ask` is False,
        e.g. when an update is installed), stops every run and its helper processes, saves the settings."""
        busy = self.running or any(t.running for t in self.built_tabs())
        if ask and busy and not messagebox.askyesno(
                APP_NAME, "A run is still in progress and its output will not be saved.\n\nClose anyway?", parent=self):
            return
        from rstools import settings_dialog
        win = settings_dialog._OPEN.get("win")
        if ask and win is not None:
            try:
                win.close()                     # asks to save edited tables; Cancel keeps the app open
            except tk.TclError:
                pass
            if settings_dialog._OPEN.get("win") is not None:
                return
        for tab in (self, *self.built_tabs()):                  # stop every run at its next step
            stop = getattr(getattr(tab, "q", None), "stop", None)
            if stop:
                stop()
        from rstools.pools import stop_all
        stop_all()                              # helper processes end now, not after their queued jobs
        self.pump.wait(3.0)                     # a save being stopped removes its temporary file
        live = self._made.get("live")
        for save in (live.window._save_place if live else None, self.save_app_settings):   # one failing never
            if save is None:                                                                # skips the other
                continue
            try:
                save()
            except Exception:
                errorlog.write(errorlog.format_exc())
        self.pump.stop()
        if live:
            live.stop()                         # saves its confirmations
        self._cancel_jobs()
        self.destroy()

    def _cancel_jobs(self):
        """Cancel every `after` job still waiting (the start-up update check and tidy-up, the theme and display
        checks, the tabs' and windows' own timers): Tcl's event loop outlives the window, so one left would run
        against destroyed widgets later."""
        try:
            jobs = self.tk.splitlist(self.tk.call("after", "info"))
        except tk.TclError:
            return
        for job in jobs:                        # (the job's command is deleted with the widget that made it)
            try:
                self.tk.call("after", "cancel", job)
            except tk.TclError:
                pass

    def report_callback_exception(self, exc, val, tb):
        import traceback
        messagebox.showerror(APP_NAME, errorlog.describe(val, "".join(traceback.format_exception(exc, val, tb))),
                             parent=self)

    def _set_icon(self):
        """The window / taskbar / Alt+Tab icon. The .ico (several sizes) is used on Windows; the PNGs are
        always set as well, so the logo still shows if the .ico cannot be loaded (never Tk's feather)."""
        base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        ico = os.path.join(base, "packaging", "TrainPlanningTools.ico")
        try:
            self._icons = [tk.PhotoImage(file=os.path.join(ASSETS, n))
                           for n in ("logo.png", "logo_48.png", "logo_32.png", "logo_16.png")]
            self.iconphoto(True, *self._icons)
        except tk.TclError:
            pass
        if sys.platform.startswith("win") and os.path.exists(ico):
            try:
                self.iconbitmap(default=ico)
            except tk.TclError:
                pass

    def _show_logo(self):
        """The header logo, drawn at a size that suits the text size (never shrunk by dropping pixels)."""
        want = 48 * getattr(self, "ui_scale", 1.0) * (0.7 if getattr(self, "compact", False) else 1.0)
        size = min((32, 48, 64), key=lambda s: abs(s - want))     # the nearest drawn size (never enlarged)
        name = {32: "logo_32.png", 48: "logo_48.png", 64: "logo.png"}[size]
        try:
            self._logo = tk.PhotoImage(file=os.path.join(ASSETS, name))
            self._logo_label.configure(image=self._logo)
        except tk.TclError:
            pass

    # ------------------------------------------------------- drag & drop
    def _load_dnd(self) -> str:
        """Load tkdnd (no admin rights needed); '' if drag and drop is unavailable. A failed load is tried once more
        (it once failed for one window on a busy test PC and loaded for the next), and the reason it could not be
        loaded goes in the error log, so a session without drops can be explained."""
        problem: Exception | None = None
        for _attempt in range(2):
            try:
                from tkinterdnd2 import DND_FILES, TkinterDnD
                require_tkdnd(self)
                _keep_dropped(TkinterDnD.DnDWrapper)
                return DND_FILES
            except Exception as exc:   # drag and drop unavailable - the Browse buttons still work
                problem = exc
        errorlog.write(f"Drag and drop could not be loaded (files can still be chosen with Browse): {problem!r}")
        return ""


_TKDND_FOLDERS = {"AMD64": "win-x64", "ARM64": "win-arm64", "x86": "win-x86"}


def require_tkdnd(root) -> str:
    """Load tkdnd into `root`, as tkinterdnd2's own `_require` does but without asking Windows what machine it is:
    that (platform.system / platform.machine) runs two WMI queries, about 40 ms of every start. Windows names the
    process's own architecture in PROCESSOR_ARCHITECTURE, which is what tkinterdnd2 uses there too. Anything else
    (another system, an architecture without a build here) is left to tkinterdnd2."""
    import tkinterdnd2
    from tkinterdnd2 import TkinterDnD
    folder = _TKDND_FOLDERS.get(os.environ.get("PROCESSOR_ARCHITECTURE", "")) if sys.platform == "win32" else None
    base = os.path.join(os.path.dirname(tkinterdnd2.__file__), "tkdnd")
    if folder is not None and int(str(root.tk.call("info", "tclversion")).split(".")[0]) >= 9 and \
            os.path.isdir(os.path.join(base, folder + "-tcl9")):
        folder += "-tcl9"                            # (the exe keeps only this one: PKG-1)
    if folder is None or not os.path.isdir(os.path.join(base, folder)):
        version = TkinterDnD._require(root)
        keep_focus_while_dragging(root)
        return version
    root.tk.call("lappend", "auto_path", os.path.join(base, folder))
    read_tkdnd_index(root, os.path.join(base, folder))
    try:
        version = root.tk.call("package", "require", "tkdnd")
    except tk.TclError as exc:                       # (as tkinterdnd2 says it, with Tcl's reason)
        raise RuntimeError(f"Unable to load tkdnd library: {exc}")
    TkinterDnD.TkdndVersion = version
    keep_focus_while_dragging(root)
    return version


_NO_FOCUS = """
if {[llength [info procs ::tkdnd::olednd::HandleDragEnter]]} {
    set tpt_args {}
    foreach tpt_a [info args ::tkdnd::olednd::HandleDragEnter] {
        if {[info default ::tkdnd::olednd::HandleDragEnter $tpt_a tpt_d]} {
            lappend tpt_args [list $tpt_a $tpt_d]
        } else {
            lappend tpt_args $tpt_a
        }
    }
    proc ::tkdnd::olednd::HandleDragEnter $tpt_args \
        [string map [list {focus $drop_target} {}] [info body ::tkdnd::olednd::HandleDragEnter]]
    unset -nocomplain tpt_args tpt_a tpt_d
}
"""


def keep_focus_while_dragging(root):
    """tkdnd on Windows gives the keyboard focus to each drop target files are dragged over (its HandleDragEnter
    calls 'focus'), so dragging files across the window left the focus on, say, a Browse button, and Alt+Tab back
    with Space then opened a file dialog. The drop does not need the focus, so that call is taken out."""
    try:
        root.tk.eval(_NO_FOCUS)
    except tk.TclError:
        pass


def read_tkdnd_index(root, folder: str, tries: int = 10, wait_s: float = 0.05):
    """Read tkdnd's pkgIndex.tcl from `folder` into `root` (which tells Tcl where the package is) before it is
    required. Left to Tcl's own search of auto_path, an index file Windows will not open just then (another program
    reading it at that moment, antivirus say) is skipped without a word (package.tcl: 'trap {POSIX EACCES} ...
    silently ignore'), and 'package require' then says it cannot find tkdnd: drag and drop went missing now and then
    on a busy PC. Here such a refusal is tried again a few times, and anything else is an error that says what went
    wrong. Under load Tcl has also said the file was not there while it was (2026-12-06, a parallel test run; the
    same kind of fault as TEST-49): that is tried again too, but only while Python can see the file, so an index
    that is really missing is said at once."""
    import time
    lambda_ = ("dir", "source -encoding utf-8 [file join $dir pkgIndex.tcl]")    # $dir is what the index expects
    for attempt in range(tries):
        try:
            root.tk.call("apply", lambda_, folder)
            return
        except tk.TclError as exc:
            said = str(exc).lower()
            passing = "permission denied" in said or (
                "no such file" in said and os.path.isfile(os.path.join(folder, "pkgIndex.tcl")))
            if attempt == tries - 1 or not passing:
                raise RuntimeError(f"Unable to load tkdnd library: {exc}")
            time.sleep(wait_s)


# ------------------------------------------------------- files brought in are kept (rstools.imported)
_DROPS = ("<<Drop>>", "<<Drop:DND_Files>>")


def keep_chosen_files() -> None:
    """Every file chosen with a Browse button (anywhere in the app) is copied into the data folder's Imported files
    in the background; the app carries on with the file chosen. Done once, here, so no Browse button is missed."""
    from tkinter import filedialog
    from rstools.imported import keep
    if getattr(filedialog, "_tpt_keeps", False):
        return

    def one(ask):
        def wrapped(*a, **kw):
            got = ask(*a, **kw)
            if isinstance(got, str) and got:
                keep([got])
            return got
        return wrapped

    def many(ask):
        def wrapped(*a, **kw):
            got = ask(*a, **kw)
            if isinstance(got, (tuple, list)) and got:
                keep([p for p in got if isinstance(p, str)])
            return got
        return wrapped

    filedialog.askopenfilename = one(filedialog.askopenfilename)        # type: ignore[assignment]
    filedialog.askopenfilenames = many(filedialog.askopenfilenames)     # type: ignore[assignment]
    filedialog._tpt_keeps = True                                         # type: ignore[attr-defined]


def _keep_dropped(wrapper) -> None:
    """Every file (or folder's files) dropped on any part of the window is copied into Imported files too."""
    from rstools.imported import keep
    if getattr(wrapper, "_tpt_keeps", False):
        return
    bind = wrapper.dnd_bind

    def dnd_bind(self, sequence=None, func=None, add=None):
        if func is not None and sequence in _DROPS:
            inner = func

            def func(event, inner=inner, widget=self):
                try:
                    keep(list(widget.tk.splitlist(event.data)))
                except Exception:                        # (never stops the drop itself)
                    pass
                return inner(event)
        return bind(self, sequence, func, add)

    wrapper.dnd_bind = dnd_bind
    wrapper._tpt_keeps = True
