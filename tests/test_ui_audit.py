"""The UI audit of 3.42.96 (UI-1 to UI-11, B1 to B14, C1 to C18): what the window shows and says. Synthetic only."""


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
