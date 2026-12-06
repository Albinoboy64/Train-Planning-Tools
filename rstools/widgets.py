"""Small reusable widgets for the Train Planning Tools window."""
from __future__ import annotations

import sys
import time
from functools import partial
import tkinter as tk
from tkinter import ttk
from typing import Callable, List, Optional, Sequence, Tuple

from rstools.theme import Frame as PlainFrame


class ScrollPage(PlainFrame):
    """A notebook page whose contents scroll when the window is too small to show them all,
    and otherwise stretch to fill it (so logs and lists still grow with the window). The page and the frame its
    contents sit in are plain frames (theme.Frame), drawn in one call each; given body_padding, the contents' frame
    is a ttk.Frame with that padding (which grows with the scaling, see theme.scale_spacing)."""

    def __init__(self, master, body_padding=None, **kw):
        super().__init__(master, **kw)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.body: tk.Frame | ttk.Frame = (PlainFrame(self.canvas) if body_padding is None else
                                           ttk.Frame(self.canvas, padding=body_padding))
        self._win = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.canvas.bind("<Configure>", self._fit)
        self.body.bind("<Configure>", self._fit)
        self.bind("<Map>", self._fit, add="+")       # shown: the scrollbar decided at the size it is shown at
        # one list (and wheel handler) for the whole app, Settings' pages included, so a second window's page
        # does not take the wheel over drop-downs away from the main window's
        root = self.nametowidget(".")
        pages = root.__dict__.setdefault("_scroll_pages", [])
        if not root.__dict__.get("_scroll_bound"):  # one wheel handler for every page: finds the page under the mouse
            root.__dict__["_scroll_bound"] = True
            # (a precision touchpad's two-finger scroll comes as <TouchpadScroll> in Tk 9, not as the wheel)
            for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>", "<TouchpadScroll>"):
                self.bind_all(seq, lambda e, pages=pages: ScrollPage._route(pages, e), add="+")
                # the wheel over a drop-down scrolls the page: Tk's own binding would change the choice (and
                # with it the task, clearing the files chosen) as the pointer passes over it
                self.bind_class("TCombobox", seq, lambda e, pages=pages: (ScrollPage._route(pages, e), "break")[1])
        pages.append(self)
        self.bind("<Destroy>", lambda e: e.widget is self and self in pages and pages.remove(self), add="+")

    @staticmethod
    def _route(pages, event):
        try:
            widget = event.widget.winfo_containing(event.x_root, event.y_root)
        except (tk.TclError, KeyError, AttributeError):
            return
        while widget is not None:
            if widget in pages:
                return widget._wheel(event)
            widget = widget.master

    def _fit(self, _e=None):
        if not self.winfo_ismapped():
            return          # a page not shown (or not yet: its canvas is 1 pixel high): decided when it is
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        need = self.body.winfo_reqheight()
        self.canvas.itemconfigure(self._win, width=width, height=max(height, need))
        self.canvas.configure(scrollregion=(0, 0, width, max(height, need)))
        if need > height + 1:
            self.bar.grid(row=0, column=1, sticky="ns")
        else:
            self.bar.grid_remove()
            self.canvas.yview_moveto(0)

    def _wheel(self, event):
        """Scroll the page under the pointer (not the log or a drop-down list)."""
        if not self.bar.winfo_ismapped() or isinstance(event.widget, (tk.Text, tk.Listbox, ttk.Treeview)):
            return
        if is_touchpad(event):
            scroll_by_pixels(self.canvas, -touchpad_deltas(self, event)[1])
            return
        if getattr(event, "num", None) in (4, 5):
            step = -1 if event.num == 4 else 1
        else:
            step = -1 if event.delta > 0 else 1
            if sys.platform == "darwin":
                step = -event.delta
        self.canvas.yview_scroll(step * 3, "units")


def is_touchpad(event) -> bool:
    """A precision touchpad's scroll (Tk 9's <TouchpadScroll>), not a mouse wheel's."""
    return str(getattr(event, "type", "")) in ("TouchpadScroll", "39")


def touchpad_deltas(widget, event) -> Tuple[int, int]:
    """(across, down) of a <TouchpadScroll>, in pixels at the display's scaling (as Tk's own lists scroll)."""
    dx, dy = (int(v) for v in widget.tk.splitlist(widget.tk.call("tk::PreciseScrollDeltas", event.delta)))
    return (int(float(widget.tk.call("tk::ScaleNum", dx))), int(float(widget.tk.call("tk::ScaleNum", dy))))


def scroll_by_pixels(canvas, pixels: int):
    """Scroll a canvas down by `pixels` (a canvas itself scrolls only by units or pages)."""
    region = canvas.cget("scrollregion").split()
    height = float(region[3]) - float(region[1]) if len(region) == 4 else 0.0
    if height > 0 and pixels:
        canvas.yview_moveto(canvas.yview()[0] + pixels / height)


_OPEN_POPUPS: set = set()          # drop-down lists open now (suggestion lists, combobox popdowns)
_SHOWN_TIPS: list = []             # tooltips on screen now
_WAITING_TIPS: set = set()         # tooltips about to show (the mouse is resting on their widget)
_TAB_AT = [-1e9]                   # when Tab (or Shift+Tab) was last pressed: focus that follows it shows the tip
_TAB_BACK = [False]                # ...and whether it was Shift+Tab (a row of pills is then entered at its end)
_TAB_WATCHED: set = set()          # the Tk interpreters whose Tab presses are timed
KEY_TIP_MS = 8000                  # a tip shown for the keyboard goes after this long


def _tab_pressed(back: bool) -> None:
    _TAB_AT[0] = time.monotonic()
    _TAB_BACK[0] = back


def _watch_tab(widget) -> None:
    """Time each Tab press in this widget's window (once per Tk interpreter)."""
    try:
        key = str(widget.tk)
        if key in _TAB_WATCHED:
            return
        # only Tk's own traversal events: a <Shift-KeyPress-Tab> binding on the 'all' tag (as there was from 3.42.97)
        # outranks Tk's <<PrevWindow>> there, so Shift+Tab moved nowhere anywhere in the app
        widget.bind_all("<<NextWindow>>", lambda _e: _tab_pressed(False), add="+")
        widget.bind_all("<<PrevWindow>>", lambda _e: _tab_pressed(True), add="+")
        _TAB_WATCHED.add(key)
    except tk.TclError:
        pass


# A tooltip's events reach it through one bind tag, bound once per Tk interpreter, not through seven bindings of
# its own on its widget: the app has over 500 tips, and each binding is a Tcl command made at start-up (and kept)
TIP_TAG = "TPTTip"
_TIP_EVENTS = (("<Enter>", "_schedule"), ("<Leave>", "hide"), ("<ButtonPress>", "_pressed"),
               ("<Destroy>", "hide"),          # no pending tip left to fire after the widget goes
               ("<FocusIn>", "_focused"),       # reached with Tab: the same help as for the mouse
               ("<FocusOut>", "hide"), ("<KeyPress>", "_key"))      # typing in the box: the tip goes


def _tips_of(widget) -> dict:
    """The tooltips of this widget's Tk interpreter by widget path; the widget gets the tooltips' bind tag (just
    after its own, where its own bindings were), and the tag's bindings are made the first time."""
    root = widget._root()
    known: dict[str, list] | None = root.__dict__.get("_tpt_tips")
    if known is not None:
        tips = known
    else:
        tips = {}
        root.__dict__["_tpt_tips"] = tips

        def handler(method):
            def run(event):
                for tip in list(tips.get(str(event.widget), ())):
                    getattr(tip, method)(event)
                if method == "hide" and event.type == tk.EventType.Destroy:
                    tips.pop(str(event.widget), None)           # gone with its widget
            return run
        for seq, method in _TIP_EVENTS:
            root.bind_class(TIP_TAG, seq, handler(method))
    tags = widget.bindtags()
    if TIP_TAG not in tags:
        widget.bindtags(tags[:1] + (TIP_TAG,) + tags[1:])
    return tips


def has_focus(widget) -> bool:
    """Whether `widget` has the keyboard focus. (focus_get() raises KeyError while the focus is in a window tkinter
    did not make, such as a drop-down box's list.)"""
    try:
        return str(widget.tk.call("focus")) == str(widget)
    except tk.TclError:
        return False


def close_popups() -> None:
    """Close every suggestion list and tooltip on screen or about to show. Called when the task or tab changes,
    the saved settings are loaded or the window moves: these are windows of their own, so they would otherwise
    stay on screen over controls that are no longer there."""
    from rstools import autocomplete
    autocomplete.close_all()
    for tip in list(_SHOWN_TIPS) + list(_WAITING_TIPS):
        try:
            tip.hide()
        except tk.TclError:
            pass


def popup_opened(popup) -> None:
    """A drop-down list has opened: hide every tip, and show none while it is open (a tip would cover it)."""
    _OPEN_POPUPS.add(str(popup))
    for tip in list(_SHOWN_TIPS):
        tip.hide()


def popup_closed(popup) -> None:
    _OPEN_POPUPS.discard(str(popup))


def popup_open() -> bool:
    return bool(_OPEN_POPUPS)


def jump_on_click(scale: ttk.Scale) -> None:
    """A click on a slider's trough moves the grip straight there, and it can be dragged on from there. Tk's own
    click only creeps one step at a time (one second on the track map's 30-hour slider); its jump is the middle
    button, which few people know of."""
    def press(event):
        try:
            scale.focus_set()
            scale.tk.call("ttk::scale::Jump", scale, event.x, event.y)
        except tk.TclError:
            return None                              # (no such command in this Tk: its own click is used)
        return "break"
    scale.bind("<Button-1>", press)


def guard_popdown(combo) -> None:
    """Tell the tooltips when a combobox's own drop-down list opens and closes (see popup_opened). One class binding
    per Tk interpreter covers every combobox's list (Tk makes each list, of class ComboboxPopdown, when it is first
    opened), so no list is made before it is needed (25 at start-up took about 0.12 s)."""
    try:
        if combo.tk.call("info", "exists", "::tpt_popdown_guarded"):
            return
        for seq, seen in (("<Map>", popup_opened), ("<Unmap>", popup_closed), ("<Destroy>", popup_closed)):
            combo.bind_class("ComboboxPopdown", seq, lambda e, seen=seen: seen(e.widget), add="+")
        combo.tk.call("set", "::tpt_popdown_guarded", 1)
    except tk.TclError:
        pass


class Tooltip:
    """Help text shown when the mouse rests on a widget (after a short delay, kept on screen). No tip is shown
    while a drop-down list is open, so it never covers the list."""
    DELAY_MS = 450
    tip: Optional[tk.Toplevel]

    # where to show the tip, for a control with parts (widgets.CheckGrid): () -> (x, y below, y above) on screen
    place: Optional[Callable[[], Tuple[int, int, int]]] = None

    def __init__(self, widget, text: str, delay: int = 0):
        self.widget, self.text, self.tip, self._after = widget, text, None, None
        self.delay = delay or self.DELAY_MS
        _tips_of(widget).setdefault(str(widget), []).append(self)
        _watch_tab(widget)

    _press_at = -1e9
    _by_key = False

    def _pointer_over(self) -> bool:
        """The mouse is on the widget (or a part of it). A window opened over the widget hides the mouse leaving
        it, so its Enter can come again when that window closes with the mouse elsewhere (audit 2: a tip then
        stayed on screen until the mouse came back to its widget)."""
        try:
            under = self.widget.winfo_containing(*self.widget.winfo_pointerxy())
        except (tk.TclError, KeyError):
            return False
        while under is not None:
            if under is self.widget:
                return True
            under = under.master
        return False

    def _pressed(self, _e=None):
        self._press_at = time.monotonic()
        self.hide()

    def _focused(self, event=None):
        """Keyboard focus came to the widget itself (not a click, which hides the tip): show it after the delay."""
        if event is not None and getattr(event, "widget", self.widget) is not self.widget:
            return
        if time.monotonic() - self._press_at < 0.5:        # focus from a click: no tip
            return
        # UI-1: only focus that Tab brought here. Focus also comes back when a drop-down list, a dialog or the
        # minimised window closes; a tip shown then stayed on screen, over the next field, until focus moved on
        if time.monotonic() - _TAB_AT[0] > 0.5:
            return
        self._schedule(by_key=True)

    def _key(self, event=None):
        if getattr(event, "keysym", "") not in ("Tab", "ISO_Left_Tab"):
            self.hide()

    def _schedule(self, _e=None, by_key: bool = False):
        self._cancel()
        self._by_key = by_key
        self._after = self.widget.after(self.delay, self._timed)
        _WAITING_TIPS.add(self)

    def _cancel(self):
        _WAITING_TIPS.discard(self)
        if self._after:
            try:
                self.widget.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None

    def _timed(self):
        """The delay is over: shown if the mouse is still on the widget (or the keyboard brought it there)."""
        self._after = None
        _WAITING_TIPS.discard(self)
        if self._by_key or self._pointer_over():
            self.show()

    def show(self, _e=None):
        self._cancel()                                   # shown now (a click on a caption): no timer left waiting
        if self.tip or not self.text or popup_open():
            return
        try:
            if not self.widget.winfo_ismapped():         # its control was hidden meanwhile (a task change)
                return
        except tk.TclError:
            return
        try:
            root = self.widget.winfo_toplevel()
            p = getattr(root, "palette", None) or {"tip": "#FFFFE1", "fg": "#1B1B1B", "border": "#C4C4C4"}
            self.tip = tk.Toplevel(self.widget)
            self.tip.wm_overrideredirect(True)
            try:
                self.tip.wm_attributes("-topmost", True)
            except tk.TclError:
                pass
            from rstools.theme import px, round_popup
            edge = 0 if round_popup(self.tip, p["border"]) else 1      # Windows 11 draws a rounded edge
            tk.Label(self.tip, text=self.text, background=p["tip"], foreground=p["fg"], relief="solid", bd=edge,
                     wraplength=px(self.widget, 380), justify="left", padx=px(self.widget, 7),
                     pady=px(self.widget, 4)).pack()
            self.tip.update_idletasks()
            w, h = self.tip.winfo_reqwidth(), self.tip.winfo_reqheight()
            if self.place is not None:
                x, y, above = self.place()
            else:
                x = self.widget.winfo_rootx() + 16
                y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
                above = self.widget.winfo_rooty() - 4
            from rstools.theme import screen_area
            left, _top, right, bottom = screen_area(self.widget)        # the display the window is on
            x = max(left, min(x, right - w - 8))
            if y + h > bottom - 8:                  # no room below: show above the widget
                y = above - h
            self.tip.wm_geometry(f"+{x}+{y}")
            _SHOWN_TIPS.append(self)
            if self._by_key and not self._pointer_over():  # not one the mouse can take away: it goes by itself
                tip = self.tip
                self.widget.after(KEY_TIP_MS, lambda: self.tip is tip and self.hide())
        except tk.TclError:
            self.tip = None

    def hide(self, _e=None):
        self._cancel()
        if self in _SHOWN_TIPS:
            _SHOWN_TIPS.remove(self)
        if self.tip:
            try:
                self.tip.destroy()
            except tk.TclError:
                pass
            self.tip = None


def watch(var: tk.Variable, owner: tk.Misc, callback: Callable[[], object]) -> str:
    """var.trace_add('write') for as long as `owner` lives: the trace is removed when `owner` is destroyed. Tcl
    holds a trace's callback, so one left on a window that has closed keeps that window's Python side and its
    variables in memory for as long as the app is open. Returns the trace's name."""
    name = var.trace_add("write", lambda *_a: callback())
    owner_name = str(owner)

    def gone(event):
        if str(event.widget) == owner_name:
            try:
                var.trace_remove("write", name)
            except tk.TclError:
                pass
    owner.bind("<Destroy>", gone, add="+")
    return name


def local_folder_box(entry, var):
    """An output folder box that only takes a folder on this PC: a network or shared drive (chosen, typed or
    from saved settings) is refused, and the box is left blank, which saves to Downloads."""
    from tkinter import messagebox
    from rstools.fsutil import NETWORK_REFUSED, is_network_path
    busy: List[int] = []

    def check(_e=None):
        if busy or not is_network_path(var.get()):
            return
        busy.append(1)
        try:
            var.set("")
            messagebox.showwarning(f"{_app_name()} - Output folder", NETWORK_REFUSED, parent=entry)
        finally:
            busy.clear()

    def written(*_a):                       # chosen with Browse or loaded: checked straight away
        try:
            if entry.focus_get() is not entry:
                entry.after_idle(check)
        except (tk.TclError, KeyError):
            pass
    entry.bind("<FocusOut>", check, add="+")                   # typed: checked when the box is left
    var.trace_add("write", written)
    Tooltip(entry, "Leave blank to save to your Downloads folder. Outputs are saved on this PC only, never on a "
                   "network or shared drive.")
    return entry


class QueuePump:
    """Reads the tabs' worker queues on the window's thread: often while work is going on (or has just been
    started), otherwise about once a second - so an idle window costs next to nothing. Each tab adds its
    queue with add(); kick() after starting a worker thread."""
    FAST_MS, SLOW_MS, LINGER_S = 60, 1000, 2.0

    def __init__(self, root):
        self.root = root
        self.parts: List[tuple] = []           # (queue, handle, busy)
        self._after: Optional[str] = None
        self._fast_until = 0.0
        self._due = 0.0
        self._threads: list = []

    def start(self, target: Callable, *args):
        """Run `target(*args)` on a helper thread; the queues are read often until it has finished, so what it
        sends shows at once (not up to a second later)."""
        import threading
        t = threading.Thread(target=target, args=args, daemon=True)
        self._threads = [x for x in self._threads if x.is_alive()] + [t]
        t.start()
        self.kick()

    def add(self, q, handle: Callable[[], None], busy: Callable[[], bool] = lambda: False):
        self.parts.append((q, handle, busy))
        self.kick()

    def kick(self):
        """Work was just started: look at the queues soon and often for a while."""
        self._fast_until = time.monotonic() + self.LINGER_S
        self._schedule(self.FAST_MS)

    def _schedule(self, ms: int):
        due = time.monotonic() + ms / 1000
        if self._after is not None:
            if self._due <= due:
                return
            try:
                self.root.after_cancel(self._after)
            except tk.TclError:
                pass
        self._due = due
        try:
            self._after = self.root.after(ms, self._tick)
        except tk.TclError:                    # the window is closing
            self._after = None

    TELL_EVERY_S = 60.0                    # a handler failing again and again is said once a minute at most

    def _tell_failure(self, where: str):
        """Say (after this tick, never inside it) that something went wrong and where the details are, so a
        failure is not silent; the app carries on."""
        now = time.monotonic()
        if now - getattr(self, "_told", -1e9) < self.TELL_EVERY_S:
            return
        self._told = now

        def tell():
            from tkinter import messagebox
            from rstools.branding import APP_NAME
            try:
                messagebox.showwarning(APP_NAME, "Something went wrong - the app carries on."
                                       + (f"\n\nThe details were saved to:\n{where}" if where else ""),
                                       parent=self.root)
            except tk.TclError:
                pass
        try:
            self.root.after_idle(tell)
        except tk.TclError:
            pass

    def _tick(self):
        self._after = None
        self._schedule(self.FAST_MS)           # before the handlers: one may open a message box (a nested event
        active = time.monotonic() < self._fast_until    # loop), and the other tabs must still be read meanwhile
        threads = self._threads
        if threads:
            self._threads = [t for t in threads if t.is_alive()]
            active = active or bool(self._threads)            # a helper thread may still send something
        handling = self.__dict__.setdefault("_handling", set())
        for q, handle, busy in self.parts:
            had = not q.empty()
            if had and id(q) not in handling:  # a tab whose handler is showing a message box waits for it
                handling.add(id(q))
                try:
                    handle()
                except Exception:              # one tab's failure must not stop the others being read
                    import traceback
                    from rstools import errorlog
                    self._tell_failure(errorlog.write(traceback.format_exc()))
                finally:
                    handling.discard(id(q))
            try:
                active = active or had or busy()
            except Exception:
                pass
        if not active and self._after is not None:     # nothing going on: look again less often
            try:
                self.root.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None
        if self._after is None:
            self._schedule(self.SLOW_MS)

    def wait(self, timeout: float) -> bool:
        """Wait up to `timeout` seconds in all for the helper threads to finish (the window is closing and their
        runs were told to stop, so a save in progress can remove its temporary file). True if they all did."""
        end = time.monotonic() + timeout
        for t in list(self._threads):
            t.join(max(0.0, end - time.monotonic()))
        self._threads = [t for t in self._threads if t.is_alive()]
        return not self._threads

    def stop(self):
        if self._after is not None:
            try:
                self.root.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None


class Progress:
    """A progress bar that shows real progress steadily: during a run it never goes back, it is redrawn only
    when it has moved visibly, and the status text changes only when the message does. With `taskbar`, the window's
    taskbar button shows the same progress while a run goes (rstools.taskbar; the window clears it when the run ends,
    gui_shell.set_busy). Live View's refreshes leave it out: they run whenever a file is saved."""

    def __init__(self, bar: ttk.Progressbar, label=None, taskbar: bool = False):
        self.bar, self.label, self.taskbar = bar, label, taskbar
        self._live = False               # a run is going (begin() to finish())
        self.mirrors: list = []          # other bars showing the same progress (the Live View's pop-out window)
        self.started = time.monotonic()
        self.value = 0.0
        self._shown = -1.0
        self._msg: Optional[str] = None

    def begin(self, msg: str = ""):
        self.started = time.monotonic()
        self.value = 0.0
        self._msg = None
        self._live = True
        self._draw(0.0)
        self.message(msg)

    def set(self, fraction: float, msg: Optional[str] = None):
        f = min(max(float(fraction), self.value), 1.0)
        self.value = f
        if f - self._shown >= 0.004 or (f >= 1.0 > self._shown):
            self._draw(f)
        if msg:
            self.message(msg)

    EMPTY_AFTER_MS = 700

    def finish(self, ok: bool = True):
        """The run ended: the bar fills (when it went well), then empties a moment later (UI audit C3: a full bar
        left in the accent colour, red for many users, read as a failure); the line beside it says how it went."""
        self._live = False               # first: the window has cleared the taskbar button already (set_busy)
        if ok:
            self.set(1.0)
        started = self.started

        def empty():
            if self.started == started:               # no new run has begun meanwhile
                self.value = 0.0
                self._draw(0.0)
        try:
            self.bar.after(self.EMPTY_AFTER_MS, empty)
        except (tk.TclError, AttributeError):
            pass

    def took(self) -> str:
        """'Finished in 3.2 s' (or '2 min 5 s'): how long the run took since begin()."""
        return "Finished in " + duration(time.monotonic() - self.started)

    def message(self, msg: str):
        if self.label is not None and msg and msg != self._msg:
            self._msg = msg
            self.label.configure(text=msg)

    def _draw(self, f: float):
        self._shown = f
        for bar in [self.bar, *self.mirrors]:
            bar["value"] = f
        if self.taskbar and self._live:
            from rstools import taskbar
            taskbar.show(self.bar, f)


def duration(seconds: float) -> str:
    """3.2 s, 45 s, 2 min 5 s."""
    if seconds < 10:
        return f"{seconds:.1f} s"
    if seconds < 60:
        return f"{seconds:.0f} s"
    m, s = divmod(int(round(seconds)), 60)
    return f"{m} min {s} s"


def log_box(parent, **grid) -> tk.Text:
    """The run log of a tab, gridded with `grid`: coloured by the theme (theme.style_text), a scroll bar only
    when the text is longer than the box, and a short hint while it is empty."""
    from rstools import theme
    f = theme.Frame(parent)
    f.grid(**grid)
    f.columnconfigure(0, weight=1)
    f.rowconfigure(0, weight=1)
    text = tk.Text(f, height=4, wrap="word", font="TkFixedFont", state="disabled", relief="flat", borderwidth=1,
                   highlightthickness=1, padx=6, pady=4)
    text.grid(row=0, column=0, sticky="nsew")
    sb = ttk.Scrollbar(f, orient="vertical", command=text.yview)
    sb.grid(row=0, column=1, sticky="ns")

    def scrolled(lo, hi):
        (sb.grid_remove if float(lo) <= 0.0 and float(hi) >= 1.0 else sb.grid)()
        sb.set(lo, hi)
    text.configure(yscrollcommand=scrolled)
    return text


STRIPE, HOVER = "stripe", "hover"           # a table's shaded rows and the row under the pointer


def table_look(tree: ttk.Treeview) -> ttk.Treeview:
    """Shade the row under the pointer of a table (its rows shaded every other one by `stripe_tag` or `restripe`,
    and both colours set by `table_colours`). Open or closed rows shade the rows below them again."""
    shown: List[str] = []
    tree._table_look = True                             # type: ignore[attr-defined]  # recoloured with the theme

    def leave(_e=None):
        for iid in shown:
            if tree.exists(iid):
                tree.item(iid, tags=[t for t in tree.item(iid, "tags") if t != HOVER])
        shown.clear()

    def motion(e):
        iid = tree.identify_row(e.y)
        if shown and shown[0] == iid:
            return
        leave()
        if iid:
            tree.item(iid, tags=[*tree.item(iid, "tags"), HOVER])
            shown.append(iid)
    tree.bind("<Motion>", motion, add="+")
    tree.bind("<Leave>", leave, add="+")
    def again():
        if tree.winfo_exists():
            restripe(tree)
    for seq in ("<<TreeviewOpen>>", "<<TreeviewClose>>"):         # sent before the row opens or closes
        tree.bind(seq, lambda _e: tree.after_idle(again), add="+")
    return tree


def table_colours(tree: ttk.Treeview, p: dict) -> None:
    """The hover and shaded-row colours of a table (set again with each theme). Tk 9 shows the colour of the tag
    made first, so call this after the table's own row colours (a changed or added row keeps its colour) and before
    any row is filled."""
    from rstools import theme
    theme.table_colours(tree, p)


def stripe_tag(index: int) -> tuple:
    """The tag for a flat table's row at `index` (0 first): every other row shaded."""
    return (STRIPE,) if index % 2 else ()


def restripe(tree: ttk.Treeview) -> None:
    """Shade every other row as shown, the rows under an open row included; other tags are kept."""
    n = 0

    def walk(parent: str):
        nonlocal n
        for iid in tree.get_children(parent):
            tags = [t for t in tree.item(iid, "tags") if t != STRIPE] + ([STRIPE] if n % 2 else [])
            tree.item(iid, tags=tags)
            n += 1
            if tree.item(iid, "open"):
                walk(iid)
    walk("")


class Banner(ttk.Frame):
    """A message bar across the window (Windows 11's InfoBar): how a run ended, with its warnings, in the window
    rather than in a message box that has to be closed before anything else can be done. Tinted by its kind
    ('warn', 'error' or 'ok'), a few lines long ('Show all' gives the whole text), and closed with its cross
    (or replaced by the next message). Packed above `before` when shown, out of the layout when not."""

    LINES = 6                                   # lines shown in the bar; longer messages get 'Show all'
    KINDS = {"warn": ("Warn", "warning"), "error": ("Error", "error"), "ok": ("Ok", "success")}

    def __init__(self, master, before):
        super().__init__(master, padding=(12, 8, 8, 8))
        from rstools import theme
        self._before = before
        self._full = ""
        self._title_text = ""
        self.columnconfigure(1, weight=1)
        self.icon = ttk.Label(self)
        self.icon.grid(row=0, column=0, rowspan=2, sticky="n", padx=(0, 10), pady=(1, 0))
        self.title = ttk.Label(self, text="")
        self.title.grid(row=0, column=1, sticky="w")
        self.text = ttk.Label(self, text="", justify="left", wraplength=theme.px(self, 900))
        self.text.grid(row=1, column=1, sticky="w", pady=(2, 0))
        self.more = ttk.Label(self, text="Show all", cursor="hand2", takefocus=True)
        for seq in ("<Button-1>", "<Return>", "<space>"):
            self.more.bind(seq, lambda _e: self.show_all())
        self.close_btn = ttk.Label(self, cursor="hand2", takefocus=True)
        self.close_btn.grid(row=0, column=2, rowspan=2, sticky="ne", padx=(8, 0))
        for seq in ("<Button-1>", "<Return>", "<space>"):
            self.close_btn.bind(seq, lambda _e: self.hide())
        Tooltip(self.close_btn, "Close this message")
        self._wrap_for = (0, 0)                     # the width and margin the text was last wrapped for
        self.bind("<Configure>", self._rewrap, add="+")

    def _rewrap(self, event):
        """The text wrapped to the bar's width: only when the width changed (a change of height, from the text
        itself, needs nothing)."""
        from rstools import theme
        margin = theme.px(self, 90)                 # (grows with the text size)
        if event.widget is self and (event.width, margin) != self._wrap_for:
            self._wrap_for = (event.width, margin)
            self.text.configure(wraplength=max(event.width - margin, 200))

    def show(self, title: str, text: str, kind: str = "warn"):
        from rstools import icons
        look, icon = self.KINDS.get(kind, self.KINDS["warn"])
        self._full, self._title_text = text, title
        lines = text.strip().splitlines()
        short = "\n".join(lines[:self.LINES]) + ("\n..." if len(lines) > self.LINES else "")
        self.configure(style=f"Banner{look}.TFrame")
        self.icon.configure(image=icons.image(self, icon, kind if kind != "ok" else "ok", 1.3),
                            style=f"Banner{look}.TLabel")
        self.title.configure(text=title, style=f"Banner{look}Title.TLabel")
        self.text.configure(text=short, style=f"Banner{look}.TLabel")
        self.close_btn.configure(image=icons.image(self, "clear"), style=f"Banner{look}.TLabel")
        self.more.configure(style=f"Banner{look}Link.TLabel")
        if len(lines) > self.LINES:
            self.more.grid(row=2, column=1, sticky="w", pady=(4, 0))
        else:
            self.more.grid_remove()
        if not self.winfo_manager():
            self.pack(fill="x", padx=12, pady=(6, 2), before=self._before)

    def hide(self):
        self.pack_forget()

    def shown(self) -> bool:
        return bool(self.winfo_manager())

    def show_all(self):
        from tkinter import messagebox
        messagebox.showinfo(self._title_text, self._full, parent=self.winfo_toplevel())


def autohide(bar: ttk.Scrollbar) -> Callable[[str, str], None]:
    """A scroll command for a gridded scrollbar that hides the bar while everything fits and shows it again when
    something does not (use it only where hiding the bar cannot change what fits the other way, e.g. a sideways
    bar under a table: hiding it gives the table height, never width)."""
    def set_(first, last):
        if float(first) <= 0.0 and float(last) >= 1.0:
            if bar.winfo_manager():
                bar.grid_remove()
        elif not bar.winfo_manager():
            bar.grid()
        bar.set(first, last)
    return set_


def debounce(widget, name: str, ms: int, fn: Callable[[], None]):
    """Run fn() once, `ms` after the last of a burst of calls (e.g. each key typed in a box)."""
    jobs = widget.__dict__.setdefault("_debounce_jobs", {})
    if jobs.get(name):
        try:
            widget.after_cancel(jobs[name])
        except tk.TclError:
            pass

    def run():
        jobs[name] = None
        fn()
    jobs[name] = widget.after(ms, run)


DAY_PICKS = (("All", lambda d: True), ("Weekdays", lambda d: d < 5), ("Weekend", lambda d: d >= 5),
             ("None", lambda d: False))


READY = "Ready - press F5 to run"
STOPPED = "Stopped - nothing was saved"
FAILED = "Failed - see the message"


def _app_name() -> str:
    from .branding import APP_NAME
    return APP_NAME


class TaskBox(ttk.Combobox):
    """A read-only drop-down of tasks in groups: a heading line (`-- Group --`) for each group, its tasks indented
    below. Choosing a heading chooses that group's first task. The tasks are identified by their mode key, so
    saved settings do not depend on the wording or order of the list.

        box = TaskBox(parent, [("CWNs", [("compare", "Compare two CWNs"), ...]), ...])
        box.picked()    # the mode just chosen (a heading counts as its group's first task), else None
        box.show(mode)  # select that task's line
    """
    INDENT = "   "

    def __init__(self, master, groups, **kw):
        self.groups = [(g, list(tasks)) for g, tasks in groups]
        self.lines: list = []                  # (text, mode or None for a heading, first mode of its group)
        for group, tasks in self.groups:
            if group:
                self.lines.append((f"── {group} ──", None, tasks[0][0]))
            for mode, label in tasks:
                self.lines.append((self.INDENT * bool(group) + label, mode, mode))
        kw.setdefault("state", "readonly")
        kw.setdefault("height", len(self.lines))      # UI audit C1: every task in sight, no scrolling
        super().__init__(master, values=[t for t, _m, _f in self.lines], **kw)
        try:                                          # Home and End in the open list, as in Windows' own lists
            pop = self.tk.call("ttk::combobox::PopdownWindow", self)
            lb = f"{pop}.f.l"
            self.tk.call("bind", lb, "<Home>", f"{lb} selection clear 0 end; {lb} activate 0; "
                                               f"{lb} selection set 0; {lb} see 0; break")
            self.tk.call("bind", lb, "<End>", f"{lb} selection clear 0 end; {lb} activate end; "
                                              f"{lb} selection set end; {lb} see end; break")
        except tk.TclError:
            pass

    @property
    def tasks(self) -> list:
        """Every (mode, label), in list order."""
        return [(m, lab) for _g, tasks in self.groups for m, lab in tasks]

    def label_of(self, mode: str) -> str:
        return next((t for t, m, _f in self.lines if m == mode), "")

    def picked(self):
        """The mode of the line chosen (the group's first task for a heading), else None."""
        i = self.current()
        if not 0 <= i < len(self.lines):
            return None
        return self.lines[i][2]

    def show(self, mode: str):
        text = self.label_of(mode)
        if text and self.get() != text:
            self.set(text)


def drop_cue(widget, row):
    """While files are dragged over a file box's row (its label, the box, its hint or its Browse button), the box
    shows the accent line it has when typed in (Windows 11's focus line), so it is plain where the files will go; it
    goes when they leave or are dropped. `widget` is already a drop target (tkdnd); `row` is its row's widgets."""
    box = next((w for w in row or () if isinstance(w, ttk.Entry)), None)       # (a combobox is an entry too)
    if box is None:
        return

    def over(event):
        try:
            if not box.instate(["focus"]):
                box.state(["focus"])
        except tk.TclError:
            pass
        return event.action

    def away(event):
        try:
            if box.focus_get() is not box:              # (the box typed in keeps its line)
                box.state(["!focus"])
        except (tk.TclError, KeyError):
            pass
        return event.action
    try:
        # <<DropPosition>>, not <<DropEnter>>: tkdnd's generic code gives the keyboard focus to a widget that binds
        # <<DropEnter>> (its Windows code did so for every drop target: gui_shell.keep_focus_while_dragging)
        widget.dnd_bind("<<DropPosition>>", over, add="+")
        widget.dnd_bind("<<DropLeave>>", away, add="+")
        widget.dnd_bind("<<Drop>>", away, add="+")
    except (tk.TclError, AttributeError):
        pass


def box_of(widget):
    """The entry box a widget stands for: the box itself, or the box a grey hint (Placeholder) is drawn in, so a
    file dropped on the hint goes to its box."""
    hint = getattr(widget, "_placeholder", None)
    return hint.entry if hint is not None else widget


class Placeholder:
    """Greyed text inside an empty entry box (e.g. the name an output gets when the box is left blank); it goes as
    soon as anything is typed. configure(text=...) changes it, so it can stand in for a hint label."""

    def __init__(self, entry, text: str = "", fill: bool = True):
        self.entry, self.text, self.fill = entry, text, fill            # fill=False: only as wide as the text
        self.label = tk.Label(entry, text="", anchor="w", borderwidth=0, padx=0, pady=0, cursor="xterm")
        self.label._placeholder = self         # type: ignore[attr-defined]  # recoloured with the theme
        self.label.bind("<Button-1>", lambda _e: self.entry.focus_set())
        var = self._var = str(entry.cget("textvariable") or "")
        if var:
            entry.tk.call("trace", "add", "variable", var, "write", entry.register(lambda *_a: self._update()))
        entry.bind("<FocusIn>", lambda _e: self._update(), add="+")
        entry.bind("<FocusOut>", lambda _e: self._update(), add="+")
        entry.bind("<Configure>", lambda _e: self._update(), add="+")
        entry.bind("<Map>", lambda _e: self._update(), add="+")
        self._update()

    def configure(self, text: str = "", **_kw):
        self.text = text
        self._update()

    config = configure

    def cget(self, key: str):
        return self.text if key == "text" else ""

    def _update(self):
        try:
            # the variable, not the box: this trace runs before the box's own, so the box still shows the old text
            # (a file chosen with Browse... or dropped stayed under the hint until something redrew the box)
            try:
                value = self.entry.getvar(self._var) if self._var else self.entry.get()
            except tk.TclError:                         # (a variable not set yet: empty)
                value = ""
            show = bool(self.text) and not value
            if not show:
                self.label.place_forget()
                return
            if not self.entry.winfo_ismapped():
                # placed when the box is shown (<Map>): on Windows a hint placed in a box not yet drawn (1 pixel
                # high, so the hint sticks out above it) left that part of the box undrawn once a file filled it,
                # cutting off the tops of the letters
                return
            from rstools import theme
            p = theme.CURRENT or theme.PALETTES["light"]
            hc = p.get("name") == "contrast"              # (in high contrast: silver italics, not white)
            self.label.configure(text=self.text, background=p["field"], foreground=p.get("hint", "#6E6E6E"),
                                 font="AppHint" if hc else (self.entry.cget("font") or "TkDefaultFont"))
            if self.fill:
                self.label.place(x=4, rely=0.5, anchor="w", relwidth=1.0, width=-8)
            else:                                   # (a drop-down's arrow stays in sight)
                self.label.place(x=4, rely=0.5, anchor="w", relwidth="", width="")
        except tk.TclError:
            pass


def ask_text(parent, title: str, prompt: str, initial: str = "", width: int = 44) -> Optional[str]:
    """A themed one-line text question (Tk's own `simpledialog` is a white box with grey buttons in the dark theme:
    UI audit UI-10). The text typed, or None when cancelled. Modal over `parent`, which it opens over."""
    from rstools import theme
    top = parent.winfo_toplevel()
    p = getattr(top, "palette", None) or getattr(parent._root(), "palette", None) or theme.PALETTES["light"]
    win = tk.Toplevel(parent, background=p["bg"])
    win.withdraw()
    win.title(title)
    win.transient(top)
    win.resizable(False, False)
    body = ttk.Frame(win, padding=14)
    body.pack(fill="both", expand=True)
    body.columnconfigure(0, weight=1)
    ttk.Label(body, text=prompt, wraplength=theme.px(body, 420), justify="left").grid(row=0, column=0, sticky="w")
    var = tk.StringVar(value=initial)
    entry = ttk.Entry(body, textvariable=var, width=width)
    entry.grid(row=1, column=0, sticky="ew", pady=(6, 12))
    answer: List[Optional[str]] = [None]

    def done(ok: bool):
        answer[0] = var.get() if ok else None
        win.destroy()
    from rstools import theme
    buttons = theme.Frame(body)
    buttons.grid(row=2, column=0, sticky="e")
    ttk.Button(buttons, text="OK", style="Accent.TButton", command=lambda: done(True)).grid(row=0, column=0)
    ttk.Button(buttons, text="Cancel", command=lambda: done(False)).grid(row=0, column=1, padx=(6, 0))
    win.bind("<Return>", lambda _e: done(True))
    win.bind("<KP_Enter>", lambda _e: done(True))
    win.bind("<Escape>", lambda _e: done(False))
    win.protocol("WM_DELETE_WINDOW", lambda: done(False))
    theme.place_over(win, parent)
    win.deiconify()
    entry.focus_set()
    entry.select_range(0, "end")
    entry.icursor("end")
    try:
        win.grab_set()
    except tk.TclError:                       # another window holds the grab: still usable, just not modal
        pass
    win.wait_window()
    return answer[0]


def folder_ready(parent, title: str, folder: str) -> bool:
    """True when the output folder chosen is blank (Downloads) or exists. A missing folder on this PC is offered to
    be made (UI audit C16); a network folder is not made (outputs stay local) and is refused as before."""
    import os
    from tkinter import messagebox
    folder = folder.strip().strip('"')
    if not folder or os.path.isdir(folder):
        return True
    from rstools.fsutil import is_network_path
    if is_network_path(folder) or not os.path.isabs(folder):
        messagebox.showwarning(title, f"The output folder does not exist:\n{folder}\n\nChoose a folder that exists, "
                                      "or leave the box empty for Downloads.", parent=parent)
        return False
    if not messagebox.askyesno(title, f"The output folder does not exist:\n{folder}\n\nCreate it?", parent=parent):
        return False
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError as exc:
        messagebox.showwarning(title, f"The folder could not be made:\n{folder}\n\n{exc.strerror or exc}",
                               parent=parent)
        return False
    return True



class CheckGrid(tk.Canvas):
    """A table of tick boxes drawn as one control: a row for each item, a column for each choice, with the
    column headings above. It replaces a grid of separate ttk tick boxes and labels (on Windows each control
    costs about 0.35 ms every time its page is shown, whatever it draws), and is used as one:

    * a click on a cell ticks or clears it; on a row's name, the whole row; on a heading, the whole column;
    * the row under the mouse is highlighted; each row's name and each heading has its help tip;
    * Tab comes to it and goes on; the arrow keys move between cells (the names and headings too) and Space
      ticks, with the cell outlined while the keyboard is in use, as Windows outlines a control.

    `variables[key][column]` are the BooleanVars it shows and sets (the same ones the tick boxes had, so saving
    and loading settings are unchanged). Cells in `fixed_off` are always unticked and greyed, and a column can
    be greyed as a whole (set_column_enabled)."""

    def __init__(self, master, columns, groups, variables, fixed_off=()):
        from rstools import theme
        p = theme.CURRENT or theme.PALETTES["light"]
        super().__init__(master, background=p["bg"], highlightthickness=0, borderwidth=0, takefocus=1)
        self.columns = list(columns)                 # (id, heading, help) ; the first is the names' column
        self.groups = [list(g) for g in groups]      # [(key, name, help), ...] per group
        self.rows = [row for g in self.groups for row in g]
        self.variables = variables
        self.fixed_off = set(fixed_off)
        self.off_columns: set = set()
        self.hover: Optional[Tuple[str, int]] = None   # ("row", r) or ("head", c)
        self.cursor = (0, 1)                          # (row, column) the keyboard is on; row -1 is the headings
        self.keyboard = False
        self._pending = ""
        self._xs: List[int] = []
        self._ys: List[int] = []
        self._tip = Tooltip(self, "")
        self._tip.place = self._tip_place
        self._tip_zone: Optional[Tuple[str, int]] = None
        for key, _name, _help in self.rows:
            for col, _head, _h in self.columns[1:]:
                if (key, col) in self.fixed_off:
                    variables[key][col].set(False)
                watch(variables[key][col], self, self._redraw_soon)
        theme.on_restyle(self, lambda _p: self._layout())
        for seq, fn in (("<Configure>", self._draw), ("<Motion>", self._motion), ("<Leave>", self._left),
                        ("<Button-1>", self._click), ("<FocusIn>", self._draw), ("<FocusOut>", self._draw),
                        ("<<TraverseIn>>", self._by_keyboard), ("<KeyPress-space>", self._space),
                        ("<Up>", lambda e: self._move(-1, 0)), ("<Down>", lambda e: self._move(1, 0)),
                        ("<Left>", lambda e: self._move(0, -1)), ("<Right>", lambda e: self._move(0, 1))):
            self.bind(seq, fn, add="+")
        self._layout()

    # ------------------------------------------------------------ measures
    def _fonts(self):
        import tkinter.font as tkfont
        body = tkfont.nametofont("TkDefaultFont", self)
        try:
            bold = tkfont.nametofont("AppBold", self)
        except tk.TclError:
            bold = body
        return body, bold

    def _images(self) -> dict:
        """The tick-box images drawn on the window colour, and on the highlight colour (for the row under the
        mouse: the images are solid, see theme.indicator_image), at the size of the theme's tick boxes. Drawn here
        rather than shared with the tick boxes, whose images have a spare row the canvas would show."""
        from rstools import theme
        root = self.nametowidget(".")
        size_gap = root.__dict__.get("_indicator_size")
        if not size_gap:
            return {}
        key = (root.__dict__.get("_indicator_key"), self._palette()["bg"], self._palette()["hover"])
        store = root.__dict__.setdefault("_grid_images", {"plain": {}, "lit": {}})
        if root.__dict__.get("_grid_key") != key:
            p = self._palette()
            size, gap = size_gap
            for name, kind, on, box, line, mark in theme._indicator_specs(p):
                if kind == "check":
                    for look, behind in (("plain", p["bg"]), ("lit", p["hover"])):
                        img = store[look].get(name) or store[look].setdefault(name, tk.PhotoImage(master=root))
                        img.configure(data=theme.indicator_image(kind, on, size, gap, box, line, mark or box,
                                                                 behind), format=theme.IMAGE_FORMAT)
            root._grid_key = key
        return store

    @staticmethod
    def _palette() -> dict:
        from rstools import theme
        return theme.CURRENT or theme.PALETTES["light"]

    def _layout(self, _e=None):
        """Work out the size it asks for from the fonts and tick boxes (again after a change of text size)."""
        from rstools.theme import px
        body, bold = self._fonts()
        pad = px(self, 4)
        images = self._images()
        box = images["plain"]["check"].height() if images else px(self, 13)
        self._row_h = max(body.metrics("linespace"), box) + px(self, 6)
        self._head_h = 2 * bold.metrics("linespace") + px(self, 6)
        self._gap = px(self, 5)                      # the line between groups
        name_w = max([body.measure(name) for _k, name, _h in self.rows] + [bold.measure(self.columns[0][1])])
        col_w = max(max(bold.measure(line) for line in head.split("\n")) for _c, head, _h in self.columns[1:])
        self._min = [name_w + 2 * pad] + [col_w + 2 * pad] * (len(self.columns) - 1)
        height = self._head_h + len(self.rows) * self._row_h + (len(self.groups) - 1) * self._gap + px(self, 2)
        self.configure(width=sum(self._min), height=height, background=self._palette()["bg"])
        self._draw()

    def _columns_x(self) -> List[int]:
        """Each column's left edge and the right edge: the room beyond the columns' own is shared equally, as a
        grid of columns of equal weight shares it."""
        width = max(self.winfo_width(), sum(self._min))
        extra = (width - sum(self._min)) / len(self._min)
        xs, x = [], 0.0
        for w in self._min:
            xs.append(round(x))
            x += w + extra
        return xs + [round(x)]

    def _rows_y(self) -> List[int]:
        """Each row's top edge, and the bottom of the last."""
        ys, y = [], self._head_h
        for g, group in enumerate(self.groups):
            if g:
                y += self._gap
            for _row in group:
                ys.append(y)
                y += self._row_h
        return ys + [y]

    # ------------------------------------------------------------ drawing
    def _redraw_soon(self):
        if not self._pending:
            self._pending = self.after_idle(self._draw)

    def _cell_on(self, r: int, c: int) -> bool:
        key, col = self.rows[r][0], self.columns[c][0]
        return bool(self.variables[key][col].get())

    def _cell_enabled(self, r: int, c: int) -> bool:
        col = self.columns[c][0]
        return col not in self.off_columns and (self.rows[r][0], col) not in self.fixed_off

    def _draw(self, _e=None):
        if self._pending:
            try:
                self.after_cancel(self._pending)
            except tk.TclError:
                pass
            self._pending = ""
        if not self.winfo_exists():                  # a redraw queued just before the control closed
            return
        from rstools.theme import px
        p = self._palette()
        body, bold = self._fonts()
        images = self._images()
        self.delete("all")
        xs, ys = self._columns_x(), self._rows_y()
        self._xs, self._ys = xs, ys
        pad = px(self, 4)
        hover = self.hover
        if hover and hover[0] == "row":
            r = hover[1]
            self._rounded(0, ys[r], xs[-1], ys[r] + self._row_h, p["hover"])
        elif hover and hover[0] == "head" and self._column_enabled(hover[1]):
            c = hover[1]
            self._rounded(xs[c], 0, xs[c + 1], self._head_h, p["hover"])
        for c, (col, head, _h) in enumerate(self.columns):
            colour = p["disabled"] if col in self.off_columns else p["fg"]
            if c == 0:
                self.create_text(xs[0] + pad, self._head_h // 2, text=head, font=bold, fill=colour, anchor="w")
            else:
                self.create_text((xs[c] + xs[c + 1]) // 2, self._head_h // 2, text=head, font=bold, fill=colour,
                                 justify="center")
        g_end, r = [], 0
        for group in self.groups[:-1]:
            r += len(group)
            g_end.append(r)
        for r in g_end:                                       # a thin line between groups
            y = ys[r] - self._gap // 2 - 1
            self.create_line(0, y, xs[-1], y, fill=p["border"])
        for r, (_key, name, _h) in enumerate(self.rows):
            mid = ys[r] + self._row_h // 2
            self.create_text(xs[0] + pad, mid, text=name, font=body, fill=p["fg"], anchor="w")
            lit = hover == ("row", r)
            for c in range(1, len(self.columns)):
                on, enabled = self._cell_on(r, c), self._cell_enabled(r, c)
                name_ = ("check_on" if on else "check") if enabled else ("check_on_dis" if on else "check_off_dis")
                if images:
                    img = images["lit" if lit else "plain"][name_]
                    size = img.height()
                    self.create_image((xs[c] + xs[c + 1]) // 2 - size // 2, mid, image=img, anchor="w")
        if self.keyboard and has_focus(self):                # the keyboard's place, outlined
            r, c = self.cursor
            top, bottom = (0, self._head_h) if r < 0 else (ys[r], ys[r] + self._row_h)
            left, right = (xs[c], xs[c + 1]) if r < 0 or c > 0 else (xs[0], xs[1])
            self.create_rectangle(left + 1, top + 1, right - 2, bottom - 2, outline=p["fg"], width=2)

    def _rounded(self, x0: int, y0: int, x1: int, y1: int, fill: str):
        """A highlight with rounded corners, as Windows 11 highlights a row in a list."""
        from rstools.theme import px
        r = min(px(self, 4), (y1 - y0) // 2)
        pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1, x0, y1,
               x0, y1 - r, x0, y0 + r, x0, y0]
        self.create_polygon(pts, smooth=True, fill=fill, outline="")

    # ------------------------------------------------------------ reading the mouse
    def _hit(self, x: int, y: int) -> Optional[Tuple[int, int]]:
        """(row, column) under a point: row -1 the headings, column 0 the names; None between."""
        if not self._xs:
            return None
        c = next((i for i in range(len(self.columns)) if self._xs[i] <= x < self._xs[i + 1]), None)
        if c is None:
            return None
        if 0 <= y < self._head_h:
            return -1, c
        r = next((i for i in range(len(self.rows)) if self._ys[i] <= y < self._ys[i] + self._row_h), None)
        return None if r is None else (r, c)

    def _column_enabled(self, c: int) -> bool:
        return c > 0 and self.columns[c][0] not in self.off_columns

    def _motion(self, event):
        hit = self._hit(event.x, event.y)
        hover = None if hit is None else (("head", hit[1]) if hit[0] < 0 else ("row", hit[0]))
        if hover != self.hover:
            self.hover = hover
            self._draw()
        zone = None
        if hit is not None and hit[0] < 0 and self.columns[hit[1]][2]:
            zone = ("head", hit[1])
        elif hit is not None and hit[0] >= 0 and hit[1] == 0:
            zone = ("row", hit[0])
        if zone != self._tip_zone:
            self._tip_zone = zone
            self._tip.hide()
            self._tip.text = "" if zone is None else (self.columns[zone[1]][2] if zone[0] == "head"
                                                      else self.rows[zone[1]][2])
            if zone is not None:
                self._tip._schedule()

    def _left(self, _e=None):
        self._tip_zone = None
        self._tip.hide()
        self._tip.text = ""                          # not shown again when the mouse comes back over a plain cell
        if self.hover is not None:
            self.hover = None
            self._draw()

    def _tip_place(self) -> Tuple[int, int, int]:
        """Under (or above) the row's name or the heading the mouse is on."""
        zone = self._tip_zone or ("row", max(0, self.cursor[0]))
        if zone[0] == "head":
            left, top, bottom = self._xs[zone[1]], 0, self._head_h
        else:
            left, top, bottom = 0, self._ys[zone[1]], self._ys[zone[1]] + self._row_h
        return self.winfo_rootx() + left + 16, self.winfo_rooty() + bottom + 4, self.winfo_rooty() + top - 4

    # ------------------------------------------------------------ changing ticks
    def _click(self, event):
        self.keyboard = False
        hit = self._hit(event.x, event.y)
        if hit is not None:
            self.cursor = hit if hit[0] >= 0 or hit[1] > 0 else (hit[0], 1)
            self._toggle(*hit)
        self.focus_set()
        self._draw()

    def _toggle(self, r: int, c: int):
        """A cell; a row (column 0) or a column (row -1): all ticked, unless all were, then all cleared."""
        if r >= 0 and c > 0:
            cells = [(r, c)]
        elif r >= 0:
            cells = [(r, cc) for cc in range(1, len(self.columns))]
        elif c > 0:
            cells = [(rr, c) for rr in range(len(self.rows))]
        else:
            return
        cells = [(rr, cc) for rr, cc in cells if self._cell_enabled(rr, cc)]
        value = not all(self._cell_on(rr, cc) for rr, cc in cells)
        for rr, cc in cells:
            self.variables[self.rows[rr][0]][self.columns[cc][0]].set(value)

    def _by_keyboard(self, _e=None):
        self.keyboard = True
        self._draw()
        self._key_tip()

    def _move(self, dr: int, dc: int) -> str:
        self.keyboard = True
        r, c = self.cursor
        r = max(-1, min(len(self.rows) - 1, r + dr))
        c = max(0, min(len(self.columns) - 1, c + dc))
        if r < 0 and c == 0:                         # the names' heading does nothing: the first column instead
            c = 1 if dc >= 0 else 0
            r = r if c else 0
        self.cursor = (r, c)
        self._draw()
        self._key_tip()
        return "break"

    def _key_tip(self):
        """The help of the name or heading the keyboard reached, as the mouse would show it."""
        r, c = self.cursor
        text = self.columns[c][2] if r < 0 else (self.rows[r][2] if c == 0 else "")
        self._tip.hide()
        self._tip_zone = None
        self._tip.text = text or ""
        if text:
            self._tip._schedule(by_key=True)

    def _space(self, _e=None) -> str:
        self.keyboard = True
        self._toggle(*self.cursor)
        self._draw()
        return "break"

    def set_column_enabled(self, column: str, enabled: bool):
        """Grey (or bring back) a whole column: its ticks are kept, and cannot be changed while it is greyed."""
        if enabled:
            self.off_columns.discard(column)
        else:
            self.off_columns.add(column)
        self._draw()


class Pill:
    """One pill of a Pills row. Its state() works as a ttk widget's (["disabled"] / ["!disabled"]), so code that
    greyed a tick box or button greys a pill the same way.

    kind: "toggle" (ticked or not: a BooleanVar), "choice" (one of several: var.get() == value), "action" (a
    button: runs command) or "label" (text, as a label before the pills)."""

    def __init__(self, label: str, var: Optional[tk.Variable] = None, value: Optional[str] = None,
                 command: Optional[Callable[[], object]] = None, tip: str = "", bold: bool = False,
                 line: bool = False, indent: Optional[int] = None, gap: int = 0, group: str = "",
                 keep_off: bool = False):
        self.label, self.var, self.value, self.command, self.tip = label, var, value, command, tip
        self.bold, self.line, self.indent, self.gap, self.group = bold, line, indent, gap, group
        self.keep_off = keep_off             # greyed for good (a fleet not in the print): enabling leaves it
        self.disabled = keep_off
        self.kind = ("label" if var is None and command is None else "action" if var is None
                     else "choice" if value is not None else "toggle")
        self.owner: Optional["Pills"] = None
        self.box = (0, 0, 0, 0)

    @property
    def on(self) -> bool:
        if self.kind == "toggle":
            return bool(self.var.get()) if self.var is not None else False
        if self.kind == "choice":
            return self.var is not None and str(self.var.get()) == self.value
        return False

    def state(self, spec=None):
        if spec is None:
            return ("disabled",) if self.disabled else ()
        for s in spec:
            if s == "disabled":
                self.disabled = True
            elif s == "!disabled":
                self.disabled = self.keep_off
        if self.owner is not None:
            self.owner._redraw_soon()
        return ()

    def instate(self, spec) -> bool:
        return all(("disabled" in self.state()) != s.startswith("!") for s in spec if s.lstrip("!") == "disabled")


class ColourKey(tk.Canvas):
    """A key of colours drawn as one control: for each item a swatch in a colour of the theme, outlined, and its
    words in small grey text (Live View's ~ changed, + added...). It was a label for each swatch and each word
    in a frame of their own (ten controls, each made and drawn separately); it is drawn as they were, to the
    pixel: a swatch two digits wide, then its words 3 pixels on, the next swatch 10 pixels after them.

    `items`: (palette key of the swatch's colour, words)."""

    def __init__(self, master, items: Sequence[Tuple[str, str]]):
        from rstools import theme
        p = theme.CURRENT or theme.PALETTES["light"]
        super().__init__(master, background=p["bg"], highlightthickness=0, borderwidth=0, takefocus=0,
                         width=1, height=1)
        self.items = list(items)
        theme.on_restyle(self, lambda _p: self.draw())
        self.draw()

    def draw(self):
        """Lay out and draw the key in the theme and text size in use."""
        import tkinter.font as tkfont
        from rstools import theme
        p = theme.CURRENT or theme.PALETTES["light"]
        body = tkfont.nametofont("TkDefaultFont", self)
        try:
            small = tkfont.nametofont("AppSmall", self)
        except tk.TclError:
            small = body
        ring = 1 if p.get("name") == "contrast" else 0     # high contrast: a light edge, as the dark colours are dim
        # a swatch is the size of a Tk label two characters wide with a 1-pixel solid border, as it once was: one
        # such label (never shown; a classic Tk control is cheap to make) measures it at this scaling and text size
        probe = tk.Label(self, text="", width=2, borderwidth=1, relief="solid", highlightthickness=0, font=body)
        sw_w, sw_h = probe.winfo_reqwidth() + 2 * ring, probe.winfo_reqheight() + 2 * ring
        probe.destroy()
        # the words were a ttk label: 2 pixels of border and padding each side
        text_h = small.metrics("linespace") + 4
        height = max(sw_h, text_h)
        gap, space = theme.px(self, 10), theme.px(self, 3)    # the gaps grow with the scaling, as a grid's do
        self.delete("all")
        self.configure(background=p["bg"])
        x = 0
        for i, (key, words) in enumerate(self.items):
            x += gap if i else 0
            top = (height - sw_h) // 2
            if ring:
                self.create_rectangle(x, top, x + sw_w - 1, top + sw_h - 1, outline=p["fg"], fill="")
            self.create_rectangle(x + ring, top + ring, x + sw_w - 1 - ring, top + sw_h - 1 - ring,
                                  outline="#000000", fill=p[key])
            x += sw_w + space
            words_w = small.measure(words) + 4
            self.create_text(x + 2, (height - text_h) // 2 + 2, text=words, font=small, fill=p["muted"],
                             anchor="nw")
            x += words_w
        if int(self.cget("width")) != x or int(self.cget("height")) != height:
            self.configure(width=x, height=height)


class Pills(tk.Canvas):
    """A row (or rows) of pills drawn as one control: day pills, a choice of Excel / PDF / Word, fleet chips,
    with the quick-pick buttons and a label beside them. On Windows each control costs about 0.35 ms every time
    its page is shown, whatever it draws; a row of seven day tick boxes and four buttons was eleven.

    * a click on a pill ticks or clears it (a toggle), chooses it (a choice) or runs it (an action);
    * the pill under the mouse is lit and has its help tip (the item's tip, or help_text's for its label);
    * Tab comes to it and goes on; the arrow keys move between pills and Space works the one outlined.

    The variables are the ones the tick boxes and radio buttons had, so settings are saved and loaded as before.
    `wrap`: pills that do not fit the width go on to the next line (the fleets); a line starts again at the
    item's indent (None: under the first pill after the labels)."""

    days: List[Pill] = []                            # (day_pills) the day pills and the quick picks
    picks: List[Pill] = []

    def __init__(self, master, items=(), wrap: bool = False):
        from rstools import theme
        p = theme.CURRENT or theme.PALETTES["light"]
        super().__init__(master, background=p["bg"], highlightthickness=0, borderwidth=0, takefocus=1,
                         width=1, height=1)
        self.wrap = wrap
        self.items: List[Pill] = []
        self.hover: Optional[int] = None
        self.cursor: Optional[int] = None
        self.keyboard = False
        self._pending = ""
        self._traces: List[Tuple[tk.Variable, str]] = []
        self._width_laid = -1
        self._tip = Tooltip(self, "")
        self._tip.place = self._tip_place
        self._tip_item: Optional[int] = None
        theme.on_restyle(self, lambda _p: self._layout())
        for seq, fn in (("<Configure>", self._configured), ("<Motion>", self._motion), ("<Leave>", self._left),
                        ("<Button-1>", self._click), ("<FocusIn>", self._draw), ("<FocusOut>", self._focus_out),
                        ("<<TraverseIn>>", self._by_keyboard), ("<KeyPress-space>", self._space),
                        ("<Up>", lambda e: self._move_line(-1)), ("<Down>", lambda e: self._move_line(1)),
                        ("<Left>", lambda e: self._move(-1)), ("<Right>", lambda e: self._move(1)),
                        ("<Destroy>", self._gone)):
            self.bind(seq, fn, add="+")
        self.set_items(items)

    # ------------------------------------------------------------ items
    def set_items(self, items):
        """Show these pills (the fleets change with each TRENT print): the old ones' traces go with them."""
        self._untrace()
        self.items = list(items)
        seen = set()
        for it in self.items:
            it.owner = self
            if it.var is not None and str(it.var) not in seen:
                seen.add(str(it.var))
                self._traces.append((it.var, it.var.trace_add("write", lambda *_a: self._redraw_soon())))
        self.hover = None
        self.cursor = None
        self._layout()

    def _untrace(self):
        for var, name in self._traces:
            try:
                var.trace_remove("write", name)
            except tk.TclError:
                pass
        self._traces = []

    def _gone(self, event):
        if event.widget is self:
            self._untrace()

    def _usable(self, i: int) -> bool:
        it = self.items[i]
        return it.kind != "label" and not it.disabled

    def set_enabled(self, enabled: bool):
        """Grey or bring back every pill, as a frame's tick boxes were set one by one (those greyed for good stay
        greyed)."""
        for it in self.items:
            it.state(["!disabled"] if enabled else ["disabled"])

    # ------------------------------------------------------------ measures
    def _fonts(self):
        import tkinter.font as tkfont
        body = tkfont.nametofont("TkDefaultFont", self)
        try:
            bold = tkfont.nametofont("AppBold", self)
        except tk.TclError:
            bold = body
        return body, bold

    @staticmethod
    def _palette() -> dict:
        from rstools import theme
        return theme.CURRENT or theme.PALETTES["light"]

    def _layout(self):
        """Each pill's width from the fonts (a group's pills share the widest), then their places."""
        from rstools.theme import px
        body, bold = self._fonts()
        self._h = body.metrics("linespace") + px(self, 8)
        self._pad = px(self, 10)
        widths = []
        for it in self.items:
            text_w = (bold if it.bold else body).measure(it.label)
            widths.append(text_w if it.kind == "label" else text_w + 2 * self._pad)
        group_w: dict = {}
        for it, w in zip(self.items, widths):
            if it.group:
                group_w[it.group] = max(group_w.get(it.group, 0), w)
        self._widths = [group_w[it.group] if it.group else w for it, w in zip(self.items, widths)]
        self._width_laid = -1
        self.configure(background=self._palette()["bg"])
        self._place()

    def _place(self):
        """Put the pills in lines: a new line where an item asks for one, or (wrap) where the next does not fit."""
        from rstools.theme import px
        gap, vgap = px(self, 4), px(self, 4)
        # room above, below and to the right of the pills for the keyboard's focus ring (UX-1); none on the left,
        # so the first pill still lines up with the labels and boxes above it (the ring is drawn just inside there)
        m = self._margin = px(self, 3)
        room = self.winfo_width() - m if self.wrap and self.winfo_ismapped() and self.winfo_width() > 1 else 10 ** 6
        x, y = 0, m
        start = 0                                    # where the line being filled starts
        under = None                                 # the first pill's left edge (after any labels)
        right = 0
        for i, (it, w) in enumerate(zip(self.items, self._widths)):
            if i and it.line:
                start = px(self, it.indent) if it.indent is not None else (under or 0)
                x, y = start, y + self._h + vgap
            elif i:
                x += gap + px(self, it.gap)
                if x + w > room and x > start + gap:
                    x, y = start, y + self._h + vgap
            it.box = (x, y, x + w, y + self._h)
            if under is None and it.kind != "label":
                under = x
            right = max(right, x + w)
            x += w
        height = (y + self._h + m) if self.items else 1
        width = (max([w + (px(self, it.indent) if it.indent else 0) for it, w in zip(self.items, self._widths)]
                     or [1]) + m if self.wrap else right + m)
        if int(self.cget("height")) != height or int(self.cget("width")) != width:
            self.configure(width=width, height=height)
        self._width_laid = self.winfo_width()
        self._draw()

    def _configured(self, _e=None):
        if self.wrap and self.winfo_width() != self._width_laid:
            self._place()
        else:
            self._draw()

    # ------------------------------------------------------------ drawing
    def _redraw_soon(self):
        if not self._pending:
            self._pending = self.after_idle(self._draw)

    def _look(self, i: int) -> str:
        it = self.items[i]
        lit = i == self.hover and self._usable(i)
        if it.kind == "action":
            return "act_dis" if it.disabled else ("act_hot" if lit else "act")
        on = "on" if it.on else "off"
        return f"{on}_dis" if it.disabled else (f"{on}_hot" if lit else on)

    def _image(self, w: int, look: str) -> tk.PhotoImage:
        """The pill's picture, anti-aliased and solid (see theme.rounded_image), made once for each width and
        look in a theme and kept on the window."""
        from rstools import theme
        p = self._palette()
        root = self.nametowidget(".")
        hc = p.get("name") == "contrast"
        key = (p.get("name"), p["bg"], p["accent"], p["control"], p["fg"])
        store = root.__dict__.setdefault("_pill_images", {})
        if store.get("key") != key:
            store.clear()
            store["key"] = key
        name = (w, self._h, look)
        img = store.get(name)
        if img is None:
            ce = p["control_edge"]
            edge = 2.0 if hc else 1.0
            fill, line = {
                "off": (p["control"], ce), "off_hot": (p["control_hover"], ce),
                "on": (p["accent"], p["accent"]), "on_hot": (p["accent_hover"], p["accent_hover"]),
                "off_dis": (p["bg"], p["disabled"] if hc else ce),
                "on_dis": (p["disabled"], p["disabled"]),      # ticked: filled, so it differs from off_dis (UX-2)
                "act": (p["bg"], p["border"] if hc else p["bg"]), "act_hot": (p["control_hover"], ce),
                "act_dis": (p["bg"], p["bg"]),
            }[look]
            radius = 0.0 if hc else self._h / 2
            img = store[name] = tk.PhotoImage(master=root, data=theme.rounded_image(
                w, self._h, radius, fill, line, edge, behind=p["bg"]), format=theme.IMAGE_FORMAT)
        return img

    def _text_colour(self, look: str) -> str:
        p = self._palette()
        if look == "on_dis":
            return p["bg"]
        if look.endswith("_dis"):
            return p["disabled"]
        if look in ("on", "on_hot"):
            return p["accent_fg"]
        if look.startswith("act"):
            return p["link"] if "link" in p else p["accent"]
        return p["fg"]

    def _draw(self, _e=None):
        if self._pending:
            try:
                self.after_cancel(self._pending)
            except tk.TclError:
                pass
            self._pending = ""
        if not self.winfo_exists():
            return
        p = self._palette()
        body, bold = self._fonts()
        self.delete("all")
        for i, it in enumerate(self.items):
            x0, y0, x1, y1 = it.box
            font = bold if it.bold else body
            mid = (y0 + y1) // 2
            if it.kind == "label":
                self.create_text(x0, mid, text=it.label, font=font, fill=p["fg"], anchor="w")
                continue
            look = self._look(i)
            self.create_image(x0, y0, image=self._image(x1 - x0, look), anchor="nw")
            self.create_text((x0 + x1) // 2, mid, text=it.label, font=font, fill=self._text_colour(look))
        usable = [i for i in range(len(self.items)) if self._usable(i)]
        self.configure(takefocus=1 if usable else 0)
        if self.keyboard and self.cursor is not None and has_focus(self):
            # a ring just outside the pill (UX-1: drawn on the pill's own edge it could not be seen in high contrast)
            x0, y0, x1, y1 = self.items[self.cursor].box
            o = max(2, getattr(self, "_margin", 3) - 1)
            x0, y0, x1, y1 = max(1, x0 - o), y0 - o, x1 + o - 1, y1 + o - 1
            if p.get("name") == "contrast":
                self.create_rectangle(x0, y0, x1, y1, outline=p["fg"], width=2)
            else:
                r = (y1 - y0) / 2
                pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1,
                       x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
                self.create_polygon(pts, smooth=True, fill="", outline=p["fg"], width=2)

    # ------------------------------------------------------------ the mouse
    def _hit(self, x: int, y: int) -> Optional[int]:
        for i, it in enumerate(self.items):
            x0, y0, x1, y1 = it.box
            if x0 <= x < x1 and y0 <= y < y1:
                return i
        return None

    def _tip_text(self, i: int) -> str:
        it = self.items[i]
        if it.tip:
            return it.tip
        from rstools.help_text import TIPS        # (help_text imports this module)
        return TIPS.get(it.label, "")

    def _motion(self, event):
        hit = self._hit(event.x, event.y)
        if hit != self.hover:
            self.hover = hit
            self._draw()
        zone = hit if hit is not None and self._tip_text(hit) else None
        if zone != self._tip_item:
            self._tip_item = zone
            self._tip.hide()
            self._tip.text = "" if zone is None else self._tip_text(zone)
            if zone is not None:
                self._tip._schedule()

    def _left(self, _e=None):
        self._tip_item = None
        self._tip.hide()
        self._tip.text = ""                          # BUG-2: not shown again when the mouse comes back over a gap
        if self.hover is not None:
            self.hover = None
            self._draw()

    def _key_tip(self):
        """The help of the pill the keyboard reached, as the mouse would show it (UX-4)."""
        self._tip.hide()
        self._tip_item = None
        text = self._tip_text(self.cursor) if self.cursor is not None else ""
        self._tip.text = text
        if text:
            self._tip._schedule(by_key=True)

    def _tip_place(self) -> Tuple[int, int, int]:
        """Under (or above) the pill the mouse (or the keyboard) is on."""
        i = self._tip_item if self._tip_item is not None else (self.cursor or 0)
        x0, y0, _x1, y1 = self.items[i].box if self.items else (0, 0, 0, 0)
        return self.winfo_rootx() + x0 + 8, self.winfo_rooty() + y1 + 4, self.winfo_rooty() + y0 - 4

    def _click(self, event):
        self.keyboard = False
        hit = self._hit(event.x, event.y)
        if hit is not None and self._usable(hit):
            self.cursor = hit
            self.focus_set()
            self.press(hit)
        self._draw()

    # ------------------------------------------------------------ working a pill
    def press(self, i: int):
        """Work pill i as a click does: tick or clear it, choose it, or run it, then its command."""
        it = self.items[i]
        if not self._usable(i):
            return
        if it.kind == "toggle" and it.var is not None:
            it.var.set(not it.on)
        elif it.kind == "choice" and it.var is not None:
            it.var.set(it.value)
        if it.command is not None:
            it.command()
        self._redraw_soon()

    def _by_keyboard(self, _e=None):
        self.keyboard = True
        usable = [i for i in range(len(self.items)) if self._usable(i)]
        if usable and (time.monotonic() - _TAB_AT[0] < 0.5):
            self.cursor = usable[-1] if _TAB_BACK[0] else usable[0]     # Shift+Tab comes in at the end
        elif self.cursor is None or not self._usable(self.cursor):
            self.cursor = usable[0] if usable else None
        self._draw()
        self._key_tip()

    def _focus_out(self, _e=None):
        self._draw()

    def _move(self, step: int) -> str:
        self.keyboard = True
        usable = [i for i in range(len(self.items)) if self._usable(i)]
        if usable:
            if self.cursor not in usable:
                self.cursor = usable[0]
            else:
                at = usable.index(self.cursor)
                self.cursor = usable[max(0, min(len(usable) - 1, at + step))]
        self._draw()
        self._key_tip()
        return "break"

    def _move_line(self, step: int) -> str:
        """Up / Down: the nearest pill on the line above or below (UX-3); along the row when there is one line."""
        usable = [i for i in range(len(self.items)) if self._usable(i)]
        if self.cursor not in usable:
            return self._move(step)
        x0, y0, x1, _y1 = self.items[self.cursor].box
        mid = (x0 + x1) / 2
        lines = sorted({self.items[i].box[1] for i in usable})
        at = lines.index(y0)
        if len(lines) == 1 or not 0 <= at + step < len(lines):
            return self._move(step) if len(lines) == 1 else "break"
        y = lines[at + step]
        self.keyboard = True
        self.cursor = min((i for i in usable if self.items[i].box[1] == y),
                          key=lambda i: abs((self.items[i].box[0] + self.items[i].box[2]) / 2 - mid))
        self._draw()
        self._key_tip()
        return "break"

    def _space(self, _e=None) -> str:
        self.keyboard = True
        if self.cursor is None:
            self._by_keyboard()
        if self.cursor is not None:
            self.press(self.cursor)
        self._draw()
        return "break"


def day_pills(parent, variables: List[tk.BooleanVar], labels, pick: Callable[[Callable[[int], bool]], None],
              title: str = "", command: Optional[Callable[[], object]] = None, picks_below: bool = False,
              disabled: bool = False) -> Pills:
    """A row of day pills with the All / Weekdays / Weekend / None picks after them (or on the line below, under
    the first day), and an optional label first: one control in place of up to twelve. Its items_of('day') and
    items_of('pick') are the pills, with ttk's state(), for code that greys them."""
    items = [Pill(title)] if title else []
    days = [Pill(lab, var, command=command, group="day") for lab, var in zip(labels, variables)]
    picks = [Pill(text, command=partial(pick, test), gap=(0 if j or picks_below else 6),
                  line=(picks_below and not j)) for j, (text, test) in enumerate(DAY_PICKS)]
    for it in days + picks:
        it.disabled = disabled
    row = Pills(parent, items + days + picks)
    row.days, row.picks = days, picks
    return row
