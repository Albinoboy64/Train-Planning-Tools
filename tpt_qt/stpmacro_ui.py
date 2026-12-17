"""Help > Make the STP macro workbook... (rstools.stpmacro): a small window that makes the workbook with this PC's
Excel on a helper thread, then offers its folder. The owner copies it to the shared drive by hand."""
from __future__ import annotations

import os
from typing import Any, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from tpt_qt import APP_TITLE, theme, workers
from tpt_qt.widgets import note


class MacroDialog(QDialog):
    def __init__(self, shell: Any, output_dir: str = "") -> None:
        super().__init__(shell)
        from tpt_qt.dialogs import heading
        self.shell, self.output_dir, self.path = shell, output_dir, ""
        self.setWindowTitle(f"{APP_TITLE} - STP macro workbook")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(theme.PAGE_PAD, theme.PAGE_PAD, theme.PAGE_PAD, theme.PAGE_PAD)
        lay.setSpacing(theme.GAP)
        lay.addWidget(heading("STP macro workbook"))
        lay.addWidget(note(
            "Makes the macro workbook for STP planners, who do not have the app, in your output folder. For now it "
            "is a trial: copy it to the shared drive, open it from there and press Run the trial, to check Excel "
            "runs its macros. It is made with this PC's Excel, which needs Trust access to the VBA project object "
            "model ticked (File > Options > Trust Center > Trust Center Settings > Macro Settings)."))
        self.state = QLabel("")
        self.state.setWordWrap(True)
        self.state.setAccessibleName("Progress")
        self.state.setMinimumWidth(520)
        lay.addWidget(self.state)
        bar = QHBoxLayout()
        self.make_button = QPushButton("Make the workbook")
        self.make_button.setProperty("role", "primary")
        self.make_button.setDefault(True)
        self.make_button.clicked.connect(self.start)
        self.folder_button = QPushButton("Open folder")
        self.folder_button.setEnabled(False)
        self.folder_button.clicked.connect(self.open_folder)
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        bar.addWidget(self.make_button)
        bar.addWidget(self.folder_button)
        bar.addStretch(1)
        bar.addWidget(close)
        lay.addLayout(bar)
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {"done": self._done}, self)

    def start(self) -> None:
        from rstools import stpmacro
        self.make_button.setEnabled(False)
        self.folder_button.setEnabled(False)
        self.state.setText("Making the workbook with Excel. This takes up to a minute...")

        def work() -> None:
            try:
                path = stpmacro.build(self.output_dir)
            except Exception as exc:          # noqa: BLE001 - shown, and written to the error log if unexpected
                self.q.put(("done", "", workers.problem(exc)))
            else:
                self.q.put(("done", path, ""))
        workers.start(work, "tpt-stp-macro")

    def _done(self, path: str, problem: str) -> None:
        self.make_button.setEnabled(True)
        if problem:
            self.state.setText(problem)
            return
        self.path = path
        self.state.setText(f"Saved as {os.path.basename(path)} in {os.path.dirname(path)}. Copy it to the shared "
                           "drive to try it.")
        self.folder_button.setEnabled(True)
        opened = getattr(self.shell, "open_outputs", None)
        if opened is not None:
            opened([path], saved=[path])

    def open_folder(self) -> None:
        opened = getattr(self.shell, "open_outputs", None)
        if self.path and opened is not None:
            opened([os.path.dirname(self.path)], force=True, remember=False)


def make_macro(parent: QWidget, output_dir: str = "") -> Optional[QDialog]:
    """Help > Make the STP macro workbook...: one window only (an open one is brought to the front)."""
    from tpt_qt.dialogs import _one
    if (open_ := _one(parent, "stp_macro_win")) is not None:
        return open_
    win = MacroDialog(parent, output_dir)
    parent.stp_macro_win = win                     # type: ignore[attr-defined]
    win.show()
    return win
