"""Check crowding and performance (rstools.crowding), on a made-up plan and made-up counts.

The plan, Mondays to Fridays from 13/12/2026: 1A01 leaves Brighton 07:00, Haywards Heath 07:16 and reaches London
Victoria 08:00 as one 377/4 (diagram BI1, which comes back as 1B01 at 09:00, at Brighton 10:00). 1A03 leaves at 07:30
the same way as two 377/4s (BI2 and BI3, back as 1B03). BI9 (377/4) stands at Brighton from 06:00 to 12:00. The
counts have 1A01 nearly full at Haywards Heath and 1A03 a third full."""
import datetime as dt
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rstools import crowding as CR  # noqa: E402
import test_berthing as B  # noqa: E402
import test_loadings as L  # noqa: E402

WEEKDAYS = "NNYYYYYNN"          # Attune daysRun: Monday to Friday
DATES = [dt.date(2026, 12, 14), dt.date(2026, 12, 15), dt.date(2026, 12, 16), dt.date(2026, 12, 17)]


def _t(mins):
    return f"{mins // 60:02d}:{mins % 60:02d}:00"


def _up(dep):
    return [("BRGHTN", _t(dep), "HYWRDSH", _t(dep + 15), "4", "1"),
            ("HYWRDSH", _t(dep + 16), "VICTRIC", _t(dep + 60), "1", "15")]


def _down(dep):
    return [("VICTRIC", _t(dep), "BRGHTN", _t(dep + 60), "15", "4")]


def write_plan(folder):
    os.makedirs(folder, exist_ok=True)
    trains = [B.train("1A01BS", "1", _up(420), WEEKDAYS), B.train("1B01BS", "2", _down(540), WEEKDAYS),
              B.train("1A03BS", "3", _up(450), WEEKDAYS), B.train("1B03BS", "4", _down(570), WEEKDAYS),
              B.train("5Z09BS", "5", [("HOVE", "05:50:00", "BRGHTN", "06:00:00", "", "4")], WEEKDAYS),
              B.train("5Z10BS", "6", [("BRGHTN", "12:00:00", "HOVE", "12:10:00", "4", "")], WEEKDAYS)]
    diagrams = [B.diagram(1, "377/4", [("BRGHTN", _t(420), "VICTRIC", _t(480), "1A01BS", "1", []),
                                       ("VICTRIC", _t(540), "BRGHTN", _t(600), "1B01BS", "2", [])], "Stabld",
                          days=WEEKDAYS),
                B.diagram(2, "377/4", [("BRGHTN", _t(450), "VICTRIC", _t(510), "1A03BS", "3", [2, 3]),
                                       ("VICTRIC", _t(570), "BRGHTN", _t(630), "1B03BS", "4", [2, 3])], "Stabld",
                          days=WEEKDAYS),
                B.diagram(3, "377/4", [("BRGHTN", _t(450), "VICTRIC", _t(510), "1A03BS", "3", [2, 3]),
                                       ("VICTRIC", _t(570), "BRGHTN", _t(630), "1B03BS", "4", [2, 3])], "Stabld",
                          days=WEEKDAYS),
                B.diagram(9, "377/4", [("HOVE", "05:50:00", "BRGHTN", "06:00:00", "5Z09BS", "5", []),
                                       ("BRGHTN", "12:00:00", "HOVE", "12:10:00", "5Z10BS", "6", [])], "Stabld",
                          days=WEEKDAYS)]
    path = os.path.join(folder, "plan.xml")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(B.xml(trains, diagrams))
    return path


def write_counts(folder, full=380, light=260, form_1a01="377/4", form_1a03="377/4+377/4"):
    os.makedirs(folder, exist_ok=True)
    rows = []
    for d in DATES:
        rows += [L.row("1A01", d, "BTN", "Brighton", "07:00", 200, form_1a01),
                 L.row("1A01", d, "HHE", "Haywards Heath", "07:16", full, form_1a01),
                 L.row("1A03", d, "BTN", "Brighton", "07:30", 150, form_1a03),
                 L.row("1A03", d, "HHE", "Haywards Heath", "07:46", light, form_1a03)]
    return L.write_book(os.path.join(folder, "loads.xlsx"), rows)


def make_smoke(folder):
    """The smoke list's crowding run: the made-up plan and counts in folder/crowd."""
    write_plan(os.path.join(folder, "crowd"))
    write_counts(os.path.join(folder, "crowd"))


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    return tmp_path


def _confirm(where, formations=("377/4", "377/4+377/4"), platforms=(("BTN", "4"), ("HHE", "1"), ("VIC", "15"))):
    from rstools import csvfile
    folder = CR.rules_folder(where)
    csvfile.write(os.path.join(folder, CR.FORMATIONS + ".csv"), CR.RULE_LISTS[CR.FORMATIONS],
                  [{"Formation": f, "Allowed": "Yes", "Source": "Owner", "Confirmed": "Yes"} for f in formations])
    csvfile.write(os.path.join(folder, CR.PLATFORMS + ".csv"), CR.RULE_LISTS[CR.PLATFORMS],
                  [{"Station": s, "Platform": p, "Usable metres": "250", "Source": "Owner", "Confirmed": "Yes"}
                   for s, p in platforms])


def _query(tmp, **kw):
    xml = write_plan(str(tmp / "in"))
    return CR.Query((xml,), (write_counts(str(tmp / "in"), **kw),), source="none")


def test_the_full_train_is_ranked_worst_with_its_figures(data):
    rep = CR.run_check(_query(data), where=str(data / "data"))
    worst = rep.found[0]
    assert worst.train.headcode == "1A01" and worst.fig.days_counted == 4
    assert worst.classes == ("377/4",) and worst.cap.total == 388
    assert worst.fig.used == pytest.approx(97.9) and worst.fig.days_full == 0
    # 380 people with 243 seats from Haywards Heath (07:16) to Victoria (08:00): 44 minutes standing
    assert worst.fig.standing_minutes == 44.0
    assert rep.found[1].train.headcode == "1A03" and rep.found[1].fig.used == pytest.approx(33.5)


def test_the_dft_measure_counts_standard_class_at_the_critical_point(data):
    rep = CR.run_check(_query(data), where=str(data / "data"))
    f = rep.found[0].fig
    # arriving at Victoria 08:00 (morning peak): the load leaving Haywards Heath, less 20 first class seats; 44
    # minutes from there, so no standing allowance: 360 against 223 standard seats
    assert (f.pixc_city, f.pixc_peak, f.critical_load, f.pixc) == ("VIC", "Morning", 360.0, 137.0)


def test_the_rules_lists_are_drafted_for_the_owner_and_kept(data):
    where = str(data / "data")
    CR.run_check(_query(data), where=where)
    rules = CR.load_rules(where)
    assert set(rules.formations) == {"377/4", "377/4+377/4"}
    assert not any(confirmed for _ok, confirmed, _src in rules.formations.values())
    _confirm(where, formations=("377/4",))
    assert CR.draft_rules([("377/4",), ("377/4", "377/4")], {}, where) == (1, 0)
    rules = CR.load_rules(where)
    assert rules.formations["377/4"] == (True, True, "Owner") and rules.formation_ok(("377/4", "377/4")) is None


def test_fixes_wait_for_confirmed_rules(data):
    rep = CR.run_check(_query(data), where=str(data / "data"))
    assert rep.fixes and not any(f.proposed for f in rep.fixes)
    assert any("not confirmed" in p for f in rep.fixes for p in f.problems)


def test_lengthening_and_swapping_are_proposed_once_the_rules_are_confirmed(data):
    where = str(data / "data")
    _confirm(where)
    rep = CR.run_check(_query(data), where=where)
    kinds = {f.kind: f for f in rep.fixes if f.proposed}
    ln = kinds[CR.LENGTHEN]
    assert ln.what == "Attach unit BI9 (377/4) to 1A01 at Brighton, detach on its return there"
    assert ln.relieved == 137.0 and ln.trains == ("1A01",)
    sw = kinds[CR.SWAP]
    assert sw.trains == ("1A01", "1A03") and sw.relieved > 0
    assert rep.fixes[0].proposed and rep.fixes == sorted(rep.fixes, key=lambda f: (not f.proposed, -f.relieved,
                                                                                    f.train.train.dep, f.kind))


def test_a_platform_too_short_stops_a_lengthening(data):
    where = str(data / "data")
    _confirm(where)
    from rstools import csvfile
    csvfile.write(os.path.join(CR.rules_folder(where), CR.PLATFORMS + ".csv"), CR.RULE_LISTS[CR.PLATFORMS],
                  [{"Station": s, "Platform": p, "Usable metres": m, "Source": "Owner", "Confirmed": "Yes"}
                   for s, p, m in (("BTN", "4", "250"), ("HHE", "1", "120"), ("VIC", "15", "250"))])
    rep = CR.run_check(_query(data), where=where)
    ln = next(f for f in rep.fixes if f.kind == CR.LENGTHEN)
    assert not ln.proposed and ln.problems == ["too long for Haywards Heath platform 1 (120 m)"]


def test_short_forming_is_given_as_evidence(data):
    rep = CR.run_check(_query(data, form_1a03="377/4"), where=str(data / "data"))
    light = next(c for c in rep.found if c.train.headcode == "1A03")
    assert light.fig.short_days == 4
    assert light.evidence[0] == "Ran with fewer units than planned on 4 of 4 days counted (GTR's counts)."


def test_bad_queries_are_refused_in_plain_words():
    assert CR.check_query(CR.Query((), ("a",))) == "Choose the Attune XML."
    assert CR.check_query(CR.Query(("x",), ())) == "Choose GTR's passenger loading file for one or more periods."
    assert "wrong way round" in CR.check_query(CR.Query(("x",), ("a",), dates=(DATES[1], DATES[0])))


def test_the_word_report_and_workbook_are_written(data):
    import re
    import zipfile
    import openpyxl
    from rstools import crowdreport as RP
    where = str(data / "data")
    _confirm(where)
    os.makedirs(str(data / "out"))
    done = RP.run(_query(data), str(data / "out"), where=where)
    assert os.path.basename(done.path) == "Crowding and performance – plan.docx"
    assert os.path.basename(done.workbook) == "Crowding and performance – plan.xlsx"
    assert done.summary == ("4 trains checked; 1 is 90% full or more at the busiest point (median 66%); 2 fixes "
                            "proposed.")
    with zipfile.ZipFile(done.path) as z:
        doc = re.sub(r"<[^>]+>", " ", z.read("word/document.xml").decode())
    for words in ("The worst trains", "Suspected reasons", "Proposed fixes", "Attach unit BI9 (377/4) to 1A01",
                  "The Department for Transport", "Rules confirmed: 2 of 2 unit formations and 3 of 3 platform"):
        assert words in doc, words
    wb = openpyxl.load_workbook(done.workbook)
    assert wb.sheetnames == ["All Trains", "Suspected Reasons", "Fixes", "DfT Crowding", "Unit Formations",
                             "Platform Lengths", "Notes"]
    again = RP.run(_query(data), str(data / "out"), where=where)
    assert os.path.basename(again.path) == "Crowding and performance – plan (2).docx"


def test_side_by_side_lists_the_worst_trains(data):
    from rstools.live import adapters
    from rstools.live.model import ISSUE
    q = _query(data)
    res = adapters.crowding({"query": q}, lambda m: None)
    first = res.items[0]
    assert (first.label, first.state) == ("1A01 07:00 Brighton to London Victoria (C)", ISSUE)
    assert first.notes[0].startswith("Capacity used (%): 97.9; Days full: 0; Standing (min): 44.0")


def test_the_network_view_colours_trains_by_the_last_check(data):
    where = str(data / "data")
    CR.run_check(_query(data), where=where)
    table = CR.expected_loads(where)
    assert table == {"1A01|420": 97.9, "1A03|450": 33.5}
    assert CR.load_colour("1A01BS", 420 * 60, table) == "#D83A3A"
    assert CR.load_colour("1A03", 451 * 60, table) == "#5DAA45"          # a minute off: the same train
    assert CR.load_colour("1B01", 540 * 60, table) is None
