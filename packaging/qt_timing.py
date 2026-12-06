"""Measure the Qt window (tpt_qt) and compare it with the Tk app, on a private desktop of its own unless --visible.

    python packaging/qt_timing.py start [--runs 5] [--exe PATH] [--tk-exe PATH]
        start to window shown: the first run (cold) and the median of the rest (warm), Qt and Tk side by side
    python packaging/qt_timing.py idle [--seconds 10] [--exe PATH] [--tk-exe PATH]
        working set and CPU time of each app left idle after it opens
    python packaging/qt_timing.py map [--frames 400] [--shapes]
        frame times of the GPU map on a made-up busy page while it pans, zooms and plays, driven by code (no input
        is sent); --shapes also times the same page drawn with Qt Quick Shapes, for comparison
    python packaging/qt_timing.py size ZIP
        the preview zip's size

Without --exe the Qt window runs from source (python -m tpt_qt), and the Tk one from TrainPlanningTools.py.
"start to window" is from starting the process until its main window is visible (polled every 2 ms). Only
Windows' own calls are used (ctypes): nothing is installed and no key or click is sent."""
from __future__ import annotations

import ctypes
import os
import statistics
import subprocess
import sys
import time
from ctypes import wintypes as W
from typing import Dict, List, Sequence

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
QT_TITLE = "Train Planning Tools Qt 6 (preview)"
TK_TITLE = "Train Planning Tools"


# ---------------------------------------------------------------------------------------------- processes and windows
def _visible_window(pid: int, title: str) -> bool:
    """True when the process has a visible top-level window whose title starts with title."""
    u32 = ctypes.windll.user32
    found = []
    proto = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)

    def check(hwnd, _l):
        owner = W.DWORD()
        u32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and u32.IsWindowVisible(hwnd):
            buf = ctypes.create_unicode_buffer(256)
            u32.GetWindowTextW(hwnd, buf, 256)
            if buf.value.startswith(title):
                found.append(hwnd)
                return False
        return True

    u32.EnumWindows(proto(check), 0)
    return bool(found)


class _Counters(ctypes.Structure):
    _fields_ = [("cb", W.DWORD), ("PageFaultCount", W.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t), ("PrivateUsage", ctypes.c_size_t)]


def _handle(pid: int):
    k32 = ctypes.windll.kernel32
    k32.OpenProcess.restype = W.HANDLE
    return k32.OpenProcess(0x1000 | 0x0010, False, pid)     # QUERY_LIMITED_INFORMATION | VM_READ


def memory_mb(pid: int) -> Dict[str, float]:
    """Working set, its peak and private bytes of a process, in MB."""
    h = _handle(pid)
    c = _Counters(cb=ctypes.sizeof(_Counters))
    try:
        ctypes.windll.psapi.GetProcessMemoryInfo(W.HANDLE(h), ctypes.byref(c), c.cb)
    finally:
        ctypes.windll.kernel32.CloseHandle(W.HANDLE(h))
    mb = 1024 * 1024
    return {"working set": c.WorkingSetSize / mb, "peak working set": c.PeakWorkingSetSize / mb,
            "private": c.PrivateUsage / mb}


def cpu_seconds(pid: int) -> float:
    """User plus kernel time the process has used."""
    h = _handle(pid)
    t = [W.FILETIME() for _ in range(4)]
    try:
        ctypes.windll.kernel32.GetProcessTimes(W.HANDLE(h), *[ctypes.byref(x) for x in t])
    finally:
        ctypes.windll.kernel32.CloseHandle(W.HANDLE(h))
    return sum((x.dwHighDateTime << 32 | x.dwLowDateTime) for x in t[2:]) / 1e7


def _command(which: str, exe: str) -> List[str]:
    if exe:
        return [exe]
    if which == "qt":
        return [sys.executable, "-m", "tpt_qt"]
    return [sys.executable, os.path.join(ROOT, "TrainPlanningTools.py")]


def _open(which: str, exe: str, timeout: float = 60.0):
    """(process, seconds until its window was visible)."""
    title = QT_TITLE if which == "qt" else TK_TITLE
    t0 = time.perf_counter()
    proc = subprocess.Popen(_command(which, exe), cwd=ROOT)
    while time.perf_counter() - t0 < timeout:
        if _visible_window(proc.pid, title):
            return proc, time.perf_counter() - t0
        if proc.poll() is not None:
            raise SystemExit(f"{which}: the app ended (exit {proc.returncode}) before its window showed")
        time.sleep(0.002)
    proc.kill()
    raise SystemExit(f"{which}: no window after {timeout:.0f} s")


def _close(proc) -> None:
    proc.terminate()
    try:
        proc.wait(10)
    except subprocess.TimeoutExpired:
        proc.kill()


# ---------------------------------------------------------------------------------------------- measurements
def start(runs: int, exes: Dict[str, str]) -> Dict[str, Dict[str, float]]:
    out = {}
    for which, exe in exes.items():
        times = []
        for _ in range(runs):
            proc, secs = _open(which, exe)
            times.append(secs)
            time.sleep(0.5)
            _close(proc)
        out[which] = {"cold": times[0], "warm": statistics.median(times[1:]) if runs > 1 else times[0],
                      "fastest": min(times)}
    return out


def idle(seconds: float, exes: Dict[str, str]) -> Dict[str, Dict[str, float]]:
    out = {}
    for which, exe in exes.items():
        proc, _secs = _open(which, exe)
        time.sleep(3)                                     # start-up work finished
        before = cpu_seconds(proc.pid)
        time.sleep(seconds)
        used = cpu_seconds(proc.pid) - before
        out[which] = {"idle CPU %": 100 * used / seconds, **memory_mb(proc.pid)}
        _close(proc)
    return out


def map_frames(frames: int, shapes: bool) -> Dict[str, Dict[str, object]]:
    """Frame intervals of the busy sample page while code pans, zooms and plays it (each a third of frames)."""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QGuiApplication, QSurfaceFormat
    from PySide6.QtQuick import QQuickView

    from tpt_qt.trackmap import sample
    from tpt_qt.trackmap.scene import MapView
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    lines, labels, routes = sample.page()
    markers = sample.trains(routes)
    keys = list(markers)
    results: Dict[str, Dict[str, object]] = {}

    def run(view: QQuickView, step) -> Dict[str, object]:
        stamps: List[float] = []
        work: List[float] = []
        from PySide6.QtCore import QTimer
        # the frames shown are timed from the render thread (only the time is noted there); the changes come from a
        # timer on the window's thread, asking for a new picture as fast as the screen takes them
        view.frameSwapped.connect(lambda: stamps.append(time.perf_counter()), Qt.ConnectionType.DirectConnection)
        ticker = QTimer()
        ticker.setTimerType(Qt.TimerType.PreciseTimer)
        count = [0]

        def tick() -> None:
            if len(stamps) >= frames:
                ticker.stop()
                app.quit()
                return
            count[0] += 1
            t0 = time.perf_counter()
            step(count[0])
            work.append(time.perf_counter() - t0)
        ticker.timeout.connect(tick)
        ticker.start(1)
        QTimer.singleShot(120000, app.quit)           # (never waits for ever)
        app.exec()
        ticker.stop()
        gaps = [b - a for a, b in zip(stamps[10:], stamps[11:])]         # leave the first frames out
        if len(gaps) < 2:                             # Windows reported the window covered (the display off, or
            return {"frames": len(stamps),            # the screen locked): Qt draws nothing then
                    "note": "no frames were shown: run it with the display on and the window in view"}
        hz = view.screen().refreshRate() or 60.0
        budget = 1.0 / hz
        return {"frames": len(gaps), "refresh Hz": hz, "median ms": 1000 * statistics.median(gaps),
                          "95th ms": 1000 * sorted(gaps)[int(len(gaps) * 0.95)], "worst ms": 1000 * max(gaps),
                          "late frames": sum(g > budget * 1.5 for g in gaps),
                          "python per frame ms": 1000 * statistics.mean(work) if work else 0.0}

    fmt = QSurfaceFormat()
    fmt.setSamples(4)
    view = QQuickView()
    view.setFormat(fmt)
    view.resize(1600, 1000)
    item = MapView(view.contentItem())
    item.setSize(view.contentItem().size())
    t = time.perf_counter()
    item.set_page(lines, labels, QRectF(0, 0, sample.WIDTH, sample.HEIGHT))
    item.markers.set_markers(markers)
    build = time.perf_counter() - t
    view.show()
    item.setSize(view.contentItem().size())
    item.fit()
    s0, x0, y0 = item.scale_, item.dx, item.dy
    third = frames // 3

    def gpu_step(n: int) -> None:
        if n < third:                                     # pan
            item.set_view(s0 * 2, x0 - n * 4, y0 - n * 2)
        elif n < 2 * third:                               # zoom in and out about the centre
            k = 1.0 + 3.0 * abs(((n - third) % 120) - 60) / 60.0
            item.zoom_at(k * s0 / item.scale_, 800, 500)
        item.markers.move(sample.places(routes, keys, n / 60.0 * 15))   # playing at 15 min/s
        view.update()

    results["scene graph"] = {**run(view, gpu_step), "build ms": 1000 * build,
                              "triangles": item.lines.triangle_count()}
    view.close()
    if shapes:
        results["Qt Quick Shapes"] = _shapes(lines, frames, run)
    return results


def _shapes(lines, frames: int, run) -> Dict[str, object]:
    """The same strokes as Qt Quick Shapes (one ShapePath per colour and width, its strokes in a PathMultiline)."""
    from PySide6.QtCore import QUrl
    from PySide6.QtQuick import QQuickView
    by: Dict[tuple, List[str]] = {}
    for x1, y1, x2, y2, w, c in lines:
        by.setdefault((c, w), []).append(f"[Qt.point({x1:.1f},{y1:.1f}),Qt.point({x2:.1f},{y2:.1f})]")
    paths = "\n".join(
        f"ShapePath {{ strokeColor: '#{c[0]:02x}{c[1]:02x}{c[2]:02x}'; strokeWidth: {w}; fillColor: 'transparent';"
        f" PathMultiline {{ paths: [{','.join(segs)}] }} }}" for (c, w), segs in by.items())
    qml = ("import QtQuick\nimport QtQuick.Shapes\nItem { id: root; width: 1600; height: 1000;"
           " property real s: 0.4; property real dx: 0; property real dy: 0\n"
           " Shape { preferredRendererType: Shape.GeometryRenderer; antialiasing: true;"
           " transform: [Scale { xScale: root.s; yScale: root.s }, Translate { x: root.dx; y: root.dy }]\n"
           f"{paths}\n }} }}\n")
    path = os.path.join(os.environ.get("TEMP", "."), f"qt_timing_shapes_{os.getpid()}.qml")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(qml)
    try:
        view = QQuickView()
        t = time.perf_counter()
        view.setSource(QUrl.fromLocalFile(path))
        view.show()
        build = time.perf_counter() - t
        root = view.rootObject()
        third = frames // 3

        def step(n: int) -> None:
            if n < third:
                root.setProperty("dx", -n * 4.0)
            else:
                root.setProperty("s", 0.4 + 1.2 * abs(((n - third) % 120) - 60) / 60.0)

        out = {**run(view, step), "build ms": 1000 * build}
        view.close()
        return out
    finally:
        os.remove(path)


def size(zip_path: str) -> Dict[str, Dict[str, float]]:
    return {"preview zip": {"MB": os.path.getsize(zip_path) / 1024 / 1024}}


# ---------------------------------------------------------------------------------------------- report
def report(results) -> str:
    lines = []
    for name, values in results.items():
        parts = ", ".join(f"{k} {v:.3f}" if isinstance(v, float) else f"{k} {v}" for k, v in values.items())
        lines.append(f"{name}: {parts}")
    return "\n".join(lines)


def _option(args: List[str], name: str, default: str = "") -> str:
    if name in args:
        i = args.index(name)
        value = args[i + 1]
        del args[i:i + 2]
        return value
    return default


def main(argv: Sequence[str]) -> int:
    args = list(argv)
    if not args or args[0] not in ("start", "idle", "map", "size"):
        print(__doc__)
        return 2
    visible = "--visible" in args
    if visible:
        args.remove("--visible")
    if sys.platform == "win32" and not visible and args[0] != "size" and not os.environ.get("TPT_QT_TIMING_HIDDEN"):
        import run_tests
        os.environ["TPT_QT_TIMING_HIDDEN"] = "1"
        out = os.path.join(os.environ.get("TEMP", "."), f"qt_timing_{os.getpid()}.txt")
        code = run_tests.run_hidden([sys.executable, os.path.abspath(__file__), *args, "--output", out], ROOT)
        try:
            with open(out, encoding="utf-8") as fh:
                print(fh.read(), end="")
            os.remove(out)
        except OSError:
            pass
        return code
    output = _option(args, "--output")
    what = args.pop(0)
    exes = {"qt": _option(args, "--exe"), "tk": _option(args, "--tk-exe")}
    if what == "start":
        results = start(int(_option(args, "--runs", "5")), exes)
    elif what == "idle":
        results = idle(float(_option(args, "--seconds", "10")), exes)
    elif what == "map":
        results = map_frames(int(_option(args, "--frames", "400")), "--shapes" in args)
    else:
        results = size(args[0])
    text = report(results) + "\n"
    if output:
        with open(output, "w", encoding="utf-8") as fh:
            fh.write(text)
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    sys.exit(main(sys.argv[1:]))

