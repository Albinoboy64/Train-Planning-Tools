"""packaging/qt_snapshots.py's comparison of two sets of window pictures, and the data folder a check script's
process is given. Made-up pictures only: the window itself is not opened."""
import os
import sys

import checkstore
import pytest
import qt_snapshots
import run_tests


def _picture(path, dots=()):
    image = pytest.importorskip("PIL.Image").new("RGB", (40, 30), (250, 250, 250))
    for xy in dots:
        image.putpixel(xy, (0, 0, 0))
    image.save(path)


def test_two_sets_of_window_pictures_are_compared_whatever_their_labels(tmp_path, capsys):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    for name in ("light-1x-about", "dark-1_5x-tool-stats"):
        _picture(a / f"before-{name}.png")
    _picture(b / "after-the-fix-light-1x-about.png")
    _picture(b / "after-the-fix-dark-1_5x-tool-stats.png", dots=[(1, 1), (2, 1)])
    assert sorted(qt_snapshots.pictures_in(str(b))) == ["dark-1_5x-tool-stats", "light-1x-about"]
    assert qt_snapshots.main(["compare", str(a), str(b)]) == 1
    said = capsys.readouterr().out
    assert "dark-1_5x-tool-stats: differs, 0.1667% of its pixels changed" in said
    assert "1 of 2 pictures the same" in said
    assert qt_snapshots.main(["compare", str(a), str(b), "--threshold", "0.01"]) == 0


@pytest.mark.skipif(sys.platform != "win32", reason="run_hidden's desktop is Windows' own")
def test_a_hidden_run_with_its_own_home_never_uses_a_shared_data_folder(tmp_path, monkeypatch):
    """Window pictures taken with TPT_DATA_DIR set all wrote to one error log (found on 23 Dec 2026)."""
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "shared"))
    out = tmp_path / "said.txt"
    code = ("import os, sys; open(sys.argv[1], 'w').write(repr((os.environ.get('TPT_DATA_DIR'), "
            "os.environ['LOCALAPPDATA'] == os.environ['APPDATA'])))")
    assert run_tests.run_hidden([sys.executable, "-c", code, str(out)], home="tpt_test_") == 0
    assert out.read_text() == "(None, True)"
    assert os.environ["TPT_DATA_DIR"] == str(tmp_path / "shared")
    with checkstore.private_data(str(tmp_path)):
        assert "TPT_DATA_DIR" not in os.environ
    assert os.environ["TPT_DATA_DIR"] == str(tmp_path / "shared")


def test_a_failed_test_is_kept_with_the_order_that_showed_it():
    import conftest

    class Report:
        nodeid, when, longreprtext = "tests/test_a.py::test_b", "call", "E  assert 1 == 2"
        sections = [("Captured stdout call", "said this")]
    text = conftest.failures_text({"failed": [Report()], "passed": [object()]}, "42", "2026-12-23 12:00")
    assert text.startswith("==== 2026-12-23 12:00, --randomly-seed=42, 1 failed\n---- tests/test_a.py::test_b (call)")
    assert "assert 1 == 2" in text and "said this" in text
    assert conftest.failures_text({"passed": [object()]}, "42", "now") == ""
