"""The STP macro workbook's function 2 (vba/Berthing.bas): run in LibreOffice on made-up platform workings, it must
write the same berthing arrangements and lines to check as the app's Add berthing to platform workings
(packaging/macro_check_fn2.py compares them). Skipped where LibreOffice is not installed."""
from stpmacro_support import NEEDS_LIBREOFFICE

import macro_check_fn2
import workings_fixture as wf

pytestmark = NEEDS_LIBREOFFICE


def test_the_macro_writes_what_the_app_writes(tmp_path):
    jobs = [(wf.make(str(tmp_path / f"w{i}.xlsx"), station), "")
            for i, station in enumerate(["victoria", "london bridge", "brighton"])]
    assert macro_check_fn2.check_many(jobs, str(tmp_path / "run")) == [[], [], []]


def test_a_hand_made_section_and_a_unit_from_the_next_tab(tmp_path):
    foot = {"MO": [("Platform 14", "8 387 for 05 07 TO"), ("Platform 15", "12 377 for 05 50 TO"),
                   ("Platform 16", "4 377 for RP 06 20 TO")]}

    def edit(tab, rows):                          # Friday's tab forgets the berth lines of platform 16
        return [r for r in rows if not (tab == "FO" and str(r.get("dest", "")).startswith("Berth BI160"))]
    src = wf.make(str(tmp_path / "w.xlsx"), "victoria", edit=edit, footer=foot)
    assert macro_check_fn2.check(src, str(tmp_path / "run")) == []


def test_audit5_a_unit_into_the_siding_after_midnight_and_an_empty_train_out_of_a_berth(tmp_path):
    """(5.0.25 in the app) The workings' day starts at 03:00: a unit into the siding at 00+40 was taken as there before
    the 05+28 left, and the road called EMPTY. And a berth note's 05.05 and the empty train's 05+05 are one time."""
    from cwn_compare import workings_berthing

    def edit(_tab, rows):
        for row in rows:
            if row.get("id") == "5V74":
                row["time"], row["due"] = "00+40", "00.20"
            if row.get("id") == "1W92":
                row["id"], row["time"] = "5W92", "05+05"
        return rows
    src = wf.make(str(tmp_path / "w.xlsx"), "victoria", edit=edit)
    said = []
    app = workings_berthing.add_berthing(src, [], str(tmp_path), "app", said.append)
    assert not any("no train leaves a berth" in x for x in said) and "by guess" in app.look[0]
    # the app's own copy again: its guessed roads' notes and colour are taken off and made again
    assert macro_check_fn2.check_many([(src, ""), (app.chart, "")], str(tmp_path / "run")) == [[], []]


def test_the_apps_note_about_date_splits_is_not_the_macros(tmp_path):
    """(the owner, 25 Dec 2026) The macro leaves out the note of which part's diagrams were used: the check does not
    list it, and everything else is the same."""
    from cwn_compare import workings_berthing
    from test_stpmacro_fn3 import diagram, move, stop
    from test_berthing import train, xml as make_xml
    trains, diagrams = [], []
    for part, (start, end) in enumerate((("2027-05-16", "2027-09-15"), ("2027-09-16", "2027-12-11"))):
        for n in range(1, 13):
            hc, dep, arr = f"5A{n:02d}", f"{20 + part}:{n:02d}:00", f"{20 + part}:{n + 30}:00"
            trains.append(train(hc, f"{hc}{part}", [("BRGHTN", dep, "HOVEY36", arr, "4", "S3")]))
            diagrams.append(diagram(n, [move("BRGHTN", dep, "HOVEY36", arr, hc), stop("HOVEY36", "STABLD")],
                                    start=start, end=end))
    xml = tmp_path / "split.xml"
    xml.write_text(make_xml(trains, diagrams, "2027-05-16", "2027-12-11"), encoding="utf-8")
    src, said = wf.make(str(tmp_path / "w.xlsx"), "victoria"), []
    workings_berthing.add_berthing(src, [str(xml)], str(tmp_path), "app", said.append)
    assert any(x.startswith(macro_check_fn2.APP_ONLY) for x in said)
    assert macro_check_fn2.check(src, str(tmp_path / "run"), str(xml)) == []


def test_the_road_comes_from_an_attune_xml(tmp_path):
    from test_berthing import diagram, train, xml
    trains = [train("5V74", "1", [("VICT", "23:30:00", "VICTCS", "23:50:00", "10", "S2")]),
              train("1C04", "2", [("VICTCS", "05:28:00", "VICT", "05:32:00", "S2", "19")])]
    diagrams = [diagram(1, "377/4", [("VICT", "23:30:00", "VICTCS", "23:50:00", "5V74", "1", [])], "BI60 05+28"),
                diagram(60, "377/4", [("VICTCS", "05:28:00", "VICT", "05:32:00", "1C04", "2", [])], "Stabld")]
    plan = tmp_path / "plan.xml"
    plan.write_text(xml(trains, diagrams))
    src = wf.make(str(tmp_path / "w.xlsx"), "victoria")
    bad = tmp_path / "bad.xml"
    bad.write_text("<diagramExchange><trains/></diagramExchange>")
    got = macro_check_fn2.check_many([(src, str(plan)), (src, str(bad))], str(tmp_path / "run"))
    assert got == [[], []]                                        # (the bad XML refused in the same words)
