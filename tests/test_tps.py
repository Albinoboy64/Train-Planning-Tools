"""Network Rail's TPS network model (rstools.network.tps) and Live putting trains on their booked platform and line
(rstools.livefeed.position): all synthetic, apart from one check of the shipped file."""
import io
import math
import tarfile
import xml.etree.ElementTree as ET
from types import SimpleNamespace

import pytest

from rstools import limits
from rstools.network import paths, tps


class _Miles:
    """Mileages that put every ELR due north from (530000, 180000), a mile a mile."""

    def place(self, elr, miles, slack=0.05):
        return (530000.0, 180000.0 + miles * tps.MILE) if elr == "TST1" else None


def _xml() -> bytes:
    """A four-track station (TESTS) running north to south, with a timing point either side. In TPS's plan y runs
    down the page, so a Down train (southbound) runs +y and its left is +x: platform 4 (Down Slow) is on the left
    of a Down train, platform 1 (Up Fast) on its right. The Down Fast runs on from TESTN through platform 2 to
    TESTSS (2,030 m, signalled southbound); the other platforms are short tracks of their own."""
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
    out += ['<kmregionmasterdesc id="0" text="---" vanillatext="---"/>',
            '<kmregionmasterdesc id="5" text="" vanillatext="TST1"/>']
    out += [f'<node businessnumber="{i}" netx="{x}.0" nety="{y}.0" kmregionid="5" kmvalue="{1000 + y * 10}" '
            f'name=""><point lineid="0" nodeid="{i}"/></node>' for i, x, y in nodes]

    def directed(tag, a, b, extra="", inner=""):
        return (f'<{tag} {extra}><directed><start><point lineid="0" nodeid="{a}"/></start><end><point lineid="0" '
                f'nodeid="{b}"/></end></directed>{inner}</{tag}>')
    emu = '<velocityprofile profileid="17" vmax="80"/><velocityprofile profileid="16" vmax="145"/>'
    for a, b, metres, kmh, inner in [(91, 92, 10, 1, ""), (92, 3, 1000, 97, emu), (3, 4, 10, 64, ""),
                                     (4, 93, 1000, '97" gradient="-40.0', ""), (93, 94, 10, 8, ""), (1, 2, 10, 64, ""),
                                     (5, 6, 10, 64, ""), (7, 8, 10, 64, "")]:
        out += [directed("edge", a, b, f'length="{metres}" vmax="{kmh}"', inner),
                directed("edge", b, a, f'length="{metres}" vmax="{kmh}"')]
    out += [directed("signal", 92, 3, 'name="SIG: T1"'), directed("signal", 3, 4, 'name="SIG : T 2"'),
            directed("signal", 5, 6, 'name="POINTS: 1740A"')]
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


def _model() -> tps.Model:
    return tps.read(io.BytesIO(_xml()), mileages=_Miles())


def test_each_timing_points_tracks_are_read_from_the_tps_xml():
    got = _model().tracks
    assert sorted(got) == ["TESTN", "TESTS", "TESTSS"]                # (no name, or no run of two points: left out)
    assert [(t.platform, t.line) for t in got["TESTS"]] == [("1", "UF"), ("2", "DF"), ("3", "US"), ("4", "DS")]
    one = got["TESTS"][3]
    assert (one.vx, one.vy, one.mx, one.my) == (0.0, 1.0, 36.0, 5.0)  # platform 4 runs down the page
    assert got["TESTN"][0].line == "ML"                                # (the ROP code's line where the SA's is not set)


def test_the_stretches_between_points_with_their_signals_and_their_middles_on_the_map():
    model = _model()
    main = max(model.chains, key=lambda c: c.run[-1])
    assert main.run == (0, 10, 1010, 1020, 2020, 2030) and main.way == 1          # signalled first to last only
    assert main.speeds == (0.0, 145.0, 64.0, 97.0, 0.0)   # km/h: an EMU's where TPS has one; 1 and 8 are 'not set'

    assert (main.h0, main.h1) == (90.0, 90.0)                                      # (down the page)
    assert [m.at for m in main.marks] == [round(x) for x in tps._mark_places(2030)]  # one every 250 m or so
    assert tps._mark_places(2030)[0] == tps.MARK_END and len(main.marks) == 8
    assert main.marks[0] == tps.Mark(60, 530000, 180145, 0.5, 1)        # 145 m along TST1, the only track there
    assert tps._mark_places(300) == [150.0] and tps._mark_places(100) == []
    assert len(model.chains) == 4 and all(not c.marks for c in model.chains if c is not main)   # (short ones)
    two = next(t for t in model.tracks["TESTS"] if t.platform == "2")
    assert [main.nodes.index(n) for n in two.nodes] == [2, 3]          # its track's points, in the shipped numbering


def test_the_booked_track_is_found_across_the_railway_the_way_the_train_runs():
    data = _model().tracks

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
    assert across(**down) is None                                      # no platform or line: two tracks go its way
    assert tps.booked("TESTN", after="TESTS", data=data) == (0.5, 1)   # ... but one track is the one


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
    want = _model()
    assert tps.from_file(tar("TPS_Data.tar.bz2", [("XML_p.xml", xml)]), _Miles()) == want
    plain = tmp_path / "XML_p.xml"
    plain.write_bytes(xml)
    assert tps.from_file(str(plain), _Miles()) == want
    with pytest.raises(ValueError, match="one XML file"):
        tps.from_file(tar("two.tar.bz2", [("a.xml", xml), ("b.xml", xml)]))
    bad = xml.replace(b"<tps_data>", b'<!DOCTYPE t [<!ENTITY e "x">]><tps_data>', 1)
    with pytest.raises(ET.ParseError, match="DOCTYPE"):
        tps.from_file(tar("doctype.tar.bz2", [("XML_p.xml", bad)]))
    limits.use({"TPS_MAX_BYTES": 1000})
    try:
        with pytest.raises(ValueError, match="larger than"):
            tps.from_file(tar("big.tar.bz2", [("XML_p.xml", xml)]))
        with pytest.raises(ET.ParseError, match="larger than"):           # (a member's stated size is not trusted)
            tps.read(io.BytesIO(xml))
    finally:
        limits.reload()


def test_the_shipped_file_is_written_the_same_each_time_and_read_with_its_guards(tmp_path):
    data = _model()
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    a, b = str(tmp_path / "a" / "tps.json.zst"), str(tmp_path / "b" / "tps.json.zst")
    tps.write(data, a)
    tps.write(data, b)
    assert (tmp_path / "a" / "tps.json.zst").read_bytes() == (tmp_path / "b" / "tps.json.zst").read_bytes()
    assert tps.load_model(a) == data and tps.load(a) == data.tracks
    assert tps.load(str(tmp_path / "missing.json.gz")) == {}
    shipped = tps.load_model()
    assert len(shipped.tracks) > 10000 and len(shipped.chains) > 30000  # (every timing point TPS has tracks for)
    assert sum(len(c.marks) for c in shipped.chains) > 100000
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
    assert bent is not None and 5.0 < bent.y < 10.0                      # (picking up speed: short of the bend)
    pos.fix(plan, h + 9 * 60)                                          # (the last call has no platform or line)
    pos.warm(1.0)
    pos.fix(plan, h + 9 * 60)
    pos.warm(1.0)
    assert ((50.0, 1.0), (100.0, 0.0), False) in asked
    end = pos.fix(plan, h + 12 * 60 + 30)
    assert end is not None and end.standing and (end.x, end.y) == (100.0, 0.0)


def test_a_route_through_tps_keeps_to_its_signals_and_its_line():
    def chain(a, b, length, way=0, h0=90.0, h1=90.0, marks=()):
        return tps.Chain((a, b), (0.0, length), way, h0, h1, marks)
    mid = tps.Mark(550, 530000, 180000, 0.25, 4)
    start = tps.Booked(tps.Track("1", "", 0, 1, 0, 0, (0, 1)), True, 0.5, 1)
    goal = tps.Booked(tps.Track("1", "", 0, 1, 0, 10, (4, 5)), True, 0.5, 1)

    def via(main_way):              # a straight stretch (1,000 m) beside a way round that turns off (1,100 m)
        chains = [chain(0, 1, 100), chain(1, 4, 1000, main_way), chain(1, 4, 1100, 0, 135.0, 45.0, (mid,)),
                  chain(4, 5, 100)]
        router = tps.Router(tps.Model({"A": [start.track], "B": [goal.track]}, chains))
        steps = router.route(start, goal, 1e9)
        assert steps is not None and steps[0].chain == 0 and steps[-1].chain == 3
        return steps, router
    steps, router = via(0)
    assert [s.chain for s in steps[1:-1]] == [1]                       # straight on, not turning off
    steps, router = via(2)                                             # (straight on is signalled the other way)
    assert [s.chain for s in steps[1:-1]] == [2] and router.marks(steps) == [mid]   # (550 m along the route)
    assert tps.length(steps) == 1100
    back = tps.Step(2, False, 1100, 0)
    assert router.marks([back]) == [tps.Mark(550, 530000, 180000, 0.75, 4)]    # (looking the other way)
    assert router.route(start, goal, 500) is None                      # (not within reach)
    model = _model()
    on = tps.Router(model)
    a = tps.pick("TESTN", "", "ML", "", "TESTS", model.tracks)
    b = tps.pick("TESTS", "2", "", "TESTN", "TESTSS", model.tracks)
    assert a is not None and b is not None
    main = max(range(len(model.chains)), key=lambda k: model.chains[k].run[-1])
    assert on.route(a, b, 5000) == [tps.Step(main, True, 10, 1010)]    # along the same stretch: straight on


def test_a_route_never_reverses_through_points_from_one_leg_onto_the_other():
    def chain(a, b, h):
        return tps.Chain((a, b), (0.0, 500.0), 0, h, h)
    # points at 1: leg 1-2 heads 80 degrees, leg 1-4 heads 100; the line from 0 runs into them at 90
    chains = [chain(1, 2, 80.0), chain(2, 3, 80.0), chain(1, 4, 100.0), chain(4, 5, 100.0), chain(0, 1, 90.0)]
    back = tps.Booked(tps.Track("1", "", 0, 0, 0, 0, (3, 2)), True, 0.5, 1)    # coming back along leg 1-2
    ahead = tps.Booked(tps.Track("1", "", 0, 0, 0, 0, (0, 1)), True, 0.5, 1)   # running into the points
    goal = tps.Booked(tps.Track("1", "", 0, 0, 0, 0, (4, 5)), True, 0.5, 1)
    router = tps.Router(tps.Model({"A": [back.track, ahead.track], "B": [goal.track]}, chains))
    assert router.route(back, goal, 1e9) is None                       # (a 160 degree turn at the points)
    steps = router.route(ahead, goal, 1e9)
    assert steps is not None and [s.chain for s in steps] == [4, 2, 3]
    assert tps._turn(260.0, 100.0) == math.inf and tps._turn(90.0, 100.0) == 0.0
    assert tps._turn(90.0, 140.0) == tps.TURN


def test_live_legs_follow_tps_and_fall_back_where_it_cannot():
    from rstools.livefeed import position, schedule
    places = {"TESTA": (0.0, 0.0), "TESTB": (100.0, 0.0)}
    asked = []

    def way(a, b, exact=False):
        asked.append(("way", a, b, exact))
        return [a, b]

    def track(tip, platform, line, before, after):
        return (places[tip][0], 1.0)

    def leg(ka, kb, pa, pb):
        asked.append(("leg", ka[0], kb[0]))
        return [pa, (50.0, 20.0), pb] if ka[2] == "FL" else None
    calls = [{"location_type": "LO", "tiploc_code": "TESTA", "departure": "0800", "line": "FL"},
             {"location_type": "LT", "tiploc_code": "TESTB", "arrival": "0810"}]
    plan = schedule.day_plans([{"JsonScheduleV1": {
        "CIF_train_uid": "A1", "CIF_stp_indicator": "P", "schedule_start_date": "2020-01-01",
        "schedule_end_date": "2099-12-31", "schedule_days_runs": "1111111", "atoc_code": "SN",
        "schedule_segment": {"signalling_id": "1A23", "schedule_location": calls}}}],
        __import__("datetime").date(2026, 12, 7))[0]
    pos = position.Positioner(places.get, way, track, leg)
    for _ in range(3):
        pos.fix(plan, 8 * 3600 + 300)
        pos.warm(1.0)
    assert asked == [("leg", "TESTA", "TESTB")]                        # TPS's way: no other way asked for
    got = pos.fix(plan, 8 * 3600 + 300)
    assert got is not None and got.y == pytest.approx(20.0, abs=0.5)  # about half way: at the bend TPS's way has
    plan.calls[0].line = "SL"                                          # (a line TPS's leg does not know)
    pos2 = position.Positioner(places.get, way, track, leg)
    for _ in range(3):
        pos2.fix(plan, 8 * 3600 + 300)
        pos2.warm(1.0)
    assert asked[-1] == ("way", (0.0, 1.0), (100.0, 1.0), True)        # kept to its tracks instead


def test_a_train_is_put_on_its_platform_and_line_by_the_shipped_tps_and_tracks():
    from rstools.livefeed import position
    from rstools.livefeed.position import _along
    from rstools.network import model
    net = model.railway_only()
    placer = position.placer_for(net)
    assert placer is not None
    track, leg = placer.track, placer.leg
    six, one = track("ECROYDN", "6", "", "NORWDJ", "SCROYDN"), track("ECROYDN", "1", "", "NORWDJ", "SCROYDN")
    assert six is not None and one is not None
    assert six[0] > one[0] and 0.3 < math.dist(six, one) < 0.8         # platform 6 is 30 to 80 m east of platform 1
    assert track("ECROYDN", "99", "", "NORWDJ", "SCROYDN") is None
    ways = {}
    for line in ("SL", "FL"):                    # South Croydon to Purley Oaks: the slow and fast lines kept apart
        ka, kb = ("SCROYDN", "", line, "ECROYDN", "PURLEYO"), ("PURLEYO", "", line, "SCROYDN", "PURLEY")
        pa, pb = track(*ka), track(*kb)
        assert pa is not None and pb is not None
        ways[line] = leg(ka, kb, pa, pb)
        assert ways[line] is not None
    apart = [math.dist(_along(ways["SL"], f)[:2], _along(ways["FL"], f)[:2]) for f in (0.2, 0.4, 0.6, 0.8)]
    assert min(apart) > 0.05                                            # (over 5 m apart all the way)


def test_a_mileage_on_an_elr_is_placed_on_its_line():
    from rstools.network import mileage
    miles = mileage.Mileages([("TST1", [(0.0, 0.0, 0.0), (1000.0, 0.0, 1.0), (1000.0, 500.0, 1.5)])])
    assert miles.place("TST1", 0.5) == (500.0, 0.0) and miles.place("TST1", 1.25) == (1000.0, 250.0)
    assert miles.place("TST1", 1.52) == (1000.0, 500.0)                # (just past its end)
    assert miles.place("TST1", 2.0) is None and miles.place("NONE", 0.5) is None


def test_signals_with_their_place_the_way_trains_pass_and_their_track():
    signals = {sg.name: sg for sg in _model().signals}
    assert sorted(signals) == ["T1", "T2"]                             # (points and the like are not signals)
    t2 = signals["T2"]                                                 # on platform 2, passed southbound in the plan
    assert (t2.east, t2.north) == (530000, round(180000 + 1050 / tps.MILE * tps.MILE))
    assert t2.heading == 90.0                                          # its mileage rises northward on the map
    assert (t2.frac, t2.of) == (pytest.approx(2 / 3, abs=1e-3), 4)
    assert (signals["T1"].frac, signals["T1"].of) == (0.5, 1)
    assert tps.plate("T273") == ("T", 273, "") and tps.plate("0273") == ("", 273, "") and tps.plate("1069A")[2] == "A"
    assert tps.plate("COUT") is None and tps.plate("") is None


def test_each_berth_is_matched_to_the_signal_it_is_named_after():
    def sig(name, east, north):
        return tps.Signal(name, east, north, 90.0, 0.5, 2)
    here, far = sig("T273", 530000, 180000), sig("T273", 580000, 180000)
    others = [sig("T275", 530500, 180000), sig("D275", 530400, 180000), sig("T999", 531000, 180000),
              sig("T888", 530200, 180000), sig("D888", 530300, 180000)]
    known = {("TB", "0273"): (530100.0, 180000.0), ("TB", "0275"): (530500.0, 180100.0),
             ("TB", "T999"): (531000.0, 180000.0), ("ZZ", "0273"): (580000.0, 180000.0)}
    berths = tps.BerthSignals([here, far] + others, known)
    assert berths.find("TB", "0273") is here and berths.find("ZZ", "0273") is far    # the one near its SMART place
    assert berths.prefixes["TB"] == {"T"}                              # (learned from berths with one signal near)
    assert berths.find("TB", "0275").name == "T275"                    # two of its number near: its area's letters
    assert berths.find("TB", "0888").name == "T888"                    # not in SMART: one near its area's berths
    assert berths.find("TB", "A273") is None and berths.find("TB", "COUT") is None
    assert berths.find("XX", "0273") is None                           # an area SMART knows nothing of


def test_a_signalling_tables_signal_is_found_by_its_own_plate():
    """A signal a signalling table names (plated) is matched by the plate's own letters well beyond the area's
    berths; without letters, by the area's letters, else the one signal of its number near; a suffix TPS does not
    write is the signal of its number; and OpenStreetMap's numbered signals are tried when TPS has none. A train
    describer berth never uses those (berth A273 is not signal A273)."""
    def sig(name, east, north, of=2):
        return tps.Signal(name, east, north, 90.0, 0.5, of)
    near = sig("T273", 530000, 180000)
    known = {("TB", "0273"): (530100.0, 180000.0), ("TB", "0275"): (530500.0, 180100.0),
             ("TB", "T999"): (531000.0, 180000.0)}
    tw = sig("TW103", 538000, 180000)                                   # 7.5 km from the area's berths
    plain = sig("T111", 530600, 180000)
    only = sig("Q160", 530700, 180000)
    twins = [sig("Q161", 530700, 180000), sig("R161", 530800, 180000)]
    osm = sig("BEF2462", 532000, 180000, of=0)
    berths = tps.BerthSignals([near, tw, plain, only, sig("T275", 530500, 180000)] + twins, known, [osm])
    assert berths.find("TB", "TW103", True) is tw and berths.find("TB", "TW103") is None
    assert berths.find("TB", "111R", True) is plain                    # (S111R: TPS writes T111)
    assert berths.find("TB", "160", True) is only and berths.find("TB", "161", True) is None
    assert berths.find("TB", "BEF2462", True) is osm and berths.find("TB", "2462") is None
    assert berths.find("TB", "XY999", True) is None and berths.find("ZZ", "TW103", True) is None
    assert berths.find("TB", "273", True) is near                       # (by the place SMART gives berth 0273)


def test_a_tables_signal_neither_source_places_goes_between_its_numbered_neighbours():
    from rstools.livefeed import onmap
    placed = [onmap.SignalMark("signal", "B1", "2460", [], 10.0, 10.0, plate="BEF2460"),
              onmap.SignalMark("signal", "B1", "2464", [], 12.0, 10.0, plate="BEF2464"),
              onmap.SignalMark("signal", "B1", "2501", [], 10.0, 10.0, plate="BEF2501"),
              onmap.SignalMark("signal", "B1", "2505", [], 90.0, 10.0, plate="BEF2505")]
    lost = [onmap.SignalMark("signal", "B1", "2462", [], plate="BEF2462"),
            onmap.SignalMark("signal", "B1", "2503", [], plate="BEF2503"),     # (its neighbours 8 km apart)
            onmap.SignalMark("signal", "B1", "2466", [], plate="BEF2466"),     # (none above it)
            onmap.SignalMark("signal", "B1", "462", [], plate="TW462")]        # (other letters)
    got = onmap.between_numbers(lost, placed)
    assert [(m.plate, m.x, m.y) for m in got] == [("BEF2462", 11.0, 10.0)]
    assert got[0].where == "Placed between signals BEF2460 and BEF2464"


def test_a_berth_with_no_place_of_its_own_goes_where_the_trains_stepping_through_it_say():
    """Berths 0103 and 0105 have no signal found: trains step 0101 > 0103 > 0105 > 0107, so they go a third and
    two thirds of the way between those two; 0203 has only 0201 placed behind it, so it goes a little past 0201's
    signal the way trains pass it; 0303's neighbours are much too far apart; a table's signal S403 is found as
    berth 0403."""
    from rstools.livefeed import onmap
    at = {"0101": (0.0, 0.0, 0.0001), "0107": (30.0, 0.0, 0.0001), "0201": (100.0, 50.0, math.pi / 2),
          "0301": (0.0, 200.0, 0.0001), "0309": (900.0, 200.0, 0.0001), "0401": (0.0, 300.0, 0.0001),
          "0405": (10.0, 300.0, 0.0001)}

    def berth_at(area, berth, plated=False):
        return at.get(berth) if area == "ZZ" else None
    links = {"ZZ": {("0101", "0103"), ("0103", "0105"), ("0105", "0107"), ("0201", "0203"), ("0301", "0303"),
                    ("0303", "0309"), ("0401", "0403"), ("0403", "0405")}}
    lost = [onmap.SignalMark("signal", "ZZ", b, []) for b in ("0103", "0105", "0203", "0303")]
    lost.append(onmap.SignalMark("signal", "ZZ", "403", [], plate="403"))
    got = {m.berth: m for m in onmap.along_steps(lost, {}, links, berth_at)}
    assert sorted(got) == ["0103", "0105", "0203", "403"]
    assert (got["0103"].x, got["0103"].y) == (pytest.approx(10.0), pytest.approx(0.0))
    assert (got["0105"].x, got["0105"].y) == (pytest.approx(20.0), pytest.approx(0.0))
    assert got["0103"].where == "Placed between berths 0101 and 0107 (trains pass through it between them)"
    assert (got["0203"].x, got["0203"].y) == (pytest.approx(100.0), pytest.approx(50.0 + onmap.PAST_HOP))
    assert got["0203"].where == "Placed just past berth 0201's signal"
    assert (got["403"].x, got["403"].y) == (pytest.approx(5.0), pytest.approx(300.0))


def test_live_trains_and_learned_signals_are_drawn_at_their_berths_signal():
    from rstools.livefeed import onmap
    from rstools.livefeed.model import LiveTrain
    from rstools.network import model as network
    net = network.Network()
    net.places["TESTA"] = (50.0, 50.0)
    east = 0.0

    def berth_at(area, berth):
        return (10.0, 20.0, east) if (area, berth) == ("TB", "0273") else None
    trains = [LiveTrain("1A23", 0.0, area="TB", berth="0273", tiploc="TESTA"),
              LiveTrain("1A25", 0.0, area="TB", berth="0273"),
              LiveTrain("2B01", 0.0, area="TB", berth="0999", tiploc="TESTA")]
    got = {s.train.headcode: s for s in onmap.spots(net, trains, 0.0, {}, berth_at)}
    a, b = got["1A23"], got["1A25"]
    assert (a.x, a.y, a.heading) == (pytest.approx(10.0 - onmap.BEHIND_SIGNAL), 20.0, east)  # just before it
    assert b.x < a.x and b.y == 20.0                                   # (a second train in the berth behind it)
    assert (got["2B01"].x, got["2B01"].y) == (50.0, 50.0)              # a berth with no signal: at its place

    class Bit:
        on = True
        meaning = SimpleNamespace(kind="signal", table=False, name="")     # (learned: named after its berth)
    marks = onmap.network_signalling(net, [], None, berth_at=berth_at)
    assert marks == []
    import rstools.livefeed.sclass as sclass
    keep = sclass.signals_by_berth, sclass.tracks_by_berth
    try:
        sclass.signals_by_berth = lambda states: {("TB", "0273"): [Bit()]}
        sclass.tracks_by_berth = lambda states: {("TB", "0273"): [Bit()]}
        marks = onmap.network_signalling(net, [object()], None, True, True, {}, berth_at)
    finally:
        sclass.signals_by_berth, sclass.tracks_by_berth = keep
    where = {m.kind: (m.x, m.y) for m in marks}
    assert where["signal"] == (10.0, 20.0) and where["track"] == (pytest.approx(10.0 - onmap.BEHIND_SIGNAL), 20.0)


def test_berths_are_placed_on_their_signals_track_by_the_shipped_tps():
    from rstools.livefeed import position
    from rstools.network import model as network
    net = network.railway_only()
    placer = position.placer_for(net)
    assert placer is not None

    class Ref:
        berths = {("TB", "0273"): "87920"}                             # Three Bridges

        def tiploc(self, stanox):
            return "THBDGS" if stanox == "87920" else ""
    at = position.BerthPlaces(placer, Ref()).at("TB", "0273")
    assert at is not None and placer.rail is not None
    near = placer.rail.locate(at[:2], 1.0)
    assert near is not None and near[3] < 0.01                          # on a track
    three_bridges = placer.place("THBDGS")
    assert three_bridges is not None and math.dist(at[:2], three_bridges) < 15.0   # within 1.5 km of the station


def test_a_timetabled_train_is_snapped_to_its_berths_signal_when_it_is_near():
    from rstools.livefeed import onmap, position
    from rstools.livefeed.model import LiveTrain
    from rstools.network import model as network
    net = network.Network()

    class Plans:
        def fix(self, plan, t):
            return position.Fix(100.0, 0.0, 3.0, False, 0)      # the timetable has every train at (100, 0)
    signals = {("TB", "0001"): (110.0, 0.0, 0.0), ("TB", "0002"): (100.0 + onmap.SNAP_REACH + 5, 0.0, 0.0)}

    def berth_at(area, berth):
        return signals.get((area, berth))
    trains = [LiveTrain("1A01", 0.0, area="TB", berth="0001", uid="U1"),     # its berth's signal near: there
              LiveTrain("1A02", 0.0, area="TB", berth="0002", uid="U2"),     # ... far: matched wrong, timetable
              LiveTrain("1A03", 0.0, uid="U3")]                              # no berth: timetable
    plans = {"U1": "plan 1", "U2": "plan 2", "U3": "plan 3"}
    got = {s.train.headcode: s for s in onmap.placed(net, trains, 0.0, plans, Plans(), {}, berth_at)}
    one = got["1A01"]
    assert (one.x, one.y, one.heading, one.plan) == (pytest.approx(110.0 - onmap.BEHIND_SIGNAL), 0.0, 0.0, "plan 1")
    assert (got["1A02"].x, got["1A02"].heading) == (100.0, 3.0) and (got["1A03"].x, got["1A03"].heading) == (100.0, 3.0)


def test_each_trains_berth_steps_are_timed_and_it_runs_between_its_berths_signals():
    import json

    from rstools.livefeed import model, onmap
    from rstools.livefeed.model import LiveTrain

    def step(when, a, b):
        return json.dumps([{"CA_MSG": {"time": str(when * 1000), "area_id": "TB", "msg_type": "CA", "from": a,
                                       "to": b, "descr": "1A23"}}]).encode()
    live = model.LiveState()
    live.take("TD_ALL_SIG_AREA", step(1000, "0001", "0002"))
    (tr,) = live.now(at=1000)
    assert (tr.stepped, tr.step_secs, tr.before, tr.came_from) == (1000, 0.0, "", "0001")    # (the first: not timed)
    live.take("TD_ALL_SIG_AREA", step(1050, "0002", "0003"))
    (tr,) = live.now(at=1050)
    assert (tr.stepped, tr.step_secs, tr.before, tr.came_from) == (1050, 50, "0001", "0002")  # 50 s in berth 0002
    # signals 1,000 m apart along a straight track: 0001 at x 0, 0002 at x 10, 0003 at x 20 (network units)
    signals = {"0001": (0.0, 0.0, 0.0), "0002": (10.0, 0.0, 0.0), "0003": (20.0, 0.0, 0.0)}

    def berth_at(area, berth):
        return signals.get(berth)

    def berth_way(area, a, b):
        return [signals[a][:2], signals[b][:2]] if a in signals and b in signals else None
    net = __import__("rstools.network.model", fromlist=["Network"]).Network()
    at = {s.train.headcode: s for s in onmap.spots(net, [tr], 0.0, {}, berth_at, berth_way, now=1060)}["1A23"]
    assert (at.x, at.y, at.heading) == (pytest.approx(12.0), pytest.approx(0.0), pytest.approx(0.0))  # 20 m/s, 10 s on
    at = onmap.spots(net, [tr], 0.0, {}, berth_at, berth_way, now=2000)[0]
    assert at.x == pytest.approx(20.0 - onmap.BEHIND_SIGNAL)            # waits just before the signal
    unknown = LiveTrain("2B01", 0.0, area="TB", berth="0003", came_from="0002", stepped=1050)
    at = onmap.spots(net, [unknown], 0.0, {}, berth_at, berth_way, now=1060)[0]
    assert at.x == pytest.approx(10.0 + onmap.STEP_SPEED * 10 / 100)   # (its speed not known: STEP_SPEED)
    lost = LiveTrain("2B02", 0.0, area="TB", berth="0003", came_from="0099", stepped=1050)
    assert onmap.spots(net, [lost], 0.0, {}, berth_at, berth_way, now=1060)[0].x == pytest.approx(
        20.0 - onmap.BEHIND_SIGNAL)                                    # (no run from its last berth: at its signal)


def test_the_run_between_two_berths_signals_on_the_shipped_tracks():
    from rstools.livefeed import position
    from rstools.network import model as network
    placer = position.placer_for(network.railway_only())
    assert placer is not None

    class Ref:
        berths = {("TB", "0287"): "87920", ("TB", "0273"): "87920"}

        def tiploc(self, stanox):
            return "THBDGS"
    places = position.BerthPlaces(placer, Ref())
    a, b = places.at("TB", "0287"), places.at("TB", "0273")         # (a step SMART lists at Three Bridges)
    assert a is not None and b is not None
    way = places.between("TB", "0287", "0273")
    assert way is not None and way[0] == a[:2] and way[-1] == b[:2]
    assert places.between("TB", "0273", "9999") is None


def test_a_route_is_timed_at_line_speed_and_signals_know_their_track():
    model = _model()
    signals = {sg.name: sg for sg in model.signals}
    main = max(range(len(model.chains)), key=lambda k: model.chains[k].run[-1])
    nodes = model.chains[main].nodes
    assert (signals["T1"].a, signals["T1"].b) == (nodes[1], nodes[2])   # T1 is passed from TESTN's end to platform 2
    router = tps.Router(model)
    steps = router.between_signals(signals["T1"], signals["T2"], 5000)
    assert steps == [tps.Step(main, True, 1010, 1010)]                  # (T2 is just past platform 2's start)
    steps = [tps.Step(main, True, 0, 2030)]
    dist, secs = router.timing(steps)
    assert dist == [0.0, 10, 1010, 1020, 2020, 2030]
    assert secs[2] - secs[1] == pytest.approx(1000 / (145 / 3.6))      # 1,000 m at 145 km/h
    assert secs[1] == pytest.approx(10 / (tps.UNKNOWN_KMH / 3.6))       # (a speed not set: UNKNOWN_KMH)
    back = router.timing([tps.Step(main, False, 2030, 1015)])           # (backwards: the last edges first)
    assert back[0] == [0.0, 10, 1010, 1015]
    assert router.between_signals(tps.Signal("X", 0, 0, 0, 0.5, 1), signals["T2"], 5000) is None   # (no edge)


def test_trains_run_through_a_berth_at_line_speed_and_their_own_pace():
    from rstools.livefeed import onmap
    from rstools.livefeed.model import LiveTrain
    from rstools.network import model as network
    signals = {"0001": (0.0, 0.0, 0.0), "0002": (10.0, 0.0, 0.0), "0003": (20.0, 0.0, 0.0)}

    def berth_at(area, berth):
        return signals.get(berth)

    def berth_way(area, a, b):
        return [signals[a][:2], signals[b][:2]] if a in signals and b in signals else None

    def berth_time(area, a, b):                    # TPS: 500 m at 36 km/h (10 m/s), then 500 m at 72 km/h (20 m/s)
        return ([0.0, 500.0, 1000.0], [0.0, 50.0, 75.0]) if (a, b) in (("0001", "0002"), ("0002", "0003")) else None
    net = network.Network()

    def x_at(tr, now):
        return onmap.spots(net, [tr], 0.0, {}, berth_at, berth_way, now, berth_time)[0].x
    new = LiveTrain("1A01", 0.0, area="TB", berth="0003", came_from="0002", stepped=1000)
    assert x_at(new, 1000 + 50 / onmap.PACE) == pytest.approx(15.0)     # at PACE: half way after 50 s at line speed
    keen = LiveTrain("1A02", 0.0, area="TB", berth="0003", came_from="0002", stepped=1000, before="0001",
                     step_secs=75)                                      # took 75 s over the berth before: line speed
    assert x_at(keen, 1025) == pytest.approx(12.5) and x_at(keen, 1062.5) == pytest.approx(17.5)
    slow = LiveTrain("1A03", 0.0, area="TB", berth="0003", came_from="0002", stepped=1000, before="0001",
                     step_secs=1000)                                    # (very slow: kept to PACE_SLOWEST)
    assert x_at(slow, 1000 + 50 / onmap.PACE_SLOWEST) == pytest.approx(15.0)
    assert x_at(keen, 5000) == pytest.approx(20.0 - onmap.BEHIND_SIGNAL)


def test_short_stretches_get_pieces_from_their_neighbours_ends(monkeypatch):
    from rstools.network import linespeed

    def chain(a, b, length, marks=(), speed=0):
        return tps.Chain((a, b), (0.0, float(length)), 0, 90.0, 90.0,
                         tuple(tps.Mark(at, east, 1000.0, 0.5, 1) for at, east in marks), sets=(speed,))
    west = chain(1, 2, 1000, [(60, 60), (310, 310), (560, 560), (810, 810)])         # ends at 0 m and 1,000 m
    east = chain(4, 5, 1000, [(60, 1260), (310, 1510), (560, 1760), (810, 2010)])    # ... at 1,200 m and 2,200 m
    throat = chain(2, 3, 50, speed=1)                                   # no point placed on the map
    beyond = chain(3, 4, 200, [(100, 1150)], speed=2)                   # one point placed
    stub = chain(3, 6, 40, speed=3)                                     # a dead end: nothing holds its far end
    model = tps.Model({}, [west, throat, beyond, stub, east], [], [(0, ()), (40, ()), (80, ()), (120, ())])
    got = linespeed.pieces(model, 1000.0)
    assert got[:10] == linespeed.pieces(tps.Model({}, [west, east], [], model.speed_sets), 1000.0)  # (unchanged)
    short = [(round(p.x0, 3), round(p.x1, 3), p.speeds) for p in got[10:]]
    assert short == [(10.0, 10.5, 1), (10.5, 11.5, 2), (11.5, 12.0, 2)]      # (the point between: 1,050 m)
    assert linespeed.pieces(model, 1000.0) == got                           # (the same each time)
    # a line speed asked for before the pieces are read is 0 at once, without reading the model
    monkeypatch.setattr(linespeed, "_LOOKUP", {})
    monkeypatch.setattr(linespeed, "speed_sets", lambda: pytest.fail("the model was read"))
    assert linespeed.line_speed_at(10.2, 0.0, 1000.0, build=False) == 0


def test_each_edges_line_speeds_and_gradient_are_kept_and_described():
    from rstools.network import linespeed
    model = _model()
    main = max(model.chains, key=lambda c: c.run[-1])
    sets = [model.speed_sets[i] for i in main.sets]
    assert sets == [(0, ()), (97, (("16", 145), ("17", 80))), (64, ()), (97, ()), (0, ())]   # km/h; 1 and 8 not set
    assert main.grades == (0, 0, 0, -40, 0)                             # tenths of a per mille, falling southbound
    assert linespeed.grade_text(-40) == "1 in 250" and linespeed.grade_text(0) == "Level"
    fast = tuple((p, 201 if p in ("19", "20") else 177) for p in sorted(linespeed.PASSENGER))
    assert linespeed.describe((64, fast)) == [("Line speed", "110 mph"),
                                              ("Differential speed", "125 mph: EPS (Class 221), EPS (Class 390)")]
    every = tuple((p, 97) for p in sorted(linespeed.PASSENGER))
    assert linespeed.describe((64, every)) == [("Line speed", "60 mph")]     # (TPS's general figure: a default)
    assert linespeed.describe((0, (("18", 137),))) == [("Line speed", "Not given by Network Rail"),
                                                       ("Differential speed", "85 mph: HST")]
    assert linespeed.speed_for((64, (("20", 201),)), "20") == 201 and linespeed.speed_for((64, ()), "20") == 64
    assert linespeed.speed_band(0) == -1 and linespeed.speed_band(48) == 0 and linespeed.speed_band(201) == 6
    pieces = linespeed.pieces(model, 200000.0)
    assert len(pieces) == len(main.marks) + 1                           # (out to both ends of the stretch)
    assert pieces[0].y0 == pytest.approx((200000 - 180085) / 100) and pieces[-1].grade == -40   # (60 m back)
    look = linespeed.Lookup(pieces)
    got = look.nearest(5300.0, (200000 - 180500) / 100)                  # 500 m along: platform 2's way in
    assert got is not None and linespeed.card_rows(got, model.speed_sets)[:2] == [
        ("Line speed: 60 mph", "title"), ("Differential speed: 90 mph: EMU", "")]
    assert look.nearest(0.0, 0.0) is None
    old = [main.way, main.h0, main.h1, [list(m) for m in main.marks], list(main.nodes), list(main.run),
           list(main.speeds)]
    assert tps._chain(old) == main._replace(sets=(), grades=(), signalled=0)   # (a file from before)


def test_a_live_trains_speed_over_its_last_berth_and_a_plan_trains_between_two_points():
    import dataclasses

    from rstools.livefeed import onmap
    from rstools.livefeed.model import LiveTrain
    from rstools.network import model as network
    signals = {"0001": (0.0, 0.0, 0.0), "0002": (10.0, 0.0, 0.0), "0003": (20.0, 0.0, 0.0)}

    def berth_way(area, a, b):
        return [signals[a][:2], signals[b][:2]] if a in signals and b in signals else None

    def berth_time(area, a, b):                                         # TPS: 1,341 m between the two signals
        return ([0.0, 1341.0], [0.0, 60.0]) if (a, b) == ("0001", "0002") else None
    tr = LiveTrain("1A01", 0.0, area="TB", berth="0003", came_from="0002", stepped=1000, before="0001",
                   step_secs=60)
    assert onmap.step_speed(tr, berth_way, berth_time, 1010) == pytest.approx(50.0, abs=0.1)   # 1,341 m in 60 s
    assert onmap.step_speed(tr, berth_way, None, 1010) == pytest.approx(37.3, abs=0.1)         # (the map's 1 km)
    assert onmap.step_speed(tr, berth_way, berth_time, 1000 + onmap.SPEED_FRESH + 1) == 0.0    # (stale)
    assert onmap.step_speed(dataclasses.replace(tr, step_secs=1), berth_way, berth_time, 1010) == 0.0   # (too fast)
    spot = onmap.LiveSpot(15.0, 0.0, tr, None, speed=50.0)
    rows = onmap.card(spot, network.Network())
    assert ("Speed over the last berth: 50 mph", "") in rows
    net = network.Network()
    net.places = {"TESTA": (0.0, 0.0), "TESTB": (30.0, 40.0)}           # 5 km apart
    net.shapes = {("TESTA", "TESTB"): [(0.0, 0.0), (30.0, 40.0)]}

    class P:
        def __init__(self, loc, time, first=None):
            self.loc, self.time, self.first = loc, time, first
    assert network.leg_speed(net, P("TESTA", 0), P("TESTB", 300, 300)) == 37     # 5 km in 5 minutes
    assert network.leg_speed(net, P("TESTB", 300), P("TESTA", 600)) == 37        # (the shape turned round)
    assert network.leg_speed(net, P("TESTA", 0), P("NOWHERE", 300)) == 0
    assert network.speed_row(0, 0, 0, 0)[0] == "Average speed on this stretch: not known"


def test_a_timing_point_is_placed_from_its_tracks_on_the_map():
    """grid_places: a junction BPLAN gives no good place is put where TPS's stretch through its track lies (its
    points placed on the map every so often), the middle of its tracks' points."""
    from rstools.network import tps
    marks = (tps.Mark(0.0, 1000.0, 2000.0, 0.5, 1), tps.Mark(100.0, 1100.0, 2000.0, 0.5, 1))
    chain = tps.Chain(nodes=(1, 2, 3), run=(0.0, 50.0, 100.0), way=0, h0=0.0, h1=0.0, marks=marks)
    track = tps.Track("ML", "ML", 1.0, 0.0, 0.0, 0.0, nodes=(2,))
    model = tps.Model({"NEWJN": [track], "NOWHERE": [tps.Track("X", "X", 1.0, 0.0, 0.0, 0.0, nodes=(9,))]}, [chain])
    got = tps.grid_places(model)
    assert got["NEWJN"] == (1050.0, 2000.0) and "NOWHERE" not in got


def test_a_line_speed_over_the_fastest_is_not_known():
    """TPS gives a few edges speeds no train runs (Hove Yard 999 km/h): those are 0 (not known), as for _limits."""
    edge = ET.fromstring('<edge vmax="999"><velocityprofile profileid="16" vmax="2524"/></edge>')
    assert tps._speed(edge) == 0.0 and tps._limits(edge) == (0, ())
    assert tps._speed(ET.fromstring('<edge vmax="999"/>')) == 0.0
    assert tps._speed(ET.fromstring('<edge vmax="300"/>')) == 300.0


def test_a_stretchs_points_placed_far_off_or_twice_are_left_out():
    """A point placed further from the one before than 1.3 times the distance along plus 50 m (a mileage on the
    wrong ELR: Folkestone's track in Glasgow) is left out, the first included; so is one at the place before."""
    def marks(*places):
        return [tps.Mark(k * 250, east, north, 0.5, 1) for k, (east, north) in enumerate(places)]
    good = marks((0, 0), (250, 0), (500, 0), (750, 0))
    assert tps._in_line(good) == good
    far = marks((0, 0), (250, 0), (640000, 900000), (750, 0), (1000, 0))
    assert [m.east for m in tps._in_line(far)] == [0, 250, 750, 1000]
    first = marks((640000, 900000), (250, 0), (500, 0))
    assert [m.east for m in tps._in_line(first)] == [250, 500]
    twice = marks((0, 0), (250, 0), (250, 0), (750, 0))
    assert [m.at for m in tps._in_line(twice)] == [0, 250, 750]


def test_a_mileage_past_its_elrs_end_is_not_placed_at_the_end():
    """A stretch's mileage beyond the shipped line of its ELR is not placed (it was put at the line's end, every
    such point at one place)."""
    from rstools.network import mileage
    short = mileage.Mileages([("TST1", [(530000.0, 180000.0, 0.0), (530000.0, 181000.0, 1000 / tps.MILE)])])
    main = max(tps.read(io.BytesIO(_xml()), mileages=short).chains, key=lambda c: c.run[-1])
    whole = max(_model().chains, key=lambda c: c.run[-1])
    norths = [m.north for m in main.marks]
    assert norths and max(norths) <= 181000 and len(set(norths)) == len(norths) < len(whole.marks)


def test_signals_are_put_on_their_own_track_and_left_out_far_from_every_track():
    """Given the shipped tracks, a signal is moved from its ELR's line onto its track (as far across as TPS has
    it); one more than 30 m from every track is left out."""
    near = {"nodes": [[530010, 179000], [530010, 182000]], "edges": [[0, 1, []]]}
    signals = {sg.name: sg for sg in tps.read(io.BytesIO(_xml()), mileages=_Miles(), graph=near).signals}
    assert sorted(signals) == ["T1", "T2"] and signals["T2"].heading == 90.0
    assert (signals["T2"].east, signals["T2"].north) == (530010, 181050)
    far = {"nodes": [[530100, 179000], [530100, 182000]], "edges": [[0, 1, []]]}
    assert tps.read(io.BytesIO(_xml()), mileages=_Miles(), graph=far).signals == []


def test_a_signal_where_its_elr_changes_or_its_edge_has_one_mileage_is_kept():
    """A signal on an edge between two ELRs, or whose two ends have the same mileage, takes its way from the
    points on either side along the line."""
    nodes = {"1": (0.0, 0.0, "AAA1", 100.0), "2": (0.0, 10.0, "AAA1", 110.0), "3": (0.0, 20.0, "BBB1", 5.0),
             "4": (0.0, 30.0, "BBB1", 15.0), "5": (0.0, 40.0, "BBB1", 15.0), "6": (0.0, 50.0, "BBB1", 25.0)}
    adj = {"1": ["2"], "2": ["1", "3"], "3": ["2", "4"], "4": ["3", "5"], "5": ["4", "6"], "6": ["5"]}
    raw = tps._Raw(nodes, {}, set(), {})
    assert tps._signal_mileage(raw, adj, "2", "3") == ("AAA1", 110.0, 1.0)      # (from 1 to 2: rising)
    assert tps._signal_mileage(raw, adj, "3", "2") == ("BBB1", 5.0, -1.0)       # (from 4 to 3: falling)
    assert tps._signal_mileage(raw, adj, "4", "5") == ("BBB1", 15.0, 1.0)       # (one mileage: 3 to 6 rise)
    assert tps._signal_mileage(raw, adj, "5", "4") == ("BBB1", 15.0, -1.0)
    lone = tps._Raw({"1": (0.0, 0.0, "AAA1", 1.0), "2": (0.0, 10.0, "AAA1", 1.0)}, {}, set(), {})
    assert tps._signal_mileage(lone, {"1": ["2"], "2": ["1"]}, "1", "2") is None


def test_a_window_has_the_line_speeds_fitted_in_a_helper_process(monkeypatch):
    from rstools import isolate
    from rstools.network import linespeed, tps
    pieces = [linespeed.Piece(1.0, 2.0, 3.0, 4.0, 0, -5, 0, 0), linespeed.Piece(5.5, 6.0, 7.0, 8.0, 3, 9, 1, 25000)]
    assert linespeed.unpack(linespeed.pack(pieces)) == pieces           # (packed for the way back, the same)
    named = pieces + [linespeed.Piece(0.0, 0.0, 0.0, 0.0, -1, 0, 2, 0, "T273")]
    assert linespeed.unpack(linespeed.pack(named)) == named and linespeed.unpack(linespeed.pack([])) == []
    asked = []
    from rstools.network import fitted
    monkeypatch.setattr(fitted, "shipped", lambda source, north: None)      # (none worked out in advance)
    monkeypatch.setattr(linespeed, "_LOOKUP", {})
    monkeypatch.setattr(tps, "load_model", lambda *a: asked.append("model"))
    packed = linespeed.pack(pieces)
    monkeypatch.setattr(linespeed, "fitted_packed", lambda north: asked.append(("here", north)) or packed)
    monkeypatch.setattr(isolate, "run", lambda fn, *a, name="": asked.append(("apart", fn, a)) or packed)
    got = linespeed.lookup(9.0, apart=True)
    assert asked[0][0] == "apart" and asked[0][2] == (9.0,) and asked[1:] == ["model"]   # (the cards' speed sets)
    assert got is not None and got.pieces == pieces
    assert linespeed.lookup(9.0, apart=True) is got                     # (made once)

    def broken(fn, *a, name=""):
        raise isolate.ReaderCrashed("no helper")
    monkeypatch.setattr(isolate, "run", broken)
    asked.clear()
    assert linespeed.lookup(10.0, apart=True).pieces == pieces          # no helper process: fitted here
    assert asked == [("here", 10.0), "model"]
