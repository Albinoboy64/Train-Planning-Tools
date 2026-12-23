"""The seats on a stretch picked on the network (rstools.mapdata.seats): each hour each way between two times, the
trains, seats and standing room, saved as Excel, PDF or Word."""
from __future__ import annotations

import os
from typing import Callable, Optional, Sequence

from PySide6.QtCore import QTime
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QLabel, QPushButton, QTableWidget,
                               QTableWidgetItem, QTimeEdit, QWidget)

from tpt_qt import APP_TITLE, theme


class StretchSeats(QDialog):
    """One window: replaced when another stretch is picked (show_stretch)."""

    def __init__(self, parent: QWidget, saved: Callable[[str], None], folder: Callable[[], str] = lambda: "") -> None:
        super().__init__(parent)
        self.folder = folder                     # the output folder (Settings > General; blank: Downloads)
        self.setWindowTitle(f"{APP_TITLE} - Seats on a stretch")
        self.saved = saved
        self.routes: Sequence = ()
        self.a = self.b = ""
        self.names: dict = {}
        self.day: Optional[int] = None
        self.rows: list = []
        from tpt_qt.widgets import dialog_layout, form_label_text
        lay = dialog_layout(self)
        self.title = QLabel("")
        self.title.setFont(theme.section_font(self.title.font()))
        lay.addWidget(self.title)
        row = QHBoxLayout()
        row.setSpacing(theme.GAP)
        self.start = QTimeEdit(QTime(0, 0))
        self.end = QTimeEdit(QTime(23, 59))
        for words, edit, tip in (("&From", self.start, "The first time counted (24-hour clock)."),
                                 ("&To", self.end, "The last time counted, to the end of its minute (24-hour "
                                                   "clock).")):
            label = QLabel(form_label_text(words))
            label.setBuddy(edit)
            edit.setDisplayFormat("HH:mm")
            edit.setAccessibleName(words.replace("&", ""))
            edit.setToolTip(tip)
            row.addWidget(label)
            row.addWidget(edit)
        row.addStretch(1)
        lay.addLayout(row)
        self.table = QTableWidget(0, 7)
        self.table.setAccessibleName("Seats each hour")
        self.table.setHorizontalHeaderLabels(["Direction", "Hour", "Trains", "Seats", "Standing", "Seats and standing",
                                              "Fleets not known"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setMinimumSize(640, 320)
        lay.addWidget(self.table, 1)
        self.note = QLabel("")
        self.note.setProperty("role", "note")
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        buttons = QHBoxLayout()
        self.save_buttons = []
        for text, ext in (("Save as Excel", ".xlsx"), ("Save as PDF", ".pdf"), ("Save as Word", ".docx")):
            b = QPushButton(text)
            b.setToolTip(f"Save the seats each hour in the output folder as {text.split()[-1]}.")
            b.clicked.connect(lambda _c=False, e=ext: self.save(e))
            buttons.addWidget(b)
            self.save_buttons.append(b)
        buttons.addStretch(1)
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        buttons.addWidget(close)
        lay.addLayout(buttons)
        self.start.timeChanged.connect(lambda _t: self.refresh())
        self.end.timeChanged.connect(lambda _t: self.refresh())
        self.resize(820, 520)

    def show_stretch(self, routes: Sequence, a: str, b: str, names: dict, day: Optional[int]) -> None:
        self.routes, self.a, self.b, self.names, self.day = routes, a, b, names, day
        self.title.setText(f"Seats between {names.get(a, a)} and {names.get(b, b)}")
        self.refresh()
        self.show()
        self.raise_()

    def span(self):
        s, e = self.start.time(), self.end.time()
        return s.hour() * 3600 + s.minute() * 60, e.hour() * 3600 + e.minute() * 60 + 59

    def refresh(self) -> None:
        from rstools.mapdata import seats
        from rstools.statspack.fleet import FleetTable
        start, end = self.span()
        self.rows = seats.passing(self.routes, self.a, self.b, self.names, FleetTable.load(), start, end, self.day)
        hours = seats.by_hour(self.rows)
        self.table.setRowCount(len(hours))
        for r, h in enumerate(hours):
            for c, v in enumerate((h.way, f"{h.hour:02d}:00", h.trains, h.seats, h.standing, h.seats + h.standing,
                                   h.unknown or "")):
                self.table.setItem(r, c, QTableWidgetItem(str(v)))
        from tpt_qt.widgets import fit_table, set_enabled, set_warn
        fit_table(self.table)
        from rstools.naming import plural
        total = sum(p.seats for p in self.rows)
        self.note.setText((f"{plural(len(self.rows), 'train')}, {total:,} seats. " if self.rows else
                           "No train runs between these two locations in this time. ")
                          + "Seats are those of the units working each train from its start (a train that splits or "
                            "joins on the way is counted with its whole formation).")
        set_warn(self.note, False)
        for b in self.save_buttons:
            set_enabled(b, bool(self.rows), "No train runs between these two locations in this time: choose other "
                                            "times.")

    def save(self, ext: str) -> Optional[str]:
        from rstools.fsutil import output_folder, unique_stem
        from rstools.mapdata import seats
        from rstools.trackmap.engine import clock
        a, b = self.names.get(self.a, self.a), self.names.get(self.b, self.b)
        start, end = self.span()
        folder = output_folder(self.folder())
        try:
            os.makedirs(folder, exist_ok=True)
            stem = unique_stem(folder, f"Seats {a} – {b}", (ext,))
            path = os.path.join(folder, stem + ext)
            seats.write(path, a, b, start, end, self.rows, clock)
        except OSError as exc:
            from rstools import errorlog
            errorlog.note_once("Seats on a stretch", exc)
            from tpt_qt.trackmap.window import save_failed
            from tpt_qt.widgets import set_warn
            set_warn(self.note, True)
            self.note.setText(errorlog.file_problem(exc).split("\n\n")[0] or save_failed("The seats", folder))
            return None
        self.saved(path)
        return path
