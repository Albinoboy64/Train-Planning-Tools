"""Passenger associations, RSIDs and split dwells (rstools.associations): made-up trains, diagrams and trackers
only."""
import pytest

MON, SAT = "NNYNNNNNN", "NNNNNNNYN"


def leg(o, dep, d, arr):
    return f'<leg origin="{o}" dep="{dep}" dest="{d}" arr="{arr}"/>'


def train(tid, legs, days=MON, key="", plan="L"):
    return (f'<train id="{tid}" trainKey="{key or tid}" daysRun="{days}" planType="{plan}" validFrom="2026-05-17" '
            f'validUntil="2026-12-12">' + "".join(legs) + "</train>")


def move(tid, o, dep, d, arr, coupled=(), key=""):
    cp = "".join(f'<coupled position="{i + 1}"><diagram id="{n}"/><depot id="XX"/></coupled>'
                 for i, n in enumerate(coupled))
    return (f'<diagMovement><journey origin="{o}" dep="{dep}" dest="{d}" arr="{arr}">'
            f'<activity trainid="{tid}" trainKey="{key or tid}"/>{cp}</journey></diagMovement>')


def static(loc, time, act=" "):
    return f'<diagStatic loc="{loc}" time="{time}"><activity id="{act}"/></diagStatic>'


def diagram(num, moves, days=MON, kind="L"):
    return (f'<unitDiagram id="{num}" type="{kind}" daysrun="{days}"><depot id="XX"/><res id="377"/><details>'
            + "".join(moves) + "</details></unitDiagram>")


def write_xml(path, trains, diagrams, start="2026-05-17", end="2026-12-12"):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(f'<diagramExchange startdate="{start}" enddate="{end}"><trainList>' + "".join(trains)
                 + '</trainList><locationList><location tiploc="JUNCTN" longDesc="Junction"/></locationList>'
                 + "<unitDiagramList>" + "".join(diagrams) + "</unitDiagramList></diagramExchange>")


def world(path, mark=True, portion_class="1"):
    """1A01 runs ORIGIN - JUNCTN - LONDON. 1B01 runs BRANCH - JUNCTN and attaches to it (diagram 2 joins diagram 1).
    1A02 runs LONDON - JUNCTN - ORIGIN and leaves diagram 2 at JUNCTN, which starts 1B02 JUNCTN - BRANCH."""
    pc = portion_class
    trains = [train("1A01XX", [leg("ORIGIN", "07:00:00", "JUNCTN", "07:20:00"), leg("JUNCTN", "07:25:00", "LONDON",
                                                                                      "08:00:00")]),
              train(f"{pc}B01XX", [leg("BRANCH", "06:50:00", "JUNCTN", "07:15:00")]),
              train("1A02XX", [leg("LONDON", "12:00:00", "JUNCTN", "12:35:00"), leg("JUNCTN", "12:40:00", "ORIGIN",
                                                                                      "13:00:00")]),
              train(f"{pc}B02XX", [leg("JUNCTN", "12:45:00", "BRANCH", "13:10:00")])]
    d1 = diagram("1", [move("1A01XX", "ORIGIN", "07:00:00", "JUNCTN", "07:20:00"),
                       move("1A01XX", "JUNCTN", "07:25:00", "LONDON", "08:00:00", ["1", "2"]),
                       move("1A02XX", "LONDON", "12:00:00", "JUNCTN", "12:35:00", ["1", "2"]),
                       move("1A02XX", "JUNCTN", "12:40:00", "ORIGIN", "13:00:00")])
    d2 = diagram("2", [move(f"{pc}B01XX", "BRANCH", "06:50:00", "JUNCTN", "07:15:00"),
                       static("JUNCTN", "07:15:00", "ATTTT" if mark else " "),
                       move("1A01XX", "JUNCTN", "07:25:00", "LONDON", "08:00:00", ["1", "2"]),
                       move("1A02XX", "LONDON", "12:00:00", "JUNCTN", "12:35:00", ["1", "2"]),
                       static("JUNCTN", "12:35:00", "DETTT" if mark else " "),
                       move(f"{pc}B02XX", "JUNCTN", "12:45:00", "BRANCH", "13:10:00")])
    write_xml(path, trains, [d1, d2])


def test_an_attach_and_a_detach_en_route_are_found(tmp_path):
    from rstools.associations.find import find
    x = str(tmp_path / "plan.xml")
    world(x)
    got = find(x)
    att, det = sorted(got.assocs, key=lambda a: a.through_time)
    assert (att.kind, att.tiploc, att.through, att.portion) == ("ATT", "JUNCTN", "1A01XX", "1B01XX")
    assert att.days == frozenset({0}) and att.through_time == 7 * 3600 + 25 * 60
    assert att.portion_time == 7 * 3600 + 15 * 60 and att.date_ind == "S" and att.order == ("XX1", "XX2")
    assert (det.kind, det.through, det.portion) == ("DET", "1A02XX", "1B02XX")
    assert det.portion_time == 12 * 3600 + 45 * 60 and det.through_time == 12 * 3600 + 40 * 60
    assert att.marked and det.marked and not got.cross_check
    assert got.names["JUNCTN"] == "Junction" and got.dates == ("2026-05-17", "2026-12-12")


def test_empty_stock_is_not_a_passenger_association(tmp_path):
    from rstools.associations.find import find
    x = str(tmp_path / "plan.xml")
    world(x, portion_class="5")
    assert find(x).assocs == []


def test_a_join_with_no_mark_is_in_the_cross_check(tmp_path):
    from rstools.associations.find import find
    x = str(tmp_path / "plan.xml")
    world(x, mark=False)
    got = find(x)
    assert len(got.assocs) == 2 and not any(a.marked for a in got.assocs)
    assert any("no ATTTT mark" in line and "1B01XX / 1A01XX at Junction" in line for line in got.cross_check)


def test_trains_that_end_together_or_start_together_are_not_en_route(tmp_path):
    """Two trains both ending at LONDON, their units forming 1C01 from there: a new train, no association."""
    from rstools.associations.find import find
    x = str(tmp_path / "plan.xml")
    trains = [train("1A01XX", [leg("ORIGIN", "07:00:00", "LONDON", "08:00:00")]),
              train("1B01XX", [leg("BRANCH", "07:10:00", "LONDON", "08:05:00")]),
              train("1C01XX", [leg("LONDON", "08:30:00", "ORIGIN", "09:30:00")])]
    ds = [diagram("1", [move("1A01XX", "ORIGIN", "07:00:00", "LONDON", "08:00:00"),
                        move("1C01XX", "LONDON", "08:30:00", "ORIGIN", "09:30:00", ["1", "2"])]),
          diagram("2", [move("1B01XX", "BRANCH", "07:10:00", "LONDON", "08:05:00"),
                        move("1C01XX", "LONDON", "08:30:00", "ORIGIN", "09:30:00", ["1", "2"])])]
    write_xml(x, trains, ds)
    assert find(x).assocs == []


def test_a_split_after_midnight_runs_on_the_next_day_and_stp_is_left_out(tmp_path):
    """1A03 leaves LONDON on Monday at 23:50 and splits at JUNCTN at 00:20: the association is the through train's
    (Monday), the portion starts on Tuesday (date indicator N). An STP diagram is not read."""
    from rstools.associations.find import find
    x = str(tmp_path / "plan.xml")
    trains = [train("1A03XX", [leg("LONDON", "23:50:00", "JUNCTN", "00:15:00"),
                               leg("JUNCTN", "00:20:00", "ORIGIN", "00:40:00")]),
              train("1B03XX", [leg("JUNCTN", "00:25:00", "BRANCH", "00:50:00")], days="NNNYNNNNN")]
    d2 = diagram("2", [move("1A03XX", "LONDON", "23:50:00", "JUNCTN", "00:15:00", ["1", "2"]),
                       static("JUNCTN", "00:15:00", "DETTT"),
                       move("1B03XX", "JUNCTN", "00:25:00", "BRANCH", "00:50:00")])
    stp = diagram("3", [move("1A03XX", "LONDON", "23:50:00", "JUNCTN", "00:15:00"),
                        move("1B03XX", "JUNCTN", "00:25:00", "BRANCH", "00:50:00")], kind="S")
    write_xml(x, trains, [d2, stp])
    got = find(x)
    (det,) = got.assocs
    assert det.kind == "DET" and det.days == frozenset({0}) and det.date_ind == "N"
    assert det.through_time == 24 * 3600 + 20 * 60 and det.portion_time == 25 * 60
    assert det.marked and det.diagrams == ("XX2",)


def test_an_xml_with_no_diagrams_is_refused(tmp_path):
    from rstools.associations.find import AssociationsError, find
    x = str(tmp_path / "plan.xml")
    write_xml(x, [train("1A01XX", [leg("A", "07:00:00", "B", "08:00:00")])], [])
    with pytest.raises(AssociationsError, match="no LTP unit diagrams"):
        find(x)
