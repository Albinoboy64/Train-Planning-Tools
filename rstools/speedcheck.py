"""The map speed check (Help > Check map speed...): what this PC is, how the map's frames came while it played,
was dragged and zoomed, and a plain report a planner can send on. The window measures (tpt_qt/trackmap/speedcheck.py);
the figures, the advice and the report's words are worked out here."""
from __future__ import annotations

import ctypes
import os
import platform
import statistics
import sys
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

SMOOTH_FPS = 50          # frames a second that look smooth
SLOW_FRAME_MS = 100      # a frame this late is a visible jerk
STALL_MS = 50            # the window not answering for this long is felt (a click, a hover)


@dataclass
class Phase:
    """One part of the check: the gaps between the map's frames and how late the window's own beat came, in ms."""
    name: str
    seconds: float
    frames: List[float] = field(default_factory=list)
    late: List[float] = field(default_factory=list)
    window_cpu: float = 0.0          # seconds of the window thread's own time
    app_cpu: float = 0.0             # seconds of the whole app's time (the render thread and helpers too)

    def fps(self) -> float:
        return len(self.frames) / self.seconds if self.seconds > 0 else 0.0

    def figures(self) -> Dict[str, float]:
        gaps = sorted(self.frames) or [0.0]
        late = sorted(self.late) or [0.0]
        return {"fps": self.fps(), "median": statistics.median(gaps), "p95": _pct(gaps, 0.95), "worst": gaps[-1],
                "slow": sum(1 for g in gaps if g >= SLOW_FRAME_MS), "stall": late[-1],
                "stalls": sum(1 for x in late if x >= STALL_MS),
                "window": 100.0 * self.window_cpu / self.seconds if self.seconds else 0.0,
                "app": 100.0 * self.app_cpu / self.seconds if self.seconds else 0.0}


def _pct(values: Sequence[float], share: float) -> float:
    return values[min(len(values) - 1, int(share * len(values)))] if values else 0.0


def processor() -> str:
    """The processor's name as Windows gives it ('' when it cannot be read)."""
    if sys.platform != "win32":
        return platform.processor()
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
    except OSError:
        return platform.processor()


def memory_gb() -> Optional[float]:
    """This PC's memory in GB (None when it cannot be read)."""
    if sys.platform != "win32":
        return None

    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                    ("free", ctypes.c_ulonglong), ("page_total", ctypes.c_ulonglong),
                    ("page_free", ctypes.c_ulonglong), ("virtual_total", ctypes.c_ulonglong),
                    ("virtual_free", ctypes.c_ulonglong), ("extended", ctypes.c_ulonglong)]
    status = Status()
    status.length = ctypes.sizeof(Status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):    # type: ignore[attr-defined]
        return None
    return status.total / 2 ** 30


def on_battery() -> Optional[bool]:
    """Whether a laptop runs on its battery now (Windows slows the processor then); None when not known."""
    if sys.platform != "win32":
        return None

    class Power(ctypes.Structure):
        _fields_ = [("ac", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("percent", ctypes.c_ubyte),
                    ("saver", ctypes.c_ubyte), ("life", ctypes.c_ulong), ("full", ctypes.c_ulong)]
    power = Power()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(power)):     # type: ignore[attr-defined]
        return None
    return {0: True, 1: False}.get(power.ac)


def machine() -> Dict[str, str]:
    """This PC as the report names it."""
    gb = memory_gb()
    battery = on_battery()
    return {"Processor": processor() or "not known",
            "Logical processors": str(os.cpu_count() or "not known"),
            "Memory": f"{gb:.0f} GB" if gb else "not known",
            "Windows": f"{platform.release()} ({platform.version()})",
            "Power": "battery" if battery else "mains" if battery is False else "not known"}


def advice(phases: Sequence[Phase], graphics: Dict[str, str]) -> List[str]:
    """What the figures say, in plain words (most telling first)."""
    said: List[str] = []
    drawer = graphics.get("Drawn by", "")
    if "software" in drawer.lower():
        said.append("The map is drawn without the graphics card (software drawing), which is much slower on most "
                    "PCs. Delete the file qt-software-renderer in the app's TrainPlanningTools-data folder to try "
                    "the graphics card again.")
    if machine_power() == "battery":
        said.append("The PC runs on its battery, so Windows slows it down. Plug it in and check again.")
    for p in phases:
        f = p.figures()
        if len(p.frames) < 2:                     # (nothing moved, so nothing was drawn: not slow)
            continue
        if f["stalls"]:
            said.append(f"{p.name}: the window stopped answering {f['stalls']} times (the longest "
                        f"{f['stall']:.0f} ms), which makes clicks and hovers late.")
        if f["fps"] < SMOOTH_FPS:
            busy = "the app's own work" if f["window"] >= 60 or f["app"] >= 80 else "drawing the frames"
            said.append(f"{p.name}: {f['fps']:.0f} frames a second (smooth is {SMOOTH_FPS} or more); most of the "
                        f"time goes on {busy}.")
    if not said:
        said.append("The map kept up on this PC: every part of the check was smooth.")
    return said


def machine_power() -> str:
    battery = on_battery()
    return "battery" if battery else "mains" if battery is False else ""


def report(app: str, version: str, made: str, where: str, graphics: Dict[str, str],
           phases: Sequence[Phase]) -> str:
    """The check's report as plain text."""
    lines = [f"{app} {version} - map speed check", f"Made {made}, on {where}.", ""]
    lines += ["What this PC is"] + [f"  {k}: {v}" for k, v in {**machine(), **graphics}.items()] + [""]
    lines.append("How the map kept up")
    for p in phases:
        f = p.figures()
        if len(p.frames) < 2:
            lines.append(f"  {p.name} ({p.seconds:.0f} s): nothing moved on the map, so nothing was drawn")
            continue
        lines += [f"  {p.name} ({p.seconds:.0f} s): {f['fps']:.0f} frames a second",
                  f"    time between frames: median {f['median']:.1f} ms, 95th percentile {f['p95']:.1f} ms, "
                  f"slowest {f['worst']:.0f} ms ({f['slow']} over {SLOW_FRAME_MS} ms)",
                  f"    window answering: longest wait {f['stall']:.0f} ms ({f['stalls']} over {STALL_MS} ms)",
                  f"    processor: window {f['window']:.0f}%, whole app {f['app']:.0f}% of one core"]
    lines += ["", "What it shows"] + [f"  {s}" for s in advice(phases, graphics)]
    return "\n".join(lines) + "\n"
