"""The Qt window's Stats Pack tab (tpt_qt 0.8): what each task shows, drops, the fleet list, saved settings, and
output parity: each task run through the Qt tab gives the same files, cell for cell, as engine.run_task given the same
choices directly (the tab's rules are rstools.statspack.choices).
Synthetic data only (tests/test_statspack.py's plan); skipped where PySide6 is not installed."""
import os
import sys

import pytest

pytest.importorskip("PySide6")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QMessageBox

from rstools.statspack import choices
from tpt_qt.statspack.tab import _version


@pytest.fixture
def said(monkeypatch):
    out = []

    def say(*a, **k):
        out.append(a[2] if len(a) > 2 else "")
        return QMessageBox.StandardButton.Ok
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(say))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    return out


@pytest.fixture
def tab(main_window, said):
    w = main_window(recent=True, notify=True, outputs=True, size=(1300, 900))
    w.show_tool("stats")
    t = w.page("stats")
    t.said = said
    return t


def _result(tab) -> str:
    """What the result bar says (checks, drops and failures are said there, not in a message box)."""
    bar = tab.action_bar.result
    return bar.accessibleDescription() if bar.isVisibleTo(tab) else ""


def _plans(d):
    import test_statspack as ts
    os.makedirs(d, exist_ok=True)
    ts.write_xml(os.path.join(d, "a.xml"))
    ts.write_docx(os.path.join(d, "a.docx"), ts.plan_lines())
    ts.write_xml(os.path.join(d, "b.xml"))
    ts.write_docx(os.path.join(d, "b.docx"), ts.plan_lines(extra_miles=12.0))
    return {k: os.path.join(d, f) for k, f in (("xml_a", "a.xml"), ("trent_a", "a.docx"), ("xml_b", "b.xml"),
                                                ("trent_b", "b.docx"))}


def _show(tab, qtbot, mode, files, **more):
    st = choices.normalise(dict({"mode": mode, "files": dict({k: "" for k in choices.BOXES}, **files),
                                 "days": list(range(7))}, **more), tab._state())
    tab._apply(st)
    tab._mode_changed()
    if mode not in ("packs", "summary", "summaries"):       # (the summaries read no TRENT print)
        qtbot.waitUntil(lambda: not tab._reading and tab.print_days is not None and bool(tab._prints),
                        timeout=30000)


def test_every_task_shows_its_own_boxes_cards_and_run_button(tab):
    for mode in choices.MODES:
        tab.set_mode(mode) if tab.mode() != mode else tab._mode_changed()
        look = choices.layout(mode)
        assert tab.run_bar.run.text() == look.run_text, mode
        shown = {k for k, b in tab.boxes.items() if b.isVisibleTo(tab)}
        assert shown == {k for k, _l in look.boxes}, mode
        assert tab.sel_card.isVisibleTo(tab) == look.selection and tab.opt_card.isVisibleTo(tab) == look.options
        assert tab.cmp_box.isVisibleTo(tab) == look.compare and tab.in_card.title() == look.titles["input"]


def test_dropped_files_go_to_the_task_and_boxes_they_suit(tab, tmp_path):
    f = _plans(str(tmp_path))
    tab.set_mode("create")
    tab.take_files([f["xml_a"], f["xml_b"]], None)
    assert tab.mode() == "plans" and tab.boxes["xml_a"].text() == f["xml_a"] and tab.boxes["xml_b"].text() == f["xml_b"]
    tab.take_files([str(tmp_path / "notes.txt")], None)
    assert _result(tab) == choices.DROP_WARNING                   # (no such file: nothing usable)
    (tmp_path / "notes.txt").write_text("x")
    tab.take_files([str(tmp_path / "notes.txt")], None)
    assert _result(tab) == choices.DROP_WARNING and tab.action_bar.result.state == "warn"


def test_the_fleets_in_the_print_are_listed_and_days_noted(tab, qtbot, tmp_path):
    f = _plans(str(tmp_path))
    _show(tab, qtbot, "create", {"xml_a": f["xml_a"], "trent_a": f["trent_a"]})
    assert tab.fleet_boxes and set(tab.op_ticks) <= set(choices.OPERATORS)
    present = [n for n, b in tab.fleet_boxes.items() if b.isEnabled()]
    assert present and tab.fleets() == {n for n in present if tab.fleet_boxes[n].isChecked()}
    for box in tab.fleet_boxes.values():                # every fleet unticked, the operators left ticked
        box.setChecked(False)
    assert tab.fleets() == set()
    tab.run()
    assert _result(tab) == "Tick at least one fleet." and not tab.running
    tab._set_fleets(False)                              # None: the operators too
    tab.run()
    assert _result(tab) == "Tick at least one operator."
    tab._set_fleets(True)
    assert tab.out_name.placeholderText() != choices.NAME_EXAMPLES["create"]       # named from the print


def test_the_sample_files_tick_only_their_own_days_and_the_planners_come_back(tab, qtbot, tmp_path, monkeypatch):
    """5.0.36 (UXT-6): a sample run had every day ticked, so it ended amber with five lines of missing days (ten for
    two plans). The planner's own days are the ones saved, and are ticked again with their own files."""
    monkeypatch.setattr("rstools.branding.settings_dir", lambda: str(tmp_path / "data"))
    out = tmp_path / "out"
    out.mkdir()
    f = _plans(str(tmp_path / "in"))
    _show(tab, qtbot, "create", {"xml_a": f["xml_a"], "trent_a": f["trent_a"]}, days=[0, 1, 2, 3], output_dir=str(out))
    assert tab.timetable_line.try_samples() and tab.timetable_line.try_samples()        # (twice: the same)
    assert tab.days.chosen() == ["0", "1"]
    tab.save_settings()
    assert tab._load_settings()["days"] == [0, 1, 2, 3]
    qtbot.waitUntil(lambda: not tab._trent_pending() and not tab._reading, timeout=30000)
    assert not tab.day_note.text()
    tab.run()
    qtbot.waitUntil(lambda: not tab.running and bool(tab.outputs), timeout=120000)
    assert tab.action_bar.result.state == "ok", _result(tab)
    tab.fill_boxes({"xml_a": f["xml_a"]})
    assert tab.days.chosen() == ["0", "1"]                             # (the other boxes still have samples)
    tab.fill_boxes(f)
    assert tab.days.chosen() == ["0", "1", "2", "3"]
    assert tab.timetable_line.try_samples()                            # days changed since are the planner's
    tab.days.set_chosen(["1"])
    tab.fill_boxes(f)
    assert tab.days.chosen() == ["1"]


def test_two_plans_missing_days_take_a_line_each(tab, qtbot, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    _show(tab, qtbot, "plans", _plans(str(tmp_path / "in")), output_dir=str(out))
    tab.run()
    qtbot.waitUntil(lambda: not tab.running and bool(tab.outputs), timeout=120000)
    assert tab.action_bar.result.state == "warn"
    said = [line for line in _result(tab).splitlines() if "XML: " in line]
    assert said == [f"{plan} plan: not in the TRENT print or the XML: Wed to Sun." for plan in ("Original", "Updated")]


def test_saved_settings_round_trip_and_clear(tab, qtbot, tmp_path):
    f = _plans(str(tmp_path))
    _show(tab, qtbot, "seats", {"xml_a": f["xml_a"], "trent_a": f["trent_a"]}, output_name="Mine",
          seats={"kind": "Station to station", "journey": ["Brighton", "London Victoria"], "window": True})
    state = tab.get_state()
    assert state["seats"]["kind"] == "Station to station" and state["output_name"] == "Mine"
    assert choices.files_in_state(state) == [f["xml_a"], f["trent_a"]]
    tab.set_mode("create")
    tab.set_state(state)
    assert tab.mode() == "seats" and tab.journey[0].currentText() == "Brighton" and tab.seat_window.isChecked()
    tab.clear_inputs()
    assert tab.boxes["xml_a"].text() == "" and tab.out_name.text() == "" and tab.mode() == "seats"
    assert os.path.isfile(choices.settings_path())                   # statspack.json, the app's own


def _outputs(d):
    import test_outputs
    return {n: test_outputs._values(os.path.join(d, n)) for n in sorted(os.listdir(d)) if n.endswith(".xlsx")}


def _stabling(put_back=None):
    """The user's stabling list as it is (None: not made yet), or put back as it was."""
    from rstools.statspack.stabling import user_stabling_path
    path = user_stabling_path()
    if put_back is None:
        try:
            with open(path, "rb") as fh:
                return fh.read()
        except OSError:
            return b""
    if put_back:
        with open(path, "wb") as fh:
            fh.write(put_back)
    elif os.path.exists(path):
        os.remove(path)
    return None


def _first_difference(a: dict, b: dict) -> str:
    for name in sorted(set(a) | set(b)):
        if a.get(name) == b.get(name):
            continue
        sa, sb = a.get(name) or {}, b.get(name) or {}
        for sheet in sorted(set(sa) | set(sb)):
            ra, rb = sa.get(sheet), sb.get(sheet)
            if ra != rb:
                if isinstance(ra, list) and isinstance(rb, list):
                    for i, (x, y) in enumerate(zip(ra, rb)):
                        if x != y:
                            return f"{name} / {sheet} row {i}: {x} | {y}"
                    return f"{name} / {sheet}: {len(ra)} rows | {len(rb)} rows"
                return f"{name} / {sheet}: {str(ra)[:200]} | {str(rb)[:200]}"
    return "no difference found"


def test_every_task_gives_the_same_files_as_the_engine(tab, qtbot, tmp_path):
    """Owner's parity rule: the Qt tab's files are the same, cell for cell (stamps aside), as engine.run_task given
    the same choices, for every task."""
    from rstools.statspack.engine import run_task
    f = _plans(str(tmp_path / "in"))
    one = {"xml_a": f["xml_a"], "trent_a": f["trent_a"]}
    tasks = [("create", one, {}), ("mileage", one, {"mileage": {"kind": "month", "month": "January 2027"}}),
             ("plans", f, {}), ("units", one, {}), ("units_compare", f, {}), ("seats", one, {}),
             ("seats_compare", f, {}),
             ("summary", {"xml_a": f["xml_a"]}, {}), ("summaries", {"xml_a": f["xml_a"], "xml_b": f["xml_b"]}, {})]
    packs = []
    for i, (mode, files, more) in enumerate(tasks):
        qt_out, direct_out = str(tmp_path / f"qt{i}"), str(tmp_path / f"direct{i}")
        os.makedirs(qt_out)
        os.makedirs(direct_out)
        _show(tab, qtbot, mode, files, output_dir=qt_out, **more)
        listed = _stabling()                        # a unit report adds new stabling places to the user's list and
        tab.run()                                   # says so: both runs start from the same list
        qtbot.waitUntil(lambda: not tab.running, timeout=120000)
        assert tab.outputs, (mode, tab.said, tab.log.toPlainText())
        _stabling(listed)
        state = dict(tab._state(), output_dir=direct_out)
        files_, opts, extra = choices.run_args(state, tab.fleets())
        run_task(mode, files_, opts, extra, _version())
        got, want = _outputs(qt_out), _outputs(direct_out)
        assert got and got == want, (mode, _first_difference(got, want))
        if mode == "create":
            packs.append(os.path.join(qt_out, sorted(got)[0]))
    # two stats packs compared: the pack made above against itself made again from the updated plan
    qt_out, direct_out = str(tmp_path / "qtpacks"), str(tmp_path / "directpacks")
    os.makedirs(qt_out)
    os.makedirs(direct_out)
    second = str(tmp_path / "second")
    os.makedirs(second)
    _show(tab, qtbot, "create", {"xml_a": f["xml_b"], "trent_a": f["trent_b"]}, output_dir=second)
    tab.run()
    qtbot.waitUntil(lambda: not tab.running, timeout=120000)
    packs.append(tab.outputs[0])
    _show(tab, qtbot, "packs", {"pack_a": packs[0], "pack_b": packs[1]}, output_dir=qt_out)
    tab.run()
    qtbot.waitUntil(lambda: not tab.running, timeout=120000)
    assert tab.outputs, tab.log.toPlainText()
    files_, opts, extra = choices.run_args(dict(tab._state(), output_dir=direct_out), tab.fleets())
    run_task("packs", files_, opts, extra, _version())
    assert _outputs(qt_out) == _outputs(direct_out) and _outputs(qt_out)


def test_a_run_can_be_stopped(tab, qtbot, tmp_path):
    f = _plans(str(tmp_path / "in"))
    out = str(tmp_path / "out")
    os.makedirs(out)
    _show(tab, qtbot, "create", {"xml_a": f["xml_a"], "trent_a": f["trent_a"]}, output_dir=out)
    tab.run()
    tab.stop_run()
    qtbot.waitUntil(lambda: not tab.running, timeout=60000)
    from rstools import run_texts
    assert tab.status.text() == run_texts.STOPPED or tab.outputs             # (it may finish first)


def test_the_saved_capacity_kind_comes_back(tab):
    """A corridor direction shown from the settings must not tick Corridor over the kind saved."""
    for kind in ("Service group", "Station to station", "Corridor"):
        tab.set_state(choices.normalise({"mode": "seats", "seats": {"kind": kind, "corridor_dir": "forward"}},
                                        tab._state()))
        assert tab.seat_kinds[kind].isChecked() and tab._state()["seats"]["kind"] == kind, kind
    tab._apply(choices.defaults())                    # a fresh window: the default kind
    assert tab._state()["seats"]["kind"] == "Service group"


def test_the_fleet_note_follows_a_print_read_again(tab, qtbot, tmp_path):
    f = _plans(str(tmp_path))
    _show(tab, qtbot, "create", {"xml_a": f["xml_a"], "trent_a": f["trent_a"]})
    tab._read_inputs()                                 # the same print again (a task change, Load...)
    qtbot.waitUntil(lambda: not tab._reading, timeout=30000)
    assert "Reading" not in tab.fleet_note.text()


def test_run_waits_for_the_print_to_be_read(tab, qtbot, tmp_path, monkeypatch):
    """Load and run (or F5) straight after the files are shown runs with the fleets ticked, not every fleet."""
    f = _plans(str(tmp_path / "in"))
    out = str(tmp_path / "out")
    os.makedirs(out)
    seen = []
    real = choices.run_args
    monkeypatch.setattr(choices, "run_args", lambda state, fleets: seen.append(fleets) or real(state, fleets))
    tab.set_state({"mode": "create", "files": {"xml_a": f["xml_a"], "trent_a": f["trent_a"]}, "output_dir": out})
    tab.run()                                          # the print is still being read
    assert not tab.running and tab._run_when_read
    qtbot.waitUntil(lambda: bool(seen) and not tab.running, timeout=60000)
    assert seen[0] is not None and tab.outputs, tab.log.toPlainText()


def test_clearing_remembered_inputs_empties_the_page(tab, qtbot, tmp_path):
    f = _plans(str(tmp_path))
    _show(tab, qtbot, "create", {"xml_a": f["xml_a"], "trent_a": f["trent_a"]})
    assert tab._prints and tab.out_name.placeholderText() != choices.NAME_EXAMPLES["create"]
    tab.clear_inputs()
    assert not tab._prints and tab.print_days is None and tab.fleet_note.text() == ""
    assert tab.out_name.placeholderText() == choices.NAME_EXAMPLES["create"]
    assert all(b.isEnabled() for b in tab.fleet_boxes.values())


def test_a_print_of_another_layout_is_shown_by_the_fleets_once(tab, qtbot, tmp_path):
    import test_statspack as ts
    a, b = ts.write_tlgn(str(tmp_path))
    _show(tab, qtbot, "packs", {})
    tab.set_mode("create")
    tab.boxes["trent_a"].set_text(f"{a} ; {b}")
    qtbot.waitUntil(lambda: "VehicleLayout23" in tab.fleet_note.text(), timeout=30000)
    assert "SO.docx" in tab.fleet_note.text() and "SU.docx" in tab.fleet_note.text()
    assert tab.fleet_note.property("role") == "warn" and not tab.fleet_holder.isEnabled()
    for mode in ("units", "create"):                   # a task change reads it again: logged once
        tab.set_mode(mode)
        qtbot.waitUntil(lambda: not tab._reading, timeout=30000)
    assert tab.log.toPlainText().count("TRENT unit print: ") == 1


def test_two_xmls_dropped_on_a_summary_compare_summaries(tab, tmp_path):
    f = _plans(str(tmp_path))
    tab.set_mode("summary")
    tab.take_files([f["xml_a"], f["xml_b"]], None)
    assert tab.mode() == "summaries" and tab.boxes["xml_b"].text() == f["xml_b"]


def test_screen_reader_names_and_wash_options(tab):
    tab.set_mode("packs")
    assert tab.boxes["pack_a"].browse.accessibleName() == "Browse for original stats pack"
    tab.set_mode("plans")
    assert tab.boxes["trent_a"].browse.accessibleName() == "Browse for original TRENT unit prints"
    names = [b.accessibleName() for b in tab.sel_card.findChildren(type(tab.run_bar.run))]
    assert "None" not in names and "Untick every fleet" in names and "Days: None" in names
    tab.set_mode("units")
    tab.unit_periods["days"].setChecked(True)
    assert not tab.wash_carry.isEnabled() and not tab.possible.isEnabled()
    tab.unit_periods["week"].setChecked(True)
    assert tab.wash_carry.isEnabled() and tab.possible.isEnabled()


def test_the_capacity_task_keeps_two_columns_at_1400_by_900(tab, qtbot, tmp_path):
    f = _plans(str(tmp_path))
    _show(tab, qtbot, "seats", {"xml_a": f["xml_a"], "trent_a": f["trent_a"]})
    tab.seat_groups["Service group"].addItem("1F   " + "Eastbourne - London Victoria; " * 8 + "(73 trains)")
    tab.window_.resize(1400, 900)
    qtbot.waitUntil(lambda: tab.page_scroll.side_by_side(), timeout=5000)


def test_back_from_settings_the_corridors_are_listed_again(tab, monkeypatch):
    import dataclasses
    tab.set_mode("seats")
    groups = choices.corridor_list()
    mine = dataclasses.replace(groups[0], name="My own corridor")
    monkeypatch.setattr(choices, "corridor_list", lambda: groups + [mine])
    box = tab.seat_groups["Corridor"]
    assert box.findText("My own corridor") < 0
    tab.refresh_lists()                                # (the window active again, or the page shown)
    assert box.findText("My own corridor") >= 0


def test_a_corridor_saved_with_a_hyphen_is_shown_as_the_list_names_it(tab):
    """Up to 5.0.35 the built-in names had hyphens: saved settings and the last choices still hold them."""
    old, new = "Redhill - Tonbridge", "Redhill \u2013 Tonbridge"
    tab.set_mode("seats")
    state = {"mode": "seats", "seats": {"kind": "Corridor", "corridor_dir": "reverse", "groups": {"Corridor": old}}}
    tab.set_state(choices.normalise(state, tab._state()))
    tab.refresh_lists()
    assert tab.seat_groups["Corridor"].currentText() == new
    assert tab._state()["seats"]["groups"]["Corridor"] == new
    assert tab.corridor_dir_buttons["reverse"].text() == "Tonbridge to Redhill"


def test_diagrams_run_tick_and_its_archive_box(tab):
    """One PTAC archive box, in the Input card: the capacity report's (optional) and the unit reports' Diagrams run
    (usable while it is ticked, greyed saying why)."""
    tab.set_mode("units")
    ran, box = tab.unit_ticks["ran"], tab.consists
    assert not ran.isChecked() and not box.isEnabled() and box.isVisibleTo(tab)
    assert "Diagrams run" in box.toolTip()
    ran.setChecked(True)
    assert box.isEnabled()
    box.set_text(r"C:\a\passenger-consist-20261203.log.gz")
    assert tab._state()["seats"]["consists"] == [r"C:\a\passenger-consist-20261203.log.gz"]
    tab.set_mode("seats")
    assert box.isEnabled() and tab.in_form.label("consists").text() == "PTAC archive (optional):"
    tab.set_mode("units")
    assert tab.in_form.label("consists").text() == "PTAC archive:"
    ran.setChecked(False)
    assert not box.isEnabled()


def test_typing_a_rail_period_chooses_it_for_mileage(tab):
    tab.rail_period.setEditText("2026-27 P10")
    assert tab.mileage_kinds["rail_period"].isChecked()
    assert tab._state()["mileage"]["rail"] == "2026-27 P10"
    tab.month.setEditText("January 2027")
    assert tab.mileage_kinds["month"].isChecked()


def test_the_months_and_rail_periods_are_listed_once_the_print_is_read(tab, qtbot, tmp_path):
    """PG-2: the two lists were filled only when Run had been pressed while the print was being read."""
    f = _plans(str(tmp_path))
    tab.rail_period.setEditText("2026-27 P10")          # (what was typed stays, as it does after a run)
    _show(tab, qtbot, "mileage", {"xml_a": f["xml_a"], "trent_a": f["trent_a"]})
    months, periods = choices.months_of(tab._prints), choices.rail_periods_of(tab._prints)
    assert months and periods
    assert [tab.month.itemText(i) for i in range(tab.month.count())] == months
    assert [tab.rail_period.itemText(i) for i in range(tab.rail_period.count())] == periods
    assert tab.rail_period.currentText() == "2026-27 P10" and tab.month.currentText() == ""
    assert not tab._run_when_read and not tab.running
    tab.boxes["trent_a"].set_text("")                  # (no print: nothing to offer)
    tab._read_inputs()
    qtbot.waitUntil(lambda: not tab._reading and not tab._prints, timeout=30000)
    assert tab.month.count() == 0 and tab.rail_period.count() == 0


def _read_print(tab, qtbot, path, fleet, here):
    tab.boxes["trent_a"].set_text(path)
    tab._read_inputs("trent")
    qtbot.waitUntil(lambda: not tab._reading and tab.fleet_info.get(fleet, ("", not here))[1] == here, timeout=30000)


def test_a_fleet_the_first_print_lacked_comes_up_ticked_in_the_second(tab, qtbot, tmp_path):
    """UXT-1: after one print, a second with a fleet the first lacked showed that fleet unticked (its greyed box's
    blank was taken for the planner's choice), so the pack left it out and the blank was saved."""
    import test_statspack as ts
    f = _plans(str(tmp_path))
    second = str(tmp_path / "second.docx")
    ts.write_docx(second, [line.replace(":700/0", ":387/2") for line in ts.plan_lines()])
    _show(tab, qtbot, "create", {"xml_a": f["xml_a"], "trent_a": f["trent_a"]})
    assert tab.fleet_boxes["700/0"].isChecked() and "387/2" not in tab._shown_fleets()
    _read_print(tab, qtbot, second, "387/2", True)
    assert tab.fleet_boxes["387/2"].isEnabled() and tab.fleet_boxes["387/2"].isChecked()
    assert "387/2" in tab.fleets() and tab._shown_fleets()["387/2"] is True
    assert choices.settings_of(tab._state(), tab._shown_fleets())["fleets"]["387/2"] is True     # (as saved)
    # a fleet the planner unticked stays unticked, through a print without it
    tab.fleet_boxes["387/2"].setChecked(False)
    _read_print(tab, qtbot, f["trent_a"], "387/2", False)
    assert tab.fleet_boxes["700/0"].isChecked()                   # (greyed in the second print, back as it was)
    _read_print(tab, qtbot, second, "387/2", True)
    assert not tab.fleet_boxes["387/2"].isChecked() and "387/2" not in tab.fleets()


def test_audit4_an_unexpected_error_reading_a_print_is_logged_not_shown_in_pythons_words(tab, qtbot, tmp_path,
                                                                                          monkeypatch):
    """Audit 4: any error reading a TRENT print showed str(exc) (a KeyError as 'fleet') and went to no log; a file
    Windows refused showed '[Errno 13] Permission denied: ...'."""
    from rstools import errorlog
    logged: list = []
    monkeypatch.setattr(errorlog, "write", lambda text: logged.append(text) or str(tmp_path / "error.log"))

    def broken(paths):
        raise KeyError("fleet")
    monkeypatch.setattr(choices, "read_trents", broken)
    f = _plans(str(tmp_path))
    _show(tab, qtbot, "packs", {})
    tab.set_mode("create")
    tab.boxes["trent_a"].set_text(f["trent_a"])
    qtbot.waitUntil(lambda: tab.fleet_note.property("role") == "warn", timeout=30000)
    assert tab.fleet_note.text().startswith("Unexpected error") and logged

    def locked(paths):
        raise PermissionError(13, "Permission denied", paths[0])
    monkeypatch.setattr(choices, "read_trents", locked)
    tab.boxes["trent_a"].set_text(f["trent_b"])
    qtbot.waitUntil(lambda: "could not be opened" in tab.fleet_note.text(), timeout=30000)
    assert "Errno" not in tab.fleet_note.text()


def test_the_allowances_tick_is_off_until_chosen(tab):
    """Attach, detach and change-ends times (4.37.27): a unit report of its own, never ticked by default."""
    tab.set_mode("units")
    tick = tab.unit_ticks["allowances"]
    assert not tick.isChecked() and "compendium" in tick.toolTip()
    assert tab._state()["unit_reports"]["allowances"] is False
    tick.setChecked(True)
    assert tab._state()["unit_reports"]["allowances"] is True


def test_the_prep_tick_is_off_and_waits_for_the_compendium_and_the_crew_prints(tab, monkeypatch):
    """Prep and dispose times (5.0.53): greyed, with the reason, until both have been read."""
    from rstools.crew import compendium
    lists = {k: [] for k in compendium.LISTS}
    monkeypatch.setattr(compendium, "load", lambda *a, **k: lists)
    tab.set_mode("units")
    tick = tab.unit_ticks["prep"]
    tab._allowances_usable()
    assert not tick.isEnabled() and "crew prints" in tick.toolTip()
    lists["prep"] = [{"Traction": "377", "Cars": "4", "PP": "15"}]
    tab._allowances_usable()
    assert not tick.isEnabled()
    lists["crew_turns"] = [{"Work": "{}"}]
    tab._allowances_usable()
    assert tick.isEnabled() and not tick.isChecked() and tab._state()["unit_reports"]["prep"] is False
    tick.setChecked(True)
    assert tab._state()["unit_reports"]["prep"] is True


def test_a_run_waiting_for_the_trent_print_is_dropped_when_the_task_changes(tab):
    """(5.0.75) Run pressed while the TRENT unit print was being read ran once it was read, even on a task chosen
    since that reads no print."""
    from rstools import run_texts
    tab.set_mode("create")
    tab._run_when_read = True
    tab.status.setText("Reading the TRENT unit print...")
    tab.set_mode("summary")
    assert not tab._run_when_read and tab.status.text() == run_texts.READY
