"""Reading a berthing chart: its cover, and for each location sheet the berths (label, capacity, notes) and the
units in each night's finish / start columns. Used for the layout of a new chart and to compare two charts.

What the old charts carry but no longer need is left behind: the counting sections ('Start1' ... 'Finish1',
'*4 377*' rows and their COUNTIF formulas), stray columns beyond the 16 days and broken formatting."""
from __future__ import annotations

import datetime as _dt
import os
import re
from dataclasses import dataclass, field
from itertools import takewhile
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple, Union

from .mapping import Locations, norm
from .xmlread import BerthingError

DAY_COLUMNS = ["FRI FINISH", "SAT START", "SAT FINISH", "SUN START", "SUN FINISH", "MON START", "MON FINISH",
               "TUE START", "TUE FINISH", "WED START", "WED FINISH", "THUR START", "THUR FINISH", "FRI START",
               "FRI FINISH", "SAT START"]
DEPOT_DAYS = ["PREV FRI", "SATURDAY", "SUNDAY", "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "NEXT SAT"]
# the night each pair of columns shows (finish day, 0 = Monday): Fri, Sat, Sun, Mon, Tue, Wed, Thu, Fri
NIGHTS = [4, 5, 6, 0, 1, 2, 3, 4]

# '4 387', '(4 377)', '12700', and another operator's train shown by its headcode ('2T80 23+50')
_UNIT = re.compile(r"^\s*L?\s*\(?\s*(?:\d{1,2}\s*\d{3}(?:/\d)?|MAINT|\d[A-Z]\d{2}(?=\s))\b", re.I)
_COUNT_ROW = re.compile(r"^\*.*\*$")
_MARKER = re.compile(r"^(start|finish)\s*\d*$", re.I)
COUNTS_HEAD = "Unit counts"             # the heading of a siding location's counts in a chart made by the app
SECTION_HEAD = "Location"               # the banner row above each siding location (sheets with several)
COVER_DATES = re.compile(r"\s*\d{1,2}/\d{1,2}/\d{2,4}\s*[-\u2013]\s*\d{1,2}/\d{1,2}/\d{2,4}\s*")
#   a cover's date range, '13/12/26 – 15/05/27' (an en dash; charts made before it, and the planners' own, a hyphen)
COUNTS_END = "Cars"                     # ... and its last row
NOTE_MARK = " (note)"                   # (5.0.21) ends a berth's name when its notes are in its hover note
OTHER_PREFIX = "Other – "               # the label of a berth made for a location that is not on the chart's sheets
_OTHER = re.compile(r"^Other – \S+ (platform/road \S.*|\(no platform\))$")
NOTE_COLOUR = "FF0000"                  # notes about the sidings: red bold
APP_NAME = "Train Planning Tools"       # the author of a workbook the app made
VACATED = "Vacated: was "               # starts the note on a cell a unit has left (vacated_words)
SECTION_LINE = "1F4E79"                 # the line under the last berth of a siding location (app-made charts)
DATED_COLUMN = re.compile(r"^(MON|TUE|WED|THUR|FRI|SAT|SUN) (\d\d)/(\d\d) (FINISH|START)$")   # a dated chart's columns
_DEPOT_DAY = re.compile(r"^(MON|TUE|WED|THUR|FRI|SAT|SUN) (\d\d)/(\d\d)$")                  # ... on a depot sheet
SPLIT_NOTE = re.compile(r"Date splits: .*\bso each has its base tab\b")     # the Notes line of a chart split by date
CALENDAR = "Every date of the timetable, filled in its part's colour"       # a Calendar tab's first line
KEY_TITLE = "Colour key"                # the heading of a sheet's colour key (writer._colour_key)
KEY_LEFT = " \u2013 a cell a unit has left"      # said after a key's line for a colour only such cells show
NO_COLOUR = "No colour:"                # how its key's line for the dates in no part starts (splitother.left_out_line)
_DEPOT_TITLE = re.compile(r"^\s*\d{1,2}\s+\d{3}(?:/\d)?\s*$")


@dataclass
class Cell:
    text: str
    colour: str = ""            # font colour, 'RRGGBB' ('' = automatic / black)
    bold: bool = False
    fill: str = ""              # fill colour 'RRGGBB' ('' = none)
    italic: bool = False
    pad: str = ""               # an arrival's later unit of a coupled train: the first unit's text after its unit
    #                             (' 22+30'), as blank room on the right, so the units line up when aligned right
    # (4.37.26) what the cell's hover note can show, for a cell filled from an XML (None for one read from a chart)
    about: Optional["CellAbout"] = None
    vacated: str = ""           # a cell a unit has left: what was there, for its note ('' for any other cell)
    words: Optional[Tuple[int, ...]] = None     # its highlight covers only these words (by place; None: all of it)
    changed: bool = False       # its fill is a change highlight (a round's, a comparison's or a date split's), not a
    #                             mark of what the cell is (activities, rules, next-day checks): only it becomes words
    rule: bool = False          # (4.46.1) its fill marks a broken berthing rule: it becomes words as a change does
    #                             (changed is set too), but the colour key does not count it as a change


def text_shade(fill: str) -> str:
    """The darker shade of a highlight colour that marks changed words (half way to black; 4.37.26)."""
    fill = fill[-6:]
    return "".join(f"{int(fill[i:i + 2], 16) // 2:02X}" for i in (0, 2, 4))


def shade_fill(shade: str) -> str:
    """The highlight colour a shade of changed words came from (text_shade undone): one of the app's colours when
    it gives that shade, else the nearest colour that does."""
    from cwn_compare.options import PRESET_COLOURS
    shade = shade[-6:].upper()
    for colour in PRESET_COLOURS.values():
        if text_shade(colour) == shade:
            return colour[-6:].upper()
    return "".join(f"{min(255, int(shade[i:i + 2], 16) * 2):02X}" for i in (0, 2, 4))


def split_words(text: str) -> List[str]:
    """A cell's words as a highlight counts them (Cell.words): split at each space."""
    return (text or "").split(" ")


def changed_words(old: str, new: str) -> Tuple[int, ...]:
    """The places of the words in `new` that are not in `old` where they stand (a time, a unit type, 'Berth'...),
    for marking only what changed (4.37.26)."""
    from difflib import SequenceMatcher
    a, b = split_words(old), split_words(new)
    out: List[int] = []
    for op, _i1, _i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op in ("replace", "insert"):
            out += range(j1, j2)
    return tuple(i for i in out if b[i])


def vacated_words(cell: "Cell") -> str:
    """The note on a cell a unit has left (the owner's choice, 15 December): what the cell showed, and where known
    the units and the train that brought them in: 'Vacated: was 4 377 22+15 (BI8, in on 1A23)'."""
    told = cell.about
    extra = ", ".join(t for t in (" + ".join(told.units) if told else "",
                                  f"in on {told.came[0]}" if told and told.came and told.came[0] else "") if t)
    return f"{VACATED}{cell.text}" + (f" ({extra})" if extra else "")


def vacated_text(note: str) -> str:
    """The unit a vacated cell's note names, as its cell showed it (vacated_words undone): '4 377 22+15'."""
    text = note[len(VACATED):]
    m = re.fullmatch(r"(.+?) \(([^()]*)\)", text)
    return m.group(1) if m and not is_unit(m.group(2)) else text


@dataclass
class CellAbout:
    """What a chart cell's hover note can show (writer.note_text picks by the planner's tick boxes)."""
    units: Tuple[str, ...] = ()             # the unit diagrams on the train, front first ('BI8', 'BI12')
    acts: Tuple[Tuple[str, Optional[int]], ...] = ()   # activities where it stands: (id, seconds or None)
    came: Optional[Tuple[str, str, int]] = None        # the train in: (headcode, origin TIPLOC, arrival seconds)
    goes: Tuple[Tuple[str, str, int, str], ...] = ()   # the train out: (headcode, destination TIPLOC, departure
    #                                                    seconds, unit) a unit's portion each, front first
    next: str = ""                          # (4.45.1) the diagram the unit works next, as Attune's notes give it
    berths: str = ""                        # (4.45.1) the one worked out from the berths, where it differs
    issue: str = ""                         # (4.45.1) why the cell is filled light orange
    dates: Tuple[str, ...] = ()             # (17 Dec 2026) each diagram number of a joined date split: its dates
    prev: str = ""                          # (18 Dec 2026) the train out's cell: the diagram the unit came in on


@dataclass
class Block:
    """A berth: its label row and the rows under it, up to the next berth."""
    label: str
    capacity: str = ""
    height: int = 1
    units: Dict[int, List[Optional[Cell]]] = field(default_factory=dict)    # row offset -> 16 cells
    notes: Dict[int, Tuple[str, str]] = field(default_factory=dict)         # row offset -> (column A, column B)
    data_notes: Dict[Tuple[int, int], str] = field(default_factory=dict)    # (offset, day column) -> text
    section: int = 0                    # which siding location on the sheet (index into GridSheet.sections)
    codes: str = ""                     # platform / road codes ('3;3F'), for a berth of a saved location set
    tiploc: str = ""                    # its TIPLOC, for a berth of a sheet made from an XML (else the sheet's)
    # (5.0.33) on a chart made with boxes to their capacity or units, read back, so that a round of changes keeps them:
    # its box's rows (0: as tall as the sheet's others), and the notes that were in the hover note on its name
    box: int = 0
    tucked: Tuple[str, ...] = ()


@dataclass
class Runs:
    """A split tab's first line ('Runs Summer (16/05/27 to 15/09/27) and 07/10/27 to 11/12/27, week of Fri ...'), read
    back: the parts it shows (datesplit.Span, in date order) and the week they are shown for (None: not given)."""
    spans: List[Any]
    week: Any = None

    @property
    def own(self):
        """The part whose diagrams the tab shows: the one its week lies in, else its shortest (one shorter than a
        week has none)."""
        week = self.week
        return next((s for s in self.spans if week is not None and s.start <= week.start and week.end <= s.end),
                    min(self.spans, key=lambda s: s.end - s.start))


_DATES = re.compile(r"\d\d/\d\d/\d\d(?: to \d\d/\d\d/\d\d)?")
_WEEK = re.compile(r", (?:week of \w{3} (\d\d/\d\d/\d\d) to \w{3} (\d\d/\d\d/\d\d)|shorter than a week: .*)$")


def parse_runs(text: str) -> Optional[Runs]:
    """A 'Runs ...' line above a split tab's headings (engine.runs_words) read back; None for any other text."""
    from rstools import datesplit as DS
    if not text.startswith("Runs "):
        return None
    tail = _WEEK.search(text)
    body = text[len("Runs "):tail.start() if tail else len(text)]
    spans, at = [], 0
    for m in _DATES.finditer(body):
        span = DS.span_of(m.group())
        before, after = body[at:m.start()], body[m.end():]
        named = before.endswith(" (") and after.startswith(")")         # 'Summer (16/05/27 to 15/09/27)'
        if span is None or not (named or before in ("", ", ", " and ")):
            continue                                                    # (dates inside a part's own name)
        end = after[1:] if named else after
        if end and not end.startswith((", ", " and ")):
            continue
        name = before[:-2] if named else ""
        for joint in (", ", " and "):
            if at and name.startswith(joint):
                name = name[len(joint):]
                break
        spans.append(span.named(name))
        at = m.end() + named
    if not spans or at != len(body):
        return None
    week = DS.span_of(f"{tail.group(1)} to {tail.group(2)}") if tail and tail.group(1) else None
    return Runs(spans, week)


@dataclass
class GridSheet:
    name: str
    hidden: bool = False
    tab: str = ""
    corner: Tuple[str, str] = ("Siding", "")         # the header's columns A and B ('Siding', 'Capacity')
    preface: List[Tuple[str, str]] = field(default_factory=list)       # rows above the header
    lead: List[Tuple[str, str]] = field(default_factory=list)          # note rows before the first berth
    blocks: List[Block] = field(default_factory=list)
    widths: Dict[int, float] = field(default_factory=dict)             # column number (1 = A) -> width
    kind: str = "grid"
    sections: List[str] = field(default_factory=list)  # siding locations on the sheet, in order (their names)
    heads: List[str] = field(default_factory=list)     # a dated chart's night columns ([]: the week's DAY_COLUMNS)
    # (5.0.0) a dated chart's sheet for one week: where its columns start among the period's, and the sheet of the
    # whole period it is cut from (the front page reads each date from the sheet that has it)
    first_col: int = 0
    week_of: str = ""
    # (5.0.32) a chart the app made, read back: the rows each berth's box has on it, so that a round of changes keeps
    # them (0: not known, or not all the same); and a date split's own tab: the name of its location's sheet
    box_rows: int = 0
    base: str = ""
    runs: Optional[Runs] = None         # (5.0.33) a date split's tab, read back: the parts it shows
    was_red: bool = False               # (5.0.36) read back: its tab was red, with a unit to check
    # (5.0.36) read back: the cells its part of a date split has left ('berth, COLUMN: note', as the Notes list them)
    part_left: Set[str] = field(default_factory=set)
    key: Dict[str, str] = field(default_factory=dict)       # (5.0.36) read back: its colour key, 'RRGGBB' -> its words


@dataclass
class DepotBlock:
    title: str                                      # unit type, e.g. '4 377', '4 387/2'
    rows: int = 0
    cells: List[List[Optional[Cell]]] = field(default_factory=list)     # rows of 16 (finish / start columns)


@dataclass
class DepotSheet:
    name: str
    hidden: bool = False
    tab: str = ""
    blocks: List[DepotBlock] = field(default_factory=list)
    widths: Dict[int, float] = field(default_factory=dict)
    kind: str = "depot"
    heads: List[str] = field(default_factory=list)     # a dated chart's days, the first night's to the last morning
    first_col: int = 0                                 # as GridSheet's, on a dated chart read back
    week_of: str = ""
    was_red: bool = False                              # as GridSheet's
    key: Dict[str, str] = field(default_factory=dict)  # as GridSheet's


Sheet = Union[GridSheet, DepotSheet]


@dataclass
class CoverRow:
    cells: Dict[int, Tuple[str, float, bool, str]]   # column -> (text, font size, bold, colour)
    merged: bool = False                             # one line across the page (titles)


@dataclass
class Layout:
    path: str
    cover_name: str = "Cover"
    cover: List[CoverRow] = field(default_factory=list)
    sheets: List[Sheet] = field(default_factory=list)
    # (5.0.33) of a chart read back: a dated chart's days (each night's date, then the last morning's); whether its
    # Notes say its tabs are split by date; and its Calendar tab's colours (a part's name or dates -> 'RRGGBB')
    dates: List[_dt.date] = field(default_factory=list)
    split_noted: bool = False
    calendar: Dict[str, str] = field(default_factory=dict)


def place_name(sheet: "Sheet") -> str:
    """The location a sheet shows: its own name, or for a date split's tab or a dated chart's week, the name of the
    sheet it is one of."""
    return sheet.week_of or getattr(sheet, "base", "") or sheet.name


def day_heads(sheet: "Sheet") -> List[str]:
    """What each of a sheet's day columns is called ('FRI FINISH', or 'FRI 04/06 FINISH' on a dated chart)."""
    if isinstance(sheet, GridSheet):
        return list(sheet.heads) or DAY_COLUMNS
    if sheet.heads:
        return [f"{day} {what}" for pair in zip(sheet.heads, sheet.heads[1:]) for day, what in zip(pair, ("FINISH",
                                                                                                        "START"))]
    days = ["MON", "TUE", "WED", "THUR", "FRI", "SAT", "SUN"]
    return [f"{days[(n + i) % 7]} {what}" for n in NIGHTS for i, what in enumerate(("FINISH", "START"))]


def _text(v) -> str:
    """A cell's text, without characters an Excel file cannot hold (it is written into the chart again)."""
    from rstools.fsutil import clean_cell
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return clean_cell(" ".join(str(v).split()) if not isinstance(v, str) else v.strip())


def _rgb(color) -> str:
    try:
        if color is not None and color.type == "rgb" and isinstance(color.rgb, str):
            return color.rgb[-6:].upper()
    except AttributeError:
        pass
    return ""


def _typed(value) -> str:
    """The text a planner typed in a cell Excel made a date or time of: '10/12' became 10 December, '06:30' a time."""
    if isinstance(value, _dt.datetime) and value.year > 1900 and not (value.hour or value.minute):
        value = value.date()
    if isinstance(value, _dt.datetime):
        return f"{value:%H:%M}" if value.year <= 1900 else f"{value:%d/%m/%Y %H:%M}"
    if isinstance(value, _dt.date):
        return f"{value:%d/%m}"
    if isinstance(value, _dt.timedelta):
        minutes = int(value.total_seconds()) // 60
        return f"{minutes // 60:02d}:{minutes % 60:02d}"
    return f"{value:%H:%M}"


def _cell(c) -> Cell:
    fill = _rgb(c.fill.fgColor) if c.fill is not None and c.fill.fill_type == "solid" else ""
    colour = _rgb(c.font.color) if c.font is not None else ""
    value, words, shade = c.value, None, ""
    if isinstance(value, (_dt.date, _dt.time, _dt.timedelta)):
        value = _typed(value)
    if value is not None and not isinstance(value, (str, int, float)):     # rich text: a highlight's marked words
        value, words, shade = _marked(value)
    out = Cell(_text(value), "" if colour == "000000" else colour, bool(c.font.b), "" if fill == "FFFFFF" else fill,
               bool(c.font.i))
    if shade and not out.fill:
        out.fill, out.words, out.changed = shade_fill(shade), words, True
    return out


def _marked(value) -> Tuple[str, Optional[Tuple[int, ...]], str]:
    """A rich text cell's (text, marked words, their shade) as the writer marks a highlight's changed words (bold,
    in a shade of its colour): every word marked gives None; no bold coloured words gives (text, None, '')."""
    text, hits, shade = "", [], ""
    for run in value:
        piece = run if isinstance(run, str) else run.text
        font = getattr(run, "font", None)
        rgb = getattr(getattr(font, "color", None), "rgb", None) if font is not None else None
        hit = font is not None and bool(font.b) and isinstance(rgb, str)
        if hit and isinstance(rgb, str) and not shade:
            shade = rgb[-6:].upper()
        text += piece
        hits += [hit] * len(piece)
    if not shade:
        return text, None, ""
    marked, at = [], 0
    for n, word in enumerate(split_words(text)):
        if word and any(hits[at:at + len(word)]):
            marked.append(n)
        at += len(word) + 1
    every = [n for n, w in enumerate(split_words(text)) if w]
    return text, (None if marked == every else tuple(marked)), shade


def other_label(text: str) -> str:
    """The label of a berth the app made for a location not on the chart's sheets ('Other – BRGHTN platform/road 2',
    with the hyphen of an older version's read as the en dash), or '' for any other text."""
    from rstools.naming import same_dash
    text = same_dash(text)
    return text if _OTHER.match(text) else ""


def other_boxes(sheet: "GridSheet") -> Dict[str, int]:
    """The rows (Block.box) of each 'Other – ...' berth on a sheet, by its label, for making it again as it was."""
    return {b.label: b.box for b in sheet.blocks if other_label(b.label)}


def drop_other(sheet: "GridSheet") -> None:
    """Take the 'Other – ...' berths off a sheet read from a chart, with their siding locations (always the sheet's
    last): they are made afresh each time a chart is filled, for the units that need them."""
    if other_boxes(sheet):
        sheet.blocks = [b for b in sheet.blocks if not other_label(b.label)]
        sheet.sections = sheet.sections[:max([b.section for b in sheet.blocks] + [-1]) + 1]


def _vacated_note(c) -> str:
    """The lines of a cell's hover note that say what a unit left there ('' for none)."""
    note = c.comment.text if c.comment is not None else ""
    return "\n".join(line.strip() for line in (note or "").splitlines() if line.startswith(VACATED))


def _day_cell(c) -> Optional[Cell]:
    """A unit's cell, or one a unit has left, as read from a chart (None for an empty one)."""
    vacated = _vacated_note(c)
    if not vacated and not _text(c.value):
        return None
    out = _cell(c)
    out.vacated = vacated
    return out


def is_unit(text: str) -> bool:
    return bool(_UNIT.match(text or "")) or text.strip().upper() in ("TLK", "SPARE")


def read_chart(path: str, locations: Optional[Locations] = None) -> Layout:
    """Read a berthing chart (.xlsx). Raises BerthingError with a plain message if it cannot be used."""
    import openpyxl
    from rstools.fsutil import check_office_file, long_path
    name = os.path.basename(path)
    try:
        check_office_file(long_path(path))
        wb = openpyxl.load_workbook(long_path(path), rich_text=True)     # (a highlight's marked words)
    except PermissionError:
        from rstools.fsutil import open_elsewhere
        raise BerthingError(open_elsewhere(path))
    except Exception as exc:
        from rstools.errorlog import detail
        raise BerthingError(f"'{name}' could not be read as an Excel workbook{detail(exc)}. Open it in Excel, save it "
                            "and try again.")
    try:
        out = Layout(path)
        bases = _split_bases(wb)
        for ws in wb.worksheets:
            sheet = _read_sheet(ws, locations, bases.get(ws.title, ""))
            if sheet is not None:
                sheet.key = _key_words(ws)
                out.sheets.append(sheet)
            elif not out.cover and not out.sheets:
                out.cover_name, out.cover = ws.title.strip() or "Cover", _read_cover(ws)
        # (22 Dec 2026) a chart's red tabs are worked out afresh each time: read back as a layout, they lose it
        said = [v for ws in wb.worksheets if ws.title == "Notes"
                for (v,) in ws.iter_rows(min_col=1, max_col=1, values_only=True) if isinstance(v, str)]
        red = {n for v in said if (m := _RED_NOTE.match(v)) for n in m.group(1).split(", ")}
        for sh in out.sheets:
            if sh.name in red and sh.tab.upper()[-6:] == RED_TAB:
                sh.tab, sh.was_red = "", True
        at = said.index(PART_LEFT) + 1 if PART_LEFT in said else len(said)
        left = list(takewhile(lambda v: f": {VACATED}" in v, said[at:]))
        for sh in out.sheets:
            if isinstance(sh, GridSheet):
                sh.part_left = {v[len(sh.name) + 2:] for v in left if v.startswith(f"{sh.name}, ")}
        out.split_noted = any(SPLIT_NOTE.match(v) for v in said)
        out.calendar = next((_calendar_colours(ws) for ws in wb.worksheets
                             if _text(ws.cell(1, 1).value) == CALENDAR), {})
        for sh in out.sheets:
            if sh.was_red and isinstance(sh, GridSheet):
                sh.tab = _part_colour(out, sh)
        _find_dates(out, said, name)
        _own_boxes(out, wb.properties.creator == APP_NAME)
    finally:
        wb.close()
    if not out.sheets:
        raise BerthingError(f"No berthing chart sheets were found in '{name}' (sheets with FRI FINISH / SAT START "
                            "headings).")
    return out


def _split_bases(wb) -> Dict[str, str]:
    """{tab: the name of its location's sheet} for a chart's tabs split by date (_find_bases), found before its sheets
    are read: a tab's berths are those the berth list has for its location."""
    lines = {ws.title: next((t for r in range(1, 5) if (t := _text(ws.cell(r, 1).value)).startswith("Runs ")), "")
             for ws in wb.worksheets}
    stub = Layout("", sheets=[GridSheet(n, preface=[(t, "")] if t else []) for n, t in lines.items()])
    _find_bases(stub)
    runs = {n: parse_runs(t) for n, t in lines.items()}

    def stem(name: str) -> str:
        """A tab's name without its own part's dates or name (datesplit.tab_name); '' when it does not end in one."""
        got = runs.get(name)
        tag = "".join(ch for ch in got.own.tab() if ch not in "[]:*?/\\").strip()[:20] if got is not None else ""
        name = re.sub(r" \(\d+\)$", "", name)
        return name[:-len(tag) - 1].rstrip() if tag and name.endswith(" " + tag) else ""
    out = {}
    for sh in stub.sheets:
        base = getattr(sh, "base", "")
        # (before 4.37.25 every tab, the main part's too, was named with its part)
        out[sh.name] = stem(base) or base or stem(sh.name)
    return out


def _key_words(ws) -> Dict[str, str]:
    """What each highlight colour means on a sheet, from its colour key ({} for none): filled lines, then the lines of
    a highlight shown as its changed words, by the colour their shade came from."""
    col = next((c for c in range(17, min(ws.max_column, 40) + 1) if _text(ws.cell(1, c).value) == KEY_TITLE), 0)
    if not col:
        return {}
    out: Dict[str, str] = {}
    shades: Dict[str, str] = {}
    r = 2
    while words := _text(ws.cell(r, col).value).removesuffix(KEY_LEFT):
        cell = ws.cell(r, col)
        if cell.fill.fill_type == "solid":
            out.setdefault(_rgb(cell.fill.fgColor), words)
        elif _rgb(cell.font.color):
            shades.setdefault(shade_fill(_rgb(cell.font.color)), words)
        r += 1
    return {**shades, **out}


def _part_colour(layout: Layout, sheet: GridSheet) -> str:
    """The colour a date split's own tab had before it was red (5.0.37): its part's on the Calendar tab, else that of
    another tab of the part ('' for a tab that is not a split's own, or when nothing says)."""
    if not sheet.base or sheet.runs is None:
        return ""
    own = sheet.runs.own
    if own.label() in layout.calendar:
        return layout.calendar[own.label()]
    base_tab = {sh.name: sh.tab for sh in layout.sheets}
    return next((sh.tab for sh in layout.sheets if isinstance(sh, GridSheet) and sh.base and sh.runs is not None
                 and sh.runs.own.dates() == own.dates() and sh.tab and sh.tab != base_tab.get(sh.base)), "")


def _calendar_colours(ws) -> Dict[str, str]:
    """A Calendar tab's key: each part's name or dates and its colour."""
    out: Dict[str, str] = {}
    for r in range(ws.max_row, 3, -1):
        if _text(ws.cell(r, 1).value) == "Key":
            break
        label, fill = _text(ws.cell(r, 2).value), _rgb(ws.cell(r, 1).fill.fgColor)
        if label and fill and not label.startswith(NO_COLOUR):
            out[label.removesuffix(" (main part)")] = fill
    return out


def _find_dates(layout: Layout, said: Sequence[str], name: str) -> None:
    """A dated chart's days (Layout.dates), and where each of its sheets starts among them (first_col, and week_of
    for a sheet of one week). The columns give no year: the period is the cover's, else the Notes'."""
    dated = [sh for sh in layout.sheets if sh.heads]
    if not dated:
        return
    from .dated import days_of, depot_heads
    on = [text for row in layout.cover for (text, *_x) in row.cells.values() if COVER_DATES.fullmatch(text)]
    on += [m.group(1) for v in said if (m := _DATED_NOTE.match(v))]
    for text in on:
        ends = [_day_of(t) for t in re.findall(r"\d{1,2}/\d{1,2}/\d{2,4}", text)]
        if len(ends) != 2 or ends[0] is None or ends[1] is None or not 0 <= (ends[1] - ends[0]).days <= 1000:
            continue
        dates = days_of(ends[0], ends[1])
        days = depot_heads(dates)
        starts = [_days_in(sh, days) for sh in dated]
        if len(dated) == len(layout.sheets) and -1 not in starts:
            layout.dates = dates
            for sh, at in zip(dated, starts):
                sh.first_col = 2 * at
                tail = f" {dates[at]:%d.%m}"                    # (dated.weekly names a week's sheet so)
                if sh.name.endswith(tail):
                    sh.week_of = sh.name[:-len(tail)]
            return
    raise BerthingError(f"'{name}' is a dated berthing chart, but the dates on its cover are not those of its sheets' "
                        "columns, so its nights cannot be told. Put its first and last night on the cover (such as "
                        "04/06/27 – 24/06/27), or make the chart again.")


_DATED_NOTE = re.compile(r"A dated chart of \d+ nights?, \w{3} (\d\d/\d\d/\d{4} to \w{3} \d\d/\d\d/\d{4}):")


def _day_of(text: str) -> Optional[_dt.date]:
    for form in ("%d/%m/%y", "%d/%m/%Y"):
        try:
            return _dt.datetime.strptime(text, form).date()
        except ValueError:
            continue
    return None


def _days_in(sheet: "Sheet", days: List[str]) -> int:
    """Where a dated sheet's days start among a period's ('FRI 04/06', 'SAT 05/06'...); -1 when they are not in it."""
    own = [*sheet.heads] if isinstance(sheet, DepotSheet) else \
        [h.rpartition(" ")[0] for h in [*sheet.heads[::2], sheet.heads[-1]]]
    return next((i for i in range(len(days) - len(own) + 1) if days[i:i + len(own)] == own), -1)


def _own_boxes(layout: Layout, ours: bool) -> None:
    """Whether a chart the app made has its berths' boxes as built (each sheet's all as tall: GridSheet.box_rows) or
    to their capacity or units (writer.ROW_MODES), and then each box's own rows (Block.box, read as found) kept."""
    grids = [sh for sh in layout.sheets if isinstance(sh, GridSheet) and sh.blocks]
    small = ours and any(sh.box_rows < 3 or b.box < 0 for sh in grids for b in sh.blocks)
    for sh in grids:
        for b in sh.blocks:
            b.box = abs(b.box) if small else 0


def one_sheet_each(layout: Layout) -> Layout:
    """A chart read as the layout of a new one: a sheet for each location, without a date split's other tabs and their
    'Runs ...' lines, a dated chart's weeks and dates, or the rows its berths' boxes had."""
    kept: Dict[str, Sheet] = {}
    for sh in layout.sheets:
        name = norm(place_name(sh))
        if name in kept and (sh.week_of or getattr(sh, "base", "")):
            continue
        sh.name = place_name(sh)
        if isinstance(sh, GridSheet):
            sh.preface = [(a, b) for a, b in sh.preface if parse_runs(a) is None]
            sh.base, sh.runs = "", None
            for blk in sh.blocks:
                blk.box, blk.tucked = 0, ()
        sh.heads, sh.first_col, sh.week_of = [], 0, ""
        kept[name if name not in kept else f"{name}\n{len(kept)}"] = sh
    layout.sheets, layout.dates, layout.split_noted, layout.calendar = list(kept.values()), [], False, {}
    return layout


def _find_bases(layout: Layout) -> None:
    """The base tab of each date split's own tab (GridSheet.base), on a chart whose tabs were split by date: both
    start with a 'Runs ...' line, every base tab's for the same week (engine.runs_words), and a split's own tabs follow
    their base, named after it (datesplit.tab_name, which cuts a long name). A tab moved in Excel goes by its name."""
    week_of = {sh.name: sh.preface[0][0].rpartition(", week of ")[2] for sh in layout.sheets
               if isinstance(sh, GridSheet) and sh.preface and sh.preface[0][0].startswith("Runs ")}
    main = next(iter(week_of.values()), "")             # (the first is always a base tab)
    bases = [n for n, week in week_of.items() if week == main]
    last = ""
    for sh in layout.sheets:
        if not isinstance(sh, GridSheet) or sh.name not in week_of:
            continue
        if week_of[sh.name] == main:
            last = sh.name
        elif sh.name.startswith((last + " ", last[:6])):
            sh.base = last
        else:
            sh.base = max((n for n in bases if sh.name.startswith(n + " ")), key=len, default="")


def _read_cover(ws) -> List[CoverRow]:
    merged = {r.min_row for r in ws.merged_cells.ranges if r.max_col - r.min_col >= 3}
    rows: List[CoverRow] = []
    last = 0
    for r in range(1, min(ws.max_row, 80) + 1):
        cells = {}
        for c in range(1, min(ws.max_column, 15) + 1):
            cell = ws.cell(r, c)
            t = _text(cell.value)
            if t and not t.startswith("="):
                cells[c] = (t, float(cell.font.sz or 10), bool(cell.font.b), _rgb(cell.font.color))
        rows.append(CoverRow(cells, r in merged))
        if cells:
            last = r
    return rows[:last]


def _header(ws) -> Optional[Tuple[int, int, str]]:
    """(header row, first day column, kind) of a location sheet, or None for any other sheet. A dated chart's columns
    name their dates too ('FRI 04/06 FINISH')."""
    for r in range(1, min(ws.max_row, 10) + 1):
        for c in range(1, min(ws.max_column, 8) + 1):
            t = _text(ws.cell(r, c).value).upper()
            if t == "FRI FINISH" or (m := DATED_COLUMN.match(t)) and m.group(4) == "FINISH":
                return r, c, "grid"
            if t == "FINISH" and _text(ws.cell(r, c + 1).value).upper() == "START":
                return r, c, "depot"
    return None


def _dated_heads(ws, row: int, col: int) -> List[str]:
    """A dated chart's column headings on a location sheet, from its first day column ([] for the standard week)."""
    out: List[str] = []
    while DATED_COLUMN.match(t := _text(ws.cell(row, col + len(out)).value).upper()):
        out.append(t)
    return out[:len(out) // 2 * 2]


def _dated_days(ws, row: int, col: int) -> List[str]:
    """A dated chart's days above a depot sheet's FINISH / START headings, each once ([] for the standard week)."""
    n = 0
    while _text(ws.cell(row, col + n).value).upper() in ("FINISH", "START"):
        n += 1
    found = [_text(ws.cell(row - 1, col + i).value).upper() for i in [0, *range(1, n - 1, 2), n - 1]] if row > 1 else []
    return found if found and all(_DEPOT_DAY.match(t) for t in found) else []


def _widths(ws) -> Dict[int, float]:
    from openpyxl.utils import column_index_from_string
    out = {}
    for letter, dim in ws.column_dimensions.items():
        try:
            if dim.width:
                out[column_index_from_string(letter)] = float(dim.width)
        except ValueError:
            continue
    return out


ORDER_ONLY_LINE = ("This date split may only be due to an error: the trains, times and roads here are the same as on "
                   "the {base} tab; only the order of the units or their next-day workings differ. Check these "
                   "dates' diagrams in Attune.")
RED_TAB = "FF0000"
_RED_NOTE = re.compile(r"\d+ tabs? in red, with a unit to check: (.*)\.$")


# The Notes heading over the cells a date split's parts have left (engine), which a round of changes keeps
PART_LEFT = "Cells a unit has left, filled in their part's colour with a note:"


def red_note(names: Sequence[str]) -> str:
    """The Notes line naming a chart's red tabs (and how a chart read back as a layout knows them: _RED_NOTE)."""
    from rstools.naming import plural
    return f"{plural(len(names), 'tab')} in red, with a unit to check: {', '.join(names)}."


def split_line(text: str) -> bool:
    """Whether a line above a sheet's headings says which dates of a date split the tab shows, or that the split may
    be an error: the chart's own lines, not notes about the location."""
    return parse_runs(text) is not None or _own_line(text)


def _own_line(text: str) -> bool:
    """Whether a line above a sheet's header is one the chart itself wrote about a suspect date split
    (ORDER_ONLY_LINE), which a chart used as a layout must not carry into the next chart."""
    return text.startswith(ORDER_ONLY_LINE.split("{")[0])


def _tab(ws) -> str:
    return _rgb(ws.sheet_properties.tabColor) if ws.sheet_properties.tabColor is not None else ""


def _read_sheet(ws, locations: Optional[Locations], base: str = "") -> Optional[Sheet]:
    """A location sheet read (None for any other); `base`: the name of its location's sheet, for a split tab."""
    found = _header(ws)
    if found is None:
        return None
    hdr, col0, kind = found
    if kind == "depot":
        return _read_depot(ws, col0, _dated_days(ws, hdr, col0))
    sheet = GridSheet(ws.title.strip(), ws.sheet_state != "visible", _tab(ws),
                      (_text(ws.cell(hdr, 1).value) or "Siding", _text(ws.cell(hdr, 2).value) if col0 > 2 else ""),
                      widths=_widths(ws), heads=_dated_heads(ws, hdr, col0), base=base)
    width = len(sheet.heads) or 16
    sheet.preface = [(_text(ws.cell(r, 1).value), _text(ws.cell(r, 2).value)) for r in range(1, hdr)
                     if _text(ws.cell(r, 1).value) or _text(ws.cell(r, 2).value)]
    sheet.preface = [(a, b) for a, b in sheet.preface if not _own_line(a)]
    sheet.runs = next((got for a, _b in sheet.preface if (got := parse_runs(a))), None)
    place = base or (re.sub(r" \d\d\.\d\d$", "", sheet.name) if sheet.heads else sheet.name)    # (a week's sheet)
    known = locations.sheet(place) if locations is not None else {}
    cur: Optional[Block] = None
    offset = 0
    counting = False
    ended = False                   # the current siding location has ended (its counts or its line were passed)
    names: Dict[int, str] = {}      # section -> its name, where the chart gives one ('Start2  Brighton Wall Siding')
    heads: Dict[int, str] = {}      # section -> the name on its 'Location – <name>' banner (a chart made by the app)
    section = 0
    shaded = 0                      # the last berth's rows whose name cells are shaded, as the app's are
    hidden: Dict[int, List[str]] = {}       # berth -> its notes in its name's hover note (5.0.21, smaller boxes)

    def end_section(name: str = ""):
        nonlocal ended
        if sheet.blocks and not ended:
            ended = True
        if name and sheet.blocks:
            names.setdefault(section, name)
    last = hdr
    for r in _rows_with_cells(ws, hdr + 1):
        if r > last + 1:                            # rows with no cells at all, read as empty rows are:
            if counting:                            # inside the old counts they end the location,
                end_section()
            elif cur is not None:                   # otherwise they are empty rows of the current berth
                offset += r - last - 1
                cur.height = offset + 1
        last = r
        a, b = _text(ws.cell(r, 1).value), _text(ws.cell(r, 2).value) if col0 > 2 else ""
        if a.endswith(NOTE_MARK):           # (5.0.21) a smaller box's name: its notes are in its hover note
            a = a[:-len(NOTE_MARK)].rstrip()
            note = ws.cell(r, 1).comment
            hidden[len(sheet.blocks)] = [t.strip() for t in (note.text if note else "").splitlines() if t.strip()]
        other = other_label(a)
        if other and _rgb(ws.cell(r, 1).font.color) == NOTE_COLOUR:
            a = other = ""                  # a round before 5.0.32 left an 'Other' berth's name as a note of another
        data = [ws.cell(r, col0 + i) for i in range(width)]
        if a.startswith(SECTION_HEAD + " \u2013 ") and not any(_text(c.value) for c in data):
            # the banner above a siding location: it names the next berths' location and is not a berth or a note
            if sheet.blocks:
                ended = True
            heads[section + 1 if sheet.blocks else 0] = a[len(SECTION_HEAD) + 3:].strip()
            continue
        if _MARKER.match(a):
            counting = a.lower().startswith("start")        # 'Start1' ... 'Finish1': the old counts
            end_section(b if counting else "")
            continue
        if a.startswith(COUNTS_HEAD):                       # a chart made by the app: 'Unit counts – <name>'
            counting = True
            end_section(a[len(COUNTS_HEAD):].strip(" -–:"))
            continue
        if counting and a == COUNTS_END:
            counting = False
            continue
        formulas = any(isinstance(c.value, str) and c.value.startswith("=") for c in data)
        if counting or _COUNT_ROW.match(a) or formulas:
            end_section()
            continue
        if other or a and _is_label(a, b, known):
            if other:                       # a siding location of its own, named by its label
                a, ended = other, bool(sheet.blocks)
                heads[section + 1 if ended else 0] = other
            if ended:
                section, ended = section + 1, False
            cur = Block(a, b if _capacity(b) else "", section=section)
            if b and not _capacity(b):
                cur.notes[0] = ("", b)
            sheet.blocks.append(cur)
            offset = 0
        elif cur is not None:
            offset += 1
            cur.height = offset + 1
            if a or b:
                cur.notes[offset] = (a, b)
        elif a or b:
            sheet.lead.append((a, b))
        if cur is None:
            continue
        if offset == 0:
            shaded = 0
        if ws.cell(r, 1).fill.fill_type:
            shaded = offset + 1
        row: List[Optional[Cell]] = []
        for i, c in enumerate(data):
            t = _text(c.value)
            if not t or is_unit(t):
                row.append(_day_cell(c))
            else:
                cur.data_notes[(offset, i)] = t
                row.append(None)
        if any(row):
            cur.units[offset] = row
            cur.height = max(cur.height, offset + 1)
        if _section_line(ws.cell(r, 1)):
            end_section()
    _join_labels(sheet, known)
    _hidden_notes(sheet, hidden)
    tall = [blk.height for blk in sheet.blocks]
    if tall and shaded:                                 # (rows under the last box are not its: its name's are shaded)
        tall[-1] = shaded
    heights = set(tall)
    for i, blk in enumerate(sheet.blocks):              # (below 0: with notes in its name's hover note; _own_boxes)
        blk.box = -tall[i] if i in hidden else tall[i]
    if len(heights) == 1 and ws.parent.properties.creator == APP_NAME:
        sheet.box_rows = heights.pop()
    sheet.sections = _section_names(sheet, {**names, **heads}, section + 1, place) if sheet.blocks else []
    for blk in sheet.blocks:                     # trailing empty rows at the end of the sheet are not kept
        used = [o for o in blk.units] + [o for o in blk.notes] + [o for o, _c in blk.data_notes]
        blk.height = max([blk.height if blk is not sheet.blocks[-1] else 1] + [o + 1 for o in used])
    return sheet


def _hidden_notes(sheet: GridSheet, hidden: Dict[int, List[str]]) -> None:
    """Notes a smaller box had no room for, read from its name's hover note (writer._grid_body: the notes under the
    name on one line, then each note of the box) and put back on the berth."""
    from .writer import LONG_DATA_NOTE, LONG_NOTE
    for i, lines in hidden.items():
        if i >= len(sheet.blocks):
            continue
        blk = sheet.blocks[i]
        blk.tucked = tuple(lines)
        under = any(o for o in blk.notes)               # its short notes had room: all the hidden ones are the box's
        in_box = any(len(t) > LONG_DATA_NOTE for t in blk.data_notes.values())
        heads = day_heads(sheet)
        for n, text in enumerate(lines):
            head, _colon, day = text.partition(": ")        # (a short note of a day column, with no room in it)
            if day and head in heads:
                at = heads.index(head)
                blk.data_notes[(next(o for o in range(99) if (o, at) not in blk.data_notes), at)] = day
            elif (n == 0 and not under) or (len(text) > LONG_NOTE and not in_box):
                blk.notes[max([0, *blk.notes]) + 1] = (text, "")
            else:
                blk.data_notes[(max([-1] + [o for o, _c in blk.data_notes]) + 1, 0)] = text


_NOTE_WORDS = re.compile(r"^(no attatch|no attach|/detach|allowed|permissive|no permissive|le|ce|cet|max \d+ cet|"
                         r"country end|london end|stp check|attach/detach|with \w+|hand bash|note\b.*|\d+ \d{3} from|"
                         r"no det .*|dn sdg nth|12 car only.*|access .*)$", re.I)
_LABEL_WORDS = re.compile(r"^(plat(form)?\s*\d|p\d|\d{1,2}$|\d{1,2}\s+(up\s+)?(sdg|siding|shed)|no\s*\d+\s|sdg\s*\d|"
                          r"siding|shed\s*\d|down\s|up\s|dn\s|back road|middle r|loop$)", re.I)


def _section_line(cell) -> bool:
    """The line a chart made by the app draws under the last berth of a siding location."""
    side = cell.border.bottom if cell.border is not None else None
    return bool(side is not None and side.style in ("medium", "thick") and _rgb(side.color) == SECTION_LINE)


def _section_names(sheet: GridSheet, given: Dict[int, str], n: int, place: str = "") -> List[str]:
    """A name for each siding location: the chart's own ('Victoria Sidings') where it tells them apart, else one
    made from its berths ('Platforms', 'Sidings', 'Down North Sidings', or the berth's label), written out in full
    ('Middle Rd' becomes 'Middle Road'). `place`: the location the sheet shows (a split tab's base)."""
    from collections import Counter
    uses = Counter(norm(v) for v in given.values())
    n_own = n - sum(1 for v in given.values() if other_label(v))    # (less any 'Other – ...' berths)
    out, plain = [], []                 # plain: the name to fall back on if two come out the same
    for i in range(n):
        name = given.get(i, "")
        labels = [b.label for b in sheet.blocks if b.section == i]
        if other_label(name):
            out.append(name)
            plain.append(name)
            continue
        if name and uses[norm(name)] == 1 and (n_own == 1 or norm(name) != norm(place)):
            out.append(tidy_name(name))
            plain.append(name)
            continue
        out.append(name or place if n_own == 1 else _name_from(labels))
        plain.append(out[-1] if len(labels) < 2 else f"{tidy_name(labels[0])} to {tidy_name(labels[-1])}")
    return _unique(out, plain)


def _unique(names: List[str], plain: List[str]) -> List[str]:
    """Two siding locations on a sheet never share a name (the berth list and the TIPLOC lines find them by it):
    where two would ('Sidings' and 'Sidings'), each takes its plainer name ('Siding 1 to Siding 2'), then a
    number if that still clashes."""
    from collections import Counter
    count = Counter(norm(x) for x in names)
    out = [plain[i] if x and count[norm(x)] > 1 else x for i, x in enumerate(names)]
    seen: Counter = Counter()
    for i, x in enumerate(out):
        seen[norm(x)] += 1
        if x and seen[norm(x)] > 1:
            out[i] = f"{x} ({seen[norm(x)]})"
    return out


_SHORT = {"sdg": "Siding", "sdgs": "Sidings", "rd": "Road", "dn": "Down", "plat": "Platform", "batt": "Battersea",
          "carr": "Carriage"}
_ENDS = {"n": "North", "s": "South"}            # only as the last word: 'Down Sdg S'
_PLATFORM = re.compile(r"^(plat(form)?|p)\s*\d", re.I)
_NUMBER = re.compile(r"^(no\.?|\d+[a-z]?)$", re.I)
_NOUNS = {"siding", "sidings", "shed", "road", "platform", "platforms", "loop", "yard", "depot"}


def tidy_name(name: str) -> str:
    """A siding location's name with the chart's short forms written out: 'Batt Pier Sdgs' becomes 'Battersea Pier
    Sidings', 'Down Sdg S' becomes 'Down Siding South'."""
    words = name.split()
    out = []
    for i, w in enumerate(words):
        key = w.casefold().rstrip(".")
        if i == len(words) - 1 and i and key in _ENDS:
            out.append(_ENDS[key])
        else:
            out.append(_SHORT.get(key, w))
    return " ".join(out)


def _name_from(labels: List[str]) -> str:
    """A siding location's name from its berths' labels: 'Platforms' for platforms, else the words they share
    without their numbers ('No 1 Down N' ... 'No 4 Down N' make 'Down North Sidings', 'Sdg 1' ... 'Sdg 3' make
    'Sidings')."""
    if not labels:
        return ""
    if len(labels) == 1:
        return tidy_name(labels[0])
    if all(_PLATFORM.match(lab) for lab in labels):
        return "Platforms"
    words = [[w for w in re.sub(r"(?<=[a-z])(?=\d)", " ", lab, flags=re.I).split() if not _NUMBER.match(w)]
             for lab in labels]
    tail = ""                               # '(BTN)', which a berth made from an XML may end with, goes last
    ends = {w[-1] for w in words if w}
    if len(ends) == 1 and all(w for w in words) and next(iter(ends)).startswith("("):
        tail = " " + next(iter(ends))
        words = [w[:-1] for w in words]
    common: List[str] = []
    for column in zip(*words):
        if len({w.casefold() for w in column}) != 1:
            break
        common.append(column[0])
    if not common or not any(c.isalnum() for c in "".join(common)):
        return f"{tidy_name(labels[0])} to {tidy_name(labels[-1])}"
    head = tidy_name(" ".join(common)).split()
    last = head[-1].casefold()
    if last in ("siding", "platform", "road"):
        head[-1] += "s"
    elif last not in _NOUNS:
        head.append("Sidings")
    return " ".join(head) + tail


def _join_labels(sheet: GridSheet, known: dict):
    """Berths written on two lines with the same first line ('Battersea' / 'Pier No 1', 'Battersea' / 'Pier No 2')
    take both lines as their label, so they can be told apart."""
    seen: Dict[str, int] = {}
    for blk in sheet.blocks:
        seen[norm(blk.label)] = seen.get(norm(blk.label), 0) + 1
    for blk in sheet.blocks:
        second = blk.notes.get(1, ("", ""))[0]
        joined = f"{blk.label} {second}"
        if seen[norm(blk.label)] > 1 and second and (not known or norm(joined) in known):
            blk.label = joined
            del blk.notes[1]


def _capacity(text: str) -> bool:
    return bool(re.fullmatch(r"\d{1,2}(\s*(gx|\(\d+\)|/\d+))?", text.strip(), re.I))


def _rows_with_cells(ws, first: int) -> List[int]:
    """The rows from `first` on that hold any cell (a value or a format), in order: a chart with one stray value far
    down is read in a moment, not row by row through a million empty ones (each ws.cell() call makes a cell)."""
    cells = getattr(ws, "_cells", None)
    if cells is None:                               # (a read-only sheet: every row)
        return list(range(first, ws.max_row + 1))
    return sorted({r for r, _c in cells if r >= first})


def _is_label(a: str, b: str, known: dict) -> bool:
    """Whether column A starts a berth: a label in the berth list for this sheet, or (for a sheet not in the
    list) one that reads like a berth and not like a note."""
    if known:
        return norm(a) in known
    if _NOTE_WORDS.match(a):
        return False
    return bool(_LABEL_WORDS.match(a)) and (not b or _capacity(b))


def _read_depot(ws, col0: int, days: Sequence[str] = ()) -> DepotSheet:
    sheet = DepotSheet(ws.title.strip(), ws.sheet_state != "visible", _tab(ws), widths=_widths(ws), heads=list(days))
    width = 2 * (len(days) - 1) if days else 16
    cur: Optional[DepotBlock] = None
    last = 0
    ours = ws.parent.properties.creator == APP_NAME
    for r in _rows_with_cells(ws, 1):
        gap = r > last + 1
        if gap and cur is not None:                 # rows with no cells at all: empty rows of the current block
            for _ in range(r - last - 1):
                cur.rows += 1
                cur.cells.append([None] * width)
        last = r
        a = _text(ws.cell(r, col0).value)
        if _DEPOT_TITLE.match(a) and not _text(ws.cell(r, col0 + 1).value):
            if ours and gap and cur is not None:    # (the empty row the app leaves before a block is not the last's)
                cur.rows -= 1
            cur = DepotBlock(" ".join(a.split()))
            sheet.blocks.append(cur)
            continue
        if cur is None:
            continue
        vals = [ws.cell(r, col0 + i) for i in range(width)]
        heads = {_text(c.value).upper() for c in vals}
        if heads & {"FINISH", "START"} or heads & set(DEPOT_DAYS) or heads & set(days):
            continue                                # the block's day headings
        if any(isinstance(c.value, str) and c.value.startswith("=") for c in vals):
            continue                                # old COUNTA totals
        cur.rows += 1
        cur.cells.append([_day_cell(c) for c in vals])
    for blk in sheet.blocks:                        # trailing empty rows are capacity, kept as the block height
        while blk.cells and not any(blk.cells[-1]):
            blk.cells.pop()
    return sheet


# --------------------------------------------------------------------------- the app's built-in layout
DEFAULT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "default_layout.json.gz")
_default_cache: Dict[str, object] = {}


def to_dict(layout: Layout) -> dict:
    """A layout as plain data, without any units (only the berths, their notes and the cover)."""
    sheets = []
    for sh in layout.sheets:
        if isinstance(sh, DepotSheet):
            sheets.append({"kind": "depot", "name": sh.name, "hidden": sh.hidden, "tab": sh.tab,
                           "widths": sh.widths, "blocks": [{"title": b.title, "rows": max(b.rows, len(b.cells))}
                                                           for b in sh.blocks]})
            continue
        sheets.append({"kind": "grid", "name": sh.name, "hidden": sh.hidden, "tab": sh.tab, "corner": list(sh.corner),
                       "preface": [list(x) for x in sh.preface], "lead": [list(x) for x in sh.lead],
                       "widths": sh.widths, "sections": sh.sections,
                       "blocks": [{"label": b.label, "capacity": b.capacity, "height": b.height, "section": b.section,
                                   "notes": {str(k): list(v) for k, v in b.notes.items()},
                                   "data_notes": {f"{o},{i}": t for (o, i), t in b.data_notes.items()},
                                   **({"codes": b.codes} if b.codes else {}),
                                   **({"tiploc": b.tiploc} if b.tiploc else {})}
                                  for b in sh.blocks]})
    return {"cover_name": layout.cover_name,
            "cover": [{"cells": {str(c): list(v) for c, v in row.cells.items()}, "merged": row.merged}
                      for row in layout.cover],
            "sheets": sheets}


def from_dict(data: dict, path: str = "") -> Layout:
    out = Layout(path, data.get("cover_name", "Cover"),
                 [CoverRow({int(c): (v[0], float(v[1]), bool(v[2]), v[3]) for c, v in row["cells"].items()},
                           bool(row.get("merged"))) for row in data.get("cover", [])])
    for sh in data.get("sheets", []):
        widths = {int(k): float(v) for k, v in (sh.get("widths") or {}).items()}
        if sh.get("kind") == "depot":
            out.sheets.append(DepotSheet(sh["name"], sh.get("hidden", False), sh.get("tab", ""),
                                         [DepotBlock(b["title"], int(b.get("rows", 0))) for b in sh["blocks"]],
                                         widths))
            continue
        blocks = []
        for b in sh["blocks"]:
            notes = {int(k): (v[0], v[1]) for k, v in (b.get("notes") or {}).items()}
            data_notes = {(int(k.split(",")[0]), int(k.split(",")[1])): t
                          for k, t in (b.get("data_notes") or {}).items()}
            blocks.append(Block(b["label"], b.get("capacity", ""), int(b.get("height", 1)), {}, notes, data_notes,
                                int(b.get("section", 0)), str(b.get("codes", "") or ""),
                                str(b.get("tiploc", "") or "")))
        corner = list(sh.get("corner") or ["Siding", ""]) + [""]
        out.sheets.append(GridSheet(sh["name"], sh.get("hidden", False), sh.get("tab", ""), (corner[0], corner[1]),
                                    [(x[0], x[1]) for x in sh.get("preface", [])],
                                    [(x[0], x[1]) for x in sh.get("lead", [])],
                                    blocks, widths, sections=list(sh.get("sections") or [])))
    return out


def save_default(chart: str, out: str = DEFAULT_FILE) -> dict:
    """Make the app's built-in layout from a berthing chart (run when a new chart should become the default:
    python -m rstools.berthing.layout CHART.xlsx). Only the layout is kept - no trains."""
    import datetime
    import gzip
    import json
    from .mapping import load
    layout = read_chart(chart, load())
    for sh in layout.sheets:
        if isinstance(sh, GridSheet):
            drop_other(sh)
    data = to_dict(layout)
    data["source"] = os.path.basename(chart)
    data["made"] = datetime.date.today().isoformat()
    from rstools.fsutil import atomic_path
    with (atomic_path(out) as tmp, open(tmp, "xb") as raw,                 # (written safely, with no file name or
          gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as fh):         # time in the gzip header)
        fh.write(json.dumps(data, separators=(",", ":")).encode("utf-8"))
    _default_cache.clear()
    return {"source": data["source"], "sheets": len(layout.sheets),
            "berths": sum(len(s.blocks) for s in layout.sheets if isinstance(s, GridSheet))}


def default_info() -> Optional[dict]:
    """{'source', 'made', 'sheets'} of the built-in layout, or None if it is missing."""
    data = _load_default_data()
    if data is None:
        return None
    return {"source": data.get("source", ""), "made": data.get("made", ""), "sheets": len(data.get("sheets", []))}


def _load_default_data() -> Optional[dict]:
    if "data" not in _default_cache:
        import gzip
        import json
        try:
            with gzip.open(DEFAULT_FILE, "rt", encoding="utf-8") as fh:
                _default_cache["data"] = json.load(fh)
        except (OSError, ValueError, EOFError):
            _default_cache["data"] = None
    return _default_cache["data"]                          # type: ignore[return-value]


def load_default() -> Layout:
    """The app's built-in layout (a fresh copy). Raises BerthingError if it is missing from the app."""
    data = _load_default_data()
    if not data:
        raise BerthingError("The built-in berthing chart layout is missing from the app. Choose a chart to take the "
                            "layout from.")
    return from_dict(data, f"the built-in layout (from {data.get('source', 'the default chart')})")


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        sys.exit("usage: python -m rstools.berthing.layout CHART.xlsx")
    print(save_default(sys.argv[1]))
