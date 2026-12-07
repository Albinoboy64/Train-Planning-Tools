"""Network Rail's TPS network model (rstools.network.tps) and Live putting trains on their booked platform and line
(rstools.livefeed.position): all synthetic, apart from one check of the shipped file."""
import io
import math
import tarfile
import xml.etree.ElementTree as ET

import pytest

from rstools import limits
from rstools.network import paths, tps


def _xml() -> bytes:
    """A four-track station (TESTS) running north to south, with a timing point either side. In TPS's plan y runs
    down the page, so a Down train (southbound) runs +y and its left is +x: platform 4 (Down Slow) is on the left
    of a Down train, platform 1 (Up Fast) on its right."""
    lines = [("1", "UF"), ("2", "DF"), ("3", "US"), ("4", "DS"), ("5", "Not set")]
    nodes, tracks, n = [], [], 0
    for k, (plat, x, down) in enumerate([("1", 0, False), ("2", 12, True), ("3", 24, False), ("4", 36, True)]):
        nodes += [(n + 1, x, 0), (n + 2, x, 10)]
        a, b = (n + 1, n + 2) if down else (n + 2, n + 1)
        tracks.append(f'<track name="X" longname="{plat}" salinecode="{k + 1}" roplinecode="0" directed="true">'
                      f'<way><point lineid="0" nodeid="{a}"/><point lineid="0" nodeid="{b}"/></way></track>')
        n += 2
    nodes += [(91, 18, -100), (92, 18, -90), (93, 18, 100), (94, 18, 110)]
    out = ['<?xml version="1.0" encoding="iso-8859-1" standalone="yes"?>', "<tps_data>",
           '<version main="4" sub="13"><property name="P_X"></property></version>']
    out += [f'<salinecodedesc id="{i}" text="{t}" lastmodified=""/>' for i, t in lines]
    out += ['<roplinecodedesc id="0" text="Not set"/>', '<roplinecodedesc id="7" text="ML"/>']
    out += [f'<node businessnumber="{i}" netx="{x}.0" nety="{y}.0" name=""><point lineid="0" nodeid="{i}"/></node>'
            for i, x, y in nodes]
    out += ['<station abbrev="TESTS" stanox="1">' + "".join(tracks) + "</station>",
            '<station abbrev="TESTN"><track longname="ML" salinecode="5" roplinecode="7"><way><point nodeid="91"/>'
            '<point nodeid="92"/></way></track></station>',
            '<station abbrev="TESTSS"><track longname="ML" salinecode="0" roplinecode="7"><way><point nodeid="93"/>'
            '<point nodeid="94"/></way></track></station>',
            '<station abbrev="- - -"><track longname="1"><way><point nodeid="1"/><point nodeid="2"/></way></track>'
            "</station>",
            '<station abbrev="TESTONE"><track longname="1"><way><point nodeid="1"/></way></track>'
            '<track longname="2"/></station>',
            "</tps_data>"]
    return "\n".join(out).encode("latin-1")


def test_each_timing_points_tracks_are_read_from_the_tps_xml():
    got = tps.read(io.BytesIO(_xml()))
    assert sorted(got) == ["TESTN", "TESTS", "TESTSS"]                # (no name, or no run of two points: left out)
    assert [(t.platform, t.line) for t in got["TESTS"]] == [("1", "UF"), ("2", "DF"), ("3", "US"), ("4", "DS")]
    one = got["TESTS"][3]
    assert (one.vx, one.vy, one.mx, one.my) == (0.0, 1.0, 36.0, 5.0)  # platform 4 runs down the page
    assert got["TESTN"][0].line == "ML"                                # (the ROP code's line where the SA's is not set)


def test_the_booked_track_is_found_across_the_railway_the_way_the_train_runs():
    data = tps.read(io.BytesIO(_xml()))

    def across(**kw):
        return tps.booked("TESTS", data=data, **kw)
    down, up = {"before": "TESTN", "after": "TESTSS"}, {"before": "TESTSS", "after": "TESTN"}
    assert across(platform="4", **down) == (0.0, 4)                    # Down Slow: the far left of a Down train
    assert across(platform="1", **down) == (1.0, 4)
    assert across(platform="2", **down) == (pytest.approx(2 / 3), 4)
    assert across(platform="1", **up) == (0.0, 4)                      # Up Fast: the far left of an Up train
    assert across(platform="1", after="TESTN") == (0.0, 4)             # (from the start of its journey)
    # a timetable's line (SL) is the Down Slow (DS) for a Down train and the Up Slow (US) for an Up one
    assert across(line="SL", **down) == (0.0, 4)
    assert across(line="SL", **up) == (pytest.approx(2 / 3), 4)
    assert across(line="DF", **up) == (pytest.approx(1 / 3), 4)        # (its own name: run against its way)
    assert across(platform="9", line="", **down) is None               # not a platform TPS has
    assert across(platform="4") is None                                # which way it runs is not known
    assert tps.booked("NOWHERE", "1", "", "TESTN", "TESTSS", data) is None


def test_the_builder_reads_the_tar_bz2_network_rail_serves_and_its_guards(tmp_path):
    xml = _xml()

    def tar(name, parts):
        path = tmp_path / name
        with tarfile.open(path, "w:bz2") as t:
            for member, body in parts:
                info = tarfile.TarInfo(member)
                info.size = len(body)
                t.addfile(info, io.BytesIO(body))
        return str(path)
    assert tps.from_file(tar("TPS_Data.tar.bz2", [("XML_p.xml", xml)])) == tps.read(io.BytesIO(xml))
    plain = tmp_path / "XML_p.xml"
    plain.write_bytes(xml)
    assert tps.from_file(str(plain)) == tps.read(io.BytesIO(xml))
    with pytest.raises(ValueError, match="one XML file"):
        tps.from_file(tar("two.tar.bz2", [("a.xml", xml), ("b.xml", xml)]))
    bad = xml.replace(b"<tps_data>", b'<!DOCTYPE t [<!ENTITY e "x">]><tps_data>', 1)
    with pytest.raises(ET.ParseError, match="DOCTYPE"):
        tps.from_file(tar("doctype.tar.bz2", [("XML_p.xml", bad)]))
    limits.use({"TPS_MAX_BYTES": 1000})
    try:
        with pytest.raises(ValueError, match="larger than"):
            tps.from_file(tar("big.tar.bz2", [("XML_p.xml", xml)]))
        with pytest.raises(ValueError, match="larger than"):              # (a member's stated size is not trusted)
            tps.read(tps._Capped(b"", io.BytesIO(xml), 1000, "XML_p.xml"))
    finally:
        limits.reload()


def test_the_shipped_file_is_written_the_same_each_time_and_read_with_its_guards(tmp_path):
    data = tps.read(io.BytesIO(_xml()))
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    a, b = str(tmp_path / "a" / "tps.json.gz"), str(tmp_path / "b" / "tps.json.gz")
    tps.write(data, a)
    tps.write(data, b)
    assert (tmp_path / "a" / "tps.json.gz").read_bytes() == (tmp_path / "b" / "tps.json.gz").read_bytes()
    assert tps.load(a) == data
    assert tps.load(str(tmp_path / "missing.json.gz")) == {}
    shipped = tps.load()
    assert len(shipped) > 10000                                         # (every timing point TPS has tracks for)
    assert tps.booked("ECROYDN", "6", "", "NORWDJ", "SCROYDN") == (0.0, 6)    # East Croydon's Down Slow


def test_the_lines_across_a_place_and_a_way_kept_to_its_own_track():
    graph: dict = {"nodes": [[0, 0], [10, 0], [0, 0.04], [10, 0.04], [0, 0.08], [10, 0.08], [0, 5], [10, 5]],
             "edges": [[0, 1, []], [2, 3, []], [4, 5, []], [6, 7, []]]}
    rail = paths.Railway(graph, lambda e, n: (e, n))
    east = (1.0, 0.0)
    assert rail.across((5, 0.04), east, 0.2) == [(5, 0), (5, 0.04), (5, 0.08)]     # from the left (north, y down)
    assert rail.across((5, 0.04), (-1.0, 0.0), 0.2) == [(5, 0.08), (5, 0.04), (5, 0)]
    assert rail.heading(1, 2.0) == (1.0, 0.0)
    assert len(rail.nearby((5, 0.04), paths.REACH, paths.SAME_LINE)) == 1 and len(rail.nearby((5, 0.04))) == 3
    way = rail.way((2, 0.04), (8, 0.04), exact=True)
    assert way is not None and all(p[1] == pytest.approx(0.04) for p in way)
    from rstools.livefeed.position import _railway_at
    lines = rail.across((5, 0.04), east, 6.0)                             # (the track 5 km away is not this railway's)
    assert len(lines) == 4 and _railway_at(lines, (5, 0.04)) == lines[:3]


def test_live_trains_stand_at_their_platform_and_run_between_their_booked_tracks():
    from rstools.livefeed import position, schedule
    places = {"TESTA": (0.0, 0.0), "TESTJ": (50.0, 0.0), "TESTB": (100.0, 0.0)}
    asked = []

    def way(a, b, exact=False):
        asked.append((a, b, exact))
        return [a, ((a[0] + b[0]) / 2, 10.0), b]

    def track(tip, platform, line, before, after):
        x, _y = places[tip]
        return (x, 1.0) if (platform or line) else None
    calls = [{"location_type": "LO", "tiploc_code": "TESTA", "departure": "0800", "platform": "2", "line": "FL"},
             {"location_type": "LI", "tiploc_code": "TESTJ", "pass": "0805H", "line": "FL"},
             {"location_type": "LT", "tiploc_code": "TESTB", "arrival": "0812"}]
    plan = schedule.day_plans([{"JsonScheduleV1": {
        "CIF_train_uid": "A1", "CIF_stp_indicator": "P", "schedule_start_date": "2020-01-01",
        "schedule_end_date": "2099-12-31", "schedule_days_runs": "1111111", "atoc_code": "SN",
        "schedule_segment": {"signalling_id": "1A23", "schedule_location": calls}}}],
        __import__("datetime").date(2026, 12, 7))[0]
    pos = position.Positioner(places.get, way, track)
    h = 8 * 3600
    first = pos.fix(plan, h - 60)
    assert first is not None and (first.x, first.y) == (0.0, 0.0) and pos.wanted_spots    # (until it is found)
    pos.warm(1.0)
    first = pos.fix(plan, h - 60)
    assert first is not None and first.standing and (first.x, first.y) == (0.0, 1.0)      # at its platform
    assert pos.fix(plan, h + 165) is not None and pos.wanted_spots and not pos.wanted   # (TESTJ's track first)
    pos.warm(1.0)
    assert pos.fix(plan, h + 165) is not None and pos.wanted
    pos.warm(1.0)
    assert asked == [((0.0, 1.0), (50.0, 1.0), True)]                    # from its platform along its line
    bent = pos.fix(plan, h + 165)
    assert bent is not None and bent.y == pytest.approx(10.0)
    pos.fix(plan, h + 9 * 60)                                          # (the last call has no platform or line)
    pos.warm(1.0)
    pos.fix(plan, h + 9 * 60)
    pos.warm(1.0)
    assert ((50.0, 1.0), (100.0, 0.0), False) in asked
    end = pos.fix(plan, h + 12 * 60 + 30)
    assert end is not None and end.standing and (end.x, end.y) == (100.0, 0.0)


def test_a_train_is_put_on_east_croydons_platform_by_the_shipped_tps_and_tracks():
    from rstools.livefeed import position
    from rstools.network import model
    net = model.railway_only()
    track = position.track_finder(net)
    assert track is not None
    six, one = track("ECROYDN", "6", "", "NORWDJ", "SCROYDN"), track("ECROYDN", "1", "", "NORWDJ", "SCROYDN")
    assert six is not None and one is not None
    assert six[0] > one[0] and 0.3 < math.dist(six, one) < 0.8         # platform 6 is 30 to 80 m east of platform 1
    assert track("ECROYDN", "99", "", "NORWDJ", "SCROYDN") is None
