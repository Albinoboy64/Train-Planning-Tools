"""The folder app's updates (rstools/install.py): unpacking a release zip safely, putting it in place by renaming
(undone if a rename fails), tidying what an update leaves, the release zip itself (packaging/make_portable.py) and
the one-file exe that moves a copy from before 3.42.143 to the folder app (packaging/move_to_folder.py)."""
from __future__ import annotations

import io
import os
import subprocess
import sys
import zipfile

import pytest

from rstools import install

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TOP = install.ZIP_FOLDER


def app_zip(version: str = "new", extra=None, leave_out=()) -> bytes:
    """A small release zip: 'Train Planning Tools/' with the exe, the app folder and the files beside them."""
    files = {f"{TOP}/{install.EXE}": f"exe {version}".encode(),
             f"{TOP}/{install.CLI}": f"cli {version}".encode(),
             f"{TOP}/{install.APP_DIR}/python314.dll": f"dll {version}".encode(),
             f"{TOP}/{install.APP_DIR}/rstools/assets/logo.png": b"png",
             f"{TOP}/README.md": f"readme {version}".encode()}
    files.update(extra or {})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            if not any(name.endswith(x) for x in leave_out):
                z.writestr(name, data)
    return buf.getvalue()


def installed(root, version: str = "old"):
    """An app folder as the updater finds it, with the data folder beside it."""
    os.makedirs(os.path.join(root, install.APP_DIR), exist_ok=True)
    for path, data in ((install.EXE, f"exe {version}"), (install.CLI, f"cli {version}"),
                       (os.path.join(install.APP_DIR, "python314.dll"), f"dll {version}"),
                       (os.path.join("TrainPlanningTools-data", "settings.json"), "{}")):
        os.makedirs(os.path.dirname(os.path.join(root, path)) or root, exist_ok=True)
        with open(os.path.join(root, path), "w") as fh:
            fh.write(data)


def read(*parts) -> str:
    with open(os.path.join(*parts)) as fh:
        return fh.read()


def test_a_release_zip_unpacks_to_the_whole_app(tmp_path):
    z = tmp_path / "rel.zip"
    z.write_bytes(app_zip())
    dest = tmp_path / install.STAGING
    (dest / "stale").mkdir(parents=True)                       # an earlier, half-finished unpacking
    install.unpack(str(z), str(dest))
    assert sorted(os.listdir(dest)) == sorted([install.EXE, install.CLI, install.APP_DIR, "README.md"])
    assert read(dest, install.APP_DIR, "python314.dll") == "dll new"


@pytest.mark.parametrize("bad, says", [
    ({f"{TOP}/../evil.exe": b"x"}, "unsafe name"),
    ({f"{TOP}/a/../../evil.exe": b"x"}, "unsafe name"),
    ({"/etc/evil": b"x"}, "unsafe name"),
    ({f"{TOP}\\..\\evil.exe": b"x"}, "unsafe name"),
    ({"C:/Windows/evil.exe": b"x"}, "unsafe name"),
    ({"Other folder/x.txt": b"x"}, "not a copy of Train Planning Tools"),
])
def test_a_zip_with_a_file_outside_the_app_folder_is_refused(tmp_path, bad, says):
    z = tmp_path / "rel.zip"
    z.write_bytes(app_zip(extra=bad))
    with pytest.raises(install.InstallError, match=says):
        install.unpack(str(z), str(tmp_path / "out"))
    assert not (tmp_path / "out").exists() and not (tmp_path / "evil.exe").exists()


def test_a_zip_that_is_not_the_whole_app_or_not_a_zip_is_refused(tmp_path):
    z = tmp_path / "rel.zip"
    for body, says in ((app_zip(leave_out=[install.EXE]), "not a whole copy"),
                       (app_zip(leave_out=["python314.dll", "logo.png"]), "not a whole copy"),
                       (b"<html>Not found</html>", "not a readable zip"), (b"", "not a readable zip")):
        z.write_bytes(body)
        with pytest.raises(install.InstallError, match=says):
            install.unpack(str(z), str(tmp_path / "out"))
        assert not (tmp_path / "out").exists()


def test_a_zip_far_bigger_than_the_app_is_refused_before_unpacking(tmp_path):
    z = tmp_path / "rel.zip"
    z.write_bytes(app_zip())
    for limits in ((10, 0), (0, 2)):                       # unpacked size, number of files
        with pytest.raises(install.InstallError, match="far more than the app"):
            install.unpack(str(z), str(tmp_path / "out"), *limits)
        assert not (tmp_path / "out").exists()


def test_swap_puts_the_new_version_in_place_and_keeps_the_data(tmp_path):
    installed(tmp_path)
    (tmp_path / (install.EXE + ".old")).write_text("left from an earlier update")
    z = tmp_path / "rel.zip"
    z.write_bytes(app_zip())
    staging = install.unpack(str(z), str(tmp_path / install.STAGING))
    placed = install.swap(staging, str(tmp_path))
    assert placed == [install.APP_DIR, install.CLI, install.EXE, "README.md"]
    assert read(tmp_path, install.EXE) == "exe new" and read(tmp_path, install.APP_DIR, "python314.dll") == "dll new"
    assert read(tmp_path, install.EXE + ".old") == "exe old"
    assert read(tmp_path, install.APP_DIR + ".old", "python314.dll") == "dll old"
    assert read(tmp_path, "TrainPlanningTools-data", "settings.json") == "{}" and not os.path.exists(staging)


def test_a_failed_rename_puts_everything_back(tmp_path, monkeypatch):
    installed(tmp_path)
    z = tmp_path / "rel.zip"
    z.write_bytes(app_zip())
    staging = install.unpack(str(z), str(tmp_path / install.STAGING))
    real = os.rename

    def exe_locked(src, dst):
        if os.path.basename(src) == install.EXE and os.path.dirname(src) == str(tmp_path):
            raise PermissionError("in use")
        return real(src, dst)
    monkeypatch.setattr(install.os, "rename", exe_locked)
    with pytest.raises(PermissionError):
        install.swap(staging, str(tmp_path))
    monkeypatch.setattr(install.os, "rename", real)
    assert read(tmp_path, install.EXE) == "exe old" and read(tmp_path, install.APP_DIR, "python314.dll") == "dll old"
    assert read(staging, install.APP_DIR, "python314.dll") == "dll new"          # the new version kept to try again
    assert not any(n.endswith(".old") for n in os.listdir(tmp_path))


def test_an_old_part_still_in_use_is_renamed_aside(tmp_path, monkeypatch):
    installed(tmp_path)
    (tmp_path / (install.EXE + ".old")).write_text("an older copy still closing")
    monkeypatch.setattr(install, "remove", lambda path: not os.path.lexists(path))     # cannot be deleted yet
    z = tmp_path / "rel.zip"
    z.write_bytes(app_zip())
    install.swap(install.unpack(str(z), str(tmp_path / "stage")), str(tmp_path))
    aside = [n for n in os.listdir(tmp_path) if n.startswith(install.EXE + ".old-")]
    assert len(aside) == 1 and read(tmp_path, aside[0]) == "an older copy still closing"
    assert read(tmp_path, install.EXE) == "exe new"


def test_clean_removes_what_an_update_left_and_nothing_else(tmp_path):
    import time
    installed(tmp_path)
    for name in (install.EXE + ".old", install.EXE + ".old-1a2b3c4d", install.EXE + ".new", "README.md.old"):
        (tmp_path / name).write_text("x")
    (tmp_path / (install.APP_DIR + ".old") / "sub").mkdir(parents=True)
    keep = ["notes.old", "TrainPlanningTools-data", "my.old.xlsx", install.EXE, install.CLI, install.APP_DIR]
    (tmp_path / "notes.old").write_text("the user's")
    (tmp_path / "my.old.xlsx").write_text("the user's")
    (tmp_path / install.STAGING).mkdir()
    install.clean(str(tmp_path))
    assert sorted(os.listdir(tmp_path)) == sorted(keep + [install.STAGING])    # an update unpacked just now: kept
    old = time.time() - 7200
    os.utime(tmp_path / install.STAGING, (old, old))
    install.clean(str(tmp_path))
    assert sorted(os.listdir(tmp_path)) == sorted(keep)


def test_files_the_app_no_longer_ships_beside_it_are_removed_once_the_console_exe_is_there(tmp_path):
    """3.42.143 and 3.42.144 shipped TrainPlanningTools-cli.cmd, LICENSE.txt and THIRD_PARTY_NOTICES.txt beside the
    exe: the console exe took the .cmd's place, and the licence and notices are in the app folder now."""
    installed(tmp_path)
    for name in install.RETIRED:
        (tmp_path / name).write_text("from 3.42.144")
    (tmp_path / install.CLI).unlink()
    install.clean(str(tmp_path))
    assert all((tmp_path / name).exists() for name in install.RETIRED)      # an older layout: left alone
    (tmp_path / install.CLI).write_text("cli new")
    install.clean(str(tmp_path))
    assert not any((tmp_path / name).exists() for name in install.RETIRED)


def test_only_the_packaged_folder_app_counts_as_the_folder_app(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    assert not install.is_folder_app() and install.app_root() is None
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / install.EXE))
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / install.APP_DIR), raising=False)
    assert install.is_folder_app() and install.app_root() == str(tmp_path)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "Temp" / "_MEI12345"), raising=False)   # a one-file exe
    assert not install.is_folder_app()


def test_the_release_zip_holds_one_folder_and_is_the_same_each_build(tmp_path, monkeypatch):
    sys.path.insert(0, os.path.join(ROOT, "packaging"))
    import make_portable
    app = tmp_path / "dist" / "TrainPlanningTools"
    installed(str(app))                                  # (its data folder, made by a smoke test, is left out)
    notices = tmp_path / "THIRD_PARTY_NOTICES.txt"
    notices.write_text("notices")
    real_isfile, real_open = os.path.isfile, open

    def opener(p, *a, **k):
        return real_open(str(notices) if str(p).endswith("THIRD_PARTY_NOTICES.txt") else p, *a, **k)
    with monkeypatch.context() as m:                     # the notices are built by the release build
        m.setattr(make_portable.os.path, "isfile",
                  lambda p: True if p.endswith("THIRD_PARTY_NOTICES.txt") else real_isfile(p))
        m.setattr("builtins.open", opener)
        make_portable.make(str(app), str(tmp_path / "a.zip"))
        make_portable.make(str(app), str(tmp_path / "b.zip"))
    assert (tmp_path / "a.zip").read_bytes() == (tmp_path / "b.zip").read_bytes()
    with zipfile.ZipFile(tmp_path / "a.zip") as z:
        names = z.namelist()
    assert all(n.startswith(TOP + "/") for n in names) and not any("TrainPlanningTools-data" in n for n in names)
    assert {f"{TOP}/{install.EXE}", f"{TOP}/{install.CLI}", f"{TOP}/{install.APP_DIR}/python314.dll",
            f"{TOP}/README.md"} <= set(names)
    assert [n for n in names if n.count("/") == 1] == [f"{TOP}/README.md", f"{TOP}/{install.CLI}",
                                                       f"{TOP}/{install.EXE}"]    # nothing else at the top
    install.unpack(str(tmp_path / "a.zip"), str(tmp_path / "check"))         # the updater accepts it


def _mover():
    sys.path.insert(0, os.path.join(ROOT, "packaging"))
    import move_to_folder
    return move_to_folder


def test_the_mover_turns_a_one_file_copy_into_the_folder_app(tmp_path, monkeypatch):
    """What a copy from before 3.42.143 goes through: its updater put the mover in its place (the old exe became
    TrainPlanningTools.exe.old) and started it; the folder app takes its place and the data stays."""
    mover = _mover()
    (tmp_path / install.EXE).write_text("the mover")
    (tmp_path / (install.EXE + ".old")).write_text("the old one-file app")
    (tmp_path / "TrainPlanningTools-data").mkdir()
    (tmp_path / "TrainPlanningTools-data" / "settings.json").write_text("{}")
    carried = tmp_path / "carried.zip"
    carried.write_bytes(app_zip())
    exe = mover.move(str(tmp_path), str(carried))
    assert exe == str(tmp_path / install.EXE) and read(exe) == "exe new"
    assert read(tmp_path, install.EXE + ".old") == "the mover"              # deleted when the folder app starts
    assert read(tmp_path, "TrainPlanningTools-data", "settings.json") == "{}"
    assert not (tmp_path / install.STAGING).exists()


def test_the_mover_passes_a_command_on_and_says_when_it_cannot_move(tmp_path, monkeypatch):
    mover = _mover()
    calls, shown = [], []
    monkeypatch.setattr(mover.sys, "executable", str(tmp_path / install.EXE))
    monkeypatch.setattr(mover.sys, "_MEIPASS", str(tmp_path / "carried"), raising=False)
    (tmp_path / "carried").mkdir()
    (tmp_path / "carried" / "TrainPlanningTools-portable.zip").write_bytes(app_zip())
    (tmp_path / install.EXE).write_text("the mover")
    monkeypatch.setattr(mover.subprocess, "call", lambda argv, **k: calls.append(argv) or 3)
    monkeypatch.setattr(mover.subprocess, "Popen", lambda argv, **k: calls.append(argv))
    monkeypatch.setattr(mover, "_message", shown.append)
    assert mover.main(["berthing", "--blank"]) == 3                          # the command's own exit code
    assert calls == [[str(tmp_path / install.EXE), "berthing", "--blank"]] and shown == []
    (tmp_path / "carried" / "TrainPlanningTools-portable.zip").write_bytes(b"damaged")
    assert mover.main([]) == 1 and "nothing was changed" in shown[0] and "portable.zip" in shown[0]
    assert len(calls) == 1


def test_every_build_file_the_release_uses_is_in_the_repository():
    """The mover's spec was once left out by the '*.spec' ignore rule, so the release build could not find it."""
    import re
    import subprocess
    with open(os.path.join(ROOT, ".github", "workflows", "build-windows.yml"), encoding="utf-8") as fh:
        used = set(re.findall(r"packaging[/\\]([\w.-]+\.(?:spec|py|cmd))", fh.read()))
    assert {"TrainPlanningTools.spec", "TrainPlanningTools-mover.spec", "make_portable.py"} <= used
    tracked = subprocess.run(["git", "ls-files", "packaging"], cwd=ROOT, capture_output=True, text=True).stdout
    if not tracked.strip():
        pytest.skip("not a git checkout")
    names = {line.split("/")[-1] for line in tracked.splitlines()}
    assert used <= names, f"used by the release build but not in the repository: {sorted(used - names)}"


def test_a_shortcut_points_to_the_app_and_is_made_only_for_the_packaged_app(tmp_path, monkeypatch):
    """Settings > General > Add to Start menu / Add to desktop: Windows' own shortcut object makes the .lnk, the
    paths going to PowerShell in environment variables; run from source there is nothing to point to."""
    from rstools import shortcuts
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    with pytest.raises(shortcuts.ShortcutError, match="only be made from TrainPlanningTools.exe"):
        shortcuts.make("start")
    if sys.platform != "win32":
        pytest.skip("Windows shortcuts")
    app = tmp_path / "Train Planning Tools; & 'quoted'"          # a folder name the command text could not take
    installed(str(app))
    exe = str(app / install.EXE)
    links = tmp_path / "links"
    links.mkdir()
    path = shortcuts.make("desktop", exe=exe, folder=str(links))
    assert path == str(links / shortcuts.NAME) and os.path.isfile(path)
    read = subprocess.run([os.path.join(os.environ["SystemRoot"], "System32", "WindowsPowerShell", "v1.0",
                                        "powershell.exe"), "-NoProfile", "-NonInteractive", "-Command",
                           "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:LNK); "
                           "[Console]::Out.Write($s.TargetPath + '|' + $s.WorkingDirectory)"],
                          env=dict(os.environ, LNK=path), capture_output=True, text=True, timeout=60)
    assert read.stdout == f"{exe}|{app}"
    failed = subprocess.CompletedProcess([], 1, "", "Exception calling Save: access denied\nmore")
    with pytest.raises(shortcuts.ShortcutError, match="could not make the shortcut .Exception calling Save"):
        shortcuts.make("start", exe=exe, run=lambda *a, **k: failed)
