"""Overlays laid on the shipped tracks (rstools.network.fit): TPS's points, placed only by mileage, matched onto
the track whose runs along the rails agree with TPS's distances, and line speeds drawn along the tracks."""
import math

import pytest

from rstools.network import fit, linespeed, paths, tps

NORTH = 10000.0


def _rail(lines):
    """A paths.Railway of lines given in BNG metres (each a list of points); lines meet where they share a point."""
    nodes, index, edges = [], {}, []
    for line in lines:
        ends = []
        for p in (line[0], line[-1]):
            if p not in index:
                index[p] = len(nodes)
                nodes.append(list(p))
            ends.append(index[p])
        edges.append([ends[0], ends[1], [v for p in line[1:-1] for v in p]])
    return paths.Railway({"nodes": nodes, "edges": edges}, lambda e, n: (e / 100.0, (NORTH - n) / 100.0))


def _mark(at, e, n, frac=0.5, of=1):
    return tps.Mark(float(at), float(e), float(n), frac, of)


def test_points_by_mileage_are_matched_to_the_track_whose_distances_agree():
    # the main line runs east along n=1000; a branch leaves it at e=1000 and curves away north-east. TPS's points of
    # the branch are put by mileage 60 m off, nearer the main line than the branch at first: only the branch's
    # runs along the rails agree with TPS's 250 m between them
    main = [(0.0, 1000.0), (1000.0, 1000.0), (3000.0, 1000.0)]
    branch = [(1000.0, 1000.0)] + [(1000.0 + 250 * i * math.cos(math.radians(10 * i)),
                                    1000.0 + 250 * i * math.sin(math.radians(10 * i))) for i in range(1, 6)]
    rail = _rail([main[:2], main[1:], branch])
    tracks = fit.Tracks(rail)
    true = [rail._at(2, s) for s in (2.5, 5.0, 7.5, 10.0)]          # (on the branch, 250 m apart)
    pts = [(p[0], p[1] + 0.6) for p in true]                          # (60 m south: towards the main line)
    got = fit.match(tracks, pts, [250.0, 500.0, 750.0, 1000.0], [0.5] * 4, [1] * 4, 100.0)
    assert all(o is not None and o.spot[0] == 2 for o in got)         # (each on the branch)
    assert all(math.dist(o.point, p) < 0.6 for o, p in zip(got, true))
    far = fit.match(tracks, [(5.0, -50.0)], [0.0], [0.5], [1], 100.0)  # (5 km from every track: not found)
    assert far == [None]


def test_line_speeds_are_drawn_along_the_track_through_a_curve_and_on_to_the_ends():
    curve = [(1000.0 + 2000 * math.sin(math.radians(a)), 1000.0 + 2000 * (1 - math.cos(math.radians(a))))
             for a in range(0, 41, 2)]
    rail = _rail([curve])
    length = paths.length([(e / 100, (NORTH - n) / 100) for e, n in curve]) * 100     # (about 1,396 m)
    run = (0.0, 700.0, length)
    ats = [100.0, 350.0, 600.0, 850.0, 1100.0]
    marks = []
    for at in ats:                                                    # (placed by mileage 20 m off, inside)
        e, n = rail._at(0, at / 100)
        marks.append(_mark(at, e * 100 - 10, NORTH - n * 100 + 17))
    chain = tps.Chain((1, 2, 3), run, 0, 0.0, 0.0, tuple(marks), sets=(0, 1), grades=(0, 25))
    model = tps.Model({}, [chain], [], [(97, ()), (145, ())])
    moved = fit.refit(model, rail, NORTH, 100.0)
    for m in moved.chains[0].marks:                                   # (each now on the track)
        assert rail.locate((m.east / 100, (NORTH - m.north) / 100), 1.0)[3] < 0.02
    pieces = linespeed.fitted(moved, NORTH, rail)
    laid = sum(math.hypot(p.x1 - p.x0, p.y1 - p.y0) for p in pieces) * 100
    assert laid == pytest.approx(length, abs=15)                      # (the whole of it, to both ends)
    for p in pieces:                                                  # (along the track, not across the curve)
        for x, y in ((p.x0, p.y0), (p.x1, p.y1), ((p.x0 + p.x1) / 2, (p.y0 + p.y1) / 2)):
            assert rail.locate((x, y), 1.0)[3] < 0.02
    near = linespeed.Lookup(pieces)
    first, last = rail._at(0, 2.0), rail._at(0, 12.0)
    assert near.nearest(*first).speeds == 0 and near.nearest(*last).speeds == 1     # (each edge's own figures)
    assert near.nearest(*last).grade == 25


def test_a_crossover_the_tracks_leave_out_is_drawn_between_the_two_tracks():
    up = [(0.0, 1000.0), (2000.0, 1000.0)]
    down = [(0.0, 1005.0), (2000.0, 1005.0)]
    rail = _rail([up, down])
    tracks = fit.Tracks(rail)
    a, b = (0, 9.8), (1, 10.2)                                        # (40 m apart along, 5 m across)
    got = fit.crossover(tracks, [a], [b], 0.4)
    assert got is not None and math.dist(*got) == pytest.approx(math.hypot(0.4, 0.05))
    assert fit.crossover(tracks, [(0, 5.0)], [(1, 15.0)], 0.4) is None              # (1 km apart: not one)


def test_electrified_lines_a_few_metres_off_are_drawn_on_the_tracks_beside_them():
    from rstools.network import overlays
    from rstools.network.linespeed import Piece
    up = [(0.0, 1000.0), (1000.0, 1000.0)]
    branch = [(1000.0, 1000.0), (1500.0, 1500.0)]
    rail = _rail([up, branch])
    y = (NORTH - 1004.0) / 100                                        # (OpenStreetMap's line: 4 m north of it)
    osm = [Piece(0.0, y, 6.0, y, -1, 0, 1, 750), Piece(6.0, y, 10.0, y, -1, 0, 0, 25000)]
    got = overlays.on_tracks(osm, rail)
    on_up = [p for p in got if p.y0 == p.y1 == (NORTH - 1000.0) / 100]
    assert on_up and len(on_up) == len(got)                           # (on the track; the branch has none)
    assert {(p.value, p.more) for p in on_up} == {(1, 750), (0, 25000)}
    third_rail = [p for p in on_up if p.value == 1]
    assert min(p.x0 for p in third_rail) == 0.0 and max(p.x1 for p in third_rail) == pytest.approx(6.0, abs=1.0)
