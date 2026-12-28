"""The track map's key (rstools.trackmap.mapkey, tpt_qt.trackmap.mapkey): what it says for what is drawn, and the
title and key of an exported map."""
from __future__ import annotations

import pytest

from rstools.network import overlays
from rstools.trackmap import mapkey, style


def _titles(**shown):
    return [s.title for s in mapkey.sections(mapkey.Shown(**shown))]


def test_nothing_to_explain_no_key():
    assert mapkey.sections(mapkey.Shown()) == []


@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("kind", overlays.KINDS)
def test_every_line_layer_has_its_colours_in_the_key(kind, dark):
    got = mapkey.sections(mapkey.Shown(overlay=kind, dark=dark))
    assert [s.title for s in got] == [overlays.TITLES[kind]]
    colours = [e.colours[0] for e in got[0].entries]
    assert set(overlays.colours(kind, dark)) == set(colours) and len(set(colours)) == len(colours)
    assert all(e.text for e in got[0].entries)


def test_bands_are_told_apart_by_width_as_well_as_colour():
    """A second cue beside the colour: a line speed's or a gradient's bands get steadily wider."""
    for kind in ("speedps", "gradients"):
        wide = [e.width for e in mapkey.sections(mapkey.Shown(overlay=kind))[0].entries]
        assert wide == sorted(wide) and len(set(wide)) == len(wide)


def test_the_words_follow_the_bands_the_map_uses():
    assert mapkey.tph_words() == ["Up to 2", "3 to 4", "5 to 8", "More than 8"]
    assert mapkey.load_words() == ["90% or more", "75% to 90%", "50% to 75%", "Under 50%"]
    assert len(mapkey.seat_words()) == len(style.TPH_COLOURS)


def test_the_marks_on_and_beside_the_railway():
    assert _titles(tph=True, seats=True, crowding=True, possessions=True) == [
        "Trains in the busiest hour", "Capacity used", "Section 4 possessions"]
    marks = mapkey.sections(mapkey.Shown(details=True, signs=False, detail_colours={"bridges": "#123456"}))[0]
    assert {"Platform", "Bridge", "Tunnel"} <= {e.text for e in marks.entries}
    assert "Signal" not in {e.text for e in marks.entries}
    assert next(e for e in marks.entries if e.text == "Bridge").colours == ("#123456",)
    layers = ("delays", "punctuality", "works", "floods", "weather")
    data = mapkey.sections(mapkey.Shown(layers=layers, restrictions=True, breaches=True, heard=("signal", "track")))
    assert len(data) == 1 and len(data[0].entries) == 5 + 2 + 3


def test_no_scale_puts_red_beside_green():
    """Colours a colour-blind planner confuses are not used as steps of one scale."""
    from rstools.crowding import LOAD_BANDS
    from rstools.livefeed.onmap import LATE_COLOURS
    from rstools.network import linespeed

    def green(c):
        r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
        return g > r + 15 and g > b + 15
    for scale in (linespeed.SPEED_COLOURS, linespeed.SPEED_DARK, linespeed.GRADE_COLOURS, linespeed.GRADE_DARK,
                  overlays.SPACING_COLOURS, overlays.SPACING_DARK, style.TPH_COLOURS, [c for _n, c in LOAD_BANDS],
                  LATE_COLOURS):
        assert not any(green(c) for c in scale)


def test_an_exported_map_has_its_title_over_it_and_its_key_under_it(qapp):
    from PySide6.QtGui import QColor, QImage
    from tpt_qt.trackmap import mapkey as drawn
    image = QImage(600, 300, QImage.Format.Format_RGB32)
    image.fill(QColor("#00FF00"))
    sections = mapkey.sections(mapkey.Shown(overlay="speedps", possessions=True))
    trains = mapkey.train_section([("#112233", "Southern")])
    out = drawn.sheet(image, "Network, Wed 08:00", sections + [trains], style.LIGHT)
    _w, _h, title, key = drawn.sheet_size(image, sections + [trains], drawn.PX)
    assert out.width() == 600 and out.height() == round(300 + title + key) and key > 100
    map_rows = [y for y in range(out.height()) if out.pixelColor(300, y) == QColor("#00FF00")]
    assert len(map_rows) == 300 and map_rows[0] == round(title)
    below = {out.pixelColor(x, y).name().upper() for x in range(0, 600, 2)
             for y in range(map_rows[-1] + 1, out.height())}
    assert set(overlays.colours("speedps", False)) <= below and "#112233" in below


def test_the_key_is_laid_out_inside_the_room_it_is_given(qapp):
    from tpt_qt.trackmap import mapkey as drawn
    sections = mapkey.sections(mapkey.Shown(overlay="speedps", crowding=True, possessions=True, details=True,
                                            signs=True))
    placed, wide, high = drawn.columns(sections, 200.0)
    assert high <= 200.0 and len({x for _s, x, _y in placed}) > 1 and wide > 0
    _placed, tall = drawn.rows(sections, 200.0)
    assert tall > drawn.rows(sections, 2000.0)[1]


def test_a_restriction_whose_place_is_not_exact_has_a_dashed_line_in_the_key():
    """(28 Dec 2026, the owner) Restrictions drawn at their mileages are a solid line; those drawn by their
    location names are dashed, each with its own line in the key while any of its kind is drawn."""
    def words(**shown):
        return [(e.mark, e.text) for s in mapkey.sections(mapkey.Shown(**shown)) for e in s.entries]
    assert words(restrictions=True) == [(mapkey.LINE, "Temporary speed restriction")]
    assert words(restrictions_near=True) == [(mapkey.DASH, "Temporary speed restriction, place not exact")]
    assert len(words(restrictions=True, restrictions_near=True)) == 2


def test_a_dashed_line_is_cut_along_its_way():
    pytest.importorskip("PySide6")
    from tpt_qt.trackmap.network import dashes
    got = dashes([(0.0, 0.0), (10.0, 0.0), (10.0, 20.0)], 8.0, 4.0)
    assert got == [[(0.0, 0.0), (8.0, 0.0)], [(10.0, 2.0), (10.0, 10.0)], [(10.0, 14.0), (10.0, 20.0)]]
    assert dashes([(0.0, 0.0), (3.0, 0.0)], 8.0, 4.0) == [[(0.0, 0.0), (3.0, 0.0)]]
    assert dashes([(0.0, 0.0), (0.0, 0.0)], 8.0, 4.0) == [[(0.0, 0.0), (0.0, 0.0)]]
