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
