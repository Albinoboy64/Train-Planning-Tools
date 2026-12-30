"""Checking RSIDs against GTR's RSID rules (rstools/rsid.py): made-up RSID lists and VPTs, each train set up to break
one rule (or keep it), and the Timing Tools task's own rules (rstools.timetable.choices)."""
import csv
import os

import pytest

import vpt_fixture
from rstools import rsid
from rstools.timetable import choices

HEAD = ["Full RSID", "Headcode", "Days", "Work Dep", "Origin", "Destination", "Work Arr", "Status", "P",
        "RSID Headcode", "Business Sector", "Operating Chars", "TSDB UID", "Train Class", "Train Category",
        "Reservations", "Accommodation", "Service", "TOC", "Bid/Offer Status", "From", "To", "STP Indicator"]
SN, GX, TL = "24747000", "24617000", "22720000"          # service codes of Southern, Gatwick Express, Thameslink
SX = ("14/12/2026", "14/05/2027")
SO = ("19/12/2026", "15/05/2027")
SU = ("13/12/2026", "09/05/2027")
DATES = {"SX": SX, "SO": SO, "Su": SU}


def row(full, head, days, dep, o="Brighton", d="London Victoria", sector="", chars="D", uid="", cat="XX",
        service=SN, status="OF - Offer from NR (Firm)", stp=""):
    first, last = DATES[days]
    return {"Full RSID": full, "Headcode": head, "Days": days, "Work Dep": dep, "Origin": o, "Destination": d,
            "RSID Headcode": str(int(full[2:6])) if full else "", "Business Sector": sector, "Operating Chars": chars,
            "TSDB UID": uid or "P" + head[:4], "Train Category": cat, "Service": service, "Bid/Offer Status": status,
            "From": first, "To": last, "STP Indicator": stp}


WORLD = [
    row("SN020200", "1A02BS", "SX", "06:00"),                                  # fine
    row("SN020200", "1A02BT", "SO", "06:00", uid="P1A02S"),                    # the same journey on Saturday: fine
    row("SN020300", "1A04BS", "SX", "06:30"),                                  # odd number, even headcode
    row("SN061801", "1C04BS", "SX", "07:00", sector="1"),                      # an association's two portions: fine
    row("SN061802", "1B04BS", "SX", "07:00", o="Horsham", d="Bognor Regis", sector="2"),
    row("SN031001", "1F10BS", "SX", "08:00", sector="1"),                      # portion 1 with no portion 2
    row("", "1G20BS", "SX", "09:00"),                                          # no RSID
    row("SN021000", "1G22BS", "SX", "09:30"),                                  # used twice
    row("SN021000", "1G24BS", "SX", "10:00", o="Haywards Heath"),
    row("SN021000", "1G26BS", "SX", "10:30", status="CA - Cancelled"),        # cancelled: left out
    row("SN030000", "1H30BS", "SX", "11:00", o="Bognor Regis"),               # a Sunday range's matching number
    row("SN630000", "1H30BU", "Su", "11:00", o="Bognor Regis"),
    row("SN030400", "1H40BU", "Su", "12:00", o="Bognor Regis"),               # a Monday to Saturday range on Sunday
    row("SN060200", "1J50BS", "SX", "13:00", o="Littlehampton"),              # different on another day
    row("SN060400", "1J50BT", "SO", "13:02", o="Littlehampton"),
    row("SN000200", "1X02BS", "SX", "14:00", o="Gatwick Airport", service=GX),   # another brand's code
    row("SN062000", "1K20BS", "SX", "15:00", sector="1"),                      # sector 1 on a 00 RSID
    row("", "5D10BS", "SX", "16:00", cat="EE"),                                # empty stock: needs none
    row("TL309100", "9W01BS", "SX", "00:14", o="Bedford", d="Three Bridges", service=TL),
    row("TL309100", "9N01BS", "SX", "00:14", o="Bedford", d="Three Bridges", service=TL, chars="Q"),  # its base's
    row("TL309500", "9W05BS", "SX", "01:14", o="Bedford", d="Three Bridges", service=TL),
    row("TL309700", "9N05BS", "SX", "01:14", o="Bedford", d="Three Bridges", service=TL, chars="Q"),  # not its base's
]


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, HEAD)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in HEAD})
    return str(path)


def make_smoke(folder):
    """The smoke list's inputs (packaging/smoke.py): an RSID list and an earlier one."""
    write_csv(os.path.join(folder, "rsids.csv"), WORLD)
    write_csv(os.path.join(folder, "rsids_before.csv"), WORLD[:6])
    fill_vpt(os.path.join(folder, "rsids.vpt"))


def issues_of(found):
    return sorted((i.train.train, i.level, i.kind) for i in found)


def test_each_rule_finds_its_train_and_nothing_else(tmp_path):
    trains = rsid.read(write_csv(tmp_path / "rsids.csv", WORLD))
    rsid._brands(trains)
    got = issues_of(rsid.check(trains))
    assert got == sorted([
        ("1A04BS", "Check", "Odd or even"),
        ("1F10BS", "Error", "Portion"),
        ("1G20BS", "Error", "No RSID"),
        ("1G24BS", "Error", "Used twice"),
        ("1H40BU", "Check", "Range"),
        ("1J50BT", "Check", "Other days"),
        ("1X02BS", "Error", "Wrong brand"),
        ("1K20BS", "Error", "Portion"),
        ("9N05BS", "Check", "Q path"),
    ])


def test_the_words_say_what_is_wrong(tmp_path):
    trains = rsid.read(write_csv(tmp_path / "rsids.csv", WORLD))
    rsid._brands(trains)
    said = {(i.train.train, i.kind): i.text for i in rsid.check(trains)}
    assert said[("1A04BS", "Odd or even")] == "RSID 0203 is odd, but headcode 1A04 is even."
    assert said[("1H40BU", "Range")] == ("0304 is in a Monday to Saturday range (London to West Coastway via "
                                         "Horsham), but the train runs on Sunday.")
    assert said[("1X02BS", "Wrong brand")] == ("SN000200 starts SN, but service code 24617000 is Gatwick Express "
                                               "(GX).")
    assert said[("1K20BS", "Portion")].startswith("SN062000 ends 00, but its business sector is 1")
    assert said[("1G24BS", "Used twice")].startswith("SN021000 is also on 1G22BS (SX, row 9) on Mon 14/12/2026")
    assert said[("9N05BS", "Q path")] == ("9N05BS is a Q path of 9W05BS (SX), which has TL309500: a Q path carries "
                                          "its base path's RSID.")
    assert said[("1F10BS", "Portion")].startswith("SN031001 is portion 1, but no train has portion 2 of 0310 on")


def test_an_earlier_timetable_lists_the_trains_whose_rsid_changed(tmp_path):
    now = write_csv(tmp_path / "now.csv", WORLD[:2])
    before = write_csv(tmp_path / "before.csv", [row("SN020000", "1A02BS", "SX", "06:05"), WORLD[1],
                                                 row("SN099900", "1G20BS", "SX", "09:00")])
    done = rsid.run(now, before, str(tmp_path), "out")
    assert [(i.train.train, i.kind) for i in done.issues] == [("1A02BS", "Changed")]
    assert done.issues[0].text.startswith("Was SN020000 in the earlier timetable (1A02BS SX)")
    gone = rsid.run(write_csv(tmp_path / "gone.csv", [row("", "1G20BS", "SX", "09:00")]), before, str(tmp_path))
    assert gone.issues[0].text == "No RSID (the earlier timetable has SN099900)."


def test_an_stp_train_takes_the_ltp_ones_place_on_its_dates(tmp_path):
    """The LTP train and its STP overlay (one UID) are one train; a cancellation runs nothing."""
    ltp = row("SN020200", "1A02BS", "SX", "06:00", uid="P11111")
    stp = dict(row("SN020200", "1A02BS", "SX", "06:00", uid="P11111"), From="04/01/2027", To="08/01/2027")
    other = dict(row("SN020200", "1A06BS", "SX", "06:30", uid="P22222"), From="04/01/2027", To="08/01/2027")
    trains = rsid.read(write_csv(tmp_path / "stp.csv", [ltp, stp]))
    rsid._brands(trains)
    assert rsid.check(trains) == []
    trains = rsid.read(write_csv(tmp_path / "stp2.csv", [ltp, other]))
    rsid._brands(trains)
    assert [(i.kind, i.text.split(" on ")[-1]) for i in rsid.check(trains) if i.kind == "Used twice"] == [
        ("Used twice", "Mon 04/01/2027, Tue 05/01/2027 and 3 more dates.")]


def vpt_row(tid, rsid_no, portion, bits, dep, category="XX", service=SN, plan="L", chars="D", uid=""):
    return vpt_fixture.row(vpt_fixture.TRAIN, {0: "01", 1: f"{tid:<8}", 2: "20261214", 3: plan, 6: tid[:4],
                                               8: "BRGHTN", 9: "VICTRIC", 12: "20270514", 13: str(bits),
                                               16: uid or "P" + tid[:4], 19: "BTN ", 20: str(dep), 21: "VIC ",
                                               22: str(dep + 3600), 34: category, 35: rsid_no, 36: service,
                                               43: chars, 44: portion})


def test_a_vpt_gives_the_number_portion_and_brand(tmp_path):
    path = vpt_fixture.write(tmp_path / "plan.vpt", "20261213", "20270515", [
        vpt_row("1C04BS", "0618  ", "1", 62, 25200),            # Monday to Friday (2 + 4 + 8 + 16 + 32)
        vpt_row("1B04BS", "0618  ", "2", 62, 25200),
        vpt_row("1G20BS", "      ", " ", 62, 32400),
        vpt_row("5D10BS", "      ", " ", 62, 36000, category="EE"),
        vpt_row("1X03BS", "0003  ", " ", 62, 36000, service=GX)])
    trains = rsid.read(path)
    rsid._brands(trains)
    assert [(t.train, t.code(), sorted(t.days)) for t in trains[:2]] == [
        ("1C04BS", "SN061801", [0, 1, 2, 3, 4]), ("1B04BS", "SN061802", [0, 1, 2, 3, 4])]
    assert trains[4].code() == "GX000300"
    assert issues_of(rsid.check(trains)) == [("1B04BS", "Check", "Association"), ("1G20BS", "Error", "No RSID")]


def test_the_run_saves_a_workbook_with_the_issues_and_every_train(tmp_path):
    import openpyxl
    done = rsid.run(write_csv(tmp_path / "rsids.csv", WORLD), out_dir=str(tmp_path), name="RSID check")
    assert os.path.basename(done.path) == "RSID check.xlsx"
    assert done.summary == "19 of 20 passenger trains have an RSID; 5 errors, 5 to check."
    assert [i.train.train for i in done.issues if i.kind == "Service group"] == ["1B04BS"]   # (Horsham to Bognor)
    wb = openpyxl.load_workbook(done.path)
    assert wb.sheetnames == ["Summary", "RSID Issues", "Trains", "RSID Register"]
    rows = [r for r in wb["Trains"].iter_rows(min_row=4, values_only=True) if r[0]]
    assert len(rows) == 20 and ("1A02BS", "SX") == rows[0][:2]
    assert {r[0]: r[12] for r in rows}["1G20BS"] == "SN023000"     # (09:00 is the 30-minute table's 30)
    assert rows[0][9:11] == ("SN020200", "London to Brighton")
    again = rsid.run(write_csv(tmp_path / "rsids.csv", WORLD), out_dir=str(tmp_path), name="RSID check")
    assert os.path.basename(again.path) != "RSID check.xlsx"            # (never over the first)


def test_a_list_without_its_columns_says_which_are_missing(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("Headcode,Days\n1A02BS,SX\n", encoding="utf-8")
    with pytest.raises(rsid.RsidError, match="has no From or To or Full RSID column"):
        rsid.read(str(path))
    with pytest.raises(rsid.RsidError, match="is not a VPT export or an RSID list"):
        (tmp_path / "x.xml").write_text("<x/>")
        rsid.read(str(tmp_path / "x.xml"))


def test_the_ranges_of_a_brand_never_overlap_and_go_to_the_macro():
    for brand in rsid.BRANDS:
        mine = sorted((r.lo, r.hi) for r in rsid.RANGES if brand in r.brands)
        for (lo1, hi1), (lo2, _hi2) in zip(mine, mine[1:]):
            assert hi1 < lo2, (brand, lo1, lo2)
    assert rsid.range_of(212, "SN").name == "London to Brighton"
    assert rsid.range_of(212, "GX") is None and rsid.range_of(150, "GX").days == "ewd"
    lines = rsid.data_lines()
    ranges = [x for x in lines if x.startswith("rsid_range\t")]
    assert len(ranges) == len(rsid.RANGES) and ranges[0] == "rsid_range\t0\t199\tGX\tewd\tltp\tGatwick Express"
    assert all(x.count("\t") == 6 for x in ranges)
    assert f"rsid_service\t{SN}\tSN" in lines and f"rsid_service\t{TL}\tTL" in lines
    assert all(x.count("\t") == 2 for x in lines if not x.startswith(("rsid_range", "rsid_group")))
    assert all(x.count("\t") == 4 for x in lines if x.startswith("rsid_group"))
    assert {"rsid_freq\t1100\t15", "rsid_place\tc:VIC\tVIC", "rsid_place\tt:VICTRIE\tVIC"} <= set(lines)
    assert all(x.isascii() for x in lines)


def test_days_read_as_planners_write_them():
    assert [rsid.days_words(d) for d in ({0, 1, 2, 3}, {1, 2, 3, 4}, {0}, {5}, {6}, set(range(6)), set(range(7)))] \
        == ["FSX", "MSX", "MO", "SO", "Su", "SuX", "Daily"]


def test_the_timing_task_checks_its_boxes_and_takes_dropped_files(tmp_path):
    vpt = vpt_fixture.write(tmp_path / "plan.vpt", "20261213", "20270515", [])
    state = choices.defaults()
    assert choices.check_rsids(state) == "Choose the VPT or RSID list."
    state["rs_file"] = str(tmp_path / "gone.vpt")
    assert choices.check_rsids(state).startswith("gone.vpt could not be found. ")
    state["rs_file"] = vpt
    assert choices.check_rsids(state) == ""
    assert choices.layout(choices.RSID, "timetables").run_text == "Check RSIDs"
    assert choices.name_hint(choices.RSID, "", "", "", "", state) == "RSID check – plan"
    assert choices.drop_route([vpt], choices.RSID) == "rsids"
    assert choices.place_rsids([vpt, "b.csv"]).files == {"file": vpt, "earlier": "b.csv"}
    assert choices.place_rsids([vpt], filled=["file"]).files == {"earlier": vpt}
    assert choices.place_rsids(["x.pdf"]).warning == choices.RS_DROP


def checked(tmp_path, rows, earlier=(), groups=()):
    trains = rsid.read(write_csv(tmp_path / "now.csv", rows))
    before = rsid.read(write_csv(tmp_path / "before.csv", earlier)) if earlier else []
    rsid._brands(trains)
    rsid._brands(before)
    return rsid.check(trains, before, rsid.Context(groups, rsid.Places()))


def test_a_number_used_outside_its_service_groups_stations_is_listed(tmp_path):
    brighton = rsid.Group(200, 299, "London to Brighton", frozenset({"VIC", "BTN"}))
    got = checked(tmp_path, [row("SN020200", "1A02BS", "SX", "06:00"),
                             row("SN020400", "1A04BS", "SX", "06:30", o="Uckfield")], groups=[brighton])
    assert [(i.train.train, i.kind) for i in got] == [("1A04BS", "Service group")]
    assert got[0].text == ("0204 is in the range for London to Brighton (0200 to 0299), but Uckfield is not among "
                           "that service group's stations in the service group list.")


def test_the_service_group_list_is_drafted_once_and_the_planners_copy_is_read(tmp_path):
    found = rsid.groups(str(tmp_path))
    assert rsid.group_of(212, found).stations >= {"VIC", "BTN", "GTW"}
    assert rsid.group_of(6305, found).stations == rsid.group_of(305, found).stations      # (a Sunday range)
    assert rsid.group_of(5000, found) is None                                             # (STP: not checked)
    path = tmp_path / rsid.GROUPS_FOLDER / rsid.GROUPS_FILE
    text = path.read_text(encoding="utf-8")
    assert "0200-0299,London to Brighton,VIC London Victoria; LBG London Bridge" in text
    path.write_text("Numbers,Service group,Stations,Source,Confirmed\n0200-0299,Mine,VIC; UCK,me,yes\n",
                    encoding="utf-8")
    assert rsid.groups(str(tmp_path)) == [rsid.Group(200, 299, "Mine", frozenset({"VIC", "UCK"}), True)]


def test_station_names_codes_and_tiplocs_are_one_place():
    p = rsid.Places()
    assert [p.of(x) for x in ("London Victoria (C)", "VIC", "VICTRIE", "Ashford International ASHFKY",
                              "St Albans City", "Nowhere Junction")] == ["VIC", "VIC", "VIC", "AFK", "SAC", ""]


def test_the_time_bands_are_the_documents_tables():
    """The appendix: 30 minutes 02:00 2/1 to 01:30 96/95; 15 minutes 02:00 0/1, 05:00 12, 05:15 14, 01:45 178."""
    h = 3600
    assert [rsid.band_number(s, 30, False) for s in (2 * h, int(4.5 * h), int(1.5 * h), 0)] == [2, 12, 96, 90]
    assert rsid.band_number(int(4.5 * h), 30, True) == 11
    assert [rsid.band_number(s, 15, False) for s in (2 * h, 5 * h, int(5.25 * h), int(1.75 * h))] == [0, 12, 14, 178]
    assert rsid.band_number(2 * h, 15, True) == 1


def test_a_new_rsid_is_checked_against_its_time_band_and_a_kept_one_is_not(tmp_path):
    before = [row("SN021200", "1G98BS", "SX", "04:30", o="London Victoria", d="Gatwick Airport")]
    now = [row("SN021200", "1G98BS", "SX", "04:38", o="London Victoria", d="Gatwick Airport"),     # kept: fine
           row("SN021400", "1G10BS", "SX", "05:00", o="London Victoria", d="Gatwick Airport"),     # 05:00's: fine
           row("SN029000", "1G12BS", "SX", "07:00", o="London Victoria", d="Gatwick Airport")]     # 07:00 is 22
    got = checked(tmp_path, now, before)
    assert [(i.train.train, i.kind) for i in got] == [("1G12BS", "Time band")]
    assert "the time bands for London to Brighton give 0222 for its departure or arrival time" in got[0].text


def test_an_earlier_train_is_matched_by_its_path_when_its_headcode_changed(tmp_path):
    before = [row("SN020200", "1A02BS", "SX", "06:00"), row("SN020600", "1A06BS", "SX", "07:00")]
    now = [row("SN020200", "1Z02BS", "SX", "06:01"),          # a new headcode on the same path, the RSID kept: fine
           row("SN029800", "1A06BS", "SX", "07:08")]          # retimed 8 minutes, the RSID changed
    got = checked(tmp_path, now, before)
    assert [(i.train.train, i.kind) for i in got] == [("1A06BS", "Changed")]
    trains = rsid.read(str(tmp_path / "now.csv"))
    earlier = rsid.read(str(tmp_path / "before.csv"))
    ctx = rsid.Context((), rsid.Places())
    matched = rsid.match_earlier(trains, earlier, ctx)
    assert [(m.train.train, m.how) for m in matched.values()] == [("1A02BS", "headcode"), ("1A06BS", "retimed")]
    assert [r[0] for r in rsid.changes(trains, earlier, matched)] == ["Retimed, RSID changed", "New headcode"]
    gone = rsid.changes(trains[:1], earlier, rsid.match_earlier(trains[:1], earlier, ctx))
    assert [(r[0], r[9]) for r in gone] == [("New headcode", "1A02BS"), ("Withdrawn", "1A06BS")]


def test_audit5_an_earlier_train_in_two_date_ranges_is_not_withdrawn_when_one_train_replaces_both(tmp_path):
    """STK-6: the earlier timetable had the train in two date ranges; the new one's single train was matched with
    one of them and the other was listed as Withdrawn."""
    first = dict(row("SN020200", "1A02BS", "SX", "06:00"), To="31/01/2027")
    second = dict(row("SN020200", "1A02BS", "SX", "06:04", uid="P1A02X"), From="01/02/2027")
    gone = row("SN020600", "1A06BS", "SX", "07:00")
    trains = rsid.read(write_csv(tmp_path / "now.csv", [row("SN020200", "1A02BS", "SX", "06:00")]))
    earlier = rsid.read(write_csv(tmp_path / "before.csv", [first, second, gone]))
    matched = rsid.match_earlier(trains, earlier, rsid.Context((), rsid.Places()))
    got = rsid.changes(trains, earlier, matched)
    assert [(r[0], r[9]) for r in got] == [("Retimed", "1A02BS"), ("Withdrawn", "1A06BS")]


def test_new1_an_unchanged_train_in_two_date_ranges_is_not_retimed(tmp_path):
    """(5.0.30, NEW-1) a train in two date ranges leaving a few minutes apart, the same in both timetables: each
    range was also compared with the other's earlier record, so the unchanged train was listed as Retimed."""
    first = dict(row("SN020200", "1A02BS", "SX", "06:00"), To="31/01/2027")
    second = dict(row("SN020200", "1A02BS", "SX", "06:05", uid="P1A02X"), From="01/02/2027")
    own = dict(second, **{"Full RSID": "SN020600", "RSID Headcode": "206"})
    ctx = rsid.Context((), rsid.Places())
    for now in ([first, second], [first, own]):
        trains = rsid.read(write_csv(tmp_path / "now.csv", now))
        earlier = rsid.read(write_csv(tmp_path / "before.csv", now))
        assert rsid.changes(trains, earlier, rsid.match_earlier(trains, earlier, ctx)) == []
    # ... and a real change to one range is listed once, against its own earlier record
    later = dict(second, **{"Work Dep": "06:08"})
    trains = rsid.read(write_csv(tmp_path / "now.csv", [first, later]))
    earlier = rsid.read(write_csv(tmp_path / "before.csv", [first, second]))
    got = rsid.changes(trains, earlier, rsid.match_earlier(trains, earlier, ctx))
    assert [(r[0], r[6], r[11]) for r in got] == [("Retimed", "06:08", "06:05")]


def test_an_unchanged_train_in_two_date_ranges_at_one_time_with_an_rsid_each_is_not_changed(tmp_path):
    """5.0.32 (left by phase 1): both ranges leave at 06:00, so both were matched with the first range's earlier record
    and the unchanged second was listed as RSID changed, twice."""
    first = dict(row("SN020200", "1A02BS", "SX", "06:00"), To="31/01/2027")
    second = dict(row("SN020600", "1A02BS", "SX", "06:00", uid="P1A02X"), From="01/02/2027")
    ctx = rsid.Context((), rsid.Places())

    def changed(now, before):
        trains = rsid.read(write_csv(tmp_path / "now.csv", now))
        earlier = rsid.read(write_csv(tmp_path / "before.csv", before))
        return rsid.changes(trains, earlier, rsid.match_earlier(trains, earlier, ctx))
    assert changed([first, second], [first, second]) == [] == changed([first, second], [second, first])
    # ... in an earlier timetable of other dates too, each by its RSID
    was = [dict(first, From="15/12/2025", To="01/02/2026"), dict(second, From="02/02/2026", To="15/05/2026")]
    assert changed([first, second], was) == []
    # ... and a range whose RSID did change is listed once, with its own earlier RSID
    got = changed([first, dict(second, **{"Full RSID": "SN020800", "RSID Headcode": "208"})], [first, second])
    assert [(r[0], r[8], r[12]) for r in got] == [("RSID changed", "SN020800", "SN020600")]


def test_the_same_journey_in_another_date_range_keeps_its_rsid(tmp_path):
    first = dict(row("SN020200", "1A02BS", "SX", "06:00"), To="31/01/2027")
    later = dict(row("SN020600", "1A02BS", "SX", "06:00", uid="P1A02X"), From="01/02/2027")
    got = checked(tmp_path, [first, later])
    assert [(i.train.train, i.kind) for i in got] == [("1A02BS", "Other days")]
    assert "1A02BS 14/12/2026 to 31/01/2027 (the same journey) has SN020200" in got[0].text


def stp_rows(number, **kw):
    """An STP row of 4 to 8 January 2027 (Monday to Friday)."""
    return dict(row(number, kw.pop("head", "1A08BS"), "SX", kw.pop("dep", "08:00"), **kw), From="04/01/2027",
                To="08/01/2027")


def test_an_stp_change_keeps_its_ltp_trains_rsid(tmp_path):
    ltp = row("SN020800", "1A08BS", "SX", "08:00", uid="P11111")
    assert checked(tmp_path, [ltp, stp_rows("SN020800", uid="P11111", stp="O")]) == []
    got = checked(tmp_path, [ltp, stp_rows("SN021000", uid="P11111", stp="O")])
    assert [(i.train.plan, i.kind) for i in got] == [("O", "STP")]
    assert got[0].text.endswith("the LTP train it changes (1A08BS SX, row 2) has SN020800: an STP change keeps "
                                "the LTP train's RSID.")


def test_a_train_added_for_a_cancelled_one_takes_its_rsid(tmp_path):
    ltp = row("SN020800", "1A08BS", "SX", "08:00", uid="P11111")
    cancel = stp_rows("", uid="P11111", stp="C")
    good = stp_rows("SN020800", head="2A08BS", dep="08:10", uid="N22222", stp="N", d="Haywards Heath")
    bad = dict(good, **{"Full RSID": "SN510000"})
    assert checked(tmp_path, [ltp, cancel, good]) == []
    got = checked(tmp_path, [ltp, cancel, bad])
    assert [i.kind for i in got] == ["STP"]
    assert got[0].text == ("SN510000, but it runs in place of 1A08BS (SN020800), cancelled on Mon 04/01/2027, Tue "
                           "05/01/2027 and 3 more dates: a train added in place of a cancelled one takes its RSID.")


def test_a_new_stp_train_takes_its_ltp_twins_rsid_or_an_stp_number(tmp_path):
    ltp = row("SN020800", "1A08BS", "SX", "08:00", uid="P11111")
    twin = dict(row("SN021000", "1A08BS", "SO", "08:00", uid="N33333", stp="N"), From="09/01/2027",
                To="09/01/2027")
    new = stp_rows("SN029000", head="1T90BS", dep="03:00", uid="N44444", stp="N", o="Lewes", d="Seaford")
    ok = dict(new, **{"Full RSID": "SN509000"})
    got = checked(tmp_path, [ltp, twin, new, ok])
    assert [(i.train.train, i.kind) for i in got] == [("1A08BS", "STP"), ("1T90BS", "STP")]
    assert "the same journey as LTP train 1A08BS (SX), which has SN020800" in got[0].text
    assert got[1].text == ("0290 is in the LTP range for London to Brighton, but no LTP train makes this journey: a "
                           "genuinely new STP train takes a number from the STP range (5000 to 5999) or a spare "
                           "range.")


def test_a_cancelled_trains_rsid_is_not_used_again_on_its_day(tmp_path):
    ltp = row("SN020800", "1A08BS", "SX", "08:00", uid="P11111")
    cancel = stp_rows("", uid="P11111", stp="C")
    other = stp_rows("SN020800", head="1Z08BS", dep="15:00", uid="N55555", stp="N", o="Lewes", d="Seaford")
    got = checked(tmp_path, [ltp, cancel, other])
    assert ("1Z08BS", "Reused") in [(i.train.train, i.kind) for i in got]


def night_rows():
    """An association across midnight: portion 1 leaves on Saturday night, portion 2 early on Sunday."""
    late = vpt_row("1H96BT", "0686  ", "1", 64, 23 * 3600 + 960).split(",")
    late[22] = str(25 * 3600 + 1080)                    # (01:18, as a VPT writes it: past 24:00)
    return [",".join(late), vpt_row("1F70BU", "0686  ", "2", 1, 900)]


def changed_dates(line, first, last):
    cells = line.split(",")
    cells[2], cells[12] = first, last
    return ",".join(cells)


def test_an_associations_portions_either_side_of_midnight_are_partners(tmp_path):
    def found(rows):
        trains = rsid.read(vpt_fixture.write(tmp_path / "plan.vpt", "20261213", "20270515", rows))
        rsid._brands(trains)
        return [(i.train.train, i.text.split(" on ", 1)[-1]) for i in rsid.check(trains) if i.kind == "Portion"]
    late, early = night_rows()
    assert found([late, early]) == []
    # the file starts on the Sunday and ends on the Saturday: the nights either side are other timetables'
    assert found([changed_dates(late, "20261219", "20270515"), changed_dates(early, "20261213", "20270509")]) == []
    # the Sunday train starts a week late: portion 1's first night has no partner
    assert found([late, changed_dates(early, "20261227", "20270514")]) == [("1H96BT", "Sat 19/12/2026.")]
    # portion 2 leaves once portion 1 has finished: no partner on any night
    after = early.split(",")
    after[20] = str(2 * 3600)
    assert [t for t, _d in found([late, ",".join(after)])] == ["1F70BU", "1H96BT"]


def cancelled(line):
    cells = line.split(",")
    cells[48] = "CA"
    return ",".join(cells)


def test_a_cancelled_train_in_a_vpt_is_left_out(tmp_path):
    rows = [cancelled(vpt_row("2H97BV", "1891  ", " ", 62, 84600)), vpt_row("2S97BV", "1891  ", " ", 62, 84600)]
    trains = rsid.read(vpt_fixture.write(tmp_path / "plan.vpt", "20261213", "20270515", rows))
    rsid._brands(trains)
    assert [t.plan for t in trains] == ["C", "L"]
    assert "Used twice" not in {i.kind for i in rsid.check(trains)}


def week_list(path):
    """An RSID list whose Monday to Sunday columns are all 'n' for a train run on some weekdays, as one export has."""
    heads = [*HEAD, *(d.title() for d in rsid.WEEKDAY_COLUMNS)]
    rows = [row("SN020200", "1A02BS", "SX", "06:00"), dict(row("SN020400", "1A04BS", "SX", "06:30"), Days="MTWO"),
            dict(row("SN020400", "1A06BS", "SX", "06:30"), Days="WThFO")]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(heads)
        for n, r in enumerate(rows):
            w.writerow([r.get(h, "") for h in HEAD] + (["y"] * 5 + ["n"] * 2 if n == 0 else ["n"] * 7))
    return str(path)


def test_a_list_with_no_day_ticked_goes_by_its_day_code(tmp_path):
    trains = rsid.read(week_list(tmp_path / "week.csv"))
    assert [sorted(t.days) for t in trains] == [[0, 1, 2, 3, 4], [0, 1, 2], [2, 3, 4]]
    assert trains.no_days == []
    rsid._brands(trains)
    assert [(i.train.train, i.text.split(" on ")[-1]) for i in rsid.check(trains) if i.kind == "Used twice"] == [
        ("1A06BS", "Wed 16/12/2026, Wed 23/12/2026 and 20 more dates.")]


def fill_vpt(path):
    """A VPT to fill in, with test_rsid's earlier list (WORLD[:6]): kept, replaced, shared, new and left alone."""
    return vpt_fixture.write(path, "20261213", "20270515", [
        vpt_row("1A02BS", "4801  ", " ", 62, 21600),                    # an older number: the earlier one's instead
        vpt_row("1C04BS", "      ", " ", 62, 25200),                    # the earlier one's, with its portion
        vpt_row("1A50BS", "0250  ", " ", 62, 50400),                    # not there: keeps its own
        vpt_row("1A60BS", "      ", " ", 62, 64800),                    # new, by its arrival in London
        vpt_row("1A60BT", "      ", " ", 64, 64800),                    # the same on Saturday
        vpt_row("5D10BS", "      ", " ", 62, 36000, category="EE"),
        cancelled(vpt_row("1A70BS", "      ", " ", 62, 70000))])


def test_a_copy_of_the_vpt_has_the_rsids_filled_in_and_nothing_else_changed(tmp_path):
    import openpyxl
    path = fill_vpt(tmp_path / "plan.vpt")
    with open(path, "rb") as fh:
        was = fh.read()
    earlier = write_csv(tmp_path / "before.csv", WORLD[:6])
    done = rsid.run(path, earlier, str(tmp_path), "out", where=str(tmp_path), fill_in=True)
    assert os.path.basename(done.vpt) == "plan – RSIDs filled in.vpt"
    with open(path, "rb") as fh:
        assert fh.read() == was                                         # (the planner's own file is only read)
    with open(done.vpt, "rb") as fh:
        now = fh.read()
    assert len(now) == len(was)
    for a, b in zip(was.split(b"\r\n"), now.split(b"\r\n"), strict=True):
        assert {i for i, (x, y) in enumerate(zip(a.split(b","), b.split(b","), strict=True)) if x != y} <= {35, 44}
    got = {t.train: t.number + t.portion for t in rsid.read(done.vpt)}
    assert got["1A02BS"] == "0202" and got["1C04BS"] == "06181" and got["1A50BS"] == "0250"
    assert got["1A60BS"] == got["1A60BT"] == "0270"                     # (19:00 at Victoria: the 30-minute table's 70)
    assert got["5D10BS"] == "" and got["1A70BS"] == ""
    assert "4 RSIDs filled in; then 5 of 5 passenger trains have an RSID" in done.summary
    wb = openpyxl.load_workbook(done.path)
    rows = {r[0]: r[7:10] for r in wb["RSIDs Filled In"].iter_rows(min_row=4, values_only=True) if r[0]}
    assert rows["1A02BS"] == ("SN480100", "SN020200", "Earlier timetable")
    assert rows["1A60BT"][1:] == ("SN027000", "The same journey on other days")
    assert "1A50BS" not in rows and "Left to Check" in wb.sheetnames
    again = rsid.run(path, earlier, str(tmp_path), "out", where=str(tmp_path), fill_in=True)
    assert os.path.basename(again.vpt) == "plan – RSIDs filled in (2).vpt"
    with open(again.vpt, "rb") as fh:
        assert fh.read() == now


def test_filling_in_needs_a_vpt_and_text_that_fits(tmp_path):
    from rstools.timetable.vptwrite import VptWriteError, save_trains
    listed = write_csv(tmp_path / "rsids.csv", WORLD)
    with pytest.raises(rsid.RsidError, match="filled in on a copy of a VPT"):
        rsid.run(listed, out_dir=str(tmp_path), fill_in=True)
    assert choices.check_rsids({**choices.defaults(), "rs_file": listed, "rs_fill": True}) == rsid.FILL_NEEDS_VPT
    path = fill_vpt(tmp_path / "plan.vpt")
    out = tmp_path / "copy.vpt"
    for text in ("1234567", "1,2", "1\n2", "\u0142"):
        with pytest.raises(VptWriteError, match="does not fit"):
            save_trains(path, str(out), {1: {35: text}})
    with pytest.raises(VptWriteError, match="changed since it was read"):
        save_trains(path, str(out), {99: {35: "0202"}})
    with pytest.raises(VptWriteError, match="not an Attune"):
        save_trains(listed, str(out), {1: {35: "0202"}})
    assert not out.exists()


def leg(path_id, tiploc, activity):
    return vpt_fixture.row(vpt_fixture.LEG, {0: "04", 1: path_id, 3: tiploc, 20: activity})


def test_a_vpt_association_needs_an_attach_or_detach_and_one_needs_a_portion(tmp_path):
    path = vpt_fixture.write(tmp_path / "plan.vpt", "20261213", "20270515", [
        vpt_row("1C04BS", "0618  ", "1", 62, 25200), vpt_row("1B04BS", "0618  ", "2", 62, 25200),
        vpt_row("1C06BS", "0620  ", " ", 62, 27000), leg("1C04", "HRSH", "T-D"), leg("1C06", "HRSH", "-U")])
    trains = rsid.read(path)
    rsid._brands(trains)
    assert [t.joins for t in trains] == [True, False, True]
    assert issues_of(rsid.check(trains)) == [("1C06BS", "Check", "Association")]


def test_suggestions_take_the_earlier_rsid_a_free_time_band_number_or_the_stp_range(tmp_path):
    trains = rsid.read(write_csv(tmp_path / "now.csv", [
        row("SN023000", "1A30BS", "SX", "09:00"),                          # takes 09:00's own number
        row("", "1A32BS", "SX", "09:00"),                                  # 0230 is taken: the next even one
        row("", "1A34BS", "SX", "09:00", o="Nowhere Junction"),             # no service group: none
        stp_rows("", head="1A36BS", uid="N1", stp="N"),                     # STP: the STP range
        row("", "1A38BS", "SX", "10:00")]))                                 # the earlier timetable's
    earlier = rsid.read(write_csv(tmp_path / "before.csv", [row("SN027700", "1A38BS", "SX", "10:00")]))
    rsid._brands(trains)
    rsid._brands(earlier)
    ctx = rsid.Context(rsid.groups(str(tmp_path)), rsid.Places())
    issues = rsid.check(trains, earlier, ctx)
    got = rsid.suggest(trains, issues, rsid.match_earlier(trains, earlier, ctx), ctx)
    assert {t.train: got.get(id(t), "") for t in trains} == {
        "1A30BS": "", "1A32BS": "SN023200", "1A34BS": "", "1A36BS": "SN500000", "1A38BS": "SN027700"}


def test_the_register_has_one_row_per_rsid_with_what_it_was(tmp_path):
    trains = rsid.read(write_csv(tmp_path / "now.csv", WORLD[:4]))
    earlier = rsid.read(write_csv(tmp_path / "before.csv", [row("SN020000", "1A02BS", "SX", "06:00")]))
    rsid._brands(trains)
    rsid._brands(earlier)
    matched = rsid.match_earlier(trains, earlier, rsid.Context((), rsid.Places()))
    rows = rsid.register(trains, matched, True)
    assert [(r[0], r[3], r[4], r[10], r[11]) for r in rows] == [
        ("SN020200", "1A02BS, 1A02BT", "SuX", 2, "Was 0200"), ("SN020300", "1A04BS", "SX", 1, "New"),
        ("SN061801", "1C04BS", "SX", 1, "New")]


def suggested(tmp_path, rows, earlier=()):
    trains = rsid.read(write_csv(tmp_path / "now.csv", rows))
    before = rsid.read(write_csv(tmp_path / "before.csv", list(earlier))) if earlier else []
    rsid._brands(trains)
    rsid._brands(before)
    ctx = rsid.Context(rsid.groups(str(tmp_path)), rsid.Places())
    got = rsid.suggest(trains, rsid.check(trains, before, ctx), rsid.match_earlier(trains, before, ctx), ctx)
    return {t.train: got.get(id(t), "") for t in trains}


def test_audit5_a_suggested_rsid_is_one_journeys_on_every_day_and_no_other_trains(tmp_path):
    """STK-17: a journey's SX and SO trains were offered different numbers, and a number kept from the earlier
    timetable was offered to another train as well."""
    got = suggested(tmp_path, [row("", "1A02BS", "SX", "06:00"), row("", "1A02BT", "SO", "06:00", uid="P2")])
    assert got["1A02BS"] and got["1A02BS"] == got["1A02BT"]
    first = got["1A02BS"]
    got = suggested(tmp_path, [row("", "1A02BS", "SX", "06:00"), row("", "1C12BS", "SX", "09:00")],
                    [row(first, "1C12BS", "SX", "09:00")])
    assert got["1C12BS"] == first and got["1A02BS"] not in ("", first)


def test_a_trains_versions_for_other_days_and_dates_share_its_number(tmp_path):
    """(5.0.91) A version more than five minutes from the others, or turned short, had a number of its own."""
    def dated(full, dep, first, last, d="London Victoria"):
        return {**row(full, "1A02BS", "SX", dep, d=d, uid=f"P{first[:5]}"), "From": first, "To": last}
    split = [dated("", "06:00", "14/12/2026", "26/02/2027"), dated("", "06:12", "01/03/2027", "02/04/2027"),
             dated("", "05:40", "05/04/2027", "30/04/2027", d="Gatwick Airport"),
             row("", "1A02BT", "SO", "06:14", uid="PSO"), row("", "1A02BU", "Su", "05:50", uid="PSU"),
             row("", "1A06BS", "SX", "06:30")]
    trains = rsid.read(write_csv(tmp_path / "now.csv", split))
    rsid._brands(trains)
    ctx = rsid.Context(rsid.groups(str(tmp_path)), rsid.Places())

    def numbers(earlier=()):
        return [f.now.number for f in sorted(rsid.fill(trains, earlier, ctx), key=lambda f: trains.index(f.was))]
    given = numbers()
    assert given[0] and len(set(given[:5])) == 1 and given[5] not in ("", given[0])
    # only the first period is near enough to be found in the earlier timetable: the rest follow it, not the file's own
    earlier = rsid.read(write_csv(tmp_path / "before.csv", [row("SN027600", "1A02BS", "SX", "05:58")]))
    rsid._brands(earlier)
    trains[1].number = "0250"
    assert numbers(earlier)[:5] == ["0276"] * 5


def test_a_sunday_ranges_number_matches_the_weekday_one(tmp_path):
    """(5.0.91) The process document: the equivalent code within the Sunday range."""
    got = suggested(tmp_path, [
        row("", "1G15BR", "Su", "09:12", o="Gatwick Airport", service=GX),
        row("", "1G15BS", "SX", "09:23", o="Gatwick Airport", service=GX)])
    assert got["1G15BR"] == "GX6" + got["1G15BS"][3:]


def test_a_weekend_train_far_from_its_headcode_takes_the_path_it_runs_in(tmp_path):
    """(5.0.91) Half an hour from the weekday 1W84, a Saturday 1W84 in the weekday 1W82's path takes its number."""
    got = suggested(tmp_path, [row("", "1W82BS", "SX", "15:30"), row("", "1W84BS", "SX", "16:00"),
                               row("", "1W84BT", "SO", "15:30", uid="PSO")])
    assert got["1W84BT"] == got["1W82BS"] != got["1W84BS"]


def test_a_full_range_gives_a_number_used_on_other_days_only(tmp_path):
    """(5.0.91) A number need only be a train's own on the day: trains were left with none once a range's fifty odd
    (or even) numbers had each been used on some day."""
    def seaford(days, n):                              # (thirty a day, the Saturday ones never near a weekday one)
        at = 6 * 60 + n * 20 + (10 if days == "SO" else 0)
        return row("", f"2{'C' if days == 'SX' else 'D'}{n * 2:02d}B{days[1]}", days, f"{at // 60:02d}:{at % 60:02d}",
                   o="Seaford", d="Brighton", uid=f"P{days}{n}")
    trains = rsid.read(write_csv(tmp_path / "now.csv", [
        seaford(days, n) for days in ("SX", "SO") for n in range(30)]))
    rsid._brands(trains)
    ctx = rsid.Context(rsid.groups(str(tmp_path)), rsid.Places())
    got = [f.now for f in rsid.fill(trains, [], ctx)]
    assert all(t.number for t in got)
    for days in (frozenset(range(5)), frozenset({5})):
        assert len({t.number for t in got if t.days == days}) == 30


def test_a_file_with_only_other_operators_trains_says_nothing_was_checked(tmp_path):
    """(5.0.46) It was worked out before the trains had their brands, so it was never said for such a file."""
    other = [row("", "1A02BS", "SX", "06:00", service="24462000"), row("", "5D10BS", "SX", "16:00", cat="EE")]
    nothing = "Warning: Nothing was checked: there is no GTR passenger train in the file."
    done = rsid.run(write_csv(tmp_path / "other.csv", other), out_dir=str(tmp_path))
    assert done.warnings == [nothing] and done.issues == []
    done = rsid.run(write_csv(tmp_path / "one.csv", [*other, WORLD[0]]), out_dir=str(tmp_path))
    assert nothing not in done.warnings


def test_audit5_rows_with_dates_or_days_that_cannot_be_read_are_said(tmp_path):
    """STK-13: they were dropped and nothing said so, and the file passed."""
    rows = [row("SN020200", "1A02BS", "SX", "06:00"), dict(row("SN020400", "1A04BS", "SX", "06:30"), From="week 1"),
            dict(row("SN020600", "1A06BS", "SX", "07:00"), From="2026-12-14 00:00:00", To="14 May 2027"),
            dict(row("SN020800", "1A08BS", "SX", "07:30"), Days="??")]
    done = rsid.run(write_csv(tmp_path / "now.csv", rows), "", str(tmp_path), "out", where=str(tmp_path))
    assert done.warnings[:2] == [
        "Warning: 1 train has dates the app cannot read (row 3), so it is not checked.",
        "Warning: 1 train has a day code the app cannot read (row 5), so it is not checked against other trains."]
    assert [t.train for t in rsid.read(str(tmp_path / "now.csv"))] == ["1A02BS", "1A06BS", "1A08BS"]


def filled(tmp_path, rows, earlier=()):
    """{train ID: (number, where it came from)} once every blank RSID is filled in, and the trains as they then are."""
    trains = rsid.read(write_csv(tmp_path / "now.csv", rows))
    before = rsid.read(write_csv(tmp_path / "before.csv", list(earlier))) if earlier else []
    rsid._brands(trains)
    rsid._brands(before)
    got = rsid.fill(trains, before, rsid.Context(rsid.groups(str(tmp_path)), rsid.Places()))
    return {(f.was.train, f.was.plan): (f.now.number, f.source) for f in got}, [f.now for f in got]


@pytest.mark.parametrize("change, source", [
    (dict(uid="P11111", stp="O", dep="08:20"), None),                               # an STP change of the train
    (dict(uid="Q99999", head="1N08BS", chars="Q", stp="P"), "Its base path"),       # its Q path
])
def test_a_train_that_stands_for_another_takes_its_number_and_is_no_clash(tmp_path, change, source):
    """(5.0.95) Each was given a number of its own, which the check then listed."""
    ltp = row("SN020800", "1A08BS", "SX", "08:00", uid="P11111")
    got, _now = filled(tmp_path, [ltp, stp_rows("", **change)])
    assert {number for number, _why in got.values()} == {"0208"}
    assert source is None or source in [why for _n, why in got.values()]


def test_a_train_added_for_a_cancelled_one_is_given_its_number(tmp_path):
    ltp = row("SN020800", "1A08BS", "SX", "08:00", uid="P11111")
    cancel = stp_rows("", uid="P11111", stp="C")
    new = stp_rows("", head="2A08BS", dep="08:10", uid="N22222", stp="N", d="Haywards Heath")
    got, _now = filled(tmp_path, [ltp, cancel, new])
    assert got["2A08BS", "N"] == ("0208", "The cancelled train it runs in place of")


def test_a_number_two_trains_have_on_one_day_in_the_earlier_list_goes_to_one_of_them(tmp_path):
    """(5.0.95) Both were given it, so the copy had a number used twice."""
    pair = [row("", "1A08BS", "SX", "08:00", uid="P1"), row("", "1C20BS", "SX", "10:30", uid="P2")]
    was = [dict(r, **{"Full RSID": "SN020800"}) for r in pair]
    got, now = filled(tmp_path, pair, was)
    assert sorted(number == "0208" for number, _why in got.values()) == [False, True]
    assert all(t.number for t in now)


def test_portions_whose_partner_has_another_number_are_named(tmp_path):
    alone = row("SN020801", "1A08BS", "SX", "08:00", uid="P1")
    paired = [row("SN021001", "1A10BS", "SX", "08:30", uid="P2"), row("SN021002", "1B10BS", "SX", "08:35", uid="P3")]
    trains = rsid.read(write_csv(tmp_path / "now.csv", [alone, *paired]))
    rsid._brands(trains)
    assert [t.train for t in rsid.unpaired(trains)] == ["1A08BS"]
