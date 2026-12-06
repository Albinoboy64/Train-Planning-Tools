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
    assert a.startswith("<svg") and 'width="14"' in a                     # an SVG drawing, for Tk 9 to draw


def _pixels(root, data):
    """(width, height, RGBA bytes) of a drawn image, as Tk draws it."""
    import base64
    import io
    from PIL import Image
    import tkinter as tk
    img = tk.PhotoImage(master=root, data=data, format=theme.IMAGE_FORMAT)
    png = img.tk.call(img, "data", "-format", "png")
    im = Image.open(io.BytesIO(base64.b64decode(png) if isinstance(png, str) else png)).convert("RGBA")
    return im.width, im.height, im.tobytes()


def test_every_drawn_image_is_drawn_by_tk_at_its_size(tk_root):
    """Each drawn image (controls, tick boxes, icons) is one Tk reads, at exactly the size asked for."""
    from rstools import icons
    p = dict(theme.PALETTES["light"], name="light")
    for k in (1.0, 1.5):
        for name, args in theme._control_specs(p, theme._control_sizes(k, False)).items():
            w, h, _ = _pixels(tk_root, theme.rounded_image(*args, behind=theme._behind(name, p)))
            assert (w, h) == (args[0], args[1]), name
        size, gap = theme._indicator_size(k)
        for _n, kind, on, box, line, mark in theme._indicator_specs(p):
            assert _pixels(tk_root, theme.indicator_image(kind, on, size, gap, box, line, mark or box))[:2] == (
                size + gap, size)
    for name in icons.SHAPES:
        w, h, px = _pixels(tk_root, icons.draw(name, 21, "#202020"))
        assert (w, h) == (21, 21) and (name == "blank") == (max(px[3::4]) == 0), name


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
                                ("Accent.TButton", "Accent.border", "Button.label"),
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


def test_other_windows_get_the_themes_title_bar(tk_root, monkeypatch):
    """Settings, the guide and the other windows get a dark title bar in dark and high contrast, when shown and
    when the theme changes while they are open."""
    import tkinter as tk
    calls = []
    monkeypatch.setattr(theme, "_dark_title_bar", lambda w, dark: calls.append((w, dark)))
    theme.apply(tk_root, "dark")
    win = tk.Toplevel(tk_root)
    try:
        win.update()
        assert (win, True) in calls
        theme.apply(tk_root, "light")
        assert (win, False) in calls
    finally:
        win.destroy()


def test_a_frame_shown_as_a_window_gets_the_themes_title_bar(tk_root, monkeypatch):
    """Live View's window is its results frame made a window (wm manage), not a Toplevel: it too gets the dark
    title bar when shown and when the theme changes, and no longer once it is back in its tab."""
    import tkinter as tk
    calls = []
    monkeypatch.setattr(theme, "_dark_title_bar", lambda w, dark: calls.append((w, dark)))
    theme.apply(tk_root, "dark")
    frame = tk.Frame(tk_root)
    try:
        frame.tk.call("wm", "manage", frame)
        theme.own_window(frame, True)
        frame.update()
        assert (frame, True) in calls
        theme.apply(tk_root, "light")
        assert (frame, False) in calls
        frame.tk.call("wm", "forget", frame)
        theme.own_window(frame, False)
        calls.clear()
        theme.apply(tk_root, "dark")
        assert all(w is not frame for w, _dark in calls)
    finally:
        frame.destroy()


@pytest.mark.parametrize("mode", ["light", "dark", "contrast"])
def test_prewarm_draws_the_controls(mode):
    p = dict(theme.PALETTES[mode], name=mode)
    theme.prewarm_controls(p, 1.5)
    z = theme._control_sizes(1.5, mode == "contrast")
    info = theme.rounded_image.cache_info()
    theme.prewarm_controls(p, 1.5)
    assert theme.rounded_image.cache_info().hits >= info.hits + len(theme._control_specs(p, z))


def test_control_images_are_solid_over_the_window_colour(tk_root):
    """Tk draws an image with see-through pixels several times slower: each control image is drawn over the
    colour behind it (only the slider's small grip, over its track, keeps see-through corners)."""
    p = dict(theme.PALETTES["dark"], name="dark")
    z = theme._control_sizes(1.0, False)
    for name, args in theme._control_specs(p, z).items():
        _w, _h, px = _pixels(tk_root, theme.rounded_image(*args, behind=theme._behind(name, p)))
        assert (set(px[3::4]) == {255}) != name.startswith("grip"), name


def _window_work_time(tmp_path, monkeypatch, drawn: bool) -> float:
    """Two theme switches and a rescale there and back, every tab built and shown, all redrawn (one round: the
    limit leaves room for a busy machine, and the slowdown it is for was 36 times)."""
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
        t = time.perf_counter()
        for mode in ("dark", "light"):
            app.apply_theme(mode)
            for i in range(4):
                app.notebook.select(i)
                app.update()
        for dpi in (144, 96):
            app.dpi_changed(dpi)
            app.update()
        return time.perf_counter() - t
    finally:
        app._on_close(ask=False)


@pytest.mark.alone
def test_the_drawn_look_keeps_the_window_quick(tmp_path, monkeypatch):
    """Redrawing the window with the drawn controls takes at most about twice as long as with clam's own: 3.42.83's
    first draft took 36 times as long (each box painted as hundreds of tiny tiles) and stalled the tests for an hour."""
    clam = _window_work_time(tmp_path, monkeypatch, drawn=False)
    monkeypatch.undo()
    drawn = _window_work_time(tmp_path, monkeypatch, drawn=True)
    assert drawn < 2.5 * clam + 0.5, (drawn, clam)


def test_tables_shade_every_other_row_and_the_row_under_the_pointer(tk_root):
    import tkinter as tk
    from tkinter import ttk
    from rstools import widgets
    top = tk.Toplevel(tk_root)
    tree = widgets.table_look(ttk.Treeview(top, columns=("a",), show="headings", height=8))
    tree.pack()
    tree.tag_configure("changed", background="#FFF2CC")          # a table's own colours first, then the shading
    widgets.table_colours(tree, dict(theme.PALETTES["light"], name="light"))
    rows = [tree.insert("", "end", values=(i,), tags=("changed",) + widgets.stripe_tag(i)) for i in range(4)]
    assert [widgets.STRIPE in tree.item(r, "tags") for r in rows] == [False, True, False, True]
    assert all("changed" in tree.item(r, "tags") for r in rows)                  # their own tags kept
    head = tree.insert("", 0, values=("details",), open=False)
    for i in range(2):
        tree.insert(head, "end", values=(i,))
    widgets.restripe(tree)                                       # as shown: the closed row's own rows not counted
    shaded = [r for r in tree.get_children("") if widgets.STRIPE in tree.item(r, "tags")]
    assert shaded == [rows[0], rows[2]]
    tree.item(head, open=True)
    widgets.restripe(tree)
    order = [head, *tree.get_children(head), *rows]
    assert [widgets.STRIPE in tree.item(r, "tags") for r in order] == [False, True, False, True, False, True, False]
    for _ in range(100):
        top.update()
        if tree.bbox(rows[1]):
            break
    y = tree.bbox(rows[1])[1] + 2
    tree.event_generate("<Motion>", x=5, y=y)
    assert tree.tag_has(widgets.HOVER) == (rows[1],)
    tree.event_generate("<Motion>", x=5, y=tree.bbox(rows[2])[1] + 2)
    assert tree.tag_has(widgets.HOVER) == (rows[2],)               # only the row under the pointer
    tree.event_generate("<Leave>")
    assert tree.tag_has(widgets.HOVER) == ()
    top.destroy()


def test_a_file_box_says_files_can_be_dropped_and_takes_a_drop_on_the_hint(tk_root):
    import tkinter as tk
    from types import SimpleNamespace
    from cwn_compare.gui_shell import ShellMixin
    from rstools import widgets
    var = tk.StringVar(tk_root)
    for dnd, hinted in (("DND_Files", True), ("", False)):
        app = SimpleNamespace(_dnd=dnd, recent=lambda kind, exts: [])
        box = ShellMixin.file_box(app, tk_root, var, "cwn")       # type: ignore[arg-type]
        hints = [w for w in box.winfo_children() if getattr(w, "_placeholder", None) is not None]
        assert bool(hints) == hinted
        for hint in hints:
            assert hint._placeholder.text == "Drop a file here"
            assert widgets.box_of(hint) is box and widgets.box_of(box) is box
        box.destroy()


def test_buttons_get_the_icon_their_words_ask_for(tk_root):
    from tkinter import ttk
    from rstools import icons
    theme.apply(tk_root, "light")
    want = {"Open settings folder": "folder", "Open folder": "folder", "Browse...": "folder",
            "Open release page": "popout", "Open output": "file", "Open in Excel": "file", "Add row": "add",
            "<<": "back", ">>": "forward", "Play": "run", "Pause": "pause", "Close": "", "Save": ""}
    for text, icon in want.items():
        b = ttk.Button(tk_root, text=text)
        assert icons._for_button(b)[0] == icon, text
        icons.refresh_button(b)
        assert str(b.cget("compound")) == ("image" if text in ("<<", ">>") else "left" if icon else "none"), text
        b.destroy()
    main = ttk.Button(tk_root, text="Download and install", style="Accent.TButton")
    assert icons._for_button(main) == ("", "")                     # a main button is coloured, not given a play icon
    main.destroy()


def test_settings_tables_shade_their_rows_in_the_theme_in_use(tk_root):
    from rstools import table_editor, widgets
    theme.apply(tk_root, "light")
    rows = [{"a": str(i)} for i in range(5)]
    ed = table_editor.TableEditor(tk_root, [table_editor.Column("a")], lambda: rows, lambda r: True)
    kids = ed.tree.get_children()
    assert [widgets.STRIPE in ed.tree.item(k, "tags") for k in kids] == [False, True, False, True, False]
    assert str(ed.tree.tag_configure(widgets.STRIPE, "background")) == theme.PALETTES["light"]["row_alt"]
    theme.apply(tk_root, "dark")                                   # Settings open while the theme changes
    assert str(ed.tree.tag_configure(widgets.STRIPE, "background")) == theme.PALETTES["dark"]["row_alt"]
    assert str(ed.save_btn.cget("style")) == "Accent.TButton"
    ed.destroy()
    theme.apply(tk_root, "light")


def test_the_track_maps_upkeep_is_one_menu_greyed_while_its_work_runs():
    from rstools.trackmap.window import MenuEntry
    e = MenuEntry()
    assert e.instate(["!disabled"]) and e.menu_state() == "normal"
    e.state(["disabled"])
    assert e.instate(["disabled"]) and not e.instate(["!disabled"]) and e.menu_state() == "disabled"
    e.state(["!disabled"])
    assert e.menu_state() == "normal"


def test_high_contrast_hints_are_set_apart_from_typed_text(tk_root):
    """In high contrast an empty box's hint (Drop a file here, Downloads) is silver italics, not white like typed
    text; the other themes keep their grey."""
    from tkinter import font, ttk
    from rstools.widgets import Placeholder
    theme.setup_fonts(tk_root)
    box = ttk.Entry(tk_root)
    box.pack()
    tk_root.deiconify()                         # a hint is placed once its box is on the screen
    tk_root.update()
    hint = Placeholder(box, "Drop a file here")
    for mode in ("light", "dark", "contrast"):
        theme.apply(tk_root, mode)
        hint._update()
        assert hint.label.cget("foreground").upper() == theme.PALETTES[mode]["hint"]
        assert hint.label.cget("foreground").upper() != theme.PALETTES[mode]["fg"]
    assert font.nametofont(hint.label.cget("font"), tk_root).actual("slant") == "italic"


def test_a_hint_is_placed_only_once_its_box_is_shown(tk_root):
    """A box filled before it is first shown (a file restored at start-up) never has its hint placed: placed in a
    box not yet drawn, 1 pixel high, the hint stuck out above it and, once the file filled the box, Windows left
    that part of the box undrawn (the tops of the path's first letters cut off, or a piece of another control
    left there). A box shown empty gets its hint, and loses it when filled."""
    import ctypes
    import tkinter as tk
    from tkinter import ttk
    from rstools.widgets import Placeholder
    filled, empty = tk.StringVar(), tk.StringVar()
    early, late = ttk.Combobox(tk_root, textvariable=filled), ttk.Combobox(tk_root, textvariable=empty)
    hints = Placeholder(early, "Drop a file here"), Placeholder(late, "Drop a file here")
    assert not any(h.label.winfo_manager() for h in hints)          # nothing placed in a box not shown yet
    filled.set(r"C:\Users\someone\Desktop\plan.xml")
    early.pack(fill="x")
    late.pack(fill="x")
    tk_root.deiconify()
    tk_root.update()
    assert hints[0].label.winfo_manager() == "" and hints[1].label.winfo_manager() == "place"
    label = hints[1].label
    assert 0 <= label.winfo_y() and label.winfo_y() + label.winfo_height() <= late.winfo_height()   # inside it
    empty.set("plan.xml")
    tk_root.update()
    assert not label.winfo_ismapped() and not ctypes.windll.user32.IsWindowVisible(int(label.winfo_id()))


def test_high_contrast_draws_unavailable_controls_in_its_green():
    """As Windows' High Contrast does: a greyed button's edge is green like its text, so it is not taken for one
    that works; the other themes keep their soft edge."""
    z = theme._control_sizes(1.0, True)
    hc = theme._control_specs(dict(theme.PALETTES["contrast"], name="contrast"), z)
    green = theme.PALETTES["contrast"]["disabled"]
    assert hc["btn_dis"][4] == hc["run_dis"][4] == hc["field_dis"][4] == green
    light = theme._control_specs(dict(theme.PALETTES["light"], name="light"), theme._control_sizes(1.0, False))
    assert light["btn_dis"][4] == theme.PALETTES["light"]["control_edge"]


@pytest.mark.parametrize("rounded", [True, False])
def test_pop_ups_have_windows_rounded_edge_on_windows_11_and_their_own_elsewhere(tk_root, monkeypatch, rounded):
    """Windows 11 rounds a tooltip's, a suggestion list's and a corner notice's corners and draws their edge (in the
    theme's colour, with its shadow); they then leave out their own edge, which would show twice. Older Windows
    keeps square pop-ups with the app's own 1 px edge."""
    from tkinter import ttk
    from rstools import autocomplete, widgets
    monkeypatch.setattr(theme, "rounded_popups", lambda: rounded)
    p = theme.apply(tk_root, "dark")
    tk_root.palette = p
    button = ttk.Button(tk_root, text="Browse...")
    button.pack()
    tk_root.deiconify()
    tk_root.update()
    tip = widgets.Tooltip(button, "Choose the original CWN.")
    tip.show()
    tk_root.update()
    try:
        assert tip.tip is not None
        label = tip.tip.winfo_children()[0]
        assert int(label.cget("borderwidth")) == (0 if rounded else 1)
        assert bool(tip.tip.__dict__.get("_rounding")) is rounded     # set again each time it is shown
    finally:
        tip.hide()
    entry = ttk.Entry(tk_root)
    entry.pack()
    suggest = autocomplete.Suggest(entry, lambda: ["Brighton", "Bognor Regis"])
    suggest.show(["Brighton", "Bognor Regis"])
    tk_root.update()
    assert suggest.box is not None and int(suggest.box.cget("borderwidth")) == (0 if rounded else 1)
    suggest.hide()


def test_a_drop_down_lists_edge_and_the_menus_are_drawn_by_windows_11(tk_root, monkeypatch):
    """On Windows 11 a combobox's list loses ttk's square edge for Windows' rounded one, and one hook (made once)
    gives every menu Windows' rounded corners and the theme's edge in place of its old white frame."""
    monkeypatch.setattr(theme, "rounded_popups", lambda: True)
    theme.apply(tk_root, "dark")
    from tkinter import ttk
    assert int(ttk.Style(tk_root).lookup("ComboboxPopdownFrame", "borderwidth") or 0) == 0
    assert tk_root.tk.call("info", "exists", "::tpt_popdown_rounded")
    hooks = list(theme._MENU_HOOK)
    assert hooks and hooks[0]                                # (made on this thread: Tk's)
    theme.apply(tk_root, "light")
    assert theme._MENU_HOOK == hooks                         # not made twice


def test_only_tks_own_menus_get_the_theme_frame():
    """The menu bar's lists and Tk's right-click menus get the dark frame; the window's system menu (Alt+Space) and
    a file dialog's right-click menus are Windows' own, light in a dark theme, and keep their own frame. The flags
    and owners are the ones Windows gave for each kind, opened for real on 2026-12-06."""
    assert theme.tks_menu(0x14, "MenuWindowClass")              # a right-click menu (tk_popup)
    assert theme.tks_menu(0x4, "TkTopLevel")                    # the menu bar's File list
    assert not theme.tks_menu(0xC, "TkTopLevel")                # the system menu: GUI_SYSTEMMENUMODE
    assert not theme.tks_menu(0x14, "SHELLDLL_DefView")         # a file dialog's right-click menu
    assert not theme.tks_menu(0x14, "#32770")
    assert theme.tks_menu(0x14, None)                            # not told: as before
