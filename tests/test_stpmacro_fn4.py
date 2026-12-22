"""The STP macro workbook's function 4 (rstools/stpmacro/vba/ChartIssues.bas): an STP XML's next-day workings
checked against the berths as the app checks them, on made-up plans. The macro runs in LibreOffice where it is
installed (packaging/macro_check_fn4.py); the app's side runs everywhere."""
import sys

import pytest
from stpmacro_support import NEEDS_LIBREOFFICE, own_folders

import macro_check_fn4 as F
import test_berthing as TB


def faults_plan():
    """The base plan plus a unit of each fault: BI7 berths on platform 2 but its next working, BI70, leaves from
    platform 3; BI8 is a 387/3 but BI80 needs a 377/4; BI9's next working, BI90, starts at Hove (so nothing at
    Hove works BI90 either); BI6's notes name BI99, which the XML does not have; BI11 (weekdays) goes on to BI110
    on Mondays only."""
    trains, diagrams = TB.base_plan()
    trains += [TB.train("5X07BS", "40", [("HOVE", "00:40:00", "BRGHTN", "01:00:00", "", "2")]),
               TB.train("2X70BS", "41", [("BRGHTN", "06:00:00", "HOVE", "06:05:00", "3", "")]),
               TB.train("5X08BS", "42", [("HOVE", "00:50:00", "BRGHTN", "01:10:00", "", "5")]),
               TB.train("2X80BS", "43", [("BRGHTN", "06:10:00", "HOVE", "06:15:00", "5", "")]),
               TB.train("5X09BS", "44", [("HOVE", "01:00:00", "BRGHTN", "01:20:00", "", "9")]),
               TB.train("2X90BS", "45", [("HOVE", "06:20:00", "VIC", "07:20:00", "", "")]),
               TB.train("5X11BS", "46", [("HOVE", "01:10:00", "BRGHTN", "01:30:00", "", "10")], days=TB.WEEKDAYS),
               TB.train("2X11BS", "47", [("BRGHTN", "06:30:00", "HOVE", "06:35:00", "10", "")])]
    diagrams = [d.replace("Stabld", "BI99 06:00") if 'id="6"' in d else d for d in diagrams]
    diagrams += [TB.diagram(7, "377/4", [("HOVE", "00:40:00", "BRGHTN", "01:00:00", "5X07BS", "40", [])],
                            "BI70 06:00"),
                 TB.diagram(70, "377/4", [("BRGHTN", "06:00:00", "HOVE", "06:05:00", "2X70BS", "41", [])], "Stabld"),
                 TB.diagram(8, "387/3", [("HOVE", "00:50:00", "BRGHTN", "01:10:00", "5X08BS", "42", [])],
                            "BI80 06+10"),
                 TB.diagram(80, "377/4", [("BRGHTN", "06:10:00", "HOVE", "06:15:00", "2X80BS", "43", [])], "Stabld"),
                 TB.diagram(9, "377/4", [("HOVE", "01:00:00", "BRGHTN", "01:20:00", "5X09BS", "44", [])],
                            "BI90 06:20"),
                 TB.diagram(90, "377/4", [("HOVE", "06:20:00", "VIC", "07:20:00", "2X90BS", "45", [])], "Stabld"),
                 TB.diagram(11, "377/4", [("HOVE", "01:10:00", "BRGHTN", "01:30:00", "5X11BS", "46", [])],
                            "BI110 06.30MO (F)", days=TB.WEEKDAYS),
                 TB.diagram(110, "377/4", [("BRGHTN", "06:30:00", "HOVE", "06:35:00", "2X11BS", "47", [])],
                            "Stabld")]
    return TB.xml(trains, diagrams)


@pytest.fixture
def files(tmp_path, monkeypatch):
    own_folders(monkeypatch, tmp_path)
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    (tmp_path / "faults.xml").write_text(faults_plan())
    trains, diagrams = TB.base_plan()
    (tmp_path / "plan.xml").write_text(TB.xml(trains, diagrams))
    TB.make_chart(str(tmp_path / "chart.xlsx"))
    return tmp_path


def test_stage14_the_app_flags_each_fault_the_macro_is_checked_against(files):
    """The app's side of the comparison finds every fault in the made-up plan, in the Notes' words."""
    got = F.app_lines(str(files / "faults.xml"))
    assert got[0].startswith("Attune's next-day workings were checked against the berths. 28 workings do not work")
    joined = "\n".join(got)
    assert "Brighton, platform 2, Monday night: BI7 (377/4) in on 5X07BS: Berthed on platform 2, but 2X70BS " \
           "leaves from platform 3." in joined
    assert "BI8 (387/3) in on 5X08BS: A 387/3 unit, but BI80 (Tue) needs a 377/4." in joined
    assert "Its next working in Attune's notes, BI99 (Tue), is not in the XML." in joined
    assert "BI90 (Tue) 2X90BS from HOVE: no 377/4 unit berthed there to work it." in joined
    assert F.app_lines(str(files / "plan.xml")) == [
        "Attune's next-day workings were checked against the berths. Every one works at the berth."]


@NEEDS_LIBREOFFICE
def test_stage14_the_macro_finds_what_the_app_finds_and_marks_the_berths(files):
    """The faults plan: the macro's summary and Notes lines are the app's, word for word, and the chart's berths
    the flagged units stand on (Brighton platforms 2 and 5, found through the Data sheet's berth list) are marked."""
    import openpyxl
    wb = openpyxl.load_workbook(files / "chart.xlsx")
    wb["Brighton"]["A12"], wb["Brighton"]["A14"] = "Plat 2", "Plat 5"
    wb.save(files / "chart2.xlsx")
    done, said, marks = F.run_macro(str(files / "faults.xml"), str(files / "chart2.xlsx"), str(files / "run"))
    assert done.endswith("macro copy.xlsx") and (files / "run" / "macro copy.xlsx").is_file()
    assert said.split("\n") == F.app_lines(str(files / "faults.xml"))
    assert marks.split("\n") == ["Brighton\tPlat 2", "Brighton\tPlat 5"]


@NEEDS_LIBREOFFICE
def test_stage14_the_macro_agrees_when_every_working_works(files):
    assert F.check(str(files / "plan.xml"), str(files / "chart.xlsx"), str(files / "run")) == []


@NEEDS_LIBREOFFICE
def test_the_macro_words_a_sidings_roads_and_parts_its_name_as_the_app_does(files):
    """(5.0.21, the owner) a numbered road at a place named as a siding is a road, not a platform; a name Attune ran
    together is parted. The macro's lines are the app's, word for word."""
    (files / "siding.xml").write_text(faults_plan().replace('longDesc="Brighton"',
                                                            'longDesc="Brighton BerthingDown Siding"'))
    got = F.app_lines(str(files / "siding.xml"))
    assert "Brighton Berthing Down Siding, road 2, Monday night: BI7 (377/4) in on 5X07BS: Berthed on road 2, but " \
           "2X70BS leaves from road 3." in "\n".join(got)
    _done, said, _marks = F.run_macro(str(files / "siding.xml"), str(files / "chart.xlsx"), str(files / "run"))
    assert said.split("\n") == got
