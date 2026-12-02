"""The track map's lines drawn smoothly (anti-aliased): a Tk canvas draws its lines with hard, stepped edges, so the
page's track is drawn here into a picture SUPERSAMPLE times the size of the canvas and shrunk to it, each screen
pixel then the average of the finer ones. The window shows the picture under its names and trains.

No window code here: the window passes the page's tracks, the zoom and the canvas size, and shows the PPM picture
this returns."""
from __future__ import annotations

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
        out.append(Stroke(tr.kind, tuple((float(x), float(y)) for x, y in tr.pts), box))
    out.sort(key=lambda s: s.kind != "platform")
    return out


def line_width(kind: str, k: float) -> float:
    """A line's width in screen pixels at `k` pixels a page point: a little bolder as the map is zoomed in."""
    if kind == "platform":
        return 1.0
    base = 2.0 if kind == "running" else 1.5
    return max(base, min(base * 2, base * k / 2))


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
        draw.line(pts, fill=colour, width=max(1, round(w)), joint="curve")
        if s.kind != "platform" and w >= 3:          # round ends, as the canvas drew them
            r = w / 2
            for x, y in (pts[0], pts[-1]):
                draw.ellipse((x - r, y - r, x + r, y + r), fill=colour)
    if fine > 1:
        img = img.reduce(fine)                      # each screen pixel the average of the fine ones
    return b"P6 %d %d 255\n" % img.size + img.tobytes()
