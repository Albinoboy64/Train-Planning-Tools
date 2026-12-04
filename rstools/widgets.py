"""Small reusable widgets for the Train Planning Tools window."""
from __future__ import annotations

import sys
import time
from functools import partial
import tkinter as tk
from tkinter import ttk
from typing import Callable, List, Optional, Tuple


class ScrollPage(ttk.Frame):
    """A notebook page whose contents scroll when the window is too small to show them all,
    and otherwise stretch to fill it (so logs and lists still grow with the window)."""

    def __init__(self, master, **kw):
        super().__init__(master, **kw)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.body = ttk.Frame(self.canvas)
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
_TAB_WATCHED: set = set()          # the Tk interpreters whose Tab presses are timed
KEY_TIP_MS = 8000                  # a tip shown for the keyboard goes after this long


def _tab_pressed(_e=None):
    _TAB_AT[0] = time.monotonic()


def _watch_tab(widget) -> None:
    """Time each Tab press in this widget's window (once per Tk interpreter)."""
    try:
        key = str(widget.tk)
        if key in _TAB_WATCHED:
            return
        for seq in ("<KeyPress-Tab>", "<Shift-KeyPress-Tab>", "<<PrevWindow>>", "<<NextWindow>>"):
            widget.bind_all(seq, _tab_pressed, add="+")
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
            from rstools.theme import px
            tk.Label(self.tip, text=self.text, background=p["tip"], foreground=p["fg"], relief="solid", bd=1,
                     wraplength=px(self.widget, 380), justify="left", padx=px(self.widget, 7),
                     pady=px(self.widget, 4)).pack()
            self.tip.update_idletasks()
            w, h = self.tip.winfo_reqwidth(), self.tip.winfo_reqheight()
            x = self.widget.winfo_rootx() + 16
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
            from rstools.theme import screen_area
            left, _top, right, bottom = screen_area(self.widget)        # the display the window is on
            x = max(left, min(x, right - w - 8))
            if y + h > bottom - 8:                  # no room below: show above the widget
                y = self.widget.winfo_rooty() - h - 4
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
    when it has moved visibly, and the status text changes only when the message does."""

    def __init__(self, bar: ttk.Progressbar, label=None):
        self.bar, self.label = bar, label
        self.mirrors: list = []          # other bars showing the same progress (the Live View's pop-out window)
        self.started = time.monotonic()
        self.value = 0.0
        self._shown = -1.0
        self._msg: Optional[str] = None

    def begin(self, msg: str = ""):
        self.started = time.monotonic()
        self.value = 0.0
        self._msg = None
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


def day_buttons(parent, pick: Callable[[Callable[[int], bool]], None], **grid) -> List[ttk.Button]:
    """The All / Weekdays / Weekend / None buttons next to day tick boxes, in a frame gridded with `grid`;
    each calls `pick(test)` with a test of a day number (0 = Monday)."""
    from rstools import theme
    f = theme.Frame(parent)
    f.grid(**grid)
    out = []
    for i, (text, test) in enumerate(DAY_PICKS):
        b = ttk.Button(f, text=text, width=len(text) + 2, command=partial(pick, test))
        b.grid(row=0, column=i, padx=(0, 4))
        out.append(b)
    return out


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
        var = entry.cget("textvariable")
        if var:
            entry.tk.call("trace", "add", "variable", var, "write", entry.register(lambda *_a: self._update()))
        entry.bind("<FocusIn>", lambda _e: self._update(), add="+")
        entry.bind("<FocusOut>", lambda _e: self._update(), add="+")
        entry.bind("<Configure>", lambda _e: self._update(), add="+")
        self._update()

    def configure(self, text: str = "", **_kw):
        self.text = text
        self._update()

    config = configure

    def cget(self, key: str):
        return self.text if key == "text" else ""

    def _update(self):
        try:
            show = bool(self.text) and not self.entry.get()
            if not show:
                self.label.place_forget()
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

