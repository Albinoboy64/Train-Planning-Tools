"""The file exchange in the window (tpt_qt/exchange_ui.py, Settings > Accounts and keys): set up and kept, files
that arrive announced and offered for deleting, sending refused with a reason until it is set up or allowed. The
exchange itself is rstools.exchange's (tests/test_exchange.py), stood in for here."""
from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QMessageBox  # noqa: E402

from cwn_compare.options import Options  # noqa: E402
from rstools import exchange  # noqa: E402
from tpt_qt import app as qt_app, shell, workers  # noqa: E402


@pytest.fixture
def window(qtbot, monkeypatch):
    qt_app.make_app()
    monkeypatch.setattr("tpt_qt.winhost.open_path", lambda p: "")
    w = shell.MainWindow(Options(), save_settings=False)
    qtbot.addWidget(w)
    return w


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
