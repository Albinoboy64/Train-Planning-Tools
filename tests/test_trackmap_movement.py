"""Trains on their way on the track maps: the line BPLAN says a leg most likely runs on (rstools.network.bplan), a
following train held back behind the one ahead rather than drawn over it (rstools.trackmap.spacing), and a train
standing at a stop on the page drawn there (rstools.trackmap.follow). Synthetic data only."""
import gzip
import json
from types import SimpleNamespace

from rstools.network import bplan
from rstools.trackmap import follow, spacing
from rstools.trackmap.running import Running

GEOGRAPHY = "\n".join([
    "PIF\t1\tCENTRE\tNR",
    "LOC\tA\tAAA\tAlpha\t01-01-1995 00:00:00\t\t530000\t150000\tO\t3\t00001\tN\t ",
    "LOC\tA\tBBB\tBeta\t01-01-1995 00:00:00\t\t531000\t150000\tO\t3\t00002\tN\t ",
    "LOC\tA\tCCC\tGamma\t01-01-1995 00:00:00\t\t532000\t150000\tO\t3\t00003\tN\t ",
    "LOC\tA\tFAR\tFaraway\t01-01-1995 00:00:00\t\t100000\t900000\tO\t3\t00004\tN\t ",
    "TLD\tA\t377\t     \t100\t \tClass 377 EMU\tEMU\t377\t100",
    "TLD\tA\t66\t1500 \t60\t \tClass 66 freight\tD\t1500\t60",
    "NWK\tA\tAAA\tBBB\tFL \t\t01-01-1995 00:00:00\t\tD\tD\t01000\tN\tN\tN\t3\tN\t \t0\t",
    "NWK\tA\tAAA\tBBB\tSL \t\t01-01-1995 00:00:00\t\tD\tD\t01000\tN\tN\tN\t3\tN\t \t0\t",
    "NWK\tA\tAAA\tBBB\tBUS\t\t01-01-1995 00:00:00\t\tD\tD\t01000\tN\tN\tN\t3\tN\t \t0\t",
    "NWK\tA\tBBB\tCCC\tFL \t\t01-01-1995 00:00:00\t\tD\tD\t01000\tN\tN\tN\t3\tN\t \t0\t",
    "NWK\tA\tBBB\tCCC\tSL \t\t01-01-1995 00:00:00\t\tD\tD\t01000\tN\tN\tN\t3\tN\t \t0\t",
    "NWK\tA\tAAA\tFAR\tML \t\t01-01-1995 00:00:00\t\tD\tD\t01000\tN\tN\tN\t3\tN\t \t0\t",
    "NWK\tA\tCCC\tAAA\tUL \t\t01-01-1995 00:00:00\t31-12-2000 00:00:00\tU\tU\t01000\tN\tN\tN\t3\tN\t \t0\t",
    "TLK\tA\tAAA\tBBB\tFL \t377\t     \t100\t \t-1\t-1\t01-01-1995 00:00:00\t\t+02'00\t",
    "TLK\tA\tAAA\tBBB\tSL \t377\t     \t100\t \t-1\t-1\t01-01-1995 00:00:00\t\t+03'00\t",
    "TLK\tA\tAAA\tBBB\tFL \t377\t     \t100\t \t0\t0\t01-01-1995 00:00:00\t\t+03'00\t",
    "TLK\tA\tAAA\tBBB\tFL \t66\t1500 \t60\t \t-1\t-1\t01-01-1995 00:00:00\t\t+05'00\t",
    "TLK\tA\tBBB\tCCC\tFL \t377\t     \t100\t \t-1\t-1\t01-01-1995 00:00:00\t\t+02'00\t",
    "TLK\tA\tBBB\tCCC\tSL \t377\t     \t100\t \t-1\t-1\t01-01-1995 00:00:00\t\t+02'00\t",
])


def _lines(tmp_path):
    src = tmp_path / "Geography_test.txt"
    src.write_text(GEOGRAPHY, encoding="latin-1")
    data = bplan.from_geography(str(src))
    out = tmp_path / "bplan.json.gz"
    bplan.write(data, str(out))
    return data, bplan.load(str(out))


def test_bplan_keeps_the_lines_and_running_times_of_the_area(tmp_path):
    """Lines between timing points inside the area (not a bus link, a place outside it or a link that has ended);
    each line's running times for electric units by start and stop (not freight's)."""
    data, lines = _lines(tmp_path)
    assert data["lines"] == {"AAA BBB": ["FL", "SL"], "BBB CCC": ["FL", "SL"]}
    assert set(data["times"]["AAA BBB FL"]) == {"377"}
    assert lines.running_time("AAA", "BBB", "FL", "377", False, False) == 120
    assert lines.running_time("AAA", "BBB", "FL", "377", True, True) == 180
    assert lines.running_time("AAA", "BBB", "SL", "999", False, False) == 180     # another unit's where none
    assert lines.running_time("AAA", "BBB", "SL", "377", True, True) is None
    with gzip.open(tmp_path / "bplan.json.gz", "rt", encoding="utf-8") as fh:
        assert "Open Government Licence" in json.load(fh)["source"]
    assert not bplan.load(str(tmp_path / "missing.json.gz"))


def test_the_line_a_leg_most_likely_runs_on(tmp_path):
    """The only line; else the one whose running time fits the plan's time best; a leg it cannot tell keeps to the
    kind of line of the leg beside it; a VPT's own line code is kept, and the guess is marked as one."""
    _data, lines = _lines(tmp_path)
    assert lines.line_for("AAA", "BBB", 125, "377", False, False) == "FL"
    assert lines.line_for("AAA", "BBB", 180, "377", False, False) == "SL"
    assert lines.line_for("AAA", "BBB", 60, "377", False, False) == ""            # faster than either: no fit
    assert lines.line_for("BBB", "CCC", 120, "377", False, False) == ""           # the same either way

    def pt(loc, t, line=""):
        return SimpleNamespace(loc=loc, arr=t, dep=t, stops=False, line=line, line_guess=False)
    pts = [pt("AAA", 0), pt("BBB", 185), pt("CCC", 305)]
    assert bplan.guess_lines(pts, ["377/4"], lines) == 2
    assert [p.line for p in pts] == ["SL", "SL", ""] and pts[0].line_guess and pts[1].line_guess
    given = [pt("AAA", 0, "FL"), pt("BBB", 185), pt("CCC", 305)]
    bplan.guess_lines(given, ["377"], lines)
    assert given[0].line == "FL" and not given[0].line_guess


def _run(front_x, length=10.0, upto=None):
    way = [(0.0, 0.0), (100.0, 0.0)]
    upto = front_x if upto is None else upto
    body = [(max(0.0, front_x - length), 0.0), (front_x, 0.0)]
    return Running((front_x, 0.0), body, True, "A", "B", way, upto)


def test_a_following_train_is_held_back_behind_the_one_ahead():
    """Two trains the plan puts at one spot: the second is drawn behind the first along its own way, clear of it;
    one standing, or on a track alongside, is left where it is."""
    ahead, behind = _run(50.0), _run(49.0)
    out = spacing.separate([ahead, behind])
    assert out[0] is ahead
    assert out[1].front[0] <= ahead.body[0][0] - spacing.CLEAR + 1e-6 and out[1].way == behind.way
    side = Running((49.0, 6.0), [(39.0, 6.0), (49.0, 6.0)], True, "A", "B")
    assert spacing.separate([ahead, side])[1] is side
    still = Running((49.0, 0.0), [(39.0, 0.0), (49.0, 0.0)], False, "A", "A")
    assert spacing.separate([ahead, still])[1] is still
    tagged = spacing.separate([(ahead, "run"), (behind, "other")])
    assert tagged[1][1] == "other" and tagged[1][0].front[0] < 49.0
    assert spacing.held_back([(0.0, 0.0), (10.0, 0.0)], 4.0) == [(0.0, 0.0), (6.0, 0.0)]
    assert spacing.held_back([(0.0, 0.0), (10.0, 0.0)], 40.0) is None


def test_a_train_standing_at_another_stop_on_the_page_is_drawn():
    """Its units are drawn only at the place chosen, so a GTR train standing at any other stop on the page is drawn
    by follow.runs (it vanished while it stood); one whose units are drawn is not drawn twice."""
    route = SimpleNamespace(train="1A00XX", headcode="1A00", operator="", fleets=[], units=[])
    standing = Running((5.0, 5.0), [(5.0, 5.0), (5.0, 5.0)], False, "Beta", "Beta")
    got = follow.runs(None, None, False, False, True, False, lambda r, linger: standing,
                      lambda train: False, "#111111", "#222222", others=[route])
    assert len(got) == 1 and got[0][2] == ["1A00", "at Beta"]
    drawn = follow.runs(None, None, False, False, True, False, lambda r, linger: standing,
                        lambda train: True, "#111111", "#222222", others=[route])
    assert drawn == []
