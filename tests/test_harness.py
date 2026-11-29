"""The test set-up itself (tests/conftest.py): no test reaches the network, sees another test's data folder, home,
Downloads or temporary files, or inherits a window setting from a test before it."""
import os
import tempfile
import urllib.error
import urllib.request

import pytest

_SEEN: list = []


def test_the_network_is_blocked():
    from rstools import updater
    with pytest.raises(urllib.error.URLError, match="blocked"):
        urllib.request.urlopen("https://api.github.com/", timeout=1)
    with pytest.raises(updater.UpdateError):
        updater.latest_release()                                     # what the window's start-up check calls


@pytest.mark.parametrize("run", [1, 2])
def test_each_test_has_its_own_folders(run, tmp_path_factory):
    from rstools import branding, fsutil
    base = str(tmp_path_factory.getbasetemp())
    folders = [branding.settings_dir(), os.path.expanduser("~"), fsutil.downloads_dir(), tempfile.mkdtemp()]
    assert all(os.path.abspath(f).startswith(base) for f in folders), folders
    assert not os.listdir(fsutil.downloads_dir())
    for earlier in _SEEN:
        assert not set(earlier) & set(folders), (earlier, folders)   # nothing shared with the other run
    _SEEN.append(folders)


@pytest.mark.parametrize("run", [1, 2])
def test_window_settings_do_not_carry_over(run, tk_root):
    from rstools import theme
    assert theme.COMPACT["on"] is False and theme.CURRENT == {}
    assert float(tk_root.tk.call("tk", "scaling")) < 2.5             # not the value an earlier run left
    theme.COMPACT["on"] = True
    theme.CURRENT["bg"] = "#000000"
    tk_root.tk.call("tk", "scaling", 3.0)                            # (as the app does on a 300% display)
