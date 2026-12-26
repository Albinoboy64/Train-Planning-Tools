"""The Sectional Appendix's Table A, read for the network view's place details: for each location, its line of
route, ELR and mileage, the permissible speed on each running line, the signalling, the signal box or control centre,
route availability, electrification and remarks.

Network Rail's Table A pages are scanned pictures inside the PDF, so they are read with Windows' own text
recognition (rstools.winocr) after the fraction bars of stacked speeds are taken out; the index of locations is
real text and gives each location its exact name. What is read is kept in the user's settings folder only
(appendix.json.gz), with the book's platform lengths (rstools.network.platformlengths): the PDFs and anything made from
them are never shipped with the app. Figures read from a picture
can be wrong, so the window always offers the page itself beside them."""
from __future__ import annotations

import difflib
import gzip
import json
import os
import re
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from rstools import limits
from rstools.plainerror import because

FILE = "appendix.json.gz"
VERSION = 1
SCALE = 3.6                     # the scans are about 3,000 pixels across an 842 point page
CHUNK = 20                      # pages read in one call of a helper process (progress and Stop between calls)
PICTURE_TEXT = 25               # a page with a picture and fewer text objects than this is a scanned page
# Table A's columns, as fractions of the page width (one template in every route's book)
LOC_END, MILE_END, RUN_END = 0.255, 0.317, 0.697
_CODE = re.compile(r"\b([A-Z]{2}\d{3,4})-(\d{3})-([A-Z]+\d*[A-Z]*)\b")
_SPEED = re.compile(r"^\d{1,3}$")
_KIND = re.compile(r"^(TCB|AB|TB|OTW|RETB|NSTR|ETCS|ERTMS|PB|NTS|OT|Permissive)\b(\s*:\s*Axle\s?Counters?)?")
_RA = re.compile(r"\bRA\s?(\d{1,2}|\d{1,2}\s?-\s?\d{1,2})\b")
_POWER = re.compile(r"\b(DC|AC)\s*:\s*(.+)$")
_BOX = re.compile(r"\b(SB|ROC|SCC|IECC|PSB|RRC|[Pp]anel|W/S|[Ww]orkstation|Signal Box|SC)\b")
_MONTH = re.compile(r"\b(January|February|March|April|May|June|July|August|September|October|November|December)"
                    r"\s+(19|20)\d\d\b")
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_DATE = re.compile(r"\b\d{2}/\d{2}/\d{4}\b")
_LINE_NAME = re.compile(r"^(Up|Down|Fast|Slow|Main|Relief|Reversible|Bi-?di|Loop|Goods|Electric|Local|Through|"
                        r"Line|Branch|Bay|Platform|Siding|Single|[A-Z][a-z]+ (Up|Down|Line|Loop|Reversible))\b")


_ABBREVIATED = {"UM": "Up Main", "DM": "Down Main", "UF": "Up Fast", "DF": "Down Fast", "US": "Up Slow",
                "DS": "Down Slow", "UR": "Up Relief", "DR": "Down Relief", "UL": "Up Loop", "DL": "Down Loop",
                "UE": "Up Electric", "DE": "Down Electric", "UPL": "Up Platform Loop", "DPL": "Down Platform Loop"}


class AppendixError(OSError):
    """A Sectional Appendix could not be read (said in plain words)."""


# ---------------------------------------------------------------- reading one book (in a helper process)

def survey(path: str) -> Tuple[int, List[int], Dict[str, List[Tuple[str, str]]]]:
    """A first look at a Sectional Appendix: its page count, the scanned pages (0-based) and the index of
    locations, {name: [(line of route, sequence), ...]}, from its text pages."""
    import pypdfium2 as pdfium
    import pypdfium2.raw as raw
    limits.check_pdf(path)
    try:
        pdf = pdfium.PdfDocument(path)
    except pdfium.PdfiumError as e:
        raise AppendixError(f"'{os.path.basename(path)}' could not be opened as a PDF ({because(e)}).") from None
    try:
        limits.check_pages(len(pdf), path)
        pictures: List[int] = []
        index: Dict[str, List[Tuple[str, str]]] = {}
        for i in range(len(pdf)):
            page = pdf[i]
            try:
                images = texts = 0
                for obj in page.get_objects(max_depth=2):
                    if obj.type == raw.FPDF_PAGEOBJ_IMAGE:
                        images += 1
                    elif obj.type == raw.FPDF_PAGEOBJ_TEXT:
                        texts += 1
                if images and texts < PICTURE_TEXT:
                    pictures.append(i)
                    continue
                tp = page.get_textpage()
                try:
                    text = tp.get_text_range()
                finally:
                    tp.close()
            finally:
                page.close()
            if "-" in text:
                _index_lines(text, index)
        return len(pdf), pictures, index
    finally:
        pdf.close()


def _index_lines(text: str, index: Dict[str, List[Tuple[str, str]]]) -> None:
    for line in text.splitlines():
        found = list(_CODE.finditer(line))
        if not found:
            continue
        name = line[:found[0].start()].strip().rstrip(",")
        if not name or len(name) > 80 or name.lower().startswith(("location", "page")):
            continue
        codes = index.setdefault(_clean(name), [])
        for m in found:
            code = (m.group(1), m.group(2))
            if code not in codes:
                codes.append(code)


def read_pages(path: str, pages: Sequence[int]) -> List[Dict[str, Any]]:
    """The Table A pages among `pages` (0-based), each read with Windows' text recognition (see read_page). Pages
    that are not Table A are left out."""
    import pypdfium2 as pdfium

    from rstools import winocr
    pdf = pdfium.PdfDocument(path)
    out: List[Dict[str, Any]] = []
    try:
        with winocr.Recognizer() as ocr:
            for n in pages:
                page = pdf[n]
                try:
                    if max(page.get_width(), page.get_height()) * SCALE > ocr.max_size:
                        continue                # (too large to read: not drawn at all, however large it is)
                    bitmap = page.render(scale=SCALE, grayscale=True)
                    w, h, stride = bitmap.width, bitmap.height, bitmap.stride
                    data = bytes(bitmap.buffer)
                finally:
                    page.close()
                if stride != w:
                    data = b"".join(data[r * stride:r * stride + w] for r in range(h))
                if max(w, h) > ocr.max_size:
                    continue
                clean, rails = _cleaned(data, w, h)
                try:
                    lines = ocr.read(clean, w, h)
                except winocr.OcrUnavailable:
                    raise
                except (OSError, RuntimeError, ValueError):     # (one page Windows could not read: the rest are)
                    continue
                words = [(wd.text, (wd.x + wd.w / 2) / w, (wd.y + wd.h / 2) / h, wd.w / w)
                         for line in lines for wd in line.words]
                got = read_page(words, rails)
                if got is not None:
                    got["page"] = n
                    out.append(got)
    finally:
        pdf.close()
    return out


Rail = Tuple[float, float, float]               # a drawn line: x, top y, bottom y (fractions of the page)


def _cleaned(pixels: bytes, width: int, height: int) -> Tuple[bytes, List[Rail]]:
    """(the picture, the lines found): every long horizontal or vertical run of dark pixels made white (the bars of
    stacked speeds (40 over 60), the sides of boxed speeds, the lines and the table's rules, all of which stop the
    text recognition reading the figures beside them), and the long vertical strokes listed as the lines they draw,
    joined where neighbouring pixel columns draw the same stroke."""
    run = max(8, int(width * 0.009))
    dark = re.compile(rb"[\x00-\x9f]{%d,}" % run)
    out = bytearray(pixels)
    for r in range(height):
        start = r * width
        for m in dark.finditer(pixels, start, start + width):
            out[m.start():m.end()] = b"\xff" * (m.end() - m.start())
    tall = re.compile(rb"[\x00-\x9f]{%d,}" % max(8, int(height * 0.0145)))     # the sides of boxed speeds and
    long_run = int(height * 0.03)                                               # the lines themselves; figures
    strokes: List[List[int]] = []                                               # are shorter
    for c in range(width):
        column = pixels[c::width]
        for m in tall.finditer(column):
            out[c + m.start() * width:c + m.end() * width:width] = b"\xff" * (m.end() - m.start())
            if m.end() - m.start() >= long_run:
                strokes.append([c, c, m.start(), m.end()])
    strokes.sort(key=lambda s: (s[2], s[0]))
    joined: List[List[int]] = []
    for s in strokes:
        for j in joined:
            if s[0] - j[1] <= 3 and j[0] - s[1] <= 3 and s[2] < j[3] and j[2] < s[3]:
                j[1], j[2], j[3] = max(j[1], s[1]), min(j[2], s[2]), max(j[3], s[3])
                break
        else:
            joined.append(s)
    rails = [((a + b) / 2 / width, top / height, bottom / height) for a, b, top, bottom in joined]
    return bytes(out), rails


Word = Tuple[str, float, float, float]          # text, centre x, centre y (fractions of the page), width


def _rows(words: Iterable[Word], gap: float = 0.0045) -> List[Tuple[float, List[Word]]]:
    """Words grouped into visual rows (the same height on the page), top to bottom, each row left to right."""
    rows: List[Tuple[float, List[Word]]] = []
    for wd in sorted(words, key=lambda w: (w[2], w[1])):
        if rows and abs(wd[2] - rows[-1][0]) <= gap:
            rows[-1][1].append(wd)
        else:
            rows.append((wd[2], [wd]))
    return [(y, sorted(ws, key=lambda w: w[1])) for y, ws in rows]


def _text(ws: Sequence[Word]) -> str:
    return _clean(" ".join(w[0] for w in ws))


def _clean(text: str) -> str:
    """Text read from a PDF without control characters or spare spaces."""
    return " ".join(_CONTROL.sub(" ", text).split())


def _lor(text: str) -> str:
    """A line of route code as read (S0510, SO51O) put right: two letters then digits."""
    t = text.upper().replace(" ", "")
    if len(t) < 5:
        return ""
    head = t[:2].replace("0", "O").replace("5", "S").replace("1", "I")
    tail = t[2:].replace("O", "0").replace("I", "1").replace("L", "1").replace("S", "5")
    return head + tail if head.isalpha() and tail.isdecimal() else ""


def _elr(text: str) -> str:
    """An ELR as read put right (ECMI is ECM1), or "" for a word that is not one."""
    t = text.strip(",.;:").upper()
    if len(t) == 4 and t[:3].isalpha() and t[3] in "IL":
        t = t[:3] + "1"
    return t if re.fullmatch(r"[A-Z]{2,4}\d?", t) else ""


def _line_label(text: str) -> str:
    """A running line's label as read put right (USI is US1)."""
    return text[:-1] + "1" if re.fullmatch(r"[A-Z]{2,3}[Il]", text) else text


def read_page(words: Sequence[Word], rails: Sequence[Rail] = ()) -> Optional[Dict[str, Any]]:
    """One Table A page from its words (text, centre x, centre y, width as fractions of the page) and the lines
    drawn on it (`rails`: a line counts at a place only where it is drawn), or None for a page that is not Table A.
    The result: the line of route ("lor", "seq", "route", "elr", "updated") and its locations ("rows": name,
    mileage, whether it is a station, line speeds, signalling, remarks)."""
    rows = _rows(words)
    head = next((i for i, (_y, ws) in enumerate(rows) if ws and ws[0][0] == "LOR" and ws[0][1] < 0.2), None)
    if head is None or head + 1 >= len(rows):
        return None
    values = rows[head + 1][1]
    lor = next((_lor(w[0]) for w in values if w[1] < 0.15 and _lor(w[0])), "")
    if not lor:
        return None
    seq = next((w[0].replace("O", "0") for w in values if 0.14 <= w[1] < 0.175 and w[0][:1].isdecimal()), "")
    route = _text([w for w in values if 0.17 <= w[1] < 0.62 and not (w is values[0] and w[0] == seq)])
    if route[:3] == seq:
        route = route[3:].strip()
    elr = " ".join(_elr(w[0]) for w in values if 0.62 <= w[1] < RUN_END and _elr(w[0]))
    updated = next((m.group(0) for w in values if w[1] >= 0.8 for m in [_DATE.search(w[0])] if m), "")
    top = next((y for y, ws in rows[head + 2:] if any(w[0] == "Location" for w in ws)), rows[head + 1][0] + 0.03)
    top += 0.016
    bottom = next((y for y, ws in rows if y > top and _MONTH.search(_text(ws))), 0.9) - 0.03
    body = [w for w in words if top < w[2] < bottom]
    page: Dict[str, Any] = {"lor": lor, "seq": seq.zfill(3)[:3], "route": route, "elr": elr, "updated": updated,
                            "gsmr": any(w[0].upper().startswith("GSM") for w in words)}
    places = _places(body)
    lines = _lines([w for w in body if MILE_END < w[1] < RUN_END], top, bottom)
    legend, notes = _legend_and_notes([w for w in body if w[1] >= RUN_END], {k for k, _x, _y in lines})
    speeds = [s for s in _speed_marks([w for w in body if MILE_END < w[1] < RUN_END])
              if not any(abs(s[1] - lx) < 0.004 and abs(s[2] - ly) < 0.004 for _l, lx, ly in lines)]
    for i, place in enumerate(places):
        y = place["y"]
        lo = (places[i - 1]["y"] + y) / 2 if i else top
        hi = (places[i + 1]["y"] + y) / 2 if i + 1 < len(places) else bottom
        place["speeds"] = _speeds_at(y, lines, legend, speeds, rails)
        place["junction"] = sorted({s for s, x, sy in speeds if lo <= sy < hi and not _on_line(x, lines)
                                    and _speed_value(s) >= 10}, key=_speed_value)   # (5: a platform's number)
        signalling = _signalling_at(y, notes)
        place.update(signalling)
        place["remarks"] = list(dict.fromkeys(t for ny, t, kind in notes if kind == "remark" and lo <= ny < hi))[:4]
    page["rows"] = places
    return page


def _places(body: Sequence[Word]) -> List[Dict[str, Any]]:
    """The locations down the left of the page, each with its mileage (miles, as a decimal) when one is beside it."""
    names = [(y, ws) for y, ws in _rows(w for w in body if w[1] < LOC_END)]
    miles = [(y, ws) for y, ws in _rows(w for w in body if LOC_END <= w[1] < MILE_END)]
    out: List[Dict[str, Any]] = []
    for y, ws in names:
        name = _text(ws)
        if not re.search(r"[A-Za-z]{2}", name):
            continue
        near = min(miles, key=lambda m: abs(m[0] - y), default=None)
        mileage: Optional[float] = None
        if near is not None and abs(near[0] - y) <= 0.007:
            digits = [w[0].strip("()*") for w in near[1]]
            digits = [d for d in digits if d.isdecimal()]
            if len(digits) >= 2 and int(digits[1]) < 80:     # one figure alone is not a mileage that can be trusted
                mileage = int(digits[0]) + int(digits[1]) / 80
        letters = [ch for ch in name if ch.isalpha()]
        out.append({"name": name, "y": round(y, 4), "miles": mileage,
                    "station": bool(letters) and all(ch.isupper() for ch in letters) and len(letters) > 2})
    return out


def _lines(run: Sequence[Word], top: float, bottom: float) -> List[Tuple[str, float, float]]:
    """The running lines' labels (1, 2, UM...) at the top and the bottom of the diagram: (label, x, y)."""
    if not run:
        return []
    out: List[Tuple[str, float, float]] = []
    rows = _rows(run, gap=0.006)
    ends = [rows[0]] if rows[0][0] - top < 0.034 else []
    if len(rows) > 1:
        ends.append(rows[-1])
    for y, ws in ends:
        for w in ws:
            if not _label(w[0]):
                continue
            beside = [v for v in ws if v is not w and abs(v[1] - w[1]) < 0.022 and not _label(v[0])]
            if not beside:                       # not the "1" of "SO660 seq 1" written beside a line's end
                out.append((_line_label(w[0]), w[1], y))
    return out


def _label(text: str) -> bool:
    """A running line's label: a number up to 12, or up to 30 that is not a speed (a multiple of 5), or a few
    capitals (UM, DSL)."""
    if text.isdecimal():
        n = int(text)
        return 0 < n <= 12 or (n <= 30 and n % 5 != 0)
    return bool(re.fullmatch(r"[A-Z]{1,4}\d?", text))


def _legend_and_notes(right: Sequence[Word], labels: set) -> Tuple[Dict[str, str], List[Tuple[float, str, str]]]:
    """The right-hand column: the key to the running lines ({label: name}) and the signalling notes, each
    (y, text, kind) with kind kind/box/ra/power/remark."""
    legend: Dict[str, str] = {}
    notes: List[Tuple[float, str, str]] = []
    for y, ws in _rows(right):
        text = _text(ws)
        first = ws[0][0]
        if len(ws) > 1 and (first in labels or _label(first)) and _LINE_NAME.search(_text(ws[1:])):
            legend[_line_label(first)] = _text(ws[1:])
            continue
        key = re.fullmatch(r"([A-Z][A-Z&0-9]{0,5})\s*=\s*(.+)", text)        # "DS2 = Down Slow 2"
        if key and _LINE_NAME.search(key.group(2)):
            legend[_line_label(key.group(1))] = key.group(2)
            continue
        if text.upper().startswith("GSM"):
            continue
        rest = text
        kind = _KIND.match(rest)
        if kind:
            notes.append((y, kind.group(1) + (" with axle counters" if kind.group(2) else ""), "kind"))
            rest = rest[kind.end():].strip()
        ra = _RA.search(rest)
        if ra:
            notes.append((y, "RA" + ra.group(1).replace(" ", ""), "ra"))
            rest = (rest[:ra.start()] + rest[ra.end():]).strip()
        power = _POWER.search(rest)
        if power:
            notes.append((y, f"{power.group(1)}: {power.group(2).strip()}", "power"))
            rest = rest[:power.start()].strip()
        rest = re.sub(r"\bGSM-?R\b,?", "", rest).strip(" :,;")
        if rest:
            notes.append((y, rest, "box" if _BOX.search(rest) else "remark"))
    return legend, notes


def _speed_marks(run: Sequence[Word]) -> List[Tuple[str, float, float]]:
    """The speed figures in the diagram, (text, x, y), with a figure stacked over another (two speeds for
    different kinds of train) joined as "40/60"."""
    figures = sorted((w for w in run if _SPEED.match(w[0]) and 5 <= int(w[0]) <= 125 and int(w[0]) % 5 == 0),
                     key=lambda w: (w[2], w[1]))
    out: List[Tuple[str, float, float]] = []
    used = set()
    for i, a in enumerate(figures):
        if i in used:
            continue
        pair = next((j for j in range(i + 1, len(figures)) if j not in used and abs(figures[j][1] - a[1]) < 0.006
                     and 0.004 < figures[j][2] - a[2] < 0.016), None)
        if pair is not None:
            used.add(pair)
            out.append((f"{a[0]}/{figures[pair][0]}", a[1], (a[2] + figures[pair][2]) / 2))
        else:
            out.append((a[0], a[1], a[2]))
    return out


def _speed_value(text: str) -> int:
    return max(int(p) for p in text.split("/"))


def _near_line(x: float, lines: Sequence[Tuple[str, float, float]]) -> float:
    xs = sorted({round(lx, 3) for _l, lx, _y in lines})
    gaps = [b - a for a, b in zip(xs, xs[1:]) if b - a > 0.005]
    return min(0.0065, 0.3 * min(gaps)) if gaps else 0.0065      # a platform's number sits about 0.01 aside


def _on_line(x: float, lines: Sequence[Tuple[str, float, float]]) -> bool:
    tol = _near_line(x, lines)
    return any(abs(x - lx) <= tol for _l, lx, _y in lines)


def _direction(label: str, name: str) -> str:
    words = name.lower().split()
    if "up" in words or (not name and label[:1] == "U"):
        return "up"
    if "down" in words or (not name and label[:1] == "D"):
        return "down"
    return "either"


def _speeds_at(y: float, lines: Sequence[Tuple[str, float, float]], legend: Dict[str, str],
               speeds: Sequence[Tuple[str, float, float]], rails: Sequence[Rail] = ()) -> List[List[str]]:
    """[[line name, speed], ...] in force at height y. Mileage rises down the page, so a Down line's speed is the
    last figure above y on that line and an Up line's the first figure below it (each figure stands where its
    speed begins in the direction of travel)."""
    if not lines:
        return []
    tol = _near_line(0, lines)
    columns: Dict[float, List[Tuple[str, float]]] = {}
    for label, x, ly in lines:
        key = next((k for k in columns if abs(k - x) <= tol), x)
        columns.setdefault(key, []).append((label, ly))
    out: List[List[str]] = []
    for x, labelled in sorted(columns.items()):
        if rails and not any(abs(rx - x) <= tol and top - 0.04 <= y <= bottom + 0.04 for rx, top, bottom in rails):
            continue                             # the line does not reach this place (it starts lower down)
        label = min(labelled, key=lambda lv: abs(lv[1] - y))[0]
        name = legend.get(label, "")
        on = sorted(((sy, s) for s, sx, sy in speeds if abs(sx - x) <= tol), key=lambda v: v[0])
        if not on:
            continue
        above = [s for sy, s in on if sy <= y + 0.004]
        below = [s for sy, s in on if sy >= y - 0.004]
        way = _direction(label, name)
        if way == "up":
            speed = below[0] if below else above[-1]
        else:
            speed = above[-1] if above else below[0]
        out.append([name or _ABBREVIATED.get(label, f"Line {label}" if label.isdecimal() else label), speed])
    return out


def _signalling_at(y: float, notes: Sequence[Tuple[float, str, str]]) -> Dict[str, str]:
    """The signalling in force at height y: the last of each kind of note at or above it (a signal box's name may
    take two lines: both kept)."""
    out: Dict[str, str] = {}
    boxes: List[Tuple[float, str]] = []
    for ny, text, kind in notes:
        if ny > y + 0.005:
            break
        if kind == "box":
            if boxes and ny - boxes[-1][0] <= 0.02:
                boxes.append((ny, text))
            else:
                boxes = [(ny, text)]
        elif kind in ("kind", "ra", "power"):
            out[{"kind": "signalling", "ra": "ra", "power": "power"}[kind]] = text
    if boxes:
        out["box"] = ", ".join(t for _y, t in boxes)
    return out


# ---------------------------------------------------------------- a whole book, and the books kept

def read_book(path: str, progress: Optional[Callable[[int, int], None]] = None,
              stopped: Callable[[], bool] = lambda: False, workers: int = 1) -> Dict[str, Any]:
    """Every Table A page of one Sectional Appendix PDF, read in helper processes, with the index's exact names
    given to the locations read: {"file", "size", "mtime", "pages", "index", "tables", "lengths"}. progress(done, total)
    is told as pages are read; stopped() is asked between parts and ends the read with None tables when true."""
    from rstools.isolate import ReaderCrashed, helper

    from .platformlengths import LENGTHS, read_lengths
    name = os.path.basename(path)
    try:
        with helper(name, workers=workers) as call:
            count, pictures, index = call(survey, path)
            parts = [pictures[i:i + CHUNK] for i in range(0, len(pictures), CHUNK)]
            tables: List[Dict[str, Any]] = []
            done = [0]

            def told(i: int, result: object) -> None:
                done[0] += len(parts[i])
                if progress is not None:
                    progress(done[0], len(pictures))
                if stopped():
                    raise _Stopped()

            results = call.all(read_pages, [(path, part) for part in parts], done=told)
            lengths = call(read_lengths, path)
    except _Stopped:
        raise
    except ReaderCrashed as e:
        raise AppendixError(str(e)) from None
    for result in results:
        tables.extend(result if isinstance(result, list) else [])
    _exact_names(tables, index)
    stat = os.stat(path)
    return {"file": os.path.abspath(path), "size": stat.st_size, "mtime": int(stat.st_mtime), "pages": count,
            "index": {k: [list(c) for c in v] for k, v in index.items()}, "tables": tables, LENGTHS: lengths}


class _Stopped(Exception):
    pass


Stopped = _Stopped


def _exact_names(tables: List[Dict[str, Any]], index: Dict[str, List[Tuple[str, str]]]) -> None:
    """Each location read from a picture given the index's own spelling of it, where the index lists one for that
    line of route and sequence close enough to what was read."""
    by_page: Dict[Tuple[str, str], List[str]] = {}
    for name, codes in index.items():
        for code in codes:
            by_page.setdefault((code[0], code[1]), []).append(name)
    for table in tables:
        names = by_page.get((table["lor"], table["seq"]), [])
        if not names:
            continue
        keys = {_key(n): n for n in names}
        for row in table["rows"]:
            got = difflib.get_close_matches(_key(row["name"]), list(keys), n=1, cutoff=0.8)
            if got:
                row["name"] = keys[got[0]]


def _key(name: str) -> str:
    """A location name made comparable: capitals, '&' as AND, Junction as JN, no punctuation or spare spaces."""
    t = name.upper().replace("&", " AND ").replace("'", "")
    t = re.sub(r"\bJUNCTION\b", "JN", t)
    t = re.sub(r"\bJCN\b|\bJCT\b", "JN", t)
    t = re.sub(r"[^A-Z0-9 ]+", " ", t)
    return " ".join(t.split())


def add_books(paths: Sequence[str], progress: Optional[Callable[[float, str], None]] = None,
              stop: Callable[[], bool] = lambda: False, where: Optional[str] = None) -> Tuple[List[str], List[str]]:
    """Read each Sectional Appendix PDF and keep what was read (a book read before is replaced): the names of the
    books added, and a message for each that could not be read. Stopped between parts, the books finished are kept.
    Raises AppendixError, adding nothing, when the books read before cannot be opened."""
    books = load(where, strict=True)                    # (refused when the books read before cannot be opened)
    done: List[str] = []
    errors: List[str] = []
    from rstools import cores                           # (Windows' text recognition uses several threads a page
    workers = cores.helpers(most=min(6, cores.cores()))  # itself: one helper a core, six at most)
    for k, pdf in enumerate(paths):
        if stop():
            break
        name = os.path.basename(pdf)

        def told(n: int, total: int, k: int = k, name: str = name) -> None:
            if progress is not None:
                progress((k + n / max(1, total)) / len(paths), f"Reading {name}: {n} of {total} pages")
        try:
            book = read_book(pdf, told, stop, workers=workers)
        except Stopped:
            break
        except (OSError, ValueError, RuntimeError) as e:   # (RuntimeError: PDFium's own, for a damaged PDF)
            errors.append(f"{name}: {e}")
            continue
        if not book["tables"]:
            errors.append(f"{name}: no Table A pages could be read in it. Check it is a Network Rail Sectional "
                          "Appendix.")
            continue
        books = merged(books, book)
        save(books, where)
        done.append(name)
    return done, errors


def forget(where: Optional[str] = None) -> None:
    """Remove everything read from Sectional Appendix PDFs."""
    try:
        os.remove(where or path())
    except FileNotFoundError:
        pass


def render_page(pdf: str, page: int, width: int = 2400, colour: bool = False) -> Tuple[bytes, int, int]:
    """One page of a PDF as a picture about `width` pixels across (packed rows: one byte a pixel, greyscale, or
    `colour`: three, red green blue), for showing a Table A page beside what was read from it or a track diagram
    page as Network Rail drew it. Run it in a helper process (rstools.isolate)."""
    import pypdfium2 as pdfium
    limits.check_pdf(pdf)
    doc = pdfium.PdfDocument(pdf)
    try:
        if not 0 <= page < len(doc):
            raise AppendixError(f"'{os.path.basename(pdf)}' has no page {page + 1}: it may have changed since it was "
                                "read. Add it again.")
        p = doc[page]
        try:
            scale = width / max(p.get_width(), p.get_height())
            bitmap = p.render(scale=scale, rev_byteorder=True) if colour else p.render(scale=scale, grayscale=True)
            w, h, stride = bitmap.width, bitmap.height, bitmap.stride
            data = bytes(bitmap.buffer)
        finally:
            p.close()
    finally:
        doc.close()
    row = w * (3 if colour else 1)
    if stride != row:
        data = b"".join(data[r * stride:r * stride + row] for r in range(h))
    return data, w, h


def _keys(name: str, ends: bool = True, brackets: bool = True) -> List[str]:
    """The ways a location's name is looked up, the exact one first: as it is, (`brackets`) without words in
    brackets ("Bentley (Hants)", "BENTLEY (HAMPSHIRE)"), and (`ends`) without a closing "station" or "junction"."""
    out: List[str] = []
    for text in (name, re.sub(r"\([^)]*\)", " ", name)) if brackets else (name,):
        key = _key(text)
        for k in (key, re.sub(r" (STATION|JN)$", "", key) if ends else key):
            if k and k not in out:
                out.append(k)
    return out


def looks_like_appendix(pdf: str) -> bool:
    """Whether a PDF's name says it is a Sectional Appendix (as Network Rail names them), so a drop on the track
    map reads it as one rather than as a track diagram."""
    name = os.path.basename(pdf).lower().replace("_", " ").replace("-", " ")
    return "sectional appendix" in " ".join(name.split())


def path() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), FILE)


def load(where: Optional[str] = None, strict: bool = False) -> List[Dict[str, Any]]:
    """The books read so far ([] when none, or when the file is damaged or from another version; `strict`: an
    AppendixError when the file is there but cannot be read, so it is not saved over)."""
    where = where or path()
    most = limits.get("APPENDIX_MAX_BYTES")
    try:
        limits.check_size(where, "APPENDIX_MAX_BYTES", "file of Sectional Appendix places")
        from rstools.fsutil import loads_json, read_most
        with gzip.open(where, "rb") as fh:
            raw = read_most(fh, most)                   # never more than the limit, however far it unpacks
        if len(raw) > most:
            raise ValueError("too large")
        data = loads_json(raw.decode("utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError, EOFError):
        if strict:
            raise AppendixError("The Sectional Appendix books read before could not be opened (the file is damaged "
                                "or too large), so nothing was added and they were kept as they are. Use Forget "
                                "the Sectional Appendix..., then add the books again.") from None
        return []
    if not isinstance(data, dict) or data.get("version") != VERSION or not isinstance(data.get("books"), list):
        return []
    return [b for b in data["books"] if isinstance(b, dict) and isinstance(b.get("tables"), list)]


def save(books: Sequence[Dict[str, Any]], where: Optional[str] = None) -> str:
    """Keep the books read (one per file; a book read again replaces its old copy). Written whole to a temporary
    file first, so a failed save leaves the last copy as it was."""
    from rstools.fsutil import atomic_path
    where = where or path()
    raw = json.dumps({"version": VERSION, "books": list(books)}, separators=(",", ":")).encode("utf-8")
    with atomic_path(where) as tmp:
        with gzip.GzipFile(tmp, "wb", mtime=0) as fh:
            fh.write(raw)
    return where


def merged(books: Sequence[Dict[str, Any]], new: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The books with `new` in place of any earlier read of the same file."""
    key = os.path.normcase(new["file"])
    return [b for b in books if os.path.normcase(str(b.get("file", ""))) != key] + [new]


# ---------------------------------------------------------------- finding a place in what was read

class Appendix:
    """The locations of every book kept, found by name or by ELR and mileage."""

    def __init__(self, books: Sequence[Dict[str, Any]]):
        self.books = list(books)
        self.rows: List[Tuple[int, Dict[str, Any], Dict[str, Any]]] = []      # (book, table, row)
        self._names: Dict[str, List[int]] = {}
        for b, book in enumerate(self.books):
            for table in book.get("tables", []):
                for row in table.get("rows", []):
                    for key in _keys(str(row.get("name", "")), ends=False):
                        self._names.setdefault(key, []).append(len(self.rows))
                    self.rows.append((b, table, row))

    def __bool__(self) -> bool:
        return bool(self.rows)

    def file_of(self, found: Tuple[int, Dict[str, Any], Dict[str, Any]]) -> str:
        """The PDF a found location was read from."""
        return str(self.books[found[0]].get("file", ""))

    def find(self, names: Sequence[str], mileages: Sequence[Tuple[str, float]] = ()) -> Optional[
            Tuple[int, Dict[str, Any], Dict[str, Any]]]:
        """The Table A location for a place known by any of `names`, the one on a route and near a mileage in
        `mileages` ([(ELR, miles)]) first; failing a name, the location nearest one of those mileages (within a
        quarter of a mile) on that ELR."""
        def near(i: int) -> float:
            _b, table, row = self.rows[i]
            m = row.get("miles")
            best = 9e9
            for elr, miles in mileages:
                if m is not None and elr in str(table.get("elr", "")).split():
                    best = min(best, abs(float(m) - miles))
            return best

        for name in names:
            found = []
            strict = _keys(name, brackets=False)
            for key in _keys(name):
                found = list(self._names.get(key, []))
                if key not in strict:        # a looser name ("Bramley" for "Bramley (West Yorks)") on a route here
                    found = [i for i in found if near(i) < 9e9]
                if found:
                    break
            if found:
                found.sort(key=lambda i: (near(i) > 1.0, str(self.rows[i][2].get("name", "")).startswith("("),
                                          not self.rows[i][2].get("station"), near(i)))    # "(PURLEY)": shown
                #                                                     on another line of route's page
                return self.rows[found[0]]
        firsts = {k.split()[0] for name in names for k in _keys(name) if k}
        close = [i for i in range(len(self.rows)) if near(i) <= 0.25
                 and (_key(str(self.rows[i][2].get("name", ""))).split() or [""])[0] in firsts]
        return self.rows[min(close, key=near)] if close else None    # by mileage: only a place of the same name


def capped(speed: str, cap: int) -> str:
    """A line speed as read, in mph, with the rolling stock's own limit added where the line allows more:
    '110 mph (GTR trains 100 mph)'. Two figures (60/75) are the speeds for different kinds of train."""
    try:
        top = _speed_value(speed)
    except ValueError:
        return speed
    return f"{speed} mph (GTR trains {cap} mph)" if top > cap else f"{speed} mph"


def details(found: Tuple[int, Dict[str, Any], Dict[str, Any]], book: str, cap: int,
            miles_chains: Callable[[float], str]) -> List[Tuple[str, str]]:
    """The Table A rows of a place's Details window."""
    _b, table, row = found
    rows: List[Tuple[str, str]] = []
    where = f"{table.get('lor', '')} {table.get('route', '')}".strip()
    if row.get("miles") is not None:
        where += f", {table.get('elr', '')} {miles_chains(float(row['miles']))}".rstrip()
    rows.append(("Table A", f"{row.get('name', '')}: {where}"))
    for name, speed in row.get("speeds", []):
        rows.append(("Line speed", f"{name}: {capped(str(speed), cap)}"))
    if row.get("junction"):
        rows.append(("Junction speeds", ", ".join(str(s) for s in row["junction"]) + " mph nearby"))
    for key, heading in (("signalling", "Signalling"), ("box", "Signal box"), ("power", "Electrification"),
                         ("ra", "Route availability")):
        if row.get(key):
            rows.append((heading, _plain_power(str(row[key])) if key == "power" else str(row[key])))
    if table.get("gsmr"):
        rows.append(("Radio", "GSM-R"))
    for remark in row.get("remarks", []):
        rows.append(("Remarks", str(remark)))
    from rstools.naming import plain_file_name
    updated = f" (Table A updated {table['updated']})" if table.get("updated") else ""
    rows.append(("Read from", f"{plain_file_name(book)}, page {int(table.get('page', 0)) + 1}{updated}. It was read "
                              "from a scanned page, so check the figures against the page"))
    return rows


def _plain_power(text: str) -> str:
    kind, _, room = text.partition(":")
    words = {"DC": "DC third rail", "AC": "25 kV AC overhead"}.get(kind.strip(), kind.strip())
    return f"{words} (electrical control: {room.strip()})" if room.strip() else words
