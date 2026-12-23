"""The file exchange in the window (tpt_qt/exchange_ui.py, Settings > Accounts and keys): set up and kept, files
that arrive announced and offered for deleting, sending refused with a reason until it is set up or allowed. The
exchange itself is rstools.exchange's (tests/test_exchange.py), stood in for here."""
from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QMessageBox

from rstools import exchange
from tpt_qt import workers


@pytest.fixture
def window(main_window, monkeypatch):
    monkeypatch.setattr("tpt_qt.winhost.open_path", lambda p: "")
    return main_window(show=False)


def test_settings_keep_the_exchange_and_start_it(window, qtbot, monkeypatch):
    from tpt_qt.settings_window import AccountsPage
    started = []
    monkeypatch.setattr(window.exchange_watch, "start", lambda: started.append(True))
    page = AccountsPage(window)
    page.ex_repo.setText("https://github.com/someone/tpt-exchange")
    page.ex_side.setCurrentIndex(2)
    page.ex_key.setText("the-key")
    page.ex_pass.setText("correct horse")
    assert page.save_exchange() == ""
    kept = exchange.load()
    assert (kept.repo, kept.side, kept.token, kept.passphrase, kept.work_files) == (
        "someone/tpt-exchange", "work", "the-key", "correct horse", False)
    assert started and page.ex_key.text() == "" and page.ex_pass.text() == ""
    page.ex_repo.setText("not a repository")
    assert "owner/name" in page.save_exchange()
    page.ex_repo.setText("someone/tpt-exchange")
    page.ex_pass.setText("too short")                       # (a new one: refused, and nothing is changed)
    assert "at least 12 characters" in page.save_exchange() and exchange.load().passphrase == "correct horse"
    for name in ("ex_repo", "ex_side", "ex_key", "ex_pass", "ex_work"):
        assert getattr(page, name).accessibleName() or getattr(page, name).text()
    page.deleteLater()


def test_sending_says_why_it_cannot_go(window, monkeypatch, tmp_path):
    said = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a: said.append(a[2])))
    plan = tmp_path / "plan.xml"
    plan.write_text("<x/>")
    assert window.exchange_watch.send([str(plan)]) is False
    assert "Set up the file exchange first" in said[-1]
    exchange.save(exchange.Setup(repo="someone/x", side="home", token="k", passphrase="p"))
    assert window.exchange_watch.send([str(plan)]) is False
    assert "Only check reports and error logs" in said[-1]


def test_files_that_arrive_are_announced_and_offered_for_deleting(window, qtbot, monkeypatch, tmp_path):
    exchange.save(exchange.Setup(repo="someone/x", side="work", token="k", passphrase="p"))
    got = tmp_path / "From my other PC" / "plan.xml"
    got.parent.mkdir()
    got.write_text("x")
    monkeypatch.setattr(exchange, "waiting", lambda setup: [exchange.Asset(1, "a.tptx", 10, "")])
    monkeypatch.setattr(exchange, "fetch", lambda setup, folder, problems=None: [exchange.Received(str(got),
                                                                                    exchange.Asset(1, "a", 10, ""))])
    notes = []
    monkeypatch.setattr(window.host, "notify", lambda title, text, ok=True: notes.append(text) or True)
    window.exchange_watch.check()
    qtbot.waitUntil(lambda: window.exchange_watch.box is not None, timeout=5000)
    assert notes == ["1 file arrived from your other PC, in From my other PC."]
    box = window.exchange_watch.box
    assert "Delete it from GitHub now?" in box.text()
    box.close()
    workers.wait()


def test_the_open_menu_offers_sending_once_the_exchange_is_set_up(window, tmp_path, monkeypatch):
    from tpt_qt.widgets import OpenButton
    button = OpenButton(window)
    out = tmp_path / "report.txt"
    out.write_text("x")
    button.set_files([str(out)])
    assert "Send to my other PC" not in [w for w, _u, _d in button.entries()]
    exchange.save(exchange.Setup(repo="someone/x", side="home", token="k", passphrase="p"))
    window.exchange_watch.start = lambda: None
    window.exchange_watch._ready_at = -1e9
    sent = []
    monkeypatch.setattr(window.exchange_watch, "send", lambda paths, parent=None: sent.append(paths))
    rows = {w: (u, d) for w, u, d in button.entries()}
    assert rows["Send to my other PC"][0]
    rows["Send to my other PC"][1]()
    assert sent == [[str(out)]]
    button.set_files([], report=str(out))                    # (a run that saved only its report: once greyed out)
    rows = {w: (u, d) for w, u, d in button.entries()}
    assert rows["Send to my other PC"][0]
    rows["Send to my other PC"][1]()
    assert sent[-1] == [str(out)]
    button.deleteLater()


def test_audit5_files_that_arrived_are_kept_though_another_fails(window, qtbot, monkeypatch, tmp_path):
    """LM-4, RW-6, UI-2: a file that cannot be opened is said once, and those that arrived are kept as fetched."""
    exchange.save(exchange.Setup(repo="someone/x", side="work", token="k", passphrase="p"))
    got = tmp_path / "From my other PC" / "plan.xml"
    got.parent.mkdir()
    got.write_text("x")
    monkeypatch.setattr(exchange, "waiting", lambda setup: [exchange.Asset(1, "a.tptx", 10, "")])

    def fetch(setup, folder, problems=None):
        if 1 in setup.fetched:
            out = []
        else:
            setup.fetched.append(1)
            out = [exchange.Received(str(got), exchange.Asset(1, "a", 10, ""))]
        if problems is None:                                             # (as before the fix: raised part way)
            raise exchange.ExchangeError("A file from your other PC was left on GitHub.")
        problems.append("A file from your other PC was left on GitHub.")
        return out
    monkeypatch.setattr(exchange, "fetch", fetch)
    said = []
    monkeypatch.setattr(window.exchange_watch, "_say", said.append)
    monkeypatch.setattr(window.exchange_watch, "ask_delete", lambda count, folder: None)
    monkeypatch.setattr(window.host, "notify", lambda title, text, ok=True: True)
    watch = window.exchange_watch
    for _check in range(2):
        watch.check()
        qtbot.waitUntil(lambda: not watch.busy, timeout=5000)
    assert exchange.load().fetched == [1]
    assert said == ["1 file arrived from your other PC, in From my other PC. A file from your other PC was left on "
                    "GitHub."]
    workers.wait()


def test_audit5_an_unexpected_error_does_not_stop_the_checks(window, qtbot, monkeypatch):
    """LM-7: an error the exchange did not expect is said and logged, and the minute checks go on."""
    from rstools import errorlog
    exchange.save(exchange.Setup(repo="someone/x", side="work", token="k", passphrase="p"))

    def waiting(setup):
        raise ValueError("Expecting value: line 1 column 1 (char 0)")
    monkeypatch.setattr(exchange, "waiting", waiting)
    monkeypatch.setattr(errorlog, "note_once", lambda where, exc: None)
    said = []
    monkeypatch.setattr(window.exchange_watch, "_say", said.append)
    watch = window.exchange_watch
    watch.check(quiet=False)
    qtbot.waitUntil(lambda: not watch.busy, timeout=5000)
    assert said == ["The file exchange stopped on an unexpected problem. The details are in the error log."]
    workers.wait()


def test_audit5_forget_asks_first_and_forgets_the_exchange_keys_too(window, monkeypatch):
    """UI-10: "Forget the account and keys" asks first, then forgets the file exchange's keys and passphrase too."""
    from tpt_qt.settings_window import AccountsPage
    exchange.save(exchange.Setup(repo="someone/x", side="work", token="k", passphrase="p", learn_token="l"))
    monkeypatch.setattr(window.exchange_watch, "start", lambda: None)
    asked = []
    answer = [QMessageBox.StandardButton.No]
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a: asked.append(a[2]) or answer[0]))
    page = AccountsPage(window)
    page.forget()
    assert asked and asked[0].startswith("Forget ") and asked[0].split("\n")[0].endswith("?")
    assert exchange.load().token == "k"                                  # (No: nothing forgotten)
    answer[0] = QMessageBox.StandardButton.Yes
    page.forget()
    kept = exchange.load()
    assert (kept.repo, kept.side, kept.token, kept.passphrase, kept.learn_token) == ("someone/x", "work", "", "", "")
    assert page.ex_key.placeholderText() != "Saved (type to change it)"
    page.deleteLater()


def test_deleting_waits_for_an_inbox_check_and_holds_the_next_one(window, qtbot, monkeypatch):
    """The delete and the minute's inbox check each saved the exchange's state from their own copy, so the one that
    finished last lost the other's list of fetched files. Now one waits for the other."""
    from tpt_qt import exchange_ui
    monkeypatch.setattr(exchange_ui, "DELETE_RETRY_MS", 20)
    watch = window.exchange_watch
    started = []
    monkeypatch.setattr(workers, "start", lambda work, name: started.append(name))
    said = []
    monkeypatch.setattr(watch, "_say", said.append)
    watch.busy = True                                   # (a check under way)
    watch.delete_fetched()
    assert started == []
    watch.busy = False                                  # (the check ended)
    qtbot.waitUntil(lambda: started == ["tpt-exchange-delete"], timeout=5000)
    assert watch.busy
    watch.check()                                       # (the minute's check while deleting: not started)
    assert started == ["tpt-exchange-delete"]
    watch._deleted(2, "")
    assert not watch.busy and said == ["2 files deleted from GitHub."]


def test_open_folder_leaves_the_question_about_deleting_open(window, qtbot, monkeypatch, tmp_path):
    """UXD-14: Open folder closed the box that asks about deleting from GitHub."""
    opened, deleted = [], []
    monkeypatch.setattr("tpt_qt.winhost.open_path", lambda p: opened.append(p) or "")
    watch = window.exchange_watch
    monkeypatch.setattr(watch, "delete_fetched", lambda: deleted.append(1))
    watch.ask_delete(2, str(tmp_path))
    box = watch.box
    buttons = {b.text(): b for b in box.buttons()}
    buttons["Open folder"].click()
    assert opened == [str(tmp_path)] and watch.box is box and box.isVisible()
    buttons["Delete from GitHub"].click()
    assert deleted == [1] and watch.box is None and len(opened) == 1


def test_settings_deletes_fetched_files_and_says_the_answers_itself(window, qtbot, monkeypatch):
    """UXD-14, UXD-10: no other place deleted fetched files, and Check now answered on the window behind Settings."""
    from tpt_qt.settings_window import AccountsPage
    monkeypatch.setattr(workers, "start", lambda work, name: None)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a: QMessageBox.StandardButton.Yes))
    watch = window.exchange_watch
    page = AccountsPage(window)
    qtbot.addWidget(page)
    page.check_exchange()
    assert page.status.text().startswith("Set up the file exchange first")
    exchange.save(exchange.Setup(repo="someone/x", side="work", token="k", passphrase="p"))
    page.delete_fetched()
    assert page.status.text() == "There are no fetched files to delete from GitHub." and not watch.busy
    exchange.save(exchange.Setup(repo="someone/x", side="work", token="k", passphrase="p", fetched=[4]))
    watch.busy = True                                       # (the minute's own check under way: it answers)
    page.check_exchange()
    assert page.status.text() == "Looking for files from your other PC..."
    watch._arrived([], "", True)
    assert page.status.text() == "Nothing new from your other PC."
    watch._say("Sent 1 file to your other PC.")             # (not asked for here: left on the main window)
    assert page.status.text() == "Nothing new from your other PC."
    page.delete_fetched()
    assert page.status.text() == "Deleting the fetched files from GitHub..." and watch.busy
    watch._deleted(1, "")
    assert page.status.text() == "1 file deleted from GitHub."
