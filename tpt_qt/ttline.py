"""The line under each tool page's title (stage 11 of the plan to 5.0, Q-022 as drawn): *Timetable:* and the set
chosen, its date split parts, and *Fill from the set again*. Choosing a set, or another task from the page's list
(5.0.52), fills the empty boxes (a box the planner filled is left alone); Fill from the set again puts the set's
files in every box the task takes from it. The choice is one for the whole window (opts.timetable_set): chosen on
one page, every page follows. Which boxes take which files is rstools.ttfill's."""
from __future__ import annotations

from typing import Callable, Dict, Optional

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QWidget

from rstools import ttfill, ttset
from tpt_qt.widgets import StatusLine

NONE = "None"
BOX_LEAST = 120                          # px: the list of sets is never squeezed narrower
SETS = "timetable_sets"                  # the option_changed key for a set renamed or removed
TIP = ("The timetable set whose files fill this page's empty boxes. Make sets on the Timetables page (Ctrl+T).")
AGAIN_TIP = "Put the set's files in every box this task takes from it, replacing what is there."
SAMPLE_TIP = ("Put made-up sample files in this task's boxes, to see what it does before choosing your own. They are "
              "kept in the data folder's Sample files folder.")
NO_SAMPLES = "This task has no sample files yet: choose your own."


class SetBox(QComboBox):
    """The sets, read again each time the list opens (another page, or the command line, may have changed them)."""

    def __init__(self, refresh: Callable[[], None]) -> None:
        super().__init__()
        self._refresh = refresh

    def showPopup(self) -> None:
        self._refresh()
        super().showPopup()


def padded(line: "TimetableLine") -> QWidget:
    """The line in a row with the page's own margins (under widgets.page_header)."""
    from tpt_qt import theme
    row = QWidget()
    lay = QHBoxLayout(row)
    lay.setContentsMargins(theme.PAGE_PAD, 0, theme.PAGE_PAD, theme.GAP)
    lay.addWidget(line)
    return row


class TimetableLine(QWidget):
    def __init__(self, window, tool: str, mode: Callable[[], str], texts: Callable[[], Dict[str, str]],
                 fill: Callable[[Dict[str, str]], None], parent=None) -> None:
        super().__init__(parent)
        self.window_, self.tool, self.mode, self.texts, self.fill = window, tool, mode, texts, fill
        self._put: Dict[str, str] = {}               # what the set last put in each box (task_picked)
        self.setObjectName("timetableLine")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        label = QLabel("Timetable:")
        self.box = SetBox(self.refresh)
        self.box.setAccessibleName("Timetable")
        self.box.setToolTip(TIP)
        self.box.setMinimumContentsLength(16)
        self.box.setMinimumWidth(BOX_LEAST)          # (gives way first in a small window: the buttons' words were cut)
        label.setBuddy(self.box)
        self.box.activated.connect(lambda _i: self._picked())
        self.parts = StatusLine("")                  # (cut short with its tooltip whole, never wider than the page)
        self.parts.setAccessibleName("Date split parts of the timetable set")
        self.again = QPushButton("Fill from the set again")
        self.again.setProperty("role", "quiet")
        self.again.setToolTip(AGAIN_TIP)
        self.again.clicked.connect(lambda: self.apply(again=True))
        self.samples = QPushButton("Try it with sample files")
        self.samples.setProperty("role", "quiet")
        self.samples.setToolTip(SAMPLE_TIP)
        self.samples.clicked.connect(self.try_samples)
        self.parts.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        self.parts.setMinimumWidth(1)
        for w in (label, self.box, self.parts, self.again):
            lay.addWidget(w)
        lay.addStretch(1)
        lay.addWidget(self.samples)
        self.refresh()
        changed = getattr(window, "option_changed", None)
        if changed is not None:
            changed.connect(self._option_changed)

    # ------------------------------------------------------------------------------------------------ the sets
    def chosen(self):
        """(the set chosen, every set): (None, sets) when none is, or it is gone."""
        sets, _parts = ttset.load()
        name = getattr(self.window_.opts, "timetable_set", "")
        try:
            return (ttset.find(sets, name) if name else None), sets
        except ttset.SetError:
            return None, sets

    def refresh(self) -> None:
        sets, parts = ttset.load()
        name = getattr(self.window_.opts, "timetable_set", "")
        names = [s.name for s in sets]
        self.box.blockSignals(True)
        self.box.clear()
        self.box.addItems([NONE] + names)
        self.box.setCurrentText(name if name in names else NONE)
        self.box.blockSignals(False)
        have = name in names
        self.again.setEnabled(have)
        from rstools.datesplit import load_names
        text = ttset.parts_text(parts[name], load_names()) if have and name in parts else ""
        self.parts.setText(text[:1].upper() + text[1:])      # (only the first letter: the parts keep their names)

    def _picked(self) -> None:
        text = self.box.currentText()
        self.window_.set_option("timetable_set", "" if text == NONE else text)

    def _option_changed(self, key: str) -> None:
        if key == "timetable_set":
            self.refresh()
            self.apply()
        elif key == SETS:                          # (a set renamed or removed: its name, not the page's boxes)
            self.refresh()

    # ------------------------------------------------------------------------------------------------ samples
    def try_samples(self) -> bool:
        """The sample files put in every box of the task shown, replacing what is there (False, with a note by the
        button, for a task with none)."""
        from rstools import samplefill
        mode = self.mode()
        if not samplefill.has(self.tool, mode):
            from PySide6.QtWidgets import QToolTip
            QToolTip.showText(self.samples.mapToGlobal(self.samples.rect().bottomLeft()), NO_SAMPLES, self.samples)
            return False
        try:
            where = samplefill.unpacked()
        except OSError as exc:
            from rstools import errorlog
            from PySide6.QtWidgets import QMessageBox
            from tpt_qt import APP_TITLE
            QMessageBox.warning(self.window(), APP_TITLE, "The sample files could not be unpacked: "
                                f"{errorlog.describe(exc)}")
            return False
        self.fill(samplefill.files_for(self.tool, mode, where))
        return True

    # ------------------------------------------------------------------------------------------------ filling
    def apply(self, again: bool = False, texts: Optional[Dict[str, str]] = None) -> None:
        """The set's files put in the task's boxes: the empty ones, or every one it fills with `again` (`texts`: the
        boxes looked at, by key; None for all the page has)."""
        tset, sets = self.chosen()
        if tset is None:
            return
        got = ttfill.fills(self.tool, self.mode(), self.texts() if texts is None else texts, tset,
                           ttfill.earlier_of(tset, sets), again)
        if got:
            self.fill(got)
            now = self.texts()
            self._put.update({k: now[k] for k in got if k in now})

    def task_picked(self, texts: Optional[Dict[str, str]] = None) -> None:
        """Another task picked from the page's list: its empty boxes filled, and a box still holding what the set put
        there for the last task (one XML box is the new timetable's in one task and the earlier one's in the next).
        Not called when files dropped or brought from another page change the task: the set's would sit beside them."""
        texts = self.texts() if texts is None else texts
        mine = ttfill.wants(self.tool, self.mode())
        self.apply(texts={k: "" if k in mine and v and v == self._put.get(k) else v for k, v in texts.items()})
