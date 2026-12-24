"""Backups in the window (tpt_qt/backup_ui.py, Settings > General > Backups): the day's backup made once a folder
is chosen, a failure written to the error log once, and Restore from a backup... bringing back the parts ticked."""
from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox

from rstools import backup, errorlog
from tpt_qt import backup_ui, workers


@pytest.fixture
def window(main_window):
    return main_window(show=False)


def test_the_days_backup_is_made_once_and_a_failure_logged_once(window, qtbot, tmp_path, monkeypatch):
    watch = window.backup_watch
    said: list = []
    monkeypatch.setattr(watch, "_show_on_live", said.append)        # (what the open maps would be told)
    watch.start()
    assert not watch.timer.isActive()                          # (no folder: no backups)
    window.opts.backup_folder = str(tmp_path)
    watch.check()
    qtbot.waitUntil(lambda: not watch.busy, timeout=10000)
    assert len(backup.backups(str(tmp_path))) == 1 and said == []
    watch.check()
    assert not watch.busy                                       # (made today already)
    logged = []
    monkeypatch.setattr(errorlog, "write", lambda text: logged.append(text) or "")
    window.opts.backup_folder = str(tmp_path / "gone")
    for _ in range(2):
        watch.check()
        qtbot.waitUntil(lambda: not watch.busy, timeout=10000)
    assert len(said) == 2 and "could not be found" in said[-1] and len(logged) == 1
    assert logged[0].startswith("Warning: Today's backup was not made.")
    assert "could not be found" in window.banner.text.text()       # (UXD-8: where the planner sees it)
    assert window.banner.action.text() == "Open Settings..."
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


def test_audit5_an_unexpected_error_does_not_stop_backups(window, qtbot, tmp_path, monkeypatch):
    """UI-8: an error backup.make did not expect is said plainly, and the watcher can try again."""
    monkeypatch.setattr(errorlog, "write", lambda text: "")
    monkeypatch.setattr(errorlog, "note_once", lambda where, exc: None)

    def make(folder):
        raise ValueError("ZIP does not support timestamps before 1980")
    monkeypatch.setattr(backup, "make", make)
    window.opts.backup_folder = str(tmp_path)
    watch = window.backup_watch
    said: list = []
    monkeypatch.setattr(watch, "_show_on_live", said.append)
    watch.check()
    qtbot.waitUntil(lambda: not watch.busy, timeout=10000)
    assert said == ["Today's backup was not made: An unexpected problem stopped it. The details are in the error log."]
    workers.wait()


def test_audit5_restore_says_why_in_plain_words(window, tmp_path, monkeypatch):
    """RW-7, UI-9: a damaged backup or a file that cannot be written is said plainly, with no Python wording."""
    path = tmp_path / "Train Planning Tools backup 2026-12-16.zip"
    path.write_bytes(b"")
    got = backup.Contents(str(path), "2026-12-16", {"Settings and lists": ["settings.json"]})
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(path), "")))
    monkeypatch.setattr(backup, "read", lambda p: got)
    monkeypatch.setattr(backup_ui.RestoreDialog, "exec", lambda dialog: QDialog.DialogCode.Accepted)
    said = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a: said.append(a[2])))
    for problem in (PermissionError(13, "Permission denied", "C:\\data\\settings.json"),
                    backup.BackupError("Part of the backup is damaged, so it could not all be restored.")):
        def restore(g, parts, problem=problem):
            raise problem
        monkeypatch.setattr(backup, "restore", restore)
        assert backup_ui.restore_dialog(window) == 0
    assert said[0].startswith("The backup could not be restored: Permission denied.") and "[Errno" not in said[0]
    assert said[1].startswith("Part of the backup is damaged") and said[1].endswith("ending .before-restore.")


def test_audit5_live_trains_does_not_write_over_restored_learning(monkeypatch):
    """LM-5: once Learned signalling is restored, Live trains no longer keeps its own learning over it."""
    from types import SimpleNamespace

    from tpt_qt.trackmap import live as live_feed
    monkeypatch.setattr(backup, "learning_restored", False)
    started = []
    monkeypatch.setattr(workers, "start", lambda fn, name="": started.append(fn))
    state = SimpleNamespace(signalling=SimpleNamespace(dirty=True), take_movements=lambda: [],
                            take_recording=lambda: [], take_cancels=lambda: [])
    feed = SimpleNamespace(live=state)
    live_feed.LiveFeed._keep(feed)                                       # type: ignore[arg-type]
    assert len(started) == 1                                             # (kept as usual)
    backup.learning_restored = True
    live_feed.LiveFeed._keep(feed)                                       # type: ignore[arg-type]
    assert len(started) == 1                                             # (nothing to keep over the restored file)


def test_audit5_fuzz_a_damaged_running_record_does_not_stop_the_rest_being_kept(monkeypatch):
    """Audit 5 fuzz: an error from the running record no longer ends Live's keep job before the learned signalling
    and the train describer recording are kept; it is noted once."""
    from types import SimpleNamespace

    from rstools.livefeed import recording, runrecord
    from tpt_qt.trackmap import live as live_feed
    monkeypatch.setattr(backup, "learning_restored", False)
    monkeypatch.setattr(workers, "start", lambda fn, name="": fn())
    noted, kept, heard = [], [], []
    monkeypatch.setattr(errorlog, "note_once", lambda where, exc: noted.append(where))

    def damaged(*a, **k):
        raise TypeError("a damaged month file")
    monkeypatch.setattr(runrecord, "add_ended_days", damaged)
    monkeypatch.setattr(runrecord, "add_cancels", lambda cancels: 0)
    monkeypatch.setattr(recording, "append", heard.extend)
    state = SimpleNamespace(signalling=SimpleNamespace(dirty=True, keep=lambda: kept.append(1)),
                            take_movements=lambda: [], take_recording=lambda: ["a TD message"],
                            take_cancels=lambda: [])
    live_feed.LiveFeed._keep(SimpleNamespace(live=state))               # type: ignore[arg-type]
    assert kept == [1] and heard == ["a TD message"]
    assert noted == ["The two-year running record could not be added to"]


def test_the_first_backup_is_made_at_once_and_said_and_back_up_now_makes_another(window, qtbot, tmp_path, monkeypatch):
    """UXD-8: nothing confirmed the first backup, there was no Back up now, and Settings never said one had failed."""
    from tpt_qt.settings_window import GeneralPage
    monkeypatch.setattr(errorlog, "write", lambda text: "")
    watch = window.backup_watch
    page = GeneralPage(window)
    qtbot.addWidget(page)
    assert not page.backup_button.isEnabled() and not page.undo_button.isEnabled()
    page.backup_folder.set_text(str(tmp_path))
    assert page.backup_note.text() == "Backing up..."
    qtbot.waitUntil(lambda: not watch.busy, timeout=10000)
    assert page.backup_note.text() == backup.last_text(str(tmp_path)) != ""
    assert page.backup_button.isEnabled()
    made = []
    monkeypatch.setattr(backup, "make", lambda folder: made.append(folder) or "x.zip")
    page.backup_button.click()                                  # (one of today is there: made again all the same)
    qtbot.waitUntil(lambda: bool(made) and not watch.busy, timeout=10000)

    def fails(folder):
        raise backup.BackupError("The disk is full.")
    monkeypatch.setattr(backup, "make", fails)
    page.backup_button.click()
    qtbot.waitUntil(lambda: page.backup_button.isEnabled(), timeout=10000)
    assert page.backup_note.text().startswith("Today's backup was not made. The disk is full. Last backup: ")
    assert page.backup_note.property("role") == "warn" and window.banner.isHidden()     # (said on the page already)
    watch.stop()
    workers.wait()


def test_restore_needs_a_part_ticked_and_shows_a_uk_date(window, qtbot):
    """UXD-15: Restore was live with nothing ticked, in a very small window."""
    from PySide6.QtWidgets import QLabel
    got = backup.Contents("x.zip", "2026-12-16", {"Settings and lists": ["settings.json"], "Running record": ["r"]})
    dialog = backup_ui.RestoreDialog(got, window)
    qtbot.addWidget(dialog)
    assert "The backup of 16/12/2026 holds:" in [x.text() for x in dialog.findChildren(QLabel)]
    assert dialog.ok.isEnabled() and dialog.minimumWidth() >= 480
    for tick in dialog.ticks:
        tick.setChecked(False)
    assert not dialog.ok.isEnabled()
    dialog.ticks[1].setChecked(True)
    assert dialog.ok.isEnabled()


def test_undo_the_last_restore_asks_first(window, monkeypatch):
    asked, done = [], []
    answers = [QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No]
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a: asked.append(a[2]) or answers.pop(0)))
    assert backup_ui.undo_dialog(window) == 0 and not asked       # (nothing restored)
    monkeypatch.setattr(backup, "last_restore", lambda: backup.Restored("2026-12-16", ["settings.json"], []))
    monkeypatch.setattr(backup, "undo_restore", lambda: done.append(1) or ["settings.json"])
    window.save_settings = True
    assert backup_ui.undo_dialog(window) == 0 and not done and window.save_settings
    assert backup_ui.undo_dialog(window) == 1 and done == [1] and window.save_settings is False
    assert asked[0].startswith("Undo the restore of 16/12/2026?")
    assert asked[-1].startswith("The restore is undone: 1 file")


def test_a_backup_folder_that_is_not_there_is_offered_to_be_made(window, qtbot, tmp_path, monkeypatch):
    """Back up daily to refused a folder not there yet, where Save outputs to offers to make it."""
    from tpt_qt.settings_window import open_settings
    page = open_settings(window, "General").pages["General"]
    asked, answer = [], [QMessageBox.StandardButton.No]
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: asked.append(a[2]) or answer[0]))
    folder = tmp_path / "Back ups" / "TPT"
    page.backup_folder.set_text(str(folder))
    page._apply_backup()
    assert asked == [f"The folder {folder} could not be found.\n\nCreate it?"]          # (asked once)
    assert not folder.exists() and window.opts.backup_folder == ""
    assert page.backup_note.text() == (f"The folder {folder} could not be found. Choose another, or leave the box "
                                       "empty for no backups.")
    answer[0] = QMessageBox.StandardButton.Yes
    page.backup_folder.set_text("")
    page.backup_folder.set_text(str(folder))
    assert len(asked) == 2 and folder.is_dir() and window.opts.backup_folder == str(folder)
    qtbot.waitUntil(lambda: len(backup.backups(str(folder))) == 1, timeout=10000)
    a_file = tmp_path / "x.txt"
    a_file.write_text("x", encoding="utf-8")
    page.backup_folder.set_text(str(a_file / "in it"))
    assert page.backup_note.text() == ("The folder could not be made. The drive or folder it goes in could not be "
                                       "found. Choose another folder, or leave the box empty for no backups.")
    window.backup_watch.stop()
    workers.wait()
