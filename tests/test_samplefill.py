"""Try it with sample files (stage 12): every sample file named is in the built-in set, every task and box named is
one its page has, and the files are unpacked once into the data folder's Sample files folder."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools import samplefill as F  # noqa: E402


def test_every_sample_named_is_in_the_built_in_set():
    from rstools.checkpc import samples
    inputs = set(samples.load()["inputs"])
    named = {n for tool in F.SAMPLES.values() for boxes in tool.values() for names in boxes.values() for n in names}
    assert named and named <= inputs, sorted(named - inputs)


def test_every_task_and_box_named_is_one_the_page_has():
    from cwn_compare import stock_specs
    from rstools.live import specs
    from rstools.statspack import choices as sp
    from rstools.timetable import choices as tt
    stock_modes = {m for m, _t in stock_specs.STOCK_TASKS}
    for mode, boxes in F.SAMPLES["stock"].items():
        assert mode in stock_modes, mode
        for box in boxes:
            if box.startswith("berth:"):
                assert int(box[6:]) < len(stock_specs.BERTH_MODES[mode][1]), (mode, box)
            else:
                assert box in ("original", "updated"), box
    for mode, boxes in F.SAMPLES["stats"].items():
        assert set(boxes) <= {k for k, _l in sp.FILES[mode]}, mode
    for mode, boxes in F.SAMPLES["live"].items():
        assert set(boxes) <= {k for k, *_r in specs.FILES[mode]}, mode
    timing = {f"{p}_{k}" for p, rows in (("s4", tt.S4_BOXES), ("as", tt.ASSOC_BOXES), ("tv", tt.TOVR_BOXES),
                                         ("cs", tt.CS_BOXES), ("cc", tt.CC_BOXES), ("cr", tt.CR_BOXES),
                                         ("rb", tt.RB_BOXES)) for k, *_r in rows} | {"dl_xml", "a", "b"}
    modes = set(tt.MODE_TEXT) | {tt.S4, tt.ASSOC, tt.TOVR, tt.CHANGES, tt.CHECK, tt.CROWDING, tt.ROBUST}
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
    assert F.has("trackmap", "") and F.has("stock", "compare") and not F.has("stock", "batch")
    assert not F.has("nothing", "x")
