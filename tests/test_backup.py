"""Daily backups (rstools/backup.py, tpt_qt/backup_ui.py): what is copied and what never is (passwords, keys,
the exchange's set-up, Live's raw movements), the last seven kept, a damaged or foreign zip refused, and the parts
chosen restored with this PC's own secrets kept."""
from __future__ import annotations

import json
import os
import zipfile
from pathlib import Path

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
    assert set(got.parts) == {"Settings and lists", "Learned signalling", "Running record"}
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


def test_audit5_a_damaged_backup_is_refused_in_plain_words(tmp_path):
    """RW-7, UI-9: a backup damaged inside is a BackupError on Restore, and a file that is no zip says so plainly."""
    data, out = _data(tmp_path), tmp_path / "b"
    out.mkdir()
    path = backup.make(str(out), str(data), today="2026-12-16")
    with zipfile.ZipFile(path) as zf:
        info = zf.getinfo("settings.json")
        start = info.header_offset + 30 + len(info.filename.encode()) + len(info.extra)
    raw = bytearray(Path(path).read_bytes())
    raw[start + 2] ^= 0xFF                                               # (one byte of its data changed)
    Path(path).write_bytes(raw)
    got = backup.read(path)                                              # (the directory is still whole)
    other = tmp_path / "other"
    other.mkdir()
    with pytest.raises(backup.BackupError, match="damaged"):
        backup.restore(got, ["Settings and lists"], str(other))
    bad = tmp_path / "Train Planning Tools backup 2026-12-17.zip"
    bad.write_bytes(b"not a zip")
    with pytest.raises(backup.BackupError) as caught:
        backup.read(str(bad))
    assert "zip file" not in str(caught.value) and "Train Planning Tools backup [date].zip" in str(caught.value)


def test_audit5_only_real_secrets_are_left_out(tmp_path):
    """RW-8: settings ending in "key" are backed up; the account's, HSP's, Knowledgebase's and GitHub's are not."""
    data, out = _data(tmp_path), tmp_path / "b"
    out.mkdir()
    (data / "settings.json").write_text(json.dumps({"berth_colour_key": True, "github_token": "plain",
                                                    "output_root": "C:/Out"}), encoding="utf-8")
    (data / "livefeed.json").write_text(json.dumps({"password": "plain", "hsp_key": "plain", "incidents_key": "plain",
                                                    "incidents_url": "https://x", "keep_days": 9}),
                                        encoding="utf-8")
    (data / "data_updates.json").write_text(json.dumps({"changes": [{"key": "smart", "lines": ["a"]}]}),
                                            encoding="utf-8")
    path = backup.make(str(out), str(data), today="2026-12-16")
    with zipfile.ZipFile(path) as zf:
        settings = json.loads(zf.read("settings.json"))
        feed = json.loads(zf.read("livefeed.json"))
        updates = json.loads(zf.read("data_updates.json"))
    assert settings == {"berth_colour_key": True, "output_root": "C:/Out"}
    assert feed == {"incidents_url": "https://x", "keep_days": 9}
    assert updates == {"changes": [{"key": "smart", "lines": ["a"]}]}


def test_audit5_restoring_learned_signalling_is_marked(tmp_path, monkeypatch):
    """LM-5: once Learned signalling is restored, Live trains is told not to keep its own over it."""
    monkeypatch.setattr(backup, "learning_restored", False)
    data, out = _data(tmp_path), tmp_path / "b"
    out.mkdir()
    got = backup.read(backup.make(str(out), str(data), today="2026-12-16"))
    other = tmp_path / "other"
    other.mkdir()
    backup.restore(got, ["Settings and lists"], str(other))
    assert backup.learning_restored is False
    backup.restore(got, ["Learned signalling"], str(other))
    assert backup.learning_restored is True



def test_audit5_the_backup_size_limit_is_in_limits(tmp_path, monkeypatch):
    """RW-11: the largest backup is BACKUP_MAX_BYTES in rstools/limits.py, so limits.json can change it."""
    from rstools import limits
    data = _data(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(limits, "_cache", {**limits.DEFAULTS, "BACKUP_MAX_BYTES": 50})
    with pytest.raises(backup.BackupError, match="larger than"):
        backup.make(str(out), str(data), today="2026-12-16")


def _one_part_backup(tmp_path, body: bytes, patch=None):
    """A backup holding settings.json, its zip bytes changed by `patch` (bytearray -> None) if given."""
    path = tmp_path / "Train Planning Tools backup 2026-12-17.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("settings.json", body)
    if patch is not None:
        data = bytearray(path.read_bytes())
        patch(data)
        path.write_bytes(bytes(data))
    return str(path)


def _here(tmp_path):
    here = tmp_path / "here"
    here.mkdir()
    (here / "settings.json").write_text('{"theme": "light"}', encoding="utf-8")
    return here


def test_audit5_fuzz_a_backup_zip_python_cannot_read_is_refused_plainly(tmp_path):
    """Audit 5 fuzz, backup: a zip version above 6.3 (read) and an unknown compression method (restore) end as
    BackupError in plain words, and the file in the data folder stays as it was."""
    def version_99(data):
        at = data.index(b"PK\x01\x02")
        data[at + 6:at + 8] = (99).to_bytes(2, "little")
    with pytest.raises(backup.BackupError) as got:
        backup.read(_one_part_backup(tmp_path, b"{}", version_99))
    assert str(got.value).startswith("This file is not a backup that can be read.")

    def method_99(data):
        data[8:10] = (99).to_bytes(2, "little")                   # (the part's own header ...
        at = data.index(b"PK\x01\x02")
        data[at + 10:at + 12] = (99).to_bytes(2, "little")        # ... and the directory's)
    here = _here(tmp_path)
    got_back = backup.read(_one_part_backup(tmp_path, b"{}", method_99))
    with pytest.raises(backup.BackupError) as got:
        backup.restore(got_back, ["Settings and lists"], str(here))
    assert str(got.value).startswith("Part of the backup is damaged")
    assert (here / "settings.json").read_text(encoding="utf-8") == '{"theme": "light"}'


def test_audit5_fuzz_a_json_part_with_half_a_surrogate_pair_is_refused_plainly(tmp_path):
    """Audit 5 fuzz, backup: a JSON part holding "\\ud800" (UnicodeEncodeError in _keep_secrets) is a BackupError,
    and the file in the data folder stays as it was."""
    here = _here(tmp_path)
    got = backup.read(_one_part_backup(tmp_path, b'{"theme": "\\ud800"}'))
    with pytest.raises(backup.BackupError) as err:
        backup.restore(got, ["Settings and lists"], str(here))
    assert str(err.value).startswith("Part of the backup is damaged")
    assert (here / "settings.json").read_text(encoding="utf-8") == '{"theme": "light"}'
    assert not (here / "settings.json.before-restore").exists()


def test_audit5_fuzz_a_json_part_nested_too_deeply_is_restored_as_any_bad_json(tmp_path):
    """Audit 5 fuzz, backup: a JSON part nested past Python's decoder (RecursionError) is put back as it is, as a
    part that is not JSON is; the file it replaces is kept beside it."""
    here = _here(tmp_path)
    deep = b"[" * 200_000 + b"]" * 200_000
    got = backup.read(_one_part_backup(tmp_path, deep))
    assert backup.restore(got, ["Settings and lists"], str(here)) == 1
    assert (here / "settings.json").read_bytes() == deep
    assert (here / "settings.json.before-restore").read_text(encoding="utf-8") == '{"theme": "light"}'


def test_a_restore_can_be_undone(tmp_path, monkeypatch):
    """UXD-15: the only way back from a restore was renaming the .before-restore files by hand."""
    monkeypatch.setattr(backup, "learning_restored", False)
    data, out = _data(tmp_path), tmp_path / "b"
    out.mkdir()
    got = backup.read(backup.make(str(out), str(data), today="2026-12-16"))
    (data / "settings.json").write_text('{"theme": "light"}', encoding="utf-8")
    (data / "fleet.csv").unlink()                                        # (in the backup, not on this PC)
    assert backup.last_restore(str(data)) is None and backup.undo_restore(str(data)) == []
    assert backup.restore(got, ["Settings and lists"], str(data)) == 4
    last = backup.last_restore(str(data))
    assert "settings.json" in last.replaced and last.added == ["fleet.csv"]
    assert "last-restore.json" not in [rel for rel, _f in backup.files(str(data))]
    assert sorted(backup.undo_restore(str(data))) == ["fleet.csv", "livefeed.json", "rules/mine.json", "settings.json"]
    assert (data / "settings.json").read_text(encoding="utf-8") == '{"theme": "light"}'
    assert json.loads((data / "settings.json.before-restore").read_text(encoding="utf-8"))["theme"] == "dark"
    assert not (data / "fleet.csv").exists() and (data / "fleet.csv.before-restore").exists()
    assert backup.last_restore(str(data)) is None and backup.learning_restored is False
    assert not [p for p in data.rglob("*.tmp")]


def test_a_restore_that_stopped_part_way_can_be_undone(tmp_path, monkeypatch):
    data, out = _data(tmp_path), tmp_path / "b"
    out.mkdir()
    got = backup.read(backup.make(str(out), str(data), today="2026-12-16"))
    (data / "fleet.csv").write_text("mine", encoding="utf-8")
    got.parts["Settings and lists"] = ["fleet.csv", "settings.json"]
    real = backup._keep_secrets

    def stops(name, raw, dest):
        if name == "settings.json":
            raise backup.BackupError("Part of the backup is damaged.")
        return real(name, raw, dest)
    monkeypatch.setattr(backup, "_keep_secrets", stops)
    with pytest.raises(backup.BackupError):
        backup.restore(got, ["Settings and lists"], str(data))
    assert backup.undo_restore(str(data)) == ["fleet.csv"]
    assert (data / "fleet.csv").read_text(encoding="utf-8") == "mine"


def test_undoing_a_restore_moves_only_files_a_backup_holds(tmp_path):
    """The note of the last restore is a file anyone can write: a path outside the data folder is not followed."""
    data = _data(tmp_path)
    outside = tmp_path / "x.json"
    outside.write_text("now", encoding="utf-8")
    (tmp_path / "x.json.before-restore").write_text("other", encoding="utf-8")
    (data / "last-restore.json").write_text(json.dumps({"on": "x", "replaced": ["../x.json", 3], "added": [
        "../x.json", "error.log", "exchange.json"]}), encoding="utf-8")
    assert backup.last_restore(str(data)) is None and backup.undo_restore(str(data)) == []
    assert outside.read_text(encoding="utf-8") == "now" and (data / "error.log").exists()


def test_the_last_backup_is_said_with_a_uk_date(tmp_path):
    """UXD-8: Settings said 2026-12-23."""
    data, out = _data(tmp_path), tmp_path / "b"
    out.mkdir()
    assert backup.last_text(str(out)) == ""
    path = backup.make(str(out), str(data))
    import time
    now = time.localtime(os.path.getmtime(path))
    assert backup.last_text(str(out)) == time.strftime("Last backup: %d/%m/%Y at %H:%M.", now)
    os.rename(path, out / "Train Planning Tools backup 2020-02-03.zip")
    assert backup.last_text(str(out)) == "Last backup: 03/02/2020."


def test_a_corridor_list_from_an_older_versions_backup_takes_the_new_names(tmp_path, monkeypatch):
    """Restored over a list that has the new names already: the note that they were given goes with it, so the old
    names in the backup's list are brought up to date again, and a row removed there stays removed."""
    from rstools.statspack import seats as S
    old = tmp_path / "old"
    old.mkdir()
    with open(S.DEFAULT_GROUPS, encoding="utf-8") as fh:
        text = fh.read().replace("\u2013", "-")
    lines = [x for x in text.splitlines() if not x.startswith("Corridor,Redhill - Tonbridge,")]
    (old / "groups.csv").write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    out = tmp_path / "b"
    out.mkdir()
    got = backup.read(backup.make(str(out), str(old), today="2026-12-16"))
    here = tmp_path / "here"
    here.mkdir()
    monkeypatch.setattr(S, "user_fleet_path", lambda: str(here / "fleet.csv"))
    S.ensure_user_groups()
    backup.restore(got, ["Settings and lists"], str(here))
    assert "Balham" in (here / "groups.csv").read_text(encoding="utf-8-sig")
    names = [g.name for g in S.load_groups()]
    assert len(names) == 34 and not any(" - " in n for n in names) and "Redhill \u2013 Tonbridge" not in names


def test_an_older_list_restored_is_given_the_rows_added_since(tmp_path):
    """fleet_seen.json says which built-in classes this PC's fleet list has been given. A backup carries it beside its
    list; one an earlier version made has none, and this PC's own would keep out the classes added since."""
    data, out = _data(tmp_path), tmp_path / "b"
    out.mkdir()
    (data / "depots_seen.json").write_text('{"version": 1, "rows": ["A"]}', encoding="utf-8")
    (data / "depots.csv").write_text("TIPLOC,Depot\n", encoding="utf-8")
    got = backup.read(backup.make(str(out), str(data), today="2026-12-16"))
    here = tmp_path / "here"
    here.mkdir()
    for name in ("fleet", "depots"):
        (here / f"{name}_seen.json").write_text('{"version": 1, "rows": ["B"]}', encoding="utf-8")
    backup.restore(got, ["Settings and lists"], str(here))
    assert not (here / "fleet_seen.json").exists()                        # (the backup's fleet list came without one)
    assert "A" in (here / "depots_seen.json").read_text(encoding="utf-8")
    backup.undo_restore(str(here))
    assert "B" in (here / "fleet_seen.json").read_text(encoding="utf-8")
    assert "B" in (here / "depots_seen.json").read_text(encoding="utf-8")
