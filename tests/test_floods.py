"""The Environment Agency's flood warnings near the railway (rstools.mapdata.floods). Stand-in answers only: the
tests never reach the web."""
from __future__ import annotations

import json

import pytest

from rstools.mapdata import floods as F
from rstools.mapdata import stretches as S

WARNINGS = {"items": [
    {"floodAreaID": "065WAF423", "severityLevel": 2, "severity": "Flood warning",
     "description": "River Ouse at Lewes Road", "message": "River levels are high.  Avoid low ground.",
     "timeRaised": "2026-12-10T17:40:00", "floodArea": {"county": "East Sussex", "riverOrSea": "River Ouse"}},
    {"floodAreaID": "SEA01", "severityLevel": 3, "severity": "Flood alert", "description": "Out at sea"},
    {"floodAreaID": "OLD01", "severityLevel": 4, "severity": "Warning no longer in force"},
    {"floodAreaID": "NEW01", "severityLevel": 1, "severity": "Severe flood warning", "description": "Unknown"}]}
AREAS = {"065WAF423": {"items": {"lat": 50.8290, "long": -0.1410, "notation": "065WAF423"}},
         "SEA01": {"items": {"lat": 53.5, "long": 2.5}}}


class Answer:
    def __init__(self, data):
        self.body = json.dumps(data).encode()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n=-1):
        return self.body


def stand_in(asked):
    def opener(req, timeout=0):
        url = req.full_url
        asked.append(url)
        if url == F.WARNINGS:
            return Answer(WARNINGS)
        area = url.rsplit("/", 1)[-1]
        if area in AREAS:
            return Answer(AREAS[area])
        import urllib.error
        raise urllib.error.HTTPError(url, 404, "not found", {}, None)
    return opener


def test_warnings_in_force_are_fetched_and_their_areas_kept(tmp_path):
    asked: list = []
    cache = str(tmp_path / "flood_areas.json")
    found, centres = F.fetch(stand_in(asked), cache)
    assert [(w.area, w.severity) for w in found] == [("065WAF423", 2), ("SEA01", 3), ("NEW01", 1)]
    assert found[0].message == "River levels are high. Avoid low ground." and found[0].river == "River Ouse"
    assert centres == {"065WAF423": (50.829, -0.141), "SEA01": (53.5, 2.5)}
    assert len(asked) == 4
    asked.clear()
    F.fetch(stand_in(asked), cache)
    assert asked == [F.WARNINGS, F.BASE + "id/floodAreas/NEW01"]      # (known areas are not asked again)


def test_only_warnings_near_the_railway_are_drawn():
    from rstools.network import model
    net = model.railway_only()
    found = F.warnings_in(WARNINGS)
    centres = {"065WAF423": (50.829, -0.141), "SEA01": (53.5, 2.5)}
    got, unknown = F.stretches(found, centres, S.Placer(net))
    assert unknown == 1 and len(got) == 1
    disc = got[0]
    assert len(disc.way) == 1 and disc.level == 3 and disc.colour == S.FLOOD_COLOURS[3]
    assert disc.card[0] == ("Flood warning: River Ouse at Lewes Road", "title")
    assert disc.card[1] == ("Flooding is expected", "warn") and disc.card[2][0].startswith("Near ")
    assert ("Raised 10/12/2026 17:40", "") in disc.card and disc.card[-1] == (F.CREDIT, "")
    assert F.summary(found, got, unknown) == (
        "Flood warnings: 1 warning near the railway shown, of 3 warnings in force in England (2 flood warnings or "
        "worse); 1 area not placed yet (asked for next time). " + F.CREDIT)


def test_a_wrong_answer_is_said_in_plain_words():
    with pytest.raises(F.FloodError, match="no list of warnings"):
        F.warnings_in({"items": {"one": 1}})

    def offline(req, timeout=0):
        raise OSError("no network")
    with pytest.raises(F.FloodError, match="could not be reached"):
        F.fetch(offline, "unused.json")


class _CutOff:
    """An answer cut off part way (http.client's IncompleteRead, which is not an OSError)."""

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n=-1):
        import http.client
        raise http.client.IncompleteRead(b"{")


def test_an_answer_cut_off_or_of_the_wrong_shape_is_passed_over(tmp_path):
    with pytest.raises(F.FloodError, match="could not be reached"):
        F.fetch(lambda req, timeout=0: _CutOff(), str(tmp_path / "flood_areas.json"))

    def opener(req, timeout=0):                                # (an area answered with a list, not an object)
        return Answer(WARNINGS) if req.full_url == F.WARNINGS else Answer([1, 2])
    found, centres = F.fetch(opener, str(tmp_path / "flood_areas.json"))
    assert len(found) == 3 and centres == {}
