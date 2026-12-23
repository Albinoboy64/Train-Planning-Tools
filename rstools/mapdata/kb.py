"""National Rail Enquiries' Knowledgebase feeds on the Rail Data Marketplace, each fetched with the planner's own
address and key for that product (Settings > Accounts and keys; rstools.livefeed.account): the incidents
(rstools.mapdata.works), the stations (version 4: each station's CRS, TIPLOCs, staffing and step-free access, for
the network's place cards) and the national service indicator (version 4: each operator's service status). The
formats are National Rail's 'Knowledgebase Data Feeds Specification' (RSPS5050)."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

from rstools.plainerror import because
from rstools import limits

PRODUCTS = {"incidents": "Knowledgebase Incidents", "stations": "Knowledgebase Stations",
            "status": "Knowledgebase National Service Indicator"}
STAFFING = {"fulltime": "Staffed full time", "parttime": "Staffed part time", "unstaffed": "Unstaffed"}
STEP_FREE = {"wholestation": "Step-free: the whole station", "partialstation": "Step-free: part of the station",
             "allplatforms": "Step-free: every platform", "nopartofstation": "Not step-free",
             "unknown": "Step-free access not known"}


# The stations feed is one file a station operator: an address with {TOC} in it is fetched for each of these
# (GTR's first). An operator the feed does not know is refused (error 403), the same as a wrong key, so a refusal
# of one is skipped, and only a refusal of every one is the planner's to fix.
OPERATORS = ("SN", "GX", "TL", "GN", "AW", "CC", "CH", "EM", "ES", "GR", "GW", "HX", "IL", "LE", "LM", "LO", "LT",
             "ME", "NR", "NT", "SE", "SR", "SW", "TP", "VT", "XC", "XR")
GZIP = bytes((0x1F, 0x8B))


class KbError(Exception):
    """Plain words for the planner: a Knowledgebase feed could not be had or read (`code`: the HTTP error, when
    the Rail Data Marketplace gave one)."""

    def __init__(self, message: str, code: int = 0):
        super().__init__(message)
        self.code = code


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def child(el, *path: str):
    """The first descendant along `path` (local names, any namespace); None when there is none."""
    here = el
    for step in path:
        here = next((e for e in here if local(e.tag) == step), None)
        if here is None:
            return None
    return here


def text(el, *path: str) -> str:
    got = child(el, *path)
    return " ".join((got.text or "").split()) if got is not None else ""


def fetch(product: str, url: str, key: str, limit: str = "WEB_LAYER_MAX_BYTES", opener: Optional[Callable] = None,
          timeout: float = 60.0) -> bytes:
    """One Knowledgebase feed: a GET of the planner's address with their key in the x-apikey header (as HSP's).
    KbError in plain words when it cannot be had."""
    import http.client
    import urllib.error
    import urllib.request              # (web code, loaded only when a feed is asked for)
    name = PRODUCTS.get(product, product)
    url, key = (url or "").strip(), (key or "").strip()
    if not url or not key:
        raise KbError(f"Add the address and key for {name} in Settings > Accounts and keys.")
    if not url.lower().startswith("https://"):
        raise KbError(f"The address for {name} must start with https://. Check it in Settings > Accounts and "
                      "keys.")
    req = urllib.request.Request(url, headers={"Accept": "application/xml", "User-Agent": "TrainPlanningTools-kb"})
    req.add_unredirected_header("x-apikey", key)        # (to that address only: never carried on to a redirect)
    most = limits.get(limit)
    try:
        with (opener or urllib.request.urlopen)(req, timeout=timeout) as resp:
            raw = resp.read(most + 1)
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        if code in (401, 403):
            raise KbError(f"The Rail Data Marketplace refused the key (error {code}). Check the key for {name} in "
                          f"Settings > Accounts and keys, and that you are subscribed to {name}.", code) from None
        if code == 404:
            raise KbError(f"The address for {name} was not found (error 404). Check it in Settings > Accounts and "
                          "keys.", code) from None
        raise KbError(f"The Rail Data Marketplace did not answer (error {code}). Try again in a few minutes.",
                      code) from None
    except (urllib.error.URLError, OSError, http.client.HTTPException) as exc:
        # (HTTPException: an answer cut off part way, IncompleteRead, which is not an OSError)
        raise KbError("The Rail Data Marketplace could not be reached. Check this PC is online, then try again."
                      ) from exc
    if len(raw) > most:
        raise KbError(f"{name} is {limits.over(limit)}.")
    raw = _ungzip(raw, limit, name)
    if raw.lstrip()[:1] in (b"{", b"["):
        raise KbError(f"The answer was not {name}'s XML (it looks like JSON). Check its address in Settings > "
                      "Accounts and keys.")
    return raw


def _ungzip(raw: bytes, limit: str, name: str) -> bytes:
    """The Rail Data Marketplace sends its Knowledgebase files gzipped whatever is asked for: unpacked here, never
    to more than the File limit `limit` (so a small answer cannot unpack to fill the memory)."""
    if not raw.startswith(GZIP):
        return raw
    import zlib
    from rstools import limits
    most = limits.get(limit)
    unpack = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        out = unpack.decompress(raw, most + 1)
    except zlib.error:
        raise KbError(f"{name} came packed but could not be unpacked. Try again in a few minutes.") from None
    if len(out) > most or unpack.unconsumed_tail:
        raise KbError(f"{name} is {limits.over(limit)}.")
    return out


def fetch_stations(url: str, key: str, opener: Optional[Callable] = None, timeout: float = 120.0,
                   progress: Callable[[str, int, int], None] = lambda code, n, of: None) -> Dict[str, StationInfo]:
    """Every station of the stations feed, by TIPLOC. An address with {TOC} in it (the feed's own form: one file a
    station operator) is fetched for each of OPERATORS; one without is a single file."""
    if "{toc}" not in (url or "").lower():
        return stations(fetch("stations", url, key, limit="KB_STATIONS_MAX_BYTES", opener=opener, timeout=timeout))
    import re
    found: Dict[str, StationInfo] = {}
    refused: Optional[KbError] = None
    for n, code in enumerate(OPERATORS, 1):
        progress(code, n, len(OPERATORS))
        try:
            data = fetch("stations", re.sub(r"(?i)\{toc\}", code, url), key, limit="KB_STATIONS_MAX_BYTES",
                         opener=opener, timeout=timeout)
        except KbError as exc:
            if exc.code in (403, 404):     # an operator with no file of its own (or a wrong key: see below)
                refused = refused or exc
                continue
            raise
        for tip, info in stations(data).items():
            found.setdefault(tip, info)
    if not found and refused is not None:
        raise refused
    return found


def _root(data: bytes, name: str):
    import xml.etree.ElementTree as ET

    from rstools import safexml
    try:
        return safexml.fromstring(data, name)
    except ET.ParseError as exc:
        raise KbError(f"{name} could not be read as XML ({because(exc)}).") from None


# ----------------------------------------------------------------------------------------------- stations
@dataclass
class StationInfo:
    crs: str
    name: str
    tiplocs: List[str] = field(default_factory=list)
    operator: str = ""
    staffing: str = ""                  # STAFFING's key ('fulltime'...), '' when not given
    step_free: str = ""                 # STEP_FREE's key
    step_note: str = ""

    def rows(self) -> List[Tuple[str, str]]:
        """(heading, text) for the place's Details: the station's staffing and step-free access."""
        out = []
        if self.staffing:
            out.append(("Staffing", STAFFING.get(self.staffing.lower(), self.staffing)))
        if self.step_free:
            words = STEP_FREE.get(self.step_free.lower(), self.step_free)
            out.append(("Step-free access", words + (f". {self.step_note}" if self.step_note else "")))
        if self.operator:
            out.append(("Station operator", self.operator))
        return out


def stations(data: bytes, crs_tiplocs: Optional[Dict[str, List[str]]] = None) -> Dict[str, StationInfo]:
    """The stations feed's stations by TIPLOC: each of a station's TIPLOCs. The feed itself seldom lists them, so a
    station without is keyed by the TIPLOCs of its CRS (`crs_tiplocs`, CORPUS's table shipped with the app:
    rstools.statspack.loadings.crs_table), and by its CRS when that has none either."""
    if crs_tiplocs is None:
        try:
            from rstools.statspack.loadings import crs_table
            crs_tiplocs = crs_table()
        except (OSError, ValueError, KeyError):
            crs_tiplocs = {}
    root = _root(data, "Knowledgebase Stations")
    if local(root.tag) != "StationList":
        raise KbError("This is not the Knowledgebase stations feed (it has no station list).")
    out: Dict[str, StationInfo] = {}
    for st in (e for e in root if local(e.tag) == "Station"):
        tips = child(st, "AlternativeIdentifiers", "Tiplocs")
        info = StationInfo(crs=text(st, "CrsCode").upper(), name=text(st, "Name"),
                           tiplocs=[(t.text or "").strip().upper() for t in (tips if tips is not None else ())
                                    if local(t.tag) == "Tiploc" and (t.text or "").strip()],
                           operator=text(st, "StationOperator"), staffing=text(st, "Staffing", "StaffingLevel"),
                           step_free=text(st, "Accessibility", "StepFreeAccess", "Coverage"),
                           step_note=_note(child(st, "Accessibility", "StepFreeAccess", "Annotation")))
        if not info.crs:
            continue
        for tip in info.tiplocs or crs_tiplocs.get(info.crs) or [info.crs]:
            out.setdefault(tip, info)
    return out


def _note(el) -> str:
    """An annotation's words (its Note elements, or its own text), trimmed for a card."""
    if el is None:
        return ""
    import re
    words = " ".join(" ".join((e.text or "").split()) for e in el.iter() if (e.text or "").strip())
    words = re.sub(r"<[^>]+>", " ", words)
    words = " ".join(words.split())
    return words if len(words) <= 200 else words[:197].rsplit(" ", 1)[0] + "..."


def stations_path() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), "kb_stations.json")


def save_stations(found: Dict[str, StationInfo], path: str = "") -> bool:
    from rstools.fsutil import write_json
    return write_json(path or stations_path(), {tip: asdict(s) for tip, s in sorted(found.items())})


def load_stations(path: str = "") -> Dict[str, StationInfo]:
    """The stations saved on this PC ({} when none, or the file cannot be read)."""
    from rstools.fsutil import read_json
    path = path or stations_path()
    if not os.path.isfile(path):
        return {}
    try:
        data = read_json(path, "WEB_LAYER_MAX_BYTES", "Knowledgebase stations file")
        return {str(k): StationInfo(**{f: v[f] for f in StationInfo.__dataclass_fields__ if f in v})
                for k, v in data.items() if isinstance(v, dict)}
    except (OSError, ValueError, TypeError, AttributeError, json.JSONDecodeError):
        return {}


# ----------------------------------------------------------------------------------------------- service status
@dataclass
class OperatorStatus:
    code: str
    name: str
    status: str
    description: str = ""
    groups: List[Tuple[str, str]] = field(default_factory=list)    # (service group, its disruption's words)

    @property
    def good(self) -> bool:
        return self.status.strip().lower() in ("good service", "")


def service_status(data: bytes) -> List[OperatorStatus]:
    """The national service indicator: each operator's status, those with trouble first."""
    root = _root(data, "Knowledgebase National Service Indicator")
    if local(root.tag) != "NSI":
        if local(root.tag) == "Incidents":
            raise KbError("The service status address gives National Rail's incidents, not the national service "
                          "indicator. Copy the address of Knowledgebase National Service Indicator from the Rail Data "
                          "Marketplace into Settings > Accounts and keys.")
        raise KbError("This is not the Knowledgebase national service indicator (it has no NSI).")
    out = []
    for toc in (e for e in root if local(e.tag) == "TOC"):
        groups = [(text(g, "GroupName"), text(g, "CustomDetail")) for g in toc if local(g.tag) == "ServiceGroup"]
        out.append(OperatorStatus(text(toc, "TocCode").upper(), text(toc, "TocName"), text(toc, "Status"),
                                  text(toc, "StatusDescription"), [g for g in groups if g[0] or g[1]]))
    out.sort(key=lambda s: (s.good, s.name.lower()))
    return out


def status_rows(found: List[OperatorStatus], first: Tuple[str, ...] = ("SN", "GX", "TL", "GN")
                ) -> List[Tuple[str, str]]:
    """(heading, text) rows for a window: the operators in `first` (GTR's) at the top, then trouble, then the
    rest."""
    order = sorted(found, key=lambda s: (s.code not in first, s.good, s.name.lower()))
    rows = []
    for s in order:
        words = s.status or "No status given"
        if s.description and s.description.lower() != s.status.lower():
            words += f". {s.description}"
        for group, detail in s.groups[:4]:
            words += f"\n{group}: {detail}" if detail else f"\n{group}"
        rows.append((s.name or s.code, words))
    return rows
