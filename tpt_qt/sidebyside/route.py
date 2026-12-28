"""Side by side's route pane in Qt (shown with 'Train route' ticked): the picked train's whole planned journey from an
Attune XML - a strip of its timing points with the train where the plan has it, and a table of every point with its
times, platform, line and path, junctions marked - at a time picked on the slider or in real time. The reading is
rstools.trackmap.route and every rule (rows, states, the strip's layout, stepping) is rstools.sidebyside.routeview, as
in the shared rules; this only draws."""
from __future__ import annotations

import os
import time
from typing import Any, List, Optional

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QMenu, QPushButton, QSlider,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from rstools.filetypes import dialog_filter
from rstools.sidebyside import routeview
from tpt_qt import workers


class Strip(QWidget):
    """The route's timing points along a line, the part run in the operator's colour and the train where it is."""

    def __init__(self, pane: "RoutePane") -> None:
        super().__init__(pane)
        self.pane = pane
        self.setMinimumHeight(routeview.STRIP_HEIGHT)
        self.setAccessibleName("Route strip")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def paintEvent(self, _event) -> None:
        r = self.pane.route
        if r is None or not r.points:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        fm = self.fontMetrics()
        char = max(fm.horizontalAdvance("0"), 1) * 0.5
        lay = routeview.strip_layout(r, self.pane.t, self.width(), self.height(), char, self.pane.op)
        fg = self.palette().text().color()
        y = lay.y
        p.setPen(QPen(QColor(routeview.AHEAD), 3))
        p.drawLine(QPointF(lay.ahead[0], lay.line_y), QPointF(lay.ahead[1], lay.line_y))
        p.setPen(QPen(QColor(lay.done_colour), 4))
        p.drawLine(QPointF(lay.done[0], lay.line_y), QPointF(lay.done[1], lay.line_y))
        for kind, x, end in lay.markers:
            if kind == "junction":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(routeview.JUNCTION))
                p.drawPolygon(QPolygonF([QPointF(x, y - 5), QPointF(x + 5, y), QPointF(x, y + 5), QPointF(x - 5, y)]))
            elif kind == "stop":
                rad = 5 if end else 4
                p.setPen(QPen(fg, 2))
                p.setBrush(fg if end else QColor("white"))
                p.drawEllipse(QPointF(x, y), rad, rad)
            else:
                p.setPen(QPen(QColor(routeview.AHEAD), 1))
                p.drawLine(QPointF(x, y - 3), QPointF(x, y + 3))
        for text, lx, ny, align, junction in lay.names:
            p.setPen(QColor(routeview.JUNCTION) if junction else fg)
            w = fm.horizontalAdvance(text)
            left = lx if align == "left" else lx - w if align == "right" else lx - w / 2
            p.drawText(QRectF(left, ny - fm.height() / 2, w + 2, fm.height()), Qt.AlignmentFlag.AlignVCenter, text)
        if lay.train is not None:
            tx = lay.train
            p.setPen(QPen(QColor("#9C5A00"), 1))
            p.setBrush(QColor(routeview.TRAIN))
            p.drawPolygon(QPolygonF([QPointF(tx - 7, y - 7), QPointF(tx + 9, y), QPointF(tx - 7, y + 7)]))
        p.end()

    def mousePressEvent(self, event) -> None:
        if self.pane.route is not None:
            self.pane.at(routeview.strip_time(self.pane.route, event.position().x(), self.width()))

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            self.pane.step(1 if event.key() == Qt.Key.Key_Right else -1)
        else:
            super().keyPressEvent(event)


class RoutePane(QWidget):
    def __init__(self, tab) -> None:
        super().__init__(tab)
        self.tab = tab                       # the SideTab (its files, the window's options, the track map)
        self.setAccessibleName("Train route")
        self.routes: List[Any] = []
        self.route: Any = None
        self.day: Optional[int] = None
        self.xml = ""
        self.t = 0
        self.op: Optional[str] = None
        self._req = 0
        self._want = ("", "", "")
        self._live_last = 0.0
        self._live_paused = False            # Real time stopped while the pane is hidden (carried on when shown)
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {"route": self._got}, self)
        self.lookup = QTimer(self)
        self.lookup.setSingleShot(True)
        self.lookup.timeout.connect(self._start_lookup)
        self.live_timer = QTimer(self)
        self.live_timer.setInterval(routeview.LIVE_MS)
        self.live_timer.timeout.connect(self._live_tick)
        self._build()

    def _build(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 0)
        top = QHBoxLayout()
        head = QLabel("Planned route")
        font = head.font()
        font.setBold(True)
        head.setFont(font)
        top.addWidget(head)
        self.title = QLabel("")
        self.title.setAccessibleName("Route of")
        top.addWidget(self.title, 1)
        self.op_label = QLabel("")
        self.op_label.setAccessibleName("Operator")
        top.addWidget(self.op_label)
        self.version = QComboBox()
        self.version.setAccessibleName("Version of the train")
        self.version.activated.connect(lambda _i: self._version_picked())
        top.addWidget(self.version)
        lay.addLayout(top)
        self.strip = Strip(self)
        lay.addWidget(self.strip)
        bar = QHBoxLayout()
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setAccessibleName("Time on the route")
        self.slider.valueChanged.connect(self._slid)
        bar.addWidget(self.slider, 1)
        self.live = QCheckBox("Real time")
        self.live.setChecked(bool(getattr(self.tab.window_.opts, "live_route_live", False)))
        self.live.setToolTip(routeview.LIVE_TIP)
        self.live.toggled.connect(self._live_toggled)
        bar.addWidget(self.live)
        self.time_label = QLabel("--:--")
        self.time_label.setAccessibleName("Time shown")
        self.time_label.setMinimumWidth(70)
        bar.addWidget(self.time_label)
        for text, follow in (("Show on the track map", False), ("Follow on the track map", True)):
            b = QPushButton(text)
            if follow:
                b.setToolTip(routeview.FOLLOW_TIP)
            b.clicked.connect(lambda _c=False, f=follow: self.to_map(f))
            bar.addWidget(b)
        xml = QPushButton("Plan XML...")
        xml.setToolTip(routeview.XML_TIP)
        xml.clicked.connect(self._choose_xml)
        bar.addWidget(xml)
        lay.addLayout(bar)
        self.status = QLabel(routeview.PICK)
        self.status.setWordWrap(True)
        self.status.setAccessibleName("Route status")
        lay.addWidget(self.status)
        self.table = QTreeWidget()
        self.table.setAccessibleName("Timing points")
        self.table.setRootIsDecorated(False)
        self.table.setHeaderLabels([text for _k, text, _w in routeview.COLUMNS])
        for i, (_k, _t, w) in enumerate(routeview.COLUMNS):
            self.table.setColumnWidth(i, w)
        self.table.itemDoubleClicked.connect(lambda item, _c: self._row_to_time(item))
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._row_menu)
        lay.addWidget(self.table, 1)

    # ------------------------------------------------------------------------------------------------ which train
    def xml_path(self) -> str:
        opts = self.tab.window_.opts
        return routeview.route_xml(self.tab.task_xml_files(), getattr(opts, "live_route_xml", ""),
                                   getattr(opts, "trackmap_xml", ""))

    def _choose_xml(self) -> None:
        opts = self.tab.window_.opts
        path, _f = QFileDialog.getOpenFileName(self, "Choose the Attune XML to read train routes from",
                                               os.path.dirname(getattr(opts, "live_route_xml", "") or ""),
                                               dialog_filter("xml"))
        if path:
            opts.live_route_xml = os.path.normpath(path)
            self.tab.window_.save_app_settings()
            self._want = ("", "", "")
            self.show_item(self.tab.selected_item())

    def show_item(self, item) -> None:
        """Show the route of a Side by side item's train (read in the background, once the picking rests)."""
        if item is None:
            self._forget()
            self._clear(routeview.PICK)
            return
        from rstools.trackmap.route import item_hint
        xml = self.xml_path()
        want = (xml, item.label, item.key)
        if want == self._want and self.route is not None:
            if not self.live_timer.isActive():   # (the pane hidden with Train route and shown again: Real time
                self._live_resume()              # carries on, where it stayed stopped though still ticked)
            return
        self._want = want
        code, days, near = item_hint(item.label, item.key)
        problem = routeview.lookup_problem(item.label, code, xml)
        if problem:
            self._forget()
            self._clear(problem)
            return
        self.status.setText(f"Reading {code}'s route from {os.path.basename(xml)}...")
        self._req += 1
        self._lookup = (self._req, xml, code, days, near)
        self.lookup.start(routeview.LOOKUP_MS)

    def _forget(self) -> None:
        """A lookup waiting or under way is for a train no longer picked: its answer is dropped."""
        self._req += 1
        self.lookup.stop()

    def _start_lookup(self) -> None:
        req, xml, code, days, near = self._lookup
        if req != self._req:
            return
        q = self.q

        def work() -> None:
            from rstools import errorlog
            from rstools.trackmap.route import RouteError, routes_for
            day: Optional[int] = min(days) if days else None
            try:
                found = routes_for(xml, code, day, near)
                q.put(("route", req, xml, code, found, found[0] if found else None, day, ""))
            except RouteError as exc:
                q.put(("route", req, xml, code, [], None, None, str(exc)))
            except Exception as exc:              # shown, and in the error log
                q.put(("route", req, xml, code, [], None, None, errorlog.describe(exc)))
        workers.start(work)

    def _got(self, req, xml, code, found, pick, day, error) -> None:
        if req != self._req:
            return
        if error:
            self._clear(error.splitlines()[0])
            return
        if not found or pick is None:
            self._clear(f"{code} is not a train in {os.path.basename(xml)}.")
            return
        self.xml, self.routes, self.day = xml, found, day
        self.version.clear()
        self.version.addItems([r.label() for r in found])
        self.version.setCurrentText(pick.label())
        self.version.setVisible(len(found) > 1)
        self._set_route(pick, None)

    def _version_picked(self) -> None:
        r = next((r for r in self.routes if r.label() == self.version.currentText()), None)
        if r is not None:
            self._set_route(r, None)

    def _set_route(self, route, t: Optional[int]) -> None:
        from rstools.trackmap.operators import colour, route_operator
        self.route = route
        self.op = route_operator(route.fleets, route.units, route.headcode)
        self.title.setText(routeview.title_text(route))
        self.op_label.setText(self.op or "")
        self.op_label.setVisible(bool(self.op))
        if self.op:
            self.op_label.setStyleSheet(f"background: {colour(self.op, routeview.DONE)}; color: white; padding: 0 4px")
        lo, hi = routeview.slider_range(route)
        self.slider.blockSignals(True)
        self.slider.setRange(lo, hi)
        self.slider.blockSignals(False)
        self._fill_table()
        self._live_last = time.monotonic()
        self.at(routeview.start_time(route, self.t) if t is None else t)    # (Real time starts there if it has work)

    def _clear(self, text: str) -> None:
        self.route, self.routes = None, []
        self.title.setText("")
        self.op_label.setVisible(False)
        self.version.setVisible(False)
        self.table.clear()
        self.time_label.setText("--:--")
        self.status.setText(text)
        self.strip.update()

    # ------------------------------------------------------------------------------------------------ drawing
    def _fill_table(self) -> None:
        self.table.clear()
        if self.route is None:
            return
        for values, junction in routeview.table_rows(self.route):
            item = QTreeWidgetItem(list(values))
            if junction:
                item.setForeground(0, QBrush(QColor(routeview.JUNCTION)))
            self.table.addTopLevelItem(item)

    def at(self, t: int) -> None:
        """The train at t: the time, the slider, the strip, the rows passed and the row it is at."""
        self.t = int(t)
        r = self.route
        if r is None:
            return
        from rstools.trackmap.engine import clock_day
        self.time_label.setText(clock_day(self.t))
        self.slider.blockSignals(True)
        self.slider.setValue(self.t)
        self.slider.blockSignals(False)
        states, keep = routeview.row_states(r, self.t)
        muted = self.palette().placeholderText().color()
        for i, state in enumerate(states):
            item = self.table.topLevelItem(i)
            if item is None:
                continue
            font = QFont(item.font(0))
            font.setBold(state == "now")
            for c in range(self.table.columnCount()):
                item.setFont(c, font)
                if state == "past":
                    item.setForeground(c, QBrush(muted))
                elif c > 0 or not r.points[i].junction:
                    item.setForeground(c, QBrush(self.palette().text().color()))
        if self.live.isChecked() or routeview.in_motion(r, self.t):
            row = self.table.topLevelItem(keep)
            if row is not None:
                self.table.scrollToItem(row)
        self.status.setText(routeview.status_text(r, self.t, self.live.isChecked(), self.day))
        self.strip.update()
        if not self.live_timer.isActive():        # (Real time waiting at the end: the time moved back, so it runs)
            self._live_resume()

    def step(self, direction: int) -> None:
        if self.route is not None:
            t = routeview.step_time(self.route, self.t, direction)
            if t is not None:
                self.at(t)

    def _slid(self, value: int) -> None:
        if self.route is not None:
            self.at(value)

    def _row_to_time(self, item: QTreeWidgetItem) -> None:
        if self.route is not None:
            self.at(self.route.points[self.table.indexOfTopLevelItem(item)].first)

    def _row_menu(self, pos) -> None:
        item = self.table.itemAt(pos)
        if item is None or self.route is None:
            return
        self.row_menu_for(self.table.indexOfTopLevelItem(item)).exec(self.table.viewport().mapToGlobal(pos))

    def row_menu_for(self, row: int) -> QMenu:
        """A stop's right-click menu (`row`: its row in the list): the time moved to the train there, or the place
        shown on the track map then. Made, not shown, so the tests can use it."""
        assert self.route is not None
        p = self.route.points[row]
        menu = QMenu(self)
        menu.addAction(f"Go to {routeview.hhmm(p.first)} (the train at {p.name})").triggered.connect(
            lambda _c=False: self.at(p.first))
        menu.addAction(f"Show {p.name} on the track map at {routeview.hhmm(p.first)}").triggered.connect(
            lambda _c=False: self.to_map(False, p.first))
        return menu

    # ------------------------------------------------------------------------------------------------ real time
    def _live_toggled(self, on: bool) -> None:
        self.tab.window_.opts.live_route_live = bool(on)
        self.tab.window_.save_app_settings()
        if on:
            self._live_resume()
        else:
            self.live_timer.stop()
            self._live_paused = False

    def _live_tick(self) -> None:
        if not self.live.isChecked() or self.route is None:
            self.live_timer.stop()
            return
        gone = int(time.monotonic() - self._live_last)
        if gone > 0:
            self._live_last += gone
            t = routeview.live_step(self.route, self.t, gone)   # (after a while hidden, never past the slider's end)
            t = min(t, max(self.t, routeview.slider_range(self.route)[1]))
            if t != self.t:
                self.at(t)
        if self._resting():
            self.live_timer.stop()               # the train has arrived: nothing moves until the time is moved back

    def _resting(self) -> bool:
        """Real time has nothing more to move: the train is past its end (routeview.live_step waits there)."""
        return self.route is None or routeview.live_step(self.route, self.t, 1) == self.t

    def _live_resume(self, carry_on: bool = False) -> None:
        """Real time's timer started again when it has work: ticked, a train shown, the pane shown and the train not
        yet arrived. `carry_on`: the seconds since it stopped count (the pane was only hidden)."""
        if not self.live.isChecked() or self.route is None or not self.isVisible() or self._resting():
            return
        if not carry_on:
            self._live_last = time.monotonic()
        self.live_timer.start()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._live_paused:
            self._live_paused = False
            self._live_resume(carry_on=True)

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        if self.live_timer.isActive():           # (another tool shown, or the window minimised: no ticks unseen)
            self.live_timer.stop()
            self._live_paused = True

    # ------------------------------------------------------------------------------------------------ track map
    def to_map(self, follow: bool, t: Optional[int] = None) -> None:
        r = self.route
        if r is None or not self.xml:
            return
        from tpt_qt.trackmap.window import open_view
        page = open_view(self.tab.window_)
        if follow and self.live.isChecked():
            page.play_real_time()
        page.show_train(self.xml, r.train, routeview.map_day(r, self.day), self.t if t is None else t,
                        follow=follow, near=r.start)

    def stop(self) -> None:
        self.live_timer.stop()
        self._live_paused = False
        self.lookup.stop()
