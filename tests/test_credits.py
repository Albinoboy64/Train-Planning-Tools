"""Credits (audit 4): the built-in Section 4 rules are credited in the notices, the network view's credit names only
the map data it draws now, and the README's list names every data source the notices credit."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.network import credits  # noqa: E402

from shared_fixtures import ROOT, read_repo as _read


def test_the_network_views_credit_names_only_what_is_drawn():
    assert credits.map_credit("") == [] and credits.map_credit("routes") == []        # (Network Rail's lines alone)
    assert credits.map_credit("tracks") == [credits.OSM]          # every track round the view: OpenStreetMap's too
    assert credits.map_credit("", "electric") == [credits.OSM]    # the electrification overlay is OpenStreetMap's
    assert credits.map_credit("", "tps") == []                    # line speeds are Network Rail's
    assert credits.map_credit("routes", "", background=True) == [credits.OS]
    assert credits.map_credit("tracks", "electric", True) == [credits.OSM, credits.OS]
    assert credits.OSM == "© OpenStreetMap contributors"
    assert credits.OS == "Contains OS data © Crown copyright and database right"


def test_the_built_in_section4_rules_are_credited_in_the_notices():
    notices = _read("rstools", "assets", "THIRD_PARTY_NOTICES.txt")
    assert "rstools/timetable/section4_builtin.json.gz" in notices
    assert "Engineering Access Statement" in notices
    assert all(len(line) <= 120 for line in notices.splitlines())


def test_every_shipped_data_file_is_credited_in_the_notices():
    """Each data file the app ships that was made from someone else's data is credited by name or source."""
    notices = _read("rstools", "assets", "THIRD_PARTY_NOTICES.txt")
    source = {"section4_builtin.json.gz": "Engineering Access Statement", "stations.json.zst": "NaPTAN",
              "tracks.json.zst": "NWR Track Model", "mileage.json.zst": "route mileages",
              "infra.json.zst": "mileposts", "osm.json.zst": "osm.json.zst", "basemap.json.zst": "OS Open Zoomstack",
              "bplan.json.zst": "BPLAN", "places.json.zst": "timing points", "tps.json.zst": "TPS",
              "crs.json.gz": "crs.json.gz", "service_codes.json.gz": "service_codes.json.gz",
              "delay_reasons.json.gz": "delay_reasons.json.gz",
              "signalling_shared.json.gz": "signalling_shared.json.gz", "review.json.zst": "review.json.zst",
              "overview.json.zst": "overview.json.zst", "detail_off.json.zst": "detail_off.json.zst",
              "fitted.json.zst": "fitted.json.zst"}
    shipped = {name for folder in ("network", "livefeed", "statspack", "timetable")
               for name in os.listdir(os.path.join(ROOT, "rstools", folder))
               if name.endswith((".json.gz", ".json.zst"))}
    # finds files of both kinds: when the network files moved from .json.gz to .json.zst, this test quietly
    # stopped covering them (4.37.25)
    assert {n.rsplit(".", 1)[1] for n in shipped} == {"gz", "zst"}, shipped
    assert shipped <= set(source), shipped - set(source)
    for name in shipped:
        assert source[name] in notices, name


def test_the_readme_credits_each_data_source_the_notices_name():
    readme = _read("README.md")
    part = readme.split("## Third-party software", 1)[1].split("\n## ", 1)[0]
    for name in ("Engineering Access Statement", "NaPTAN", "track model", "AC0000849662", "OpenStreetMap",
                 "OS Open Zoomstack", "BPLAN", "TPS", "CORPUS", "Open Rail Data wiki", "Knowledgebase",
                 "Historical Service Performance", "delay attribution", "OpenTrainTimes", "Environment Agency",
                 "Met Office", "Estimates of station usage", "Qt for Python", "pypdfium2", "PyInstaller"):
        assert name in part, name
    assert not re.search(r"charset", part)                       # (left out of the exe: not credited as used)


def test_the_track_models_credit_gives_the_extract_the_app_ships():
    """The README's data list and the notices name the track model's extract by date: both must give the one the
    shipped tracks were made from (5.0.2 moved to the 23 November 2026 extract and both still said 10 February
    2025 until 5.0.24)."""
    from rstools.network import datadates
    day = datadates._day(datadates.model_date())
    assert day
    for text in (_read("README.md"), _read("rstools", "assets", "THIRD_PARTY_NOTICES.txt")):
        said = re.findall(r"[Tt]rack [Mm]odel,? extract of (\d{1,2} [A-Z][a-z]+ \d{4})", text)
        assert said and set(said) == {day}, said
