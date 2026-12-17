"""Network Rail's track model read from its shapefiles (rstools.network.shapefile, rstools.network.trackmodel): the
tracks with their ELR, track ID, owner and mileage, the mileages and infra, what changed, the review list moved onto
rebuilt tracks, and track a third party owns drawn faint. Made-up shapefiles only."""
import json
import os
import struct
import zipfile

import pytest

from rstools.network import review, shapefile, trackmodel, tracks


# ---------------------------------------------------------------------------------- writing made-up shapefiles
def _dbf(fields, rows):
    """A dBase III table: fields (name, kind C/F/D, width), rows of values."""
    head = 32 + 32 * len(fields) + 1
    size = 1 + sum(w for _n, _k, w in fields)
    out = bytearray(struct.pack("<BBBBIHH20x", 3, 125, 1, 1, len(rows), head, size))
    for name, kind, width in fields:
        out += struct.pack("<11sc4xBB14x", name.encode(), kind.encode(), width, 6 if kind == "F" else 0)
    out += b"\r"
    for r in rows:
        out += b" "
        for (_name, kind, width), v in zip(fields, r):
            text = "" if v is None else (f"{v}" if kind != "F" else f"{v:.6f}")
            out += (text.rjust(width) if kind == "F" else text.ljust(width)).encode("utf-8")[:width]
    out += b"\x1a"
    return bytes(out)


def _shp(shapes, kind):
    """Point (1) or polyline (3) records."""
    body = bytearray()
    for k, s in enumerate(shapes, 1):
        if kind == 1:
            rec = struct.pack("<i2d", 1, *s)
        else:
            parts = [s] if isinstance(s[0][0], (int, float)) else s
            pts = [p for part in parts for p in part]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            starts, n = [], 0
            for part in parts:
                starts.append(n)
                n += len(part)
            rec = struct.pack("<i4d2i", 3, min(xs), min(ys), max(xs), max(ys), len(parts), len(pts))
            rec += struct.pack(f"<{len(parts)}i", *starts) + b"".join(struct.pack("<2d", *p) for p in pts)
        body += struct.pack(">2i", k, len(rec) // 2) + rec
    head = struct.pack(">i20xi", 9994, (100 + len(body)) // 2) + struct.pack("<2i", 1000, kind) + bytes(64)
    return head + bytes(body)


def write_model(folder, links, nodes=(), elrs=(), posts=()):
    """links: (points, ELR, TRACK_ID, START, END, OWNER); nodes: ((e, n), valency); elrs: (points, ELR, START, END);
    posts: ((e, n), ELR, UNIT, VALUE)."""
    os.makedirs(folder, exist_ok=True)

    def put(name, kind, fields, shapes, rows):
        with open(os.path.join(folder, name + ".shp"), "wb") as fh:
            fh.write(_shp(shapes, kind))
        with open(os.path.join(folder, name + ".dbf"), "wb") as fh:
            fh.write(_dbf(fields, rows))
        with open(os.path.join(folder, name + ".cpg"), "w") as fh:
            fh.write("UTF-8")
    put("NWR_TrackCentreLines", 3, [("ASSET_ID", "C", 12), ("ELR", "C", 4), ("TRACK_ID", "C", 4), ("START", "F", 31),
                                    ("END", "F", 31), ("OWNER", "C", 100), ("EXTRACTED", "D", 8)],
        [lk[0] for lk in links], [(f"9001{k:06d}", *lk[1:], "20250210") for k, lk in enumerate(links)])
    put("NWR_TrackNodes", 1, [("ASSET_ID", "C", 12), ("VALENCY", "F", 31)], [n[0] for n in nodes],
        [(f"9002{k:06d}", n[1]) for k, n in enumerate(nodes)])
    put("NWR_ELRs", 3, [("ASSET_ID", "C", 12), ("ELR", "C", 4), ("START", "F", 31), ("END", "F", 31)],
        [e[0] for e in elrs], [(f"9003{k:06d}", *e[1:]) for k, e in enumerate(elrs)])
    put("NWR_Waymarks", 1, [("ASSET_ID", "C", 12), ("ELR", "C", 4), ("UNIT", "C", 1), ("VALUE", "F", 31)],
        [p[0] for p in posts], [(f"9004{k:06d}", *p[1:]) for k, p in enumerate(posts)])
    return folder


NR = "NETWORK RAIL:100%,THIRD PARTY:0%,UNCLASSIFIED:0%"
TP = "NETWORK RAIL:0%,THIRD PARTY:100%,UNCLASSIFIED:0%"


def _model(tmp_path):
    up = [(500000.0, 100000.0), (501000.0, 100000.0), (502000.0, 100000.0)]
    down = [(500000.0, 100020.0), (502000.0, 100020.0)]
    siding = [(501000.0, 100000.0), (501500.0, 99800.0)]
    return write_model(
        str(tmp_path / "model"),
        [(up, "ABC", "1100", 10.0, 11.0428, NR), (down, "ABC", "2100", 10.0, 11.0428, NR),
         (siding, "ABC", "3901", 10.1100, 10.1500, TP)],
        nodes=[((500000.0, 100000.0), 1), ((501000.0, 100000.0), 3), ((501500.0, 99800.0), 1)],
        elrs=[([(500000.0, 100002.0), (502000.0, 100002.0)], "ABC", 10.0, 11.0428)],
        posts=[((500000.0, 100003.0), "ABC", "M", 10.0), ((501000.0, 100003.0), "ABC", "M", 10.1100)])


def test_a_shapefile_is_read_from_a_folder_or_a_zip(tmp_path):
    folder = _model(tmp_path)
    rows = shapefile.read_all(folder, "NWR_TrackCentreLines")
    assert [r["TRACK_ID"] for r, _s in rows] == ["1100", "2100", "3901"]
    assert rows[0][0]["START"] == 10.0 and rows[0][0]["EXTRACTED"] == "20250210"
    assert rows[0][1] == [[(500000.0, 100000.0), (501000.0, 100000.0), (502000.0, 100000.0)]]
    assert shapefile.read_all(folder, "NWR_TrackNodes")[1] == ({"ASSET_ID": "9002000001", "VALENCY": 3.0},
                                                               [[(501000.0, 100000.0)]])
    z = tmp_path / "model.zip"
    with zipfile.ZipFile(z, "w") as zf:
        for name in os.listdir(folder):
            zf.write(os.path.join(folder, name), "20250210/" + name)
    assert shapefile.read_all(str(z), "NWR_Waymarks") == shapefile.read_all(folder, "NWR_Waymarks")
    with pytest.raises(shapefile.ShapefileError):
        shapefile.read_all(folder, "NWR_Gradients")
    with pytest.raises(shapefile.ShapefileError):
        shapefile.Source(str(tmp_path / "missing"))


def test_the_tracks_keep_their_elr_track_id_owner_and_mileage(tmp_path):
    src = shapefile.Source(_model(tmp_path))
    lines, tags, extracted = trackmodel.read_tracks(src)
    src.close()
    graph = tracks.pieces_of(lines, tags=tags)
    graph["model"] = extracted
    assert extracted == "20250210" and len(graph["info"]) == len(graph["edges"])
    words = sorted((tracks.track_words(t[1]), t[2]) for t in graph["info"])
    assert words == [("Both ways siding", 100), ("Down main", 0), ("Up main", 0), ("Up main", 0)]
    up = [(e, t) for e, t in zip(graph["edges"], graph["info"]) if t[1] == "1100"]
    assert sorted(round(t[3], 3) for _e, t in up) == [10.0, 10.622]                # the Up line cut at the siding
    path = tmp_path / "t.json.zst"
    tracks.write(graph, str(path))
    back = tracks.load(str(path))
    assert back["edges"] == graph["edges"] and back["model"] == "20250210"
    assert [(t[0], t[1], t[2]) for t in back["info"]] == [(t[0], t[1], t[2]) for t in graph["info"]]
    assert all(abs(a[3] - b[3]) < 1e-4 and abs(a[4] - b[4]) < 1e-4 for a, b in zip(back["info"], graph["info"]))
    assert "info" not in tracks.load(str(tmp_path / "missing.json.zst"))
    assert trackmodel.third_party(TP) == 100 and trackmodel.third_party("") == 0
    assert tracks.track_words("9999") == "" and tracks.track_words("3700") == "Both ways crossover"


def test_track_a_third_party_owns_is_drawn_faint_and_kept_with_its_edge(tmp_path):
    src = shapefile.Source(_model(tmp_path))
    lines, tags, _x = trackmodel.read_tracks(src)
    src.close()
    graph = tracks.pieces_of(lines, tags=tags)
    siding = next(k for k, t in enumerate(graph["info"]) if t[1] == "3901")
    empty = {"hidden": [], "faint": []}
    assert review.marks(graph, empty) == (set(), {siding})
    nodes, e = graph["nodes"], graph["edges"][siding]
    hide = {"hidden": [review.ends_of(nodes[e[0]], nodes[e[1]])], "faint": []}
    assert review.marks(graph, hide) == ({siding}, set())


def test_one_command_builds_the_tracks_mileage_and_infra_and_says_what_changed(tmp_path, monkeypatch, capsys):
    from rstools.network import infra, mileage
    files = {name: str(tmp_path / f"{name}.json.zst") for name in ("tracks", "mileage", "infra", "review")}
    monkeypatch.setattr(tracks, "TRACKS_FILE", files["tracks"])
    monkeypatch.setattr(mileage, "MILEAGE_FILE", files["mileage"])
    monkeypatch.setattr(infra, "INFRA_FILE", files["infra"])
    monkeypatch.setattr(review, "REVIEW_FILE", files["review"])
    def to_scratch(f, path):                        # (each file's load and write kept to its scratch copy)
        return lambda *a, **k: f(*a, **{**k, "path": path})
    for mod, name in ((tracks, "tracks"), (mileage, "mileage"), (infra, "infra"), (review, "review")):
        for fn in ("load", "write"):
            monkeypatch.setattr(mod, fn, to_scratch(getattr(mod, fn), files[name]))
    folder = _model(tmp_path)
    assert trackmodel.main([folder, "--report"]) == 0
    out = capsys.readouterr().out
    assert "Tracks: 0 -> 4 pieces" in out and "a third party owns 50% or more of 0.5 km" in out
    assert not os.path.exists(files["tracks"])
    assert trackmodel.main([folder]) == 0
    assert "Now run, in order:" in capsys.readouterr().out
    assert len(tracks.load()["info"]) == 4
    assert [line[0] for line in mileage.load()] == ["ABC"]
    got = infra.load()
    assert len(got["ends"]) == 2 and got["points"] == [[501000, 100000, 3]] and len(got["posts"]) == 2
    assert trackmodel.main([]) == 2


def test_the_review_list_moves_onto_rebuilt_tracks():
    old = {"nodes": [[0, 0], [1000, 0], [1000, 500]],
           "edges": [[0, 1, [500, 0]], [1, 2, []]]}
    new = {"nodes": [[0, 0], [600, 1], [1020, 0], [1000, 500]],            # the first track cut in two, a little on
           "edges": [[0, 1, []], [1, 2, []], [1, 3, []]]}
    data = {"hidden": [review.ends_of([0, 0], [1000, 0])], "faint": [review.ends_of([1000, 0], [1000, 500])]}
    moved, lost = review.rematch(old, new, data)
    assert sorted(moved["hidden"]) == [review.ends_of([0, 0], [600, 1]), review.ends_of([600, 1], [1020, 0])]
    assert lost == [f"faint {data['faint'][0]}: no new track lies along it"]
    assert review.rematch(new, new, {"hidden": moved["hidden"], "faint": []}) == (
        {"hidden": moved["hidden"], "faint": []}, [])
    json.dumps(moved)


def _two_track(up_falling=True):
    """Two tracks 4 m apart running east, mileage rising eastwards: the north one Down, the south one Up (Up is
    falling mileage, west), as a Railway in network units (y down)."""
    from rstools.network import paths
    graph = {"nodes": [[0, 10], [1000, 10], [0, 6], [1000, 6]],
             "edges": [[0, 1, []], [2, 3, []]],
             "info": [("ABC", "1100" if up_falling else "2100", 0, 10.0, 10.62),
                      ("ABC", "2100" if up_falling else "1100", 0, 10.0, 10.62)]}
    return paths.Railway(graph, lambda e, n: (e / 100.0, (100 - n) / 100.0))


def test_each_lines_up_is_learned_from_its_signals_and_trains_and_signals_keep_to_their_way():
    from rstools.network import updown
    rail = _two_track()
    west, east = (-1.0, 0.0), (1.0, 0.0)
    south, north = (5.0, 0.9), (5.0, 0.94)                         # (on the Up track, on the Down track)
    signals = [(south, west)] * 9 + [(north, east)] * 3 + [(north, west)]
    assert updown.learn(rail, signals) == {"ABC": True}            # (12 of 13 agree)
    assert updown.learn(rail, signals[:8]) == {}                   # (too few)
    up = {"ABC": True}
    assert updown.order(rail, up, [north, south], west) == [south, north]   # (going west is Up: the Up track)
    assert updown.order(rail, up, [north, south], east) == [north, south]
    assert updown.order(rail, {}, [north, south], west) == [north, south]  # (Up not known: as they come)
    moved = updown.on_own_track(rail, up, north, west, 0.15)       # (an Up signal on the Down track: moved over)
    assert abs(moved[0] - 5.0) < 1e-9 and abs(moved[1] - 0.9) < 1e-9
    assert updown.on_own_track(rail, up, south, west, 0.15) == south
    assert updown.on_own_track(rail, up, north, west, 0.01) == north   # (nothing of its way within reach)
    flipped = _two_track(up_falling=False)                         # (a line whose Up is rising mileage)
    assert updown.learn(flipped, [(north, east)] * 10) == {"ABC": False}   # (its Up track, the north one, run east)



def test_audit5_the_layer_size_limit_is_in_limits(tmp_path, monkeypatch):
    """RW-11: a track model layer is refused over TRACK_MODEL_PART_MAX_BYTES in rstools/limits.py."""
    from rstools import limits
    folder = _model(tmp_path)
    monkeypatch.setattr(limits, "_cache", {**limits.DEFAULTS, "TRACK_MODEL_PART_MAX_BYTES": 10})
    with pytest.raises(shapefile.ShapefileError, match="larger than"):
        shapefile.read_all(folder, "NWR_TrackCentreLines")


def test_audit5_fuzz_a_damaged_shapefile_gives_the_readers_own_error(tmp_path, monkeypatch):
    """Audit 5 fuzz, shapefile: damaged .shp, .dbf, .cpg or zip gives ShapefileError; a huge row count never hangs."""
    import threading
    folder = _model(tmp_path)
    line = "NWR_TrackCentreLines"

    def damaged(ext, change):
        path = os.path.join(folder, line + ext)
        with open(path, "rb") as fh:
            good = fh.read()
        with open(path, "wb") as fh:
            fh.write(change(good))
        try:
            return shapefile.read_all(folder, line)
        finally:
            with open(path, "wb") as fh:
                fh.write(good)

    # a row count of 0xFFFFFFFF: only the rows the file holds (the guard is far over the 0.01 s it takes)
    done = []
    worker = threading.Thread(target=lambda: done.append(damaged(".dbf", lambda d: d[:4] + b"\xff" * 4 + d[8:])),
                              daemon=True)
    worker.start()
    worker.join(120)
    assert done and [r["TRACK_ID"] for r, _s in done[0]] == ["1100", "2100", "3901", ""]    # (and its end mark)
    for ext, change in ((".shp", lambda d: d[:100 + 8 + 4 + 36] + struct.pack("<2i", 2 ** 31 - 1, 2) + d[100 + 52:]),
                        (".shp", lambda d: d[:104] + struct.pack(">i", -4) + d[108:]),      # a length below 0
                        (".shp", lambda d: d[:100] + struct.pack(">2i", 1, 6) + struct.pack("<i", 1) + bytes(8)),
                        (".dbf", lambda d: d[:32] + "NAMÉ".encode("utf-8") + d[37:]),       # a name not ASCII
                        (".dbf", lambda d: d[:40])):                                        # cut in its fields
        with pytest.raises(shapefile.ShapefileError):
            damaged(ext, change)
    assert damaged(".cpg", lambda d: b"utf\0-8")[0][0]["TRACK_ID"] == "1100"           # read as latin-1
    bad = tmp_path / "not a zip.zip"
    bad.write_bytes(b"PK\x03\x04 not a zip")
    with pytest.raises(shapefile.ShapefileError, match="could not be read as a track model zip"):
        shapefile.Source(str(bad))
    z = tmp_path / "model.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in os.listdir(folder):
            zf.write(os.path.join(folder, name), name)
    monkeypatch.setattr(shapefile, "_most", lambda: 10)
    with pytest.raises(shapefile.ShapefileError, match="unrealistic size") as refused:
        shapefile.Source(str(z))
    os.remove(z)                                        # closed when refused: Windows lets it go at once
    assert refused.value
