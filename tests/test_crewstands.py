"""Relief points and walking (rstools/crewstands.py) on the robustness checks' made-up plan (tests/test_robust.py):
1A01's unit stands at London Victoria from 08:00 to 08:05 (platform 15) and turns round as 1B01, and 1A03's from
08:06 to 09:30. Victoria is a relief point; the made-up compendium has a walk from platform 15 to the crew depot."""
import os
import sys

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rstools import crewstands as CS  # noqa: E402
from rstools.crew import compendium  # noqa: E402
import test_robust as R  # noqa: E402


@pytest.fixture
def plan(tmp_path, monkeypatch):
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    R.write_plan(str(tmp_path))
    compendium.save({
        "relief_points": [{"Place": "Victoria", "TIPLOC": "VICTRIC", "Source": "Crew prints"}],
        "walking": [{"From": "London Victoria P15", "To": "Victoria Crew Depot", "Minutes": "6"}],
        "sign_on": [{"Depot": "VIC", "Location": "Victoria Crew Depot"}]}, str(tmp_path / "data" / "crew_rules"))
    return tmp_path


def test_units_standing_at_a_relief_point_with_their_walks(plan):
    done = CS.run([str(plan / "plan.xml")], str(plan), where=str(plan / "data" / "crew_rules"))
    assert os.path.basename(done.path) == "Relief points and walking – plan.xlsx"
    assert done.summary == "2 stands long enough for a crew change at 1 relief point."
    wb = openpyxl.load_workbook(done.path)
    assert wb.sheetnames == ["By Station and Hour", "Stands", "Notes"]
    rows = [[c.value for c in r] for r in wb["Stands"].iter_rows(min_row=4) if r[0].value]
    head = [c.value for c in next(r for r in wb["Stands"].iter_rows() if r[0].value == "Part")]
    first = dict(zip(head, rows[0]))
    assert (first["Station"], first["Arrives"], first["Leaves"], first["Stand (min)"], first["How it stands"]) == (
        "London Victoria", "1A01", "1B01", 5, "Turns round")
    assert (first["Walk between platforms (min)"], first["Walk from"]) == (0, "Same platform")
    assert (first["Walk to sign-on (min)"], first["Sign-on point"], first["Walk to sign-on from"]) == (
        6, "Victoria Crew Depot", "Walking times")


def test_a_shorter_least_stand_and_no_relief_points(plan):
    found = CS.stands(__import__("rstools.crowding", fromlist=["read_plan"]).read_plan(
        [str(plan / "plan.xml")], (0, 1, 2, 3, 4))[0], {"VICTRIC"}, least=6 * 60)
    assert [(s.arrives, s.leaves) for s in found] == [("1A03", "1B03")]
    compendium.save({"relief_points": []}, str(plan / "data" / "crew_rules"))
    with pytest.raises(CS.CrewStandsError, match="Read crew prints"):
        CS.run([str(plan / "plan.xml")], str(plan), where=str(plan / "data" / "crew_rules"))


def test_walks_are_estimated_from_the_map_and_marked():
    stations = {"XTN": ("Xtown", 0.0, 0.0), "YTN": ("Ytown", 800.0, 0.0)}
    platforms = [[[0.0, 0.0, 10.0, 0.0], "1"], [[100.0, 0.0, 110.0, 0.0], "2;3"], [[5000.0, 0.0, 5010.0, 0.0], "4"]]
    w = CS.Walks([{"From": "Xtown P1", "To": "Xtown P3", "Minutes": "4"}], [{"Location": "Ytown Depot"}], stations,
                 platforms)
    assert w.between("XTN", "1", "2") == (2.0, CS.FROM_MAP)          # 100 m apart, 60 m to cross, 80 m a minute
    assert w.between("XTN", "3", "1") == (4.0, CS.FROM_LIST)
    assert w.between("XTN", "1", "4") == (None, CS.UNKNOWN)           # platform 4 is too far away to be Xtown's
    assert w.between("XTN", "2", "2") == (0.0, CS.SAME_PLACE)
    assert w.to_sign_on("XTN", "1") == (10.0, "Ytown Depot", CS.FROM_MAP)
    assert w.to_sign_on("YTN", "1") == (None, "Ytown Depot", CS.IN_ALLOWANCE)


def test_audit5_two_platforms_not_known_are_not_the_same_platform():
    """TIM-11: a stand with no platform in the plan was given a walk of nothing."""
    w = CS.Walks([], [], {}, [])
    assert w.between("XTN", "", "") == (None, CS.UNKNOWN)
    assert w.between("XTN", "DM", "DM") == (0.0, CS.SAME_PLACE)
