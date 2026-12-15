"""A user's walk through the window, automated: every tool and every task on it, every menu action, the Settings
pages, the smaller windows, the theme and text size, with file dialogs and message boxes answered at once. Any
error, a window left open behind, or a control with no name for screen readers fails it. Synthetic settings only;
skipped where PySide6 is not installed."""
import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QInputDialog, QMessageBox,  # noqa: E402
                               QWidget)

from cwn_compare.options import Options  # noqa: E402
from tpt_qt import app as qt_app, menus, shell  # noqa: E402


@pytest.fixture
def window(qtbot, monkeypatch):
    qt_app.make_app()
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.No))
    for name in ("getOpenFileName", "getSaveFileName"):
        monkeypatch.setattr(QFileDialog, name, staticmethod(lambda *a, **k: ("", "")))
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", staticmethod(lambda *a, **k: ([], "")))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: ""))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("", False)))
    monkeypatch.setattr("tpt_qt.winhost.open_path", lambda p: "")
    monkeypatch.setattr("tpt_qt.dialogs.open_url", lambda url: None)
    w = shell.MainWindow(Options(), save_settings=False)
    monkeypatch.setattr(w.host, "recent", lambda paths: True)
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    return w


def _actions(items, out=None):
    out = [] if out is None else out
    for item in items:
        if item.children:
            _actions(item.children, out)
        elif item.action and item.enabled:
            out.append((item.action, item.data))
    return out


def test_every_tool_and_every_task_opens(window, qtbot):
    """Each tool shows, and each of its tasks is chosen in turn (the task list, as a click would), with the page
    laid out and nothing raised."""
    for key, name, _ready in shell.TOOLS:
        window.show_tool(key)
        qtbot.wait(10)  # (fixed wait: lets the queued events run; nothing to wait for)
        page = window.current_page()
        assert page is not None and window.current_tool() == key, name
        box = getattr(page, "task_box", None)
        if box is None:
            continue
        for i in range(box.count()):
            mode = box.itemData(i, 0x0100)
            if not mode:
                continue                                       # a group's heading
            box.setCurrentIndex(i)
            box.activated.emit(i)
            qtbot.wait(5)  # (fixed wait: lets the queued events run; nothing to wait for)
            assert page.mode() == mode, (name, mode)


def test_every_menu_action_and_shortcut_runs(window, qtbot):
    """Every item on every menu (Settings, Saved settings, Recent outputs, Help) and every shortcut's action does
    its work without an error; the windows they open are closed again."""
    window.opts.recent_outputs = []
    done = set()
    items = (window.settings_items() + window.saved_items() + window.outputs_items() + menus.help_menu())
    for action, data in _actions(items) + [(a, d) for _k, a, d, _w in menus.SHORTCUTS]:
        if (action, str(data)) in done or action in ("run", "stop"):
            continue
        done.add((action, str(data)))
        window.do(action, data)
        qtbot.wait(5)  # (fixed wait: lets the queued events run; nothing to wait for)
        for w in QApplication.topLevelWidgets():
            if isinstance(w, QDialog) and w.isVisible():
                w.close()
    assert len(done) > 30


def test_each_tools_run_button_says_what_is_missing_and_leaves_nothing_running(window, qtbot):
    """Run with nothing chosen, on every tool: a plain message (never an error), and no run left going."""
    for key, name, _ready in shell.TOOLS:
        window.show_tool(key)
        page = window.current_page()
        if hasattr(page, "run"):
            page.run()
            qtbot.wait(20)  # (fixed wait: a run that must not start has no signal to wait for)
            assert not getattr(page, "running", False), name


def test_the_theme_and_text_size_change_everywhere_and_back(window, qtbot):
    for key, _name, _ready in shell.TOOLS:
        window.page(key)
    for mode in ("dark", "contrast", "light", "system"):
        window.set_theme(mode)
        qtbot.wait(5)  # (fixed wait: lets the queued events run; nothing to wait for)
    for size in ("xlarge", "small", "normal"):
        window.set_text_size(size)
        qtbot.wait(5)  # (fixed wait: lets the queued events run; nothing to wait for)
    assert window.opts.theme == "system" and window.opts.text_size == "normal"


def test_every_settings_page_and_small_window_opens_and_closes(window, qtbot):
    from tpt_qt import dialogs
    from tpt_qt.settings_window import PAGES, open_settings
    win = open_settings(window, "General")
    for page in PAGES:
        win.show_page(page)
        qtbot.wait(5)  # (fixed wait: lets the queued events run; nothing to wait for)
    win.close()
    for opener in (dialogs.about, dialogs.shortcuts, dialogs.licences, dialogs.guide_window):
        dlg = opener(window)
        qtbot.waitExposed(dlg)
        dlg.close()
    qtbot.wait(20)                                              # (fixed wait: the closed windows' last events run)
    left = [w for w in QApplication.topLevelWidgets() if isinstance(w, QDialog) and w.isVisible()]
    assert left == []


def test_no_control_on_any_page_is_without_a_name(window):
    """After every tool is built and every task shown once, every button and input has a name Narrator reads."""
    from PySide6.QtWidgets import QAbstractButton, QComboBox, QLabel, QLineEdit
    for key, _name, _ready in shell.TOOLS:
        page = window.page(key)
        box = getattr(page, "task_box", None)
        for i in range(box.count() if box is not None else 0):
            if box.itemData(i, 0x0100):
                box.setCurrentIndex(i)
                box.activated.emit(i)
    unnamed = [w for w in window.findChildren(QWidget)
               if isinstance(w, (QAbstractButton, QLineEdit, QComboBox)) and w.isVisibleTo(window)
               and not (w.accessibleName() or getattr(w, "text", lambda: "")())
               and not isinstance(w.parentWidget(), QComboBox)]
    unnamed = [w for w in unnamed if not isinstance(w, QLabel)]
    assert [f"{type(w).__name__} in {type(w.parentWidget()).__name__}" for w in unnamed] == []
