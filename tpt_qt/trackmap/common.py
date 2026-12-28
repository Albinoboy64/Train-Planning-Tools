"""What the track map page's parts share: its timings, layer names and small helpers (`tpt_qt.trackmap.window`)."""

from __future__ import annotations

import bisect
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QEvent, QObject, QRect, Qt, Signal
from PySide6.QtGui import QFont, QFontMetricsF
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QSizePolicy, QWidget

from tpt_qt import APP_TITLE


TITLE = f"{APP_TITLE} - Track map"


ABOUT = "See a plan's units on the track diagrams and its trains on the network, through the day or overnight."


MSAA = 4


LEAST_MAP = (200, 60)                # the least the map is given: its zoom buttons whole, in the smallest window
SHORT_PAGE = 540                     # a page lower than this keeps its rows closer together


PLAY_WATCH_MS = 40                   # play is kept going by this watch when no frame has come (the map hidden)


SETTLE_MS = 180                      # a zoom is settled when the wheel has been still this long


ASK_AGAIN_MS = 4000                 # an XML on a network drive that has not answered is looked for again
XML_SETTLE_MS = 400                 # the XML box is settled (the VPT beside it looked for, the XML read) when


#                                     typing has stopped this long
WARM_AFTER_MS = 300                 # the warm-ups start this long after the map's first frame...


WARM_LATEST_MS = 3000               # ... or this long after the page was first shown, if no frame came


EDGE = 200                          # what lies this many pixels off the screen is drawn too, so a pan shows it


LOAD_LOOK_MS = 150                  # how often the network's pieces still loading are looked at (only while any is)


LOAD_GRACE = 8                      # ... and for this many looks after none is (the next may not have started yet)


KEY_EVERY = 5.0                     # seconds between counts of the real trains' operators for the key, in Live


# which loading the bar shows when several are under way (the rest are named after it, LOAD_NAMES)
LOAD_ORDER = ("xml", "place", "others", "original", "possessions", "delays", "works", "floods", "weather",
              "punctuality", "live", "timetable", "network")


LOAD_NAMES = {"xml": "the plan", "place": "the track diagram", "others": "other operators' trains",
              "original": "the page as drawn", "possessions": "Section 4", "delays": "the delays",
              "works": "engineering works", "floods": "flood warnings", "weather": "weather warnings",
              "punctuality": "the punctuality", "live": "Live trains",
              "timetable": "today's timetable",
              "network": "the network"}


LAYER_OFF = (("delays", "Take the delays off"), ("punctuality", "Take the punctuality off"),
             ("works", "Take the engineering works off"), ("floods", "Take the flood warnings off"),
             ("weather", "Take the weather warnings off"))      # (Show > Data on the network, while shown)


MOVE_TEXT = "Drag to move the map, turn the wheel to zoom, and right-click for more."
MOVE_TOLD = {"yes": False}              # said with the first map shown since the app opened, not again

NET_STEPS = {"railway": ("Making the network and its trains", 3.0),      # the network's pieces as they load: the
             "background": ("Drawing the background map", 2.0),         # words, and about how long each takes
             "booked": ("Putting the trains on their booked tracks", 4.0),   # (shares of the bar)
             "national": ("Reading today's national timetable", 2.0),
             "detail": ("Sorting the signals, points and platforms", 2.0),
             "layers": ("Reading the map's layer", 1.0)}


#                                     already in place (not popping in once the map stops)
_UPKEEP: Dict[str, Any] = {"busy": False}   # a track map upkeep job (regenerate, trim, untrim, refresh) is


class _ShortenedLabel(QLabel):
    """One line of text that never asks for more width than it is given: shortened with an ellipsis when narrow,
    with the whole line in its tooltip then."""

    def __init__(self, text: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self._full = text
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        shown = self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight, max(self.width(), 0))
        if shown != self.text():
            super().setText(shown)
        self.setToolTip("" if shown == self._full else self._full)


class _StatusLine(QLabel):
    """The page's status line, shown only while it says something (an empty one left a gap over the map). `warn`:
    a failure, or what to do first, in the warning colour (the map has no result bar: a box to close is kept only
    where the planner must decide); `said(text)` is told each time it changes (the buttons beside it). On a short
    page (set_short) it has two lines at most, the rest of its words in its tooltip: more squeezed the controls."""

    def __init__(self, text: str = "", said: Optional[Callable[[str], None]] = None) -> None:
        super().__init__(text)
        self.warn = False
        self._said = said
        self._full, self._short, self._tip = text, False, ""

    def text(self) -> str:
        return self._full

    def set_short(self, short: bool) -> None:
        self._short = short
        self._fit()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def _fits(self, text: str) -> bool:
        fm = self.fontMetrics()
        room = QRect(0, 0, max(self.width(), 1), 100000)
        return fm.boundingRect(room, int(Qt.TextFlag.TextWordWrap), text).height() <= 2 * fm.lineSpacing()

    def _fit(self) -> None:
        shown = self._full
        if self._short and not self._fits(shown):
            words = shown.split()
            n = bisect.bisect_left(range(1, len(words)), True,
                                   key=lambda k: not self._fits(" ".join(words[:k]) + "..."))
            shown = " ".join(words[:max(n, 1)]) + "..."
        if shown != super().text():
            super().setText(shown)
        tip = self._full if shown != self._full else ""
        if self.toolTip() in ("", self._tip) and tip != self.toolTip():  # (a saved file's path stays; one the page
            self.setToolTip(tip)                                         #  cleared is set again: 5.0.86)
            self._tip = tip

    def setText(self, text: str, warn: bool = False) -> None:
        self._full = text
        self._fit()
        self.setVisible(bool(text))
        if warn != self.warn:                    # (restyled only when it changes: the line changes every second
            self.warn = warn                     #  while Live trains runs)
            from tpt_qt.widgets import set_warn
            set_warn(self, warn)
        if self._said is not None:
            self._said(text)


class TimeBox(QLineEdit):
    """The time shown, and a time typed in its place: `typed(text)` on Enter, or when the box is left with something
    typed in it. What the map writes meanwhile (setText, each second while it plays) waits until then; Esc puts the
    time shown back."""

    typed = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._shown = ""
        self.editingFinished.connect(self._entered)

    def setText(self, text: Optional[str]) -> None:
        self._shown = text or ""
        if not self.isModified():
            super().setText(self._shown)

    def put_back(self) -> None:
        """What was typed forgotten: the time shown again."""
        self.setModified(False)
        super().setText(self._shown)

    def _entered(self) -> None:
        if self.isModified():
            text = self.text().strip()
            self.put_back()
            if text and text != self._shown:
                self.typed.emit(text)

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.ShortcutOverride and event.key() == Qt.Key.Key_Escape and self.isModified():
            event.accept()                       # (the page's own Esc leaves it to the box)
            return True
        return super().event(event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape and self.isModified():
            self.put_back()
            return
        super().keyPressEvent(event)


def one_paragraph(text: str) -> str:
    """A message of several lines as one paragraph for the status line: a line that ends a sentence (or opens a
    list with ':') is followed by a space, a list's items by '; '."""
    out = ""
    for line in (s.strip() for s in text.splitlines()):
        if line:
            out = line if not out else f"{out} {line}" if out.endswith((".", ":", "?", ";", ",")) else f"{out}; {line}"
    return out


def map_others(shared: Sequence[str]) -> List[str]:
    """The other operators' files the map draws, out of the list every tool shares (rstools.trackmap.otherops)."""
    from rstools.trackmap.otherops import drawn_files
    return drawn_files(shared)


def save_failed(what: str, folder: str) -> str:
    """`what` (a report the map saves in the output folder) could not be saved there, in words: that folder is
    the output folder in Settings > General (Downloads when it is blank)."""
    return (f"{what} could not be saved in {folder}. Check that folder can be written to, or choose another as the "
            "output folder in Settings > General.")


def _keeps_up_down() -> tuple:
    """The controls that use Up and Down themselves: lists and tables, and boxes. (Left and Right always step the
    time: Qt's boxes leave those keys unused, and the slider is the time itself, a second a key.)"""
    from PySide6.QtWidgets import QAbstractItemView
    return (QAbstractItemView, QComboBox)


def _keeps_space() -> tuple:
    """The controls Space presses: buttons and tick boxes."""
    from PySide6.QtWidgets import QAbstractButton
    return (QAbstractButton,)


def _pass_key(key: Qt.Key, text: str, kinds: tuple) -> bool:
    """A page shortcut's key handed on to the focused control when it is one of these kinds (a box typed in counts
    as its box) and the control uses it; False when not, so the shortcut does its own thing."""
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import QApplication
    focus = QApplication.focusWidget()
    if isinstance(focus, QLineEdit) and isinstance(focus.parentWidget(), QComboBox):
        focus = focus.parentWidget()
    if not isinstance(focus, kinds):
        return False
    press = QKeyEvent(QKeyEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, text)
    QApplication.sendEvent(focus, press)
    if not press.isAccepted():                   # (left unused, as a button in no group leaves the arrows)
        return False
    QApplication.sendEvent(focus, QKeyEvent(QKeyEvent.Type.KeyRelease, key, Qt.KeyboardModifier.NoModifier, text))
    return True


REST_AFTER_MS = 120_000          # how long no track map is shown before the network's larger data is let go


def _stopped_text(stopped: bool) -> str:
    return "Stopped: the maps not yet read are kept as they were. " if stopped else ""


def _font(px: int, bold: bool = False) -> QFont:
    font = QFont("Segoe UI")
    font.setPixelSize(max(px, 1))
    font.setBold(bold)
    return font


_METRICS: Dict[Tuple[int, bool], QFontMetricsF] = {}


_WIDTHS: Dict[Tuple[str, int], float] = {}


WIDTHS_KEPT = 20000                     # words measured, kept for the next frames (forgotten all at once past this)


def _metrics(px: int, bold: bool = False) -> QFontMetricsF:
    """The map's font metrics at a pixel size (made once for each size)."""
    got = _METRICS.get((px, bold))
    if got is None:
        got = _METRICS[(px, bold)] = QFontMetricsF(_font(px, bold))
    return got


def _advance(px: int, text: str) -> float:
    """How wide text is in the map's font at px (measured once, then remembered)."""
    got = _WIDTHS.get((text, px))
    if got is None:
        if len(_WIDTHS) >= WIDTHS_KEPT:
            _WIDTHS.clear()
        got = _WIDTHS[(text, px)] = _metrics(px).horizontalAdvance(text)
    return got


def _legible(size: float, k: float) -> bool:
    from rstools.trackmap.pdfmap import legible
    return legible(size, k)


def _point(x: float, y: float):
    from PySide6.QtCore import QPoint
    return QPoint(int(x), int(y))


def _fill(box: QComboBox, items: List[str]) -> None:
    """A combo box's list made `items`, left as it is when it already holds them (a day change refilled 2,400
    trains' labels and stalled the window). The text typed in it is the caller's to set."""
    if [box.itemText(i) for i in range(box.count())] != items:
        box.clear()
        box.addItems(items)


class FollowLine(QLabel):
    """Where the train followed is. Wrapped where there is room; `brief` (a narrow window): one line, without the
    'Following 1A05 ...:' the box beside it says, shortened with an ellipsis; the whole of it is in its tooltip."""

    def __init__(self) -> None:
        super().__init__("")
        self._full, self.brief = "", False
        self.setWordWrap(True)                           # (a long journey wraps: it widened the window to 2,145 px)
        self.setMinimumWidth(80)

    def text(self) -> str:
        return self._full

    def setText(self, text: str) -> None:
        self._full = text
        self._show()

    def set_brief(self, brief: bool) -> None:
        self.brief = brief
        self.setWordWrap(not brief)
        self.setSizePolicy(QSizePolicy.Policy.Ignored if brief else QSizePolicy.Policy.Preferred,
                           QSizePolicy.Policy.Preferred)
        self._show()

    def _show(self) -> None:
        words = self._full
        if self.brief:
            words = words.partition(": ")[2] or words
            words = words[:1].upper() + words[1:]
            words = self.fontMetrics().elidedText(words, Qt.TextElideMode.ElideRight, max(self.width(), 0))
        if words != super().text():
            super().setText(words)
        self.setToolTip(self._full if self.brief else "")

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.brief:
            self._show()


class ShortWords(QObject):
    """A row whose names are said shorter (set_words) while it is too narrow for them whole: they pushed its boxes
    over each other in a small window."""

    def __init__(self, holder: QWidget) -> None:
        super().__init__(holder)
        self.holder, self.short = holder, False
        self.words: Dict[Any, Tuple[str, str]] = {}      # a label or button -> (its words, the shorter ones)
        holder.installEventFilter(self)

    def set_words(self, widget, whole: str, short: str) -> None:
        self.words[widget] = (whole, short)
        widget.setText(short if self.short else whole)

    def eventFilter(self, _obj, event) -> bool:
        if event.type() in (QEvent.Type.Resize, QEvent.Type.LayoutRequest) and self.holder.isVisible():
            self.fit()
        return False

    def fit(self) -> None:
        lay = self.holder.layout()
        if lay is None:
            return
        need = lay.minimumSize().width()
        if self.short:                                   # (what its names would take whole)
            need += sum(w.fontMetrics().horizontalAdvance(whole) - w.fontMetrics().horizontalAdvance(short)
                        for w, (whole, short) in self.words.items())
        short = need > self.holder.width()
        if short != self.short:
            self.short = short
            for w, words in self.words.items():
                w.setText(words[short])


class _TwoRowBar(QObject):
    """A bar whose last controls (`moved`) go onto a second row while `holder` is too narrow for them all: below about
    1,280 px they were squeezed over each other. Looked at again whenever the holder's size or contents change.
    `line`: a line of words between the two, at the start of the second row then, shortened to the room there.
    `spare`: the boxes' names left off when the first row is too narrow even so (each box says its own)."""

    def __init__(self, holder: QWidget, first: QHBoxLayout, second: QHBoxLayout, moved: Sequence[QWidget],
                 line: Optional[FollowLine] = None, spare: Sequence[QWidget] = ()) -> None:
        super().__init__(holder)
        self.line, self.spare = line, list(spare)
        self._line_at = first.indexOf(line) if line is not None else -1
        self.holder, self.first, self.second, self.moved = holder, first, second, list(moved)
        self.below = False
        holder.installEventFilter(self)

    def eventFilter(self, _obj, event) -> bool:
        if event.type() in (QEvent.Type.Resize, QEvent.Type.LayoutRequest):
            self.fit()
        return False

    def need(self) -> int:
        """The width every control shown needs on one row, none cut short."""
        items = [self.first.itemAt(i) for i in range(self.first.count())]
        widgets = [w for it in items if it is not None and (w := it.widget()) is not None]
        widgets += [w for w in [*self.moved, *([self.line] if self.line is not None else [])] if w not in widgets]
        shown = [w for w in widgets if not w.isHidden() or w in self.spare]
        gap = max(self.first.spacing(), 0)
        return sum(w.minimumWidth() if w is self.line else             # (its words wrap, or are shortened)
                   min(max(w.minimumSizeHint().width(), w.minimumWidth()), w.maximumWidth()) for w in shown) \
            + gap * max(len(shown) - 1, 0)

    def fit(self) -> None:
        lay = self.holder.layout()
        if lay is None:
            return
        margins = lay.contentsMargins()
        room = self.holder.width() - margins.left() - margins.right()
        below = self.need() > room
        if below != self.below:
            self._move(below)
        if self.spare:
            named = self.first.minimumSize().width() + sum(w.minimumSizeHint().width() + max(self.first.spacing(), 0)
                                                           for w in self.spare if w.isHidden())
            names = named <= room                        # (the least its boxes can be, not what they would like)
            for label in self.spare:
                label.setVisible(names)

    def _move(self, below: bool) -> None:
        self.below = below
        here, there = (self.second, self.first) if below else (self.first, self.second)
        for w in self.moved:
            there.removeWidget(w)
        if self.line is not None:
            there.removeWidget(self.line)
            self.line.set_brief(below)
            here.insertWidget(0 if below else self._line_at, self.line, 100 if below else 1)
        if below:
            here.addStretch(1)
        else:
            there.takeAt(0)                              # (the stretch that kept them at the right)
        for w in self.moved:
            here.addWidget(w)


def _narrow(box: QComboBox, chars: int) -> None:
    """A combo box as wide as `chars` characters, not its longest item (2,400 trains' labels, or a long page name,
    kept the window wider than many screens)."""
    box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumContentsLength(chars)

