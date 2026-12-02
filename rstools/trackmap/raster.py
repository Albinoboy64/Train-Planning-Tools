"""The track map's lines drawn smoothly (anti-aliased): a Tk canvas draws its lines with hard, stepped edges, so the
page's track is drawn here into a picture SUPERSAMPLE times the size of the canvas and shrunk to it, each screen
pixel then the average of the finer ones. The window shows the picture under its names and trains.

No window code here: the window passes the page's tracks, the zoom and the canvas size, and shows the PPM picture
this returns."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

Point = Tuple[float, float]

SUPERSAMPLE = 3                     # finer pixels each way to a screen pixel (9 shades on an edge)
MAX_PIXELS = 40_000_000             # the fine picture never larger than this (a very large screen or margin)
SYMBOL = 10.0                       # a track shorter than this both ways (in page points) is a symbol: not drawn
PLATFORM_EDGE = "#C9A3C6"


@dataclass(frozen=True)
class Stroke:
    kind: str                       # running, siding, points or platform (pdfmap.Track.kind)
    pts: Tuple[Point, ...]
    box: Tuple[float, float, float, float]
    dashed: bool = False            # drawn dashed in the book (pdfmap.Track.dashed)


def strokes(tracks: Sequence) -> List[Stroke]:
    """The page's tracks worth drawing (pdfmap.Track: kind, pts): signal heads and other small symbols left out,
    platforms first so the lines are drawn over their edges."""
    out = []
    for tr in tracks:
        if len(tr.pts) < 2:
            continue
        xs, ys = [p[0] for p in tr.pts], [p[1] for p in tr.pts]
        box = (min(xs), min(ys), max(xs), max(ys))
        if tr.kind != "platform" and max(box[2] - box[0], box[3] - box[1]) < SYMBOL:
            continue
        out.append(Stroke(tr.kind, tuple((float(x), float(y)) for x, y in tr.pts), box,
                          bool(getattr(tr, "dashed", False))))
    out.sort(key=lambda s: s.kind != "platform")
    return out


def line_width(kind: str, k: float) -> float:
    """A line's width in screen pixels at `k` pixels a page point: a little bolder as the map is zoomed in."""
    if kind == "platform":
        return 1.0
    base = 2.0 if kind == "running" else 1.5
    return max(base, min(base * 2, base * k / 2))


DASH = (7, 4)                       # a dashed track's dashes and gaps, in screen pixels (for a line 2 pixels wide)


def dashes(pts: Sequence[Point], on: float, off: float) -> List[List[Point]]:
    """A line as its dashes: `on` long with `off` between, along its bends."""
    out: List[List[Point]] = []
    cur: List[Point] = []
    left, drawing = on, True
    for a, b in zip(pts, pts[1:]):
        seg = math.dist(a, b)
        pos = 0.0
        while seg - pos > 1e-9:
            step = min(left, seg - pos)
            u0, u1 = pos / seg, (pos + step) / seg
            p = (a[0] + (b[0] - a[0]) * u0, a[1] + (b[1] - a[1]) * u0)
            q = (a[0] + (b[0] - a[0]) * u1, a[1] + (b[1] - a[1]) * u1)
            if drawing:
                if not cur:
                    cur.append(p)
                cur.append(q)
            pos += step
            left -= step
            if left <= 1e-9:
                if drawing and len(cur) >= 2:
                    out.append(cur)
                cur, drawing = [], not drawing
                left = on if drawing else off
    if drawing and len(cur) >= 2:
        out.append(cur)
    return out


def _rgb(colour: str) -> Tuple[int, int, int]:
    c = colour.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def render(lines: Sequence[Stroke], k: float, ox: float, oy: float, width: int, height: int,
           colours: Dict[str, str], background: str = "#FFFFFF", fine: int = SUPERSAMPLE) -> bytes:
    """The lines as a `width` x `height` picture (binary PPM, which Tk reads directly), with the page point (ox, oy)
    at its top left and `k` screen pixels to a page point. Lines wholly outside the picture are skipped."""
    from PIL import Image, ImageDraw
    width, height = max(1, int(width)), max(1, int(height))
    while fine > 1 and width * height * fine * fine > MAX_PIXELS:
        fine -= 1
    img = Image.new("RGB", (width * fine, height * fine), _rgb(background))
    draw = ImageDraw.Draw(img)
    f = k * fine
    pad = 8 / max(k, 1e-6)                          # (a wide line's edge reaches into the picture)
    x0, y0, x1, y1 = ox - pad, oy - pad, ox + width / k + pad, oy + height / k + pad
    for s in lines:
        bx0, by0, bx1, by1 = s.box
        if bx1 < x0 or bx0 > x1 or by1 < y0 or by0 > y1:
            continue
        colour = _rgb(PLATFORM_EDGE if s.kind == "platform" else colours.get(s.kind, "#777777"))
        w = line_width(s.kind, k) * fine
        pts = [((x - ox) * f, (y - oy) * f) for x, y in s.pts]
        if s.dashed and s.kind != "platform":       # dashed as the book draws it
            for dash in dashes(pts, DASH[0] * fine * max(1.0, w / fine / 2), DASH[1] * fine * max(1.0, w / fine / 2)):
                draw.line(dash, fill=colour, width=max(1, round(w)), joint="curve")
            continue
        draw.line(pts, fill=colour, width=max(1, round(w)), joint="curve")
        if s.kind != "platform" and w >= 3:          # round ends, as the canvas drew them
            r = w / 2
            for x, y in (pts[0], pts[-1]):
                draw.ellipse((x - r, y - r, x + r, y + r), fill=colour)
    if fine > 1:
        img = img.reduce(fine)                      # each screen pixel the average of the fine ones
    return b"P6 %d %d 255\n" % img.size + img.tobytes()


# --------------------------------------------------------------------------- the trains' bars, drawn smoothly
BAR_FINE = 2                        # finer pixels each way for the trains' bars (drawn when the view is still)


@dataclass(frozen=True)
class Bar:
    """A train's or unit's bar as the window draws it, in screen pixels: its line, colour and width, round ends or
    square, and an edge drawn wider under it (a red edge: longer than its road), or a dot at its front."""
    pts: Tuple[Point, ...]
    colour: str
    width: float
    round_ends: bool = False
    edge: str = ""
    edge_width: float = 0.0
    dot: Tuple[float, float, float, str, str] = (0.0, 0.0, 0.0, "", "")     # (x, y, radius, fill, outline)


def render_bars(bars: Sequence[Bar], width: int, height: int, fine: int = BAR_FINE
                ) -> "Tuple[int, int, bytes] | None":
    """The bars as one picture with a see-through background, smoothed as the track is: (x, y of its top left on
    the canvas, PNG bytes, which Tk reads with their transparency), or None when there are none on the canvas."""
    from PIL import Image, ImageDraw
    xs = [p[0] for b in bars for p in b.pts] + [b.dot[0] for b in bars if b.dot[2]]
    ys = [p[1] for b in bars for p in b.pts] + [b.dot[1] for b in bars if b.dot[2]]
    if not xs:
        return None
    pad = max([b.width + b.edge_width for b in bars] + [b.dot[2] * 2 for b in bars]) + 4
    x0, y0 = int(max(0, min(xs) - pad)), int(max(0, min(ys) - pad))
    x1, y1 = int(min(width, max(xs) + pad)), int(min(height, max(ys) + pad))
    if x1 <= x0 or y1 <= y0 or (x1 - x0) * (y1 - y0) * fine * fine > MAX_PIXELS:
        return None
    img = Image.new("RGBA", ((x1 - x0) * fine, (y1 - y0) * fine), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    def line(pts: Sequence[Point], colour: str, w: float, rounded: bool) -> None:
        fill = _rgb(colour) + (255,)
        pts = [((x - x0) * fine, (y - y0) * fine) for x, y in pts]
        wf = max(1, round(w * fine))
        draw.line(pts, fill=fill, width=wf, joint="curve")
        if rounded and len(pts) >= 2:
            r = wf / 2
            for x, y in (pts[0], pts[-1]):
                draw.ellipse((x - r, y - r, x + r, y + r), fill=fill)
    for b in bars:
        if b.edge and len(b.pts) >= 2:
            line(b.pts, b.edge, b.edge_width, b.round_ends)
    for b in bars:
        if len(b.pts) >= 2:
            line(b.pts, b.colour, b.width, b.round_ends)
        x, y, r, fill, outline = b.dot
        if r > 0:
            cx, cy, rf = (x - x0) * fine, (y - y0) * fine, r * fine
            draw.ellipse((cx - rf, cy - rf, cx + rf, cy + rf), fill=_rgb(fill) + (255,),
                         outline=_rgb(outline) + (255,) if outline else None, width=2 * fine)
    if fine > 1:
        img = img.reduce(fine)
    return x0, y0, _png(img.size, img.tobytes())


def _png(size: Tuple[int, int], rgba: bytes) -> bytes:
    """An RGBA picture as PNG (written here: the app is built without Pillow's image formats)."""
    import struct
    import zlib
    w, h = size
    rows = b"".join(b"\x00" + rgba[y * w * 4:(y + 1) * w * 4] for y in range(h))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 1)) + chunk(b"IEND", b""))
