"""The UI audit of 3.42.96 (UI-1 to UI-11, B1 to B14, C1 to C18): what the window shows and says. Synthetic only."""
import re


def test_update_notes_show_only_whats_new_as_plain_text():
    """UI-6: the update window shows the version's own notes, without the release page's introduction or markdown."""
    from rstools.updater import whats_new
    body = ("Download **TrainPlanningTools.exe** below.\r\n\r\nSHA-256: `abc`\r\n\r\n## What's new in 9.9.9\r\n\r\n"
            "* **Faster** reading of *big* files\r\n* Fixed `Stop`\r\n")
    assert whats_new(body) == "\u2022 Faster reading of big files\n\u2022 Fixed Stop"
    assert whats_new("notes") == "notes"
    assert whats_new("") == ""


def test_run_end_box_only_when_the_app_is_in_the_background(monkeypatch):
    """C2: no box while the user is looking at the app (the log, status bar and notice say it); warnings always."""
    from tkinter import messagebox
    from rstools import notify
    shown = []
    monkeypatch.setattr(messagebox, "showinfo", lambda *a, **k: shown.append("info"))
    monkeypatch.setattr(messagebox, "showwarning", lambda *a, **k: shown.append("warn"))
    monkeypatch.setattr(notify, "BOX_ONLY_IN_BACKGROUND", True)
    monkeypatch.setattr(notify, "app_in_front", lambda _root: True)
    notify.finished_box(object(), "T", "done")
    notify.finished_box(object(), "T", "careful", warn=True)
    assert shown == ["warn"]
    monkeypatch.setattr(notify, "app_in_front", lambda _root: False)
    notify.finished_box(object(), "T", "done")
    assert shown == ["warn", "info"]


def test_warnings_and_failures_go_in_the_message_bar_while_the_app_is_in_front(app, monkeypatch):
    """A run that ends with warnings, or fails, while the user is looking at the app shows in the message bar
    over the tools (no box to close); in the background it is still a box, seen on coming back."""
    from tkinter import messagebox
    from rstools import notify
    shown = []
    for kind in ("showinfo", "showwarning", "showerror"):
        monkeypatch.setattr(messagebox, kind, lambda *a, kind=kind, **k: shown.append(kind))
    monkeypatch.setattr(notify, "BOX_ONLY_IN_BACKGROUND", True)
    monkeypatch.setattr(notify, "app_in_front", lambda _root: True)
    notify.finished_box(app, "Train Planning Tools - Stats Pack", "Saved.\nOne day had no trains.", warn=True)
    app.update_idletasks()
    assert shown == [] and app.banner.shown()
    assert app.banner.title.cget("text") == "Stats Pack finished with warnings"
    assert app.banner.cget("style") == "BannerWarn.TFrame" and not app.banner.more.winfo_manager()
    notify.failed_box(app, "Train Planning Tools", "\n".join(f"line {i}" for i in range(20)))
    app.update_idletasks()
    assert shown == [] and app.banner.title.cget("text") == "Failed"
    assert app.banner.cget("style") == "BannerError.TFrame" and app.banner.more.winfo_manager() == "grid"
    assert str(app.banner.text.cget("text")).endswith("...")        # the first lines; Show all has the rest
    app.banner.hide()
    assert not app.banner.shown()
    monkeypatch.setattr(notify, "app_in_front", lambda _root: False)
    notify.failed_box(app, "Train Planning Tools", "boom")
    notify.finished_box(app, "T", "careful", warn=True)
    assert shown == ["showerror", "showwarning"] and not app.banner.shown()


def test_file_names_read_as_words():
    """B9: Settings shows where a layout came from as words, not as a raw file name."""
    from rstools.naming import plain_file_name
    assert plain_file_name("SNGX_Berthing_Char_Traffic_Dec_26_Proof__2.xlsx") == \
        "SNGX Berthing Char Traffic Dec 26 Proof 2"
    assert plain_file_name(r"C:\Charts\TLGN chart.xlsx") == "TLGN chart"
    assert plain_file_name("edited in Settings") == "edited in Settings"
    assert plain_file_name("v1.2 notes") == "v1.2 notes"


def test_themed_name_box_answers_and_cancels(tk_root):
    """UI-10: the name box is a themed dialog: OK gives the text typed, Cancel gives None."""
    from rstools import widgets
    answers = []

    def answer(keys):
        win = next(w for w in tk_root.winfo_children() if w.winfo_class() == "Toplevel")
        entry = next(w for w in win.winfo_children()[0].winfo_children() if w.winfo_class() == "TEntry")
        assert entry.get() == "start"
        buttons = {}
        stack = [win]
        while stack:
            w = stack.pop()
            stack.extend(w.winfo_children())
            if w.winfo_class() == "TButton":
                buttons[str(w.cget("text"))] = w
        if keys == "ok":
            entry.delete(0, "end")
            entry.insert(0, "DEC26 Brighton")
            buttons["OK"].invoke()
        else:
            buttons["Cancel"].invoke()
    for keys in ("ok", "cancel"):
        tk_root.after(200, lambda k=keys: answer(k))
        answers.append(widgets.ask_text(tk_root, "Name", "Name for these settings:", "start"))
    assert answers == ["DEC26 Brighton", None]


def test_window_wording_after_the_audit(app):
    """B3, B6 and B14 in the main window."""
    app.update_idletasks()
    # B14: the tab's own saved settings under its name; an empty tab says so in words, not '(0)'
    app._fill_saved_menu()
    m = app.saved_menu
    labels = [m.entrycget(i, "label") for i in range(m.index("end") + 1) if m.type(i) != "separator"]
    assert "No saved settings" in labels and any(lab.endswith("(this tab)") for lab in labels)
    assert not any(lab.endswith("(0)") for lab in labels)
    # B6: one label for the highlight colour, whatever the task
    for mode in ("compare", "cumulative"):
        app._set_mode(mode)
        assert app.colour_lbl.cget("text") == "Highlight colour:"
    assert app.swap_btn.cget("text") == "Swap the two files"
    # B3: no swapping between a timetable and train prints
    tt = app.tt_tab
    tt._set_mode("print_tt")
    tt.update_idletasks()
    assert not tt.swap_btn.winfo_ismapped() and not tt.swap_btn.grid_info()
    tt._set_mode("prints")
    assert tt.swap_btn.grid_info()


def test_about_has_a_project_link(app):
    """B10: About shows the project page as a link."""
    app._about()
    win = app.about_win
    try:
        texts = []
        stack = [win]
        while stack:
            w = stack.pop()
            stack.extend(w.winfo_children())
            if w.winfo_class() == "TLabel":
                texts.append((str(w.cget("text")), str(w.cget("style"))))
        assert any(t.startswith("https://github.com/") and s == "Link.TLabel" for t, s in texts)
    finally:
        win.destroy()


def test_links_keep_the_theme_blue_under_a_red_windows_accent(tk_root, monkeypatch):
    """B9: following Windows with a red accent, links stay the theme's blue (red reads as an error)."""
    from rstools import theme
    monkeypatch.setattr(theme, "windows_accent", lambda: "#C42B1C")
    monkeypatch.setattr(theme, "resolve", lambda _mode: "light")
    p = theme.apply(tk_root, "system")
    assert p["link"] == theme.PALETTES["light"]["accent"] and p["accent"] != p["link"]


def test_live_view_list_marks_changes_with_a_block_not_a_row(app, tmp_path):
    """C4: each listed item has a block in its change colour; the rows themselves are not filled."""
    from rstools.live.model import LiveItem, LiveResult, LiveRow
    tab = app.live_tab
    tab.mode_box.show("cwn")
    tab._mode_changed()
    files = {"a": [str(tmp_path / "a.xlsx")], "b": [str(tmp_path / "b.xlsx")]}
    for k, v in files.items():                            # the result belongs to the files in the boxes
        tab.vars[k].set(v[0])
    items = [LiveItem("k1", "G", "K1", "changed", "Time changed", [LiveRow(["Time", "0500", "0510"], "changed")]),
             LiveItem("k2", "G", "K2", "same", "Same", [LiveRow(["Time", "0500", "0500"], "same")])]
    tab._loaded("cwn", LiveResult("t", ["Field", "Original", "Updated"], items), False, {}, None, files)
    tab.filter_box.set("All")
    tab._fill_list()
    import time
    end = time.monotonic() + 10                           # the list is filled in batches
    while time.monotonic() < end and len(tab.listv.get_children()) < 2:
        tab.update()
    assert tab.listv.item("k1", "image") and not tab.listv.item("k2", "image")
    assert not tab.listv.tag_configure("changed", "background")          # no fill on the list's rows
    assert tab.detail.tag_configure("changed", "background")             # the details keep theirs


def test_live_view_options_follow_the_task(app, tmp_path):
    """C6: the associations check shows no pairing options (and leaves no blank row); C7: its empty boxes take
    the files just used for the same check on Timing Tools."""
    tt = app.tt_tab
    for key, name in (("base", "tracker.xlsx"), ("xml", "plan.xml"), ("vpt", "plan.vpt")):
        tt.as_vars[key].set(str(tmp_path / name))
    tab = app.live_tab
    tab.mode_box.show("associations")
    tab._mode_changed()
    tab.update_idletasks()
    assert not tab.ignore_cb.grid_info() and not tab.check_cb.grid_info() and not tab.opts_frame.grid_info()
    assert tab.vars["a"].get().endswith("tracker.xlsx") and tab.vars["xa"].get().endswith("plan.xml")
    assert tab.vars["xb"].get().endswith("plan.vpt")
    tab.mode_box.show("timetables")
    tab._mode_changed()
    assert tab.ignore_cb.grid_info() and tab.check_cb.grid_info() and tab.opts_frame.grid_info()


def test_stats_pack_hides_the_days_card_for_two_packs(app):
    """C8: comparing two stats packs has no days, operators or fleets to choose: the card is hidden and the
    cards after it are numbered on; mileage says why its days are greyed."""
    tab = app.stats_tab
    tab.mode.set("packs")
    tab._mode_changed()
    assert not tab.sel_frame.winfo_manager() and tab.run_frame.cget("text").endswith("Run")
    assert not tab.run_frame.cget("text").startswith("5.")
    tab.mode.set("mileage")
    tab._mode_changed()
    assert tab.sel_frame.winfo_manager() and "every date in the period" in tab.day_note.cget("text")


def test_station_book_lists_change_the_same_settings(app, tmp_path):
    """C9: the station list and the other operators' list show the ';' settings behind them (unchanged, so saved
    settings and the command line read them as before); Remove takes off the picked entries."""
    app._set_mode("station")
    v = app.book_vars
    for station, plats in (("Brighton", ""), ("Lewes", "1-2"), ("Hove", "")):
        v["station"].set(station)
        v["platforms"].set(plats)
        app._add_book_station()
    assert v["list"].get() == "Brighton; Lewes [1-2]; Hove"
    assert app.book_list_box.get(0, "end") == ("Brighton", "Lewes [1-2]", "Hove")
    app.book_list_box.selection_set(1)
    app._book_remove(app.book_list_box, "list")
    assert v["list"].get() == "Brighton; Hove"
    other = tmp_path / "XC trains.vpt"
    v["merge"].set(f"{tmp_path / 'a.xml'}; {other}")
    assert app.book_merge_box.get(0, "end") == ("a.xml", "XC trains.vpt")
    app.book_merge_box.selection_set(0)
    app._book_remove(app.book_merge_box, "merge")
    assert v["merge"].get() == str(other)
    # the services line left blank: the operator's own is shown greyed
    from rstools.stationbook import BOOK_OPERATORS
    from cwn_compare.stock_specs import BOOK_GROUPS
    app.book_group.set(dict(BOOK_GROUPS)["SNGX"])
    assert app.book_services_hint.cget("text") == BOOK_OPERATORS["SNGX"][1]


def test_berthing_buttons_say_what_they_open(app):
    """C10: the two location buttons on the berthing chart task say which locations they edit."""
    app._set_mode("berth")
    assert app.berth_edit_btn.cget("text") == "Edit location sets..."
    assert app.berth_places_btn.cget("text") == "Locations on this chart..."


def test_settings_lists_the_common_limits_first_and_keeps_its_size(app):
    """C11: the limits page lists the common limits first, then the advanced ones; the window's size is kept."""
    from rstools import limits
    from rstools.settings_dialog import COMMON_LIMITS, _limit_label
    assert set(COMMON_LIMITS) <= set(limits.DEFAULTS)
    assert all("_" not in _limit_label(n) for n in limits.DEFAULTS)    # words, not the setting's name
    win = app.open_settings()
    app.update()
    shown = win.state() == "normal"            # (the test app is hidden, so its windows may be too)
    place = win.geometry()
    win.close()
    assert app.opts.settings_window == (place if shown else "")
    assert re.fullmatch(r"\d+x\d+[+-]-?\d+[+-]-?\d+", place)


def test_shortcuts_window_is_a_table(app):
    """C12: Help > Keyboard shortcuts is the app's own window, keys and what they do side by side."""
    app._shortcuts()
    win = app.shortcuts_win
    try:
        texts = []
        stack = [win]
        while stack:
            w = stack.pop()
            stack.extend(w.winfo_children())
            if w.winfo_class() == "TLabel":
                texts.append(w.cget("text"))
        assert "F1" in texts and any("F5" in s for s in texts) and "Drag and drop" in texts
    finally:
        win.destroy()


def test_guide_bullets_start_with_a_bold_name():
    """C13: a bullet's short name before its colon is shown in bold; a long sentence with a colon is not."""
    from rstools.guide import BULLET, lead_in
    assert lead_in(BULLET + "Station: the station to make") == (BULLET + "Station:", " the station to make")
    long = BULLET + "Choose the file that the original timetable was exported to: then press Compare"
    assert lead_in(long) == ("", long)
    assert lead_in("Plain text: not a bullet") == ("", "Plain text: not a bullet")


def test_run_summaries_leave_out_zero_counts():
    """C15: a run summary lists only the counts that are not zero."""
    from rstools.naming import nonzero
    assert nonzero([(3, "new"), (0, "removed"), (1, lambda n: "change" + "s" * (n != 1))]) == "3 new, 1 change"
    assert nonzero([(0, "new")], "no changes") == "no changes"
    assert nonzero([(1200, "added")]) == "1,200 added"


def test_a_missing_output_folder_is_offered_to_be_made(tk_root, tmp_path, monkeypatch):
    """C16: a missing local output folder is made when the user agrees; declining or a relative path stops."""
    from tkinter import messagebox
    from rstools.widgets import folder_ready
    asked = []
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: asked.append(a) or answer[0])
    monkeypatch.setattr(messagebox, "showwarning", lambda *a, **k: asked.append(("warn",) + a))
    answer = [False]
    target = tmp_path / "out" / "deeper"
    assert not folder_ready(tk_root, "T", str(target)) and not target.exists()
    answer[0] = True
    assert folder_ready(tk_root, "T", str(target)) and target.is_dir()
    assert folder_ready(tk_root, "T", "") and folder_ready(tk_root, "T", str(target))
    asked.clear()
    assert not folder_ready(tk_root, "T", "relative\folder") and asked[0][0] == "warn"


def test_stats_pack_fleets_spread_across_a_wide_window(app):
    """C17: the fleet chips use the card's width: as many across as fit, more lines when it is narrow, each
    operator's chip on a line of its own with its fleets under it."""
    import tkinter as tk
    from rstools.widgets import Pill, Pills
    assert isinstance(app.stats_tab.fleet_frame, Pills)
    top = tk.Toplevel(app)
    try:
        v = [tk.BooleanVar(top, True) for _i in range(13)]
        chips = Pills(top, [Pill("SNGX (BI, SU, SL)", v[0], bold=True, line=True, indent=0)]
                      + [Pill(f"377/{i}", var, line=i == 1, indent=18, group="fleet")
                         for i, var in enumerate(v[1:], 1)], wrap=True)
        lines = {}
        for width in (1200, 300):
            chips.place(x=0, y=0, width=width)
            top.geometry(f"{width + 20}x400")
            top.update()
            assert chips.winfo_width() == width
            lines[width] = len({it.box[1] for it in chips.items})
            assert all(it.box[2] <= width for it in chips.items)            # nothing past the edge
            # (the pills keep a margin round them for the keyboard's focus ring)
            assert chips.winfo_reqheight() == max(it.box[3] for it in chips.items) + chips._margin
        assert lines[1200] == 2 and lines[300] > 2
        fleets = chips.items[1:]
        assert len({it.box[2] - it.box[0] for it in fleets}) == 1           # the fleets' chips are one width
        assert min(it.box[0] for it in fleets) > chips.items[0].box[0]     # under their operator, indented
    finally:
        top.destroy()


def test_days_formats_and_fleets_are_pills_drawn_as_one_control(app):
    """The day tick boxes and their All / Weekdays / Weekend / None buttons, the Excel / PDF / Word choices and
    the fleet tick boxes are pills drawn on one control each (widgets.Pills), on the same settings: a click ticks
    a day, chooses a format or runs a pick; greyed pills do nothing; Tab, the arrow keys and Space work them;
    each pill has its help; a fleet not in the print stays greyed; changing the fleets leaves no traces behind."""
    import tkinter as tk
    from tkinter import ttk
    from rstools.widgets import Pill, Pills
    stock, stats = app, app.stats_tab
    row = stock.day_pills
    assert isinstance(row, Pills) and len(row.days) == 7 and len(row.picks) == 4
    for tab in (stock, stats, app.tt_tab, app.live_tab):
        stack = list(tab.winfo_children()) if tab is not stock else [stock.out_frame]
        while stack:
            w = stack.pop()
            stack.extend(w.winfo_children())
            if isinstance(w, (ttk.Checkbutton, ttk.Radiobutton)):
                assert str(w.cget("text")) not in ("Mon", "Tue", "Excel", "PDF", "Word", "SX"), str(w)
            if isinstance(w, ttk.Button):
                assert str(w.cget("text")) not in ("Weekdays", "Weekend"), str(w)

    app.show_page(0)
    app.update()

    def click(pills, i):
        x0, y0, x1, y1 = pills.items[i].box
        pills.event_generate("<Motion>", x=(x0 + x1) // 2, y=(y0 + y1) // 2)
        pills.event_generate("<Button-1>", x=(x0 + x1) // 2, y=(y0 + y1) // 2)
        app.update()

    # greyed until the CWNs name the days: a click changes nothing
    assert all(p.instate(["disabled"]) for p in row.days + row.picks)
    i_mon = row.items.index(row.days[0])
    click(row, i_mon)
    assert stock.day_vars[0].get()
    # a read of the CWNs' days still due (500 ms after a box changed) or under way would grey the days again with no
    # CWNs chosen, if it came due during the update below: on a slow PC it did (the oldest-versions build job)
    if stock._days_after:
        stock.after_cancel(stock._days_after)
        stock._days_after = None
    stock._days_token += 1
    stock._show_days({0, 1, 2, 3, 4}, "The CWNs cover MTWThFO.")
    app.update()
    assert not row.days[0].instate(["disabled"]) and row.days[5].instate(["disabled"])
    click(row, i_mon)
    assert stock.day_vars[0].get() is False
    click(row, row.items.index(row.picks[0]))                        # All: every day the CWNs cover
    assert [v.get() for v in stock.day_vars] == [True] * 5 + [False] * 2
    click(row, row.items.index(row.picks[3]))                        # None
    assert not any(v.get() for v in stock.day_vars)
    days_w = {p.box[2] - p.box[0] for p in row.days}
    assert len(days_w) == 1                                          # the days are one width
    assert row.picks[0].box[1] > row.days[0].box[1] and row.picks[0].box[0] == row.days[0].box[0]
    title = next(w for w in stock.out_frame.winfo_children()
                 if isinstance(w, ttk.Label) and w.cget("text") == "Days to check:")
    assert title in stock._compare_only                              # its label, shown and hidden with it

    # Excel / PDF / Word: one is chosen
    stats_fmt = next(w for w in stats.out_frame.winfo_children() if isinstance(w, Pills))
    assert [p.label for p in stats_fmt.items] == ["Excel", "PDF", "Word"]
    app.show_page(1)
    app.update()
    click(stats_fmt, 1)
    assert stats.fmt_var.get() == "pdf" and stats.fmt_hint.cget("text")      # its command ran
    click(stats_fmt, 0)
    assert stats.fmt_var.get() == "xlsx" and not stats.fmt_hint.cget("text")

    # the keyboard: arrows move between the pills it can use, Space works the outlined one
    stats_fmt.cursor = 0
    stats_fmt._move(1)
    assert stats_fmt.cursor == 1 and stats_fmt.keyboard
    stats_fmt._space()
    assert stats.fmt_var.get() == "pdf"
    stats_fmt._move(5)
    assert stats_fmt.cursor == 2
    assert all(stats_fmt.bind(k) for k in ("<KeyPress-space>", "<Left>", "<Right>", "<<TraverseIn>>"))
    stats.fmt_var.set("xlsx")

    # fleets: a chip each; one not in the print stays greyed when the card is enabled again
    top = tk.Toplevel(app)
    try:
        on, off = tk.BooleanVar(top, True), tk.BooleanVar(top, False)
        chips = Pills(top, [Pill("377/1", on), Pill("387/9", off, keep_off=True)])
        chips.pack()
        top.update()
        traces = len(on.trace_info())
        assert traces == 1
        chips.set_enabled(False)
        assert all(it.disabled for it in chips.items)
        chips.set_enabled(True)
        assert not chips.items[0].disabled and chips.items[1].disabled
        chips.press(1)
        assert off.get() is False
        chips.press(0)
        assert on.get() is False
        chips.set_items([Pill("377/1", on)])
        assert len(on.trace_info()) == 1 and not off.trace_info()     # the old pills' traces went with them
    finally:
        top.destroy()
    assert not on.trace_info()

    # it follows the theme and the text size
    tall = row.winfo_reqheight()
    app.step_text_size(1)
    app.update()
    assert row.winfo_reqheight() > tall
    app.step_text_size(-1)
    app.apply_theme("dark")
    app.update()
    assert str(row.cget("background")) == app.palette["bg"]


def test_live_view_empty_panes_say_what_to_do(app):
    """C18: before a comparison the Live View says what to do instead of showing blank panes."""
    from rstools.live.specs import EMPTY_HINT
    live = app.live_tab
    app.update_idletasks()
    assert live.empty_text.cget("text") == EMPTY_HINT and live.empty.winfo_manager() == "place"
    assert live.head.cget("text") == ""                 # said once, in the middle of the empty table
    live.show_empty("")
    live.head.configure(text="Brighton (1A01): changed")
    assert not live.empty.winfo_manager()
    live._clear()
    assert live.empty.winfo_manager() == "place" and live.head.cget("text") == ""


def test_the_tools_list_down_the_left_shows_each_page(app):
    """The tools are chosen from a list down the left (the notebook's own tabs are hidden); the list follows the
    page shown however it was chosen, and the chosen tool has the accent bar beside it."""
    from tkinter import ttk
    assert [name for name, _o in ttk.Style(app).layout("Pages.TNotebook.Tab")] in ([], ["null"])   # no tab
    assert [item.cget("text") for item in app.rail_items] == ["Stock Tools", "Stats Pack", "Timing Tools",
                                                             "Live View"]
    app.rail_items[2].invoke()                          # a click
    app.update_idletasks()
    assert app.notebook.index("current") == 2
    assert str(app._rail_pill.place_info().get("in")) == str(app.rail_items[2])
    app.notebook.select(3)                              # any other way (Ctrl+Tab, the last session's tool)
    app.update()
    assert app._page_var.get() == 3 and str(app._rail_pill.place_info().get("in")) == str(app.rail_items[3])
    app.show_page(0)
    assert app.notebook.index("current") == 0 and app.rail_items[0].instate(["selected"])
    assert app._needed_size()[0] > app.rail.winfo_reqwidth() + app.outer.winfo_reqwidth()   # room for the list


def test_a_tool_not_built_yet_is_built_before_its_page_is_painted(app):
    """A change of tool builds the tool shown while painting is held (Tk queues the tab-changed event, which would
    build it only after the repaint: an empty page, then its controls drawn one by one). Saved settings and Live View
    brought back from its own window change the tool the same way."""
    app.after_cancel(app._rest_id)                      # the tools not built yet stay so
    app.update_idletasks()
    name, index = "timing", 2
    if name in app._made:                               # a first start builds every tool, to size the window
        for child in app._pages[name].body.winfo_children():
            child.destroy()
        del app._made[name]
    shown = []
    app.show_page = (lambda show: lambda i: (shown.append(i), show(i))[1])(app.show_page)
    app.show_page(index)
    assert name in app._made and app._pages[name].body.winfo_children()      # before any event is handled
    assert app.notebook.index("current") == index and app._page_var.get() == index
    app.show_page(3)
    app.live_window.pop_out()
    app.show_page(0)
    app.live_window.bring_back()
    assert shown[-1] == 3 and app.notebook.index("current") == 3


def test_the_popped_out_live_view_says_where_the_files_are_chosen(app):
    """In its own window the Live View's empty table points to the main window, where the file boxes stay."""
    from rstools.live.specs import EMPTY_HINT, EMPTY_HINT_OUT
    live, window = app.live_tab, app.live_window
    assert window.pop_out()
    try:
        assert live.empty_text.cget("text") == EMPTY_HINT_OUT
        live._clear()
        assert live.empty_text.cget("text") == EMPTY_HINT_OUT
    finally:
        window.bring_back()
    assert live.empty_text.cget("text") == EMPTY_HINT


def test_a_sideways_scrollbar_shows_only_when_needed(tk_root):
    """A sideways scrollbar under a table is hidden while every column fits and shown when one does not."""
    from tkinter import ttk
    from rstools.widgets import autohide
    bar = ttk.Scrollbar(tk_root, orient="horizontal")
    bar.grid(row=0, column=0)
    set_ = autohide(bar)
    set_("0.0", "1.0")
    assert not bar.winfo_manager()
    set_("0.0", "0.5")
    assert bar.winfo_manager() == "grid" and bar.get() == (0.0, 0.5)


def test_counts_in_messages_read_as_words(capsys, tmp_path):
    """Messages count in words ('1 train', '2 trains'), not '(s)'; the command line says which option is refused."""
    import TrainPlanningTools as cli
    import pytest
    with pytest.raises(SystemExit):
        cli.main(["stationbook", "--xml", str(tmp_path / "x.xml"), "--station", "Brighton; Lewes", "--name", "n"])
    err = capsys.readouterr().err
    assert "--name applies to one station only" in err
    with pytest.raises(SystemExit):
        cli.main(["stationbook", "--xml", str(tmp_path / "x.xml"), "--station", "Brighton; Lewes", "--name", "n",
                  "--platforms", "1"])
    assert "--name and --platforms apply to one station only" in capsys.readouterr().err


def test_live_view_hint_is_muted_and_a_train_heading_is_not(app):
    """The empty panes' hint is in the muted colour; a train's heading is the normal heading."""
    live = app.live_tab
    assert live.head.cget("style") == "HeadHint.TLabel"
    from tkinter import ttk
    style = ttk.Style(app)
    assert style.lookup("HeadHint.TLabel", "foreground") == app.palette["muted"]


def test_station_lists_have_an_edge_in_every_theme(app):
    """The station book's lists have the boxes' edge (not the page colour), kept when the theme changes."""
    app._set_mode("station")
    for mode in ("dark", "light"):
        app.apply_theme(mode)
        app.update_idletasks()
        assert app.book_list_box.cget("highlightbackground").lower() == app.palette["border"].lower()


def test_buttons_and_boxes_draw_in_few_calls_and_fit_their_images(app):
    """Drawing speed on Windows, where every image Tk draws (even an empty piece) costs about as much as a small
    picture: the room kept for the focus outline is not drawn at all, and a button's, box's or tab's image has no
    top strip (its top corners come with its middle, 9 drawing calls instead of 15). That needs every such control
    to be no taller than its image, at the largest text size too, or its middle would repeat its top corners."""
    from tkinter import ttk
    from rstools import theme
    style = ttk.Style(app)
    gaps = [e for e in style.element_names() if e.startswith(theme._GAP)]
    assert gaps
    blank = app._focus_blank
    assert (blank.width(), blank.height()) == (0, 0)
    app.step_text_size(1)
    app.step_text_size(1)
    for name in app._TAB_ORDER:
        app._make_tab(name)
    app.update()
    tall = app._control_images["btn"].height()
    assert app._control_images["field"].height() == tall
    seen = 0
    for i in range(len(app.rail_items)):
        app.show_page(i)
        app.update()
        stack = [app]
        while stack:
            w = stack.pop()
            stack.extend(w.winfo_children())
            if w.winfo_class() in ("TButton", "TEntry", "TCombobox") and w.winfo_ismapped():
                seen += 1
                assert w.winfo_height() <= tall, (str(w), w.winfo_height(), tall)
    assert seen > 40
    assert max(item.winfo_height() for item in app.rail_items) <= tall


def test_every_button_is_drawn_from_one_image_its_own_height(app):
    """Drawing speed: a button's image is cut at its sides only, and is one row taller than the button, so ttk
    draws it in 3 calls (left edge, middle, right edge) instead of 9: each call costs about 0.05 ms on Windows,
    even an empty one, and ttk adds an empty one to every strip that is exactly as tall as its place. That needs
    every button of a style to be the same height (one with an icon, one without), at every text size; a button
    taller than its image would repeat its edges, a shorter one would lose its bottom edge."""
    from tkinter import ttk
    from rstools import theme
    style = ttk.Style(app)
    for name in app._TAB_ORDER:
        app._make_tab(name)
    for step in (0, 1, 1):
        if step:
            app.step_text_size(step)
        app.update()
        images = app._control_images
        heights = {name: images[f"exact_{name}"].height() - 1 for name in theme._EXACT}
        assert heights == theme.button_heights(app, style)
        for name, (_kind, part) in theme._EXACT.items():
            element = next(n for n, _o in _flat(style.layout(name)) if n.endswith("." + part))
            assert f"h{heights[name]}." in element
        seen = set()
        for i in range(len(app.rail_items)):
            app.show_page(i)
            app.update()
            stack = [app]
            while stack:
                w = stack.pop()
                stack.extend(w.winfo_children())
                if w.winfo_class() == "TButton" and w.winfo_ismapped():
                    kind = theme.base_style(w) or "TButton"
                    assert w.winfo_height() == heights[kind], (str(w), str(w.cget("text")), w.winfo_height(), heights)
                    seen.add(kind)
        assert seen >= {"TButton", "Run.TButton"}


def test_every_box_is_drawn_from_one_image_its_own_height(app):
    """Drawing speed, as for the buttons: a text box's or drop-down box's image is cut at its sides only and is one
    row taller than the box (3 drawing calls, not 9). Every box of a style is the same height at every text size,
    going up and back down; boxes of one height share one set of images."""
    from tkinter import ttk
    from rstools import theme
    style = ttk.Style(app)
    for name in app._TAB_ORDER:
        app._make_tab(name)
    for step in (0, 1, 1, -1, -1):
        if step:
            app.step_text_size(step)
        app.update()
        heights = app._exact_box_heights
        assert heights == theme.box_heights(app, style)
        assert set(heights) == set(theme._EXACT_BOXES)
        assert app._control_images["exact_box0"].height() - 1 == min(heights.values())
        for name, (_kind, part) in theme._EXACT_BOXES.items():
            element = next(n for n, _o in _flat(style.layout(name)) if n.endswith("." + part))
            assert f"h{heights[name]}." in element
        seen = set()
        for i in range(len(app.rail_items)):
            app.show_page(i)
            app.update()
            stack = [app]
            while stack:
                w = stack.pop()
                stack.extend(w.winfo_children())
                if w.winfo_class() in ("TEntry", "TCombobox") and w.winfo_ismapped():
                    kind = theme.base_style(w) or w.winfo_class()
                    assert w.winfo_height() == heights[kind], (str(w), w.winfo_height(), heights)
                    seen.add(kind)
        assert seen >= {"TEntry", "TCombobox"}


def test_section_cards_are_drawn_in_three_bands(app):
    """Drawing speed: a section card is its top edge, its middle and its bottom edge, each an image cut at the
    sides only and taller than its place (the caps by one row, the middle more than most cards), so each band is
    3 drawing calls (9 a card, not about 20 with 8 empty). The middle is wider than any card on the pages, so it
    is not repeated across, and the caps are the card's corners at every text size."""
    from tkinter import ttk
    from rstools import theme
    style = ttk.Style(app)
    for name in app._TAB_ORDER:
        app._make_tab(name)
    app.geometry(f"{app.winfo_screenwidth()}x{app.winfo_screenheight()}+0+0")
    for step in (0, 1, 1):
        if step:
            app.step_text_size(step)
        app.update()
        layout = style.layout("TLabelframe")
        assert [(n.rsplit(".", 1)[-1], o.get("side")) for n, o in layout] == [
            ("top", "top"), ("bottom", "bottom"), ("border", None)]
        cb = theme._control_sizes(app.ui_scale, app.palette.get("name") == "contrast")["card_border"]
        images = app._control_images
        assert images["card_top"].height() == images["card_bottom"].height() == cb + 1
        assert images["card_body"].height() == theme._WIDE
        middle = images["card_body"].width() - 2 * cb
        seen = 0
        for i in range(len(app.rail_items)):
            app.show_page(i)
            app.update()
            stack = [app]
            while stack:
                w = stack.pop()
                stack.extend(w.winfo_children())
                if w.winfo_class() == "TLabelframe" and w.winfo_viewable():
                    seen += 1
                    assert w.winfo_width() - 2 * cb <= middle, (str(w), w.winfo_width(), middle)
                    assert w.winfo_height() > 2 * cb, str(w)
        assert seen >= 8


def test_the_tools_list_and_tick_boxes_draw_without_empty_calls(app):
    """Drawing speed: the tools list's items are drawn from an image their own height plus a spare row (3 calls,
    not 9, on every change of tool), and a tick box's, radio button's, progress bar's or slider grip's image is
    one row taller than the height its element asks for, so ttk draws it in one call, not two. The spare rows are
    never shown: every item, tick box and progress bar is the height asked for, at every text size."""
    from tkinter import ttk
    from rstools import theme
    style = ttk.Style(app)
    for name in app._TAB_ORDER:
        app._make_tab(name)
    for step in (0, 1, 1, -1, -1):
        if step:
            app.step_text_size(step)
        app.update()
        h = app._exact_rail_height
        assert h == theme.rail_height(app, style)
        assert app._control_images["exact_rail"].height() == h + 1
        assert {item.winfo_height() for item in app.rail_items} == {h}
        assert any(n.endswith(f"h{h}.Rail.border") for n, _o in _flat(style.layout("Rail.TRadiobutton")))
        size, _gap = app._indicator_size
        assert app._indicator_images["check"].height() == size + 1
        z = theme._control_sizes(app.ui_scale, app.palette.get("name") == "contrast")
        assert app._control_images["ptrough"].height() == z["pbar"] + 1
        assert app._control_images["grip"].height() == z["grip"] + 1
        seen = set()
        for i in range(len(app.rail_items)):
            app.show_page(i)
            app.update()
            stack = [app]
            while stack:
                w = stack.pop()
                stack.extend(w.winfo_children())
                if not w.winfo_ismapped():
                    continue
                if w.winfo_class() == "TProgressbar":
                    assert w.winfo_height() == z["pbar"], str(w)
                    seen.add("bar")
                elif w.winfo_class() in ("TCheckbutton", "TRadiobutton") and not theme.base_style(w):
                    assert w.winfo_reqheight() >= size, str(w)
                    seen.add(w.winfo_class())
        assert seen >= {"bar", "TCheckbutton", "TRadiobutton"}


def _flat(layout):
    for name, opts in layout:
        yield name, opts
        yield from _flat(opts.get("children", []))


def test_plain_frames_follow_the_theme_and_shown_buttons_skip_python(app, monkeypatch):
    """Drawing speed: frames that only hold controls are plain Tk frames (one fill on Windows, not a picture of the
    whole frame), in the window colour of each theme; and a button shown again (every change of tool shows a page
    of them) calls Python for its icon only when its text has changed."""
    from tkinter import ttk
    from rstools import icons, theme
    for name in app._TAB_ORDER:
        app._make_tab(name)
    plain = []
    stack = [app]
    while stack:
        w = stack.pop()
        stack.extend(w.winfo_children())
        if isinstance(w, theme.Frame):
            plain.append(w)
    assert len(plain) > 40
    for mode in ("dark", "light"):
        app.apply_theme(mode)
        assert {str(f.cget("background")) for f in plain} == {app.palette["bg"]}
    calls = []
    real = icons._decorate
    monkeypatch.setattr(icons, "_decorate", lambda e: (calls.append(str(e.widget)), real(e)))
    app.show_page(1)
    app.update()
    app.show_page(0)
    app.update()
    assert not calls                                    # every button shown already has its icon
    holder = theme.Frame(app)
    button = ttk.Button(holder, text="Stop")
    button.pack()
    holder.place(x=0, y=0)
    app.update()
    assert calls == [str(button)] and str(button.cget("image"))
    holder.place_forget()
    app.update()
    button.configure(text="Clear")                      # changed while hidden: its icon is picked again when shown
    holder.place(x=0, y=0)
    app.update()
    assert calls == [str(button)] * 2
    holder.destroy()
    assert not app.tk.call("info", "exists", f"::tpt_icon({button})")


def test_the_change_table_is_one_control_that_works_as_the_tick_boxes_did(app):
    """Stock Tools' 'Changes to include' is one drawn control (widgets.CheckGrid), not 30 tick boxes and their
    labels (each control costs about 0.35 ms every time the page is shown, on Windows). It sets the same
    settings: a click on a cell ticks it, on a change type its row, on a heading its column; the arrow keys and
    Space do the same; the 'Show previous value' cells of new and cancelled trains stay unticked; the column greys
    for 'highlighted only'; Back to built-in and loaded settings show at once; it follows the text size."""
    from rstools.widgets import CheckGrid
    from cwn_compare.stock_specs import CATEGORY_GROUPS
    grid = app.cat_grid
    assert isinstance(grid, CheckGrid)
    assert not [w for w in grid.master.winfo_children() if w.winfo_class() == "TCheckbutton"
                and not str(w.cget("text"))]                 # no unlabelled tick boxes left in the card
    app.show_page(0)
    app.update()
    keys = [k for g in CATEGORY_GROUPS for k in g]
    v = app.cat_vars
    xs, ys = grid._xs, grid._ys

    def click(r, c):
        x = (xs[c] + xs[c + 1]) // 2 if c else xs[0] + 5
        y = (ys[r] + grid._row_h // 2) if r >= 0 else grid._head_h // 2
        grid.event_generate("<Button-1>", x=x, y=y)
        app.update()

    days = keys.index("DAYS")
    grid.event_generate("<Motion>", x=xs[0] + 5, y=ys[days] + 3)        # a change type's help, under its row
    assert grid._tip.text == grid.rows[days][2] and grid._tip._after
    x, below, above = grid._tip_place()
    assert below == grid.winfo_rooty() + ys[days] + grid._row_h + 4 and above < below
    grid.event_generate("<Motion>", x=(xs[3] + xs[4]) // 2, y=3)          # a heading's
    assert grid._tip.text == grid.columns[3][2]
    grid.event_generate("<Leave>")
    assert not grid._tip._after and grid.hover is None
    click(days, 1)
    assert v["DAYS"]["cwn"].get() is False
    click(days, 0)                                           # the row: all ticked (one was not)
    assert all(v["DAYS"][w].get() for w in ("cwn", "show_old", "report"))
    click(days, 0)                                           # and all cleared
    assert not any(v["DAYS"][w].get() for w in ("cwn", "show_old", "report"))
    click(-1, 2)                                             # the column: all ticked, except where none can be
    assert all(v[k]["show_old"].get() for k in keys if (k, "show_old") not in grid.fixed_off)
    assert grid.fixed_off and not any(v[k]["show_old"].get() for k, _c in grid.fixed_off)
    click(-1, 2)
    assert not any(v[k]["show_old"].get() for k in keys)
    app._reset_cats()                                        # Back to built-in shows at once
    app.update()
    assert v["DAYS"]["cwn"].get() and v["DAYS"]["show_old"].get()
    app.out_type.set("highlight")                            # the column greys and cannot be changed
    app.update()
    assert "show_old" in grid.off_columns
    click(days, 2)
    assert v["DAYS"]["show_old"].get()
    app.out_type.set("full")
    app.update()
    assert "show_old" not in grid.off_columns
    # the keys, through the grid's own handlers: a key press needs the window in front, which the parallel run's
    # windows are not (a test marked focus would wait for the screen to itself)
    assert all(grid.bind(k) for k in ("<KeyPress-space>", "<Up>", "<Down>", "<Left>", "<Right>"))
    grid.cursor = (days, 1)
    grid._space()
    app.update()
    assert v["DAYS"]["cwn"].get() is False
    grid._move(1, 0)
    grid._move(0, 1)
    assert grid.cursor == (days + 1, 2) and grid.keyboard
    grid.cursor = (0, 1)
    grid._move(-1, 0)
    assert grid.cursor == (-1, 1)                            # the headings: Space ticks the column
    tall = grid.winfo_reqheight()
    app.step_text_size(1)
    app.update()
    assert grid.winfo_reqheight() > tall                     # it grows with the text
    app.apply_theme("dark")
    app.update()
    assert str(grid.cget("background")) == app.palette["bg"]


def test_live_views_key_is_one_control_the_size_of_the_labels_it_replaced(app):
    """Drawing speed: the Live View's key of colours (~ changed, + added...) is one drawn control, not a label for
    each swatch and each word in frames of their own, and it is laid out as those labels were, to the pixel: a Tk
    label two characters wide with a solid border, then its words in a small ttk label 3 pixels on, the next swatch
    10 pixels after, the gaps grown with the scaling. The gap each side of the list's sash grows with it too."""
    import tkinter as tk
    from tkinter import ttk
    from rstools import theme
    from rstools.widgets import ColourKey
    live = app.live_tab
    key = live.legend
    assert isinstance(key, ColourKey) and not key.winfo_children()
    for step, mode in ((0, "light"), (1, "contrast"), (1, "dark")):
        if step:
            app.step_text_size(step)
        app.apply_theme(mode)
        app.update()
        # the labels the key replaced, laid out as they were
        old = theme.Frame(app)
        ring = 1 if mode == "contrast" else 0
        for i, (_k, words) in enumerate(key.items):
            tk.Label(old, text="", width=2, borderwidth=1, relief="solid", highlightthickness=ring).grid(
                row=0, column=2 * i, padx=(theme.px(app, 10) if i else 0, theme.px(app, 3)))
            ttk.Label(old, text=words, style="Small.TLabel").grid(row=0, column=2 * i + 1)
        app.update_idletasks()
        assert (key.winfo_reqwidth(), key.winfo_reqheight()) == (old.winfo_reqwidth(), old.winfo_reqheight())
        old.destroy()
        assert str(key.cget("background")) == app.palette["bg"]
        assert key.find_withtag("all")                           # drawn
        gap = theme.px(app, 6)
        assert live.left.grid_columnconfigure(2)["minsize"] == live.right.grid_columnconfigure(0)["minsize"] == gap


def test_rows_under_a_card_start_where_its_boxes_do_at_every_text_size(app, monkeypatch):
    """The track map's Follow a train and Show rows start where the Attune XML box above them does, and the
    station book's Save to folder and Output name boxes where the book's own boxes do, at each text size and after
    a change of task (both are lined up in code, as their labels are in other frames)."""
    import rstools.trackmap.window as W
    monkeypatch.setattr(W.TrackMapWindow, "_warm_up", lambda self: None)
    app.mode.set("station")
    app._mode_changed()
    win = W.TrackMapWindow(app)
    try:
        top, fol, row = win.pack_slaves()[:3]
        book, card = app.book_frame, app.book_frame.master

        def x(frame, r, c):
            return frame.grid_slaves(row=r, column=c)[0].winfo_rootx()
        for step in (0, 1, 1, -1, -1, -1):
            if step:
                app.step_text_size(step)
            app.update()
            win.update()
            size = app.size_var.get()
            xml = x(top, 0, 1)
            assert win.follow_box.winfo_rootx() == xml, size
            assert row.pack_slaves()[1].winfo_rootx() == xml, size          # the first Show tick box
            assert x(card, 5, 1) == x(card, 6, 1) == x(book, 0, 1), size
        app.mode.set("compare")
        app._mode_changed()
        app.mode.set("station")
        app._mode_changed()
        app.update()
        assert x(card, 5, 1) == x(book, 0, 1)
    finally:
        win._close()


def test_pills_and_change_table_tips_focus_ring_and_keys(app):
    """Audit 3 (BUG-2, UX-1 to UX-4): a tip left from before the mouse went out is not shown again when it comes
    back over a plain cell or gap; the keyboard's focus ring is drawn outside the pill (on the pill's own edge it
    could not be seen in high contrast); greyed ticked and unticked pills differ; Up / Down go to the line above
    or below; moving with the keys brings up the pill's or the change type's tip."""
    import tkinter as tk
    from types import SimpleNamespace
    from rstools.widgets import Pill, Pills
    top = tk.Toplevel(app)
    try:
        v = [tk.BooleanVar(top, i % 2 == 0) for i in range(6)]
        pills = Pills(top, [Pill(f"P{i}", v[i], tip=f"tip {i}", line=i == 3, indent=0) for i in range(6)])
        pills.pack(padx=20, pady=20)
        top.update()
        # the mouse over a pill with a tip, out of the control, back over the gap: no tip text is left to show
        x0, y0, x1, y1 = pills.items[0].box
        pills._motion(SimpleNamespace(x=(x0 + x1) // 2, y=(y0 + y1) // 2))
        assert pills._tip.text == "tip 0"
        pills._left()
        assert pills._tip.text == ""
        pills._motion(SimpleNamespace(x=x1 + 1, y=(y0 + y1) // 2))
        assert pills._tip.text == ""
        # keys: Right moves along, Down to the nearest pill on the next line, each with its tip
        pills.focus_force()
        top.update()
        pills.cursor = 0
        pills._move(1)
        assert pills.cursor == 1 and pills._tip.text == "tip 1"
        pills._move_line(1)
        assert pills.items[pills.cursor].box[1] > y0 and pills._tip.text == f"tip {pills.cursor}"
        pills._move_line(-1)
        assert pills.items[pills.cursor].box[1] == y0
        pills._tip.hide()
        # the focus ring lies outside the pill, in every theme, and inside the control
        for mode in ("light", "contrast"):
            app.apply_theme(mode)
            app.update()
            pills.focus_force()
            pills.keyboard = True
            top.update()
            pills._draw()
            box = pills.items[pills.cursor].box
            rings = [i for i in pills.find_all() if pills.type(i) in ("rectangle", "polygon")]
            assert rings, mode
            rx0, ry0, rx1, ry1 = pills.bbox(rings[-1])
            assert (rx0 < box[0] or box[0] == 0) and ry0 < box[1] and rx1 > box[2] and ry1 > box[3], mode
            # (bbox reaches a pixel past what is drawn)
            assert rx0 >= -1 and ry0 >= -1 and rx1 <= pills.winfo_width() + 1 and ry1 <= pills.winfo_height() + 1
            # greyed: ticked and unticked pills are drawn differently
            w = box[2] - box[0]
            on_dis, off_dis = pills._image(w, "on_dis"), pills._image(w, "off_dis")
            mid = (w // 2, pills._h // 2)
            assert on_dis.get(*mid) != off_dis.get(*mid), mode
        app.apply_theme("light")
    finally:
        top.destroy()
    # the change table: the same leftover tip, and the change type's tip when reached with the keys
    grid = app.cat_grid
    app.show_page(0)
    app.update()
    grid._motion(SimpleNamespace(x=4, y=grid._ys[0] + 2))
    assert grid._tip.text
    grid._left()
    assert grid._tip.text == ""
    grid.cursor = (0, 1)
    grid._move(0, -1)
    assert grid.cursor == (0, 0) and grid._tip.text == grid.rows[0][2]
    grid._tip.hide()
