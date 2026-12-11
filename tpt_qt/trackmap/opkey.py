"""The key under the track map: what the trains' colours mean, and a tick box for each operator with trains on the
map, to show or hide its trains (rstools.trackmap.operators gives the operators, their names, colours and order).
The tick boxes wrap onto at most MAX_LINES lines, each kept whole; the key's height is set when they are laid out,
never asked of Qt by width (a height-for-width widget made Qt resize the window back and forth for ever as it left
full screen)."""
from __future__ import annotations

from typing import Collection, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QCheckBox, QLayout, QLayoutItem, QMenu, QPushButton, QSizePolicy, QWidget,
                               QWidgetItem)

Item = Tuple[str, str, Optional[str]]           # (key, name, colour; None when the trains are not drawn in it)


class FlowLayout(QLayout):
    """Widgets left to right, onto the next line when the line is full (Qt has no such layout of its own)."""

    def __init__(self, parent: Optional[QWidget] = None, gap: int = 4) -> None:
        super().__init__(parent)
        self._items: List[QLayoutItem] = []
        self._gap = gap
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item: QLayoutItem) -> None:               # noqa: N802 - Qt's name
        self._items.append(item)

    def add(self, w: QWidget) -> None:
        self.addChildWidget(w)
        self.addItem(QWidgetItem(w))

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, i: int) -> Optional[QLayoutItem]:          # noqa: N802 - Qt's name
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i: int) -> Optional[QLayoutItem]:          # noqa: N802 - Qt's name
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self) -> Qt.Orientation:           # noqa: N802 - Qt's name
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:                        # noqa: N802 - Qt's name
        return False

    def heightForWidth(self, width: int) -> int:                # noqa: N802 - Qt's name
        return self._lay_out(QRect(0, 0, width, 0), False)

    def setGeometry(self, rect: QRect) -> None:                 # noqa: N802 - Qt's name
        super().setGeometry(rect)
        self._lay_out(rect, True)

    def sizeHint(self) -> QSize:                                # noqa: N802 - Qt's name
        return self.minimumSize()

    def minimumSize(self) -> QSize:                             # noqa: N802 - Qt's name
        size = QSize()
        for item in self._items:
            w = item.widget()
            if w is None or not w.isHidden():
                size = size.expandedTo(item.minimumSize())
        return size

    def _lay_out(self, rect: QRect, place: bool) -> int:
        x, y, line = rect.x(), rect.y(), 0
        for item in self._items:
            w = item.widget()
            if w is not None and w.isHidden():
                continue
            hint = item.sizeHint()
            if x > rect.x() and x + hint.width() > rect.right() + 1:
                x, y, line = rect.x(), y + line + self._gap, 0
            if place:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._gap * 3
            line = max(line, hint.height())
        return y + line - rect.y()


def _swatch(colour: str, size: int = 12) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.fillRect(1, 1, size - 2, size - 2, QColor(colour))
    p.end()
    return QIcon(pm)


MAX_LINES = 2                        # the key's tick boxes take at most this many lines; the rest are in its menu


class OperatorKey(QWidget):
    """The key: a line of words (`lead`, as the colours of lateness) and a tick box for each operator; unticking one
    hides its trains. changed(hidden) gives every operator hidden now (those not on the map too). What does not fit
    on MAX_LINES lines is ticked in the menu of its 'more' button, so the key never takes room from the map."""

    changed = Signal(object)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAccessibleName("Key: operator colours, each with a tick box to show or hide its trains")
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)   # (never widens the window)
        self.setFixedHeight(0)
        self.flow = FlowLayout(self)
        from PySide6.QtWidgets import QLabel
        self.lead = QLabel("")
        self.lead.setAccessibleName("Colours of the trains")
        self.flow.add(self.lead)
        self.lead.hide()
        self.more_button = QPushButton("")
        self.more_button.setProperty("role", "quiet")
        self.more_button.setAccessibleName("More operators")
        self.more_button.setToolTip("The operators that do not fit in the key: tick or untick each one.")
        self.more_menu = QMenu(self.more_button)
        self.more_menu.aboutToShow.connect(self._fill_more)
        self.more_button.setMenu(self.more_menu)
        self.all_button = QPushButton("Show all")
        self.all_button.setProperty("role", "quiet")
        self.all_button.setToolTip("Show the trains of every operator again.")
        self.all_button.clicked.connect(self.show_all)
        self.ticks: Dict[str, QCheckBox] = {}
        self.overflow: List[str] = []                # the operators in the 'more' menu, not shown as tick boxes
        self._items: Tuple[Item, ...] = ()
        self._hidden: frozenset = frozenset()
        self._fitted = -1
        for b in (self.more_button, self.all_button):
            self.flow.add(b)
            b.hide()

    def set_lead(self, html: str) -> None:
        if html != self.lead.text():
            self.lead.setText(html)
            self._fit()

    def set_items(self, items: Sequence[Item], hidden: Collection[str]) -> None:
        """One tick box for each operator (in the order given), ticked unless `hidden`; made again only when they
        changed."""
        items, hide = tuple(items), frozenset(hidden)
        if items == self._items and hide == self._hidden:
            return
        if items != self._items:
            for box in self.ticks.values():
                self.flow.removeWidget(box)
                box.deleteLater()
            for b in (self.more_button, self.all_button):
                self.flow.removeWidget(b)
            self.ticks = {}
            for key, name, colour in items:
                box = QCheckBox(name)
                box.setAccessibleName(f"Show {name}'s trains")
                box.setToolTip(f"Show or hide {name}'s trains. Right-click for only these.")
                if colour:
                    box.setIcon(_swatch(colour))
                box.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                box.customContextMenuRequested.connect(
                    lambda pos, k=key, b=box: self.menu_for(k).exec(b.mapToGlobal(pos)))
                box.toggled.connect(lambda on, k=key: self._ticked(k, on))
                self.flow.add(box)
                self.ticks[key] = box
            for b in (self.more_button, self.all_button):
                self.flow.add(b)
            self._items = items
        for key, box in self.ticks.items():
            box.blockSignals(True)
            box.setChecked(key not in hide)
            box.blockSignals(False)
        self._hidden = hide
        self._fit()

    def resizeEvent(self, event) -> None:                       # noqa: N802 - Qt's name
        super().resizeEvent(event)
        if self.width() != self._fitted:
            self._fit()

    def _fit(self) -> None:
        """As many tick boxes as fit on MAX_LINES lines (with Show all and the 'more' button at the end of the
        last), the rest in the 'more' menu."""
        width = max(self.width(), 200)
        self._fitted = self.width()
        step = self.flow._gap * 3
        wanted: List[QWidget] = ([self.lead] if self.lead.text() else []) + list(self.ticks.values())
        tail = [self.all_button] if any(k in self._hidden for k in self.ticks) else []
        tail_w = sum(b.sizeHint().width() + step for b in tail)
        widths = [w.sizeHint().width() for w in wanted]

        def fitting(reserve: int) -> int:
            line, x, n = 1, 0, 0
            for w in widths:
                if x > 0 and x + w > width:
                    line, x = line + 1, 0
                if line > MAX_LINES or (line == MAX_LINES and x + w + reserve > width):
                    break
                x, n = x + w + step, n + 1
            return n
        n = fitting(tail_w)
        if n < len(wanted):
            self.more_button.setText("99 more")                   # (room for the widest it says)
            n = fitting(tail_w + self.more_button.sizeHint().width() + step)
        for j, w in enumerate(wanted):
            w.setVisible(j < n)
        shown = {id(w) for w in wanted[:n]}
        self.overflow = [k for k, box in self.ticks.items() if id(box) not in shown]
        if self.overflow:
            from rstools.naming import plural
            self.more_button.setText(f"{len(self.overflow)} more")
            self.more_button.setAccessibleName(f"{plural(len(self.overflow), 'more operator')}, to show or hide")
        self.more_button.setVisible(bool(self.overflow))
        self.all_button.setVisible(bool(tail))
        self.setFixedHeight(self.flow.heightForWidth(width) if self._items or self.lead.text() else 0)

    def _fill_more(self) -> None:
        """The 'more' menu: a tick for each operator that does not fit, under its group's heading."""
        from rstools.trackmap.operators import key_group
        menu = self.more_menu
        menu.clear()
        names = {k: (n, c) for k, n, c in self._items}
        group = None
        for key in self.overflow:
            if key_group(key) != group:
                group = key_group(key)
                menu.addSection(group)
            name, colour = names.get(key, (key, None))
            act = menu.addAction(name)
            act.setCheckable(True)
            act.setChecked(key not in self._hidden)
            if colour:
                act.setIcon(_swatch(colour))
            act.toggled.connect(lambda on, k=key: self._ticked(k, on))
        menu.addSeparator()
        menu.addAction("Show all").triggered.connect(self.show_all)

    def menu_for(self, key: str) -> QMenu:
        """A tick box's right-click menu: only that operator's trains, or every operator's (made, not shown, so the
        tests can use it)."""
        menu = QMenu(self)
        name = next((n for k, n, _c in self._items if k == key), key)
        only = menu.addAction(f"Show only {name}")
        only.triggered.connect(lambda: self.only(key))
        every = menu.addAction("Show all")
        every.triggered.connect(self.show_all)
        return menu

    def _ticked(self, key: str, on: bool) -> None:
        self._say(self._hidden - {key} if on else self._hidden | {key})

    def only(self, key: str) -> None:
        """Only that operator's trains shown (of those in the key)."""
        self._say((self._hidden | set(self.ticks)) - {key})

    def show_all(self) -> None:
        self._say(frozenset())

    def _say(self, hidden) -> None:
        hidden = frozenset(hidden)
        if hidden != self._hidden:
            self.set_items(self._items, hidden)
            self.changed.emit(hidden)
