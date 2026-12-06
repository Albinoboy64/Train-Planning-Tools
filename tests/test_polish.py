"""Batch 9 of the audit (finished in 3.42.36): small fixes and polish. Synthetic data only."""
import os
import sys
import time
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


# ------------------------------------------------------------------ LOW-21: one plan ranking
def test_one_plan_rank_and_one_version_per_train():
    from rstools.others import runs_on
    from rstools.stationbook import Call, Plan, Train
    from rstools.statspack.model import plan_rank
    assert plan_rank("STP") > plan_rank("dft") > plan_rank(" L ") > plan_rank("") == plan_rank("XYZ") == 0

    def tr(dep, plan="L"):
        return Train("1A01", {0}, plan, [Call("A", None, None, dep, None, "", True, True),
                                         Call("B", dep + 600, None, None, None, "", True, True)])
    plan = Plan("x", "", {}, {"1A01": [tr(3600), tr(3600), tr(7200), tr(3600, "XYZ")]}, [])
    got = runs_on(plan, 0)
    assert sorted(t.calls[0].dep for t in got) == [3600, 7200]        # the same train filed twice is kept once
    # the station book's choice: an unknown plan no longer beats an LTP one (it ranked 2 there, 0 elsewhere)
    from rstools.stationbook import Builder
    b = Builder.__new__(Builder)
    b.plan = Plan("x", "", {}, {"1A01": [tr(3600, "XYZ"), tr(3700, "LTP")]}, [])
    assert b.train("1A01", 0).plan == "LTP"


# ------------------------------------------------------------------ LOW-20, LOW-22, LOW-23: station book
def test_station_book_header_month_and_platform_range():
    from rstools.stationbook import (PAGE_HEADER_MAX, Plan, StationBookError, page_header, parse_platforms,
                                     timetable_name)
    assert page_header("GTR Dec26 Station Working Book - A & B") == "GTR Dec26 Station Working Book - A && B"
    assert page_header("x\x07y") == "xy"
    long = page_header("&" * 400)
    assert len(long) <= 255 and len(long) == 2 * PAGE_HEADER_MAX
    assert timetable_name(Plan("x", "2026-12-13", {}, {}, [])) == "Dec26"
    assert timetable_name(Plan("x", "2026-13-01", {}, {}, [])) == ""        # was an IndexError
    assert timetable_name(Plan("x", "2026-00-01", {}, {}, [])) == ""        # was 'Dec'
    assert parse_platforms("10-12, 4A") == {"10", "11", "12", "4A"}
    with pytest.raises(StationBookError, match="too wide"):
        parse_platforms("1-999999999")


def test_station_book_platform_range_is_refused_before_any_read(tmp_path):
    from test_cli import _run
    code, _out, err = _run(["stationbook", "--xml", str(tmp_path / "missing.xml"), "--station", "Brighton",
                            "--platforms", "1-99999"])
    assert code == 2 and "too wide" in err


# ------------------------------------------------------------------ LOW-24, LOW-25, LOW-28, LOW-36: updates
def test_an_old_downloaded_update_is_removed_at_start(tmp_path, monkeypatch):
    from rstools import updater
    exe = tmp_path / "TrainPlanningTools.exe"
    exe.write_bytes(b"MZ")
    new = tmp_path / "TrainPlanningTools-update"          # unpacked, never put in place (the app closed instead)
    (new / "TrainPlanningTools-app").mkdir(parents=True)
    (tmp_path / "TrainPlanningTools.exe.old").write_bytes(b"MZ replaced")
    monkeypatch.setattr(updater, "running_exe", lambda: str(exe))
    monkeypatch.setattr(updater, "remove_partial_downloads", lambda *a, **k: None)
    updater.remove_previous_version()
    assert new.exists()                                   # just unpacked (perhaps by another open copy): kept
    assert not (tmp_path / "TrainPlanningTools.exe.old").exists()
    old = time.time() - 7200
    os.utime(new, (old, old))
    updater.remove_previous_version()
    assert not new.exists() and exe.exists()


def test_the_update_script_waits_without_a_console():
    import inspect
    from rstools import updater
    src = inspect.getsource(updater._install_with_script)
    assert "PING.EXE')} -n 2 127.0.0.1" in src and "timeout /t" not in src
    # a hidden console (tasklist hangs with none): never DETACHED_PROCESS for the script
    assert '"CREATE_NO_WINDOW"' in src and "_FLAGS" not in src and "DETACHED" not in src.split("Popen")[-1]


def test_the_update_dialog_copes_with_a_missing_tab(monkeypatch):
    from rstools import update_dialog
    shown = []
    monkeypatch.setattr(update_dialog.messagebox, "showinfo", lambda *a, **k: shown.append(a))
    fake = types.SimpleNamespace(app=types.SimpleNamespace(running=True))       # no stats / timetable / live tab
    update_dialog.UpdateDialog._download(fake)
    assert shown and "run is in progress" in shown[0][1]


# ------------------------------------------------------------------ LOW-27, LOW-32, LOW-37: wording and names
def test_help_texts_match_the_controls():
    from rstools.help_text import TIPS
    assert "Settings > Corridors" in TIPS["Edit corridors..."] and "Excel" not in TIPS["Edit corridors..."]
    assert "layout of a chart you choose" in TIPS["Chart for:"]


def test_rule_set_replace_prompt_uses_the_stored_name():
    import inspect
    from rstools import rules, rules_dialog
    assert rules.stored_name("EAS/2028 v1") == rules._safe("EAS/2028 v1") == "EAS-2028 v1"
    assert rules.stored_name(rules.BUILT_IN_S4) != rules.BUILT_IN_S4
    assert "rules.stored_name(name)" in inspect.getsource(rules_dialog)


def test_every_domain_error_is_shown_as_written():
    from cwn_compare.other_trains import OtherTrainsError
    from cwn_compare.reorder import ReorderError
    from rstools.errors import user_errors
    from rstools.others import OthersError
    from rstools.timetable.cif import CifError
    from rstools.updater import UpdateError
    assert {ReorderError, OtherTrainsError, OthersError, UpdateError, CifError} <= set(user_errors())


# ------------------------------------------------------------------ LOW-35: silent failures logged
def test_stabling_learning_failures_go_to_the_error_log(monkeypatch):
    from rstools import errorlog
    from rstools.statspack import stabling
    written = []
    monkeypatch.setattr(errorlog, "write", lambda text: written.append(text) or "")
    monkeypatch.setattr(errorlog, "_NOTED", set())

    def boom(_rows):
        raise RuntimeError("list locked")
    monkeypatch.setattr(stabling, "add_rows", boom)
    assert stabling.learn([("ABC", "Abc", "SNGX")], lambda t: False, "x.xml") == []
    assert written and "list locked" in written[0]


# ------------------------------------------------------------------ LOW-59, LOW-60: the fleet table
def _fleet_home(tmp_path, monkeypatch):
    from rstools.statspack import fleet
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(fleet, "_CHECKED", [])
    monkeypatch.setattr(fleet, "_LOADED", {})
    path = tmp_path / "TrainPlanningTools" / "fleet.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    return fleet, path


def test_a_fleet_table_without_classes_falls_back_with_a_warning(tmp_path, monkeypatch):
    fleet, path = _fleet_home(tmp_path, monkeypatch)
    path.write_text("just some text\nnothing here\n", encoding="utf-8")
    table = fleet.FleetTable._read(str(path))
    assert table.get("377/4") is not None and "built-in fleet data was used" in table.warning


def test_upgrading_the_fleet_table_keeps_the_users_columns(tmp_path, monkeypatch):
    import csv
    fleet, path = _fleet_home(tmp_path, monkeypatch)
    path.write_text("Class Name,Vehicles per Unit,My notes\n377/4,4,keep me\n", encoding="utf-8")
    fleet.FleetTable.load()
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert "My notes" in rows[0] and next(r for r in rows if r["Class Name"] == "377/4")["My notes"] == "keep me"
    assert {r["Class Name"] for r in rows} >= {"377/4", "700/1"}


# ------------------------------------------------------------------ LOW-69, LOW-70: train lists and VPTs
@pytest.mark.parametrize("encoding,sep", [("utf-16", "\t"), ("utf-8-sig", ";"), ("cp1252", ",")])
def test_train_list_csvs_in_other_layouts(tmp_path, encoding, sep):
    from rstools.timetable.trainlist import read_train_list
    path = tmp_path / "list.csv"
    lines = [sep.join(["Headcode", "UID", "Days", "Origin", "Origin Dep", "Destination"])]
    lines += [sep.join([f"1A0{i}", f"C1000{i}", "SX", "Brighton", f"06:{10 * i:02d}", "Bedford"]) for i in range(3)]
    path.write_text("\r\n".join(lines) + "\r\n", encoding=encoding)
    tl = read_train_list(str(path))
    assert len(tl.rows) == 3 and tl.rows[1][0] == "1A01" and tl.rows[1][4] == "0610"


def test_a_damaged_vpt_number_is_a_plain_error(tmp_path):
    from test_timetable import vpt_1h05, write_vpt
    from rstools.timetable.prints import PrintError
    from rstools.timetable.vpt import read_plan, read_vpt
    path = tmp_path / "bad.vpt"
    write_vpt(str(path), [vpt_1h05()])
    lines = path.read_text(encoding="latin-1").splitlines()
    rec = lines[2].split(",")                   # the first leg: its start time damaged
    rec[11] = "12a4"
    lines[2] = ",".join(rec)
    path.write_text("\r\n".join(lines) + "\r\n", encoding="latin-1")
    for reader in (read_vpt, read_plan):
        with pytest.raises(PrintError, match="damaged time"):
            reader(str(path))


# ------------------------------------------------------------------ LOW-71: Section 4 nights
def test_section4_nights_are_read_tolerantly_and_from_the_windows():
    from rstools.timetable.section4 import NIGHTS, Window, _night, night_of
    assert _night("h WEEEND") == "WEEK END" and _night("WEEK END") == "WEEK END"
    assert _night("SUN / MON") == "SUN/MON" and _night("MIDWEEK") == "MID WEEK"
    mixed = _night("7 to d WEENSUMOMIWE")
    assert mixed not in NIGHTS                                  # several kinds run together: the windows decide
    day = 1440
    assert night_of(mixed, [Window(6 * day + 1355, 7 * day + 145, "2235 Sun to 0225 Mon")]) == "SUN/MON"
    assert night_of(mixed, [Window(5 * day + 1360, 6 * day + 555, "2240 Sat to 0915 Sun")]) == "WEEK END"
    assert night_of("of Chingford d in Pl", [Window(1 * day + 110, 1 * day + 240, "0150 Tue")]) == "MID WEEK"
    assert night_of("SUN/MON", [Window(1 * day, 1 * day + 60, "x")]) == "SUN/MON"     # the PDF's own wording wins


def test_the_built_in_section4_rules_have_only_known_nights():
    from rstools import rules
    from rstools.timetable.section4 import NIGHTS
    st = rules.load_set(rules.BUILT_IN_S4)
    assert st.possessions and {p.night for p in st.possessions} <= set(NIGHTS)


# ------------------------------------------------------------------ LOW-72: report properties
def test_timetable_report_has_none_of_the_templates_properties():
    from rstools.timetable.compare import compare_timetables
    from rstools.timetable.output import build_workbook
    from rstools.timetable.parse import Event, Timetable, TTrain
    ev = [Event("brighton", "Brighton", "dep", "0600", "0600"), Event("hove", "Hove", "arr", "0610", "0610")]
    t = TTrain("OUT SX", "1A01", "1A01", "SN", "SX", "", 0, ev, "Brighton", "Hove")
    tt = Timetable("x", "", {"OUT SX": [t]}, {"OUT SX": [("brighton", "dep"), ("hove", "arr")]}, [])
    p = build_workbook(compare_timetables(tt, tt)).properties
    assert not p.title and not p.subject and not p.description


# ------------------------------------------------------------------ LOW-75: CIF schedules left out
def test_cif_says_how_many_schedules_were_left_out(tmp_path):
    import others_fixture as F
    from rstools.stationbook import read_plan
    path = F.make_cif(str(tmp_path / "two.cif"), [
        F.schedule("Y20001", "2T80", "1111100", "SE", [("BROMLYS", "", "2300", ""), ("VICTRIC", "2350", "", "3")],
                   start="261213", end="270215"),
        F.schedule("Y20001", "2T80", "1111100", "SE", [("BROMLYS", "", "2305", ""), ("VICTRIC", "2355", "", "3")],
                   start="270216", end="270515"),                  # a change part way through: same days
    ], {"VICTRIC": "London Victoria", "BROMLYS": "Bromley South"})
    plan = read_plan(path)
    assert len(plan.trains["2T80"]) == 1
    assert len(plan.warnings) == 1 and "1 schedule was left out" in plan.warnings[0]
    assert read_plan(F.southeastern_cif(str(tmp_path / "se.cif"))).warnings[0].count("schedule") == 2


# ------------------------------------------------------------------ LOW-76, LOW-77, LOW-78: timetable readers
def test_a_workbook_with_a_notes_sheet_is_not_a_network_rail_timetable(tmp_path):
    import openpyxl
    from rstools.timetable.sniff import sniff_timetable
    wb = openpyxl.Workbook()
    wb.active.title = "Notes"
    wb.create_sheet("Data")
    wb.save(tmp_path / "notes.xlsx")
    assert sniff_timetable(str(tmp_path / "notes.xlsx")) == ""
    wb.create_sheet("OUT_SX")
    wb.save(tmp_path / "nr.xlsx")
    assert sniff_timetable(str(tmp_path / "nr.xlsx")) == "nr"


def test_timetable_engine_docstring_counts_its_modes():
    from rstools.timetable import engine
    assert len(engine.MODES) == 7 and "Seven comparisons" in engine.__doc__


def test_pdf_text_outside_the_bmp_is_joined(monkeypatch):
    import ctypes
    import pypdfium2.raw as R
    from rstools.timetable import pdfgrid
    text = "A\U0001F686B"                                # a character from outside the BMP (two UTF-16 halves)
    data = (text + "\0").encode("utf-16-le")

    def get_text(_obj, _tp, buf, n):
        if buf is not None:
            ctypes.memmove(buf, data, min(n, len(data)))
        return len(data)
    monkeypatch.setattr(R, "FPDFTextObj_GetText", get_text)
    one = types.SimpleNamespace(raw=None)
    got = pdfgrid._object_text(one, one)
    assert got == text and got.encode("utf-8")           # no lone surrogate: it can be written to a file


# ------------------------------------------------------------------ LOW-07: comparison output days
def test_comparison_output_days_fall_back_to_reading_the_workbook(monkeypatch):
    from cwn_compare import days, engine, meta
    monkeypatch.setattr(meta, "is_comparison_output", lambda p: True)
    monkeypatch.setattr(meta, "read_meta_file", lambda p: {})            # damaged: no 'baseline'
    monkeypatch.setattr(engine, "load_model", lambda p: "model")
    monkeypatch.setattr(days, "coverage", lambda model, p: ({0, 2}, model != "model"))
    assert days.read_days("out.xlsx") == ([0, 2], False)


# ================================================================== Batch 9b: the window and layout
# ------------------------------------------------------------------ LOW-73: dropped folders
def test_a_dropped_folder_gives_the_files_in_it(tmp_path):
    from rstools.dropping import DROPPED_FOLDER_MAX, expand_folders
    (tmp_path / "in").mkdir()
    for name in ("b.pdf", "a.xlsx", "~$a.xlsx", ".hidden"):
        (tmp_path / "in" / name).write_bytes(b"x")
    (tmp_path / "in" / "sub").mkdir()
    (tmp_path / "in" / "sub" / "deep.pdf").write_bytes(b"x")
    loose = tmp_path / "c.xml"
    loose.write_bytes(b"x")
    got = expand_folders([str(tmp_path / "in"), str(loose), str(tmp_path / "missing.pdf")])
    assert [os.path.basename(p) for p in got] == ["a.xlsx", "b.pdf", "c.xml"]       # one level, no temp files
    for i in range(DROPPED_FOLDER_MAX + 5):
        (tmp_path / "in" / f"x{i:03d}.pdf").write_bytes(b"x")
    assert len(expand_folders([str(tmp_path / "in")])) == DROPPED_FOLDER_MAX


# ------------------------------------------------------------------ LOW-74: Highlight PDFs remembered
def test_highlight_pdfs_is_remembered(app):
    tab = app.tt_tab
    tab.hl_var.set(True)
    tab._save_settings()
    tab.hl_var.set(False)
    tab._load_settings()
    assert tab.hl_var.get() is True


# ------------------------------------------------------------------ LOW-06: nothing slow on the window's thread
def test_batch_folders_are_paired_on_a_helper_thread(tmp_path):
    import queue
    from cwn_compare import gui
    from cwn_compare.options import Options
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    (a / "Plan v1.xlsx").write_bytes(b"x")
    (b / "Plan v2.xlsx").write_bytes(b"x")
    started = []
    fake = types.SimpleNamespace(q=queue.Queue(), configure=lambda **k: None,
                                 pump=types.SimpleNamespace(start=lambda fn: started.append(fn)))
    o = Options(original=str(a), updated=str(b))
    gui.App._run_batch(fake, o)
    assert len(started) == 1 and fake.q.empty()                # nothing listed on the window's thread
    started[0]()
    kind, got, found, error = fake.q.get_nowait()
    assert kind == "batch_pairs" and got is o and error == "" and len(found[0]) == 1


def test_files_dropped_and_gone_are_ordered_without_an_error(tmp_path):
    from cwn_compare import gui
    there = tmp_path / "there.xlsx"
    there.write_bytes(b"x")
    fake = types.SimpleNamespace(mode=types.SimpleNamespace(get=lambda: "compare"))
    assert gui.App._order_dropped(fake, [str(there), str(tmp_path / "gone.xlsx")])[0].endswith("gone.xlsx")


# ------------------------------------------------------------------ LOW-52, TEST-24, TEST-25, IMP-16: window sizes
def test_a_saved_pop_out_is_fitted_to_its_monitor():
    from rstools.live.popout import fit_geometry, parse_geometry
    monitors = [(0, 0, 1920, 1080)]
    desk = (0, 0, 1920, 1080)
    w, h, x, y = parse_geometry(fit_geometry("3840x2000+100+50", desk, (1920, 1080), monitors))
    assert (w, h) == (1920, 1080) and (x, y) == (0, 0)                 # saved on a 4K screen: all of it shows
    w, h, x, y = parse_geometry(fit_geometry("1200x800+1500+600", desk, (1920, 1080), monitors))
    assert (w, h) == (1200, 800) and x + w <= 1920 and y + h <= 1080   # moved back fully onto the screen
    default = fit_geometry("", desk, (1920, 1080), monitors)
    assert fit_geometry("1200x800+2500+50", desk, (1920, 1080), monitors) == default      # that monitor is gone
    assert fit_geometry("", desk, (1920, 1080), monitors, (1800, 1140)) == "1800x1000+60+26"  # a scaled default


@pytest.mark.parametrize("scale", [1.0, 1.5])
def test_the_track_map_window_fits_a_small_laptop(monkeypatch, scale):
    from rstools import theme
    from rstools.live.popout import parse_geometry
    from rstools.trackmap import window
    monkeypatch.setattr(theme, "screen_area", lambda w: (0, 0, 1366, 696))
    monkeypatch.setattr(theme, "px", lambda w, n: int(round(n * scale)))
    w, h, x, y = parse_geometry(window.initial_geometry(object()))
    assert w <= 1366 - 40 and h <= 696 - 80 and x >= 0 and y >= 0 and x + w <= 1366 and y + h <= 696
    assert parse_geometry(window.fit_size((800, 500), (0, 0, 1920, 1040)))[:2] == (800, 500)


# ------------------------------------------------------------------ IMP-25: notices
def test_notices_stack_instead_of_covering_each_other(tk_root, monkeypatch):
    from rstools import notify, theme
    monkeypatch.setattr(notify, "app_in_front", lambda root: False)
    monkeypatch.setattr(notify, "flash_taskbar", lambda root: None)
    monkeypatch.setattr(theme, "screen_area", lambda root: (0, 0, 1366, 728))
    notify.notify(tk_root, "One", "first")
    tk_root.update()
    notify.notify(tk_root, "Two", "second")
    tk_root.update()
    first, second = tk_root._notices
    assert second.winfo_y() + second.winfo_height() <= first.winfo_y()


def test_a_failing_queue_handler_is_said_once_a_minute(tk_root, monkeypatch):
    import queue
    from rstools import errorlog, widgets
    told = []
    monkeypatch.setattr(errorlog, "write", lambda text: "error.log")
    monkeypatch.setattr(widgets.QueuePump, "_tell_failure", lambda self, where, real=widgets.QueuePump._tell_failure:
                        (told.append(where), real(self, where)))
    shown = []
    from tkinter import messagebox
    monkeypatch.setattr(messagebox, "showwarning", lambda *a, **k: shown.append(a[1]))
    pump = widgets.QueuePump(tk_root)
    q: queue.Queue = queue.Queue()

    def handle():
        q.get_nowait()
        raise RuntimeError("boom")
    pump.add(q, handle)
    for _ in range(2):
        q.put(1)
        pump._tick()
        tk_root.update()
    assert told == ["error.log", "error.log"] and len(shown) == 1 and "error.log" in shown[0]


# ------------------------------------------------------------------ IMP-15: keyboard
def test_tooltips_show_for_the_keyboard_not_after_a_click(tk_root, monkeypatch):
    from tkinter import ttk
    from rstools.widgets import Tooltip
    b = ttk.Button(tk_root, text="x")
    b.pack()
    tip = Tooltip(b, "help")
    planned = []
    monkeypatch.setattr(tip, "_schedule", lambda _e=None, by_key=False: planned.append(1))
    from rstools import widgets
    widgets._tab_pressed(False)
    tip._focused(types.SimpleNamespace(widget=b))
    assert planned == [1]                                      # reached with Tab
    tip._pressed()
    tip._focused(types.SimpleNamespace(widget=b))
    assert planned == [1]                                      # focus from a click: no tip


def test_focus_coming_back_without_tab_shows_no_tip(tk_root, monkeypatch):
    """UI-1: focus that returns to a box when a drop-down list, a dialog or the minimised window closes is not the
    keyboard reaching it, so no tip (one stayed over the next field until focus moved on); typing hides a tip."""
    from tkinter import ttk
    from rstools import widgets
    b = ttk.Entry(tk_root)
    b.pack()
    tip = widgets.Tooltip(b, "help")
    planned = []
    monkeypatch.setattr(tip, "_schedule", lambda _e=None, by_key=False: planned.append(1))
    monkeypatch.setattr(widgets, "_TAB_AT", [time.monotonic() - 5])
    tip._focused(types.SimpleNamespace(widget=b))
    assert planned == []
    hidden = []
    monkeypatch.setattr(tip, "hide", lambda _e=None: hidden.append(1))
    tip._key(types.SimpleNamespace(keysym="a"))
    tip._key(types.SimpleNamespace(keysym="Tab"))
    assert hidden == [1]


def test_the_locations_dialog_is_modal(tk_root):
    from rstools.berthing.locations_dialog import LocationsDialog
    tk_root.deiconify()
    dlg = LocationsDialog(tk_root, "SNGX", [])
    try:
        for _ in range(20):
            tk_root.update()
            if dlg.grab_current() is not None:
                break
        assert str(dlg.grab_current()) == str(dlg)
    finally:
        dlg.destroy()


def test_a_caption_is_reached_with_tab_and_opens_with_enter(tk_root, monkeypatch):
    """IMP-15: a caption ('Tips') can be reached with Tab, shows its full text on Enter or Space as on a click, and
    is passed over while it has nothing to show."""
    from tkinter import ttk
    from rstools import theme
    from rstools.widgets import Tooltip
    shown = []
    monkeypatch.setattr(Tooltip, "show", lambda self, _e=None: shown.append(self.text))
    monkeypatch.setattr(Tooltip, "_focused", lambda self, _e=None: None)     # only the keys show it here
    tk_root.deiconify()
    before = ttk.Button(tk_root, text="a")                 # Tab goes in the order the controls were made
    before.pack()
    cap = ttk.Label(tk_root, text="The full note.")
    theme.tip(cap, caption="Tips")
    cap.pack()
    after = ttk.Button(tk_root, text="b")
    after.pack()
    tk_root.update()
    assert str(before.tk_focusNext()) == str(cap)
    cap.focus_force()
    tk_root.update()
    for key in ("<Return>", "<space>"):
        cap.event_generate(key)
    tk_root.update()
    assert shown == ["The full note.", "The full note."]
    cap.configure(text="")
    tk_root.update()
    assert str(before.tk_focusNext()) == str(after)       # an empty caption is hidden and skipped


def test_a_caption_opened_with_a_key_or_click_stays_open(tk_root):
    """Audit 3: the tips' shared bind tag runs after the caption's own bindings, and its key and click handlers hide
    the tip. Enter, Space or a click on a caption must leave its full text on screen (the test above only counts
    the calls to show)."""
    from tkinter import ttk
    from rstools import theme, widgets
    tk_root.deiconify()
    cap = ttk.Label(tk_root, text="The full note.")
    theme.tip(cap, caption="Tips")
    cap.pack()
    tk_root.update()
    cap.focus_force()
    tk_root.update()
    try:
        for key in ("<Return>", "<space>", "<ButtonPress-1>"):
            widgets.close_popups()
            cap.event_generate(key) if key != "<ButtonPress-1>" else cap.event_generate(key, x=2, y=2)
            tk_root.update()
            assert any(t.widget is cap and t.tip is not None for t in widgets._SHOWN_TIPS), key
    finally:
        widgets.close_popups()
        cap.destroy()


def test_live_detail_rows_carry_a_mark_as_well_as_a_colour():
    """IMP-15: each detail row says what kind of difference it is with a mark (~ + - ?), kept as the last value
    so the row's own first cell is still values[0]."""
    from rstools.live.model import ADDED, CHANGED, ISSUE, REMOVED, SAME, STATE_MARK, marked
    assert marked(["Time", "0500", "0510"], 3, CHANGED) == ["Time", "0500", "0510", "~"]
    assert marked(["Dest"], 3, ADDED) == ["Dest", "", "", "+"]
    assert marked(["a", "b", "c", "d"], 3, REMOVED) == ["a", "b", "c", "-"]
    assert marked(["x"], 1, SAME) == ["x", ""] and marked(["x"], 1, "muted") == ["x", ""]
    assert len(set(STATE_MARK.values())) == 4 and STATE_MARK[ISSUE] == "?"


def test_the_track_map_says_too_long_in_words_and_esc_closes_it():
    """IMP-15: a train longer than its platform says '(too long)' in its label (not only a red edge); Esc cancels a
    track being picked, otherwise closes the map."""
    from types import SimpleNamespace as NS
    from rstools.trackmap.occupancy import Stand
    from rstools.trackmap.scene import TrainDraw, train_text
    from rstools.trackmap.window import TrackMapWindow
    s = [Stand("BI1", "377/4", "TV", "1", 0, 3600, "2A01", "2A02", ("A",), 0)]
    long_one = TrainDraw(("TV", "1"), s, (0, 0), (1, 0), 260.0, 12, over=True)
    assert train_text(long_one, {"headcodes": True, "diagrams": True, "types": True}) == \
        ["2A01 > 2A02", "377/4 BI1 (too long)"]
    assert train_text(long_one, {"headcodes": False, "diagrams": False, "types": False}) == ["(too long)"]
    assert train_text(TrainDraw(("TV", "1"), s, (0, 0), (1, 0), 80.0, 4), {"headcodes": True}) == \
        ["2A01 > 2A02", "377/4 BI1"]
    done = []
    win = NS(_picking=("BTN", "1", "P1"), _cancel_pick=lambda: done.append("pick"), _close=lambda: done.append("close"))
    assert TrackMapWindow._escape(win) == "break" and done == ["pick"]
    win._picking = None
    TrackMapWindow._escape(win)
    assert done == ["pick", "close"]


def test_gaps_and_paddings_grow_with_display_scaling(tk_root):
    """IMP-16: gaps (grid / pack padx and pady) and a frame's padding, written for 100%, grow with the scale and go
    back again, never compounding; a label frame's padding (set by the compact layout) is left alone."""
    from tkinter import ttk
    from rstools.theme import scale_spacing
    outer = ttk.Frame(tk_root, padding=(12, 8, 12, 10))
    outer.pack(padx=4)
    left = ttk.Label(outer, text="x")
    left.grid(row=0, column=0, padx=(0, 8), pady=6)
    hidden = ttk.Label(outer, text="y")
    lf = ttk.Labelframe(outer, text="z", padding=(6, 3, 6, 4))
    lf.grid(row=1, column=0)

    def ints(value):
        return [int(str(v)) for v in (value if isinstance(value, (tuple, list)) else str(value).split())]

    def pads(w):
        return ints(w.grid_info()["padx"]), ints(w.grid_info()["pady"])[0]
    for _ in range(2):
        for scale in (1.5, 2.0, 1.0):
            for w in (outer, left, hidden, lf):
                scale_spacing(w, scale)
            if scale == 1.5:
                assert pads(left) == ([0, 12], 9) and ints(outer.pack_info()["padx"])[0] == 6
                assert [int(str(v)) for v in outer.cget("padding")] == [18, 12, 18, 15]
            if scale == 2.0:
                assert pads(left) == ([0, 16], 12)
            if scale == 1.0:
                assert pads(left) == ([0, 8], 6) and [int(str(v)) for v in outer.cget("padding")] == [12, 8, 12, 10]
            assert [int(str(v)) for v in lf.cget("padding")] == [6, 3, 6, 4]
    assert "_base_gaps" not in hidden.__dict__                # not placed yet: nothing kept until it is
    hidden.grid(row=2, column=0, padx=10)
    scale_spacing(hidden, 2.0)
    assert ints(hidden.grid_info()["padx"])[0] == 20


# ------------------------------------------------------------------ the owner's wash-gap option
def test_wash_gap_can_carry_over_the_week():
    from rstools.statspack.units import DayDiagram, UnitWeek

    def dd(day, washes=0):
        return DayDiagram(day, f"BI{day}", "377/4", "BTN", 300, "BTN", 1400, washes, 0, 0)
    thursday = [dd(d, 1 if d == 3 else 0) for d in range(7)]
    assert UnitWeek(thursday).wash_gap == 3                             # Mon-Wed, or Fri-Sun
    assert UnitWeek(thursday, carry=True).wash_gap == 6                 # Fri to the next Wed
    assert UnitWeek([dd(d) for d in range(7)], carry=True).wash_gap == 7    # never washed
    assert UnitWeek([dd(0, 1), dd(4)], carry=True).wash_gap == 6         # stabled days count, round the week
    assert UnitWeek([dd(2, 1)], carry=True).wash_gap == 6                # one diagram a week


def test_wash_carry_needs_whole_week_unit_reports():
    from test_cli import _run
    code, _out, err = _run(["statspack", "--xml", "x.xml", "--trent", "t.docx", "--wash-carry"])
    assert code == 2 and "--wash-carry" in err
    code, _out, err = _run(["statspack", "--trent", "t.docx", "--unit-reports", "washes", "--unit-period", "days",
                            "--wash-carry"])
    assert code == 2 and "whole week" in err


def test_shift_tab_moves_back_through_the_window(app):
    """Audit 3: a <Shift-KeyPress-Tab> binding on the 'all' tag (timing Tab presses for the help tips, since
    3.42.97) outranked Tk's own <<PrevWindow>>, so Shift+Tab moved nowhere anywhere in the app. With the app's
    bindings in place (its window is open), Tab and Shift+Tab both move focus, through a row of pills too."""
    import tkinter as tk
    from tkinter import ttk
    from rstools.widgets import Pill, Pills
    top = tk.Toplevel(app)
    try:
        first = ttk.Button(top, text="first")
        pills = Pills(top, [Pill("A", tk.BooleanVar(top, True)), Pill("B", tk.BooleanVar(top, False))])
        last = ttk.Button(top, text="last")
        for w in (first, pills, last):
            w.pack()
        top.update()
        last.focus_force()
        top.update()
        last.event_generate("<Shift-Tab>")
        top.update()
        assert app.focus_get() is pills
        pills.event_generate("<Shift-Tab>")
        top.update()
        assert app.focus_get() is first
        first.event_generate("<Tab>")
        top.update()
        assert app.focus_get() is pills
    finally:
        top.destroy()
