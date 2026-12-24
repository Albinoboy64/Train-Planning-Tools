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



@pytest.mark.parametrize("state", [{"berth_leave_out": {"SNGX": 5}}, {"categories": {"NEW": 5}},
                                   {"berth_add": {"SNGX": [1, "Hove"]}}, {"colour": "red"}, {"book_days": [1, 2]},
                                   {"days": ["MO", 9]}, {"categories": [1]}])
def test_a_damaged_saved_settings_state_or_colour_is_checked(tmp_path, monkeypatch, state):
    """A Saved settings state in settings.json is checked as the file's own top level is: a damaged one fills the
    boxes with what can be used, never a crash; a highlight colour that is not hex is the default."""
    import json
    from cwn_compare import stock_state
    from cwn_compare.options import Options
    p = tmp_path / "settings.json"
    p.write_text(json.dumps({"colour": "red", "saved": {"Mine": {"tab": 0, "state": state}}}), encoding="utf-8")
    monkeypatch.setattr(Options, "settings_path", staticmethod(lambda: str(p)))
    opts = Options.load()
    assert opts.colour == "FFFF00"
    back = stock_state.options_from_state(opts.saved["Mine"]["state"], opts)
    fields = stock_state.fields_from(back)
    assert fields.colour == "FFFF00" and all(isinstance(v, bool) for c in fields.categories.values()
                                             for v in c.values())
    assert all(isinstance(x, str) for v in back.berth_add.values() for x in v)
    good = stock_state.options_from_state({"colour": "92d050", "categories": {"NEW": {"cwn": False}}}, opts)
    assert good.colour == "92d050" and good.cat("NEW", "cwn") is False and good.cat("NEW", "report") is True

def test_live_confirmation_survives_a_view_option_change():
    """Ticking 'check header/timing differences' or error checking on / off changes how a train is marked,
    not its details: its confirmation stays. A corrected detail still takes the tick off."""
    from rstools.sidebyside import progress as P
    from rstools.sidebyside.model import SideItem, SideResult, SideRow, view
    it = SideItem("k", "G", "1A01", "changed", "Time changed", [SideRow(["Time", "0600", "0610"], "changed")])
    confirmed = {"k": P.fingerprint(it)}
    marked_other_way = SideItem("k", "G", "1A01", "same", "No change", [SideRow(["Time", "0600", "0610"])])
    assert P.reconcile(confirmed, [marked_other_way]) == (confirmed, set())
    paired = view(SideResult("t", ["F", "A", "B"], [it]), check=False).items[0]
    assert P.reconcile(confirmed, [paired]) == (confirmed, set())
    fixed = SideItem("k", "G", "1A01", "same", "No change", [SideRow(["Time", "0610", "0610"])])
    assert P.reconcile(confirmed, [fixed]) == ({}, {"k"})


def test_live_confirmation_saved_before_3_38_6_still_accepted():
    from rstools.sidebyside import progress as P
    from rstools.sidebyside.model import SideItem, SideRow
    it = SideItem("k", "G", "1A01", "same", "No change", [SideRow(["Time", "0600", "0600"])])
    kept, changed = P.reconcile({"k": P._legacy_fingerprint(it)}, [it])
    assert kept == {"k": P.fingerprint(it)} and not changed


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


def test_cli_a_corridor_typed_with_a_hyphen_is_known(capsys):
    """The built-in names have en dashes; a command saved or typed with the hyphens they had is still taken."""
    import TrainPlanningTools as cli
    for name in ("Redhill - Tonbridge", "Redhill \u2013 Tonbridge"):
        with pytest.raises(SystemExit) as exc:
            cli.main(["statspack", "--xml", "missing.xml", "--trent", "missing.docx", "--capacity-corridor", name])
        out, err = capsys.readouterr()
        said = f"{exc.value.code} {out} {err}"
        assert "is not known" not in said and "could not be found" in said, said


def test_every_command_line_flag_is_in_the_readme():
    """COMMANDS.md names every option of every command (hidden ones aside), and the README's list and COMMANDS.md
    have every command."""
    import re
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    from shared_fixtures import command_line_sources
    src = "\n".join(command_line_sources().values())     # (the entry point and rstools/commands, by area)
    with open(os.path.join(root, "README.md"), encoding="utf-8") as fh:
        readme = fh.read()
    start = readme.index("## Command line (optional)")
    section = readme[start:readme.index("\n## ", start + 5)]
    with open(os.path.join(root, "COMMANDS.md"), encoding="utf-8") as fh:
        full = fh.read()
    hidden = set(re.findall(r'add_argument\(\s*"(--[a-z0-9-]+)"[^)]*SUPPRESS', src))
    flags = set(re.findall(r'add_argument\(\s*"(--[a-z0-9-]+)"', src)) - hidden
    assert len(flags) > 150 and not sorted(f for f in flags if not re.search(re.escape(f) + r"(?![a-z0-9-])", full))
    for command in re.search(r"COMMANDS = \(([^)]*)\)", src).group(1).replace('"', "").replace("\n", " ").split(","):
        assert f"`{command.strip()}`" in section and f"\n## {command.strip()}\n" in full, command


def test_gitignore_covers_planning_data_in_any_letter_case():
    """Real planning data is ignored in every folder and letter case; the app's own tables and the synthetic
    fixtures stay tracked."""
    import shutil
    import subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if shutil.which("git") is None or not os.path.exists(os.path.join(root, ".git")):    # (a worktree's .git is a file)
        pytest.skip("not a git checkout")

    def ignored(path):
        return subprocess.run(["git", "check-ignore", "-q", "--no-index", path], cwd=root, check=False).returncode == 0
    for path in ("a.xml", "deep/x/b.XML", "c.XLSX", "d.xltx", "e.xlsm", "f.docx", "g.DOCM", "h.pdf", "i.PDF",
                 "j.vpt", "k.CIF", "trains.csv", "nested/list.CSV", "TrainPlanningTools-data/settings.json",
                 "x/TrainPlanningTools-data/error.log", "cif_saved_as.txt", "deep/x/CIF.TXT",
                 "rstools/statspack/real_trains.csv", "rstools/timetable/deep/list.csv", "old/cwn.xls",
                 "deep/pack.XLSB", "print.doc", "x/y/PRINT.DOC", "a/b/c/plan.Xml", "list.xlsx.csv",
                 "x.cif.gz", "deep/progress.json", "a.xls", "b.XLSB", "c.doc", "live/ticks.JSON", "plan.ods",
                 "notes.odt", "print.rtf", "brief.pptx", "old.ppt", "data.7z", "data.rar", "mail.msg", "mail.eml",
                 "list.tsv", "rstools/statspack/other.json", "rstools/timetable/real.json.gz",
                 "livefeed/trust-2026-12-12.jsonl", "x/feed.NDJSON", "TPS_Data.tar.bz2", "x.tar", "y.tgz",
                 "network-model.gpkg", "great-britain-latest.osm.pbf", "livefeed/trust-2026-12-12.jsonl.gz",
                 "crew/13-12-2026_LTP_SNGX_Routes_15-12-2026.docx", "crew/13-12-2026_LTP_SNGX.PDF",
                 "Compendiums/D006 compendium.docx", "Compendiums/Taxi times .xlsx", "x/crew_rules/full_berth.csv",
                 "crew_rules/notes.md", "TrainPlanningTools-data/crew_rules/prep.csv",
                 "rules/Template.DOTX", "a/b/old.dot", "wiki/Signalling table.html", "x/page.HTM",
                 "model/NWR_TrackCentreLines.shp", "model/NWR_TrackCentreLines.SHX", "model/x.dbf", "model/x.prj",
                 "old.mdb", "x/y.accdb", "live.sqlite3", "cache.db"):
        assert ignored(path), path
    for path in ("rstools/statspack/fleet_default.csv", "rstools/timetable/template.xlsx",
                 "tests/fixtures/synthetic_cwn.xls", "tests/fixtures/synthetic_cwn_full.xls",
                 "packaging/TrainPlanningTools.spec", "README.md",
                 "requirements.txt", "packaging/build-requirements.txt", "rstools/assets/THIRD_PARTY_NOTICES.txt",
                 "rstools/timetable/tiplocs.csv", "rstools/berthing/berth_locations_default.csv",
                 "rstools/statspack/stabling_default.csv", "rstools/timetable/section4_builtin.json.gz",
                 "rstools/timetable/section4_builtin.info.json", "rstools/trackmap/map_names_default.csv",
                 "rstools/trackmap/map_fixes.csv",
                 "rstools/statspack/layout.json", "rstools/berthing/default_layout.json.gz",
                 "rstools/livefeed/signalling_shared.json.gz"):
        assert not ignored(path), path


def test_every_built_in_data_file_is_in_the_repository():
    """The app's own tables and assets (data files under rstools/) are all tracked by git: an ignore rule must
    never leave one out of the build (as happened to the built-in stabling locations list)."""
    import shutil
    import subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if shutil.which("git") is None or not os.path.exists(os.path.join(root, ".git")):    # (a worktree's .git is a file)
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


def test_a_rule_set_is_the_same_bytes_each_time_it_is_written(tmp_path):
    """The gzip header held the temporary file's name and the time, so rebuilding the built-in rules from the same
    PDFs never gave the same file (audit 4)."""
    from rstools import rules
    first, second = tmp_path / "a.json.gz", tmp_path / "b.json.gz"
    rules._write_gz(str(first), {"a": [1, "é"]})
    rules._write_gz(str(second), {"a": [1, "é"]})
    assert first.read_bytes() == second.read_bytes() and b"tpt" not in first.read_bytes()[:40]
    with gzip.open(first, "rt", encoding="utf-8") as fh:
        assert json.load(fh) == {"a": [1, "é"]}


ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"      # (a Zstandard frame keeps no file name or time: rstools.zfile)


def _no_name_or_time(data: bytes) -> bool:
    """A gzip header with no file name, comment or extra field (FLG 0) and no time (MTIME 0), or Zstandard."""
    if data[:4] == ZSTD_MAGIC:
        return True
    return data[:3] == b"\x1f\x8b\x08" and data[3] == 0 and data[4:8] == b"\0\0\0\0"


def _unpacked(data: bytes) -> bytes:
    if data[:4] == ZSTD_MAGIC:
        from compression import zstd
        return zstd.decompress(data)
    return gzip.decompress(data)


def _write_service_codes(path):
    from rstools.livefeed.servicecodes import Service, save
    save({"12345678": Service("12345678", "Brighton - Victoria", "GX", "1")}, path)


def _write_crs(path):
    from rstools.statspack.loadings import write_crs
    write_crs({"BTN": ["BRGHTN"], "VIC": ["VICTRIC", "VICTRIE"]}, path)


def _write_stations(path):
    from rstools.network.stations import write
    write({"BRGHTN": ("Brighton", 531000.0, 105000.0)}, path)


def _write_layout(path, monkeypatch=None):
    from types import SimpleNamespace
    from rstools.berthing import layout, mapping
    monkeypatch.setattr(mapping, "load", lambda *a, **k: {})
    monkeypatch.setattr(layout, "read_chart", lambda chart, mapped: SimpleNamespace(sheets=[]))
    monkeypatch.setattr(layout, "to_dict", lambda lay: {"sheets": []})
    layout.save_default("CHART.xlsx", path)


@pytest.mark.parametrize("write", [_write_service_codes, _write_crs, _write_stations, _write_layout])
def test_built_in_data_files_are_the_same_bytes_each_time_with_no_name_or_time(write, tmp_path, monkeypatch):
    """Overhaul: the service codes and CRS writers kept the random temporary file's name in the gzip header (the
    shipped service_codes.json.gz carried '~tpt....tmp'); the station places and berthing layout kept the name and
    the time and were not saved safely. Each writes as rules._write_gz does: the same data, the same bytes."""
    first, second = str(tmp_path / "one.json.gz"), str(tmp_path / "other.json.gz")
    for path in (first, second):
        if write is _write_layout:
            write(path, monkeypatch)
        else:
            write(path)
    with open(first, "rb") as fh:
        data = fh.read()
    with open(second, "rb") as fh:
        assert fh.read() == data
    assert _no_name_or_time(data), data[:40]
    assert json.loads(_unpacked(data))
    assert sorted(os.listdir(tmp_path)) == ["one.json.gz", "other.json.gz"]        # (no temporary file left)


@pytest.mark.parametrize("rel", ["rstools/livefeed/service_codes.json.gz", "rstools/statspack/crs.json.gz",
                                 "rstools/network/stations.json.zst", "rstools/berthing/default_layout.json.gz"])
def test_the_shipped_data_files_of_those_writers_hold_no_name_or_time(rel):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, rel), "rb") as fh:
        assert _no_name_or_time(fh.read(16))
