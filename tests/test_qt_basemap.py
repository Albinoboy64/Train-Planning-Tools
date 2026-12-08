"""The network's background map painted by Qt (tpt_qt.trackmap.basemap): only what is in view, shapes that overlap
both filled and holes kept."""
from __future__ import annotations

import pytest

pytest.importorskip("PySide6")


def _square(e: float, n: float, size: float, clockwise: bool = False) -> list:
    ring = [[e, n], [e + size, n], [e + size, n + size], [e, n + size]]
    return ring[::-1] if clockwise else ring


def test_overlapping_shapes_are_both_filled_holes_kept_and_only_chunks_in_view_painted(qapp):
    from tpt_qt.trackmap import basemap
    north = 100000.0
    data = {"land": [[_square(0, 0, 100000)]],
            "urban": [[_square(10000, 10000, 4000), _square(11000, 11000, 1000)],        # with a hole (same way)
                      [_square(12000, 12000, 4000, clockwise=True)],                    # overlapping it
                      [_square(90000, 90000, 1000)]]}                                    # far away
    bg = basemap.Background(data, north)
    assert len(bg.chunks["urban"]) == 2                                 # (the two near ones share a chunk)
    colours = basemap.LIGHT
    box = (90.0, 830.0, 170.0, 910.0)                                   # 8 km square round the overlap (100 m units)
    image = bg.render(box, (80, 80), 1.0, colours)

    def at(e: float, n: float) -> str:
        x, y = e / 100 - box[0], (north - n) / 100 - box[1]
        return image.pixelColor(int(x), int(y)).name().upper()
    urban, land = colours["urban"].upper(), colours["land"].upper()
    assert at(13500, 13500) == urban                                    # (both shapes: filled, not cancelled)
    assert at(10500, 10500) == urban and at(15500, 15500) == urban
    assert at(11500, 11500) == land                                     # (the hole)
    assert at(16500, 10500) == land
