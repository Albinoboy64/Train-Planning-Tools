"""Network Rail rules the app uses, the rule sets the user has added, and the new-timetable reminder.

* Built in: the headcode (service group) descriptions from the Timetable Planning Rules 2027 (v4), and a Section 4
  rule set read from the 2027 EAS v4 Section 4 PDFs (Kent & Sussex, Anglia, East Coast, East Midlands, Wessex),
  in use until the user adds or chooses another.
* Added by the user: Section 4 (Engineering Access Statement, Standard Possession Opportunities) rule sets. The
  PDFs are read once and only what the Section 4 check needs is kept, compressed, in the settings folder
  (rules/<name>.json.gz) - the PDFs themselves are not copied, so the app does not grow. One set is 'in use'.
* The first time a timetable from Dec 27 onwards is opened, the user is reminded to check the latest rules are
  loaded (once per timetable).
"""
from __future__ import annotations

import gzip
import json
import os
import re
from dataclasses import asdict
from datetime import date, datetime, timedelta
from typing import List, Optional, Sequence, Tuple

from rstools.naming import plural

RULES_URL = "https://www.networkrail.co.uk/industry-and-commercial/information-for-operators/operational-rules/"
REMIND_FROM = "DEC27"           # the first timetable the new-timetable reminder applies to
BUILT_IN = [
    {"name": "Timetable Planning Rules 2027 (v4)", "kind": "Timetable Planning Rules",
     "use": "Service group (headcode) descriptions in the capacity report",
     "covers": "Sussex, Kent, Wessex, Anglia, East Midlands and LNE routes", "from": "2026-12-13",
     "to": "2027-12-11"},
]
BUILT_IN_S4 = "2027 EAS v4 (built in)"     # the Section 4 rule set shipped with the app
BUILT_IN_S4_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "timetable", "section4_builtin.json.gz")
BUILT_IN_S4_INFO = BUILT_IN_S4_FILE.replace(".json.gz", ".info.json")     # its name, dates and files, for the header
_builtin_cache: dict = {}


def _dir() -> str:
    from rstools.branding import settings_dir
    path = os.path.join(settings_dir(), "rules")
    os.makedirs(path, exist_ok=True)
    return path


def _index_path() -> str:
    return os.path.join(_dir(), "rules.json")


def _load_index() -> dict:
    from rstools.fsutil import loads_json
    try:
        with open(_index_path(), encoding="utf-8") as fh:
            data = loads_json(fh.read())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_index(data: dict) -> None:
    """Keep the list of rule sets. OSError when it cannot be written: the choice is then not kept."""
    from rstools.fsutil import write_json
    if not write_json(_index_path(), data):
        raise OSError("The choice could not be kept: the settings folder cannot be written. Check it is not read-only, "
                      "then try again.")


def _sets(idx: dict) -> List[dict]:
    """The added rule sets in the index: only its dict entries, and none when "section4" is not a list (rules.json
    can be edited by hand or damaged)."""
    sets = idx.get("section4")
    return [s for s in sets if isinstance(s, dict)] if isinstance(sets, list) else []


def _set_file(s: dict) -> Optional[str]:
    """The full path of an added set's file, or None when the index names anything other than a plain .json.gz file
    name in the rules folder: a path elsewhere (hand-edited, or a data folder from someone else) must never be read
    or removed."""
    name = s.get("file")
    if (not isinstance(name, str) or not name.casefold().endswith(".json.gz") or ":" in name
            or os.path.basename(name) != name or name.strip(" .") != name or name in (".json.gz",)):
        return None
    return os.path.join(_dir(), name)


# --------------------------------------------------------------------------- timetables
def _sunday_on_or_after(d: date) -> date:
    return d + timedelta(days=(6 - d.weekday()) % 7)


def change_dates(year: int):
    """The May and December timetable change dates of a year: the third Sunday of May, and the Sunday after the
    second Saturday of December (the Principal Change Date), e.g. 16 May 2027 and 12 December 2027. December is a
    week later than its second Sunday when 1 December is a Sunday: 15 December 2019, 2024 and 2030."""
    may = _sunday_on_or_after(date(year, 5, 1)) + timedelta(weeks=2)
    dec = _sunday_on_or_after(date(year, 12, 9))     # (the second Saturday is the 8th to the 14th)
    return may, dec


def timetable_of(day: date) -> str:
    """'DEC27' / 'MAY28': the timetable a date falls in."""
    may, dec = change_dates(day.year)
    if day >= dec:
        return f"DEC{day.year % 100:02d}"
    if day >= may:
        return f"MAY{day.year % 100:02d}"
    return f"DEC{(day.year - 1) % 100:02d}"


def _tt_key(name: str):
    m = re.match(r"^(DEC|MAY)(\d\d)$", name)
    return (int(m.group(2)), 1 if m.group(1) == "DEC" else 0) if m else (0, 0)


def parse_date(text: str) -> Optional[date]:
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime((text or "").strip()[:10], fmt).date()
        except ValueError:
            continue
    return None


def new_timetable_reminder(start: str) -> Optional[str]:
    """A reminder to check the rules, the first time a timetable (from Dec 27) is opened; None otherwise. The
    timetable is remembered, so each is reminded once."""
    day = parse_date(start)
    if day is None:
        return None
    tt = timetable_of(day)
    if _tt_key(tt) < _tt_key(REMIND_FROM):
        return None
    idx = _load_index()
    seen = idx.get("timetables_seen")
    seen = [t for t in seen if isinstance(t, str)] if isinstance(seen, list) else []    # damaged: start again
    if tt in seen:
        return None
    idx["timetables_seen"] = sorted(set(seen) | {tt}, key=_tt_key)
    _save_index(idx)
    active = active_set_info()
    lines = [f"This is the first time a {tt} timetable has been used.",
             "",
             "Check the latest Network Rail rules are loaded (Settings > Section 4 rules):"]
    lines.append(f"  - Section 4 rule set in use: {active['name']}" if active else
                 "  - Section 4: no rule set added yet")
    for b in BUILT_IN:
        until = parse_date(b["to"])
        stale = until is not None and day > until
        lines.append(f"  - {b['name']} (built in){' – out of date for this timetable' if stale else ''}")
    lines += ["", f"The latest rules can be downloaded from Network Rail:\n{RULES_URL}"]
    return "\n".join(lines)


# --------------------------------------------------------------------------- Section 4 rule sets
def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9 ._()-]+", "-", name).strip(" .")[:80] or "Section 4"


def _builtin_data() -> Optional[dict]:
    """The built-in Section 4 rule set as stored (read once), or None if it is missing or damaged."""
    if "data" not in _builtin_cache:
        try:
            with gzip.open(BUILT_IN_S4_FILE, "rt", encoding="utf-8") as fh:
                data = json.load(fh)
            _builtin_cache["data"] = data if isinstance(data, dict) and data.get("possessions") else None
        except (OSError, ValueError, EOFError):
            _builtin_cache["data"] = None
    return _builtin_cache["data"]


def _builtin_summary() -> Optional[dict]:
    """The built-in rule set's name, dates and files from its small summary file - so the header can say
    which rules are in use without unpacking every possession. None if it is missing or out of step."""
    try:
        with open(BUILT_IN_S4_INFO, encoding="utf-8") as fh:
            info = json.load(fh)
        if info.get("gz_size") == os.path.getsize(BUILT_IN_S4_FILE) and isinstance(info.get("info"), dict):
            return info
    except (OSError, ValueError, AttributeError):
        pass
    return None


def _builtin_info() -> Optional[dict]:
    data = _builtin_summary() if "data" not in _builtin_cache else None
    data = data or _builtin_data()
    if data is None:
        return None
    return dict(data.get("info", {}), name=BUILT_IN_S4, files=list(data.get("files", [])), added="",
                built_in=True)


def _count(value) -> int:
    """A count from the rules index, which can be edited by hand: anything not a whole number reads as 0."""
    try:
        return max(0, int(value))
    except (TypeError, ValueError, OverflowError):
        return 0


def list_sets() -> List[dict]:
    """The Section 4 rule sets, those added newest first, then the built-in one: name, files, possessions,
    periods, added, active, built_in. The built-in set is in use unless an added set has been chosen."""
    idx = _load_index()
    active = idx.get("active_section4", "")
    out = []
    for s in _sets(idx):
        path = _set_file(s)
        if path is not None and os.path.isfile(path):
            out.append(dict(s, name=str(s.get("name", "")), possessions=_count(s.get("possessions")),
                            active=s.get("name") == active, built_in=False))
    out.sort(key=lambda s: s.get("added", ""), reverse=True)
    builtin = _builtin_info()
    if builtin is not None:
        out.append(dict(builtin, active=not any(s["active"] for s in out)))
    return out


def active_set_info() -> Optional[dict]:
    return next((s for s in list_sets() if s["active"]), None)


def in_use(today: Optional[date] = None) -> Tuple[str, bool]:
    """A short line saying which rules are in use - 'TPR 2027 (v4) · Section 4: 2027 EAS v4' - and whether any
    of them is out of date (past its last date) or missing."""
    today = today or date.today()
    tpr = BUILT_IN[0]
    tpr_name = tpr["name"].replace("Timetable Planning Rules", "TPR")
    until = parse_date(tpr["to"])
    stale = until is not None and today > until
    info = active_set_info()
    if info is None:
        s4 = "Section 4: none added"
        stale = True
    else:
        s4 = f"Section 4: {info['name']}"
        s4_until = parse_date(info.get("to", ""))
        stale = stale or (s4_until is not None and today > s4_until)
    return f"Rules: {tpr_name} \u00b7 {s4}" + (" (check)" if stale else ""), stale


def _read_set(name: str, pdfs: Sequence[str], log) -> Tuple[dict, dict]:
    """Read Section 4 PDFs: (the data to store, a summary - possessions, sections, from, to)."""
    from rstools.timetable.section4 import Section4Error, read_statement
    st = read_statement(pdfs, log)
    if not st.possessions:
        raise Section4Error("No Section 4 possessions were found in the PDFs. Use Network Rail's Engineering "
                            "Access Statement Section 4 (Standard Possession Opportunities) PDFs.")
    periods = sorted({(per.name, per.start.isoformat(), per.end.isoformat()) for p in st.possessions
                      for per in p.periods}, key=lambda x: x[1])
    summary = {"possessions": len(st.possessions), "sections": len({(p.route, p.number) for p in st.possessions}),
               "from": periods[0][1] if periods else "", "to": periods[-1][2] if periods else ""}
    data = {"name": name, "files": [os.path.basename(p) for p in pdfs], "warnings": st.warnings,
            "possessions": [_dump(p) for p in st.possessions]}
    return data, summary


def _write_gz(path: str, data: dict):
    """Written to a temporary file first, so a failed save (a full disk, a crash) leaves the old set as it was. The
    gzip header holds no file name or time, so the same rules always give the same bytes."""
    import io
    from rstools.fsutil import atomic_path
    with (atomic_path(path) as tmp, open(tmp, "xb") as raw,
          gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as packed,
          io.TextIOWrapper(packed, encoding="utf-8") as fh):
        json.dump(data, fh, separators=(",", ":"))


def build_builtin_set(pdfs: Sequence[str], out: str = BUILT_IN_S4_FILE, log=print) -> dict:
    """Make the built-in Section 4 rule set shipped with the app from Network Rail's Section 4 PDFs (run when
    building a release with new rules: python -m rstools.rules PDF...)."""
    from rstools.fsutil import write_json
    data, summary = _read_set(BUILT_IN_S4, pdfs, log)
    data["info"] = summary
    _write_gz(out, data)
    # the small summary beside it (name, dates, files) so the header need not unpack every possession; its
    # gz_size ties it to this exact file (see _builtin_summary)
    info_path = out[:-len(".json.gz")] + ".info.json" if out.endswith(".json.gz") else out + ".info.json"
    if not write_json(info_path, {"gz_size": os.path.getsize(out), "info": summary, "files": data["files"]}):
        log(f"Warning: {info_path} could not be written, so the rule set's header summary is unavailable.")
    _builtin_cache.clear()
    return summary


def stored_name(name: str) -> str:
    """The name a rule set given `name` is kept under (what add_section4_set uses)."""
    name = _safe(name)
    return name.replace("(built in)", "(added)") if name == BUILT_IN_S4 else name


def add_section4_set(name: str, pdfs: Sequence[str], log=lambda m: None) -> dict:
    """Read the Section 4 PDFs and keep what the check needs as a named rule set (made the one in use)."""
    name = stored_name(name)
    data, summary = _read_set(name, pdfs, log)
    idx = _load_index()
    sets = _sets(idx)
    replaced = next((s for s in sets if s.get("name") == name), None)
    if replaced and _set_file(replaced):
        fname = replaced["file"]                   # the same set again: its own file is written anew
    else:                                          # another set's name can make the same file name ('A/B', 'A-B')
        others = {str(s.get("file", "")).casefold() for s in sets}
        from rstools.fsutil import safe_stem
        stem = safe_stem(_safe(name))              # (never a name Windows keeps for a device: CON, NUL, COM1...)
        fname, n = stem + ".json.gz", 1
        while fname.casefold() in others:
            n += 1
            fname = f"{stem} ({n}).json.gz"
    _write_gz(os.path.join(_dir(), fname), data)
    info = dict(summary, name=name, file=fname, files=data["files"], added=datetime.now().isoformat(timespec="seconds"))
    idx["section4"] = [s for s in sets if s.get("name") != name] + [info]
    idx["active_section4"] = name
    _save_index(idx)
    return info


def remove_set(name: str):
    """Remove an added rule set (the built-in one cannot be removed)."""
    if name == BUILT_IN_S4:
        return
    idx = _load_index()
    sets = _sets(idx)
    gone = [_set_file(s) for s in sets if s.get("name") == name]
    idx["section4"] = [s for s in sets if s.get("name") != name]
    if idx.get("active_section4") == name:
        idx["active_section4"] = str(idx["section4"][-1].get("name", "")) if idx["section4"] else ""
    _save_index(idx)                               # (first: a set still listed keeps its file)
    for path in gone:
        if path is not None:                       # only a file in the rules folder, never a path rules.json names
            try:
                os.remove(path)
            except OSError:
                pass


def use_set(name: str) -> None:
    """Make a rule set the one in use. OSError when the choice cannot be kept."""
    idx = _load_index()
    if name == BUILT_IN_S4 or any(s.get("name") == name for s in _sets(idx)):
        idx["active_section4"] = name
        _save_index(idx)


def load_set(name: str = ""):
    """A stored Section 4 rule set (the one in use unless named) as a section4.Statement, or None."""
    from rstools.timetable.section4 import Statement
    info = next((s for s in list_sets() if (s["name"] == name if name else s["active"])), None)
    if info is None:
        return None
    if info.get("built_in"):
        data = _builtin_data()
        if data is None:
            return None
    else:
        from rstools import limits
        limit = limits.get("RULESET_MAX_BYTES")
        path = _set_file(info)
        if path is None:
            return None
        try:
            from rstools.fsutil import loads_json, read_most
            with gzip.open(path, "rb") as fh:
                raw = read_most(fh, limit)               # never more than the limit unpacked (a 'gzip bomb')
            if len(raw) > limit:
                return None
            data = loads_json(raw.decode("utf-8"))
        except (OSError, ValueError, EOFError):
            return None
    if not isinstance(data, dict):                        # a damaged rule set: no rules rather than a crash
        return None
    possessions = []
    for p in _items(data.get("possessions")):
        try:
            possessions.append(_load(p))
        except (AttributeError, KeyError, TypeError, ValueError):
            continue                                      # one damaged entry is left out
    st = Statement(possessions, [f"{info['name']}: {f}" for f in _items(data.get("files")) if isinstance(f, str)],
                   [w for w in _items(data.get("warnings")) if isinstance(w, str)])
    return st


def _items(value) -> list:
    """A list from a saved rule set, or [] when it is something else (a damaged file)."""
    return value if isinstance(value, list) else []


def _dump(p) -> dict:
    d = asdict(p)
    d.pop("refs", None)                     # where it sits in a PDF is not part of a saved rule set
    for per in d["periods"]:
        per["start"], per["end"] = per["start"].isoformat(), per["end"].isoformat()
    d["ends"] = list(d["ends"])
    return d


def _load(d: dict):
    from rstools.timetable.section4 import Period, Possession, Window, night_of
    if not isinstance(d, dict):
        raise TypeError("not a possession")
    periods = []
    for x in _items(d.get("periods")):
        if not isinstance(x, dict):
            continue
        start, end = parse_date(x.get("start", "")), parse_date(x.get("end", ""))
        if start is not None and end is not None:       # a damaged rule set: periods without dates are left out
            periods.append(Period(x.get("name", ""), start, end))
    windows = []
    for w in _items(d.get("windows")):                      # a damaged window entry is left out, not a crash
        try:
            windows.append(Window(int(w["start"]), int(w["end"]), str(w.get("text", ""))))
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    text = {k: str(d.get(k) or "") for k in ("route", "section", "number", "night", "blocked", "remarks", "source")}
    return Possession(text["route"], text["section"], text["number"], tuple(str(e) for e in _items(d.get("ends"))),
                      night_of(text["night"], windows), periods, windows, text["blocked"], text["remarks"],
                      text["source"])


def coverage_warning(statement, start: str, end: str) -> Optional[str]:
    """A warning (with the download link) when the rules' periods do not cover the timetable's dates."""
    a, b = parse_date(start), parse_date(end)
    periods = [per for p in statement.possessions for per in p.periods]
    if not periods or not a:
        return None
    lo, hi = min(p.start for p in periods), max(p.end for p in periods)
    if a > hi or (b and b < lo) or a < lo:
        return (f"The Section 4 rules cover {lo:%d/%m/%Y} to {hi:%d/%m/%Y}, but the timetable starts {a:%d/%m/%Y}: "
                f"they may be out of date. Download the latest from {RULES_URL} and add them in Settings > Section 4 "
                "rules.")
    return None


# ------------------------------------------------------------------ Settings > Section 4 rules' words (both windows)
INTRO = ("The Network Rail rules the app uses. The Section 4 check uses the rule set in use whenever no PDFs are "
         "chosen: the built-in one, unless you add newer Section 4 PDFs as a rule set (or choose another).")
NO_SETS = ("No Section 4 rule set has been added. Download the Section 4 PDFs for your routes from the link below, "
           "then press 'Add Section 4 rule set...'.")
SET_COLUMNS = (("use", "In use", 60), ("name", "Name", 200), ("periods", "Covers", 170),
               ("rows", "Possessions", 90), ("files", "From", 300), ("added", "Added", 130))


def show_date(text: str) -> str:
    d = parse_date(text)
    return f"{d:%d/%m/%Y}" if d else "-"


def _show_count(n) -> str:
    """A count as the rule descriptions write it: 5,848."""
    return f"{n:,}" if isinstance(n, int) else str(n)


def built_in_lines(today: Optional[date] = None) -> List[str]:
    """The 'Built into the app' lines: each rule book, the built-in Section 4 set and the berthing chart layout."""
    today = today or date.today()
    out = []
    for b in BUILT_IN:
        until = parse_date(b["to"])
        stale = until is not None and today > until
        out.append(f"{b['name']} – {b['use']}. {b['covers']}; {show_date(b['from'])} to {show_date(b['to'])}."
                   + (" Out of date: a newer app version will carry the new rules." if stale else ""))
    s4 = next((s for s in list_sets() if s.get("built_in")), None)
    if s4 is not None:
        until = parse_date(s4.get("to", ""))
        stale = until is not None and today > until
        out.append(f"{BUILT_IN_S4.replace(' (built in)', '')} Section 4 (Standard Possession Opportunities) – the "
                   f"Section 4 check. {plural(s4.get('possessions', 0), 'possession row')} from "
                   f"{plural(len(s4.get('files', [])), 'route PDF')}; {show_date(s4.get('from', ''))} to "
                   f"{show_date(s4.get('to', ''))}."
                   + (" Out of date: add the new Section 4 PDFs below." if stale else ""))
    from rstools.berthing.layout import default_info
    from rstools.naming import plain_file_name
    lay = default_info()
    if lay is not None:
        out.append(f"Berthing chart layout – used for a new berthing chart when no chart is chosen to take the layout "
                   f"from: {lay['sheets']} sheets, from {plain_file_name(lay['source'])}.")
    return out


def set_row(s: dict) -> Tuple[str, str, str, str, str, str]:
    """A rule set's row in Settings > Section 4 rules (the columns of SET_COLUMNS)."""
    return ("Yes" if s["active"] else "", s["name"], f"{show_date(s.get('from', ''))} to {show_date(s.get('to', ''))}",
            _show_count(s.get("possessions", "")), ", ".join(s.get("files", [])),
            "Built in" if s.get("built_in") else (s.get("added", "") or "").replace("T", " "))


def added_text(info: dict) -> str:
    return (f"Added '{info['name']}': {plural(info['possessions'], 'possession row')} in "
            f"{plural(info['sections'], 'section')}, now the rule set in use.")


if __name__ == "__main__":                       # rebuild the built-in Section 4 rule set from new PDFs
    import sys
    if len(sys.argv) < 2:
        sys.exit("usage: python -m rstools.rules SECTION4.pdf [SECTION4.pdf ...]")
    print(build_builtin_set(sys.argv[1:]))
