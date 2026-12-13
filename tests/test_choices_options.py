"""4.37 settings: one default output folder, one shared list of other operators' files, the tool used last, and
how settings saved by older versions move across to them."""
import json

from cwn_compare.options import Options
from cwn_compare.stock_specs import OTHER_ROW


def _load(tmp_path, d):
    p = tmp_path / "settings.json"
    p.write_text(json.dumps(d), encoding="utf-8")
    return Options.load(str(p))


def test_old_settings_move_to_the_shared_folder_list_and_tool(tmp_path):
    mode, at = next(iter(OTHER_ROW.items()))
    row = [""] * (at + 1)
    row[at] = "C:/x/a.vpt; C:/x/b.xml"
    o = _load(tmp_path, {"output_dir": "C:/out", "trackmap_others": ["C:/x/c.xml"], "book_merge": "C:/x/a.vpt",
                         "berth_files": {mode: row}, "last_tab": 9})
    assert (o.output_root, o.output_dir) == ("C:/out", "")       # Stock's folder was the one every tool used
    assert o.other_files == ["C:/x/c.xml", "C:/x/a.vpt", "C:/x/b.xml"]   # each file once, in the order found
    assert o.last_tool == "trackmap"


def test_new_settings_are_read_as_they_are(tmp_path):
    o = _load(tmp_path, {"output_dir": "C:/stock", "output_root": "", "other_files": ["C:/x/d.xml"],
                         "trackmap_others": ["C:/x/c.xml"], "last_tool": "timing", "last_tab": 9})
    assert (o.output_root, o.output_dir) == ("", "C:/stock")
    assert o.other_files == ["C:/x/d.xml"] and o.last_tool == "timing"


def test_a_page_folder_overrides_the_default_and_blank_falls_back():
    o = Options(output_root="C:/all")
    assert o.save_folder("C:/mine ") == "C:/mine"
    assert o.save_folder("") == o.save_folder("  ") == "C:/all"
    assert Options().save_folder("") == ""                       # blank everywhere: Downloads (fsutil)


def test_damaged_other_files_are_cleaned(tmp_path):
    o = _load(tmp_path, {"other_files": ["C:/a.xml", 3, "", "C:/a.xml", None, "C:/b.vpt"]})
    assert o.other_files == ["C:/a.xml", "C:/b.vpt"]
