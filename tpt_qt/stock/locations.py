"""Berthing charts > Locations on this chart...: tick the locations on the chart, find where units berth overnight
in the XML, or type one in. The rules are rstools.berthing.auto's."""
from __future__ import annotations

from typing import Callable, List, Optional, Sequence, Tuple

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QPushButton)

from rstools.berthing import auto
from tpt_qt import APP_TITLE, workers
from tpt_qt.widgets import JobControls, dialog_buttons, dialog_layout, note, search_box

NO_MATCH = "No location matches the search."


class LocationsDialog(QDialog):
    """`find(log)` reads the XML(s) for the places units berth, logging each file it reads (None when no XML is
    chosen yet). `result_` is (leave out, add) after OK, else None."""

    def __init__(self, parent, operator: str, rows: List[auto.Choice],
                 find: Optional[Callable[[Callable[[str], None]], Sequence[auto.Place]]] = None) -> None:
        super().__init__(parent)
        self.operator, self.rows, self.find_places = operator, rows, find
        self.result_: Optional[Tuple[List[str], List[str]]] = None
        self.setWindowTitle(f"{APP_TITLE} - Locations on the {operator} berthing chart")
        lay = dialog_layout(self)
        text = QLabel(auto.intro(operator))
        text.setWordWrap(True)
        lay.addWidget(text)
        self.search = search_box("Search the locations", "Search the locations")
        self.search.textChanged.connect(lambda _t: self._filter())
        lay.addWidget(self.search)
        self.list = QListWidget()
        self.list.setAccessibleName("Locations")
        self.list.setMinimumSize(520, 280)        # (with the search box, as tall as before it)
        self.list.itemChanged.connect(self._ticked)
        lay.addWidget(self.list, 1)
        tools = QHBoxLayout()
        self.find_button = QPushButton(auto.FIND_BUTTON)
        self.find_button.setEnabled(find is not None)
        self.find_button.clicked.connect(self._find)
        self.status = note("" if find else "Choose the Attune XML first to list where units berth.")
        self.status.setAccessibleName("Locations status")
        self.job = JobControls(self.status, self)
        tools.addWidget(self.find_button)
        tools.addWidget(self.job)
        tools.addWidget(self.status, 1)
        lay.addLayout(tools)
        add = QHBoxLayout()
        add.addWidget(QLabel("Add a location (name or TIPLOC):"))
        self.typed = QLineEdit()
        self.typed.setAccessibleName("Add a location")
        for box in (self.typed, self.search):        # (Enter adds the location, and never presses OK)
            box.installEventFilter(self)
        add_button = QPushButton("Add")
        add_button.clicked.connect(self._add)
        add.addWidget(self.typed, 1)
        add.addWidget(add_button)
        lay.addLayout(add)
        bar = QHBoxLayout()
        reset = QPushButton("Back to built-in")
        reset.setToolTip("Tick the usual locations again and take off any you added.")
        reset.clicked.connect(self._reset)
        bar.addWidget(reset)
        bar.addStretch(1)
        bar.addWidget(dialog_buttons(self, on_ok=self._ok))
        lay.addLayout(bar)
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {"found": self._found, "progress": self.job.step,
                                                      "stopped": self._find_stopped}, self)
        self._draw()

    def eventFilter(self, watched, event) -> bool:
        """Enter in "Add a location" adds it and is kept there, and in the search it does nothing: else the dialog
        would also press OK and close."""
        from PySide6.QtCore import QEvent
        # (the kind of event first: others arrive while the dialog is made and as it is destroyed, when its
        # attributes are not there to be read)
        if event.type() != QEvent.Type.KeyPress or event.key() not in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            return False
        if watched is self.typed:
            self._add()
        event.accept()
        return True

    def _draw(self) -> None:
        self.list.blockSignals(True)
        self.list.clear()
        if not self.rows:
            self.list.addItem("No locations yet: find them in the XML or type one below.")
        on = [r for r in self.rows if r.default]
        off = [r for r in self.rows if not r.default]
        for head, group in (("On the chart by default", on), ("Not on the chart unless ticked", off)):
            if not group:
                continue
            title = QListWidgetItem(head)
            font = title.font()
            font.setBold(True)
            title.setFont(font)
            title.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list.addItem(title)
            for r in group:
                item = QListWidgetItem("    " + r.text)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if r.ticked else Qt.CheckState.Unchecked)
                item.setData(Qt.ItemDataRole.UserRole, self.rows.index(r))
                self.list.addItem(item)
        self.list.blockSignals(False)
        self._filter()

    def _filter(self) -> None:
        """Only the locations with every word searched for (any letter case), under their headings; what is ticked
        stays ticked."""
        words = self.search.text().casefold().split()
        self.search.setEnabled(bool(self.rows))
        head: Optional[QListWidgetItem] = None
        found = False
        for item in [self.list.item(n) for n in range(self.list.count())]:
            i = item.data(Qt.ItemDataRole.UserRole)
            if not isinstance(i, int):                       # (a heading: shown with the first of its locations)
                item.setHidden(bool(words))
                head = item
                continue
            shown = all(w in self.rows[i].text.casefold() for w in words)
            item.setHidden(not shown)
            if shown:
                found = True
                if head is not None:
                    head.setHidden(False)
        if words and self.rows:
            self.status.setText("" if found else NO_MATCH)
        elif self.status.text() == NO_MATCH:
            self.status.setText("")

    def _ticked(self, item: QListWidgetItem) -> None:
        i = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(i, int):
            self.rows[i].ticked = item.checkState() == Qt.CheckState.Checked

    def _find(self) -> None:
        find = self.find_places
        if find is None:
            return
        self.find_button.setEnabled(False)
        self.job.begin(self.q, "Reading the XML...")
        workers.run_job(self.q, "found", lambda log: list(find(log)))

    def _find_stopped(self, _saved: Sequence[str] = ()) -> None:
        self.job.end()
        self.find_button.setEnabled(True)
        self.status.setText("Stopped: no locations were added.")

    def _found(self, found, error: str) -> None:
        self.job.end()
        self.find_button.setEnabled(True)
        if error:
            self.status.setText("")
            QMessageBox.warning(self, APP_TITLE, error)
            return
        self.rows = auto.merge_places(self.rows, found, self.operator, auto.from_xml(self.operator))
        self.search.clear()                                  # (what was found is never hidden by the search)
        self.status.setText(auto.found_text(found))
        self._draw()
        if self.operator == "SNGX":
            self.list.scrollToBottom()

    def _add(self) -> None:
        if auto.add_typed(self.rows, self.typed.text()):
            self.typed.clear()
            self.search.clear()                              # (nor is the location added)
            self._draw()

    def _reset(self) -> None:
        from tpt_qt.widgets import sure
        if sure(self, "Go back to the usual locations?\n\nAny you added or left out are forgotten."):
            self.rows = auto.back_to_built_in(self.rows)
            self._draw()
            self._ok()

    def done(self, result: int) -> None:
        """Closed (OK, Cancel, Esc or the title bar's close) while Find reads the XML: the job is stopped too."""
        if self.job.running and self.q is not None:
            self.q.stop()
        super().done(result)

    def _ok(self) -> None:
        self.result_ = auto.chosen(self.rows)
        self.accept()
