"""National Rail's engineering works and service disruption (the Knowledgebase incidents feed, version 5: National
Rail's 'Incidents XML Feed Developer's Guide'), from the Rail Data Marketplace with the planner's own key, or a copy
of the XML saved from it. Each incident's 'between X and Y' (in its routes affected, else its summary) is placed
along the rails by name, as Section 4's ends are (rstools.mapdata.possessions.end_finder); an incident 'at X' is a
disc. Planned works are purple, deeper while in force; a disruption is the deepest."""
from __future__ import annotations

import datetime as _dt
import html
import re
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence, Tuple

from rstools import limits
from rstools.mapdata.stretches import WORKS_COLOURS, Stretch

SOURCE = "National Rail Knowledgebase incidents, Rail Data Marketplace"
AHEAD_DAYS = 7                      # planned works shown from now to this many days ahead
SHOWN_PERIODS = 3                   # periods named on a card (the rest counted)


class WorksError(Exception):
    """Plain words for the planner: the incidents could not be had or read."""


@dataclass
class Incident:
    number: str
    planned: bool                                           # True: engineering works; False: a disruption
    summary: str = ""
    description: str = ""
    routes: str = ""
    operators: List[str] = field(default_factory=list)      # two-letter codes ('all' for every operator)
    periods: List[Tuple[Optional[_dt.datetime], Optional[_dt.datetime]]] = field(default_factory=list)
    cleared: bool = False
    priority: int = 2

    def in_force(self, when: _dt.datetime) -> bool:
        return any((a is None or a <= when) and (b is None or when < b) for a, b in self.periods)

    def soon(self, when: _dt.datetime, days: int = AHEAD_DAYS) -> bool:
        """In force now, or starting within `days`."""
        later = when + _dt.timedelta(days=days)
        return any((a is None or a < later) and (b is None or when < b) for a, b in self.periods)


_CONTROL = re.compile("[" + chr(0) + "-" + chr(9) + chr(11) + "-" + chr(31) + chr(127) + "]")   # (not new lines)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _text(raw: Optional[str]) -> str:
    """Plain words from the feed's text (HTML inside CDATA in the summary, description and routes)."""
    words = re.sub(r"<\s*(?:br|/p|/li|/div)\b[^>]*>", "\n", raw or "", flags=re.I)
    words = html.unescape(re.sub(r"<[^>]+>", " ", words))
    lines = [" ".join(line.split()) for line in words.splitlines()]
    return _CONTROL.sub("", "\n".join(line for line in lines if line))


def _when(raw: Optional[str]) -> Optional[_dt.datetime]:
    """A feed time ('2026-12-13T23:45:00.000Z'): written as UTC but meant as UK clock time, the guide says."""
    raw = (raw or "").strip()
    try:
        return _dt.datetime.strptime(raw[:16], "%Y-%m-%dT%H:%M") if raw else None
    except ValueError:
        return None


def parse(data: bytes, name: str = "incidents") -> List[Incident]:
    """The incidents of a Knowledgebase incidents XML (checked first: rstools.safexml)."""
    import xml.etree.ElementTree as ET

    from rstools import safexml
    if data.lstrip()[:1] in (b"{", b"["):
        raise WorksError("The answer was not National Rail's incidents XML (it looks like JSON). Check the "
                         "incidents address in Settings > Live data.")
    try:
        root = safexml.fromstring(data, name)
    except ET.ParseError as exc:
        raise WorksError(f"The incidents could not be read as XML ({exc}).") from None
    if _local(root.tag) not in ("Incidents", "PtIncident"):
        raise WorksError("This is not National Rail's incidents XML (it has no incidents in it).")
    found = []
    items = [root] if _local(root.tag) == "PtIncident" else [e for e in root if _local(e.tag) == "PtIncident"]
    for item in items:
        def first(*path: str, within=item):
            here = within
            for step in path:
                here = next((e for e in here if _local(e.tag) == step), None)
                if here is None:
                    return None
            return here

        def words(*path: str) -> str:
            got = first(*path)
            return (got.text or "") if got is not None else ""
        inc = Incident(number=words("IncidentNumber").strip(),
                       planned=words("Planned").strip().lower() == "true",
                       summary=_text(words("Summary")), description=_text(words("Description")),
                       routes=_text(words("Affects", "RoutesAffected")),
                       cleared=(words("ClearedIncident").strip().lower() == "true"
                                or words("Progress").strip().lower() == "closed"))
        try:
            inc.priority = int(words("IncidentPriority").strip() or 2)
        except ValueError:
            pass
        for period in (e for e in item if _local(e.tag) == "ValidityPeriod"):
            start = first("StartTime", within=period)
            end = first("EndTime", within=period)
            inc.periods.append((_when(start.text if start is not None else ""),
                                _when(end.text if end is not None else "")))
        ops = first("Affects", "Operators")
        if ops is not None:
            for op in ops:
                if _local(op.tag) == "AllOperators":
                    inc.operators.append("all")
                elif _local(op.tag) == "AffectedOperator":
                    ref = first("OperatorRef", within=op)
                    if ref is not None and (ref.text or "").strip():
                        inc.operators.append(ref.text.strip().upper())
        if inc.number or inc.summary:
            found.append(inc)
    return found


def read_file(path: str) -> bytes:
    """A saved copy of the incidents XML, within the File limits."""
    limits.check_size(path, "WEB_LAYER_MAX_BYTES", "Incidents XML")
    with open(path, "rb") as fh:
        return fh.read()


def fetch(url: str, key: str, opener: Optional[Callable] = None, timeout: float = 30.0) -> bytes:
    """The incidents XML from the Rail Data Marketplace: a GET of the planner's own address with their key in the
    x-apikey header (as HSP's). WorksError in plain words when it cannot be had."""
    import urllib.error
    import urllib.request              # (web code, loaded only when the works are asked for)
    url, key = (url or "").strip(), (key or "").strip()
    if not url or not key:
        raise WorksError("Add the incidents address and key in Settings > Live data, or choose a saved incidents "
                         "file.")
    if not url.lower().startswith("https://"):
        raise WorksError("The incidents address must start with https://. Check it in Settings > Live data.")
    req = urllib.request.Request(url, headers={"x-apikey": key, "Accept": "application/xml",
                                               "User-Agent": "TrainPlanningTools-incidents"})
    most = limits.get("WEB_LAYER_MAX_BYTES")
    try:
        with (opener or urllib.request.urlopen)(req, timeout=timeout) as resp:
            raw = resp.read(most + 1)
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        if code in (401, 403):
            raise WorksError(f"The Rail Data Marketplace refused the key (error {code}). Check the incidents key "
                             "in Settings > Live data, and that you are subscribed to Knowledgebase Incidents."
                             ) from None
        if code == 404:
            raise WorksError("The incidents address was not found (error 404). Check it in Settings > Live data."
                             ) from None
        raise WorksError(f"The Rail Data Marketplace did not answer (error {code}). Try again in a few minutes."
                         ) from None
    except (urllib.error.URLError, OSError) as exc:
        raise WorksError("The Rail Data Marketplace could not be reached. Check this PC is online, then try "
                         "again.") from exc
    if len(raw) > most:
        raise WorksError("The incidents are larger than the File limits allow.")
    return raw


_STOP = (r"(?=\s*(?:[,.;:()\n]|$)|\s+(?:on|from|until|till|will|due|is|are|was|all|lines?|trains?|buses|"
         r"because|while|whilst|during|for|towards|this|these|the\s+line|may|until|in\s+both)\b)")
_BETWEEN = re.compile(r"\bbetween\s+(.+?)\s+and\s+(.+?)" + _STOP, re.I)
_AT = re.compile(r"\b(?:at|near)\s+([A-Z][\w'&.-]*(?:\s+[A-Z][\w'&.-]*){0,3})" + _STOP)


def ends(inc: Incident) -> List[Tuple[str, str]]:
    """The incident's stretches by name: each 'between X and Y' in its routes affected, else in its summary or
    description; else an 'at X' (b is '')."""
    for text in (inc.routes, inc.summary, inc.description):
        pairs = [(a.strip(), b.strip()) for a, b in _BETWEEN.findall(text or "")]
        if pairs:
            return list(dict.fromkeys(pairs))
    for text in (inc.summary, inc.routes):
        got = _AT.search(text or "")
        if got:
            return [(got.group(1).strip(), "")]
    return []


def _period(a: Optional[_dt.datetime], b: Optional[_dt.datetime]) -> str:
    def day(t: _dt.datetime) -> str:
        return f"{t:%a} {t:%d/%m/%Y %H:%M}"
    if a is None and b is None:
        return "No times given"
    if b is None:
        return f"From {day(a)}" if a is not None else ""
    return f"{day(a)} to {day(b)}" if a is not None else f"Until {day(b)}"


def _card(inc: Incident, now: _dt.datetime) -> List[Tuple[str, str]]:
    from rstools.naming import plural
    kind = "Engineering works" if inc.planned else "Disruption"
    state = "in force now" if inc.in_force(now) else "planned"
    rows = [(inc.summary or kind, "title"), (f"{kind}, {state}", "warn" if inc.in_force(now) else "")]
    periods = [p for p in inc.periods if p[1] is None or p[1] > now]
    rows += [(_period(a, b), "") for a, b in periods[:SHOWN_PERIODS]]
    if len(periods) > SHOWN_PERIODS:
        rows.append((f"and {plural(len(periods) - SHOWN_PERIODS, 'more time')}", ""))
    if inc.operators:
        rows.append(("Operators: " + ("all" if "all" in inc.operators else ", ".join(inc.operators)), ""))
    if inc.description:
        text = inc.description.replace("\n", " ")
        rows.append((text if len(text) <= 240 else text[:237].rsplit(" ", 1)[0] + "...", ""))
    return rows


def stretches(incidents: Sequence[Incident], placer, find, now: Optional[_dt.datetime] = None,
              days: int = AHEAD_DAYS) -> Tuple[List[Stretch], int]:
    """The incidents in force now or within `days` (not cleared) as stretches along the rails, ends found by name
    (`find`: possessions.end_finder) and placed with `placer` (stretches.Placer). Returns (the stretches, the
    incidents with no place found)."""
    from rstools.mapdata.possessions import nearest_ends
    now = now or _dt.datetime.now()
    out: List[Stretch] = []
    lost = 0
    for inc in incidents:
        if inc.cleared or not inc.soon(now, days):
            continue
        level = (4 if inc.priority <= 1 else 3) if not inc.planned else (2 if inc.in_force(now) else 0)
        card = _card(inc, now)
        placed = False
        for a, b in ends(inc):
            if b:
                got = nearest_ends(find, placer.place, a, b)
                if got is None:
                    continue
                way = placer.along(*got)
            else:
                spots = sorted(q for q in (placer.place(t) for t in sorted(find(a))) if q is not None)
                if not spots:
                    continue
                way = [spots[0]]
            out.append(Stretch("works", way, level, card, WORKS_COLOURS))
            placed = True
        lost += not placed
    out.sort(key=lambda s: s.level)                         # (the most serious drawn last, on top)
    return out, lost


def summary(shown: Sequence[Stretch], lost: int, incidents: Sequence[Incident],
            now: Optional[_dt.datetime] = None) -> str:
    """The status line's words."""
    from rstools.naming import plural
    now = now or _dt.datetime.now()
    live = [i for i in incidents if not i.cleared and i.soon(now)]
    works = sum(1 for i in live if i.planned)
    text = (f"Engineering works and disruption for the next {AHEAD_DAYS} days: "
            f"{plural(works, 'engineering works notice')} and {plural(len(live) - works, 'disruption')}, "
            f"{plural(len(shown), 'stretch', 'stretches')} shown")
    if lost:
        text += f" ({plural(lost, 'incident')} with no place found)"
    return text + "."
