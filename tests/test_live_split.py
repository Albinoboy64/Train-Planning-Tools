"""The Live View tab split up (IMP-02): which trains are listed, the confirmations' wording and 'Refresh when a file
is saved' are decided without a window, and the tab keeps every name it had (synthetic data only)."""
import os
import subprocess
import sys
from types import SimpleNamespace as NS

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def test_live_listing_and_watching_need_no_window():
    code = ("import sys; import rstools.live.specs, rstools.live.listing, rstools.live.watch; "
            "bad = [m for m in sys.modules if m == 'tkinter' or m.startswith('tkinter.')]; assert not bad, bad")
    subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=True)


def _items():
    from rstools.live.model import ADDED, CHANGED, PAIRED, SAME
    return [NS(key="1", state=CHANGED, group="Weekday", label="1A01 Brighton", status="Time changed"),
            NS(key="2", state=SAME, group="Weekday", label="1A02 Victoria", status=""),
            NS(key="3", state=ADDED, group="Saturday", label="2B03 Horsham", status="New train"),
            NS(key="4", state=PAIRED, group="Saturday", label="2B04 Dorking", status="Paired")]


def test_which_trains_are_listed():
    from rstools.live.listing import visible
    items = _items()

    def keys(name, search="", fresh=(), confirmed=(), reopened=()):
        return [it.key for it in visible(items, name, search, set(fresh), dict.fromkeys(confirmed, "f"),
                                         set(reopened))]
    assert keys("Differences only") == ["1", "3"]
    assert keys("All") == ["1", "2", "3", "4"]
    assert keys("Paired (check by eye)") == ["4"]
    assert keys("All", search="  saturday ") == ["3", "4"]                 # group, name and status, any case
    assert keys("All", search="time") == ["1"]
    assert keys("Updated by the last refresh", fresh=["2"]) == ["2"]
    assert keys("Confirmed", confirmed=["1", "4"]) == ["1", "4"]
    assert keys("Not yet confirmed", confirmed=["1", "4"]) == ["2", "3"]
    assert keys("Changed since confirmed", reopened=["3"]) == ["3"]


def test_confirmation_marks_and_progress():
    from rstools.live.listing import progress_text, tick
    from rstools.live.specs import TICK
    assert tick("1", {"1": "f"}, set()) == TICK and tick("2", {}, {"2"}) == "!" and tick("3", {}, set()) == ""
    assert progress_text([], {"1": "f"}, set()) == ""
    assert progress_text(["1", "2", "3"], {"1": "f", "9": "f"}, set()) == "1 of 3 confirmed"   # only those shown
    assert progress_text(["1", "2"], {}, {"2"}) == "0 of 2 confirmed; 1 changed since confirmed (!)"


def test_a_saved_file_is_compared_again_once_it_stops_changing(tmp_path):
    from rstools.live.watch import read_stamps, settled, stamp
    f = tmp_path / "plan.xlsx"
    f.write_bytes(b"one")
    before = {str(f): stamp(str(f))}
    assert settled(before, read_stamps([str(f)]), None) == (False, None)        # unchanged: nothing to do
    os.utime(f, (1_000_000, 1_000_000))
    f.write_bytes(b"one two")
    now = read_stamps([str(f)])
    due, pending = settled(before, now, None)
    assert not due and pending                                    # changed: wait for the save to finish
    assert settled(before, now, pending) == (True, None)          # the same at the next look: compare again
    f.write_bytes(b"one two three")
    later = read_stamps([str(f)])
    assert settled(before, later, pending)[0] is False            # still being written: wait again
    gone = {str(f): None}
    p2 = settled(before, gone, None)[1]
    assert settled(before, gone, p2) == (False, p2)               # a file that cannot be read is never compared
    assert read_stamps([str(tmp_path / "missing.xlsx")]) == {str(tmp_path / "missing.xlsx"): None}


def test_the_live_tab_keeps_its_names():
    pytest.importorskip("tkinter")
    from rstools.live import gui_tab
    for name in ("LiveTab", "FILES", "FILTERS", "LIST_BATCH", "MAX_LIST", "TITLE", "READY", "messagebox",
                 "filedialog"):
        assert hasattr(gui_tab, name), name
    for method in ("run", "_poll", "_visible", "_fill_list", "step", "toggle_confirmed", "init_steps",
                   "_build_steps", "retheme", "_list_menu", "_compare_on_map", "_watch_files", "_stamps_read",
                   "save_progress", "export"):
        assert callable(getattr(gui_tab.LiveTab, method)), method
