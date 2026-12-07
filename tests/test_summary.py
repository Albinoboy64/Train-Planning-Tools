"""The timetable summary (rstools.statspack.summary): service groups by headcode group, trains per hour in the
standard hour, peak extras, the diagrams and units each group needs, its stock and formations, a headcode group two
parts of GTR share split in two, and two plans compared. Synthetic trains only."""
from rstools.statspack import summary
from rstools.trackmap.route import Point, Route

H = 3600


def _train(train, start, origin="Brighton", dest="London Victoria", calls=("Haywards Heath",), units=("BI1",),
           fleets=("377/4",), minutes=60, plan="LTP", days=(2,)):
    pts = [Point("A", origin, None, start)]
    step = minutes * 60 // (len(calls) + 1)
    for i, c in enumerate(calls, start=1):
        pts.append(Point(f"C{i}", c, start + i * step, start + i * step + 30))
    pts.append(Point("B", dest, start + minutes * 60, None))
    return Route(train, train, plan, set(days), pts, list(units), list(fleets), unit_fleets=list(fleets))


def _plan():
    out = []
    for h in range(6, 23):                                   # two an hour all day, 8 cars (two 4-car units)
        for m in (0, 30):
            out.append(_train(f"1A{h:02d}{m:02d}", h * H + m * 60 - 30 * 60, units=(f"BI{h}", f"BI{h}x"),
                              fleets=("377/4", "377/4")))
    for h in (7, 8):                                         # morning peak extras, 4 cars, another stopping pattern
        out.append(_train(f"1A9{h}", h * H, calls=("Haywards Heath", "Gatwick Airport"), units=("BI90",)))
    out.append(_train("1A90XX", 9 * H, plan="LTP"))          # an STP version wins over its LTP one
    out.append(_train("1A90XX", 9 * H + 600, plan="STP", units=("BI91",)))
    out.append(_train("5A01", 10 * H, units=("BI1",)))       # empty stock: left out
    out.append(_train("1C01", 10 * H, "London Kings Cross", "Cambridge", units=("HE1",), fleets=("387/1",)))
    out.append(_train("1C02", 11 * H, "London Victoria", "Portsmouth Harbour", units=("BI2",), fleets=("377/4",)))
    return out


DESC = {"1A": "London Victoria and Brighton (fast)",
        "1C": "SN: London Victoria and Portsmouth via Horsham; GN: King's Cross and Cambridge (semi-fast)"}
CARS = {"377/4": 4, "387/1": 4}


def test_a_service_groups_trains_per_hour_peak_extras_diagrams_and_stock():
    day = summary.summarise(_plan(), 2, DESC, CARS, {"377/4": 28})
    groups = {g.code: g for g in day.groups}
    assert set(groups) == {"1A", "1C SN", "1C GN"}                  # 1C both SN and GN use: two groups; no 5A01
    a = groups["1A"]
    assert a.description == "London Victoria and Brighton (fast)" and a.trains == 34 + 2 + 1
    route = next(r for r in a.routes if r.name == "Brighton to London Victoria")
    assert route.standard_tph == 2.0 and route.peak_extra["Morning peak"] == 3      # 07:00, 08:00 and 1A90 at 09:10
    assert route.journey == 60 and route.calls == ["Haywards Heath"] and route.patterns == 2
    assert a.stock["377/4"] == 34 * 2 + 2 + 1 and a.formations[8] == 34 and a.formations[4] == 3
    assert "BI91" in a.diagrams and len(a.diagrams) == 34 + 1 + 1   # (the STP version's unit, not the LTP one's)
    assert a.most_units >= 4                                         # two 8-car trains on the way at once
    assert groups["1C GN"].description == "King's Cross and Cambridge (semi-fast)"
    assert groups["1C SN"].description == "London Victoria and Portsmouth via Horsham"
    reports = summary.summary_reports(day)
    assert [r.name for r in reports] == ["Summary Wed", "Routes Wed", "Stock Wed"]
    assert reports[0].rows[-1][0] == "All" and reports[0].kinds[-1] == "total"
    assert ["377/4", 34 * 2 + 2 + 1 + 1, 28] in reports[2].rows


def test_two_plans_compared_say_what_changed():
    old = summary.summarise(_plan(), 2, DESC, CARS)
    newer = [r for r in _plan() if r.train != "1A97"]                # one peak extra gone
    newer.append(_train("1D01", 12 * H, "London Bridge", "Uckfield", units=("SL1",), fleets=("171/8",)))
    new = summary.summarise(newer, 2, DESC, CARS)
    reports, changes = summary.compare_reports(old, new)
    groups = {r[0]: r for r in reports[0].rows}
    assert groups["1D"][2] == "New service group" and "-1 trains" in groups["1A"][2]
    assert "morning peak extras 3 to 2" in groups["1A"][2]
    routes = {(r[0], r[1]): r for r in reports[1].rows}
    assert "-1 trains" in routes[("1A", "Brighton to London Victoria")][2]
    assert changes == len(reports[0].rows) + len(reports[1].rows)
    same, none = summary.compare_reports(old, old)
    assert none == 0 and not same[0].rows and not same[1].rows
