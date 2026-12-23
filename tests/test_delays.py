"""Network Rail's delay attribution files on the network (rstools.mapdata.delays, stretches). Synthetic rows only."""
from __future__ import annotations

import csv
import io
import zipfile

import pytest

from rstools.mapdata import delays as D
from rstools.mapdata import stretches as S

HEADER = ["FINANCIAL_YEAR_AND_PERIOD", "ORIGIN_DEPARTURE_DATE", "TRUST_TRAIN_ID_AFFECTED", "OPERATOR_AFFECTED",
          "SERVICE_GROUP_CODE_AFFECTED", "INCIDENT_REASON", "REACT_REASON", "EVENT_TYPE", "START_STANOX",
          "END_STANOX", "EVENT_DATETIME", "PFPI_MINUTES"]
BRIGHTON, PRESTON_PARK, BURGESS_HILL, NOWHERE = "87980", "87975", "87971", "00001"


def rows():
    return [
        ["2025/26_P01", "01-APR-2025", "871A23MZ01", "ET", "ET01", "IA", "", "A", BRIGHTON, PRESTON_PARK,
         "01-APR-2025 07:43", "12"],
        ["2025/26_P01", "01-APR-2025", "871A25MZ01", "ET", "ET01", "IA", "YI", "M", PRESTON_PARK, BRIGHTON,
         "01-APR-2025 08:10", "3"],
        ["2025/26_P01", "02-APR-2025", "872B10MZ02", "HU", "HU02", "XW", "", "A", PRESTON_PARK, BURGESS_HILL,
         "02-APR-2025 17:05", "5"],
        ["2025/26_P01", "02-APR-2025", "872B10MZ02", "HU", "HU02", "XW", "", "C", PRESTON_PARK, BURGESS_HILL,
         "02-APR-2025 17:30", "9"],                                     # a cancellation: left out
        ["2025/26_P01", "03-APR-2025", "873C10MZ03", "ET", "ET02", "MN", "", "A", NOWHERE, NOWHERE,
         "03-APR-2025 23:00", "4"],                                     # not on the map
        ["2025/26_P01", "03-APR-2025", "873C11MZ03", "ET", "ET02", "TG", "", "A", BURGESS_HILL, "",
         "03-APR-2025 12:00", "0"]]                                    # no minutes: left out


def write(path, header=HEADER, data=None):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows() if data is None else data)
    return str(path)


def test_delays_are_read_by_stretch_operator_hour_and_cause(tmp_path):
    found = D.read([write(tmp_path / "p01.csv")])
    assert found.rows == 6 and found.left_out == 2 and (found.first, found.last) == ("2025-04-01", "2025-04-03")
    sec = found.sections[(BRIGHTON, PRESTON_PARK, "ET")]
    assert sec.minutes == 12 and sec.delays == 1 and sec.hours[7] == 12
    assert dict(sec.causes) == {"Network Rail infrastructure": 12} and dict(sec.reasons) == {"IA": 12}
    back = found.sections[(PRESTON_PARK, BRIGHTON, "ET")]
    assert dict(back.causes) == {"Reactionary": 3}
    assert dict(found.operators) == {"ET": 19, "HU": 5}


def test_headers_are_matched_by_name_and_a_wrong_file_is_refused(tmp_path):
    spaced = ["Operator Affected", "Event Type", "Start Stanox", "End Stanox", "Event Datetime", "PfPI Minutes"]
    path = write(tmp_path / "spaced.csv", spaced, [["ET", "A", BRIGHTON, PRESTON_PARK, "2025-04-01 07:43:00", "7"]])
    found = D.read([path])
    assert found.sections[(BRIGHTON, PRESTON_PARK, "ET")].hours[7] == 7 and found.first == "2025-04-01"
    with pytest.raises(D.DelayFileError, match="no start STANOX, PfPI minutes column"):
        D.read([write(tmp_path / "other.csv", ["A", "End Stanox"], [["1", "2"]])])


def test_a_zip_of_period_files_is_read_after_its_checks(tmp_path, monkeypatch):
    buf = io.StringIO()
    csv.writer(buf).writerows([HEADER] + rows())
    z = tmp_path / "year.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as out:
        out.writestr("P01.csv", buf.getvalue())
        out.writestr("P02.csv", buf.getvalue())
        out.writestr("notes.pdf", b"%PDF")
    found = D.read([str(z)])
    assert found.files == ["P01.csv", "P02.csv"] and found.operators["ET"] == 38
    from rstools import limits
    real = limits.get
    # a CSV larger than any part of an Office file is still read (audit 4: a zipped year was refused as "not a
    # genuine Office file"); the delay file's own limit is what counts
    monkeypatch.setattr(limits, "get", lambda name: 10 if name in ("ZIP_PART_LIMIT", "ZIP_TOTAL_LIMIT") else
                        real(name))
    assert D.read([str(z)]).operators["ET"] == 38
    monkeypatch.setattr(limits, "get", lambda name: 10 if name == "DELAYS_MAX_BYTES" else real(name))
    with pytest.raises(D.DelayFileError, match="larger than the .* the File limits allow"):
        D.read([str(z)])


def test_delays_become_stretches_along_the_rails_coloured_by_minutes(tmp_path):
    from rstools.network import model
    found = D.read([write(tmp_path / "p01.csv")])
    net = model.railway_only()
    placer = S.Placer(net, way=lambda a, b: [a, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), b])
    got, lost = D.stretches(found, placer)
    assert lost == 4 and len(got) == 2                                  # (Brighton both ways: one stretch)
    worst = got[-1]
    assert worst.card[0] == ("Delays: Brighton \u2013 Preston Park", "title")
    assert worst.card[1][0] == "15 minutes in 2 delays"
    assert worst.level > got[0].level and len(worst.way) == 3 and worst.colour == S.COLOURS[worst.level]
    assert "Worst hour: 07:00 to 08:00" in [t for t, _k in worst.card]
    peak, _lost = D.stretches(found, placer, hours=D.HOURS["evening"])
    assert [s.card[0][0] for s in peak] == ["Delays: Preston Park \u2013 Burgess Hill"]
    theirs, _lost = D.stretches(found, placer, operators=["hu"])
    assert [s.card[1][0] for s in theirs] == ["5 minutes in 1 delay"]
    night, _lost = D.stretches(found, placer, hours=D.HOURS["night"])
    assert night == []                                                 # (23:00's delay is not on the map)
    assert D.summary(found, got, lost).startswith("Delays from 01/04/2025 to 03/04/2025: 24 minutes in the file; "
                                                  "2 stretches shown (4 minutes at places not on the map).")


def test_levels_share_the_colours_out_by_quantile():
    level = S.levels([1, 2, 3, 4, 5, 100, 200, 300, 400, 500])
    assert level(1) == 0 and level(500) == S.LEVELS - 1 and level(0) == 0
    assert S.levels([])(10) == 0


def test_minutes_that_are_not_a_number_are_left_out(tmp_path):
    """'nan', 'inf' and '1e999' read as floats; they used to reach round() on the window's thread and fail
    (audit 4)."""
    data = rows()[:1] + [r[:11] + [m] for r in rows()[:1] for m in ("nan", "inf", "1e999", "-inf")]
    found = D.read([write(tmp_path / "p01.csv", data=data)])
    assert found.rows == 5 and found.left_out == 4
    assert found.sections[(BRIGHTON, PRESTON_PARK, "ET")].minutes == 12


def test_audit5_an_stp_of_one_journey_leaves_the_other_journey_of_its_headcode_running():
    """Audit 5 (EN-3): STP over LTP was decided by headcode, so an STP of the 07:00 2A01 also took the 19:00 2A01
    (its own train ID, 2A01B) off those dates."""
    import datetime as dt
    from rstools.livefeed import delays as D
    from rstools.stationbook import Call, Train

    def train(tid, plan, dep):
        return Train(tid, {0, 1, 2, 3, 4}, plan, [Call("BTN", None, None, dep, dep, "1", True, True),
                                                  Call("VIC", dep + 3600, dep + 3600, None, None, "2", True, True)],
                     "2026-12-01", "2026-12-31")
    am_ltp, am_stp = train("2A01", "LTP", 7 * 3600), train("2A01", "STP", 7 * 3600 + 300)
    pm = train("2A01B", "LTP", 19 * 3600)
    versions = [D.Version(D.Service("2A01", "BTN", "VIC", t.calls[0].dep, t.calls[1].arr), ("2A",), t)
                for t in (am_ltp, am_stp, pm)]
    on = D.running_on(versions, dt.date(2026, 12, 14))
    assert sorted((v.train.id, v.train.plan) for v in on) == [("2A01", "STP"), ("2A01B", "LTP")]


def test_audit5_late_day_after_day_counts_a_station_once_when_hsp_and_live_days_mix():
    """Audit 5 (EN-6): HSP names a station by CRS and Live by TIPLOC, so one station became two rows and neither
    reached the three days a row needs."""
    import datetime as dt
    from rstools.livefeed import delays as D
    svc = D.Service("1A10", "BRGHTN", "HYWRDSH", 8 * 3600, 8 * 3600 + 1200)
    days = []
    for k in range(4):
        date = dt.date(2026, 11, 2) + dt.timedelta(k)
        if k < 2:
            pts = [D.Point("BTN", True, 28800, None, 28800, 0), D.Point("HHE", True, 30000, None, 30300, 300)]
            days.append(D.Day(svc, date, D.HSP, pts, 300))
        else:
            pts = [D.Point("BRGHTN", True, 28800, 28800, 28800, 0),
                   D.Point("HYWRDSH", True, 30000, 30000, 30300, 300)]
            days.append(D.Day(svc, date, D.LIVE, pts, 300))
    rows = D.late_daily(D.Found([], {svc: 4}, days, lambda x: x))
    assert rows == [["1A10", "08:00", "HHE", 4, 4, 5.0]]
