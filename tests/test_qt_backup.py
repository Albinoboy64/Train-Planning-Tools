"""Backups in the window (tpt_qt/backup_ui.py, Settings > General > Backups): the day's backup made once a folder
is chosen, a failure written to the error log once, and Restore from a backup... bringing back the parts ticked."""
from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox  # noqa: E402

from cwn_compare.options import Options  # noqa: E402
from rstools import backup, errorlog  # noqa: E402
from tpt_qt import app as qt_app, backup_ui, shell, workers  # noqa: E402


@pytest.fixture
def window(qtbot):
    qt_app.make_app()
    w = shell.MainWindow(Options(), save_settings=False)
    qtbot.addWidget(w)
    return w


def test_the_days_backup_is_made_once_and_a_failure_logged_once(window, qtbot, tmp_path, monkeypatch):
    watch = window.backup_watch
    watch.start()
    assert not watch.timer.isActive()                          # (no folder: no backups)
    window.opts.backup_folder = str(tmp_path)
    watch.check()
    qtbot.waitUntil(lambda: not watch.busy, timeout=10000)
    assert len(backup.backups(str(tmp_path))) == 1 and watch.problem == ""
    watch.check()
    assert not watch.busy                                       # (made today already)
    logged = []
    monkeypatch.setattr(errorlog, "write", lambda text: logged.append(text) or "")
    window.opts.backup_folder = str(tmp_path / "gone")
    for _ in range(2):
        watch.check()
        qtbot.waitUntil(lambda: not watch.busy, timeout=10000)
    assert "could not be found" in watch.problem and len(logged) == 1
    assert logged[0].startswith("Warning: Today's backup was not made.")
    watch.stop()
    workers.wait()


def test_restore_brings_back_the_parts_ticked(window, tmp_path, monkeypatch):
    path = tmp_path / "Train Planning Tools backup 2026-12-16.zip"
    path.write_bytes(b"")
    got = backup.Contents(str(path), "2026-12-16", {"Settings and lists": ["settings.json"],
                                                    "Running record": ["hsp-cache/running-2026-12.json.gz"]})
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(path), "")))
    monkeypatch.setattr(backup, "read", lambda p: got)
    done = []
    monkeypatch.setattr(backup, "restore", lambda g, parts: done.append(parts) or 1)

    def choose(dialog):
        assert [t.text() for t in dialog.ticks] == ["Settings and lists (1 file)", "Running record (1 file)"]
        dialog.ticks[1].setChecked(False)
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(backup_ui.RestoreDialog, "exec", choose)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a: QMessageBox.StandardButton.No))
    window.save_settings = True
    assert backup_ui.restore_dialog(window) == 1
    assert done == [["Settings and lists"]] and window.save_settings is False
