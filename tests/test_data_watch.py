"""The weekly map data watcher (packaging/data_watch.py): what changed in NaPTAN's stations, which data sets are due
for a refresh, NaPTAN's date written, and its words. Made-up station lists only, no download."""
import datetime
import pathlib
import shutil

import data_watch


def test_station_changes_are_listed_by_kind():
    old = {"AAA": ("Alpha", 500000.0, 100000.0), "BBB": ("Beta", 510000.0, 100000.0),
           "CCC": ("Gamma", 520000.0, 100000.0), "DDD": ("Delta", 530000.0, 100000.0)}
    new = {"AAA": ("Alpha", 500005.0, 100000.0), "BBB": ("Beta", 510050.0, 100000.0),
           "CCC": ("Gamma Halt", 520000.0, 100000.0), "EEE": ("Epsilon", 540000.0, 100000.0)}
    got = data_watch.compare(old, new)
    assert got == {"added": ["Epsilon"], "gone": ["Delta"], "moved": ["Beta"], "renamed": ["Gamma -> Gamma Halt"]}
    assert data_watch.compare(old, old) == {"added": [], "gone": [], "moved": [], "renamed": []}
    text = data_watch.words(got, [("Network Rail BPLAN", "2024-06-02", 927)])
    assert "NaPTAN: 1 added, 1 gone, 1 moved, 1 renamed." in text and "- Gone: Delta" in text
    assert "- Network Rail BPLAN: 2024-06-02, 927 days old" in text
    assert "up to date" in data_watch.words({"added": []}, []) and "not checked" in data_watch.words(None, [])


def test_data_sets_past_their_refresh_time_are_due(monkeypatch):
    from rstools.network import datadates
    monkeypatch.setattr(datadates, "as_of", lambda: [("tps", "TPS", "2026-01-01"), ("naptan", "NaPTAN", "2026-12-01"),
                                                     ("trackmodel", "Track model", "")])
    got = data_watch.due(datetime.date(2026, 12, 16))
    assert got == [("TPS", "2026-01-01", 349), ("Track model", "not recorded", -1)]


def test_naptans_date_is_written_in_its_line(tmp_path):
    copy = tmp_path / "datadates.py"
    shutil.copy(data_watch.DATES_FILE, copy)
    data_watch.set_naptan_date(datetime.date(2027, 3, 1), str(copy))
    text = copy.read_text(encoding="utf-8")
    assert '"NaPTAN, Department for Transport", "1 March 2027", "2027-03-01"' in text
    before = pathlib.Path(data_watch.DATES_FILE).read_text(encoding="utf-8")
    assert text.count("2027") == before.count("2027") + 2      # (only NaPTAN's line changed: other data runs to 2027)
