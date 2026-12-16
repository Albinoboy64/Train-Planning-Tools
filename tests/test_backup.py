"""Daily backups (rstools/backup.py, tpt_qt/backup_ui.py): what is copied and what never is (passwords, keys,
the exchange's set-up, Live's raw movements), the last seven kept, a damaged or foreign zip refused, and the parts
chosen restored with this PC's own secrets kept."""
from __future__ import annotations

import json
import os
import zipfile

import pytest

from rstools import backup


def _data(root):
    d = root / "data"
    (d / "livefeed" / "signalling-tables").mkdir(parents=True)
    (d / "hsp-cache").mkdir()
    (d / "rules").mkdir()
    (d / "Imported files").mkdir()
    (d / "settings.json").write_text(json.dumps({"theme": "dark", "github_token": "dpapi:AAAA",
                                                 "output_root": "C:/Out"}), encoding="utf-8")
    (d / "livefeed.json").write_text(json.dumps({"email": "me@example.com", "password": "dpapi:BBBB",
                                                 "hsp_key": "dpapi:CCCC", "keep_days": 90}), encoding="utf-8")
    (d / "exchange.json").write_text(json.dumps({"repo": "a/b", "token": "dpapi:DDDD"}), encoding="utf-8")
    (d / "fleet.csv").write_text("unit,class\n", encoding="utf-8")
    (d / "error.log").write_text("x", encoding="utf-8")
    (d / "rules" / "mine.json").write_text("{}", encoding="utf-8")
    (d / "livefeed" / "signalling-learned.json").write_text("{}", encoding="utf-8")
    (d / "livefeed" / "signalling-tables" / "ZZ.txt").write_text("ZZ0D:3 S1", encoding="utf-8")
    (d / "livefeed" / "trust-2026-12-10.jsonl.gz").write_bytes(b"x")
    (d / "livefeed" / "signalling-shared.json.gz").write_bytes(b"x")
    (d / "hsp-cache" / "running-2026-12.json.gz").write_bytes(b"x")
    (d / "hsp-cache" / "runs-2026-12.json.gz").write_bytes(b"x")
    (d / "Imported files" / "plan.xml").write_text("<x/>", encoding="utf-8")
    return d


def test_the_backup_holds_the_parts_and_no_secret(tmp_path):
    data, out = _data(tmp_path), tmp_path / "OneDrive"
    out.mkdir()
    path = backup.make(str(out), str(data), today="2026-12-16")
    assert os.path.basename(path) == "Train Planning Tools backup 2026-12-16.zip"
    with zipfile.ZipFile(path) as zf:
        names = sorted(zf.namelist())
        text = b"".join(zf.read(n) for n in names)
    assert names == ["fleet.csv", "hsp-cache/running-2026-12.json.gz", "livefeed.json",
                     "livefeed/signalling-learned.json", "livefeed/signalling-tables/ZZ.txt", "rules/mine.json",
                     "settings.json"]
    assert b"dpapi:" not in text and b"hsp_key" not in text and b"password" not in text
    assert b'"theme": "dark"' in text and b'"keep_days": 90' in text
    assert not backup.due(str(out), "2026-12-16") and backup.due(str(out), "2026-12-17") and not backup.due("", "x")


def test_the_last_seven_are_kept(tmp_path):
    data, out = _data(tmp_path), tmp_path / "b"
    out.mkdir()
    (out / "notes.txt").write_text("mine")
    for day in range(1, 10):
        backup.make(str(out), str(data), today=f"2026-12-{day:02d}")
    assert [d for d, _p in backup.backups(str(out))] == [f"2026-12-{d:02d}" for d in range(9, 2, -1)]
    assert (out / "notes.txt").read_text() == "mine"
    assert backup.latest(str(out)).endswith("2026-12-09.zip")


def test_a_missing_folder_says_so(tmp_path):
    with pytest.raises(backup.BackupError, match="could not be found"):
        backup.make(str(tmp_path / "gone"), str(_data(tmp_path)))
    with pytest.raises(backup.BackupError, match="Choose a folder"):
        backup.make("", str(tmp_path))


def test_chosen_parts_come_back_and_this_pcs_secrets_stay(tmp_path):
    data, out = _data(tmp_path), tmp_path / "b"
    out.mkdir()
    got = backup.read(backup.make(str(out), str(data), today="2026-12-16"))
    assert set(got.parts) == {"Settings and lists", "Live's learned signalling", "Running record"}
    other = tmp_path / "other"
    (other / "livefeed").mkdir(parents=True)
    (other / "settings.json").write_text(json.dumps({"theme": "light", "github_token": "dpapi:MINE"}),
                                         encoding="utf-8")
    (other / "livefeed" / "signalling-learned.json").write_text('{"mine": 1}', encoding="utf-8")
    said = []
    count = backup.restore(got, ["Settings and lists"], str(other), say=said.append)
    assert count == 4 and said == ["Restored 4 files."]
    kept = json.loads((other / "settings.json").read_text(encoding="utf-8"))
    assert kept["theme"] == "dark" and kept["github_token"] == "dpapi:MINE"
    assert json.loads((other / "settings.json.before-restore").read_text(encoding="utf-8"))["theme"] == "light"
    assert (other / "livefeed" / "signalling-learned.json").read_text(encoding="utf-8") == '{"mine": 1}'
    assert not (other / "exchange.json").exists()


def test_a_zip_that_is_not_a_backup_is_refused(tmp_path):
    bad = tmp_path / "Train Planning Tools backup 2026-12-16.zip"
    bad.write_bytes(b"not a zip")
    with pytest.raises(backup.BackupError, match="not a backup"):
        backup.read(str(bad))
    other = tmp_path / "other.zip"
    with zipfile.ZipFile(other, "w") as zf:
        zf.writestr("../evil.json", "{}")
        zf.writestr("C:/Windows/x.csv", "")
        zf.writestr("photo.png", "")
    with pytest.raises(backup.BackupError, match="holds nothing"):
        backup.read(str(other))
