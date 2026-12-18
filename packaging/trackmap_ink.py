"""Find track a kept track map leaves out: each page of each real track diagram book is drawn from its PDF (PDFium)
and from the kept map at the same scale, and the PDF's track-coloured ink (blue running lines, green sidings, red
points, purple platforms: the colour families of rstools.trackmap.pdfmap.hue_kind) that no kept line covers is
counted, page by page, with a picture of each page that leaves much out (the missing ink in magenta over the
page, the kept lines faint).

    python packaging/trackmap_ink.py OUT [--data "C:\\...\\Files for Claude testing"] [--books ...] [--pages 40]

OUT must be outside the repository (the pictures are of Network Rail's drawings, which never go into it). The
books are read into a temporary data folder, as trackmap_check.py does. A development tool: it needs Pillow, which
the app itself does not load here."""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import shutil
import sys
import tempfile
import time
from typing import Any, Dict, Sequence

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # (loaded by path in the tests)
import checkstore  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SCALE = 2.0                          # pixels per PDF point
COVER = 2.5                          # points: ink this near a kept line is that line's
CELL = 8                             # pixels: missing ink is reported by cells of this size
CELL_INK = 6                         # ... a cell with at least this many missing pixels counts
# the colour families of hue_kind, as Pillow expressions (no greys: anti-aliased text is grey too; no purple: these
# books write names and draw frames in it as well as platform edges, so platforms are checked by the page tests)
FAMILIES = {
    "siding": "(g > r + 40) & (g > b + 30) & (g >= 120)",
    "points": "(r >= 150) & (r - g >= 90) & (r - b >= 80)",
    "running": "(b >= 120) & (b > r + 50) & (b > g + 30)",
}


def _ink(img) -> Dict[str, Any]:
    """The page's pixels of each colour family, as 1-bit masks."""
    from PIL import ImageMath
    r, g, b = (ch.convert("I") for ch in img.convert("RGB").split())
    out: Dict[str, Any] = {}
    for kind, expr in FAMILIES.items():
        def pick(a: Dict[str, Any], e: str = expr) -> Any:
            return eval(e, {}, {"r": a["r"], "g": a["g"], "b": a["b"]})     # noqa: S307 - FAMILIES, our own text
        m = ImageMath.lambda_eval(pick, r=r, g=g, b=b)
        out[kind] = m.convert("L").point(lambda v: 255 if v else 0).convert("1")
    return out


def _ours(page, size) -> Any:
    """The kept map's lines drawn as a mask COVER points wide either side, and its words (the page's text, in the
    same colours as its lines in places: points numbers in red) covered too."""
    from PIL import Image, ImageDraw
    mask = Image.new("L", size, 0)
    d = ImageDraw.Draw(mask)
    for lb in page.labels:
        half_w, half_h = 0.32 * lb.size * max(1, len(lb.text)) + 2, 0.7 * lb.size + 2
        d.rectangle(((lb.x - half_w) * SCALE, (lb.y - half_h) * SCALE, (lb.x + half_w) * SCALE,
                     (lb.y + half_h) * SCALE), fill=255)
    width = max(1, int(2 * COVER * SCALE))
    for t in page.tracks:
        pts = [(x * SCALE, y * SCALE) for x, y in t.pts]
        if len(pts) >= 2:
            d.line(pts, fill=255, width=width, joint="curve")
            for p in (pts[0], pts[-1]):
                rr = width / 2
                d.ellipse((p[0] - rr, p[1] - rr, p[0] + rr, p[1] + rr), fill=255)
    return mask.convert("1")


def page_report(pdf, page, out_dir: str, label: str, keep_picture: bool) -> Dict[str, object]:
    """One page: missing cells per colour family (and their places, in points), and its picture when asked."""
    from PIL import Image, ImageChops
    raw = pdf[page.index]
    try:
        img = raw.render(scale=SCALE).to_pil().convert("RGB")
    finally:
        raw.close()
    ours = _ours(page, img.size)
    report: Dict[str, object] = {}
    missing_all = Image.new("1", img.size, 0)
    from PIL import ImageFilter
    for kind, ink in _ink(img).items():
        missing = ImageChops.logical_and(ink, ImageChops.invert(ours.convert("L")).convert("1"))
        thick = missing.convert("L").filter(ImageFilter.MinFilter(5)).filter(ImageFilter.MaxFilter(9))
        missing = ImageChops.logical_and(missing, ImageChops.invert(thick).convert("1"))   # (bands over the lines:
        #                                                     axle counter and LCV areas, route highlights)
        cells = missing.convert("L").resize((max(1, img.size[0] // CELL), max(1, img.size[1] // CELL)),
                                            Image.Resampling.BOX)
        # a cell's mean is 255 * missing share; CELL_INK of CELL*CELL pixels
        values: Sequence[Any] = cells.get_flattened_data()             # (one band: each value a number)
        hot = [(i % cells.size[0], i // cells.size[0]) for i, v in enumerate(values)
               if v * CELL * CELL >= 255 * CELL_INK]
        if hot:
            report[kind] = {"cells": len(hot), "at": [(round(x * CELL / SCALE), round(y * CELL / SCALE))
                                                      for x, y in hot[:12]]}
        missing_all = ImageChops.logical_or(missing_all, missing)
    if keep_picture and report:
        faint = Image.blend(img, Image.new("RGB", img.size, (255, 255, 255)), 0.55)
        faint.paste((0, 160, 0), mask=ours.convert("L").point(lambda v: 60 if v else 0))
        faint.paste((255, 0, 255), mask=missing_all.convert("L"))
        faint.save(os.path.join(out_dir, f"{label}.png"))
    return report


def main(argv: Sequence[str]) -> int:
    from trackmap_check import CheckError, find_inputs, outside_repo
    ap = argparse.ArgumentParser(prog="trackmap_ink", description=__doc__.split("\n\n")[0])
    ap.add_argument("out")
    ap.add_argument("--data", default=r"C:\Users\olive\Desktop\Claude\Files for Claude testing")
    ap.add_argument("--books", nargs="+")
    ap.add_argument("--pages", type=int, default=40, help="pictures kept for this many pages that leave most out")
    args = ap.parse_args(list(argv))
    try:
        out = outside_repo(args.out)
    except CheckError as exc:
        print(exc, file=sys.stderr)
        return 2
    os.makedirs(out, exist_ok=True)
    books = args.books or find_inputs(args.data)["books"]
    work = tempfile.mkdtemp(prefix="trackmap-ink-")
    data = contextlib.ExitStack()           # the app's data folders (from source): a fresh one, put back after
    data.enter_context(checkstore.private_data(work))
    import pypdfium2 as pdfium

    from rstools.trackmap import pdfmap
    t0 = time.time()
    result: Dict[str, Dict[str, object]] = {}
    try:
        for book in books:
            name = pdfmap.import_map(book, progress=lambda _f: None)
            pdf = pdfium.PdfDocument(book)
            try:
                for page in pdfmap.load_map(name):
                    rep = page_report(pdf, page, out, "", False)
                    if rep:
                        result[f"{name} | {page.index} {page.title}"] = rep
            finally:
                pdf.close()
            print(f"{os.path.basename(book)}: read ({time.time() - t0:.0f} s)", flush=True)
        worst = sorted(result.items(), key=lambda kv: -sum(v["cells"] for v in kv[1].values()))  # type: ignore
        keep = {k for k, _v in worst[:args.pages]}
        for book in books:                      # pictures of the pages leaving most out
            name = pdfmap.import_map(book, progress=lambda _f: None)
            pdf = pdfium.PdfDocument(book)
            try:
                for page in pdfmap.load_map(name):
                    key = f"{name} | {page.index} {page.title}"
                    if key in keep:
                        safe = "".join(ch if ch.isalnum() else "_" for ch in key)[:80]
                        page_report(pdf, page, out, safe, True)
            finally:
                pdf.close()
    finally:
        data.close()
        shutil.rmtree(work, ignore_errors=True)
    totals: Dict[str, int] = {}
    for rep in result.values():
        for kind, v in rep.items():
            totals[kind] = totals.get(kind, 0) + v["cells"]          # type: ignore[index]
    with open(os.path.join(out, "ink.json"), "w", encoding="utf-8") as fh:
        json.dump({"totals": totals, "pages": result}, fh, indent=1)
    print("Missing ink (cells of", CELL, "px):", ", ".join(f"{k} {v:,}" for k, v in sorted(totals.items())))
    for k, v in worst[:15]:
        print(f"   {sum(x['cells'] for x in v.values()):5}  {k}  " +   # type: ignore[index]
              ", ".join(f"{kind} {x['cells']}" for kind, x in v.items()))   # type: ignore[index]
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
