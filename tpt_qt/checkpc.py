"""Help > Check this PC... (stage 2 of the plan to 5.0): the window for rstools.checkpc. The check itself runs on a
helper thread; the map's speed is measured here at the end (on the track map's network, as the track map's Reports >
Check map speed
does), then the report is saved to the output folder and shown."""
from __future__ import annotations

import threading
from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QDialog, QGridLayout, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
                               QVBoxLayout, QWidget)

from rstools.filetypes import dialog_filter
from tpt_qt import APP_TITLE, workers
from tpt_qt.widgets import FileBox, card, dialog_layout, note, open_files

FILTERS = {"xml": dialog_filter("xml"), "vpt": dialog_filter("vpt"), "trent": dialog_filter("trent"),
           "cwn_a": dialog_filter("cwn"), "cwn_b": dialog_filter("cwn")}               # (rstools.filetypes)
MAP_WAIT_MS = 2000                 # the network's first drawing before it is asked whether it has finished loading
MAP_STEP_MS = 250                  # how often it is asked
MAP_MOST_WAIT_MS = 60000           # measured anyway after this long


class CheckPCDialog(QDialog):
    def __init__(self, shell: Any, output_dir: str = "") -> None:
        super().__init__(shell)
        from rstools.checkpc.check import ROLES
        from tpt_qt.dialogs import heading, mono
        self.shell, self.output_dir = shell, output_dir
        self.setWindowTitle(f"{APP_TITLE} - Check this PC")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        from tpt_qt.widgets import fit_window, scrolled
        foot = dialog_layout(self)
        lay = scrolled(foot)
        lay.addWidget(heading("Check this PC"))
        lay.addWidget(note(
            "Runs the sample files built into the app through every tool and compares each output with its expected "
            "result, opens the outputs in Excel and Word, times the app's start, a save and the map, tries the "
            "network addresses the app uses and sums up the error log. It takes a few minutes. The report is saved "
            "to your output folder; it holds no user name, PC name, file name or file contents, so it can be sent "
            "home by email or OneDrive."))
        own = card("Your own files (optional)")
        grid = QGridLayout()
        self.boxes: Dict[str, FileBox] = {}
        for row, (key, label) in enumerate(ROLES.items()):
            box = FileBox(label, lambda: [], open_files(f"Choose the {label[0].lower() + label[1:]}", FILTERS[key]))
            grid.addWidget(QLabel(label + ":"), row, 0)
            grid.addWidget(box, row, 1)
            self.boxes[key] = box
        inner = QVBoxLayout()
        inner.addWidget(note("To run your own files as well, choose them here. The report gives only pass or fail, "
                             "counts, times and a fingerprint of each output, to set against the same files run at "
                             "home (check-pc --compare)."))
        inner.addLayout(grid)
        own.setLayout(inner)
        lay.addWidget(own)
        self.office = QCheckBox("Open the outputs in Excel and Word")
        self.office.setChecked(True)
        self.office.setToolTip("Excel and Word open each output by themselves, out of sight, and close it again. "
                               "Your own open workbooks are left alone.")
        self.map_tick = QCheckBox("Measure the map's speed (the network view plays, moves and zooms for 15 seconds)")
        self.map_tick.setChecked(True)
        for tick in (self.office, self.map_tick):
            lay.addWidget(tick)
        self.state = QLabel("")
        self.state.setWordWrap(True)
        self.state.setAccessibleName("Progress")
        lay.addWidget(self.state)
        self.box = QPlainTextEdit()
        self.box.setReadOnly(True)
        self.box.setFont(mono())
        self.box.setAccessibleName("PC check report")
        self.box.setMinimumSize(560, 240)
        lay.addWidget(self.box, 1)
        bar = QHBoxLayout()
        self.run_button = QPushButton("Check this PC")
        self.run_button.setProperty("role", "primary")
        self.run_button.setDefault(True)
        self.stop_button = QPushButton("Stop")
        self.stop_button.setEnabled(False)
        self.open_button = QPushButton("Open report")
        self.open_button.setEnabled(False)
        self.send_button = QPushButton("Send to my other PC")
        self.send_button.setEnabled(False)
        self.send_button.setToolTip("Send the report home (or to work) through the file exchange set up in Settings > "
                                    "Accounts and keys.")
        self.send_button.setVisible(self._exchange_ready())     # (as the Open menu: only once it is set up)
        close = QPushButton("Close")
        for b in (self.run_button, self.stop_button, self.open_button, self.send_button):
            bar.addWidget(b)
        bar.addStretch(1)
        bar.addWidget(close)
        foot.addLayout(bar)
        fit_window(self, 800)
        self.run_button.clicked.connect(self.start)
        self.stop_button.clicked.connect(self.stop)
        self.open_button.clicked.connect(self.open_report)
        self.send_button.clicked.connect(self.send_report)
        close.clicked.connect(self.close)
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {"say": self.state.setText, "done": self.checked}, self)
        self.halt = threading.Event()
        self.outcome: Any = None
        self.saved = ""
        self._speed: Any = None
        self.finished.connect(self._closed)

    def chosen(self) -> Dict[str, str]:
        return {k: b.edit.text().strip().strip('"') for k, b in self.boxes.items() if b.edit.text().strip()}

    def start(self) -> None:
        import os

        from rstools.checkpc import check
        missing = [p for p in self.chosen().values() if not os.path.isfile(p)]
        if missing:
            self.state.setText("A file chosen could not be found. Check the boxes and try again.")
            return
        opts = check.Options(office=self.office.isChecked(), real=self.chosen(), output_folder=self.output_dir)
        self.halt.clear()
        self.run_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.open_button.setEnabled(False)
        self.send_button.setEnabled(False)       # (a second run: never the last run's report)
        self.box.clear()
        self.state.setText("Starting the check...")

        def work() -> None:
            try:
                outcome = check.run(opts, say=lambda text: self.q.put(("say", text)), stop=self.halt)
            except Exception as exc:          # noqa: BLE001 - shown, and written to the error log
                self.q.put(("done", None, workers.problem(exc)))
            else:
                self.q.put(("done", outcome, ""))
        workers.start(work, "tpt-check-pc")

    def stop(self) -> None:
        self.halt.set()
        self.stop_button.setEnabled(False)
        self.state.setText("Stopping after the step under way...")
        if self._speed is not None:              # (the map's speed check ends without a report of its own: the
            self._end_speed()                    # report is saved without the map's line)
            self.outcome.map_text = "not measured (stopped)"
            self.save()

    def _end_speed(self) -> None:
        """The map's speed check stopped early and the map put back (Stop, or the window closed)."""
        speed, self._speed = self._speed, None
        if speed is None:
            return
        speed.stop()
        page = self.shell.page("trackmap") if hasattr(self.shell, "page") else None
        if page is not None:
            self._put_map_back(page)

    def _closed(self) -> None:
        self.halt.set()                          # (a check still going stops between two steps)
        self._end_speed()

    def checked(self, outcome: Any, problem: str) -> None:
        if outcome is None:
            self._finish_buttons()
            self.state.setText(problem)
            return
        self.outcome = outcome
        if self.map_tick.isChecked() and not outcome.stopped:
            self.measure_map()
        else:
            self.save()

    # ------------------------------------------------------------------------------------------- the map's speed
    def measure_map(self) -> None:
        """The track map's network shown, given a few seconds to draw, then played, moved and zoomed
        (tpt_qt/trackmap/speedcheck.py)."""
        page = self.shell.page("trackmap") if hasattr(self.shell, "page") else None
        if page is None or not hasattr(page, "show_network"):
            self.outcome.map_text = "not measured (no track map)"
            self.save()
            return
        self.state.setText("Measuring the map's speed on the network view: leave the mouse still for about "
                           "half a minute...")
        self._tool_before = self.shell.current_tool() if hasattr(self.shell, "current_tool") else ""
        self.shell.show_tool("trackmap", remember=False)      # (the app still opens on the planner's own tool)
        shown = page.network_shown()
        page.show_network(True)
        net = page.network
        if net is None:
            self.outcome.map_text = "not measured (the network could not be shown)"
            self.save()
            return
        self._map_before: Tuple[bool, Optional[Tuple[float, float, float]]] = (
            shown, (net.map.scale_, net.map.dx, net.map.dy))
        self._map_waited = 0
        self._place_map(net)
        QTimer.singleShot(MAP_WAIT_MS, lambda: self._when_drawn(page))

    def _place_map(self, net: Any) -> None:
        """The same place and zoom on every PC (rstools.checkpc.check.MAP_PLACE)."""
        from rstools.checkpc.check import MAP_PLACE
        _title, x, y, scale = MAP_PLACE
        s = min(max(scale, net.map.MIN_SCALE), net.map.MAX_SCALE)
        net.map.set_view(s, net.map.width() / 2 - x * s, net.map.height() / 2 - y * s)

    def _when_drawn(self, page: Any) -> None:
        """Measured only once the network has finished loading and drawing there (the first showing reads the
        railway, its details and the background map: measured during that, a fast PC looked slow), at most
        MAP_MOST_WAIT_MS after it was shown."""
        from tpt_qt.widgets import alive
        if not alive(self) or self.halt.is_set():
            self._speed_start(page)
            return
        net = page.network
        busy = net is not None and (net.busy() or getattr(net, "_bg_making", False)
                                    or not net.map.lines.settled() or net.map.animating())
        self._map_waited += MAP_STEP_MS
        if busy and self._map_waited < MAP_MOST_WAIT_MS:
            QTimer.singleShot(MAP_STEP_MS, lambda: self._when_drawn(page))
            return
        if net is not None:
            self._place_map(net)                 # (set again with everything there, then a moment to draw it)
        QTimer.singleShot(MAP_STEP_MS * 4, lambda: self._speed_start(page))

    def _speed_start(self, page: Any) -> None:
        from tpt_qt.trackmap import speedcheck
        from tpt_qt.widgets import alive
        if not alive(self):
            self._put_map_back(page)             # (closed while the map drew: put back all the same)
            return
        if self.halt.is_set():
            self._put_map_back(page)
            self.outcome.map_text = "not measured (stopped)"
            self.save()
            return
        self._speed = speedcheck.SpeedCheck(page, self._speed_done)
        self._speed.start()

    def _put_map_back(self, page: Any) -> None:
        """The map as it was before the check: the network's own view, and the track diagram if it was shown."""
        shown, view = getattr(self, "_map_before", (True, None))
        net = getattr(page, "network", None)
        if net is not None and view is not None:
            net.map.set_view(*view)
        if not shown and hasattr(page, "show_network"):
            page.show_network(False)
        before = getattr(self, "_tool_before", "")
        if before and before != "trackmap" and hasattr(self.shell, "current_tool") \
                and self.shell.current_tool() == "trackmap":
            self.shell.show_tool(before, remember=False)       # (back to the page the check was started from)
        self._tool_before = ""

    def _speed_done(self, phases: List[Any], graphics: Dict[str, str]) -> None:
        from tpt_qt.widgets import alive
        self._speed = None
        page = self.shell.page("trackmap") if hasattr(self.shell, "page") else None
        if page is not None:
            self._put_map_back(page)
        if not alive(self):
            return
        self.outcome.map_text = map_words(phases, graphics)
        self.raise_()
        self.activateWindow()
        self.save()

    # ----------------------------------------------------------------------------------------------- the report
    def save(self) -> None:
        from rstools.checkpc import check
        text = check.report_text(self.outcome)
        self.box.setPlainText(text)
        try:
            self.saved = check.save_report(text, self.output_dir)
        except OSError as exc:
            from rstools import errorlog
            self.state.setText(errorlog.file_problem(exc) or "The report could not be saved. Copy it from here "
                                                             "instead.")
        else:
            self.state.setText(f"Done. The report is saved as {self.saved}")
            self.open_button.setEnabled(True)
            self.send_button.setEnabled(True)
        self._finish_buttons()

    def _finish_buttons(self) -> None:
        self.run_button.setEnabled(True)
        self.stop_button.setEnabled(False)

    def _exchange_ready(self) -> bool:
        watch = getattr(self.shell, "exchange_watch", None)
        try:
            return watch is not None and bool(watch.ready())
        except Exception:                        # noqa: BLE001 - an exchange file it cannot read: no Send button
            return False

    def send_report(self) -> None:
        if self.saved:
            self.shell.exchange_watch.send([self.saved], self)

    def open_report(self) -> None:
        if self.saved:
            from tpt_qt.winhost import open_path
            open_path(self.saved)


def map_words(phases: List[Any], graphics: Dict[str, str]) -> str:
    """The map's speed in a line: frames a second while playing, dragged and zoomed, and how it is drawn."""
    from rstools.checkpc.check import MAP_PLACE
    parts = [f"{p.name.lower()} {p.fps():.0f} frames a second" for p in phases if p.fps() >= 0.5]   # (playing with
    #                                     no trains to move draws almost nothing: that part then says nothing)
    how = graphics.get("Drawn by", "")
    screen = graphics.get("Screen", "")
    about = [MAP_PLACE[0]] + ([f"drawn by {how}" + (f", {screen}" if screen else "")] if how else [])
    return "; ".join(parts) + f" ({', '.join(about)})"


def check_pc(parent: QWidget, output_dir: str = "") -> Optional[QDialog]:
    """Help > Check this PC...: one window only (an open one is brought to the front)."""
    from tpt_qt.dialogs import _one
    if (open_ := _one(parent, "check_pc_win")) is not None:
        return open_
    win = CheckPCDialog(parent, output_dir)
    parent.check_pc_win = win                     # type: ignore[attr-defined]
    win.show()
    return win
