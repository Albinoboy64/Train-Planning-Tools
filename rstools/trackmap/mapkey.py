"""The track map's key (no window code): what each colour and mark drawn on the network means now, as sections of
entries. The window draws the same sections in the map's corner and, with the trains' colours, under an exported or
printed map (tpt_qt/trackmap/mapkey.py)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Collection, Dict, List, Optional, Sequence, Tuple

from rstools.trackmap import style

LINE, DISC, RING, RAMP, DASH = "line", "disc", "ring", "ramp", "dash"      # how an entry's mark is drawn


@dataclass(frozen=True)
class Entry:
    mark: str                                # LINE, DISC, RING, RAMP or DASH (a dashed line)
    colours: Tuple[str, ...]                 # one '#RRGGBB'; a RAMP's from the least to the most
    text: str
    width: float = 3.0                       # a line's or ring's width in pixels


@dataclass(frozen=True)
class Section:
    title: str
    entries: Tuple[Entry, ...]


@dataclass
class Shown:
    """What the network view draws now, as far as the key needs to know."""
    dark: bool = False
    overlay: str = ""                        # rstools.network.overlays.KINDS
    tph: bool = False                        # the plan's lines by trains in their busiest hour ...
    national: bool = False                   # ... or every operator's
    seats: bool = False
    crowding: bool = False
    possessions: bool = False
    restrictions: bool = False               # speed restrictions drawn at their mileages ...
    restrictions_near: bool = False          # ... and drawn by their location names only (dashed)
    breaches: bool = False
    layers: Collection[str] = ()             # other data's layers (net.extra: 'delays', 'works'...)
    states: Collection[str] = ()             # the states of other tools' results marked (rstools.mapdata.marks)
    heard: Collection[str] = ()              # Live's signalling drawn: 'signal', 'track' (occupied)
    details: bool = False                    # the railway's own details are drawn at this zoom ...
    signs: bool = False                      # ... its signals, points and level crossings among them
    ink: str = "#404040"                     # the map's text, its lines and its background, as drawn
    line: str = "#6E6E80"
    back: str = "#FFFFFF"
    detail_colours: Dict[str, str] = field(default_factory=dict)      # 'platforms', 'bridges', 'tunnels'...


def _lines(colours: Sequence[str], words: Sequence[str], widths: Sequence[float] = ()) -> Tuple[Entry, ...]:
    return tuple(Entry(LINE, (c,), w, widths[i] if widths else 3.0) for i, (c, w) in enumerate(zip(colours, words)))


def tph_words() -> List[str]:
    from rstools.network.model import TPH_STEPS as steps
    return [f"Up to {steps[0]}"] + [f"{a + 1} to {b}" for a, b in zip(steps, steps[1:])] + [f"More than {steps[-1]}"]


def seat_words() -> List[str]:
    from rstools.mapdata.seats import SEAT_STEPS as steps
    return [f"Up to {steps[0]:,}"] + [f"To {b:,}" for b in steps[1:]] + [f"More than {steps[-1]:,}"]


def load_words() -> List[str]:
    """What LOAD_BANDS' colours mean, in their order (the fullest first)."""
    from rstools.crowding import LOAD_BANDS as bands
    top = [f"{bands[0][0]:.0f}% or more"]
    return top + [f"{least:.0f}% to {above:.0f}%" if least else f"Under {above:.0f}%"
                  for (above, _c), (least, _d) in zip(bands, bands[1:])]


def _layer(name: str) -> Entry:
    """The entry of one of other data's layers."""
    from rstools.mapdata import metoffice, stretches
    if name == "weather":
        return Entry(RAMP, (metoffice.WARNING_COLOURS[1], metoffice.WARNING_COLOURS[2], metoffice.WARNING_COLOURS[4]),
                     "Weather warning: yellow, amber, red")
    if name == "floods":
        return Entry(RAMP, tuple(stretches.FLOOD_COLOURS), "Flood warning: possible to danger to life")
    if name == "works":
        return Entry(RAMP, tuple(stretches.WORKS_COLOURS), "Engineering works: later on, in force, disruption")
    if name == "punctuality":
        return Entry(RAMP, tuple(stretches.COLOURS), "Average lateness: least to most")
    return Entry(RAMP, tuple(stretches.COLOURS), "Delay minutes: fewest to most")


def sections(shown: Shown) -> List[Section]:
    """The key's sections for what is drawn now, [] when nothing on the map needs one."""
    out: List[Section] = []
    if shown.overlay:
        from rstools.network import overlays
        rows = overlays.key(shown.overlay, shown.dark)
        wide = overlays.widths(shown.overlay)
        if rows:
            dots = shown.overlay == "spacing"
            out.append(Section(overlays.TITLES[shown.overlay], tuple(
                Entry(DISC if dots else LINE, (c,), w, 2.0 * wide.get(c, 1.5)) for c, w in rows)))
    if shown.tph or shown.national:
        out.append(Section("Trains in the busiest hour", _lines(style.TPH_COLOURS, tph_words())))
    elif shown.seats:
        out.append(Section("Seats a day", _lines(style.TPH_COLOURS, seat_words())))
    if shown.crowding:
        from rstools.crowding import LOAD_BANDS, NOT_COUNTED
        rows = [(c, w) for (_n, c), w in zip(LOAD_BANDS, load_words())] + [(NOT_COUNTED, "Not counted")]
        out.append(Section("Capacity used", tuple(Entry(DISC, (c,), w) for c, w in rows)))
    if shown.possessions:
        out.append(Section("Section 4 possessions", _lines(
            (style.POSSESSION_CLASH, style.POSSESSION_ON, style.mixed(style.POSSESSION_ON, shown.back, 0.75)),
            ("With a train through it", "In force", "Not in force now"))))
    data = [_layer(n) for n in shown.layers]
    if shown.restrictions:
        data.append(Entry(LINE, (style.POSSESSION_CLASH,), "Temporary speed restriction", 4.0))
    if shown.restrictions_near:              # (28 Dec 2026, the owner: dashed where its exact place is not held)
        data.append(Entry(DASH, (style.POSSESSION_CLASH,), "Temporary speed restriction, place not exact", 4.0))
    if shown.breaches:
        data.append(Entry(RING, (style.POSSESSION_CLASH,), "Closer than the TPR allows"))
    if shown.states:
        from rstools.mapdata import marks
        words = {marks.ISSUE: "Issue", marks.REMOVED: "Removed", marks.CHANGED: "Changed",
                 marks.ADDED: "Added", marks.SAME: "The same",
                 marks.STABLED: "Units stabled overnight"}
        data += [Entry(DISC, (marks.COLOURS[s],), w) for s, w in words.items() if s in shown.states]
    if "signal" in shown.heard:
        from rstools.livefeed.onmap import SIGNAL_COLOURS
        data += [Entry(DISC, (SIGNAL_COLOURS[1],), "Signal clear"),
                 Entry(DISC, (SIGNAL_COLOURS[0],), "Signal at danger")]
    if "track" in shown.heard:
        from rstools.livefeed.onmap import TRACK_COLOUR
        data.append(Entry(LINE, (TRACK_COLOUR,), "Occupied track", 4.0))
    if data:
        out.append(Section("On the network", tuple(data)))
    if shown.details:
        c = shown.detail_colours
        marks_ = [Entry(RING, (shown.ink,), "Station", 2.0),
                  Entry(LINE, (c.get("platforms", style.PLATFORM_NET),), "Platform", 2.5),
                  Entry(LINE, (c.get("bridges", style.CROSSING_MARK),), "Bridge", 2.0),
                  Entry(LINE, (c.get("tunnels", shown.ink),), "Tunnel", 2.0)]
        if shown.signs:
            marks_ += [Entry(RING, (style.CROSSING_MARK,), "Level crossing", 1.5),
                       Entry(DISC, (shown.ink,), "Signal")]
        marks_.append(Entry(RING, (shown.line,), "End of the track", 1.2))
        out.append(Section("On the railway", tuple(marks_)))
    return out


def page_sections(colours: Dict[str, str]) -> List[Section]:
    """The key of a track diagram page: its lines' colours, as drawn (style.LIGHT, style.DARK)."""
    words = (("running", "Running line"), ("siding", "Siding"), ("points", "Points"), ("platform", "Platform"))
    return [Section("Track", tuple(Entry(LINE, (colours[k],), w) for k, w in words if k in colours))]


def train_section(trains: Sequence[Tuple[str, str]]) -> Optional[Section]:
    """The trains' colours (each (colour, words)), None when they are not drawn in colours that need explaining."""
    return Section("Trains", tuple(Entry(DISC, (c,), w) for c, w in trains)) if trains else None
