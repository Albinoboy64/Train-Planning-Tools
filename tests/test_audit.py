"""Fixes from the 3.38.6 audit: formula text, XML declarations in any encoding, outputs never written over,
atomic rule sets, batch names, settings that are not a dict. Synthetic data only."""
import gzip
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_save_workbook_keeps_formula_like_text_as_text(tmp_path):
    import zipfile
    from openpyxl import Workbook
    from rstools.xlsave import save_workbook
    wb = Workbook()
    wb.active["A1"] = '=HYPERLINK("http://example.invalid","x")'
    assert wb.active["A1"].data_type == "f"
    out = tmp_path / "out.xlsx"
    save_workbook(wb, str(out))
    with zipfile.ZipFile(out) as z:
        text = "".join(z.read(n).decode() for n in z.namelist() if n.startswith("xl/") and n.endswith(".xml"))
    assert "<f>" not in text and "HYPERLINK" in text


@pytest.mark.parametrize("enc", ["utf-8", "utf-16", "utf-16-le", "utf-16-be", "utf-32", "utf-32-le", "utf-32-be"])
def test_declarations_refused_in_every_encoding(enc):
    from rstools import safexml
    x = '<?xml version="1.0"?><!DOCTYPE a [<!ENTITY e "boom">]><a>&e;</a>'
    with pytest.raises(safexml.UnsafeXMLError):
        safexml.fromstring(x.encode(enc))


@pytest.mark.parametrize("enc", ["utf-8", "utf-16-le", "utf-16-be", "utf-16"])
def test_plain_xml_still_read_in_every_encoding(enc):
    from rstools import safexml
    assert safexml.fromstring("<a>x</a>".encode(enc)).text == "x"


def test_write_zip_never_replaces_a_file_already_there(tmp_path):
    from rstools.zipw import write_zip
    target = tmp_path / "out.xlsx"
    target.write_bytes(b"someone else's file")
    with pytest.raises(FileExistsError):
        write_zip(str(target), [("a.xml", b"<a/>")])
    assert target.read_bytes() == b"someone else's file"
    assert [p.name for p in tmp_path.iterdir()] == ["out.xlsx"]        # the temporary file was removed


def test_rule_set_write_is_atomic(tmp_path, monkeypatch):
    from rstools import rules
    path = tmp_path / "set.json.gz"
    rules._write_gz(str(path), {"a": 1})

    class Boom(Exception):
        pass

    def bad_dump(*_a, **_k):
        raise Boom()
    monkeypatch.setattr(rules.json, "dump", bad_dump)
    with pytest.raises(Boom):
        rules._write_gz(str(path), {"a": 2})
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        assert json.load(fh) == {"a": 1}
    assert [p.name for p in tmp_path.iterdir()] == ["set.json.gz"]


def test_batch_pairs_with_the_same_name_get_distinct_names(tmp_path):
    """Pairs compared at once get different names, none already in the folder (a rerun the same day)."""
    from cwn_compare.batch import _distinct_names
    pairs = [("a/CWN 1.xlsx", "b/CWN 1.xlsx"), ("c/CWN 1.xlsx", "d/CWN 1.xlsx"), ("e/X.xlsx", "f/Y.xlsx")]
    first = _distinct_names(pairs, str(tmp_path))
    assert len({n.casefold() for n in first}) == 3 and first[1] == f"{first[0]} (2)"
    (tmp_path / f"{first[0]}.xlsx").write_bytes(b"from an earlier run")
    again = _distinct_names(pairs, str(tmp_path))
    assert again[0] == f"{first[0]} (2)" and again[1] == f"{first[0]} (3)" and again[2] == first[2]


@pytest.mark.parametrize("text", ["null", "[]", '"x"', '{"categories": [1, 2]}', '{"categories": {"A": 3}}',
                                  '{"days": ["MO", 9, 2]}', '{"book_days": [1, null]}'])
def test_options_load_survives_odd_settings(tmp_path, monkeypatch, text):
    from cwn_compare.options import Options
    p = tmp_path / "settings.json"
    p.write_text(text, encoding="utf-8")
    monkeypatch.setattr(Options, "settings_path", staticmethod(lambda: str(p)))
    opts = Options.load()
    assert isinstance(opts, Options) and isinstance(opts.categories, dict)
    assert all(isinstance(d, int) and 0 <= d <= 6 for d in opts.days) and opts.book_days
    assert all(isinstance(d, str) for d in opts.book_days)


def test_live_confirmation_survives_a_view_option_change():
    """Ticking 'check header/timing differences' or error checking on / off changes how a train is marked,
    not its details: its confirmation stays. A corrected detail still takes the tick off."""
    from rstools.live import progress as P
    from rstools.live.model import LiveItem, LiveResult, LiveRow, view
    it = LiveItem("k", "G", "1A01", "changed", "Time changed", [LiveRow(["Time", "0600", "0610"], "changed")])
    confirmed = {"k": P.fingerprint(it)}
    marked_other_way = LiveItem("k", "G", "1A01", "same", "No change", [LiveRow(["Time", "0600", "0610"])])
    assert P.reconcile(confirmed, [marked_other_way]) == (confirmed, set())
    paired = view(LiveResult("t", ["F", "A", "B"], [it]), check=False).items[0]
    assert P.reconcile(confirmed, [paired]) == (confirmed, set())
    fixed = LiveItem("k", "G", "1A01", "same", "No change", [LiveRow(["Time", "0610", "0610"])])
    assert P.reconcile(confirmed, [fixed]) == ({}, {"k"})


def test_live_confirmation_saved_before_3_38_6_still_accepted():
    from rstools.live import progress as P
    from rstools.live.model import LiveItem, LiveRow
    it = LiveItem("k", "G", "1A01", "same", "No change", [LiveRow(["Time", "0600", "0600"])])
    kept, changed = P.reconcile({"k": P._legacy_fingerprint(it)}, [it])
    assert kept == {"k": P.fingerprint(it)} and not changed


def test_wheel_over_a_task_box_does_not_change_the_task():
    tk = pytest.importorskip("tkinter")
    from tkinter import ttk
    from rstools.widgets import ScrollPage
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        page = ScrollPage(root)
        page.pack(fill="both", expand=True)
        box = ttk.Combobox(page.body, values=["compare", "batch", "reorder"], state="readonly")
        box.set("compare")
        box.pack()
        root.update()
        # (a laptop's precision touchpad: Tk 9's own binding would step the choice on every 15th of its events)
        for seq, kw in (("<MouseWheel>", {"delta": -120}), ("<Button-5>", {}),
                        *[("<TouchpadScroll>", {"delta": 0xFFFF & -40})] * 30):
            try:
                box.event_generate(seq, x=5, y=5, **kw)
            except tk.TclError:
                continue
            root.update()
            assert box.get() == "compare"
    finally:
        root.destroy()


def test_a_touchpad_scrolls_a_page():
    """Two fingers on a precision touchpad scroll a page that is taller than its window, down and back up."""
    tk = pytest.importorskip("tkinter")
    from tkinter import ttk
    from rstools.widgets import ScrollPage
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        # the scroll goes to the page under the pointer's place on the screen, so the window must be on top there
        # (on a test machine another window can cover it otherwise, and the scroll then finds no page)
        root.geometry("300x200+60+60")
        root.attributes("-topmost", True)
        page = ScrollPage(root)
        page.pack(fill="both", expand=True)
        for i in range(60):
            ttk.Label(page.body, text=f"Row {i}").pack()
        root.update()
        root.lift()
        root.update()
        assert page.canvas.yview()[0] == 0.0
        for _ in range(5):
            page.canvas.event_generate("<TouchpadScroll>", x=5, y=5, delta=0xFFFF & -60)   # fingers moving up
        root.update()
        down = page.canvas.yview()[0]
        assert down > 0.0
        for _ in range(2):
            page.canvas.event_generate("<TouchpadScroll>", x=5, y=5, delta=60)
        root.update()
        assert 0.0 <= page.canvas.yview()[0] < down
    finally:
        root.destroy()


@pytest.mark.parametrize("cmd,args,message", [
    ("statspack", ["--xml", "missing.xml", "--unit-reports", "washes,nonsense"], "unknown unit report 'nonsense'"),
    ("statspack", ["--xml", "missing.xml", "--unit-reports", ","], "needs at least one report"),
    ("statspack", ["--xml", "missing.xml", "--capacity-group", "1F", "--capacity-corridor", "X"],
     "choose --capacity-group or --capacity-corridor, not both"),
    ("statspack", ["--xml", "missing.xml", "--capacity-from", "Brighton"], "--capacity-from and --capacity-to go"),
    ("statspack", ["--xml", "missing.xml", "--capacity-group", "1F", "--unit-reports", "washes"],
     "run a capacity report or --unit-reports, not both"),
    ("statspack", ["--xml", "missing.xml", "--capacity-group", "1F", "--no-seating", "--no-standing"],
     "leave nothing to count"),
    ("statspack", ["--xml", "missing.xml", "--no-summary"], "--no-summary used with a comparison"),
    ("statspack", ["--xml", "missing.xml", "--corridor-direction", "reverse"],
     "--corridor-direction is used with --capacity-corridor"),
    ("statspack", ["--old-pack", "a.xlsx", "--new-pack", "b.xlsx", "--old-xml", "c.xml"], "leave out --old-xml"),
    ("statspack", ["--xml", "missing.xml", "--capacity-group", "1F", "--between", "07:00-07:00", "--at", "X"],
     "the two times are the same"),
    ("stationbook", ["--xml", "missing.xml", "--station", "Alpha", "--sheets", "SX,XX"], "--sheets: unknown XX"),
    ("timetable", ["--gtr", "a.xlsx", "--nr", "b.xlsx", "--check", "c.xlsx"], "--check is used with --base-prints"),
    ("timetable", ["--prints", "a.pdf", "--vs", "b.pdf", "--nr", "c.xlsx"], "--nr is used with --gtr"),
    ("timetable", ["--gtr", "a.xlsx", "--nr", "b.xlsx", "--vs", "c.pdf"], "--vs is used with --prints or --lists"),
    ("", ["--original-folder", "a", "--updated", "b", "--name", "x"], "--name cannot be used with --original-folder"),
])
def test_cli_refuses_flags_that_do_not_go_together(cmd, args, message, capsys):
    """Refused up front (exit code 2, before any file is read: none of these files exists), saying why."""
    import TrainPlanningTools as cli
    with pytest.raises(SystemExit) as exc:
        cli.main(([cmd] if cmd else []) + args)
    err = capsys.readouterr().err
    assert exc.value.code == 2, err
    assert "error: " in err and message in err, err


def test_cli_unknown_corridor_refused_before_the_plan_is_read(capsys):
    import TrainPlanningTools as cli
    with pytest.raises(SystemExit) as exc:
        cli.main(["statspack", "--xml", "missing.xml", "--trent", "missing.docx",
                  "--capacity-corridor", "No Such Corridor Anywhere"])
    err = capsys.readouterr().err
    assert exc.value.code == 2 and "is not known" in err and "could not be found" not in err


def test_every_command_line_flag_is_in_the_readme():
    """The README's command-line section names every option of every command (hidden ones aside)."""
    import re
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "TrainPlanningTools.py"), encoding="utf-8") as fh:
        src = fh.read()
    with open(os.path.join(root, "README.md"), encoding="utf-8") as fh:
        readme = fh.read()
    start = readme.index("## Command line (optional)")
    section = readme[start:readme.index("\n## ", start + 5)]
    hidden = set(re.findall(r'add_argument\(\s*"(--[a-z0-9-]+)"[^)]*SUPPRESS', src))
    flags = set(re.findall(r'add_argument\(\s*"(--[a-z0-9-]+)"', src)) - hidden
    assert flags and not sorted(f for f in flags if f not in section)
    for command in re.search(r"COMMANDS = \(([^)]*)\)", src).group(1).replace('"', "").replace("\n", " ").split(","):
        assert command.strip() in section


def test_gitignore_covers_planning_data_in_any_letter_case():
    """Real planning data is ignored in every folder and letter case; the app's own tables and the synthetic
    fixtures stay tracked."""
    import shutil
    import subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if shutil.which("git") is None or not os.path.isdir(os.path.join(root, ".git")):
        pytest.skip("not a git checkout")

    def ignored(path):
        return subprocess.run(["git", "check-ignore", "-q", "--no-index", path], cwd=root).returncode == 0
    for path in ("a.xml", "deep/x/b.XML", "c.XLSX", "d.xltx", "e.xlsm", "f.docx", "g.DOCM", "h.pdf", "i.PDF",
                 "j.vpt", "k.CIF", "trains.csv", "nested/list.CSV", "TrainPlanningTools-data/settings.json",
                 "x/TrainPlanningTools-data/error.log", "cif_saved_as.txt", "deep/x/CIF.TXT",
                 "rstools/statspack/real_trains.csv", "rstools/timetable/deep/list.csv", "old/cwn.xls",
                 "deep/pack.XLSB", "print.doc", "x/y/PRINT.DOC", "a/b/c/plan.Xml", "list.xlsx.csv",
                 "x.cif.gz", "deep/progress.json", "a.xls", "b.XLSB", "c.doc", "live/ticks.JSON", "plan.ods",
                 "notes.odt", "print.rtf", "brief.pptx", "old.ppt", "data.7z", "data.rar", "mail.msg", "mail.eml",
                 "list.tsv", "rstools/statspack/other.json", "rstools/timetable/real.json.gz"):
        assert ignored(path), path
    for path in ("rstools/statspack/fleet_default.csv", "rstools/timetable/template.xlsx",
                 "tests/fixtures/synthetic_cwn.xls", "tests/fixtures/synthetic_cwn_full.xls",
                 "packaging/TrainPlanningTools.spec", "README.md",
                 "requirements.txt", "packaging/build-requirements.txt", "rstools/assets/THIRD_PARTY_NOTICES.txt",
                 "rstools/timetable/tiplocs.csv", "rstools/berthing/berth_locations_default.csv",
                 "rstools/statspack/stabling_default.csv", "rstools/timetable/section4_builtin.json.gz",
                 "rstools/timetable/section4_builtin.info.json", "rstools/trackmap/map_names_default.csv",
                 "rstools/trackmap/map_fixes.csv",
                 "rstools/statspack/layout.json", "rstools/berthing/default_layout.json.gz"):
        assert not ignored(path), path


def test_every_built_in_data_file_is_in_the_repository():
    """The app's own tables and assets (data files under rstools/) are all tracked by git: an ignore rule must
    never leave one out of the build (as happened to the built-in stabling locations list)."""
    import shutil
    import subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if shutil.which("git") is None or not os.path.isdir(os.path.join(root, ".git")):
        pytest.skip("not a git checkout")
    tracked = set(subprocess.run(["git", "ls-files", "rstools"], cwd=root, capture_output=True, text=True,
                                 check=True).stdout.split("\n"))
    missing = []
    for folder, _dirs, files in os.walk(os.path.join(root, "rstools")):
        if "__pycache__" in folder:
            continue
        for name in files:
            rel = os.path.relpath(os.path.join(folder, name), root).replace(os.sep, "/")
            if not name.endswith((".pyc",)) and rel not in tracked:
                missing.append(rel)
    assert not missing, missing

