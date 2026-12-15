"""packaging/map_pictures.py, the track map's fixed network pictures: its fixed list of pictures, its refusal of a
folder inside the repository and its comparison of two sets. Synthetic pictures only; the map itself is not opened
(that takes a private desktop and about half a minute: run the script)."""
import os
import sys

import pytest

pytest.importorskip("PIL")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "packaging"))

import map_pictures as mp  # noqa: E402


def _picture(path, size=(40, 30), dots=()):
    from PIL import Image
    im = Image.new("RGB", size, (250, 250, 250))
    for xy in dots:
        im.putpixel(xy, (0, 0, 0))
    im.save(path)


def test_the_pictures_are_a_fixed_list_in_a_fixed_order():
    names = [p.name for p in mp.pictures()]
    assert len(names) == len(set(names)) == 24
    assert names[:3] == ["gb-light-details", "gb-light-plain", "gb-dark-details"]
    assert names[-4:] == ["brighton-line-light-details-gtr", "brighton-line-dark-details-gtr",
                          "victoria-light-details-gtr", "victoria-dark-details-gtr"]
    alone = [p.name for p in mp.pictures(timetable=False)]
    assert alone == names[:20] and not any(n.endswith("-gtr") for n in alone)
    assert {p.theme for p in mp.pictures()} == {"light", "dark"}
    assert {p.view for p in mp.pictures()} == {v.name for v in mp.VIEWS}
    assert [p.name for p in mp.pictures()] == names                        # (the same every time)
    assert all(v.scale == 0 or v.scale > 0 and v.x > 0 and v.y > 0 for v in mp.VIEWS)   # (fixed places, not the
    #                                                                                      window's size)


def test_a_folder_inside_the_repository_is_refused(tmp_path):
    with pytest.raises(SystemExit, match="inside the repository"):
        mp.outside_repo(os.path.join(mp.ROOT, "build", "pictures"))
    with pytest.raises(SystemExit, match="inside the repository"):
        mp.main([os.path.join(mp.ROOT, "pictures")])
    assert mp.outside_repo(str(tmp_path)) == os.path.abspath(str(tmp_path))


def test_two_sets_are_compared_picture_by_picture(tmp_path, capsys):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    (a / mp.MANIFEST).write_text('{"label": "before"}')
    (b / mp.MANIFEST).write_text('{"label": "after"}')
    _picture(a / "before-gb-light-details.png")                            # the same
    _picture(b / "after-gb-light-details.png")
    assert mp.compare(str(a), str(b)) == ([], False)
    assert mp.show_compare(str(a), str(b)) == 0
    assert "1 of 1 pictures the same" in capsys.readouterr().out

    _picture(a / "before-victoria-dark-plain.png")                         # 12 of 1,200 pixels changed: 1%
    _picture(b / "after-victoria-dark-plain.png", dots=[(i, 0) for i in range(12)])
    _picture(a / "before-gb-dark-plain.png")                               # one pixel: under a 0.1% threshold
    _picture(b / "after-gb-dark-plain.png", dots=[(5, 5)])
    _picture(a / "before-blackfriars-light-plain.png")                     # another size
    _picture(b / "after-blackfriars-light-plain.png", size=(41, 30))
    _picture(a / "before-three-bridges-light-details.png")                 # in one set only
    found, bad = mp.compare(str(a), str(b), threshold=0.001)
    got = {d.name: (d.share, d.note) for d in found}
    assert bad
    assert got["victoria-dark-plain"] == (pytest.approx(0.01), "differs")
    assert got["gb-dark-plain"] == (pytest.approx(1 / 1200), "within the threshold")
    assert got["blackfriars-light-plain"] == (1.0, "differs")
    assert got["three-bridges-light-details"] == (None, "only in the first set")
    assert "gb-light-details" not in got
    assert mp.main(["compare", str(a), str(b), "--threshold", "0.001"]) == 1
    out = capsys.readouterr().out
    assert "victoria-dark-plain: differs, 1.0000% of its pixels changed" in out
    assert "1 of 5 pictures the same, 4 listed above" in out

    for n in ("victoria-dark-plain", "blackfriars-light-plain"):           # only the small one left: within
        os.remove(b / f"after-{n}.png")
        os.remove(a / f"before-{n}.png")
    os.remove(a / "before-three-bridges-light-details.png")
    assert mp.compare(str(a), str(b), threshold=0.001)[1] is False
    assert mp.compare(str(a), str(b), threshold=0.0)[1] is True            # (0: any pixel changed differs)
