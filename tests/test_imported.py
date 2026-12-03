"""Files brought into the app are kept in the data folder's Imported files (rstools/imported.py)."""
from __future__ import annotations

import os

import pytest

from rstools import imported, limits
from rstools.branding import settings_dir


def _file(folder, name, text="synthetic"):
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def _kept():
    where = imported.folder()
    return sorted(n for n in os.listdir(where) if n != imported.INDEX) if os.path.isdir(where) else []


def test_a_file_is_copied_once_and_found_when_the_original_is_gone(tmp_path):
    src = _file(tmp_path / "in", "Week 37.xml", "<a/>")
    made = imported.keep_now([src])
    assert made == [os.path.join(settings_dir(), "Imported files", "Week 37.xml")]
    assert imported.keep_now([src]) == []                # unchanged: not copied again
    assert imported.find(src) == src                     # the original is read while it is there
    os.remove(src)
    assert imported.find(src) == made[0]
    with open(made[0], encoding="utf-8") as fh:
        assert fh.read() == "<a/>"


def test_a_changed_original_refreshes_its_own_copy(tmp_path):
    src = _file(tmp_path / "in", "a.csv", "1")
    imported.keep_now([src])
    with open(src, "w", encoding="utf-8") as fh:
        fh.write("22")
    os.utime(src, ns=(1, 10**18))
    made = imported.keep_now([src])
    assert [os.path.basename(m) for m in made] == ["a.csv"]
    assert _kept() == ["a.csv"]
    with open(made[0], encoding="utf-8") as fh:
        assert fh.read() == "22"


def test_two_files_of_one_name_are_both_kept(tmp_path):
    a = _file(tmp_path / "one", "CWN.xlsx", "a")
    b = _file(tmp_path / "two", "CWN.xlsx", "b")
    imported.keep_now([a, b])
    assert _kept() == ["CWN (2).xlsx", "CWN.xlsx"]
    os.remove(a)
    os.remove(b)
    assert os.path.basename(imported.find(a)) == "CWN.xlsx"
    assert os.path.basename(imported.find(b)) == "CWN (2).xlsx"


def test_a_folder_gives_its_files_and_the_data_folder_is_never_copied_into_itself(tmp_path):
    folder = tmp_path / "cwns"
    _file(folder, "x.xlsx")
    _file(folder, "y.xlsx")
    _file(folder / "deeper", "z.xlsx")                 # only the files directly in the folder
    _file(folder, "film.mp4")                          # audit 2: only the kinds of file the app reads
    _file(folder, "setup.EXE")
    _file(folder, "Plan.XML")
    own = _file(settings_dir(), "fleet.csv")
    imported.keep_now([str(folder), own, str(tmp_path / "missing.xml"), ""])
    assert _kept() == ["Plan.XML", "x.xlsx", "y.xlsx"]


def test_a_file_chosen_on_its_own_is_kept_whatever_its_kind(tmp_path):
    src = _file(tmp_path / "in", "notes.dat")
    assert [os.path.basename(p) for p in imported.keep_now([src])] == ["notes.dat"]


def test_a_file_over_the_limit_is_not_copied(tmp_path):
    src = _file(tmp_path / "in", "big.pdf", "x" * 100)
    limits.use({**limits.current(), "IMPORT_KEEP_MAX_BYTES": 10})
    assert imported.keep_now([src]) == []
    assert _kept() == []


def test_an_unrelated_file_at_a_temporary_name_is_left_alone(tmp_path, monkeypatch):
    from rstools import fsutil
    where = imported.folder()
    probe = os.path.join(where, "~tpt0123456789ab.tmp")
    _file(where, os.path.basename(probe), "someone else's")
    monkeypatch.setattr(fsutil, "temp_path", lambda _p: probe)
    src = _file(tmp_path / "in", "a.vpt")
    assert imported.keep_now([src]) == []              # could not copy: the original is still used
    with open(probe, encoding="utf-8") as fh:
        assert fh.read() == "someone else's"


def test_keep_copies_in_the_background_into_the_folder_in_use_when_asked(tmp_path):
    src = _file(tmp_path / "in", "a.pdf")
    imported.keep([src])
    imported.wait()
    assert _kept() == ["a.pdf"]


def test_find_text_keeps_a_box_of_several_files(tmp_path):
    a = _file(tmp_path / "in", "a.pdf")
    b = _file(tmp_path / "in", "b.pdf")
    imported.keep_now([a])
    os.remove(a)
    got = imported.find_text(f"{a}; {b}")
    assert got == f"{os.path.join(imported.folder(), 'a.pdf')}; {b}"
    assert imported.find_text("") == ""


def test_remembered_files_fall_back_to_their_copies(tmp_path):
    from cwn_compare.options import Options
    xml = _file(tmp_path / "in", "May 27.xml", "<a/>")
    o = Options()
    o.trackmap_xml = o.original = xml
    o.trackmap_others = [xml]
    o.save()
    imported.keep_now([xml])
    os.remove(xml)
    copy = os.path.join(imported.folder(), "May 27.xml")
    got = Options.load()
    assert got.trackmap_xml == got.original == copy and got.trackmap_others == [copy]


def test_browse_buttons_and_drops_keep_what_they_bring_in(tmp_path, monkeypatch):
    pytest.importorskip("tkinter")
    from tkinter import filedialog

    from cwn_compare import gui_shell
    src = _file(tmp_path / "in", "a.xml")
    asked = []
    monkeypatch.setattr(filedialog, "askopenfilename", lambda **_k: src)
    monkeypatch.setattr(filedialog, "askopenfilenames", lambda **_k: (src,))
    monkeypatch.setattr(filedialog, "_tpt_keeps", False, raising=False)
    monkeypatch.setattr(imported, "keep", asked.append)
    gui_shell.keep_chosen_files()
    assert filedialog.askopenfilename(title="x") == src
    assert filedialog.askopenfilenames(title="x") == (src,)
    assert filedialog.askopenfilename is not None

    class Wrapper:
        def dnd_bind(self, sequence=None, func=None, add=None):
            self.bound = func

    class Tk:
        @staticmethod
        def splitlist(text):
            return tuple(text.split("|"))

    class Event:
        data = f"{src}|{src}"

    gui_shell._keep_dropped(Wrapper)
    w = Wrapper()
    w.tk = Tk()                                          # type: ignore[attr-defined]
    w.dnd_bind("<<Drop>>", lambda e: "copy")
    assert w.bound(Event()) == "copy"
    assert asked == [[src], [src], [src, src]]
