"""The Timetable editor page: an Attune VPT's trains and an Attune XML's unit diagrams, each in a table, changed there
or many at once, with every change listed and undone if wanted, and a copy saved. The engines are rstools.vptedit and
rstools.xmledit; this is only their window. Each file has a side of its own (tpt_qt.editor.side)."""
from __future__ import annotations

from typing import Any, Callable, Dict, Optional, Sequence, Tuple

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QStackedWidget, QVBoxLayout, QWidget

from rstools import run_texts
from rstools.vptedit.doc import EditError
from tpt_qt import theme, workers
from tpt_qt.editor.diagrams import DiagramSide
from tpt_qt.editor.side import Side
from tpt_qt.editor.trains import TrainSide
from tpt_qt.runpage import RunPage
from tpt_qt.ttline import TimetableLine, padded
from tpt_qt.widgets import ActionBar, LogView, OpenButton, Pills, RunBar, StatusLine, SteadyScroll, page_header

ABOUT = ("Open an Attune VPT to change its trains, or an Attune XML to change its unit diagrams, one at a time or many "
         "at once. The file you open is never changed: Save a copy makes a new one.")
RUN_TEXT = "Save a copy..."
BUSY = "The Timetable editor is busy. Choose the files again once it has finished."
READY = "Finished. Come back to this page to see it."
WRONG_FILE = "The Timetable editor opens Attune VPT files (.vpt) and diagram XMLs (.xml)."


class EditorPage(RunPage, QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        self.window_ = window
        self.setAccessibleName("Timetable editor")
        self.running = False
        self._later: Optional[Tuple[Any, Callable, Any]] = None        # a list to show once the page is on screen again
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {
            "did": self._did, "log": self.log_line, "progress": self._progress, "stopped": self._stopped,
            "listed": self._take_found, "error": self._failed}, self)
        self._build()
        self.side.shown()

    # ------------------------------------------------------------------------------------------------ layout
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(page_header("Timetable editor", ABOUT, None, self))
        self.timetable_line = TimetableLine(self.window_, "editor", lambda: "",
                                            lambda: {kind: s.file.text() for kind, s in self.sides.items()}, self._fill)
        outer.addWidget(padded(self.timetable_line))
        self.run_bar = RunBar(RUN_TEXT)
        self.run_bar.run.clicked.connect(self.run)
        self.run_bar.stop.clicked.connect(self.stop_run)
        self.status = StatusLine("")
        self.status.setAccessibleName("Status")
        self.log = LogView(self.window_.colours())
        self.action_bar = ActionBar(self.run_bar, self.status, self.log, [OpenButton(self.window_)], self)
        area = SteadyScroll()                              # (a short window scrolls down to the times)
        area.setObjectName("pageScroll")
        area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        body = QWidget()
        body.setObjectName("pageBody")
        area.setWidget(body)
        lay = area.inside = QVBoxLayout(body)
        lay.setContentsMargins(theme.PAGE_PAD, 0, theme.PAGE_PAD, theme.GAP)
        lay.setSpacing(theme.GAP)
        self.which = Pills([("vpt", "Trains (VPT)"), ("xml", "Unit diagrams (XML)")], exclusive=True, label="Edit")
        self.which.set_chosen(["vpt"])
        self.which.toggled.connect(self._switched)
        lay.addWidget(self.which)
        self.stack = QStackedWidget()
        self.side: Side
        self.trains = self.side = TrainSide(self)
        self.diagrams = DiagramSide(self)
        self.sides: Dict[str, Side] = {"vpt": self.trains, "xml": self.diagrams}
        for side in self.sides.values():
            self.stack.addWidget(side)
        lay.addWidget(self.stack, 1)
        outer.addWidget(area, 1)
        self.body = body
        outer.addWidget(self.action_bar)
        self.file_keys()
        for keys, do in (("Ctrl+F", lambda: self.side.to_search()), ("Ctrl+Z", lambda: self.side.undo()),
                         ("Ctrl+Y", lambda: self.side.redo()), ("Ctrl+S", self.run)):
            QShortcut(QKeySequence(keys), self).activated.connect(do)

    def _switched(self) -> None:
        self.show_side(self.which.value())

    def guide_view(self) -> str:
        """Which side's section of the guide F1 opens."""
        return "xml" if self.side is self.diagrams else ""

    def show_side(self, kind: str) -> None:
        """The trains or the unit diagrams shown, each with its own file, changes and undo."""
        side = self.sides[kind]
        if side is self.side or self.running:
            self.which.set_chosen([next(k for k, s in self.sides.items() if s is self.side)])
            return
        self.which.set_chosen([kind])
        self.side = side
        self.forget_run("")
        self.stack.setCurrentWidget(side)
        side.shown()

    # ------------------------------------------------------------------------------------------------ files
    def _fill(self, texts: Dict[str, str]) -> None:
        if self.running:
            return
        for kind, side in self.sides.items():
            side.file.set_text(texts.get(kind, side.file.text()))

    def _take_found(self, found: Sequence[str], _key: Optional[str]) -> None:
        kinds = {kind: [p for p in found if p.lower().endswith(f".{kind}")] for kind in self.sides}
        first = next((p[-3:].lower() for p in found if p[-4:].lower() in (".vpt", ".xml")), "")
        if not first:
            self.drop_note(WRONG_FILE)
            return
        self.show_side(first)
        if self.running:                                               # (begun while a network drive was looked at)
            self.drop_note(BUSY)
            return
        for kind in sorted(kinds, key=lambda k: k == first):          # (the one shown last: it opens at once)
            if kinds[kind]:
                self.sides[kind].take(kinds[kind][0])

    def take_plan(self, xml: str, vpt: str = "") -> None:
        """A plan's two files put in their boxes, its unit diagrams shown."""
        if self.running:
            self.drop_note(BUSY)
            return
        self.show_side("xml")
        if vpt:
            self.trains.file.set_text(vpt)
        self.diagrams.file.set_text(xml)

    def may_leave(self) -> bool:
        """Whether the changes not saved may be left, on either side (asked when there are any)."""
        return all(side.may_leave() for side in self.sides.values())

    # ------------------------------------------------------------------------------------------------ jobs
    def _lock(self, on: bool) -> None:
        """The whole page greyed while a file is opened, compared or saved."""
        self.body.setEnabled(not on)
        self.timetable_line.setEnabled(not on)

    def work(self, words: str, job: Callable[[], Tuple], keeps: bool = False) -> None:
        """A job on a helper thread, the page greyed meanwhile; its result goes to its message's handler. Stop ends it
        there, unless what it made is `keeps` (a copy already saved)."""
        self._later = None
        self.action_bar.result.hide()
        self.begin_run(words)
        self.side.grey()
        q = self.q

        def work() -> None:
            from rstools import cancel, errorlog
            from rstools.errors import own_words
            try:
                done = job()
                if not keeps:
                    cancel.check()                         # (a job with no progress to report has not looked)
                q.put(done)
            except Exception as exc:                       # said on the page (and in the error log if unexpected)
                q.put(("error", str(exc) if isinstance(exc, (EditError, *own_words())) else errorlog.describe(exc)))
        self.start_run(work)

    def _did(self, then: Callable, *result) -> None:
        self._finish()
        self.side._refresh()
        then(*result)

    def show_list(self, then: Callable, result: Any) -> None:
        """A window over the page: at once, or when the page is next shown if another tool is on screen by now."""
        if self.isVisible():
            then(result)
            return
        self._later = (self.side.tt, then, result)
        self.status.setText(READY)
        self.window_.show_status(f"Timetable editor: {READY[0].lower()}{READY[1:]}")

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._later is not None:
            QTimer.singleShot(0, self, self._show_later)

    def _show_later(self) -> None:
        later, self._later = self._later, None
        if later is not None and self.isVisible() and not self.running and later[0] is self.side.tt:
            self.side._refresh()                           # (the status line says again what is not saved)
            later[1](later[2])

    def run(self) -> None:
        self.side.save()

    def _stopped(self, saved: Sequence[str] = ()) -> None:
        self.stopped_run(saved)
        self.side.not_opened()
        self.side.grey()

    def _failed(self, text: str) -> None:
        self._finish("failed")
        self.side.grey()
        self.log_line("Error: " + text, "error")
        opening = self.side.not_opened()
        title = f"The {self.side.KIND.upper()} could not be opened" if opening else \
            "The Timetable editor could not finish"
        self.notify_end(title, (text.splitlines() or ["Failed"])[0], False)
        self.action_bar.result.fail(title, text)

    def forget_run(self, status: str = run_texts.READY) -> None:
        super().forget_run(self.side.no_file if status == run_texts.READY and self.side.tt is None else status)

    def refont(self) -> None:
        """After a change of text size: the columns fitted again."""
        for side in self.sides.values():
            side.refont()

    def close_page(self) -> None:
        if self.running:
            self.q.stop()
