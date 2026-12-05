"""Pictures of the app's window for checking a change to its look: each tab (and each Timing Tools task group) in
each theme, at 100% and 150% display scaling, saved as PNGs and put together on one contact sheet per scaling.

    python packaging/ui_snapshots.py OUT_FOLDER [--label before] [--dialogs]

--dialogs pictures the other windows instead: every Settings page, the update window, the user guide, the track map
view and Live View in its own window.

Runs on a private desktop of its own (as packaging/run_tests.py does), so no window shows on the screen, and with a
settings folder of its own, so your own settings are not touched. The pictures are taken with Windows' PrintWindow,
which draws the window even where it cannot be seen. OUT_FOLDER must be outside the repository (the pictures show
nothing private, but they are not part of the source). Windows only."""
from __future__ import annotations

import argparse
import os
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MODES = ("light", "dark", "contrast")
DPIS = (96, 144)
SETTLE_S = 0.4                     # how long each window is given to finish drawing before its picture is taken


def grab(root):
    """The window (frame included) as a PIL image, drawn by Windows' PrintWindow (PW_RENDERFULLCONTENT)."""
    import ctypes
    from ctypes import wintypes as W
    from PIL import Image
    import time
    u32, g32 = ctypes.windll.user32, ctypes.windll.gdi32
    # let the window settle first: one update could leave a label or a box's hint still to be drawn, and the picture
    # showed it missing although the window draws it a moment later
    end = time.monotonic() + SETTLE_S
    while time.monotonic() < end:
        root.update()
        time.sleep(0.02)
    hwnd = int(root.tk.call("wm", "frame", root), 16)      # (a frame made a window, as Live View's, included)
    rect = W.RECT()
    u32.GetWindowRect(hwnd, ctypes.byref(rect))
    w, h = rect.right - rect.left, rect.bottom - rect.top
    screen = u32.GetDC(None)
    dc = g32.CreateCompatibleDC(screen)
    bmp = g32.CreateCompatibleBitmap(screen, w, h)
    g32.SelectObject(dc, bmp)
    u32.PrintWindow(hwnd, dc, 2)

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", W.DWORD), ("biWidth", W.LONG), ("biHeight", W.LONG), ("biPlanes", W.WORD),
                    ("biBitCount", W.WORD), ("biCompression", W.DWORD), ("biSizeImage", W.DWORD),
                    ("biXPelsPerMeter", W.LONG), ("biYPelsPerMeter", W.LONG), ("biClrUsed", W.DWORD),
                    ("biClrImportant", W.DWORD)]
    info = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * h * 4)
    g32.GetDIBits(dc, bmp, 0, h, buf, ctypes.byref(info), 0)
    g32.DeleteObject(bmp)
    g32.DeleteDC(dc)
    u32.ReleaseDC(None, screen)
    return Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1)


def views(app):
    """(name, show) for each view pictured: the four tabs, and each Timing Tools task group's first task."""
    from rstools.timetable import gui_tab as tg

    def tab(i, set_mode=None):
        def show():
            app.notebook.select(i)
            if set_mode:
                set_mode()
            app.update()
        return show

    def tt(mode):
        def set_mode():
            app.tt_tab.mode.set(mode)
            app.tt_tab._mode_changed()
        return set_mode
    out = [("1 Stock Tools", tab(0)), ("2 Stats Pack", tab(1))]
    out += [(f"3 Timing Tools - {m}", tab(2, tt(m))) for m in (list(tg.MODE_TEXT)[:1] + [tg.ASSOC])]
    out.append(("4 Live View", tab(3)))
    return out


def dialogs(app):
    """(name, open) for each window pictured with --dialogs: every Settings page, the update window (a made-up
    release, nothing fetched), the user guide, the track map view and Live View popped out. open() returns the
    window to picture; it is closed afterwards."""
    from rstools import settings_dialog, updater

    def settings(page):
        return lambda: app.open_settings(page)

    def update():
        app.check_for_updates(updater.Release("9.9.9", "v9.9.9", "* A made-up release, to picture the window.",
                                              "https://example.invalid", "", 0, ""))
        return app._update_win

    def guide():
        app.open_guide()
        return app._guide_win

    def track_map():
        from rstools.trackmap.window import open_view
        return open_view(app)

    def popped():
        app.notebook.select(3)
        app.update()
        app.live_tab.window.pop_out()
        return app.live_tab.window.holder
    out = [(f"Settings - {page}", settings(page)) for page in settings_dialog.PAGES]
    out += [("Update", update), ("User guide", guide), ("Track map view", track_map), ("Live View window", popped)]
    return out


def _close(app, win):
    from rstools import settings_dialog
    from rstools.trackmap import window as tm
    try:
        live = app.live_tab.window if "live" in app._made else None
        if live is not None and live.holder is win:
            live.bring_back()
        elif win is not None:
            win.destroy()
    except Exception:
        pass
    settings_dialog._OPEN.clear()
    tm._OPEN.clear()
    app.update()


def dialog_snapshots(out: str, label: str) -> int:
    from cwn_compare import gui
    gui.App._startup_update_check = lambda self: None          # type: ignore[method-assign]
    gui.theme.displays = lambda: []                            # type: ignore[assignment]
    app = gui.App()
    app.geometry("1280x820+0+0")
    n = 0
    try:
        for dpi in DPIS:
            gui.theme.window_dpi = lambda root, dpi=dpi: dpi    # type: ignore[assignment]
            app.dpi_changed(dpi)
            app.update()
            for mode in MODES:
                app.apply_theme(mode)
                for name, show in dialogs(app):
                    win = show()
                    for _ in range(5):
                        app.update()
                    grab(win).save(os.path.join(out, f"{label} {dpi * 100 // 96}% {mode} {name}.png"))
                    n += 1
                    if not name.startswith("Settings"):
                        _close(app, win)
                _close(app, settings_dialog_window())
    finally:
        app._on_close(ask=False)
    print(f"{n} pictures in {out}")
    return 0


def settings_dialog_window():
    from rstools import settings_dialog
    return settings_dialog._OPEN.get("win")


def snapshots(out: str, label: str) -> int:
    from PIL import Image
    from cwn_compare import gui
    gui.App._startup_update_check = lambda self: None          # type: ignore[method-assign]
    # the window-move watcher asks the displays for their scaling: they must agree with the scaling pictured, or it
    # rescales the window back to the real display's (as the tests fake them too)
    gui.theme.displays = lambda: []                            # type: ignore[assignment]
    app = gui.App()
    app.geometry("1280x820+0+0")
    shots = []
    try:
        for dpi in DPIS:
            gui.theme.window_dpi = lambda root, dpi=dpi: dpi    # type: ignore[assignment]
            app.dpi_changed(dpi)
            app.update()
            for mode in MODES:
                app.apply_theme(mode)
                for name, show in views(app):
                    show()
                    img = grab(app)
                    path = os.path.join(out, f"{label} {dpi * 100 // 96}% {mode} {name}.png")
                    img.save(path)
                    shots.append((dpi, path, img))
    finally:
        app._on_close(ask=False)
    for dpi in DPIS:                                           # one contact sheet per scaling: modes across
        mine = [img for d, _p, img in shots if d == dpi]
        per = len(mine) // len(MODES)
        w = max(i.width for i in mine)
        h = max(i.height for i in mine)
        sheet = Image.new("RGB", (w * len(MODES) // 2, h * per // 2), "white")
        for n, img in enumerate(mine):
            col, row = divmod(n, per)
            sheet.paste(img.resize((img.width // 2, img.height // 2)), (col * w // 2, row * h // 2))
        sheet.save(os.path.join(out, f"{label} {dpi * 100 // 96}% sheet.png"))
    print(f"{len(shots)} pictures in {out}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out")
    ap.add_argument("--label", default="now")
    ap.add_argument("--dialogs", action="store_true", help="picture the dialogs and other windows, not the tabs")
    ap.add_argument("--scaling", default="100,150", help="display scalings to picture, in %%, e.g. 100,150,200")
    ap.add_argument("--here", action="store_true", help=argparse.SUPPRESS)   # set when already on the desktop
    a = ap.parse_args(argv)
    out = os.path.abspath(a.out)
    if os.path.commonpath([out, ROOT]) == ROOT:
        ap.error("the folder must be outside the repository")
    os.makedirs(out, exist_ok=True)
    if not sys.platform.startswith("win"):
        ap.error("Windows only")
    if not a.here:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from run_tests import run_hidden
        return run_hidden([sys.executable, os.path.abspath(__file__), out, "--label", a.label, "--here",
                           "--scaling", a.scaling] + (["--dialogs"] if a.dialogs else []), cwd=ROOT)
    global DPIS
    try:
        DPIS = tuple(round(int(x) * 96 / 100) for x in a.scaling.split(",") if x.strip())
    except ValueError:
        ap.error("--scaling: whole percentages separated by commas, e.g. 100,150,200")
    os.environ["LOCALAPPDATA"] = os.environ["HOME"] = tempfile.mkdtemp(prefix="tpt-snap-")   # own settings
    sys.path.insert(0, ROOT)
    return (dialog_snapshots if a.dialogs else snapshots)(out, a.label)


if __name__ == "__main__":
    sys.exit(main())
