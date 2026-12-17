"""The STP macro workbook's function 2 (vba/Berthing.bas): run in LibreOffice on made-up platform workings, it must
write the same berthing arrangements and lines to check as the app's Add berthing to platform workings
(packaging/macro_check_fn2.py compares them). Skipped where LibreOffice is not installed."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "packaging"))

import macro_check  # noqa: E402
import macro_check_fn2  # noqa: E402
import workings_fixture as wf  # noqa: E402

pytestmark = pytest.mark.skipif(not macro_check.available(), reason="LibreOffice is not installed")


@pytest.mark.parametrize("station", ["victoria", "london bridge", "brighton"])
def test_the_macro_writes_what_the_app_writes(tmp_path, station):
    src = wf.make(str(tmp_path / "w.xlsx"), station)
    assert macro_check_fn2.check(src, str(tmp_path / "run")) == []


def test_a_hand_made_section_and_a_unit_from_the_next_tab(tmp_path):
    foot = {"MO": [("Platform 14", "8 387 for 05 07 TO"), ("Platform 15", "12 377 for 05 50 TO"),
                   ("Platform 16", "4 377 for RP 06 20 TO")]}

    def edit(tab, rows):                          # Friday's tab forgets the berth lines of platform 16
        return [r for r in rows if not (tab == "FO" and str(r.get("dest", "")).startswith("Berth BI160"))]
    src = wf.make(str(tmp_path / "w.xlsx"), "victoria", edit=edit, footer=foot)
    assert macro_check_fn2.check(src, str(tmp_path / "run")) == []


def test_the_road_comes_from_an_attune_xml(tmp_path):
    from test_berthing import diagram, train, xml
    trains = [train("5V74", "1", [("VICT", "23:30:00", "VICTCS", "23:50:00", "10", "S2")]),
              train("1C04", "2", [("VICTCS", "05:28:00", "VICT", "05:32:00", "S2", "19")])]
    diagrams = [diagram(1, "377/4", [("VICT", "23:30:00", "VICTCS", "23:50:00", "5V74", "1", [])], "BI60 05+28"),
                diagram(60, "377/4", [("VICTCS", "05:28:00", "VICT", "05:32:00", "1C04", "2", [])], "Stabld")]
    plan = tmp_path / "plan.xml"
    plan.write_text(xml(trains, diagrams))
    src = wf.make(str(tmp_path / "w.xlsx"), "victoria")
    assert macro_check_fn2.check(src, str(tmp_path / "run"), str(plan)) == []
    bad = tmp_path / "bad.xml"
    bad.write_text("<diagramExchange><trains/></diagramExchange>")
    assert macro_check_fn2.check(src, str(tmp_path / "run2"), str(bad)) == []    # refused in the same words
