"""The window's place in the Windows shell, through the app's existing ctypes code: progress on its taskbar
button (rstools.taskbar, by window handle), the Stop button in its taskbar preview and Windows notifications
(rstools.winshell) and the Recent outputs jump list (rstools.jumplist).

The window is not subclassed: Qt hands its native messages to MainWindow.nativeEvent, which passes them to
winshell.handle_message here. That runs inside Qt's own event handling, as any event does, so no ctypes callback
ever calls Qt (with Tk, a callback that called the toolkit ended Python outright)."""
from __future__ import annotations

import ctypes
import os
import sys
from typing import Callable, Optional, Sequence

from rstools import jumplist, taskbar, winshell


class _MSG(ctypes.Structure):
    _fields_ = [("hwnd", ctypes.c_void_p), ("message", ctypes.c_uint), ("wParam", ctypes.c_size_t),
                ("lParam", ctypes.c_ssize_t)]


class Host:
    """One main window's shell parts. hwnd(): its Windows handle (int(window.winId())); on_stop: the preview's
    Stop button was pressed; busy(): whether any run still goes (one run ending leaves Stop for another)."""

    def __init__(self, hwnd: Callable[[], int], on_stop: Callable[[], None],
                 busy: Optional[Callable[[], bool]] = None) -> None:
        self._hwnd, self.on_stop, self.busy = hwnd, on_stop, busy
        self.attached = False

    def attach(self) -> bool:
        if sys.platform == "win32" and not self.attached:
            self.attached = winshell.attach(self._hwnd())
        return self.attached

    def native(self, event_type, message) -> Optional[int]:
        """A native message (nativeEvent's arguments): winshell's result when it is one of its own, else None."""
        if not self.attached or bytes(event_type) != b"windows_generic_MSG":
            return None
        try:
            msg = _MSG.from_address(int(message))
        except (TypeError, ValueError):
            return None
        return winshell.handle_message(msg.message, int(msg.wParam), int(msg.lParam), self._later)

    def _later(self, what: str) -> None:
        """A shell event heard inside Windows' message handling (native): handed to the window once that has
        returned, never acted on there (CLAUDE.md: a window procedure never calls back into Qt)."""
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, lambda: self._event(what))

    def _event(self, what: str) -> None:
        if what == "stop":
            self.on_stop()

    def progress(self, fraction: Optional[float]) -> None:
        taskbar.show_hwnd(self._hwnd(), fraction)

    def failed(self) -> None:
        taskbar.failed_hwnd(self._hwnd())

    def clear(self, keep_failed: bool = False) -> None:
        taskbar.clear_hwnd(self._hwnd(), keep_failed)

    def has_failed(self) -> bool:
        return taskbar.has_failed_hwnd(self._hwnd())

    def running(self, on: bool) -> None:
        """The taskbar preview's Stop button shown while a run goes (any run, not only the one calling)."""
        winshell.thumb_stop(on or bool(self.busy is not None and self.busy()))

    def notify(self, title: str, text: str, ok: bool = True) -> bool:
        return winshell.notify(title, text, ok)

    def flash(self) -> bool:
        return taskbar.flash(self._hwnd())

    def recent(self, paths: Sequence[str]) -> bool:
        return jumplist.update(list(paths))

    def detach(self) -> None:
        if self.attached:
            winshell.remove_tray()
            winshell.detach()
            self.attached = False


def open_path(path: str) -> str:
    """Open an output or a folder as if double-clicked: only folders and document files, never a program or
    script. '' when opened, else the message to show."""
    from cwn_compare.stock_specs import OPENABLE
    if not (os.path.isdir(path) or os.path.splitext(path)[1].lower() in OPENABLE):
        return ("This kind of file is not opened from the app (only folders, workbooks, PDF, Word and text files):"
                f"\n{path}")
    try:
        os.startfile(path)  # type: ignore[attr-defined]
    except (OSError, AttributeError):
        return f"This could not be opened from the app:\n{path}\n\nOpen it from File Explorer instead."
    return ""
