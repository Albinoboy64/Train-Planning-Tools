"""Stretches on the network for the layers read from other data (Network Rail's delay file, National Rail's
engineering works, flood and weather warnings): each a way along the rails (or one point), a level (0, the least, to
LEVELS - 1, the most) that gives its colour and width, and the words of its hover card. The window draws them
(tpt_qt/trackmap/network.py) and knows nothing of where they came from."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

Point = Tuple[float, float]
LEVELS = 5
# from the least to the most: pale yellow to deep red (as the busiest-hour colours, read in every theme)
COLOURS = ("#F2D16B", "#F0A848", "#E07B39", "#C9472C", "#8E1B1B")
FLOOD_COLOURS = ("#7FB3D5", "#5499C7", "#2471A3", "#1A5276", "#0B2E4A")    # (water: blues)
WORKS_COLOURS = ("#C3A6E0", "#A57FD0", "#8457BF", "#6A35A8", "#4B1D80")    # (engineering works: purples)


@dataclass
class Stretch:
    key: str                                    # what it is, for the hover card ('delay', 'works', 'flood'...)
    way: List[Point]                            # along the rails (network units); one point: drawn as a disc
    level: int                                  # 0 .. LEVELS - 1
    card: List[Tuple[str, str]] = field(default_factory=list)    # (text, kind) rows, the first the title
    colours: Sequence[str] = COLOURS
    link: str = ""                              # a web page about it, opened from its right-click menu

    @property
    def colour(self) -> str:
        return self.colours[max(0, min(LEVELS - 1, self.level))]


def levels(values: Sequence[float]) -> Callable[[float], int]:
    """A value's level among `values`: by their quantiles (the top fifth the highest), so a few very large ones do
    not leave every other one in the lowest colour."""
    ranked = sorted(v for v in values if v > 0)
    if not ranked:
        return lambda v: 0
    cuts = [ranked[min(len(ranked) - 1, int(len(ranked) * i / LEVELS))] for i in range(1, LEVELS)]

    def level(v: float) -> int:
        return sum(1 for c in cuts if v >= c and v > 0)
    return level


class Placer:
    """TIPLOCs to points and ways along the rails on a network (rstools.network.model.Network), each way worked
    out once."""

    def __init__(self, net, place=None, way=None) -> None:
        from rstools.livefeed import position
        self.net = net
        self.place = place or position.place_finder(net)
        self.way = way or position.way_finder(net)
        self._ways: Dict[Tuple[Point, Point], List[Point]] = {}

    def between(self, a: str, b: str) -> Optional[List[Point]]:
        """The way from TIPLOC a to TIPLOC b along the rails (one point when they are the same place; a straight
        line when no way is found); None when either is not on the network."""
        pa, pb = self.place(a), self.place(b) if b else None
        if pa is None:
            return None
        if pb is None or pb == pa:
            return [pa] if pb is not None or not b else None
        return self.along(pa, pb)

    def along(self, pa: Point, pb: Point) -> List[Point]:
        """The way between two points along the rails (a straight line when none is found)."""
        key = (pa, pb)
        if key not in self._ways:
            got = self.way(pa, pb)
            self._ways[key] = got if got and len(got) > 1 else [pa, pb]
        return self._ways[key]
