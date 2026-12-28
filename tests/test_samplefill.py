"""Try it with sample files (stage 12): every sample file named is in the built-in set, every task and box named is
one its page has, and the files are unpacked once into the data folder's Sample files folder."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools import samplefill as F


def test_every_sample_named_is_in_the_built_in_set():
    from rstools.checkpc import samples
    inputs = set(samples.load()["inputs"])
    named = {n for tool in F.SAMPLES.values() for boxes in tool.values() for names in boxes.values() for n in names}
    named -= {n for n in named if any(i.startswith(n + "/") for i in inputs)}          # (a folder of the set)
    assert named and named <= inputs, sorted(named - inputs)


def test_every_task_and_box_named_is_one_the_page_has():
    from cwn_compare import stock_specs
    from rstools.sidebyside import specs
    from rstools.statspack import choices as sp
    from rstools.timetable import choices as tt
    stock_modes = {m for m, _t in stock_specs.STOCK_TASKS}
    for mode, boxes in F.SAMPLES["stock"].items():
        mode, _colon, layout = mode.partition(":")                       # (a layout with its own files)
        assert mode in stock_modes and layout in ("", "own"), mode
        for box in boxes:
            if box.startswith("berth:"):
                assert int(box[6:]) < len(stock_specs.BERTH_MODES[mode][1]), (mode, box)
            else:
                assert box in ("original", "updated", "util") or (mode, box) == ("station", "earlier"), box
    for mode, boxes in F.SAMPLES["stats"].items():
        assert set(boxes) <= {k for k, _l in sp.FILES[mode]}, mode
    for mode, boxes in F.SAMPLES["live"].items():
        assert set(boxes) <= {k for k, *_r in specs.FILES[mode]}, mode
    timing = {f"{p}_{k}" for p, rows in (("s4", tt.S4_BOXES), ("as", tt.ASSOC_BOXES), ("tv", tt.TOVR_BOXES),
                                         ("cs", tt.CS_BOXES), ("cc", tt.CC_BOXES), ("cr", tt.CR_BOXES),
                                         ("rb", tt.RB_BOXES), ("wk", tt.WK_BOXES), ("rs", tt.RS_BOXES),
                                         ("kr", tt.KR_BOXES), ("ck", tt.CK_BOXES), ("nr", tt.NR_BOXES))
              for k, *_r in rows} | {"dl_xml", "a", "b"}
    modes = set(tt.MODE_TEXT) | {tt.S4, tt.ASSOC, tt.TOVR, tt.CHANGES, tt.CHECK, tt.CROWDING, tt.ROBUST, tt.WORK,
                                 tt.RSID, tt.RELIEFS, tt.CREWCHECK, tt.SCHED}
    for mode, boxes in F.SAMPLES["timing"].items():
        assert mode in modes and set(boxes) <= timing, mode
        assert set(boxes) <= {"a", "b"} or mode not in tt.MODE_TEXT, mode


def test_the_samples_are_unpacked_once_and_a_task_gets_its_files(tmp_path, monkeypatch):
    monkeypatch.setattr("rstools.branding.settings_dir", lambda: str(tmp_path))
    where = F.unpacked()
    assert where == str(tmp_path / "Sample files") and os.path.isfile(os.path.join(where, "cs", "old.xml"))
    mine = os.path.join(where, "a.xlsx")
    with open(mine, "wb") as fh:
        fh.write(b"opened by the planner")
    F.unpacked()
    with open(mine, "rb") as fh:
        assert fh.read() == b"opened by the planner"            # (a file there is left alone)
    got = F.files_for("stats", "plans", where)
    assert got["xml_b"] == os.path.join(where, "sp.xml") and set(got) == {"xml_a", "trent_a", "xml_b", "trent_b"}
    assert F.files_for("timing", "changesum", where)["cs_new"] == os.path.join(where, "cs", "new.xml")
    assert F.has("trackmap", "") and F.has("stock", "compare") and not F.has("stock", "cumulative")
    assert not F.has("nothing", "x")


def test_the_stats_packs_sample_days_are_the_ones_its_sample_files_have(tmp_path, monkeypatch):
    """5.0.36 (UXT-6): the page ticks STATS_DAYS with the sample files, so every one of them must have those days."""
    from rstools.statspack import choices as sp
    monkeypatch.setattr("rstools.branding.settings_dir", lambda: str(tmp_path))
    where, days = F.unpacked(), {int(d) for d in F.STATS_DAYS}
    for mode in F.SAMPLES["stats"]:
        files = F.files_for("stats", mode, where)
        for path in {p for paths in sp.box_paths(mode, files, "trent") for p in paths}:
            assert sp.read_trents([[path]])[1] == days, path
        for path in sp.box_paths(mode, files, "xml"):
            _unit, _g, _s, _start, trains, _places = sp.read_xmls([path])
            assert _unit == trains == days, path


def test_a_comparisons_samples_are_two_different_files():
    """UXW-2 and UXT-7: both sides had the same file, so Side by side refused them and a report found no difference."""
    two = 0
    for tool, by_mode in F.SAMPLES.items():
        for mode, boxes in by_mode.items():
            for one, other in (("a", "b"), ("xa", "xb"), ("ta", "tb"), ("xml_a", "xml_b"), ("trent_a", "trent_b"),
                               ("original", "updated")):
                if one in boxes and other in boxes:
                    two += 1
                    assert not set(boxes[one]) & set(boxes[other]), (tool, mode)
    assert two > 15


def test_no_sample_xml_has_parts_the_app_says_it_does_not_read(tmp_path, monkeypatch):
    """Until 5.0.86 the made-up XMLs held their unit diagrams in a part Attune's own never have, so nearly every
    task tried with the samples said *berth.xml has parts this version does not read*."""
    from rstools import attune_xml, formats
    monkeypatch.setattr(F, "folder", lambda: str(tmp_path))
    where = F.unpacked()
    paths = [os.path.join(d, n) for d, _s, names in os.walk(where) for n in names if n.endswith(".xml")]
    formats.take()
    for path in paths:
        list(attune_xml.records(path))
    assert len(paths) > 5 and formats.take() == []
