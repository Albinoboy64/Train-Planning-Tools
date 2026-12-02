"""The drawn Windows 11 look (rstools/theme.py): rounded buttons, text boxes, tabs, scrollbars, sliders and progress
bars drawn as images for the display's scaling, in each theme's colours."""
from __future__ import annotations

import pytest

from rstools import theme


def _names(layout):
    for name, opts in layout or []:
        yield name, opts
        yield from _names(opts.get("children"))


def test_a_rounded_image_is_drawn_once_per_size_colour_and_scale():
    a = theme.rounded_image(14, 14, 4.0, "#FDFDFD", "#CFCFCF", 1.0)
    assert theme.rounded_image(14, 14, 4.0, "#FDFDFD", "#CFCFCF", 1.0) is a          # cached
    assert theme.rounded_image(14, 14, 4.0, "#F4F4F4", "#CFCFCF", 1.0) != a          # another colour
    assert theme.rounded_image(21, 21, 6.0, "#FDFDFD", "#CFCFCF", 2.0) != a          # another scale
    assert a.startswith("iVBOR")                                         # a PNG, as base64


def test_high_contrast_draws_square_thick_edges():
    plain, hc = theme._control_sizes(1.0, False), theme._control_sizes(1.0, True)
    assert plain["r"] > 0 and hc["r"] == 0 and hc["edge"] >= 2
    assert theme._control_sizes(2.0, False)["r"] == 2 * plain["r"]      # corners grow with the scaling


def test_each_mode_draws_its_own_colours():
    z = theme._control_sizes(1.0, False)
    specs = {m: theme._control_specs(dict(theme.PALETTES[m], name=m), z) for m in ("light", "dark", "contrast")}
    assert specs["light"]["btn"] != specs["dark"]["btn"] != specs["contrast"]["btn"]
    for m, spec in specs.items():
        assert spec["run"][3] == theme.PALETTES[m]["accent"]               # Run is the accent colour
        assert spec["grip"][11] == theme.PALETTES[m]["accent"]             # the slider's grip has an accent dot


def test_the_windows_accent_is_fitted_to_the_theme():
    for m in ("light", "dark"):
        p = dict(theme.PALETTES[m], name=m)
        for colour in ("#FFB900", "#0078D4", "#E3008C", "#00CC6A"):
            fit = theme.accent_for(colour, p)
            assert theme.contrast_ratio(fit["accent"], p["bg"]) >= 3.0
            assert theme.contrast_ratio(fit["accent"], fit["accent_fg"]) >= 4.5


def test_drawn_layouts_keep_their_parts_and_states(tk_root):
    from tkinter import ttk
    for mode in ("light", "dark", "contrast"):
        theme.apply(tk_root, mode)
        style = ttk.Style(tk_root)
        for cls, part, keep in (("TButton", "Button.border", "Button.label"),
                                ("Run.TButton", "Run.border", "Button.label"),
                                ("TEntry", "Entry.field", "Entry.textarea"),
                                ("TCombobox", "Combobox.field", "Combobox.textarea"),
                                ("TNotebook.Tab", "Notebook.tab", "Notebook.label")):
            found = dict(_names(style.layout(cls)))
            drawn = [n for n in found if n.startswith("TPT") and n.endswith("." + part)]
            assert drawn, (mode, cls)
            assert keep in found, (mode, cls)                              # the text is still drawn
            assert "border" not in found[drawn[0]], (mode, cls)           # clam's flag would hide it
        combo = style.layout("TCombobox")
        assert len(combo) == 1 and any(n.endswith("downarrow") for n, _o in _names(combo))   # arrow in the box
        for cls, part in (("Vertical.TScrollbar", "Vertical.Scrollbar.thumb"),
                          ("Horizontal.TScale", "Horizontal.Scale.slider"),
                          ("Horizontal.TProgressbar", "Horizontal.Progressbar.pbar")):
            assert any(n.startswith("TPT") and n.endswith(part) for n, _o in _names(style.layout(cls))), cls
    b = ttk.Button(tk_root, text="Run")                                # the states still work
    for state in ("disabled", "pressed", "active", "focus"):
        b.state([state])
        assert b.instate([state])
        b.state(["!" + state])


def test_a_new_scaling_gets_its_own_drawn_elements(tk_root):
    from tkinter import ttk
    theme.apply(tk_root, "light")
    style = ttk.Style(tk_root)
    first = style.layout("TButton")[0][0]
    tk_root.ui_scale = 2.0
    theme.apply_sizes(tk_root)
    second = style.layout("TButton")[0][0]
    assert first != second and second.startswith("TPT") and second.endswith(".Button.border")
    tk_root.ui_scale = 1.0
    theme.apply_sizes(tk_root)
    assert style.layout("TButton")[0][0] == first                     # made once per size, used again


def test_a_tk_that_cannot_draw_the_images_keeps_clams_look(tk_root, monkeypatch):
    from tkinter import ttk
    monkeypatch.setattr(theme, "rounded_image", lambda *a, **k: b"not a png")
    tk_root.__dict__.pop("_control_key", None)
    tk_root.__dict__.pop("_control_images", None)
    theme.apply(tk_root, "dark")                                       # no error
    assert ttk.Style(tk_root).layout("TButton")[0][0] == "Button.border"


def test_the_title_bar_call_is_harmless_where_windows_ignores_it(tk_root, monkeypatch):
    class Refuses:
        def DwmSetWindowAttribute(self, *args):
            raise OSError("not on this Windows")

    class User32:
        def GetParent(self, _hwnd):
            return 0
    monkeypatch.setattr(theme, "win", lambda: (User32(), None, Refuses()), raising=False)
    theme.title_bar(tk_root, True)                                     # no error
    theme.title_bar(tk_root, False)


@pytest.mark.parametrize("mode", ["light", "dark", "contrast"])
def test_prewarm_draws_the_controls(mode):
    p = dict(theme.PALETTES[mode], name=mode)
    theme.prewarm_controls(p, 1.5)
    z = theme._control_sizes(1.5, mode == "contrast")
    info = theme.rounded_image.cache_info()
    theme.prewarm_controls(p, 1.5)
    assert theme.rounded_image.cache_info().hits >= info.hits + len(theme._control_specs(p, z))


def test_control_images_are_solid_over_the_window_colour():
    """Tk draws an image with see-through pixels several times slower: each control image is mixed with the
    colour behind it (only the slider's small grip, over its track, keeps see-through corners)."""
    import base64
    import zlib
    p = dict(theme.PALETTES["dark"], name="dark")
    z = theme._control_sizes(1.0, False)
    for name, args in theme._control_specs(p, z).items():
        png = base64.b64decode(theme.rounded_image(*args, behind=theme._behind(name, p)))
        raw = zlib.decompress(png[png.index(b"IDAT") + 4:])
        w = args[0]
        alphas = {raw[row * (4 * w + 1) + 1 + 4 * x + 3] for row in range(args[1]) for x in range(w)}
        assert (alphas == {255}) != name.startswith("grip"), name


def _window_work_time(tmp_path, monkeypatch, drawn: bool) -> float:
    """The shortest of three: two theme switches and a rescale there and back, every tab built, all redrawn."""
    import time
    tk = pytest.importorskip("tkinter")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / ("d" if drawn else "c")))
    monkeypatch.setenv("HOME", str(tmp_path))
    from cwn_compare import gui
    monkeypatch.setattr(gui.App, "_startup_update_check", lambda self: None)
    monkeypatch.setattr(gui.theme, "window_dpi", lambda root: 96)
    monkeypatch.setattr(gui.theme, "displays", lambda: [])
    if not drawn:
        monkeypatch.setattr(theme, "_controls", lambda *a: None)       # clam's own look, for the baseline
    try:
        app = gui.App()
    except tk.TclError:
        pytest.skip("no display")
    try:
        app.geometry("1200x800+0+0")
        for name in app._TAB_ORDER:
            app._make_tab(name)
        app.update()
        best = float("inf")
        for _ in range(3):
            t = time.perf_counter()
            for mode in ("dark", "light"):
                app.apply_theme(mode)
                for i in range(4):
                    app.notebook.select(i)
                    app.update()
            for dpi in (144, 96):
                app.dpi_changed(dpi)
                app.update()
            best = min(best, time.perf_counter() - t)
        return best
    finally:
        app._on_close(ask=False)


def test_the_drawn_look_keeps_the_window_quick(tmp_path, monkeypatch):
    """Redrawing the window with the drawn controls takes at most about twice as long as with clam's own: 3.42.83's
    first draft took 36 times as long (each box painted as hundreds of tiny tiles) and stalled the tests for an hour."""
    clam = _window_work_time(tmp_path, monkeypatch, drawn=False)
    monkeypatch.undo()
    drawn = _window_work_time(tmp_path, monkeypatch, drawn=True)
    assert drawn < 2.5 * clam + 0.5, (drawn, clam)
