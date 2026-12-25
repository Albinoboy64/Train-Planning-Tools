"""Where trains wait at signals (rstools.livefeed.waits, 5.0.56), on made-up train describer messages for the real
signals T416, T412, T408 and T404 (Up line north of Preston Park) and the made-up crowding plan's route."""
import datetime as dt
import gzip
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import TrainPlanningTools as app
import test_crowding as C
from rstools.livefeed import waits as W

BERTHS = ("0416", "0412", "0408", "0404")


def _ms(day, hour, minute=0, sec=0):
    return int(dt.datetime(2026, 12, day, hour, minute, sec, tzinfo=dt.timezone.utc).timestamp() * 1000)


def _messages(days=(10, 11), trains=8):
    """A train every 10 minutes from 07:00, 40 s a berth, every other one held 3 minutes more at T408 from 08:00;
    another area is heard every 30 seconds, so the recording has no gap."""
    out = []
    for day in days:
        for n in range(trains * 2):
            t = _ms(day, 7) + n * 600000
            code = f"1A{n:02d}"
            held = 180 if t >= _ms(day, 8) and n % 2 == 0 else 0
            for k, (a, b) in enumerate(zip(("0420", *BERTHS), (*BERTHS, "0400"))):
                out.append((t + (k * 40 + (held if k > 2 else 0)) * 1000, "TB", "CA", a, b, code))
        out += [(_ms(day, 7) + s * 1000, "ZZ", "CA", "0001", "0002", "9Z99") for s in range(0, 11000, 30)]
    return sorted(out)


def write_recordings(folder, messages=None):
    where = os.path.join(folder, "td-recordings")
    os.makedirs(where, exist_ok=True)
    days = {}
    for m in messages if messages is not None else _messages():
        days.setdefault(dt.datetime.fromtimestamp(m[0] / 1000, dt.timezone.utc).date().isoformat(), []).append(m)
    for day, rows in days.items():
        with open(os.path.join(where, f"td-{day}.txt.gz"), "wb") as fh:
            fh.write(gzip.compress("".join("\t".join(map(str, r)) + "\n" for r in rows).encode(), mtime=0))
    steps = [{"TD": "TB", "FROMBERTH": a, "TOBERTH": b, "STANOX": "87975", "PLATFORM": "", "EVENT": "A"}
             for a, b in zip(BERTHS, BERTHS[1:])]
    with open(os.path.join(folder, "smart.json.gz"), "wb") as fh:
        fh.write(gzip.compress(json.dumps({"BERTHDATA": steps}).encode(), mtime=0))
    return where


def make_smoke(folder):
    """The smoke list's recordings, for the crowding run's plan."""
    write_recordings(os.path.join(folder, "waits"))


def test_trains_held_at_a_signal_are_listed_by_hour(tmp_path, monkeypatch, capsys):
    import openpyxl
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    xml, where = C.write_plan(str(tmp_path)), write_recordings(str(tmp_path / "live"))
    app.main(["signal-waits", "--xml", xml, "--recordings", where, "--out", str(tmp_path), "--name", "w"])
    said = capsys.readouterr().out
    assert "10 trains held at 1 signal, from 2 days of recordings." in said
    assert "Warning: Made from 2 days of recordings only" in said
    wb = openpyxl.load_workbook(tmp_path / "w.xlsx")
    assert tuple(wb.sheetnames) == W.TABS
    assert "Made from 2 days" in wb[W.TABS[0]]["A2"].value                  # (the limits in the report itself)
    rows = [[c.value for c in r] for r in wb[W.TABS[0]].iter_rows(min_row=4)]
    assert rows[0][0] == "T408" and rows[0][3:6] == ["Up", "TB", "0408"]
    assert rows[0][6:15] == [32, 10, 31, 40, 30, 3, 3, 2, "08, 09"]
    hours = [c.value for c in wb[W.TABS[1]][4]]
    assert hours[6 + 7] == 0 and hours[6 + 8] == 6 and hours[6 + 9] == 4 and hours[6 + 12] is None
    assert wb[W.TABS[3]]["A4"].value == "TB"


def test_a_gap_in_the_recording_times_no_train():
    msgs = [(0, "TB", "CA", "1", "2", "1A00"), (30000, "TB", "CA", "2", "3", "1A00"),
            (500000, "TB", "CA", "3", "4", "1A00"),                         # (Live was off between)
            (520000, "TB", "CC", "", "5", "1B00"), (530000, "TB", "CA", "5", "6", "1B00"),      # (put in by hand)
            (540000, "TB", "CA", "4", "7", "1C00")]                         # (another train stepped out)
    got = W.hear(msgs, lambda area, berth: True)
    assert {k[1]: list(s.secs) for k, s in got.stays.items() if len(s.secs)} == {"2": [30.0]}
    assert sum(got.secs.values()) == pytest.approx(70.0)


def test_uk_time_and_days_chosen():
    assert W.uk(_ms(10, 7)).hour == 7
    summer = dt.datetime(2026, 7, 1, 23, 30, tzinfo=dt.timezone.utc).timestamp() * 1000
    assert (W.uk(summer).day, W.uk(summer).hour) == (2, 0)
    got = W.hear(_messages(), lambda a, b: a == "TB", lambda d: d.day == 11)
    assert list(got.hours) == [dt.date(2026, 12, 11)] and len(got.stays["TB", "0408"].secs) == 16


def test_enough_days_take_the_warning_away():
    heard = W.Heard(hours={dt.date(2026, 12, 1) + dt.timedelta(n): {7} for n in range(W.ENOUGH_DAYS)})
    assert W.thin(heard) == ""
    heard.hours.popitem()
    assert "9 days" in W.thin(heard)


@pytest.mark.parametrize("more, code, said", [
    ([], 1, "No train describer recordings are kept"), (["--days", "??"], 2, "days-run code"),
    (["--dates", "2026-12-11:2026-12-10"], 2, "wrong way round"),
    (["--recordings", "nowhere"], 2, "could not be found")])
def test_what_is_missing_is_said(tmp_path, monkeypatch, capsys, more, code, said):
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    with pytest.raises(SystemExit) as stopped:
        app.main(["signal-waits", "--xml", C.write_plan(str(tmp_path)), "--out", str(tmp_path), *more])
    told = capsys.readouterr()
    assert stopped.value.code == code and said in told.out + told.err


def test_recordings_without_the_list_of_berths_are_said(tmp_path, monkeypatch):
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    where = write_recordings(str(tmp_path / "live"))
    os.remove(tmp_path / "live" / "smart.json.gz")
    with pytest.raises(W.WaitsError, match="list of berths"):
        W.run(C.write_plan(str(tmp_path)), str(tmp_path), folder=where)
