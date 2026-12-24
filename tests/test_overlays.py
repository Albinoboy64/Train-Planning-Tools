"""The network view's overlays (rstools.network.overlays): electrification, signalling, signal spacing and curves,
each from synthetic data."""
from __future__ import annotations

import math

import pytest

from rstools.network import linespeed, osm, overlays, tps


def _tps_model() -> tps.Model:
    from test_tps import _model
    return _model()


def test_electrified_lines_from_openstreetmap_with_their_system_and_voltage():
    tags = {"railway": "rail", "electrified": "rail", "voltage": "750"}
    assert "electric" in osm._way_kinds(tags)
    assert "electric" not in osm._way_kinds({"railway": "rail", "electrified": "no"})
    assert "electric" not in osm._way_kinds({"railway": "rail", "electrified": "contact_line", "usage": "tourism",
                                             "railway:preserved": "yes"})
    data = {"electric": [[[530000, 180000, 530100, 180000, 530200, 180100], "o", 25000],
                         [[531000, 181000, 531050, 181000], "r", 750], ["broken"]]}
    pieces = overlays.electric_pieces(data, 200000.0)
    assert len(pieces) == 3                                            # (two pieces, one piece; the broken row left)
    assert (pieces[0].x0, pieces[0].y0) == (5300.0, 200.0)
    colour = overlays.colour_of("electric")
    assert colour(pieces[0]) == overlays.ELECTRIC_COLOURS[0] and colour(pieces[2]) == overlays.ELECTRIC_COLOURS[1]
    assert overlays.card("electric", pieces[0])[0] == ("Overhead line, 25 kV AC", "title")
    assert overlays.card("electric", pieces[2])[0] == ("Third rail, 750 V DC", "title")
    assert "Third rail" in [words for _colour, words in overlays.key("electric")]


def test_a_curves_radius_is_worked_out_from_the_tracks_shape():
    r = 400.0                                                          # points 25 m apart round a 400 m circle
    step = 25.0 / r
    pts = [(r * math.sin(i * step), r - r * math.cos(i * step)) for i in range(25)]
    assert overlays.radius_at(pts[0], pts[6], pts[12]) == 400
    assert overlays.radius_at((0, 0), (100, 0), (200, 0)) == 0          # (straight)
    assert overlays.radius_at((0, 0), (1000, 1), (2000, 0)) == 0        # (gentler than CURVE_GENTLEST)
    radii = overlays.bends(pts)
    assert radii[0] == radii[1] == radii[-1] == 0                       # (too near the ends to tell)
    assert radii[12] == 400
    wobbly = [(i * 60.0, 8.0 * (i % 2)) for i in range(12)]            # (straight, kept to within 8 m)
    assert min(x for x in overlays.bends(wobbly) if x) > 1000
    graph = {"nodes": [list(pts[0]), list(pts[-1])], "edges": [[0, 1, [c for p in pts[1:-1] for c in p]]]}
    pieces = overlays.curve_pieces(graph, 1000.0)
    assert len(pieces) == 24 and pieces[12].value == 400
    colour = overlays.colour_of("curves")
    assert colour(pieces[12]) == overlays.CURVE_COLOURS[1]              # (300 to 600 m: orange)
    assert colour(pieces[0]) == overlays.CURVE_COLOURS[-1]
    assert overlays.card("curves", pieces[12])[0] == ("Curve of about 400 m radius", "title")


def test_lines_by_their_signals_and_each_signals_distance_to_the_next():
    model = _tps_model()
    signals = {sg.name: sg for sg in model.signals}
    assert signals["T1"].ahead == 505 and signals["T2"].ahead == 0      # (T2: none further on)
    assert sorted(c.signalled for c in model.chains) == [0, 0, 0, 1]    # (one stretch signalled one way)
    assert tps._signalled(10, 0) == 1 and tps._signalled(0, 4) == 2 and tps._signalled(10, 4) == 3
    assert tps._signalled(10, 2) == 1 and tps._signalled(0, 0) == 0     # (a stray signal the other way)
    dots = overlays.signal_pieces(model, 200000.0)
    t1 = next(p for p in dots if p.name == "T1")
    assert (t1.x0, t1.y0) == (t1.x1, t1.y1) and t1.value == 505
    assert overlays.colour_of("spacing")(t1) == overlays.SPACING_COLOURS[0]
    assert overlays.card("spacing", t1)[:2] == [("Signal T1", "title"), ("Next signal ahead: 505 m", "")]
    look = linespeed.Lookup(linespeed.pieces(model, 200000.0))
    signalled = [p for p in look.pieces if p.value == 1]
    assert signalled and overlays.colour_of("signalling")(signalled[0]) == overlays.SIGNALLED_COLOURS[1]
    assert overlays.card("signalling", signalled[0])[0] == ("Signalled one way", "title")


def test_every_overlay_has_a_source_colour_and_words():
    for kind in overlays.KINDS:
        assert overlays.SOURCE[kind] in ("tps", "electric", "signals", "curves")
        assert overlays.legend(kind)
    assert overlays.colour_of("nothing")(linespeed.Piece(0, 0, 1, 1, -1, 0)) is None
    assert overlays.legend("nothing") == "" and overlays.card("nothing", linespeed.Piece(0, 0, 1, 1, -1, 0)) == []


@pytest.mark.parametrize("volts,said", [(25000, "25 kV"), (750, "750 V"), (1500, "1.5 kV")])
def test_voltages_read_as_people_write_them(volts, said):
    assert overlays._volts(volts) == said


def _varint(n):
    out = b""
    while True:
        out += bytes([(n & 0x7F) | (0x80 if n > 0x7F else 0)])
        n >>= 7
        if not n:
            return out


@pytest.mark.parametrize("header", [
    _varint(1 << 3 | 0) + _varint(2 ** 34),               # the block's type as a number: 2**34 bytes to make
    _varint(1 << 3 | 0) + _varint(2 ** 63),               # ... too large for bytes() at all
    _varint(3 << 3 | 2) + _varint(1) + b"x"])             # the block's size as bytes
def test_a_pbf_field_of_the_wrong_kind_is_damage_not_a_size(tmp_path, header):
    """The PBF reader took a number where bytes belong as a size to make (audit 4); it is a damaged file."""
    from rstools.network import osm
    path = tmp_path / "bad.osm.pbf"
    path.write_bytes(len(header).to_bytes(4, "big") + header)
    with pytest.raises(ValueError, match="damaged"):
        list(osm._blocks(str(path)))
