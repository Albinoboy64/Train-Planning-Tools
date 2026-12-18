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
        "Reservations", "Accommodation", "Service", "TOC", "Bid/Offer Status", "From", "To"]
SN, GX, TL = "24747000", "24617000", "22720000"          # service codes of Southern, Gatwick Express, Thameslink
SX = ("14/12/2026", "14/05/2027")
SO = ("19/12/2026", "15/05/2027")
SU = ("13/12/2026", "09/05/2027")
DATES = {"SX": SX, "SO": SO, "Su": SU}


def row(full, head, days, dep, o="Brighton", d="London Victoria", sector="", chars="D", uid="", cat="XX",
        service=SN, status="OF - Offer from NR (Firm)"):
    first, last = DATES[days]
    return {"Full RSID": full, "Headcode": head, "Days": days, "Work Dep": dep, "Origin": o, "Destination": d,
            "RSID Headcode": str(int(full[2:6])) if full else "", "Business Sector": sector, "Operating Chars": chars,
            "TSDB UID": uid or "P" + head[:4], "Train Category": cat, "Service": service, "Bid/Offer Status": status,
            "From": first, "To": last}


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
    row("TL309100", "9N01BS", "SX", "00:14", o="Bedford", d="Three Bridges", service=TL, chars="Q"),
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
        ("9N01BS", "Check", "Used twice"),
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
    assert "one is a Q path" in said[("9N01BS", "Used twice")]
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
    assert issues_of(rsid.check(trains)) == [("1G20BS", "Error", "No RSID")]


def test_the_run_saves_a_workbook_with_the_issues_and_every_train(tmp_path):
    import openpyxl
    done = rsid.run(write_csv(tmp_path / "rsids.csv", WORLD), out_dir=str(tmp_path), name="RSID check")
    assert os.path.basename(done.path) == "RSID check.xlsx"
    assert done.summary == "17 of 18 passenger trains have an RSID; 5 errors, 4 to check."
    wb = openpyxl.load_workbook(done.path)
    assert wb.sheetnames == ["Summary", "RSID Issues", "Trains"]
    rows = [r for r in wb["Trains"].iter_rows(min_row=4, values_only=True) if r[0]]
    assert len(rows) == 18 and ("1A02BS", "SX") == rows[0][:2]
    assert rows[0][9:11] == ("SN020200", "London to Brighton")
    again = rsid.run(write_csv(tmp_path / "rsids.csv", WORLD), out_dir=str(tmp_path), name="RSID check")
    assert os.path.basename(again.path) != "RSID check.xlsx"            # (never over the first)


def test_a_list_without_its_columns_says_which_are_missing(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("Headcode,Days\n1A02BS,SX\n", encoding="utf-8")
    with pytest.raises(rsid.RsidError, match="has no first, last, full RSID column"):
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
    assert all(x.count("\t") == 2 for x in lines if not x.startswith("rsid_range"))


def test_days_read_as_planners_write_them():
    assert [rsid.days_words(d) for d in ({0, 1, 2, 3}, {1, 2, 3, 4}, {0}, {5}, {6}, set(range(6)), set(range(7)))] \
        == ["FSX", "MSX", "MO", "SO", "Su", "SuX", "Daily"]


def test_the_timing_task_checks_its_boxes_and_takes_dropped_files(tmp_path):
    vpt = vpt_fixture.write(tmp_path / "plan.vpt", "20261213", "20270515", [])
    state = choices.defaults()
    assert choices.check_rsids(state) == "Choose the VPT or RSID list."
    state["rs_file"] = str(tmp_path / "gone.vpt")
    assert choices.check_rsids(state).startswith("This file could not be found")
    state["rs_file"] = vpt
    assert choices.check_rsids(state) == ""
    assert choices.layout(choices.RSID, "timetables").run_text == "Check RSIDs"
    assert choices.name_hint(choices.RSID, "", "", "", "", state) == "RSID check – plan"
    assert choices.drop_route([vpt], choices.RSID) == "rsids"
    assert choices.place_rsids([vpt, "b.csv"]).files == {"file": vpt, "earlier": "b.csv"}
    assert choices.place_rsids([vpt], filled=["file"]).files == {"earlier": vpt}
    assert choices.place_rsids(["x.pdf"]).warning == choices.RS_DROP
