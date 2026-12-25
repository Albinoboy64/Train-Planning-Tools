"""The owner's choices round (4.37.0) on Timing Tools: the Output card's folder is an override of the one default
folder (choice 3), a typed output name lasts one run (4), the Section 4 check's Other operators box is the one shared
list of other operators' files (6), dropping on a box for several files adds them (12), the Open split button (13),
the output wording (14: no "(s)", an en dash for a dash) and Settings > Accounts and keys. Synthetic data only;
the window tests are skipped where PySide6 is not installed."""
import ast
import glob
import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cwn_compare.options import Options
from rstools import run_texts
from rstools.timetable import choices
from shared_fixtures import ROOT

DASH = "–"


def _read(path) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


# ------------------------------------------------------------------------------------------------ the rules (no window)
def test_the_section4_check_takes_every_file_the_shared_list_holds(tmp_path):
    """The shared list (berthing, station book, track map...) may hold XMLs and CIF files: the Section 4 check reads
    them with the same reader (stationbook.read_plan), so they are not refused."""
    xml, pdf = tmp_path / "plan.xml", tmp_path / "s4.pdf"
    others = [tmp_path / n for n in ("their.xml", "their.vpt", "their.pdf", "their.cif")]
    for p in [xml, pdf, *others]:
        p.write_text("x")
    assert choices.check_section4(str(xml), [str(pdf)], "", [str(p) for p in others]) == ""
    odd = tmp_path / "notes.xlsx"
    odd.write_text("x")
    assert choices.check_section4(str(xml), [str(pdf)], "", [str(odd)]).startswith("Other operators' files should be")


def test_a_saved_setting_changes_the_shared_list_only_when_it_has_other_files():
    assert choices.saved_others({"s4_others": "a.vpt ; b.xml ; a.vpt"}) == ["a.vpt", "b.xml"]
    assert choices.saved_others({"s4_others": ""}) == [] and choices.saved_others({}) == []
    assert choices.saved_others("not a setting") == []


def test_files_dropped_on_the_other_operators_box_all_go_there():
    placed = choices.place_section4(["c.xml", "d.pdf", "e.vpt"], {"others": "a.vpt"}, "others")
    assert placed.files == {"others": choices.SEP.join(["a.vpt", "c.xml", "d.pdf", "e.vpt"])}
    # dropped elsewhere on the card, the XML is the plan and the PDFs are Section 4's, as before
    placed = choices.place_section4(["c.xml", "d.pdf"], {"pdf": "s.pdf"}, "")
    assert placed.files == {"xml": "c.xml", "pdf": choices.SEP.join(["s.pdf", "d.pdf"])}


def test_vpts_dropped_on_a_box_for_several_prints_are_added_to_it(tmp_path):
    """Choice 12: every box for several files adds the files dropped on it (only a TRENT print box, which Timing
    Tools has none of, replaces). VPTs dropped on a prints box were split between the two boxes."""
    old, new = tmp_path / "old.vpt", tmp_path / "new.vpt"
    for p in (old, new):
        p.write_text("x")
    placed = choices.place_files([str(old), str(new)], "prints", {"a": "first.pdf", "b": ""}, "a")
    assert placed.mode == "prints" and placed.files == {"a": choices.SEP.join(["first.pdf", str(old), str(new)])}
    placed = choices.place_files([str(new)], "s4docs", {"a": "", "b": ""}, "a")       # (not a PDF: not that box's)
    assert placed.mode == "prints"


# ------------------------------------------------------------------------------------------------ output wording
def _strings(path):
    tree = ast.parse(_read(path))
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and n.body and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
            yield node.lineno, node.value


# nothing keeps a hyphen as a dash now: file names and the changes sheet's words took the en dash too (the owner's
# choice after 4.37.0; tests/test_en_dash_names.py checks every module)
HYPHEN_KEPT: dict = {}


def test_timing_output_text_has_no_s_in_brackets_and_no_hyphen_as_a_dash():
    """Choice 14: 'train print(s)' became 'train prints', and ' - ' used as a dash in notes, labels and titles an en
    dash; file names and the changes sheet's words since."""
    found = []
    paths = sorted(glob.glob(os.path.join(ROOT, "rstools", "timetable", "*.py")))
    assert len(paths) > 5                                       # (finds the modules)
    for path in paths:
        kept = HYPHEN_KEPT.get(os.path.basename(path), set())
        for line, text in _strings(path):
            if "(s)" in text or ((" - " in text or text.endswith(" -") or text.startswith("- ")) and text not in kept):
                found.append(f"{os.path.basename(path)}:{line}: {text!r}")
    assert found == []


def test_train_prints_are_named_in_the_plural_and_the_verb_agrees(monkeypatch):
    import rstools.timetable.parse as parse
    from rstools.timetable import compare
    assert compare.STATUS_REVIEW == f"Possible match {DASH} review"
    gtr, prints = (parse.Timetable(name, "", {}, {}, []) for name in ("gtr.xlsx", "prints.pdf"))
    monkeypatch.setattr(parse, "has_halves", lambda t: t is prints)          # (only the prints show half minutes)
    monkeypatch.setattr(parse, "to_public", lambda t: t)
    cmp = compare.compare_timetables(gtr, prints, base_label="Print", base_name="train prints",
                                     other_name="GTR timetable")
    assert any(w.startswith("The train prints show half minutes") for w in cmp.warnings), cmp.warnings
    src = _read(os.path.join(ROOT, "rstools", "timetable", "engine.py"))
    assert '"train prints"' in src and "train print(s)" not in src


def test_the_pdf_and_word_notes_use_an_en_dash_between_their_parts():
    """The comparison's Summary notes in a PDF or Word copy: 'Rule – detail', split into the rules table on it."""
    from rstools.timetable import output
    src = _read(output.__file__)
    assert f'" {DASH} ".join(text(v)' in src and f'n.split(" {DASH} ", 1)' in src


def test_the_hsp_messages_name_settings_accounts_and_keys():
    from rstools.livefeed import hsp
    state = {**choices.defaults(), "mode": choices.DELAYS, "dl_by": "stations"}
    head, _rest = run_texts.problem_parts(choices.check_delays(state, False))
    assert head == "Add your Rail Data Marketplace key for HSP in Settings > Accounts and keys."
    assert run_texts.settings_page_in(head) == "Accounts and keys"
    with pytest.raises(hsp.HspError, match="Settings > Accounts and keys"):
        hsp._post("", "serviceMetrics", {})
    src = _read(hsp.__file__)
    assert "Live data" not in src


# ------------------------------------------------------------------------------------------------ the window
@pytest.fixture
def tab(qtbot, monkeypatch, tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QMessageBox

    from tpt_qt import app as qt_app, shell
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    qt_app.make_app()
    opts = Options()
    opts.other_files = [str(tmp_path / "shared.vpt")]
    w = shell.MainWindow(opts, save_settings=False)
    monkeypatch.setattr(w.host, "recent", lambda paths: True)
    monkeypatch.setattr(w.host, "notify", lambda *a, **k: True)
    monkeypatch.setattr(w, "open_outputs", lambda *a, **k: None)
    qtbot.addWidget(w)
    w.resize(1300, 900)
    w.show()
    qtbot.waitExposed(w)
    w.show_tool("timing")
    return w.page("timing")


def _fake_compare(monkeypatch, tmp_path, seen):
    """engine.run made up: it notes the folder it was given and saves an empty file there."""
    import rstools.timetable.engine as engine

    def run(mode, first, second, out_dir, name, fmt, **_k):
        seen.append(out_dir)
        path = os.path.join(out_dir, (name or "made") + ".xlsx")
        with open(path, "w"):
            pass
        return SimpleNamespace(lines=[], summary="1 difference found.", differences=1, path=path, warnings=[],
                               extra=[], look=[], check=False)
    monkeypatch.setattr(engine, "run", run)
    gtr, nr = tmp_path / "gtr.xlsx", tmp_path / "nr.xlsx"
    for p in (gtr, nr):
        p.write_text("x")
    return str(gtr), str(nr)


def test_a_blank_output_folder_saves_to_the_default_and_its_name_shows(tab, qtbot, monkeypatch, tmp_path):
    """Choice 3: the page's folder is an override. Blank, the run saves to Settings > General's folder, which the
    box's placeholder names (and follows when Settings changes it)."""
    default, own = tmp_path / "Default outputs", tmp_path / "mine"
    default.mkdir()
    own.mkdir()
    window = tab.window_
    window.set_option("output_root", str(default))
    assert tab.out.folder.edit.placeholderText() == "Default outputs"
    seen: list = []
    gtr, nr = _fake_compare(monkeypatch, tmp_path, seen)
    tab.set_mode("timetables")
    tab.cmp_boxes["a"].set_text(gtr)
    tab.cmp_boxes["b"].set_text(nr)
    tab.out.folder.set_text("")
    tab.run()
    qtbot.waitUntil(lambda: not tab.running, timeout=30000)
    tab.out.folder.set_text(str(own))
    tab.run()
    qtbot.waitUntil(lambda: not tab.running, timeout=30000)
    assert [os.path.normcase(p) for p in seen] == [os.path.normcase(str(default)), os.path.normcase(str(own))]
    window.set_option("output_root", "")
    assert tab.out.folder.edit.placeholderText() == "Downloads"


def test_a_typed_name_lasts_one_run(tab, qtbot, monkeypatch, tmp_path):
    """Choice 4: after a run that saved, the name box is emptied and its hint shows again."""
    seen: list = []
    gtr, nr = _fake_compare(monkeypatch, tmp_path, seen)
    tab.set_mode("timetables")
    tab.cmp_boxes["a"].set_text(gtr)
    tab.cmp_boxes["b"].set_text(nr)
    tab.out.folder.set_text(str(tmp_path))
    tab.out_name.setText("My comparison")
    tab.run()
    qtbot.waitUntil(lambda: not tab.running, timeout=30000)
    assert os.path.isfile(tmp_path / "My comparison.xlsx")
    assert tab.out_name.text() == "" and tab.out_name.placeholderText()
    assert tab.open_button.entries()[0][:2] == ("Open output", True)


def test_a_run_that_cannot_start_keeps_the_typed_name(tab):
    tab.set_mode("timetables")
    tab.out_name.setText("Kept")
    tab.run()                                      # (no files chosen: said in the result bar, nothing saved)
    assert tab.out_name.text() == "Kept"


def test_the_other_operators_box_is_the_shared_list(tab, tmp_path):
    """Choice 6: the Section 4 check's Other operators box shows opts.other_files, a change on another page (or in
    Settings) shows here, and a change here goes to every page."""
    window, box = tab.window_, tab.s4_boxes["others"]
    tab.set_mode(choices.S4)
    assert box.text() == str(tmp_path / "shared.vpt")
    assert "track map" in box.toolTip()
    window.set_option("other_files", [str(tmp_path / "a.vpt"), str(tmp_path / "b.xml")])
    assert box.text() == choices.SEP.join([str(tmp_path / "a.vpt"), str(tmp_path / "b.xml")])
    heard: list = []
    window.option_changed.connect(heard.append)
    their = tmp_path / "their.pdf"
    their.write_text("x")
    tab.take_files([str(their)], "s4_others")      # (dropped on the box: added to it)
    assert window.opts.other_files == [str(tmp_path / "a.vpt"), str(tmp_path / "b.xml"), str(their)]
    assert "other_files" in heard
    box.set_text("")                               # (the field's clear icon)
    assert window.opts.other_files == []


def test_typing_in_the_other_operators_box_is_shared_when_the_typing_ends(tab, qtbot, tmp_path):
    window, box = tab.window_, tab.s4_boxes["others"]
    tab.set_mode(choices.S4)
    box.edit.setFocus()
    qtbot.waitUntil(lambda: box.edit.window().focusWidget() is box.edit, timeout=5000)
    box.edit.setText(str(tmp_path / "typed.vpt"))
    assert window.opts.other_files == [str(tmp_path / "shared.vpt")]       # (not at each key)
    box.edit.editingFinished.emit()
    assert window.opts.other_files == [str(tmp_path / "typed.vpt")]


def test_saved_settings_and_clear_and_the_shared_list(tab, tmp_path):
    window = tab.window_
    state = tab.get_state()
    assert state["s4_others"] == str(tmp_path / "shared.vpt")              # (a saved setting keeps the list)
    tab.set_state({**state, "s4_others": str(tmp_path / "saved.vpt")})
    assert window.opts.other_files == [str(tmp_path / "saved.vpt")]
    tab.set_state({**state, "s4_others": ""})                              # (none: the shared list is kept)
    assert window.opts.other_files == [str(tmp_path / "saved.vpt")]
    tab.clear_inputs()
    assert window.opts.other_files == [] and tab.s4_boxes["others"].text() == ""


def test_open_is_one_split_button_with_open_outputs_when_finished(tab):
    """Choice 13: no Open output / Open folder pair and no tick on the bar: one Open button whose menu has them."""
    from tpt_qt.widgets import OpenButton, WHEN_DONE
    bar = tab.action_bar
    assert isinstance(tab.open_button, OpenButton) and bar.open_button is tab.open_button
    assert not hasattr(tab, "open_out") and not hasattr(tab, "open_when_done")
    words = [w for w, _usable, _do in tab.open_button.entries()]
    assert words == ["Open output", "Open folder"] and not tab.open_button.usable()
    tab.open_button.fill()
    assert WHEN_DONE in [a.text() for a in tab.open_button.menu_.actions()]


def test_the_hsp_key_row_opens_accounts_and_keys(tab, monkeypatch):
    from rstools.livefeed import account
    monkeypatch.setattr(account, "hsp_key", lambda *a: "")
    opened = []
    monkeypatch.setattr(tab.window_, "open_settings", lambda page="General": opened.append(page))
    tab.set_mode(choices.DELAYS)
    assert tab.dl_hsp_link.toolTip() == "Open Settings > Accounts and keys."
    tab.dl_hsp_link.click()
    assert opened == ["Accounts and keys"]


def test_the_change_summary_takes_each_timetables_vpt_beside_its_xml(tmp_path):
    files = {n: str(tmp_path / n) for n in ("old.xml", "old.vpt", "new.xml", "new.vpt")}
    for p in files.values():
        open(p, "w").close()
    sep = choices.SEP
    got = choices.place_changes([files["old.xml"], files["old.vpt"]], {"old": "", "new": ""})
    assert got.files == {"old": files["old.xml"] + sep + files["old.vpt"]}
    # a VPT dropped alone joins the old timetable until it has one, then the new
    got = choices.place_changes([files["old.vpt"]], {"old": files["old.xml"], "new": ""})
    assert got.files == {"old": files["old.xml"] + sep + files["old.vpt"]}
    got = choices.place_changes([files["new.vpt"]], {"old": files["old.xml"] + sep + files["old.vpt"],
                                                     "new": files["new.xml"]})
    assert got.files == {"new": files["new.xml"] + sep + files["new.vpt"]}
    # the VPT first, then its XML: the XML joins it in the old timetable (it went to the new one before)
    got = choices.place_changes([files["old.xml"]], {"old": files["old.vpt"], "new": ""})
    assert got.files == {"old": files["old.vpt"] + sep + files["old.xml"]}
    got = choices.place_changes([files["new.xml"]], {"old": files["old.vpt"] + sep + files["old.xml"], "new": ""})
    assert got.files == {"new": files["new.xml"]}

    def check(old, new):
        return choices.check_changes({"old": old, "new": new, **{k: [] for k, *_r in choices.CS_BOXES[2:]}})
    assert check([files["old.xml"], files["old.vpt"]], [files["new.xml"], files["new.vpt"]]) == ""
    assert check([files["old.xml"], files["old.vpt"]], [files["new.xml"]]) == \
        "Give the VPT of both timetables, or of neither."
    assert check([files["old.vpt"]], [files["new.xml"]]).endswith("its Attune XML as well.")


def test_the_change_summary_view_is_kept_and_read_back():
    """5.0.8: passenger trains only, major changes only, service groups, layout and order, kept in timetable.json."""
    from rstools import changesummary as CS
    state = {**choices.defaults(), "cs_pax": True, "cs_major": True, "cs_groups": "1a, 2H", "cs_layout": "simple",
             "cs_order": "group"}
    back = choices.from_settings(choices.settings_of(state))
    assert choices.cs_view(back) == CS.View(True, True, ("1A", "2H"), CS.SIMPLE, CS.BY_GROUP)
    assert choices.cs_view(choices.from_settings({"cs_layout": "odd", "cs_pax": "yes"})) == CS.View()


# ------------------------------------------------------------------------------------- phase 4 (5.0.33)
def test_the_change_check_starts_on_dates_it_can_use():
    """UXT-5: all four boxes started on yesterday, so the first press was always refused."""
    import datetime as dt

    from rstools.timetable import choices
    d = {k: dt.datetime.strptime(v, "%d/%m/%Y").date()
         for k, v in choices.check_dates({}, dt.date(2027, 3, 10)).items()}
    a, b, c, e = (d[k] for k in choices.CC_DATES)
    assert a < b < c < e == dt.date(2027, 3, 5) or (a < b < c < e <= dt.date(2027, 3, 9))
    assert (b - a).days == 83 and (c - b).days == 1 and c.isoweekday() == 7 and c.month == 12
    same = {k: "01/02/2027" for k in choices.CC_DATES}
    assert choices.check_dates(same, dt.date(2027, 3, 10)) == choices.check_dates({}, dt.date(2027, 3, 10))
    own = {**same, choices.CC_DATES[0]: "01/01/2027"}
    assert choices.check_dates(own) == own


def test_a_message_that_names_a_place_has_a_button_for_it(tab, monkeypatch):
    """UXT-15: 'The details are in the error log' and 'Settings > ...' had no button."""
    opened: list = []
    monkeypatch.setattr(tab.window_, "open_settings", lambda page="": opened.append(page))
    monkeypatch.setattr(tab.window_, "open_error_log", lambda *a: opened.append("log"))
    from PySide6.QtWidgets import QPushButton
    for key in ("timing", "stock", "stats"):
        bar = tab.window_.page(key).action_bar.result
        bar.fail("It failed", "No key. Add it in Settings > Accounts and keys. The details are in the error log.")
        by = {b.text(): b for b in bar.findChildren(QPushButton)}
        by["Open Settings..."].click()
        by["Open error log..."].click()
    assert opened == ["Accounts and keys", "log"] * 3


def test_try_it_with_sample_files_is_greyed_with_the_reason_where_there_are_none(tab):
    """UXT-7."""
    for key, mode, words in (("timing", "delays", "really run"), ("stock", "stp_macro", "needs no files"),
                             ("stats", "packs", "two stats packs")):
        page = tab.window_.page(key)
        page.set_mode(mode)
        button = page.timetable_line.samples
        assert not button.isEnabled() and words in button.toolTip(), key
