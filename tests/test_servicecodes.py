"""Network Rail's train service codes (rstools.livefeed.servicecodes): a made-up TSC file in Network Rail's layout,
the list the app ships, and trains named by their service in Live trains and on the track map."""
import datetime as dt
import gzip
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.livefeed import servicecodes as sc  # noqa: E402

HEAD = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<ns2:TSCData xmlns:ns2="http://tempuri.org/XMLSchema.xsd">\n')


def item(code, year, desc, toc):
    return (f"<ns2:TSCDataItem><ns2:TrainServiceCode>{code}</ns2:TrainServiceCode><ns2:Year>{year}</ns2:Year>"
            f"<ns2:TSCDescription>{desc}</ns2:TSCDescription><ns2:Sector>88</ns2:Sector>"
            f"<ns2:SubSector>1</ns2:SubSector><ns2:SectorCode>TL</ns2:SectorCode><ns2:TOCCode>{toc}</ns2:TOCCode>"
            "</ns2:TSCDataItem>\n")


def tsc_file(path, items, zipped=True):
    text = (HEAD + "".join(items) + "</ns2:TSCData>\n").encode("utf-8")
    if zipped:
        with gzip.open(path, "wb") as fh:
            fh.write(text)
    else:
        with open(path, "wb") as fh:
            fh.write(text)
    return str(path)


@pytest.fixture(autouse=True)
def fresh():
    sc.forget()
    yield
    sc.forget()


def test_each_codes_latest_year_is_kept(tmp_path):
    path = tsc_file(tmp_path / "TSC20261204.xml.gz", [
        item("24747000", 27, "LONDON - BRIGHTON", "SN"), item("24747000", 28, "LONDON - BRIGHTON (SOUTHERN)", "SN"),
        item("24747000", 26, "OLD NAME", "SN"), item("51120920", 28, "DBC UK: TUNSTEAD - WASHWOOD HEATH", "ZZ"),
        item("123", 28, "NOT A CODE", "ZZ"), item("22721000", 5, "TL &amp; BML", "TL")])
    got = sc.read(path)
    assert sorted(got) == ["22721000", "24747000", "51120920"]
    assert got["24747000"] == sc.Service("24747000", "LONDON - BRIGHTON (SOUTHERN)", "SN", "88")
    assert got["22721000"].description == "TL & BML"
    plain = tsc_file(tmp_path / "plain.xml", [item("24747000", 28, "X", "SN")], zipped=False)
    assert sc.read(plain)["24747000"].description == "X"
    out = sc.save(got, str(tmp_path / "codes.json.gz"))
    assert sc._load_built_in(out) == got


def test_files_that_are_not_the_list_are_refused_in_plain_words(tmp_path):
    with pytest.raises(OSError, match="could not be found"):
        sc.read(str(tmp_path / "none.xml.gz"))
    with pytest.raises(OSError, match="has no train service codes"):
        sc.read(tsc_file(tmp_path / "empty.xml.gz", []))
    bad = tmp_path / "bad.xml"
    bad.write_bytes(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>')
    with pytest.raises(OSError, match="could not be read as Network Rail's train service codes list"):
        sc.read(str(bad))
    broken = tmp_path / "broken.xml.gz"
    broken.write_bytes(b"\x1f\x8bnot really gzip")
    with pytest.raises(OSError, match="could not be read"):
        sc.read(str(broken))


def test_the_built_in_list_and_a_newer_copy_chosen_in_settings(tmp_path):
    built_in = sc.codes("")
    assert len(built_in) > 1000                                       # (Network Rail's list of 4 December 2026)
    assert sc.service_text("24747000", "") == "Service 24747000: LONDON - BRIGHTON (SOUTHERN)"
    assert sc.lookup("24969000", "").operator == "GX"
    assert sc.service_text("00000001", "") == "Service 00000001" and sc.service_text("", "") == ""
    newer = tsc_file(tmp_path / "TSC.xml.gz", [item("24747000", 29, "LONDON - BRIGHTON (NEW)", "SN")])
    assert sc.service_text("24747000", newer) == "Service 24747000: LONDON - BRIGHTON (NEW)"
    assert sc.codes(str(tmp_path / "gone.xml.gz")) == built_in      # a file that cannot be read: the built-in list
    from rstools.livefeed import account
    where = str(tmp_path / "livefeed.json")
    account.set_service_codes_file(newer, where)
    assert account.service_codes_file(where) == newer


def _feed(service="24747000"):
    return {"JsonScheduleV1": {"CIF_train_uid": "A1", "CIF_stp_indicator": "P", "schedule_start_date": "2026-12-01",
                               "schedule_end_date": "2027-05-15", "schedule_days_runs": "1111111", "atoc_code": "SN",
                               "schedule_segment": {"signalling_id": "1A23", "CIF_train_service_code": service,
                                                    "schedule_location": [
                                                        {"tiploc_code": "TESTA", "departure": "0800"},
                                                        {"tiploc_code": "TESTB", "arrival": "0830"}]}}}


def test_network_rails_timetable_keeps_each_trains_service_code(tmp_path):
    from rstools.livefeed import schedule
    day = dt.date(2026, 12, 7)
    (p,) = schedule.day_plans([_feed()], day)
    assert p.service == "24747000"
    assert schedule.day_plans([_feed("not one")], day)[0].service == ""
    schedule.save_day([p], day, str(tmp_path))
    (again,) = schedule.load_day(day, str(tmp_path)) or []
    assert again.service == "24747000"                                  # (a day kept before 4.35.20 reads as '')


def test_live_trains_and_other_operators_are_named_by_their_service(tmp_path):
    from rstools.livefeed import onmap, schedule
    from rstools.trackmap import follow, otherops
    (plan,) = schedule.day_plans([_feed()], dt.date(2026, 12, 7))
    assert onmap._service_text(plan) == "Service 24747000: LONDON - BRIGHTON (SOUTHERN)"
    assert onmap._service_text(schedule.Plan("X", "1A01", "SN")) == ""
    plan.operator = "ZZ"
    (r,) = otherops.national_routes([plan], 0, {"TESTA"})
    assert r.service == "24747000"

    class Run:
        moving, to, frm = True, "Test B", "Test A"
    rows = [t for t, _k in follow.run_card(r, Run(), 8 * 3600, str)]
    assert rows[1] == "Service 24747000: LONDON - BRIGHTON (SOUTHERN)" and rows[2] == "On its way to Test B"
    import others_fixture as f
    cif = f.southeastern_cif(str(tmp_path / "se.cif"))                # (its trains' code is 12345678)
    routes = otherops.routes_on([cif], 0)
    assert routes and {x.service for x in routes} == {"12345678"}
    assert [t for t, _k in follow.run_card(routes[0], Run(), 0, str)][1] == "Service 12345678"


def test_freight_and_engineering_trains_are_told_apart_by_their_service_codes_sector(monkeypatch):
    """Every freight company runs as 'ZZ' in Network Rail's timetable: its service code's TRUST sector names it.
    Heritage and charter operators keep their own codes, an unknown 'ZZ' is 'freight and other', and a train with no
    operator is not known."""
    from rstools.trackmap import operators as ops
    found = {"51464580": sc.Service("51464580", "GBRf Construction Materials", "ZZ", "54"),
             "55000000": sc.Service("55000000", "DBC UK: REDCAR - MARGAM", "ZZ", "5"),
             "54761000": sc.Service("54761000", "SANDITE", "ZZ", "82"),
             "11111111": sc.Service("11111111", "A NEW COMPANY", "ZZ", "101")}
    monkeypatch.setattr(sc, "lookup", lambda code, chosen=None: found.get(code))
    assert ops.operator_key("ZZ", "51464580") == "GB Railfreight"
    assert ops.key_name(ops.operator_key("ZZ", "55000000")) == "DB Cargo"
    assert ops.key_group(ops.operator_key("ZZ", "54761000")) == ops.ENGINEERING
    assert ops.operator_key("ZZ", "11111111") == ops.operator_key("ZZ") == "ZZ"
    assert ops.key_group("WR") == ops.key_group("LS") == ops.CHARTER
    assert ops.operator_key("") == ops.NOT_KNOWN and ops.key_name(ops.NOT_KNOWN) == "Operator not known"
    assert ops.operator_key("pe") == "GB Railfreight"                      # (GB Railfreight's own code)
    assert ops.operator_key("My file") == "My file" and ops.key_group("My file") == ops.OTHER
    assert ops.key_order(["DB Cargo", "SE", "GN", "SN", "NR", "WR", "?"], {"SE": 1}) == [
        "SN", "GN", "SE", "WR", "DB Cargo", "NR", "?"]


def test_every_operator_has_a_name_colour_and_group_and_no_two_share_a_colour():
    from rstools.trackmap import operators as ops
    colours = [c for _n, c, _g in ops.NATIONAL.values()]
    assert len(set(colours)) == len(colours)
    assert all(g in ops.GROUPS and n and c.startswith("#") for n, c, g in ops.NATIONAL.values())
    assert set(ops._SECTORS.values()) <= set(ops.NATIONAL) and set(ops._CODE_ALIASES.values()) <= set(ops.NATIONAL)


def test_a_list_kept_before_sectors_takes_them_from_the_built_in_one():
    old = {"51464580": sc.Service("51464580", "GBRf Construction Materials", "ZZ")}
    assert sc._with_sectors(old)["51464580"].sector == "54"
