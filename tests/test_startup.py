"""Start-up: with the window's place saved, only the tab shown is built before the window opens; the others are built
just after (or the moment one is chosen), and come out exactly as if built at start-up."""
from __future__ import annotations

import pytest


def _app(tmp_path, monkeypatch, compact: bool):
    tk = pytest.importorskip("tkinter")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("TPT_COMPACT", "1" if compact else "0")
    from cwn_compare import gui
    monkeypatch.setattr(gui.App, "_startup_update_check", lambda self: None)
    try:
        return gui.App()
    except tk.TclError:
        pytest.skip("no display")


def _close_shown(app):
    """Close the window once it is on screen, so its place is saved (the next start then builds tabs later)."""
    for _ in range(200):
        app.update()
        if app.winfo_ismapped():
            break
    app._on_close(ask=False)
    assert app.opts.window


def _look(app) -> dict:
    """Each later tab's widgets as drawn: class, wrapping, column widths, colours, sizes, drop targets, shown."""
    import tkinter as tk
    out = {}
    for name, page in app._pages.items():
        rows = []
        stack = [page]
        while stack:
            w = stack.pop(0)
            stack.extend(w.winfo_children())
            row = [w.winfo_class(), w.winfo_manager()]
            for opt in ("wraplength", "background", "foreground", "height", "padding"):
                try:
                    row.append(str(w.cget(opt)))
                except tk.TclError:
                    pass
            try:
                row.append(str([w.columnconfigure(c)["minsize"] for c in (0, 1)]))
                info = w.grid_info() or w.pack_info() if w.winfo_manager() in ("grid", "pack") else {}
                row.append(str(sorted((k, str(v)) for k, v in info.items() if k != "in")))
            except tk.TclError:
                pass
            rows.append(tuple(row))
        out[name] = rows
    return out


@pytest.mark.parametrize("compact", [False, True])
def test_tabs_built_after_start_match_those_built_at_start(tmp_path, monkeypatch, compact):
    first = _app(tmp_path, monkeypatch, compact)
    try:
        assert set(first._made) == {"stats", "timing", "live"}       # first start: every tab sizes the window
        first.update()
        place = first.geometry()
        before = _look(first)                                         # (at the size it will open at again)
        dnd = {n: getattr(t, "_dnd", None) for n, t in first._made.items()}
    finally:
        _close_shown(first)
    again = _app(tmp_path, monkeypatch, compact)
    try:
        assert again._made == {}                                      # Stock Tools shown: no other tab yet
        again.update()                                                # just after the window shows
        while set(again._made) != {"stats", "timing", "live"}:
            again.update()
        again.update()
        assert again.geometry() == place
        assert _look(again) == before
        assert {n: getattr(t, "_dnd", None) for n, t in again._made.items()} == dnd     # drops work there too
    finally:
        again._on_close(ask=False)


def test_choosing_a_tab_builds_it_at_once(tmp_path, monkeypatch):
    _close_shown(_app(tmp_path, monkeypatch, False))
    app = _app(tmp_path, monkeypatch, False)
    try:
        app.after_cancel(app._rest_id)                                # (not left to the timer)
        assert app._made == {}
        app.notebook.select(3)
        app.update()
        assert set(app._made) == {"live"} and app.live_page.body.winfo_children()
        assert app.tt_tab is app._made["timing"]                      # asked for in code: built then
        assert not app.running and not any(t.running for t in app.built_tabs())
    finally:
        app._on_close(ask=False)


def test_the_last_tab_shown_is_built_before_the_window_opens(tmp_path, monkeypatch):
    first = _app(tmp_path, monkeypatch, False)
    first.notebook.select(2)
    _close_shown(first)                                               # remembers Timing Tools
    app = _app(tmp_path, monkeypatch, False)
    try:
        assert set(app._made) == {"timing"}
        assert app.notebook.index("current") == 2
    finally:
        app._on_close(ask=False)
