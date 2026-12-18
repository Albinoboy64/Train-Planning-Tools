"""Help > Make the STP macro workbook... (tpt_qt/stpmacro_ui.py): the window makes the workbook on a helper thread
and says how it went. The build itself is rstools.stpmacro's (tests/test_stpmacro.py); here it is stood in for."""
from __future__ import annotations

import os
import threading

import pytest

pytest.importorskip("PySide6")

from rstools import stpmacro  # noqa: E402
from tpt_qt import stpmacro_ui, workers  # noqa: E402


@pytest.fixture
def window(main_window, monkeypatch):
    monkeypatch.setattr("tpt_qt.winhost.open_path", lambda p: "")
    return main_window(show=False)


def test_the_window_says_why_the_workbook_was_not_made(window, qtbot, monkeypatch, tmp_path):
    def fails(out_dir, *a, **k):
        raise stpmacro.MacroError(stpmacro.NO_EXCEL)
    monkeypatch.setattr(stpmacro, "build", fails)
    win = stpmacro_ui.make_macro(window, str(tmp_path))
    qtbot.waitExposed(win)
    win.make_button.click()
    qtbot.waitUntil(lambda: win.make_button.isEnabled(), timeout=10_000)
    assert win.state.text() == stpmacro.NO_EXCEL and not win.folder_button.isEnabled()
    win.close()
    workers.wait()


def test_the_window_names_the_workbook_it_made(window, qtbot, monkeypatch, tmp_path):
    seen = {}
    made = tmp_path / "STP macros.xlsm"

    def builds(out_dir, *a, **k):
        seen["thread"] = threading.current_thread().name
        made.write_bytes(b"")
        return str(made)
    monkeypatch.setattr(stpmacro, "build", builds)
    win = stpmacro_ui.make_macro(window, str(tmp_path))
    qtbot.waitExposed(win)
    win.make_button.click()
    qtbot.waitUntil(lambda: win.folder_button.isEnabled(), timeout=10_000)
    assert seen["thread"] == "tpt-stp-macro" and os.path.basename(str(made)) in win.state.text()
    win.close()
    workers.wait()
