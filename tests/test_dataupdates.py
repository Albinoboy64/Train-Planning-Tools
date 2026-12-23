"""Data updates (rstools.dataupdates): made-up CORPUS, SMART and train service codes files, the account's downloads
faked (nothing is fetched), each newer list found, read, put in place and its changes described; a file that cannot
be read leaves the list in use as it was."""
import gzip
import json
import os
import shutil
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools import dataupdates as du
from rstools.livefeed import account, download, servicecodes
from rstools.statspack import loadings
from test_servicecodes import item, tsc_file


def corpus(path, rows):
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump({"TIPLOCDATA": [{"TIPLOC": t, "STANOX": s, "3ALPHA": c, "NLCDESC": n} for t, s, c, n in rows]},
                  fh)
    return str(path)


def smart(path, rows):
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump({"BERTHDATA": [{"TD": td, "FROMBERTH": a, "TOBERTH": b, "STANOX": s, "PLATFORM": p, "EVENT": "A"}
                                 for td, a, b, s, p in rows]}, fh)
    return str(path)


CORPUS_ROWS = [("BRGHTN", "87001", "BTN", "BRIGHTON"), ("HOVE", "87002", "HOV", "HOVE"),
               ("PRSTP", "87003", "PRP", "PRESTON PARK")]
SMART_ROWS = [("BN", "0101", "0103", "87001", "1"), ("BN", "0103", "0105", "87002", "2")]


@pytest.fixture
def served(monkeypatch, tmp_path):
    """The files 'Network Rail' sends: download.fetch copies them in place of fetching."""
    src = tmp_path / "served"
    src.mkdir()
    files = {"CORPUS": corpus(src / "c.json.gz", CORPUS_ROWS), "SMART": smart(src / "s.json.gz", SMART_ROWS)}
    asked = []

    def fetch(email, password, url, name, folder=None, limit="", progress=None, stop=None):
        kind = url.rsplit("=", 1)[1]
        asked.append(kind)
        os.makedirs(folder, exist_ok=True)
        dest = os.path.join(folder, name)
        shutil.copyfile(files[kind], dest)
        return dest
    monkeypatch.setattr(download, "fetch", fetch)
    return files, asked


def test_a_first_check_finds_both_account_lists_and_applying_them_says_what_they_hold(served, tmp_path):
    files, asked = served
    found, problems = du.check("me@example.com", "pw", downloads=[str(tmp_path / "none")])
    assert problems == [] and asked == ["CORPUS", "SMART"]
    assert [f.key for f in found] == [du.CORPUS, du.SMART]
    assert [f.key for f in du.waiting()] == [du.CORPUS, du.SMART]        # (kept for the banner and the window)
    changes, problems = du.apply(found)
    assert problems == []
    by = {c.key: c.lines for c in changes}
    assert by[du.CORPUS][0] == "3 locations: the first copy kept on this PC"
    assert by[du.SMART] == ["2 berth steps in 1 train describer area: the first copy kept on this PC"]
    assert os.path.isfile(du.in_use_path(du.CORPUS)) and os.path.isfile(du.in_use_path(du.SMART))
    assert du.waiting() == []
    # the capacity report's station codes now come from the kept CORPUS
    assert loadings.crs_file() == du.crs_path()
    assert loadings.crs_table()["BTN"] == ["BRGHTN"] and loadings.tiploc_crs()["PRSTP"] == "PRP"
    when, last = du.last_changes()
    assert when and [c.key for c in last] == [du.CORPUS, du.SMART]


def test_an_unchanged_list_is_not_offered_and_a_changed_one_says_what_moved(served, tmp_path):
    files, _asked = served
    du.apply(du.check("me@example.com", "pw", downloads=[])[0])
    found, _ = du.check("me@example.com", "pw", downloads=[])
    assert found == [] and not os.listdir(du.pending_dir())             # (the same files: nothing kept)
    corpus(files["CORPUS"], [("BRGHTN", "87001", "BTN", "BRIGHTON"), ("HOVE", "87009", "HOV", "HOVE"),
                             ("ALDRNGT", "87004", "ADT", "ALDRINGTON")])
    found, _ = du.check("me@example.com", "pw", downloads=[])
    assert [f.key for f in found] == [du.CORPUS]
    smart(files["SMART"], SMART_ROWS[:1] + [("BN", "0103", "0107", "87002", "2")])
    found += du.check("me@example.com", "pw", downloads=[])[0][1:]
    (change, berths), problems = du.apply(found)
    assert berths.lines == ["1 berth step added: BN 0103-0107", "1 berth step removed: BN 0103-0105",
                            "In 1 train describer area: BN"]
    assert change.lines[:3] == ["1 location added: ALDRNGT (Aldrington)", "1 location removed: PRSTP (Preston Park)",
                                "1 location changed: HOVE (Hove)"]
    assert any(line.startswith("Capacity report station codes: 1 station code added: ADT") for line in change.lines)


def test_a_newer_service_codes_file_in_downloads_is_offered_and_put_in_place(tmp_path):
    downloads = tmp_path / "dl"
    downloads.mkdir()
    tsc_file(downloads / "TSC20261127.xml.gz", [item("24747000", 2026, "OLD", "SN")])   # older than the built-in
    found, problems = du.check("", "", downloads=[str(downloads)])
    assert found == [] and "Settings > Accounts and keys" in problems[0]
    newest = tsc_file(downloads / "TSC20261211 (1).xml.gz", [item("24747000", 2026, "LONDON - BRIGHTON", "SN"),
                                                             item("99999999", 2026, "A NEW SERVICE", "GN")])
    found, _ = du.check("", "", downloads=[str(downloads)])
    assert [(f.key, f.path, f.dated) for f in found] == [(du.SERVICE_CODES, newest, "20261211")]
    assert du.first_line(found) == "Newer train service codes are available."
    (change,), problems = du.apply(found)
    assert problems == []
    assert any(line.startswith("1 service code added: 99999999 (A NEW SERVICE)") for line in change.lines)
    assert servicecodes.lookup("99999999").description == "A NEW SERVICE"     # (used from now on)
    assert du.service_codes_date() == "20261211"
    assert du.in_use_text(du.SERVICE_CODES) == "From 11/12/2026"
    assert du.check("", "", downloads=[str(downloads)])[0] == []                # (now in use: nothing newer)


def test_an_own_file_chosen_in_settings_is_left_alone_until_a_newer_list_replaces_it(tmp_path, served):
    own = tsc_file(tmp_path / "TSC20261218.xml.gz", [item("11111111", 2026, "MINE", "SN")])
    account.set_service_codes_file(own)
    account.set_files("", str(tmp_path / "my-corpus.json.gz"))
    assert du.in_use_text(du.CORPUS) == "Your own file is not there"          # (UXD-3: it said "Your own file")
    (tmp_path / "my-corpus.json.gz").write_bytes(b"x")
    found, _ = du.check("me@example.com", "pw", downloads=[str(tmp_path)])
    assert [f.key for f in found] == [du.SMART]                               # (own CORPUS: not fetched)
    assert du.in_use_text(du.CORPUS) == "Your own file"
    newer = tsc_file(tmp_path / "dl.TSC20261225.xml.gz", [])                  # (not a TSC name: not taken)
    assert du.newest_service_codes([str(tmp_path)], "20261218") is None and os.path.isfile(newer)
    shutil.copyfile(own, tmp_path / "TSC20261225.xml.gz")
    got = du.newest_service_codes([str(tmp_path)], du.service_codes_date())
    (change,), _ = du.apply([got])
    assert account.service_codes_file() == "" and "TSC20261218.xml.gz" in change.lines[-1]


def test_a_file_that_cannot_be_read_leaves_the_list_in_use_as_it_was(served, tmp_path):
    files, _ = served
    du.apply(du.check("me@example.com", "pw", downloads=[])[0])
    with open(du.in_use_path(du.SMART), "rb") as fh:
        before = fh.read()
    with gzip.open(files["SMART"], "wt", encoding="utf-8") as fh:
        json.dump({"BERTHDATA": []}, fh)
    found, _ = du.check("me@example.com", "pw", downloads=[])
    changes, problems = du.apply(found)
    assert changes == [] and problems and "no berths" in problems[0] and "unchanged" in problems[0]
    with open(du.in_use_path(du.SMART), "rb") as fh:
        assert fh.read() == before
    assert du.waiting() == []                          # (not offered again until a new check)


def test_the_start_up_check_runs_about_once_a_day(served):
    assert du.due()
    du.check("me@example.com", "pw", downloads=[], now=1_000_000.0)
    assert not du.due(now=1_000_000.0 + 3600) and du.due(now=1_000_000.0 + du.CHECK_EVERY)


def test_a_refused_download_is_said_plainly(monkeypatch):
    def refuse(*a, **k):
        raise OSError("Network Rail refused the download (401). Check the account in Settings > Accounts and keys.")
    monkeypatch.setattr(download, "fetch", refuse)
    found, problems = du.check("me@example.com", "wrong", downloads=[])
    assert found == [] and problems[0].startswith("Location codes (CORPUS): Network Rail refused the download")


def test_a_list_moved_from_another_drive_goes_through_a_unique_temporary_name(tmp_path, monkeypatch):
    """When the rename fails (another drive), the copy is made under a new, unique name, flushed, then put in
    place: never at the fixed name '<list>.new', which another file could hold (audit 4)."""
    from rstools import dataupdates
    src, dest = tmp_path / "new.json.gz", tmp_path / "kept" / "list.json.gz"
    dest.parent.mkdir()
    src.write_bytes(b"new list")
    dest.write_bytes(b"old list")
    (tmp_path / "kept" / "list.json.gz.new").write_bytes(b"someone else's")
    real = os.replace
    monkeypatch.setattr(os, "replace", lambda a, b: (_ for _ in ()).throw(OSError(17, "another drive"))
                        if a == str(src) else real(a, b))
    dataupdates._move(str(src), str(dest))
    assert dest.read_bytes() == b"new list" and not src.exists()
    assert (tmp_path / "kept" / "list.json.gz.new").read_bytes() == b"someone else's"
    assert sorted(p.name for p in dest.parent.iterdir()) == ["list.json.gz", "list.json.gz.new"]


def test_the_updated_heading_names_each_list_put_in_place():
    """The Data updates window's heading after an update is made here, not in the window (audit 4, item 19)."""
    changes = [du.Change(du.CORPUS, ["1 location added"]), du.Change(du.SERVICE_CODES)]
    assert du.updated_line(changes) == "Updated location codes, train service codes"
    assert du.updated_line([du.Change(du.SMART)]) == "Updated train describer berths"
