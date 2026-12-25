"""Parse a Carriage Working Notice workbook into train "blocks".

A CWN location tab lists, for each outbound train, one main row (headcode in
the first ID column) followed by continuation rows: one per extra coupled unit
and free-text note rows such as "(via Redhill)".  Each main row also carries
the inbound working that forms the train (FROM / INWARDS / ID columns).
Rows with no outbound headcode whose DESTINATION starts with "Berth" are
inbound trains that berth at the location instead of forming another train.

The parser is driven by the column headings, so tabs whose columns are in a
different order (or other CWN layouts using the same headings) still work.
"""
from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from rstools.cells import MARKER, cell_text  # noqa: F401  (MARKER: re-exported)
from rstools.clock import cwn_minutes, cwn_run_minutes
from rstools.days import canon_code, split_code as _day_tokens

TWO_KINDS = "One file is a CWN and the other is platform workings, so they cannot be compared. Choose two of the same."


def logged(what: str, exc: BaseException) -> str:
    """For a message about a fault no reader explained: its details go to the error log, and the message says so
    (' The details are in the error log.'), never the exception's own words or type."""
    from rstools import errorlog
    where = errorlog.write(f"{what}:\n" + "".join(errorlog._format(exc)))
    return " The details are in the error log." if where else ""


# Logical field -> accepted header captions (upper-case, stripped)
HEADER_SYNONYMS = {
    "id": ["ID", "HEADCODE"],
    "days": ["DAYS", "DAY", "DAYS RUN"],
    "time": ["TIME", "DEP", "DEPART", "DEP TIME"],
    "plat": ["PL", "PLAT", "PLATFORM", "PLT"],
    "dest": ["DESTINATION", "DEST"],
    "unit": ["UNIT", "STOCK", "CLASS", "UNITS"],
    "am": ["AM"],
    "pm": ["PM"],
    "diag": ["DIAG", "DIAGRAM"],
    "from": ["FROM", "ORIGIN"],
    "inwards": ["INWARDS", "INWARD", "ARR", "ARR TIME"],
    "in_id": ["IN ID", "INWARD ID", "INWARDS ID"],
    "loc": ["LOC", "ACT", "ACTIVITY"],
}

FIELD_LABELS = {
    "id": "Headcode",
    "days": "Days",
    "time": "Time",
    "plat": "Platform",
    "dest": "Destination",
    "unit": "Unit / stock",
    "am": "AM berth",
    "pm": "PM berth",
    "diag": "Diagram",
    "dep": "Inward departure time",
    "from": "From",
    "fp": "Portion (FP/RP)",
    "inwards": "Inward arrival time",
    "in_id": "Inward headcode",
    "loc": "Start/Call/Pass",
    "cars": "Number of cars",
    "op": "Operator",
    "line": "Line",
    "in_line": "Inward line",
    "footer": "Berthing arrangements",
    "note": "Note",
    "portion": "Portion destination",
    "nw": "Next-day working",
}


# A "next-day working" line, e.g. "Berth BI104 05+59MO (1)" or "SU305 05+32MO (2)"
_NW_RE = re.compile(r"^(berth\b|[a-z]{1,4}\d{1,4}\s+\d{1,2}[.+:]\d{2})", re.I)
_TIME_DAYS_RE = re.compile(r"(\d{1,2}[.+:]\d{2})\s?([A-Za-z]{1,8})\b")
_POSITION_RE = re.compile(r"\s*\(\d+\)\s*$")


# --------------------------------------------------------------------------- #
# Normalisation helpers (comparison ignores formatting-only differences)
# --------------------------------------------------------------------------- #
# cell_text and MARKER are in rstools.cells (IMP-08), imported above for the CWN modules that use them here


def is_ecs(headcode_text: str) -> bool:
    """Empty coaching stock / light moves (class 0, 3 and 5 headcodes; the one rule, rstools.others) use '+'
    times."""
    from rstools.others import EMPTY_CLASSES
    return bool(headcode_text) and headcode_text[0] in EMPTY_CLASSES


def time_text(v, ecs: bool = False) -> str:
    """Display text for a time cell: always HH.MM (or HH+MM for ECS), never an Excel serial (rstools.clock.cwn_text,
    the one reader of CWN times)."""
    from rstools.clock import cwn_text
    return cwn_text(v, "+" if ecs else ".")


def canon_days(text: str) -> str:
    """Normalise a days-run field such as 'SX', 'FSX', 'MO FO' (order of codes ignored)."""
    parts = [p for p in re.split(r"[\s,/&+;]+", text) if p]
    return " ".join(sorted(canon_code(p) for p in parts))


def is_next_working(text: str) -> bool:
    return bool(text) and bool(_NW_RE.match(text))


def canon_next_working(text: str) -> str:
    """Comparison key for a next-day working line: berth road + next time only.

    The position '(n)' and the day-of-week code are left out, so re-ordered lines and
    day-code-only differences (e.g. after day variants were re-ordered) are not changes.
    """
    t = _POSITION_RE.sub("", text)
    t = _TIME_DAYS_RE.sub(lambda m: time_text(m.group(1)) if _day_tokens(m.group(2))
                          else time_text(m.group(1)) + " " + m.group(2), t)
    return " ".join(t.split()).casefold()


def next_working_days(texts) -> str:
    """Canonical day codes mentioned in next-day working lines, e.g. 'MO' - identifies a day variant."""
    codes = {canon_code(m.group(2)) for t in texts for m in _TIME_DAYS_RE.finditer(t)
             if _day_tokens(m.group(2))}
    return " ".join(sorted(codes))


def norm_bracket(text: str) -> str:
    """Units/diagrams in coupled formations are wrapped in ( ... ) across rows."""
    return text.strip("()[] ").casefold()


def sheet_key(title: str) -> str:
    return " ".join(title.split()).upper()


# --------------------------------------------------------------------------- #
# Data classes
# --------------------------------------------------------------------------- #
@dataclass
class UnitRow:
    row: int
    unit: str          # normalised values ...
    am: str
    pm: str
    diag: str
    portion: str       # destination text on continuation rows e.g. [Bognor Regis]
    in_id: str
    dep: str
    frm: str
    fp: str
    inwards: str
    raw: Dict[str, str] = field(default_factory=dict)   # display values of the row
    cars: str = ""     # platform workings: number of cars, operator, inward line
    op: str = ""
    in_line: str = ""


@dataclass
class Block:
    sheet: str                 # sheet key
    key: str                   # unique within the sheet
    base_id: str               # outbound headcode, or inbound headcode for berth blocks
    days: str
    is_berth: bool
    start_row: int
    end_row: int
    main: Dict[str, str]       # normalised values of the main row
    raw: Dict[str, str]        # display values of the main row
    units: List[UnitRow]
    notes: List[tuple]         # (row, normalised text, display text) - free-text notes
    nw: List[tuple]            # (row, comparison key, display text) - next-day workings / berths
    rows: List[dict]           # serialisable row specs (values + basic style)
    in_ids: List[str]          # all inbound headcodes in the block (normalised)
    order: int = 0
    variant: str = ""          # days variant: DAYS code, or the day codes of its next-day workings
    sort_time: Optional[int] = None   # the main time in minutes, '+1' past midnight (for ordering)

    def label(self) -> str:
        days = self.raw.get("days") or self.variant
        if self.is_berth:
            return f"{(self.raw.get('in_id') or self.base_id).upper()} (berths{', ' + days if days else ''})"
        head = (self.raw.get("id") or self.base_id).upper()
        return f"{head} ({days})" if days else head


@dataclass
class SheetModel:
    key: str
    title: str
    header_row: int
    cols: Dict[str, int]        # logical field -> 1-based column
    max_col: int
    blocks: List[Block]
    footer: List[dict] = field(default_factory=list)   # platform workings: the berthing arrangements below the trains
    extra: Dict[int, str] = field(default_factory=dict)   # the planner's own columns after them: {column: heading}
    _by_key: Optional[Dict[str, Block]] = field(default=None, repr=False, compare=False)

    def block_by_key(self) -> Dict[str, Block]:
        if self._by_key is None:            # blocks are fixed once a sheet has been built
            self._by_key = {b.key: b for b in self.blocks}
        return self._by_key


@dataclass
class CWNModel:
    sheets: Dict[str, SheetModel]     # key -> sheet
    other_sheets: List[str]           # titles of non-CWN tabs (cover etc.)
    warnings: List[str] = field(default_factory=list)
    day_hint: str = ""                # wording on the cover / above the headings (which days the CWN is for)
    unread: List[str] = field(default_factory=list)     # titles of tabs that could not be read (damaged)

    def workings(self) -> bool:
        """Platform workings (Train, Ln, Plat, cars, Stock, Op...), not a CWN: they have columns a CWN never has."""
        return any(set(sm.cols) & {"line", "in_line", "op", "cars"} for sm in self.sheets.values())

    def all_train_ids(self) -> set:
        ids = set()
        for sh in self.sheets.values():
            for b in sh.blocks:
                if b.base_id:
                    ids.add(b.base_id)
                ids.update(b.in_ids)
        return ids


# --------------------------------------------------------------------------- #
# Header detection
# --------------------------------------------------------------------------- #
def _workings_header(caps: List[str]) -> Optional[Dict[str, int]]:
    """Columns of a platform workings sheet (Train / Time / Ln / Plat / Destination / cars / Stock / Op /
    Time / From / Pos / Ln / Due / Train), or None when the row is not that heading row."""
    if not {"TRAIN", "DUE", "STOCK", "PLAT"} <= set(caps):
        return None
    pos = {cap: [i for i, c in enumerate(caps, start=1) if c == cap] for cap in set(caps) if cap}
    cols: Dict[str, int] = {"id": pos["TRAIN"][0], "plat": pos["PLAT"][0], "unit": pos["STOCK"][0],
                            "inwards": pos["DUE"][0]}
    if len(pos["TRAIN"]) > 1:
        cols["in_id"] = pos["TRAIN"][-1]
    for cap, names in (("TIME", ("time", "dep")), ("LN", ("line", "in_line"))):
        for name, ci in zip(names, pos.get(cap, [])):
            cols[name] = ci
    for cap, name in (("DESTINATION", "dest"), ("OP", "op"), ("FROM", "from"), ("POS", "fp")):
        if cap in pos:
            cols[name] = pos[cap][0]
    s = cols["unit"]
    if s > 1 and not caps[s - 2] and (s - 1) not in cols.values():      # the unlabelled column holds the cars
        cols["cars"] = s - 1
    return cols


def find_header(rows) -> Optional[tuple]:
    """rows: the first rows of a sheet as value tuples. Returns (header_row, cols, max_col)."""
    for idx, row in enumerate(rows):
        caps = [cell_text(v).upper() for v in row]
        wcols = _workings_header(caps)
        if wcols:
            return idx + 1, wcols, max(wcols.values())
        id_cols = [ci for ci, cap in enumerate(caps, start=1) if cap in HEADER_SYNONYMS["id"]]
        if not id_cols or not any(c in caps for c in HEADER_SYNONYMS["time"]):
            continue
        cols: Dict[str, int] = {"id": id_cols[0]}
        if len(id_cols) >= 2:
            cols["in_id"] = id_cols[1]        # second ID column = inbound headcode
        for ci, cap in enumerate(caps, start=1):
            for fld, syns in HEADER_SYNONYMS.items():
                if fld not in cols and cap in syns:
                    cols[fld] = ci
                    break
        i = cols["id"]                        # TLGN CWNs: the day code column after ID has no heading
        if "days" not in cols and i < len(caps) and not caps[i] and (i + 1) not in set(cols.values()):
            cols["days"] = i + 1
        if "from" in cols:                    # unlabelled columns either side of FROM
            f = cols["from"]
            used = set(cols.values())
            if f > 1 and not caps[f - 2] and (f - 1) not in used:
                cols["dep"] = f - 1
            if f < len(caps) and not caps[f] and (f + 1) not in used:
                cols["fp"] = f + 1
        return idx + 1, cols, max(cols.values())
    return None


# --------------------------------------------------------------------------- #
# Parsing
# --------------------------------------------------------------------------- #
def parse_workbook(wb, extra: bool = False) -> CWNModel:
    """Works with normal and read-only openpyxl workbooks. `extra`: also reads the planner's own columns on the right
    (parse_sheet)."""
    sheets: Dict[str, SheetModel] = {}
    others: List[str] = []
    warnings: List[str] = []
    hints: List[str] = []
    unread: List[str] = []
    for ws in wb.worksheets:
        if ws.title.startswith("_CWNCompare"):
            continue
        try:
            sm = parse_sheet(ws, extra)
        except Exception as exc:   # one odd tab must not stop the whole comparison
            warnings.append(f"Tab '{ws.title}' could not be read and was skipped."
                            + logged(f"Reading tab '{ws.title}' failed", exc))
            others.append(ws.title)
            unread.append(ws.title)
            continue
        if sm is None:
            others.append(ws.title)
            hints.append(ws.title)
            hints.extend(_head_text(ws, 30))
            continue
        hints.append(ws.title)
        hints.extend(_head_text(ws, sm.header_row - 1))
        k, n = sm.key, 2
        while k in sheets:
            k = f"{sm.key}#{n}"
            n += 1
        sm.key = k
        for b in sm.blocks:
            b.sheet = k
        sheets[k] = sm
    return CWNModel(sheets, others, warnings, " ".join(h for h in hints if h)[:4000], unread)


def leave_out_unread(old: CWNModel, new: CWNModel) -> Tuple[CWNModel, CWNModel, List[str]]:
    """A tab that could not be read in one CWN is left out of the other too, so its trains are not reported
    as cancelled, new or moved. Returns (original, updated, a warning for each). The models given are never
    changed (they may be shared with the file cache): copies without those tabs are returned."""
    import dataclasses
    out = []
    drop_old = set(new.unread)
    drop_new = set(old.unread)
    if drop_old:
        old = dataclasses.replace(old, sheets={k: sh for k, sh in old.sheets.items() if sh.title not in drop_old})
    if drop_new:
        new = dataclasses.replace(new, sheets={k: sh for k, sh in new.sheets.items() if sh.title not in drop_new})
    for label, src in (("original", old), ("updated", new)):
        for title in src.unread:
            out.append(f"Tab '{title}' could not be read in the {label} CWN, so it is left out of the comparison "
                       "(its trains are not reported as changed). Open the file in Excel, save it and run again "
                       "to include it.")
    return old, new, out


def _head_text(ws, rows: int) -> List[str]:
    """Text in the first rows of a sheet (cover wording, titles above the headings)."""
    if rows < 1:
        return []
    try:
        return [cell_text(v) for row in ws.iter_rows(min_row=1, max_row=rows, max_col=20, values_only=True)
                for v in row if isinstance(v, str) and v.strip()]
    except Exception:
        return []


def _is_clock(v) -> bool:
    """A time of day as Excel holds it (kept in a row spec as a day fraction)."""
    return isinstance(v, _dt.time) or (isinstance(v, _dt.datetime) and v.year <= 1900)


def _spec_value(v):
    """Serialisable copy of a cell value (times kept as day fractions so they re-parse identically)."""
    if v is None or type(v) is str:
        return cell_text(v)
    if isinstance(v, bool):
        return cell_text(v)
    if isinstance(v, (int, float)):
        return v
    if _is_clock(v):
        return (v.hour * 60 + v.minute) / 1440
    if isinstance(v, _dt.timedelta):            # an [h]:mm cell (24:30 and on): read as the CWN time it shows
        from rstools.clock import cwn_text
        mins = cwn_minutes(cwn_text(v))
        return mins / 1440 if mins is not None else cell_text(v)
    return cell_text(v)


def _style_of(cell) -> dict:
    try:
        font, fill = cell.font, cell.fill
        rgb = fill.fgColor.rgb if fill is not None and fill.fill_type == "solid" else None
        return {"b": bool(font.b), "i": bool(font.i), "fill": rgb if isinstance(rgb, str) else None}
    except AttributeError:      # empty read-only cell
        return {"b": False, "i": False, "fill": None}


_DAY_NAMES = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def _footer_entry(r: int, vals) -> Optional[dict]:
    """One line of a platform workings 'Berthing Arrangements' section: its label ('Platform 14') and text
    ('8 387 for 05 05 TO'), with the columns they are in."""
    found = [(i + 1, cell_text(v)) for i, v in enumerate(vals) if cell_text(v)]
    if not found:
        return None
    (lc, label), rest = found[0], found[1:]
    return {"r": r, "label": label, "lcol": lc, "col": rest[0][0] if rest else lc + 1,
            "text": " ".join(t for _c, t in rest)}


MOST_EXTRA = 50         # how far right of the table a planner's own columns are looked for


def _own_cells(cells, max_col: int) -> Dict[int, tuple]:
    """What a row has right of the table: {column: (value, number format)}."""
    return {c: (cell.value, cell.number_format) for c, cell in enumerate(cells[max_col:], start=max_col + 1)
            if cell_text(cell.value)}


def parse_sheet(ws, extra: bool = False) -> Optional[SheetModel]:
    """One tab's trains (None: not a location tab). `extra`: the planner's own columns right of the table (Remarks...)
    are read too, their headings into SheetModel.extra and each row's cells into its spec ('x'), as they are."""
    head_rows = list(ws.iter_rows(min_row=1, max_row=15, values_only=True))
    found = find_header(head_rows)
    if not found:
        return None
    header_row, cols, max_col = found
    id_i = cols["id"] - 1
    check = [c - 1 for f, c in cols.items() if f != "loc"]
    specs: List[dict] = []
    footer: List[dict] = []
    in_footer = False
    most = max_col
    heads: Dict[int, str] = {}
    if extra:
        most = max(max_col, min(ws.max_column or max_col + MOST_EXTRA, max_col + MOST_EXTRA))
        heads = {c: cell_text(v) for c, v in enumerate(head_rows[header_row - 1][:most], start=1)
                 if c > max_col and cell_text(v)}
    own: Dict[int, str] = {}
    for r, cells in enumerate(ws.iter_rows(min_row=header_row + 1, max_col=most), start=header_row + 1):
        beside = _own_cells(cells, max_col) if most > max_col else {}
        cells = cells[:max_col]
        vals = [c.value for c in cells]
        first = cell_text(next((v for v in vals if cell_text(v)), "")).casefold()
        if first.startswith(_DAY_NAMES) and "berthing arrangements" in first:
            in_footer = True
        if in_footer:
            entry = _footer_entry(r, vals)
            if entry:
                footer.append(entry)
            continue
        if not any(i < len(vals) and vals[i] not in (None, "") and cell_text(vals[i]) for i in check):
            if not beside or not specs:         # (a row with only a remark goes with the train above it)
                continue
        spec: dict = {"r": r, "v": [_spec_value(v) for v in vals]}
        if beside:
            spec["x"] = beside
            own.update((c, heads.get(c, "")) for c in beside)
        fmts = {str(i): c.number_format for i, c in enumerate(cells) if _is_clock(c.value) and c.number_format}
        if fmts:                        # a time's own format, for when the row is put back (LOW-12)
            spec["nf"] = fmts
        spec.update(_style_of(cells[id_i]) if id_i < len(cells) else {"b": False, "i": False, "fill": None})
        specs.append(spec)
    sm = build_sheet(ws.title, header_row, cols, max_col, specs)
    sm.footer = footer
    sm.extra = dict(sorted({**own, **heads}.items()))
    return sm


def build_sheet(title: str, header_row: int, cols: Dict[str, int], max_col: int,
                specs: List[dict]) -> SheetModel:
    """Group data rows (row specs) into train blocks."""
    key = sheet_key(title)
    groups: List[dict] = []
    cur: Optional[dict] = None
    for spec in specs:
        row = spec["v"]
        vals = {f: (row[c - 1] if c <= len(row) else None) for f, c in cols.items()}
        text = {f: cell_text(v) for f, v in vals.items()}
        out_id = text.get("id", "")
        is_berth_row = not out_id and text.get("dest", "").casefold().startswith("berth")
        if out_id or cur is None or (is_berth_row and (text.get("in_id") or not cur["berth"])):
            cur = {"rows": [], "berth": not out_id}
            groups.append(cur)
        cur["rows"].append((spec["r"], vals, text, spec))

    blocks = [_build_block(key, g) for g in groups]
    # Unique keys: headcode|days, disambiguated by inbound headcode then a counter
    counts: Dict[str, int] = {}
    for b in blocks:
        counts[b.key] = counts.get(b.key, 0) + 1
    seen: Dict[str, int] = {}
    for i, b in enumerate(blocks):
        b.order = i
        k = b.key
        if counts[k] > 1:
            k = f"{k}|{b.main.get('in_id', '')}"
        seen[k] = seen.get(k, 0) + 1
        b.key = k if seen[k] == 1 else f"{k}#{seen[k]}"
        b.sort_time = cwn_run_minutes(b.main.get("time") or b.main.get("inwards") or "")
    return SheetModel(key, title, header_row, cols, max_col, blocks)


def _display_row(vals: dict, text: dict, out_ecs: bool) -> dict:
    """Display text of one row; times formatted HH.MM / HH+MM."""
    d = dict(text)
    if "time" in d:
        d["time"] = time_text(vals["time"], out_ecs)
    in_ecs = is_ecs(text["in_id"]) if text.get("in_id") else out_ecs
    for f in ("dep", "inwards"):
        if f in d:
            d[f] = time_text(vals[f], in_ecs)
    return d


_DIAGRAM = re.compile(r"^(\D*\d+)([a-z]?)(\W*)$")      # a unit diagram's number, the letter TRENT may add, a bracket


def no_letter(text: str) -> str:
    """A unit diagram as the XML numbers it, without the letter TRENT adds to some: '(19a' -> '(19'."""
    m = _DIAGRAM.match(text)
    return m[1] + m[3] if m else text


def same_diagram(x: str, y: str) -> bool:
    """19 and 19A are one diagram (the owner, 23 Dec 2026); 19A and 19B, both lettered, are not taken as one."""
    return x != y and no_letter(x) == no_letter(y) and (no_letter(x) == x or no_letter(y) == y)


def _normalise(d: dict) -> dict:
    n = {f: v.casefold() for f, v in d.items()}
    for f in ("unit", "diag", "cars"):
        if f in n:
            n[f] = norm_bracket(n[f])
    if "days" in n:
        n["days"] = canon_days(d["days"]).casefold()
    return n


def _build_block(sheet: str, group: dict) -> Block:
    rows = group["rows"]
    r0, v0, t0, _ = rows[0]
    out_ecs = is_ecs(t0.get("id", ""))
    raw = _display_row(v0, t0, out_ecs)
    main = _normalise(raw)
    units: List[UnitRow] = []
    notes, nw, in_ids = [], [], []
    if is_next_working(raw.get("dest", "")):
        nw.append((r0, canon_next_working(raw["dest"]), raw["dest"]))
    for i, (r, v, t, _) in enumerate(rows):
        d = raw if i == 0 else _display_row(v, t, out_ecs)
        n = main if i == 0 else _normalise(d)
        if n.get("in_id"):
            in_ids.append(n["in_id"])
        dest = d.get("dest", "")
        if i > 0 and is_next_working(dest):
            nw.append((r, canon_next_working(dest), dest))
            dest_is_nw = True
        else:
            dest_is_nw = False
        if d.get("unit") or (i == 0 and (d.get("diag") or d.get("pm"))):
            units.append(UnitRow(
                row=r, unit=n.get("unit", ""), am=n.get("am", ""), pm=n.get("pm", ""),
                diag=n.get("diag", ""), portion="" if (i == 0 or dest_is_nw) else n.get("dest", ""),
                in_id=n.get("in_id", ""), dep=n.get("dep", ""), frm=n.get("from", ""),
                fp=n.get("fp", ""), inwards=n.get("inwards", ""), raw=d,
                cars=n.get("cars", ""), op=n.get("op", ""), in_line=n.get("in_line", "")))
        elif i > 0 and not dest_is_nw:
            note = dest or " ".join(x for f, x in d.items() if f != "loc" and x)
            if is_next_working(note):
                nw.append((r, canon_next_working(note), note))
            elif note:
                notes.append((r, note.casefold(), note))
    if group["berth"]:
        base = main.get("in_id", "")
        key = "BERTH|" + (base or main.get("dest", ""))
    else:
        base = main.get("id", "")
        key = base
    variant = canon_days(raw["days"]) if raw.get("days") else next_working_days(t for _r, _k, t in nw)
    if variant:
        key += "|" + variant.casefold()
    return Block(sheet=sheet, key=key, base_id=base, days=main.get("days", ""),
                 is_berth=group["berth"], start_row=r0, end_row=rows[-1][0], main=main, raw=raw,
                 units=units, notes=notes, nw=nw, rows=[s for (*_, s) in rows], in_ids=in_ids,
                 variant=variant)


# --------------------------------------------------------------------------- #
# (De)serialisation - the baseline stored inside a comparison CWN keeps only the
# raw rows of each tab; blocks are rebuilt with the same parser when read back.
# --------------------------------------------------------------------------- #
def model_to_dict(m: CWNModel) -> dict:
    return {"v": 2, "other": m.other_sheets, "hint": m.day_hint, "sheets": [{
        "key": sh.key, "title": sh.title, "header_row": sh.header_row, "cols": sh.cols,
        "max_col": sh.max_col, "rows": [spec for b in sh.blocks for spec in b.rows], "footer": sh.footer,
    } for sh in m.sheets.values()]}


def model_from_dict(d: dict) -> CWNModel:
    sheets = {}
    for s in d["sheets"]:
        if "rows" not in s:
            raise ValueError("This comparison CWN was made by an older version of the app. "
                             "Run the original comparison again with this version first.")
        sm = build_sheet(s["title"], s["header_row"], {k: int(v) for k, v in s["cols"].items()},
                         s["max_col"], s["rows"])
        sm.key = s["key"]
        sm.footer = list(s.get("footer", []))
        for b in sm.blocks:
            b.sheet = sm.key
        sheets[sm.key] = sm
    return CWNModel(sheets, d.get("other", []), day_hint=d.get("hint", ""))
