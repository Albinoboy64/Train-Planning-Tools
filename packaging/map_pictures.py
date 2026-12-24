"""Fixed pictures of the track map's network view, as a baseline for changes to how the map draws: the same places
at the same zooms, in light and dark, with the railway's details on and off, and (given an Attune XML) a few with a
GTR timetable's trains on it at 08:00.

    python packaging/map_pictures.py OUT [--label baseline] [--xml PLAN.xml]
    python packaging/map_pictures.py compare A_FOLDER B_FOLDER [--threshold 0.0001]

OUT must be outside the repository (an XML's trains are real data). Each theme runs in a process of its own, with
its own empty settings folder, on a private desktop (packaging/run_tests.run_hidden), so nothing shows on the screen
and the owner's data is never read. The map is 1600 x 1000 pixels at a device pixel ratio of 1, drawn by Direct3D 11
on WARP with Qt Quick's basic render loop (as the tests are), each view set by fixed network coordinates and zoom
(never by the window's size), with no animation, no Live and no clock, and Qt's and Python's hash seeds fixed: two
runs of the same code give the same pixels. Each picture is taken once everything asked for has come back from the
helper threads (the background map, the railway's details, the trains' booked tracks), the view set again and a
frame shown.

`compare` lists the pictures that differ between two sets (matched by name, less each set's label) with the share of
pixels changed, and those found in only one set. Its exit code is 1 when any is missing or differs by more than the
threshold (a share of the pixels: 0.0001 is 160 pixels of a picture)."""
from __future__ import annotations

import json
import os
import sys
import time
from functools import partial
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
THEMES = ("light", "dark")
WIDTH, HEIGHT = 1600, 1000                 # the map's size in pixels (device pixel ratio 1)
DAY = "Wednesday"                          # the XML's day (or the next one it has unit diagrams for) ...
AT = 8 * 3600.0                            # ... and the time its trains are drawn at
THRESHOLD = 0.0001                         # compare: a share of the pixels changed above this differs
MANIFEST = "map-pictures.json"


class View(NamedTuple):
    """A place on the network: its centre in network units (100 m; rstools.network.model's places) and the zoom in
    pixels per 100 m; scale 0 fits the whole network in the window."""
    name: str
    title: str
    x: float
    y: float
    scale: float


VIEWS = (
    View("gb", "the whole of Great Britain", 0.0, 0.0, 0.0),
    View("south-east", "London and the South East", 5300.0, 8150.0, 0.75),
    View("brighton-line", "the Brighton main line, Victoria to Brighton", 5300.0, 8260.0, 1.2),
    View("victoria", "London Victoria and its approach from Clapham Junction", 5281.0, 7905.0, 22.0),
    View("three-bridges", "Three Bridges and Gatwick Airport", 5288.0, 8288.0, 14.0),
    View("blackfriars", "the Thameslink core round Blackfriars", 5317.0, 7870.0, 30.0),
    View("london", "London at the zoom where every station is named", 5310.0, 7880.0, 2.0),
    View("moorgate", "Moorgate, platforms 9 and 10", 5327.8, 7861.6, 200.0),
)
VIEW = {v.name: v for v in VIEWS}


class Picture(NamedTuple):
    view: str
    theme: str
    details: bool                          # the railway's details: every track, points, signals, the background map
    timetable: bool                        # the XML's trains drawn
    layer: str = ""                        # a Show tick that colours the lines (style.OVERLAYS, 'tph' or 'seats')

    @property
    def name(self) -> str:
        return f"{self.view}-{self.theme}-{'details' if self.details else 'plain'}" + ("-gtr" if self.timetable
                                                                                         else "") + (
            f"-{self.layer}" if self.layer else "")


BOTH_WAYS = ("gb", "brighton-line", "victoria", "blackfriars")   # details on and off; the rest details on only
WITH_TRAINS = ("brighton-line", "victoria", "london")             # also with the timetable (details on)
LAYERS = ("speedps", "gradients", "electric", "signalling", "spacing", "curves")    # the lines coloured, each once
PLAN_LAYERS = ("tph", "seats")                                    # ... and from the timetable
LAYER_VIEW = "south-east"


def pictures(timetable: bool = True) -> List[Picture]:
    """Every picture, in the order taken (fixed: a baseline compares by name): the railway alone, then each way of
    colouring its lines, and more with the timetable's trains when there is one."""
    out = []
    for view in VIEWS:
        for theme_name in THEMES:
            for details in ((True, False) if view.name in BOTH_WAYS else (True,)):
                out.append(Picture(view.name, theme_name, details, False))
    out += [Picture(LAYER_VIEW, t, True, False, layer) for t in THEMES for layer in LAYERS]
    if timetable:
        out += [Picture(v, t, True, True) for v in WITH_TRAINS for t in THEMES]
        out += [Picture(LAYER_VIEW, t, True, True, layer) for t in THEMES for layer in PLAN_LAYERS]
    return out


def outside_repo(path: str, root: str = ROOT) -> str:
    """The folder, made absolute: refused when it is inside the repository (pictures of real plans never go there)."""
    sys.path.insert(0, os.path.join(ROOT, "packaging"))
    import checkstore
    return checkstore.outside_repo(path, root, why="keep the pictures elsewhere")


# ------------------------------------------------------------------------------------------------ taking them
def shoot(out: str, label: str, theme_name: str, xml: str) -> int:
    """In this process: the network view in the theme, and each of its pictures saved; the exit code."""
    sys.path.insert(0, ROOT)
    from PySide6.QtCore import QEvent, QObject, Qt

    from rstools.trackmap import style
    from tpt_qt import app as qt_app
    from tpt_qt import workers
    from tpt_qt.trackmap.network import NetworkView
    app = qt_app.make_app(theme_name=theme_name)
    view = NetworkView()
    view.map.animations = False                      # (a fly or zoom is at once)
    view.map.setAcceptHoverEvents(False)             # (no hover card, wherever the pointer is)
    view.setWindowTitle("Map pictures")
    view.resize(WIDTH, HEIGHT)
    view.show()
    held = [True]

    class Hold(QObject):
        """No frame drawn while the view is being made ready, only when a picture is taken: the text's pixels depend
        on the glyphs already in Qt's glyph atlas (the first picture of a run came out a shade different from the
        same view taken later), so a frame drawn part way, at a time set by the helper threads, could change them."""

        def eventFilter(self, obj: QObject, event: QEvent) -> bool:
            return held[0] and event.type() == QEvent.Type.UpdateRequest

    hold = Hold()
    view.quick.installEventFilter(hold)
    frames = [0]
    view.quick.frameSwapped.connect(lambda: frames.__setitem__(0, frames[0] + 1), Qt.ConnectionType.QueuedConnection)

    def run_until(done: Callable[[], bool], timeout: float = 180.0) -> bool:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            app.processEvents()
            if done():
                return True
            time.sleep(0.01)
        return False

    def frame_since(wanted: int) -> bool:
        return frames[0] >= wanted

    def idle() -> bool:
        return (not view.busy() and not workers.busy() and not view._bg_making and view.map.lines.settled()
                and not view.map.animating())

    if not run_until(lambda: view.map.width() >= WIDTH and view.map.height() >= HEIGHT, 30.0):
        print(f"the map is {view.map.width():.0f} x {view.map.height():.0f} pixels, not {WIDTH} x {HEIGHT}")
        return 3
    colours = style.DARK if theme_name == "dark" else style.LIGHT
    view.set_routes([], colours, {})                 # (the railway alone)
    view.set_time(AT)
    trains: list = []
    if xml:
        from rstools.network.model import merged
        from rstools.trackmap.route import still_running, trains_on
        from rstools.trackmap.session import day_of
        day = day_of(xml, DAY, chosen=False)
        trains = merged(trains_on(xml, day), still_running(xml, day))
    run_until(idle)
    failed = 0
    said: Dict[str, Any] = {}
    for pic in pictures(bool(xml)):
        if pic.theme != theme_name:
            continue
        routes = trains if pic.timetable else []
        if len(routes) != len(view.net.routes):
            view.set_routes(routes, colours, {})
            run_until(lambda: not view._making())
            view.set_time(AT)
        layers = (pic.layer if pic.layer in LAYERS else "", pic.layer == "tph", pic.layer == "seats")
        if (view.detail, view.signs, view.background_on) != (pic.details,) * 3 or layers != (
                view.speed_overlay, view.tph, view.seats):
            view.detail = view.signs = pic.details
            view.speed_overlay, view.tph, view.seats = layers
            view.set_background(pic.details)
            view._static()
            view._draw()
        place = VIEW[pic.view]

        def go(place: View = place) -> None:
            if place.scale <= 0:
                view.fit()
            else:
                s = min(max(place.scale, view.map.MIN_SCALE), view.map.MAX_SCALE)
                view.map.set_view(s, WIDTH / 2 - place.x * s, HEIGHT / 2 - place.y * s)
                view.map.settle()
        go()
        ok = run_until(idle)                         # (what the view asked for made: the background map, details)
        go()                                         # (then set again, so all of it is placed with all of it there)
        ok = run_until(idle) and ok
        view.set_time(AT)
        image = None
        held[0] = False
        for _try in range(5):                        # (a frame shown, and the same picture twice running)
            wanted = frames[0] + 1
            view.quick.update()
            run_until(partial(frame_since, wanted), 10.0)
            first = view.quick.grabWindow()
            run_until(lambda: False, 0.2)
            second = view.quick.grabWindow()
            if first == second:
                image = first
                break
        held[0] = True
        path = os.path.join(out, f"{label}-{pic.name}.png")
        if image is None or image.isNull():
            print(f"  {pic.name}: no steady picture")
            failed += 1
            continue
        if (image.width(), image.height()) != (WIDTH, HEIGHT):
            print(f"  {pic.name}: {image.width()} x {image.height()} pixels, not {WIDTH} x {HEIGHT} (device pixel "
                  f"ratio {view.quick.devicePixelRatio()})")
            failed += 1
            continue
        image.save(path)
        said[pic.name] = {"ok": ok, "trains": len(view.spots), "scale": round(view.map.scale_, 4)}
        print(f"  {pic.name}" + ("" if ok else " (still busy when taken)"))
    with open(os.path.join(out, f"{MANIFEST}.{theme_name}"), "w", encoding="utf-8") as fh:
        json.dump({"pictures": said, "trains": len(trains)}, fh)
    view.closing()
    view.hide()
    workers.wait(30.0)
    return 1 if failed else 0


def make(out: str, label: str, xml: str) -> int:
    """Every picture into OUT, each theme in a process of its own on a private desktop; the exit code."""
    out = outside_repo(out)
    if xml and not os.path.isfile(xml):
        raise SystemExit(f"No such XML: {xml}")
    os.makedirs(out, exist_ok=True)
    sys.path.insert(0, os.path.join(ROOT, "packaging"))
    sys.path.insert(0, ROOT)
    from run_tests import run_hidden
    if not xml:
        print("No --xml given: the pictures with a timetable's trains are left out.")
    started = time.monotonic()
    failed = 0
    for theme_name in THEMES:
        # (Qt's and Python's hashes fixed: seeded afresh in each process, the text's glyphs went to other places in
        # Qt's glyph atlas, and about 1 pixel in 10,000 came out a shade different run to run)
        env = dict(QT_SCALE_FACTOR="1", QT_ENABLE_HIGHDPI_SCALING="0",
                   QSG_RHI_BACKEND="d3d11", QSG_RHI_PREFER_SOFTWARE_RENDERER="1", QSG_RENDER_LOOP="basic",
                   QT_QPA_PLATFORM="windows", QT_HASH_SEED="0", PYTHONHASHSEED="0")
        code = run_hidden([sys.executable, os.path.abspath(__file__), "--shoot", out, label, theme_name, xml],
                          cwd=ROOT, env=env, home="tpt_mappics_")
        failed += code != 0
        print(f"{theme_name}: {'done' if code == 0 else f'failed ({code})'}")
    took = time.monotonic() - started
    from cwn_compare import __version__
    made: Dict[str, Any] = {"label": label, "version": __version__, "timetable": bool(xml),
                            "seconds": round(took, 1), "size": [WIDTH, HEIGHT], "pictures": {}}
    for theme_name in THEMES:
        part = os.path.join(out, f"{MANIFEST}.{theme_name}")
        try:
            with open(part, encoding="utf-8") as fh:
                got = json.load(fh)
            os.remove(part)
        except (OSError, ValueError):
            continue
        made["pictures"].update(got["pictures"])
        made["trains"] = got["trains"]
    made["pictures"] = {p.name: made["pictures"][p.name] for p in pictures(bool(xml)) if p.name in made["pictures"]}
    with open(os.path.join(out, MANIFEST), "w", encoding="utf-8") as fh:
        json.dump(made, fh, indent=1)
    print(f"{len(made['pictures'])} pictures in {out} ({took:.0f} s)")
    return 1 if failed else 0


# ------------------------------------------------------------------------------------------------ comparing
def _pictures_in(folder: str) -> Dict[str, str]:
    """A set's pictures by name (less its label, from its map-pictures.json, when it has one) -> file path."""
    label = ""
    try:
        with open(os.path.join(folder, MANIFEST), encoding="utf-8") as fh:
            label = str(json.load(fh).get("label", ""))
    except (OSError, ValueError, AttributeError):
        pass
    out = {}
    for n in sorted(os.listdir(folder)):
        if not n.lower().endswith(".png"):
            continue
        name = n[:-4]
        if label and name.startswith(label + "-"):
            name = name[len(label) + 1:]
        out[name] = os.path.join(folder, n)
    return out


def changed_share(a: str, b: str) -> float:
    """The share of pixels that differ between two pictures (1.0 when their sizes differ)."""
    from PIL import Image, ImageChops
    with Image.open(a) as ia, Image.open(b) as ib:
        pa, pb = ia.convert("RGBA"), ib.convert("RGBA")
    if pa.size != pb.size:
        return 1.0
    diff = ImageChops.difference(pa, pb)
    bands = diff.split()
    most = bands[0]
    for band in bands[1:]:
        most = ImageChops.lighter(most, band)
    changed = pa.size[0] * pa.size[1] - most.histogram()[0]
    return changed / max(pa.size[0] * pa.size[1], 1)


class Difference(NamedTuple):
    name: str
    share: Optional[float]                   # None: in one set only
    note: str


def compare(a: str, b: str, threshold: float = THRESHOLD,
            pictures_in: Callable[[str], Dict[str, str]] = _pictures_in) -> Tuple[List[Difference], bool]:
    """(each picture that is missing from a set or differs, whether any is missing or differs by more than the
    threshold). pictures_in: a set's pictures by name (qt_snapshots.py names its own another way)."""
    in_a, in_b = pictures_in(a), pictures_in(b)
    out = []
    bad = False
    for name in sorted(set(in_a) | set(in_b)):
        if name not in in_b:
            out.append(Difference(name, None, "only in the first set"))
            bad = True
        elif name not in in_a:
            out.append(Difference(name, None, "only in the second set"))
            bad = True
        else:
            share = changed_share(in_a[name], in_b[name])
            if share > 0:
                over = share > threshold
                bad = bad or over
                out.append(Difference(name, share, "differs" if over else "within the threshold"))
    return out, bad


def show_compare(a: str, b: str, threshold: float = THRESHOLD, said: Callable[[str], None] = print,
                 pictures_in: Callable[[str], Dict[str, str]] = _pictures_in) -> int:
    for f in (a, b):
        if not os.path.isdir(f):
            raise SystemExit(f"No such folder: {f}")
    found, bad = compare(a, b, threshold, pictures_in)
    count = len(pictures_in(a).keys() | pictures_in(b).keys())
    for d in found:
        said(f"{d.name}: {d.note}" + ("" if d.share is None else f", {d.share:.4%} of its pixels changed"))
    said(f"{count - len(found)} of {count} pictures the same" + ("" if not found else
                                                                    f", {len(found)} listed above"))
    return 1 if bad else 0


def main(argv: Sequence[str]) -> int:
    argv = list(argv)
    if argv[:1] == ["--shoot"]:
        return shoot(*argv[1:5])

    def option(flag: str, default: str) -> str:
        if flag not in argv:
            return default
        i = argv.index(flag)
        if i + 1 >= len(argv):
            raise SystemExit(f"{flag} needs a value")
        value = argv[i + 1]
        del argv[i:i + 2]
        return value
    if argv[:1] == ["compare"]:
        threshold = float(option("--threshold", str(THRESHOLD)))
        if len(argv) != 3:
            raise SystemExit(__doc__)
        return show_compare(argv[1], argv[2], threshold)
    label = option("--label", "baseline")
    xml = option("--xml", "")
    if len(argv) != 1 or argv[0].startswith("--"):
        raise SystemExit(__doc__)
    return make(argv[0], label, xml)


if __name__ == "__main__":
    from heavylock import run_held
    sys.exit(run_held("network map pictures", "SUITE", lambda: main(sys.argv[1:])))
