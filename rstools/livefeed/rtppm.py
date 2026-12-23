"""Network Rail's live punctuality (the RTPPM feed, topic RTPPM_ALL, once a minute): the Public Performance Measure
(PPM: the share of trains arriving at their destination on time) for the country, each operator and each of its
service groups today, with the trains counted, late and cancelled or very late, and the rolling figure for the last
hour or so. RTPPM's day runs from 02:00 to 01:59.

The JSON (as the Open Rail Data wiki shows it): {"RTPPMDataMsgV1": {"RTPPMData": {"snapshotTStamp",
"NationalPage": {"NationalPPM": {...}, "Operator": [...]}, "OperatorPage": [{"Operator": {"code", "name", "Total",
"OnTime", "Late", "CancelVeryLate", "PPM": {"rag", "text"}, "RollingPPM": {"rag", "text"}}, "OprServiceGrp":
[{"name", ... the same counts}]}]}}}. The reader takes the fields it finds."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

RAG = {"G": "on target", "A": "near target", "R": "below target", "W": ""}


@dataclass
class Figure:
    name: str
    code: str = ""
    total: int = 0
    on_time: int = 0
    late: int = 0
    cancelled: int = 0              # cancelled or very late
    ppm: Optional[int] = None       # percent
    rag: str = ""                   # 'G', 'A' or 'R'
    rolling: Optional[int] = None
    groups: List["Figure"] = field(default_factory=list)

    def row(self) -> Tuple[str, str, str, str, str]:
        """(name, PPM, rolling, trains, late / cancelled) for a table."""
        return (self.name, f"{self.ppm}%" if self.ppm is not None else "", f"{self.rolling}%"
                if self.rolling is not None else "", str(self.total), f"{self.late} / {self.cancelled}")


@dataclass
class Snapshot:
    at: Optional[float] = None      # seconds since 1970
    national: Optional[Figure] = None
    operators: List[Figure] = field(default_factory=list)


def _int(v) -> int:
    try:
        return int(str(v).strip() or 0)
    except ValueError:
        return 0


def _pct(v) -> Tuple[Optional[int], str]:
    if isinstance(v, dict):
        text = str(v.get("text", "")).strip()
        try:
            return (int(float(text)) if text and float(text) >= 0 else None), str(v.get("rag", "")).strip()
        except (ValueError, OverflowError):            # (OverflowError: "inf")
            return None, str(v.get("rag", "")).strip()
    return None, ""


def _figure(d: dict, name: str = "") -> Figure:
    ppm, rag = _pct(d.get("PPM"))
    rolling, _ = _pct(d.get("RollingPPM"))
    return Figure(str(d.get("name") or name).strip(), str(d.get("code", "")).strip(), _int(d.get("Total")),
                  _int(d.get("OnTime")), _int(d.get("Late")), _int(d.get("CancelVeryLate")), ppm, rag, rolling)


def _as_list(v) -> list:
    return v if isinstance(v, list) else [v] if isinstance(v, dict) else []


def parse(body: bytes) -> Optional[Snapshot]:
    """The punctuality in one message (None when it is not an RTPPM message)."""
    try:
        data = json.loads(body.decode("utf-8", "replace"))
    except (ValueError, RecursionError):
        return None
    msg = data.get("RTPPMDataMsgV1") if isinstance(data, dict) else None
    ppm = (msg or {}).get("RTPPMData") if isinstance(msg, dict) else None
    if not isinstance(ppm, dict):
        return None
    out = Snapshot()
    try:
        out.at = int(str(ppm.get("snapshotTStamp", ""))) / 1000
    except ValueError:
        out.at = None
    nat = (ppm.get("NationalPage") or {}).get("NationalPPM") if isinstance(ppm.get("NationalPage"), dict) else None
    if isinstance(nat, dict):
        out.national = _figure(nat, "Great Britain")
    for page in _as_list(ppm.get("OperatorPage")):
        op = page.get("Operator") if isinstance(page, dict) else None
        if not isinstance(op, dict):
            continue
        fig = _figure(op)
        fig.groups = [_figure(g) for g in _as_list(page.get("OprServiceGrp")) if isinstance(g, dict)]
        out.operators.append(fig)
    out.operators.sort(key=lambda f: f.name)
    return out


GTR = ("southern", "thameslink", "great northern", "gatwick", "govia")


def table(snap: Snapshot) -> list:
    """The punctuality as rows for a table: the country, then each operator, with GTR's own operators' service
    groups under them."""
    rows = [snap.national.row()] if snap.national is not None else []
    for op in snap.operators:
        rows.append(op.row())
        if any(w in op.name.casefold() for w in GTR):
            rows += [("    " + g.name,) + g.row()[1:] for g in op.groups]
    return rows


COLUMNS = ("Operator", "PPM", "Last hour", "Trains", "Late / cancelled")


def summary(snap: Snapshot) -> str:
    """The country's punctuality in a line, for the status bar."""
    n = snap.national
    if n is None or n.ppm is None:
        return "Punctuality not known yet."
    return f"Punctuality today: {n.ppm}% of {n.total:,} trains on time" + (
        f" ({RAG[n.rag]})" if RAG.get(n.rag) else "") + (f", {n.rolling}% lately" if n.rolling is not None else "")
