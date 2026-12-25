"""Settings: one default output folder, one shared list of other operators' files, the tool used last, and settings
saved by an earlier version read back."""
import json

from cwn_compare.options import Options


def _load(tmp_path, d):
    p = tmp_path / "settings.json"
    p.write_text(json.dumps(d), encoding="utf-8")
    return Options.load(str(p))


def test_new_settings_are_read_as_they_are(tmp_path):
    o = _load(tmp_path, {"output_dir": "C:/stock", "output_root": "", "other_files": ["C:/x/d.xml"],
                         "last_tool": "timing"})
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
