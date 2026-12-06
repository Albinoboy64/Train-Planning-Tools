"""Tell the user a run has finished when the app is in the background: the taskbar button flashes and a
small notice appears in the bottom-right corner of the screen (click it to bring the app to the front).
Nothing is shown while the app is in front: the log and the status bar say it then."""
from __future__ import annotations

import sys
import tkinter as tk

SHOW_MS = 9000
BOX_ONLY_IN_BACKGROUND = True      # the message box at the end of a run (the tests turn it off, to see each box)


def app_in_front(root: tk.Tk) -> bool:
    try:
        return root.focus_displayof() is not None and root.state() != "iconic"
    except (tk.TclError, KeyError):
        return False


def finished_box(root, title: str, text: str, parent=None, warn: bool = False) -> None:
    """The message at the end of a run (UI audit C2): a box only when the app is not in front, since the log, the
    status bar and the corner notice say the same. One with a warning, while the app is in front, is shown in the
    window's message bar instead of a box that has to be closed first (a box where the window has no bar)."""
    from tkinter import messagebox
    in_front = BOX_ONLY_IN_BACKGROUND and app_in_front(root)
    if not warn and in_front:
        return
    banner = getattr(root, "banner", None)
    if warn and in_front and banner is not None:
        banner.show(_bar_title(title, "finished with warnings"), text, "warn")
        return
    (messagebox.showwarning if warn else messagebox.showinfo)(title, text, parent=parent or root)


def failed_box(root, title: str, text: str, parent=None) -> None:
    """A run that failed: in the window's message bar while the app is in front (the log has the rest), else a
    box, so it is seen on coming back to the app."""
    from tkinter import messagebox
    banner = getattr(root, "banner", None)
    if BOX_ONLY_IN_BACKGROUND and banner is not None and app_in_front(root):
        banner.show(_bar_title(title, "failed"), text[:1500], "error")
        return
    messagebox.showerror(title, text[:1500], parent=parent or root)


def _bar_title(title: str, what: str) -> str:
    """'Train Planning Tools - Stats Pack' -> 'Stats Pack finished with warnings'; the app's own name alone ->
    'Finished with warnings'."""
    from rstools.branding import APP_NAME
    tool = title.replace(APP_NAME, "").strip(" -")
    return f"{tool} {what}" if tool else what[:1].upper() + what[1:]


def flash_taskbar(root: tk.Tk):
    """Flash the app's taskbar button until it is brought to the front (Windows)."""
    if not sys.platform.startswith("win"):
        try:
            root.bell()
        except tk.TclError:
            pass
        return
    try:
        import ctypes
        from ctypes import wintypes

        class FlashInfo(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("hwnd", wintypes.HWND), ("dwFlags", wintypes.DWORD),
                        ("uCount", wintypes.UINT), ("dwTimeout", wintypes.DWORD)]
        from rstools.theme import win
        hwnd = win()[0].GetParent(root.winfo_id()) or root.winfo_id()
        info = FlashInfo(ctypes.sizeof(FlashInfo), hwnd, 0x3 | 0xC, 0, 0)   # FLASHW_ALL | FLASHW_TIMERNOFG
        ctypes.windll.user32.FlashWindowEx(ctypes.byref(info))
    except Exception:
        pass


def _alive(win) -> bool:
    try:
        return bool(win.winfo_exists())
    except tk.TclError:
        return False


def notify(root: tk.Tk, title: str, message: str, ok: bool = True):
    """Flash the taskbar and show a Windows notification (rstools.winshell: it goes in the notification centre and
    follows Do not disturb), if the app is not in front; where Windows cannot show one, the app's own corner notice."""
    if app_in_front(root):
        return
    flash_taskbar(root)
    from rstools import winshell
    if winshell.notify(title, message, ok):
        return
    try:
        p = getattr(root, "palette", None) or {"panel": "#FDFDFD", "fg": "#1B1B1B", "border": "#C4C4C4",
                                               "ok": "#0B6A0B", "error": "#C00000", "muted": "#5A5A5A"}
        win = tk.Toplevel(root)
        win.wm_overrideredirect(True)
        try:
            win.wm_attributes("-topmost", True)
        except tk.TclError:
            pass
        from rstools.theme import round_popup
        edge = 0 if round_popup(win, p.get("card_edge", p["border"])) else 1   # Windows 11: a rounded edge
        frame = tk.Frame(win, background=p["panel"], highlightthickness=edge,
                         highlightbackground=p.get("card_edge", p["border"]),
                         padx=14, pady=10, cursor="hand2")
        frame.pack(fill="both", expand=True)
        tk.Label(frame, text=title, background=p["panel"],                # its colour says how the run went
                 foreground=p["ok"] if ok else p["error"], font="AppNotice", anchor="w").pack(fill="x")
        from rstools.theme import px
        tk.Label(frame, text=message, background=p["panel"], foreground=p["fg"], wraplength=px(frame, 320),
                 justify="left",
                 anchor="w").pack(fill="x", pady=(2, 0))
        tk.Label(frame, text="Click to open the app", background=p["panel"], foreground=p["muted"],
                 font="AppNoticeSmall", anchor="w").pack(fill="x", pady=(4, 0))
        win.update_idletasks()
        w, h = max(win.winfo_reqwidth(), 300), win.winfo_reqheight()
        from rstools.theme import screen_area
        _l, _t, right, bottom = screen_area(root)
        shown = [n for n in getattr(root, "_notices", []) if _alive(n)]
        above = sum(n.winfo_height() + 8 for n in shown)            # stacked above the ones still showing
        x, y = right - w - 16, max(0, bottom - h - 20 - above)      # the corner of the app's display
        win.wm_geometry(f"{w}x{h}+{x}+{y}")
        setattr(root, "_notices", shown + [win])

        def bring_front(_e=None):
            close()
            try:
                root.deiconify()
                root.lift()
                root.focus_force()
            except tk.TclError:
                pass

        def close(_e=None):
            try:
                win.destroy()
            except tk.TclError:
                pass
        for widget in [frame] + list(frame.winfo_children()):
            widget.bind("<Button-1>", bring_front)
        win.after(SHOW_MS, close)
    except tk.TclError:
        pass
