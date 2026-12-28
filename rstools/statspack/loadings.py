"""GTR's passenger loadings, for the capacity report: how many people were on each train as it left each station.

GTR publishes them on the Rail Data Marketplace as *GTR Passenger Loading Data*, one workbook for each railway period
(e.g. '2026-27 P08 GTR Passenger Loading.xlsx', about 120 MB), a sheet a week. Each row is one train leaving one
station on one date: its headcode ('Train ID'), the station's CRS code, the booked time, the formation that ran and
its capacity, and the load, measured by weighing the train. GTR caps a load at the train's full capacity (seats and
standing), so 100% means at least full. The licence is for internal use only: the app reads the planner's own copy
and never ships or keeps one.

The capacity report matches each of its trains to the counts by headcode, day of the week, station and booked time
(within TOLERANCE), so the counts from one timetable can be laid against a plan for the next: a train retimed by
more than that, or with a new headcode, has no counts. Stations are matched through CRS codes (CRS_FILE: CRS -> the
TIPLOCs of that station, from Network Rail's CORPUS, rebuilt with `python -m rstools.statspack.loadings
CORPUS.json`).

Where a train is in portions (joined or to divide), GTR counts each portion on a row of its own, with its own
formation and its own run of calling points, so the same train, station and time has two rows: they are added
together. Checked against a real plan (May 27 SNGX, 2026-27 P08): the added portions have the plan's number of units
at that station in 6,875 of 7,089 such places, the largest portion alone in 164.
"""
from __future__ import annotations

import datetime as _dt
import gzip
import json
import os
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, Iterator, List, Optional, Sequence, Set, Tuple, cast

from rstools.plainerror import because
from .fleet import formation_diagrammed

HERE = os.path.dirname(os.path.abspath(__file__))
CRS_FILE = os.path.join(HERE, "crs.json.gz")
ATTRIBUTION = ("Station codes (CRS to TIPLOC): Network Rail CORPUS. Contains information of Network Rail "
               "Infrastructure Limited, licensed under Network Rail's data feeds licence.")
SOURCE = "GTR Passenger Loading Data (Rail Data Marketplace)"
TOLERANCE = 120                 # seconds: a count's booked time may differ this much from the plan's and still match
DAY_SECONDS = 86400

# the columns read, by their heading in GTR's workbook
HEADCODE, DATE, CRS, NAME, TIME = ("Train ID", "Date", "Station CRS", "Station name",
                                   "Station Scheduled Arrival DateTime")
FORMATION, CARS, LOAD = "Booked train formation", "Number of Cars", "Total load"
SEATS, STANDING, FIRST = "Standard seating capacity", "Maximum standing capacity", "First class seating capacity"
NEEDED = (HEADCODE, DATE, CRS, TIME, FORMATION, LOAD)


class LoadingsError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Count:
    date: _dt.date              # the train's own date (a train after midnight keeps the day it started)
    load: int
    formation: str              # as GTR writes it: '377/4+377/4'
    capacity: int               # seats and standing room of that formation, as GTR gives it (0 if not given)


@dataclass
class Loadings:
    """Every count read, by (headcode, day of the week (Monday 0), CRS) -> [(time of day in seconds, count)]."""
    counts: Dict[Tuple[str, int, str], List[Tuple[int, Count]]] = field(default_factory=dict)
    names: Dict[str, str] = field(default_factory=dict)          # CRS -> station name, as GTR writes it
    files: List[str] = field(default_factory=list)
    first: Optional[_dt.date] = None
    last: Optional[_dt.date] = None
    rows: int = 0
    added: int = 0              # portions added to another of the same train (counted apart at one place and time)

    @property
    def span(self) -> str:
        if self.first is None or self.last is None:
            return ""
        return f"{self.first:%d/%m/%Y} to {self.last:%d/%m/%Y}"

    def at(self, headcode: str, day: int, crs: str) -> List[Tuple[int, Count]]:
        return self.counts.get((headcode.upper(), day, crs), [])


# --------------------------------------------------------------------------- #
# station codes
# --------------------------------------------------------------------------- #
_CRS: Dict[str, Dict[str, List[str]]] = {}


_CRS_FILE: List[str] = []           # the station codes' file in use, looked for once (a place is asked for millions
#                                     of times in a delay check, and looking for the data folder took most of it)


def crs_file() -> str:
    """The station codes in use: the list Help > Data updates made from a newer CORPUS (rstools.dataupdates), else
    the built-in one."""
    if not _CRS_FILE:
        from rstools import dataupdates
        kept = dataupdates.crs_path()
        _CRS_FILE[:] = [kept if os.path.isfile(kept) else CRS_FILE]
    return _CRS_FILE[0]


def forget_crs() -> None:
    """Read the station codes again next time (after Data updates made new ones)."""
    _CRS_FILE.clear()
    _CRS.clear()
    _TIP_CRS.clear()


def crs_table(path: Optional[str] = None) -> Dict[str, List[str]]:
    """CRS -> the TIPLOCs of that station (most stations have one; a few large ones several)."""
    path = path or crs_file()
    if path not in _CRS:
        from rstools import limits
        from rstools.fsutil import read_most
        most = limits.get("NETWORK_DATA_MAX_BYTES")
        with gzip.open(path, "rb") as fh:
            body = read_most(fh, most)                  # (never more than the limit, however far it unpacks)
        if len(body) > most:
            raise OSError(f"{os.path.basename(path)} is {limits.over('NETWORK_DATA_MAX_BYTES')}.")
        _CRS[path] = {k: list(v) for k, v in json.loads(body.decode("utf-8"))["crs"].items()}
    return _CRS[path]


_TIP_CRS: Dict[Tuple[str, bool], Dict[str, str]] = {}


def tiploc_crs(path: Optional[str] = None, first: bool = False) -> Dict[str, str]:
    """TIPLOC -> CRS, for the stations in crs_table (made once): the one table every reader looks a TIPLOC up in.
    A TIPLOC under two CRSs (none in the built-in table; a newer CORPUS could have one) takes the last, or with
    `first` the first, as the delay check always has."""
    path = path or crs_file()
    if (path, first) not in _TIP_CRS:
        table: Dict[str, str] = {}
        for crs, tips in crs_table(path).items():
            for tip in tips:
                if not first or tip not in table:
                    table[tip] = crs
        _TIP_CRS[(path, first)] = table
    return _TIP_CRS[(path, first)]


def from_corpus(path: str) -> Dict[str, List[str]]:
    """CRS -> TIPLOCs from Network Rail's CORPUS file (JSON, gzipped or not: {"TIPLOCDATA": [{"TIPLOC", "3ALPHA",
    ...}]}). Rows without both codes are left out."""
    from rstools import limits
    limits.check_size(path, "LIVE_REFERENCE_MAX_BYTES", "CORPUS file")
    with open(path, "rb") as raw:
        gz = raw.read(2) == b"\x1f\x8b"
    from rstools.fsutil import read_most
    most = limits.get("LIVE_REFERENCE_UNPACKED_MAX_BYTES")
    with (gzip.open(path, "rb") if gz else open(path, "rb")) as fh:
        body = read_most(fh, most)                      # (a small gzip may unpack to far more)
    if len(body) > most:
        raise OSError(f"{os.path.basename(path)} is, unpacked, "
                      f"{limits.over('LIVE_REFERENCE_UNPACKED_MAX_BYTES')}.")
    data = json.loads(body.decode("utf-8"))
    out: Dict[str, Set[str]] = defaultdict(set)
    stanox_crs: Dict[str, str] = {}
    rows = data.get("TIPLOCDATA", [])
    for row in rows:
        crs = str(row.get("3ALPHA") or "").strip().upper()
        tip = str(row.get("TIPLOC") or "").strip().upper()
        stanox = str(row.get("STANOX") or "").strip()
        if len(crs) == 3 and crs.isalpha() and tip and tip.isalnum():
            out[crs].add(tip)
            if stanox:
                stanox_crs.setdefault(stanox, crs)
    # the other TIPLOCs of the same station (one STANOX), which have no CRS of their own: Victoria's two sides
    # (VICTRIC, VICTRIE), London Bridge's (LNDNBDC, LNDNBDE), Clapham Junction's; signals and sidings have
    # STANOXes of their own, so they are not taken
    for row in rows:
        crs = str(row.get("3ALPHA") or "").strip()
        tip = str(row.get("TIPLOC") or "").strip().upper()
        stanox = str(row.get("STANOX") or "").strip()
        if not crs and tip and tip.isalnum() and stanox in stanox_crs:
            out[stanox_crs[stanox]].add(tip)
    return {crs: sorted(tips) for crs, tips in sorted(out.items())}


FAR = 2000                      # metres: a TIPLOC further from its CRS's station is another place (a depot)
Where = Dict[str, Tuple[float, float]]


def near_station(table: Dict[str, List[str]], places: Optional[Where] = None,
                 stations: Optional[Where] = None) -> Tuple[Dict[str, List[str]], List[str]]:
    """The table without the TIPLOCs more than FAR from their CRS's station: (the table, 'CRS TIPLOC' of each left
    out). A STANOX can cover a depot miles off (Inverness's, Southampton's station forecourt), whose counts are not
    the station's. The station is the CRS's TIPLOCs NaPTAN lists (`stations`); BPLAN places every timing point
    (`places`), but only to the nearest 100 m and sometimes some way off (Wandsworth Town by 900 m), so a TIPLOC is
    left out only when it is far both from where NaPTAN puts the station and from where BPLAN does. A CRS with no
    station listed, or a TIPLOC with no place, is kept as it is: nothing says it is far."""
    if places is None:
        from rstools.network import places as P
        places = {tip: (p.east, p.north) for tip, p in P.load().items()}
    if stations is None:
        from rstools.network import stations as S
        stations = {tip: (s[1], s[2]) for tip, s in S.load().items()}
    out: Dict[str, List[str]] = {}
    gone: List[str] = []
    for crs, tips in table.items():
        main = [t for t in tips if t in stations]
        mains = [stations[t] for t in main] + [places[t] for t in main if t in places]
        kept = []
        for tip in tips:
            at = places.get(tip) or stations.get(tip)
            if mains and at and min(((at[0] - m[0]) ** 2 + (at[1] - m[1]) ** 2) ** 0.5 for m in mains) > FAR:
                gone.append(f"{crs} {tip}")
            else:
                kept.append(tip)
        out[crs] = kept
    return out, gone


def write_crs(table: Dict[str, List[str]], path: str = CRS_FILE) -> None:
    from rstools.fsutil import atomic_path
    data = {"source": ATTRIBUTION, "crs": table}
    with (atomic_path(path) as tmp, open(tmp, "xb") as raw,     # the same bytes from the same table: no file
          gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as fh):  # name or time in the header
        fh.write(json.dumps(data, separators=(",", ":"), sort_keys=True).encode("utf-8"))


# --------------------------------------------------------------------------- #
# reading GTR's workbook
# --------------------------------------------------------------------------- #
def _units(formation: str) -> Counter:
    return Counter(u.strip().upper() for u in formation.replace(" ", "").split("+") if u.strip())


def _int(value) -> Optional[int]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return round(value)
    try:
        return round(float(str(value).strip()))
    except (TypeError, ValueError):
        return None


def _date(value) -> Optional[_dt.date]:
    """A Date cell: a date, or one held as text (dd/mm/yyyy or yyyy-mm-dd, with or without a time)."""
    if isinstance(value, _dt.datetime):
        return value.date()
    if isinstance(value, _dt.date):
        return value
    text = str(value or "").strip().split(" ")[0].split("T")[0]
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%b-%Y"):
        try:
            return _dt.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _merge(rows: List[Tuple[int, Count]], book: Loadings) -> Tuple[int, Count]:
    """One train's portions, each counted on a row of its own at the same station and time, added together (see the
    module notes). The portion with the most units comes first in the formation."""
    rows = sorted(rows, key=lambda r: (-sum(_units(r[1].formation).values()), r[1].formation, -r[1].load))
    book.added += len(rows) - 1
    first = rows[0]
    return first[0], Count(first[1].date, sum(r[1].load for r in rows),
                           "+".join(r[1].formation for r in rows), sum(r[1].capacity for r in rows))


@dataclass
class _Sheet:
    """One sheet's rows as read (see _read_sheet), before the sheets are put together."""
    rows: List[Tuple[tuple, Tuple[int, Count]]] = field(default_factory=list)      # ((code, date, CRS, secs), count)
    names: Dict[str, str] = field(default_factory=dict)                            # CRS -> station name
    no_caps: List[str] = field(default_factory=list)                               # capacity columns it lacks
    no_name: bool = False
    undated: int = 0


def _open(path: str):
    import openpyxl
    return openpyxl.load_workbook(path, read_only=True, data_only=True)


def _read_sheet(ws, most: int, cancel: Callable[[], None]) -> Optional[_Sheet]:
    """A sheet's counts; None when it has not the columns of a loading file. One row past `most` is enough to say
    the file has too many, so the read ends there."""
    from rstools.clock import cell_hhmm, plain_secs
    rows = ws.iter_rows(values_only=True)
    head = next(rows, None)
    if not head:
        return None
    ix = {str(h).strip(): i for i, h in enumerate(head) if h is not None}
    if any(k not in ix for k in NEEDED):
        return None
    out = _Sheet(no_caps=[k for k in (SEATS, STANDING, FIRST) if k not in ix], no_name=NAME not in ix)
    i_code, i_crs, i_date, i_load, i_time, i_form = (ix[k] for k in (HEADCODE, CRS, DATE, LOAD, TIME, FORMATION))
    i_caps = [ix[k] for k in (SEATS, STANDING, FIRST) if k in ix]
    i_name = ix.get(NAME)
    width = max(ix.values()) + 1
    same: Dict[object, object] = {}         # one copy of each word and date: far less to send back and to hold
    forms: Dict[str, str] = {}
    for n, r in enumerate(rows):
        if n % 20000 == 0:
            cancel()
        if len(r) < width:
            continue
        code = str(r[i_code] or "").strip().upper()
        crs = str(r[i_crs] or "").strip().upper()
        date = _date(r[i_date])
        load = _int(r[i_load])
        when = r[i_time]
        secs: Optional[int]
        if isinstance(when, _dt.datetime):       # GTR's own cells: a date and time
            secs = when.hour * 3600 + when.minute * 60
        else:
            hhmm = cell_hhmm(when)
            secs = plain_secs(hhmm) if hhmm else None
        if len(code) != 4 or len(crs) != 3 or load is None or load < 0 or secs is None:
            continue
        if date is None:
            out.undated += 1
            continue
        cap = sum(_int(r[i]) or 0 for i in i_caps)
        written = str(r[i_form] or "").strip()
        form = forms.get(written)
        if form is None:
            form = forms[written] = formation_diagrammed(written)                 # (377/1s as 377/4s)
        code, crs = str(same.setdefault(code, code)), str(same.setdefault(crs, crs))
        date = cast(_dt.date, same.setdefault(date, date))
        out.rows.append(((code, date, crs, secs), (secs, Count(date, load, form, cap))))
        if len(out.rows) > most:
            break
        if crs not in out.names and i_name is not None:
            station = str(r[i_name] or "").strip()
            if station:
                out.names[crs] = station
    return out


def _sheet_of(path: str, index: int, most: int) -> Optional[_Sheet]:
    """_read_sheet of a file's sheet `index`, in a helper process."""
    from rstools import quietgc
    wb = _open(path)
    try:
        with quietgc.held(keep=False):
            return _read_sheet(wb.worksheets[index], most, lambda: None)
    finally:
        wb.close()


SIDE_BY_SIDE = 20_000_000       # bytes: a workbook this large has its sheets read in helper processes, one each
SHEET_MB = 450                  # what a helper reading a week's sheet takes, at most


def _sheets(path: str, wb, most: int, cancel: Callable[[], None]) -> Iterator[Optional[_Sheet]]:
    """Each sheet's counts, in the workbook's order. A period's file has a sheet a week and takes over a minute read
    one after another, so a large one is read a sheet to a helper; where helpers cannot be used, or one fails, the
    sheets are read here (which says what is wrong with a file that cannot be read)."""
    import multiprocessing
    count = len(wb.worksheets)
    if count > 1 and os.path.getsize(path) >= SIDE_BY_SIDE and multiprocessing.parent_process() is None:
        from rstools import cores
        workers = cores.helpers(count, SHEET_MB)
        got = _side_by_side(path, count, workers, most, cancel) if workers > 1 else None
        if got is not None:
            yield from got
            return
    for ws in wb.worksheets:
        yield _read_sheet(ws, most, cancel)


def _side_by_side(path: str, count: int, workers: int, most: int,
                  cancel: Callable[[], None]) -> Optional[List[Optional[_Sheet]]]:
    from concurrent.futures import ProcessPoolExecutor, wait
    from multiprocessing import get_context

    from rstools.isolate import end_with_app
    from rstools.pools import stoppable
    try:
        with stoppable(ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn"),
                                           initializer=end_with_app)) as pool:
            parts = [pool.submit(_sheet_of, path, i, most) for i in range(count)]
            left = set(parts)
            while left:                                     # (Stop is looked for as they work, and ends them)
                left = wait(left, timeout=0.3).not_done
                cancel()
            return [p.result() for p in parts]
    except Exception:
        return None


def read_file(path: str, book: Optional[Loadings] = None, cancel: Callable[[], None] = lambda: None) -> Loadings:
    """Add one of GTR's workbooks to `book` (a new one if None)."""
    from rstools import formats, limits
    from rstools.fsutil import check_office_file
    book = book if book is not None else Loadings()
    name = os.path.basename(path)
    if not path.lower().endswith((".xlsx", ".xlsm")):
        raise LoadingsError(f"{name} is not an Excel workbook. Choose GTR's passenger loading file (.xlsx).")
    check_office_file(path)
    try:
        wb = _open(path)
    except Exception as exc:                 # not a workbook openpyxl can read: say so in the file's words
        raise LoadingsError(f"{name} could not be read as an Excel workbook ({because(exc)}). Open it in Excel, "
                            "save it and try again.") from None
    most = limits.get("LOADINGS_MAX_ROWS")
    raw: Dict[tuple, List[Tuple[int, Count]]] = defaultdict(list)
    found = False
    undated = 0
    before = book.rows
    try:
        for sheet in _sheets(path, wb, most, cancel):
            if sheet is None:
                continue
            # (the same rows on another sheet are the same counts, not more portions)
            elsewhere = {(k, c) for k, ones in raw.items() for _s, c in ones} if found else set()
            found = True
            formats.missing(path, "columns", sheet.no_caps, "the capacities are left out")
            formats.missing(path, "column", [NAME] if sheet.no_name else [], "the stations are named by code")
            undated += sheet.undated
            for key, one in sheet.rows:
                book.rows += 1
                if book.rows > most:
                    raise LoadingsError(f"{name} has more rows than any real loading file (the limit is {most:,} "
                                        f"rows), so it was not read. If it is genuine, raise "
                                        f"'{limits.label('LOADINGS_MAX_ROWS')}' in Settings > File limits.")
                if (key, one[1]) in elsewhere:
                    book.rows -= 1
                    continue
                raw[key].append(one)
                date = one[1].date
                book.first = date if book.first is None else min(book.first, date)
                book.last = date if book.last is None else max(book.last, date)
            for crs, station in sheet.names.items():
                book.names.setdefault(crs, station)
    finally:
        wb.close()
    if not found:
        raise LoadingsError(f"{name} is not GTR's passenger loading file: no sheet has the columns "
                            f"{', '.join(NEEDED)}. Choose the workbook from the Rail Data Marketplace.")
    if undated and book.rows == before:
        raise LoadingsError(f"{name} has no dates the app can read: its {DATE} column should hold dates, e.g. "
                            "14/12/2026.")
    for (code, date, crs, _secs), rows_at in raw.items():
        book.counts.setdefault((code, date.weekday(), crs), []).append(
            rows_at[0] if len(rows_at) == 1 else _merge(rows_at, book))
    book.files.append(path)
    return book


def read(paths: Sequence[str], progress: Callable[[float, str], None] = lambda f, m: None) -> Loadings:
    """Every file's counts together (a file named twice is read once); each file read once while it is unchanged
    (rstools.filecache)."""
    from rstools import filecache
    book = Loadings()
    paths = list(dict.fromkeys(os.path.abspath(p) for p in paths if p))
    for i, path in enumerate(paths):
        progress(i / max(len(paths), 1), f"Reading {os.path.basename(path)}...")
        if not os.path.isfile(path):
            from rstools.fsutil import no_file
            raise LoadingsError(no_file(path))
        one = filecache.remember(read_or_kept, path)
        _add(book, one)
    return book


# --------------------------------------------------------------------------- #
# what was read, kept on this PC
# --------------------------------------------------------------------------- #
KEPT_FOLDER = "loadings"        # in the data folder: never backed up, sent to other copies or shipped
KEPT_MOST = 6                   # files kept, the latest used
KEPT_LEAST = 5_000_000          # bytes: a smaller workbook is as quick to read again


def _kept_path(path: str) -> str:
    """Where what was read from this workbook is kept: a name from its place, size and time and the app's version
    (a newer one may read more), so a changed workbook is read afresh."""
    import hashlib

    from cwn_compare import __version__
    from rstools.branding import settings_dir
    st = os.stat(path)
    key = "|".join((os.path.normcase(os.path.abspath(path)), str(st.st_size), str(st.st_mtime_ns), __version__))
    return os.path.join(settings_dir(), KEPT_FOLDER, hashlib.sha256(key.encode()).hexdigest()[:32] + ".json.zst")


def read_or_kept(path: str) -> Loadings:
    """read_file, or what it read last time from the unchanged workbook (the owner's choice, 23 Dec 2026: a real
    one took over a minute to read, and was read on every run)."""
    try:
        big = os.path.getsize(path) >= KEPT_LEAST
        where = _kept_path(path) if big else ""
    except OSError:
        where = ""
    if where:
        got = _load_kept(where, path)
        if got is not None:
            return got
    from rstools import cancel, formats
    book = read_file(path, cancel=cancel.check)        # (Stop ends a long read)
    if where and not formats.noted(path):              # (a file with something to say is read, and says it, each time)
        with cancel.finishing():       # (a finished read is kept, stopped or not: it takes a while)
            _keep(where, book)
    return book


def _digest(body: bytes) -> bytes:
    import hashlib
    return hashlib.sha256(body).digest()


def _keep(where: str, book: Loadings) -> None:
    """Keep what was read; a folder that cannot be written only means the workbook is read again next time."""
    from rstools import zfile
    from rstools.fsutil import atomic_path
    dates: Dict[_dt.date, int] = {}
    forms: Dict[str, int] = {}
    counts = [[code, wd, crs, [v for secs, c in rows for v in (
        secs, dates.setdefault(c.date, len(dates)), c.load, forms.setdefault(c.formation, len(forms)), c.capacity)]]
        for (code, wd, crs), rows in book.counts.items()]
    data = {"dates": [d.isoformat() for d in dates], "formations": list(forms), "counts": counts, "names": book.names,
            "first": book.first and book.first.isoformat(), "last": book.last and book.last.isoformat(),
            "rows": book.rows, "added": book.added}
    body = json.dumps(data, separators=(",", ":")).encode("utf-8")
    folder = os.path.dirname(where)
    try:
        os.makedirs(folder, exist_ok=True)
        with atomic_path(where) as tmp, open(tmp, "xb") as raw, zfile.open_write(raw, 3) as fh:
            fh.write(_digest(body) + body)          # (so a copy damaged on the disk is seen, not used)
        files = sorted((e for e in os.scandir(folder) if e.name.endswith(".json.zst")),
                       key=lambda e: e.stat().st_mtime, reverse=True)
        for old in files[KEPT_MOST:]:
            os.remove(old.path)
    except OSError:
        return


def _load_kept(where: str, path: str) -> Optional[Loadings]:
    """What was kept of a workbook; None when there is nothing, or it cannot be used (it is read again)."""
    from rstools import limits, zfile
    from rstools.fsutil import read_most
    if not os.path.isfile(where):
        return None
    try:
        most = limits.get("NETWORK_DATA_MAX_BYTES")
        with zfile.open_read(where) as fh:
            body = read_most(fh, most)
        if len(body) > most or body[:32] != _digest(body[32:]):
            return None
        data = json.loads(body[32:].decode("utf-8"))
        if data["rows"] > limits.get("LOADINGS_MAX_ROWS"):
            return None                                 # (read again, which says the limit was passed)
        dates = [_dt.date.fromisoformat(d) for d in data["dates"]]
        forms = [str(f) for f in data["formations"]]
        book = Loadings(names=dict(data["names"]), files=[path], rows=int(data["rows"]), added=int(data["added"]),
                        first=_dt.date.fromisoformat(data["first"]) if data["first"] else None,
                        last=_dt.date.fromisoformat(data["last"]) if data["last"] else None)
        for code, wd, crs, flat in data["counts"]:
            each = iter(flat)
            book.counts[code, wd, crs] = [(secs, Count(dates[d], load, forms[f], cap))
                                          for secs, d, load, f, cap in zip(each, each, each, each, each, strict=True)]
        os.utime(where)                                 # (the latest used are the ones kept)
        return book
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError, EOFError):
        return None


def _add(book: Loadings, one: Loadings) -> None:
    seen = {(k, s, c.date) for k, rows in book.counts.items() for s, c in rows} if book.counts else set()
    for key, rows in one.counts.items():
        for secs, count in rows:
            if (key, secs, count.date) not in seen:          # two files covering the same days: counted once
                book.counts.setdefault(key, []).append((secs, count))
    for crs, name in one.names.items():
        book.names.setdefault(crs, name)
    book.files += one.files
    book.rows += one.rows
    book.added += one.added
    for d in (one.first, one.last):
        if d is not None:
            book.first = d if book.first is None else min(book.first, d)
            book.last = d if book.last is None else max(book.last, d)


# --------------------------------------------------------------------------- #
# a train's load
# --------------------------------------------------------------------------- #
@dataclass
class Load:
    days: int                   # dates counted
    average: float              # the average, over those dates, of the load at the train's busiest point
    busiest: int                # the highest of those loads
    station: str                # the station where the train is busiest most often (GTR's name for it)
    formations: Tuple[Tuple[str, int], ...]    # each formation counted (units in order) and its days, most first


def _near(a: int, b: int) -> bool:
    d = abs(a % DAY_SECONDS - b % DAY_SECONDS)
    return min(d, DAY_SECONDS - d) <= TOLERANCE


def train_load(book: Loadings, headcode: str, day: int, calls: Iterable[Tuple[str, int, Optional[int]]],
               tip_crs: Dict[str, str]) -> Optional[Load]:
    """The load of one train on one day of the week from `calls` (TIPLOC, departure, arrival) - the places the
    report counts it at: on each date, the highest count among them; None when there is no count at any."""
    per_date: Dict[_dt.date, Tuple[int, str, str]] = {}
    for tip, dep, arr in calls:
        crs = tip_crs.get(tip.upper())
        if not crs:
            continue
        for secs, c in book.at(headcode, day, crs):
            if not (_near(secs, dep) or (arr is not None and _near(secs, arr))):
                continue
            best = per_date.get(c.date)
            if best is None or c.load > best[0]:
                per_date[c.date] = (c.load, crs, c.formation)
    if not per_date:
        return None
    loads = [v[0] for v in per_date.values()]
    where = Counter(v[1] for v in per_date.values()).most_common(1)[0][0]
    forms = Counter(_sorted_units(v[2]) for v in per_date.values())
    return Load(len(per_date), sum(loads) / len(loads), max(loads), book.names.get(where, where),
                tuple(sorted(forms.items(), key=lambda f: (-f[1], f[0]))))


def _sorted_units(formation: str) -> str:
    """One way of writing a formation: its units in order, so '377/3+377/4' and '377/4+377/3' are the same."""
    return "+".join(sorted(_units(formation).elements()))


def same_formation(plan: str, counted: str) -> bool:
    """'377/4 + 377/4' (the plan) and '377/4+377/4' (GTR) are the same; the order of units does not matter."""
    return _units(plan) == _units(counted)


def formation_counted(plan: str, load: Load) -> str:
    """'As planned' when GTR counted the planned formation on every day; otherwise the formation counted most often,
    with how many of the days it was counted (e.g. '377/4 (3 of 4 days)'); of formations counted equally often, the
    planned one."""
    top = load.formations[0][1]
    form, n = next((f for f in load.formations if f[1] == top and same_formation(plan, f[0])), load.formations[0])
    if n == load.days and len(load.formations) == 1:
        return "As planned" if same_formation(plan, form) else form
    return f"{'As planned' if same_formation(plan, form) else form} ({n} of {load.days} days)"


def notes(book: Loadings, matched: int, unmatched: int) -> List[str]:
    """The Notes tab's lines about the loadings used."""
    from rstools.naming import plural
    files = "; ".join(os.path.basename(f) for f in book.files)
    out = [f"Loads: {SOURCE}, {files}, counts from {book.span}, by weighing the trains. GTR caps a count at the "
           "train's full capacity, so 100% means at least full.",
           f"Loads matched to {plural(matched, 'train')} by headcode, day of the week, station and booked time "
           f"(within {TOLERANCE // 60} minutes); {plural(unmatched, 'train')} had no count. The average load is the "
           "load at the train's busiest point, averaged over the days counted; the load % is of the planned "
           "formation's capacity (seats and standing)."]
    if book.added:
        out.append(f"Trains in portions: GTR counts each portion apart, so {plural(book.added, 'count')} of a "
                   "portion were added to the rest of the train at the same station and time.")
    return out


def main(argv: Optional[List[str]] = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("Usage: python -m rstools.statspack.loadings CORPUS.json[.gz]")
        return 2
    table, gone = near_station(from_corpus(argv[0]))
    for item in gone:
        print(f"Left out, more than {FAR} m from the station: {item}")
    write_crs(table)
    print(f"{len(table)} CRS codes written to {CRS_FILE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
