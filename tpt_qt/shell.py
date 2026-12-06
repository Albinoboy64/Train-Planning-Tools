"""The main window: the tools rail on the left, the chosen tool's page beside it and the status bar below.

Stock Tools and the track map are in this preview; the other tools are listed greyed out, so the rail reads as it
will once they are ported."""
from __future__ import annotations

from typing import Dict, List, Tuple

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QHBoxLayout, QLabel, QMainWindow, QSizePolicy, QStackedWidget,
                               QToolButton, QVBoxLayout, QWidget)

from tpt_qt import APP_TITLE

# (key, name, in this preview)
TOOLS: List[Tuple[str, str, bool]] = [
    ("stock", "Stock Tools", True),
    ("stats", "Stats Pack", False),
    ("timing", "Timing Tools", False),
    ("live", "Live View", False),
    ("trackmap", "Track map", True),
]
NOT_YET = "Not in this preview yet"


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.setObjectName("main")
        body = QWidget(self)
        row = QHBoxLayout(body)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.rail = QWidget(body)
        self.rail.setObjectName("rail")
        self.rail.setAccessibleName("Tools")
        column = QVBoxLayout(self.rail)
        column.setContentsMargins(6, 8, 6, 8)
        column.setSpacing(2)
        self.pages = QStackedWidget(body)
        self.pages.setAccessibleName("Tool page")
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: Dict[str, QToolButton] = {}
        self.page_of: Dict[str, int] = {}
        for key, name, ready in TOOLS:
            button = QToolButton(self.rail)
            button.setText(name)
            button.setAccessibleName(name)
            button.setCheckable(True)
            button.setAutoRaise(True)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            if ready:
                self.page_of[key] = self.pages.addWidget(self._placeholder(name))
                button.clicked.connect(lambda _c=False, k=key: self.show_tool(k))
                self.group.addButton(button)
            else:
                button.setEnabled(False)
                button.setToolTip(NOT_YET)
                button.setAccessibleDescription(NOT_YET)
            self.buttons[key] = button
            column.addWidget(button)
        column.addStretch(1)
        row.addWidget(self.rail)
        row.addWidget(self.pages, 1)
        self.setCentralWidget(body)
        self.statusBar().showMessage("Ready")
        self.resize(1100, 720)
        self.show_tool("stock")

    def _placeholder(self, name: str) -> QWidget:
        page = QWidget(self.pages)
        page.setAccessibleName(name)
        lay = QVBoxLayout(page)
        label = QLabel(f"{name} comes to this preview in a later version.", page)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(label)
        return page

    def show_tool(self, key: str) -> None:
        """Show a tool's page and mark its rail entry ('stock', 'trackmap'); a greyed tool is left alone."""
        if key not in self.page_of:
            return
        self.buttons[key].setChecked(True)
        self.pages.setCurrentIndex(self.page_of[key])

    def current_tool(self) -> str:
        index = self.pages.currentIndex()
        return next(k for k, i in self.page_of.items() if i == index)
