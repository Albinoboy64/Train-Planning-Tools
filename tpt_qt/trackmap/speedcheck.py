"""The map speed check's measuring (the track map's Reports > Check map speed): the map shown plays, is moved
across and zoomed in and out, a few seconds each, while every frame's time and the window's own beat are noted;
then the view and play are put back as they were. The figures and the report are rstools.speedcheck's."""
from __future__ import annotations

import math
import time
from typing import Callable, Dict, List, Optional

from PySide6.QtCore import QObject, Qt, QTimer

from rstools.speedcheck import Phase

SECONDS = 5.0            # each part of the check
BEAT_MS = 4              # the window's own beat: how late it comes is how long the window could not answer
MOVE_MS = 8              # a step of the drag or zoom (as a mouse moves)
PARTS = ("Playing", "Dragged", "Zoomed")


def graphics(quick) -> Dict[str, str]:
    """How the map is drawn: Qt's graphics interface, the graphics card or software, the screen."""
    from PySide6.QtQuick import QSGRendererInterface
    said: Dict[str, str] = {}
    face = quick.rendererInterface()
    api = face.graphicsApi() if face is not None else None
    names = {QSGRendererInterface.GraphicsApi.Software: "software (Qt's own, no graphics card)",
             QSGRendererInterface.GraphicsApi.Direct3D11: "Direct3D 11",
             QSGRendererInterface.GraphicsApi.Direct3D12: "Direct3D 12",
             QSGRendererInterface.GraphicsApi.OpenGL: "OpenGL", QSGRendererInterface.GraphicsApi.Vulkan: "Vulkan"}
    said["Drawn by"] = names.get(api, str(api).split(".")[-1]) if api is not None else "not known"
    rhi = quick.rhi() if hasattr(quick, "rhi") else None
    if rhi is not None:
        try:
            device = rhi.driverInfo().deviceName
            raw = device.data() if hasattr(device, "data") else device         # (a QByteArray)
            said["Graphics"] = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
        except Exception:    # a name the report can go without
            pass
    if "software" in said["Drawn by"] or "Basic Render" in said.get("Graphics", ""):
        said["Drawn by"] += " – slow"
    screen = quick.screen()
    if screen is not None:
        size, ratio = screen.size(), screen.devicePixelRatio()
        said["Screen"] = (f"{round(size.width() * ratio)} x {round(size.height() * ratio)} pixels at "
                          f"{ratio * 100:.0f}% scale, {screen.refreshRate():.0f} Hz")
    said["Map size"] = f"{quick.width()} x {quick.height()}"
    return said


class SpeedCheck(QObject):
    """Plays, drags and zooms the map shown (page: the track map page), then calls done with the phases measured and
    how the map is drawn. Stop() ends it early, with the view put back."""

    def __init__(self, page, done: Callable[[List[Phase], Dict[str, str]], None]) -> None:
        super().__init__(page)
        self.page, self.done = page, done
        net = page.network if page.network_shown() else None
        self.map = net.map if net is not None else page.map
        self.quick = net.quick if net is not None else page.quick
        self.view0 = (self.map.scale_, self.map.dx, self.map.dy)
        self.played = page.playing
        self.phases: List[Phase] = []
        self.phase: Optional[Phase] = None
        self._last_frame = self._last_beat = self._began = 0.0
        self._cpu = (0.0, 0.0)
        self.quick.frameSwapped.connect(self._frame, Qt.ConnectionType.DirectConnection)
        self.beat = QTimer(self)
        self.beat.setTimerType(Qt.TimerType.PreciseTimer)
        self.beat.setInterval(BEAT_MS)
        self.beat.timeout.connect(self._beat)
        self.mover = QTimer(self)
        self.mover.setTimerType(Qt.TimerType.PreciseTimer)
        self.mover.setInterval(MOVE_MS)
        self.mover.timeout.connect(self._move)
        self.next_part = QTimer(self)
        self.next_part.setSingleShot(True)
        self.next_part.timeout.connect(self._next)
        self.finished = False

    def start(self) -> None:
        self.beat.start()
        self._next()

    def _frame(self) -> None:          # (on the render thread with the threaded loop: a list append only)
        now = time.perf_counter()
        if self.phase is not None and self._last_frame:
            self.phase.frames.append((now - self._last_frame) * 1000)
        self._last_frame = now

    def _beat(self) -> None:
        now = time.perf_counter()
        if self.phase is not None and self._last_beat:
            self.phase.late.append(max(0.0, (now - self._last_beat) * 1000 - BEAT_MS))
        self._last_beat = now

    def _end_phase(self) -> None:
        if self.phase is None:
            return
        self.phase.seconds = time.perf_counter() - self._began
        self.phase.window_cpu = time.thread_time() - self._cpu[0]
        self.phase.app_cpu = time.process_time() - self._cpu[1]
        self.phases.append(self.phase)
        self.phase = None

    def _next(self) -> None:
        self._end_phase()
        self.mover.stop()
        self._put_back()
        n = len(self.phases)
        if n >= len(PARTS):
            self._finish()
            return
        name = PARTS[n]
        if name == "Playing" and not self.page.playing:
            self.page.toggle_play()
            if not self.page.playing:              # (Live on, or a night view: nothing plays) - its frames only
                self.quick.update()
        if name != "Playing" and self.page.playing and not self.played:
            self.page.toggle_play()
        if name != "Playing":
            self.mover.start()
        self.phase = Phase(name, SECONDS)
        self._began = time.perf_counter()
        self._last_frame = 0.0
        self._cpu = (time.thread_time(), time.process_time())
        self.next_part.start(int(SECONDS * 1000))

    def _move(self) -> None:
        if self.phase is None:
            return
        t = time.perf_counter() - self._began
        scale, dx, dy = self.view0
        if self.phase.name == "Dragged":           # round in a circle of a third of the map's width
            r = self.quick.width() / 6
            self.map.set_view(scale, dx + r * math.cos(t * 2), dy + r * math.sin(t * 2))
        else:                                      # in to twice as near and out again
            k = 2 ** (0.5 - 0.5 * math.cos(t * 2))
            cx, cy = self.quick.width() / 2, self.quick.height() / 2
            self.map.set_view(scale * k, cx - (cx - dx) * k, cy - (cy - dy) * k)

    def _put_back(self) -> None:
        self.map.set_view(*self.view0)

    def stop(self) -> None:
        """Ended early (the page closed, or another map shown): put back, and no report."""
        if self.finished:
            return
        self.finished = True
        for timer in (self.beat, self.mover, self.next_part):
            timer.stop()
        self._disconnect()
        self._put_back()
        if self.page.playing != self.played:
            self.page.toggle_play()
        self.deleteLater()                         # (once this event is done: each check leaves nothing behind)

    def _disconnect(self) -> None:
        try:
            self.quick.frameSwapped.disconnect(self._frame)
        except (RuntimeError, TypeError):
            pass

    def _finish(self) -> None:
        self.stop()
        self.done(self.phases, graphics(self.quick))
