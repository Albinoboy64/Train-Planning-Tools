"""Drawing the plan's units and trains on a track diagram page.

Part of the track map page (`tpt_qt.trackmap.window.MapPage`): each function here is one of its methods,
set on the class there, so `self` is the page."""

from __future__ import annotations
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Dict, List, NamedTuple, Tuple

from PySide6.QtCore import QTimer

from rstools.palette import rgb
from rstools.trackmap import style
from tpt_qt.trackmap.common import (
    EDGE,
    _metrics, _advance, _legible)

if TYPE_CHECKING:
    from tpt_qt.trackmap.window import MapPage


@dataclass
class _Drawn:
    """What one drawing of the page's units hands the map's overlay (lines, boxes, dots and words), and the boxes
    (`bars`) its labels keep clear of."""
    polys: list
    boxes: list
    dots: list
    words: list
    bars: List[Tuple[float, float, float, float]]


class _LabelFont(NamedTuple):
    """The labels' font: its size in pixels, its metrics plain and bold, and a line's height."""
    px: int
    metrics: Any
    bold_metrics: Any
    line_h: float


@dataclass
class _Labels:
    """The labels to place: each one's lines (`texts`: the plan's `n` standing trains first, then the moving ones
    of `ghost_items`, whose `kinds` say what each is), and each one's ends, width and height (`items`)."""
    texts: list
    n: int
    ghost_items: list
    kinds: list
    items: list



def _draw_units_held(self: MapPage) -> None:
    from rstools.trackmap.engine import clock, clock_day
    from rstools.trackmap.scene import train_text
    view = self.view
    if view is None:
        self._live_boxes = []
        return
    sc = _scene_now(self, view)
    self.time_label.setText("Night" if view.night else clock_day(self.t))
    show = self._show_flags()
    k = self.map.scale_
    width = style.bar_width(k, self.show_ticks["bigtrains"].isChecked())
    colours = self.colours()
    d = _Drawn([], [], [], [], [])
    self._hit = []
    ops = show.get("operators", False)
    ghosts, runs = _draw_moving(self, d, view, width)
    _draw_standing(self, d, sc, show, width, ops)
    font_px = 11
    metrics = _metrics(font_px)
    bold_metrics = _metrics(font_px, True)
    font = _LabelFont(font_px, metrics, bold_metrics, metrics.lineSpacing())
    _draw_road_badges(self, d, sc, view, font)
    _draw_signs(self, d, view, show, k, colours)
    _draw_track_labels(self, d, sc, k, colours)
    cw, ch = self.map.width(), self.map.height()
    names = _name_boxes(self, show, k, cw, ch)
    texts = [train_text(tr, show, clock, view.night) for tr in sc.trains]
    labels = _labels_wanted(self, sc, texts, ghosts, runs, font)
    live_signs = _live_sign_spots(self, d.bars, cw, ch, font)
    mids, spots = _place_unit_labels(self, view, sc, labels, d.bars, cw, ch, names)
    label_fill, label_edge, label_ink = (rgb(colours["label"]), rgb(colours["label_edge"]),
                                         rgb(colours["label_text"]))
    _draw_labels(self, d, sc, show, ops, labels, mids, spots, font, (label_fill, label_edge, label_ink))
    _draw_depot_counts(self, d, sc, k, font)
    _draw_live_signalling(self, d, cw, ch, label_edge)
    _draw_live_trains(self, d, live_signs, font, label_fill, label_ink)
    self.map.overlay.set_items(d.polys, d.boxes, d.dots, d.words)
    self._fill_panel(sc)


def _scene_now(self: MapPage, view) -> Any:
    """The page's scene at the time shown, less the units of operators ticked off in the key; the train picked
    (or followed) found in it again."""
    sc = self.scene = view.at(self.t)
    if self._hidden_ops:                             # (operators ticked off in the key: their units not drawn)
        from rstools.trackmap.operators import brand_key
        shown = [tr for tr in sc.trains
                 if brand_key(style.operator_of(tr.stands[0], self._ops)) not in self._hidden_ops]
        if len(shown) != len(sc.trains):
            ids = {id(s) for tr in shown for s in tr.stands}
            sc.trains, sc.units = shown, [u for u in sc.units if id(u.stand) in ids]
    key = self._pick_key
    self.picked = next((i for i, tr in enumerate(sc.trains)
                        if key is not None and (tr.stands[0].unit, tr.stands[0].start) == key), None)
    if self.following is not None:
        from rstools.trackmap.panel import index_of
        self.picked = index_of(sc, self.following.train)
        self.follow_label.setText(self._follow_text())
    return sc


def _draw_moving(self: MapPage, d: _Drawn, view, width: float) -> Tuple[list, list]:
    """The comparison's trains and the moving trains drawn, each with its dot and arrow. Returns (the
    comparison's trains, the moving trains)."""
    polys, dots, bars = d.polys, d.dots, d.bars
    ghosts = self._ghost_trains() if not view.night else []
    for path, _a, _b, _lines, _same in ghosts:
        pts = [self._xy(p) for p in path]
        polys.append((pts, width + 8, rgb(style.GHOST)))
        for p, q in zip(pts, pts[1:] or pts):
            bars.append((min(p[0], q[0]) - 6, min(p[1], q[1]) - 6, max(p[0], q[0]) + 6, max(p[1], q[1]) + 6))
    runs = self._runs(bool(ghosts))
    if runs and self._keep_in_sight(runs):
        QTimer.singleShot(0, self._draw_units)
    self._run_hit = []
    for run, kind, _lines, col, route in runs:
        pts = [self._xy(p) for p in run.body]
        if kind != "ghost":
            self._run_hit.append((route, run, pts))
        if kind == "ghost":
            polys.append((pts, width + 8, rgb(style.GHOST)))
        else:
            polys.append((pts, width + 2, rgb(col)))
        fx, fy = self._xy(run.front)
        dots.append((fx, fy, width / 2 + 3, rgb(style.GHOST_LINE if kind == "ghost" else col), (255, 255, 255)))
        arrow = style.arrow_head(pts, (fx, fy), width / 2 + 3)       # which way it is going
        if arrow:
            polys.append((arrow, 2, rgb(style.GHOST_LINE if kind == "ghost" else col)))
        reach = width / 2 + 12                                        # labels keep clear of the dot and arrow
        bars.append((fx - reach, fy - reach, fx + reach, fy + reach))
        for p, q in zip(pts, pts[1:] or pts):
            bars.append((min(p[0], q[0]) - 6, min(p[1], q[1]) - 6, max(p[0], q[0]) + 6, max(p[1], q[1]) + 6))
    return ghosts, runs


def _draw_standing(self: MapPage, d: _Drawn, sc, show, width: float, ops) -> None:
    """The standing trains drawn as bars along their roads: a train at its length, or each of its units."""
    polys, bars = d.polys, d.bars

    def bar(path, colour: str, i: int, edge: bool = False) -> None:
        pts = [self._xy(p) for p in path]
        if edge:
            polys.append((pts, width + 4, rgb(style.OVER)))
        polys.append((pts, width, rgb(colour)))
        if i >= 0:
            self._hit.append((i, pts))
        for p, q in zip(pts, pts[1:] or pts):
            bars.append((min(p[0], q[0]) - 2, min(p[1], q[1]) - 2, max(p[0], q[0]) + 2, max(p[1], q[1]) + 2))

    if show["length"]:
        for i, tr in enumerate(sc.trains):
            base = self._unit_colours(tr.stands[0])[0] if ops else style.UNIT[0]
            colour = style.PICKED if i == self.picked else (base if ops else (style.OVER if tr.over
                                                                                else style.UNIT[0]))
            bar(tr.path or [tr.a, tr.b], colour, i, ops and tr.over)
    else:
        index = {id(s): (i, j) for i, tr in enumerate(sc.trains) for j, s in enumerate(tr.stands)}
        for u in sc.units:
            i, j = index.get(id(u.stand), (-1, 0))
            own = self._unit_colours(u.stand)[j % 2] if ops else (style.OVER if u.beyond else style.UNIT[j % 2])
            bar(u.path or [u.a, u.b], style.PICKED if i == self.picked else own, i, ops and u.beyond)


def _draw_road_badges(self: MapPage, d: _Drawn, sc, view, font: _LabelFont) -> None:
    """A counted road's number written at its stop end, once for each road with a train on it."""
    boxes, words, bars = d.boxes, d.words, d.bars
    font_px, metrics, _bold_metrics, line_h = font
    tagged = set()
    for tr in sc.trains:                         # a counted road's number (not on the map) at its stop end
        road = view.roads.get(tr.key)
        if road is None or not road.counted or id(road) in tagged:
            continue
        tagged.add(id(road))
        x, y = style.badge_spot(self._xy(road.pts[0]), self._xy(road.pts[min(1, len(road.pts) - 1)]))
        text = f"Rd {road.number}"
        half, tall = metrics.horizontalAdvance(text) / 2 + 3, line_h / 2 + 1
        badge_fill, badge_edge, badge_ink = style.ROAD_BADGE
        boxes.append((x - half, y - tall, x + half, y + tall, rgb(badge_fill), rgb(badge_edge), 1))
        words.append((x, y, text, font_px, rgb(badge_ink), False))
        bars.append((x - half, y - tall, x + half, y + tall))


def _draw_signs(self: MapPage, d: _Drawn, view, show, k: float, colours: Dict[str, str]) -> None:
    """Every signal, set of points and crossing in view marked and named, when Show asks and zoomed in."""
    dots, words, bars = d.dots, d.words, d.bars
    if show.get("signs") and k >= style.SIGNS_FROM:     # every signal, set of points and crossing named
        from rstools.trackmap.running import graph_of   # (zoomed in: style.SIGNS_FROM)
        from rstools.trackmap.signs import signs_of
        cw0, ch0 = self.map.width(), self.map.height()
        ink = rgb(colours["track_text"])
        mark = {"signal": rgb(style.SIGNAL_MARK), "points": rgb(style.POINTS_MARK),
                "crossing": rgb(style.CROSSING_MARK)}
        px = style.map_font_px(4.5, k)
        for s in signs_of(view.page, graph_of(view.page)):
            x, y = self._xy(s.on)
            if not (-EDGE <= x <= cw0 + EDGE and -EDGE <= y <= ch0 + EDGE):
                continue
            dots.append((x, y, 3.5, mark[s.kind], (255, 255, 255)))
            tx, ty = self._xy(s.at)
            words.append((tx, ty, s.text, px, ink, s.kind == "signal"))
            half = _advance(px, s.text) / 2 + 1
            bars.append((tx - half, ty - px / 2, tx + half, ty + px / 2))


def _draw_track_labels(self: MapPage, d: _Drawn, sc, k: float, colours: Dict[str, str]) -> None:
    """The page's own signal and points numbers written where they are near a unit."""
    from rstools.trackmap.scene import near_paths
    words, bars = d.words, d.bars
    if self._track_labels and sc.units:          # signal and points numbers only on the trains' way
        paths = [u.path or [u.a, u.b] for u in sc.units]
        for i in near_paths([w for w, _t, _s in self._track_labels], paths):
            (x, y), text = self._xy(self._track_labels[i][0]), self._track_labels[i][1]
            px = style.map_font_px(self._track_labels[i][2], k)
            words.append((x, y, text, px, rgb(colours["track_text"]), False))
            half = _advance(px, text) / 2 + 1
            bars.append((x - half, y - px / 2, x + half, y + px / 2))


def _name_boxes(self: MapPage, show, k: float, cw: float, ch: float) -> list:
    """The boxes of the page's names in view, which the labels keep clear of."""
    names = []
    for where, text, size in (self._names if show["alltext"] else
                              [n for n in self._names if _legible(n[2], k)]):
        x, y = self._xy(where)
        if -EDGE <= x <= cw + EDGE and -EDGE <= y <= ch + EDGE:
            px = style.map_font_px(size, k)
            half = _advance(px, text) / 2
            names.append((x - half, y - px / 2, x + half, y + px / 2))
    return names


def _labels_wanted(self: MapPage, sc, texts: list, ghosts: list, runs: list, font: _LabelFont) -> _Labels:
    """The labels to place: `texts` (the standing trains' lines) with the comparison's names put in, then the
    moving trains' and the comparison's lines, and each label's ends and size."""
    bold_metrics, line_h = font.bold_metrics, font.line_h
    n = len(texts)
    cmp = self.compare
    if cmp is not None and cmp.b is not None:
        same = any(g[4] for g in ghosts)
        for i, tr in enumerate(sc.trains):
            if any(cmp.b.train in (st.leaves_as, st.arrived_as) for st in tr.stands):
                texts[i] = [f"{cmp.names[1]} & {cmp.names[0]} (same place)" if same else cmp.names[1]] + texts[i]
                break
    ghost_items = [(a, b, lines) for _p, a, b, lines, _s in ghosts if lines]
    kinds = ["ghost"] * len(ghost_items)
    for run, kind, lines, col, _route in runs:
        ghost_items.append((run.body[0], run.front, lines))
        kinds.append(kind if kind == "ghost" else col)
    texts += [lines for _a, _b, lines in ghost_items]
    items = [(self._xy(tr.a), self._xy(tr.b), max((bold_metrics.horizontalAdvance(t) for t in lines),
                                                  default=0) + 8, line_h * len(lines) + 2)
             for tr, lines in zip(sc.trains, texts)]
    items += [(self._xy(a), self._xy(b), max((bold_metrics.horizontalAdvance(t) for t in lines), default=0) + 8,
               line_h * len(lines) + 2) for a, b, lines in ghost_items]
    return _Labels(texts, n, ghost_items, kinds, items)


def _live_sign_spots(self: MapPage, bars: list, cw: float, ch: float, font: _LabelFont) -> list:
    """Live: where each real train on the page is written, at its berth's signal: (x, y, width, train). Their
    boxes are added to `bars`."""
    bold_metrics, line_h = font.bold_metrics, font.line_h
    live_signs = []                              # Live: real trains at their berths' signals (placed first:
    if self.feed is not None and self.feed.on:   # the plan's labels keep clear of them)
        at_sign: Dict[int, int] = {}                 # trains already shown at a signal (a queue in one berth)
        for sign, tr in self.live_on_page():
            x, y = self._xy(sign.on)                 # (on the track at its signal, not where the number is)
            if not (-EDGE <= x <= cw + EDGE and -EDGE <= y <= ch + EDGE):
                continue
            stacked = at_sign.get(id(sign), 0)       # (not n: that is how many of the labels are the plan's)
            at_sign[id(sign)] = stacked + 1
            y -= stacked * (line_h + 8)              # (each one more stacked over the last, never on it)
            w = bold_metrics.horizontalAdvance(tr.headcode) + 8
            live_signs.append((x, y, w, tr))
            bars.append((x - w / 2, y - line_h - 6, x + w / 2, y - 4))
    return live_signs


def _place_unit_labels(self: MapPage, view, sc, labels: _Labels, bars: list, cw: float, ch: float,
                       names: list) -> Tuple[list, list]:
    """Where each label goes, each kept where it was beside its train while that is clear. Returns (the
    trains' middles, the labels' spots)."""
    from rstools.trackmap.scene import place_labels
    items, ghost_items, kinds = labels.items, labels.ghost_items, labels.kinds
    keys = [("t", tr.stands[0].unit, tr.stands[0].start) for tr in sc.trains]
    keys += [("r", lines[0] if lines else "", kinds[j]) for j, (_a, _b, lines) in enumerate(ghost_items)]
    if self._label_spots[0] != id(view):             # (a new page: no spots kept)
        self._label_spots = (id(view), {})
    kept = self._label_spots[1]
    mids = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b, _w, _h in items]
    prefer = []
    for key_, (mx, my) in zip(keys, mids):           # (each label where it was beside its train, while clear)
        got = kept.get(key_)
        prefer.append(((mx + got[0], my + got[1]), got[2]) if got is not None else None)
    spots = place_labels(items, bars, (0, 0, cw, ch), names, prefer)
    self._label_spots = (id(view), {key_: (cx - mx, cy - my, far) for key_, (mx, my), ((cx, cy), far)
                                    in zip(keys, mids, spots)})
    return mids, spots


def _draw_labels(self: MapPage, d: _Drawn, sc, show, ops, labels: _Labels, mids: list, spots: list,
                 font: _LabelFont, look: tuple) -> None:
    """Each label drawn at its spot: its box, its leader when it is far from its train, and its lines in
    their colours. `look`: the labels' fill, edge and ink."""
    polys, boxes, words = d.polys, d.boxes, d.words
    texts, n, kinds, items = labels.texts, labels.n, labels.kinds, labels.items
    font_px, line_h = font.px, font.line_h
    label_fill, label_edge, label_ink = look
    cmp = self.compare
    for i, ((cx, cy), far) in enumerate(spots):
        lines = texts[i]
        if not lines:
            continue
        (ax, ay), (bx, by), w, h = items[i]
        kind = kinds[i - n] if i >= n else ""
        ghost = kind == "ghost"
        plan_tr = sc.trains[i] if i < n else None        # (a standing train of the plan; else a moving one's label)
        mx, my = mids[i]                             # (held to its train while the map zooms)
        if far:
            polys.append(([(mx, my), (cx, cy, mx, my)], 1, rgb(style.LEADER), True))
        edge = rgb(kind) if kind and not ghost else rgb(style.GHOST_LINE) if ghost else \
            rgb(style.PICKED) if i == self.picked else label_edge
        boxes.append((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, label_fill, edge, 2 if kind else 1,
                      mx, my))
        head = 1 if cmp is not None and not ghost and lines and lines[0].startswith(cmp.names[1]) else 0
        for j, text in enumerate(lines):
            if kind and not ghost:
                ink = rgb(kind) if j == 0 else label_ink
            elif ghost:
                ink = rgb(style.GHOST_LINE)
            elif plan_tr is not None and plan_tr.over and j == len(lines) - 1:
                ink = rgb(style.OVER)
            elif plan_tr is not None and j == head and show["headcodes"] and ops:
                from rstools.trackmap.operators import colour as op_colour
                ink = rgb(op_colour(style.operator_of(plan_tr.stands[0], self._ops), style.TEXT))
            elif j < head:
                ink = rgb(style.PICKED)
            else:
                ink = label_ink
            bold = (j == 0 and kind != "") or (j == head and show["headcodes"]) or j < head
            words.append((cx, cy - h / 2 + 1 + line_h * (j + 0.5), text, font_px, ink, bold, mx, my))


def _draw_depot_counts(self: MapPage, d: _Drawn, sc, k: float, font: _LabelFont) -> None:
    """Each depot's count of units in a disc, with its name when the page does not write it."""
    if not sc.counts:
        return
    dots, words = d.dots, d.words
    font_px, bold_metrics = font.px, font.bold_metrics
    written = {where: (text, size) for where, text, size in self._names}
    for name, where, count in sc.counts:         # depots: how many units are there
        x, y = self._xy(where)
        r = 10
        if where in written:
            px = style.map_font_px(written[where][1], k)
            x -= _advance(px, written[where][0]) / 2 + r + 3
        dots.append((x, y, r, rgb(style.DEPOT), None))
        words.append((x, y, str(count), font_px, (255, 255, 255), True))
        if where not in written:
            half = bold_metrics.horizontalAdvance(name) / 2
            words.append((x + r + 4 + half, y, name, font_px, rgb(style.DEPOT), True, x, y))


def _draw_live_signalling(self: MapPage, d: _Drawn, cw: float, ch: float, label_edge) -> None:
    """Live: the learned signals and occupied track on the page (kept in _live_marks for the pointer)."""
    polys, dots = d.polys, d.dots
    self._live_marks = []
    if self.feed is not None and self.feed.on and self.view is not None:   # Live: learned signalling
        from rstools.livefeed.onmap import SIGNAL_COLOURS, TRACK_COLOUR, track_near
        page = self.view.page
        if self._track_near[0] is not page:
            self._track_near = (page, {})
        near = self._track_near[1]
        show_track = self.show_ticks["livetrack"].isChecked()
        show_signals = self.show_ticks["livesignals"].isChecked() and self.map.scale_ >= style.SIGNS_FROM
        for m in self.live_signalling_on_page():     # (signals zoomed in only, as the plan's: style.SIGNS_FROM)
            if m.kind == "track" and not show_track or m.kind != "track" and not show_signals:
                continue                             # (Show: either may be taken away)
            if m.kind == "track":                    # an occupied track circuit: its track by the signal
                if m.sign not in near:
                    near[m.sign] = track_near(page, m.sign.on)
                pts = [self._xy(p) for p in near[m.sign]]
                if len(pts) > 1:
                    polys.append((pts, 6.0, rgb(TRACK_COLOUR)))
                continue
            x, y = self._xy(m.sign.on)
            if -20 <= x <= cw + 20 and -20 <= y <= ch + 20:
                dots.append((x, y, 5.0, rgb(SIGNAL_COLOURS[m.off]), label_edge))
                self._live_marks.append((x, y, m))


def _draw_live_trains(self: MapPage, d: _Drawn, live_signs: list, font: _LabelFont, label_fill, label_ink) -> None:
    """Live: each real train's headcode, in the labels' own ink, in a box edged in its lateness's colour (kept in
    _live_boxes for the pointer)."""
    boxes, words = d.boxes, d.words
    font_px, line_h = font.px, font.line_h
    self._live_boxes = [(x - w / 2, y - line_h - 6, x + w / 2, y - 4, tr) for x, y, w, tr in live_signs]
    if live_signs:
        from rstools.livefeed.onmap import colour as late_colour
        for x, y, w, tr in live_signs:
            edge = rgb(late_colour(tr.late))
            boxes.append((x - w / 2, y - line_h - 6, x + w / 2, y - 4, label_fill, edge, 2))
            words.append((x, y - line_h / 2 - 5, tr.headcode, font_px, label_ink, True))
