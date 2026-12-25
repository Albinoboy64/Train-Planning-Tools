"""The track map's reports as commands (rstools/commands/trackmap.py, 5.0.52): the files the menu items save."""
import os
import sys

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import TrainPlanningTools as app
import test_crowding as C
import test_trackmap as T
from rstools.mapdata import seats

world = T.world


def _cells(path):
    return {ws.title: [[c.value for c in r] for r in ws.iter_rows()] for ws in openpyxl.load_workbook(path)}


def test_the_coverage_command_saves_the_menus_report(world, capsys):
    from rstools.trackmap.engine import coverage, save_coverage
    from rstools.trackmap.pdfmap import import_map
    for d in ("cli", "menu"):
        (world / d).mkdir()
    xml = str(world / "plan.xml")
    with pytest.raises(SystemExit) as stopped:
        app.main(["map-coverage", "--xml", xml, "--out", str(world / "cli")])
    assert stopped.value.code == 1 and "No track map has been added yet" in capsys.readouterr().out
    import_map(str(world / "map.pdf"))
    app.main(["map-coverage", "--xml", xml, "--day", "sat", "--out", str(world / "cli")])
    assert "fully on the maps" in capsys.readouterr().out
    save_coverage(coverage(xml, 5), str(world / "menu"), 5)
    name = "Track map coverage \u2013 Saturday.xlsx"
    assert os.listdir(world / "cli") == os.listdir(world / "menu") == [name]
    assert _cells(world / "cli" / name) == _cells(world / "menu" / name)


def test_the_seats_command_saves_the_windows_report(tmp_path, monkeypatch, capsys):
    """Seats on a stretch, as the map's window lists it: its network's trains and names, the same times."""
    from rstools.network import model
    from rstools.statspack.fleet import FleetTable
    from rstools.trackmap.route import still_running, trains_on
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    xml = C.write_plan(str(tmp_path))
    for d in ("cli", "map"):
        (tmp_path / d).mkdir()
    app.main(["stretch-seats", "--xml", xml, "--from", "BTN", "--to", "hywrdsh", "--out", str(tmp_path / "cli")])
    assert "2 trains between Brighton and " in capsys.readouterr().out
    net = model.add_stations(model.build(model.merged(trains_on(xml, 0), still_running(xml, 0))))
    rows = seats.passing(net.routes, "BRGHTN", "HYWRDSH", net.names, FleetTable.load(), 0, 86399, 0)
    seats.save(str(tmp_path / "map"), net.names["BRGHTN"], net.names["HYWRDSH"], 0, 86399, rows)
    (name,) = os.listdir(tmp_path / "map")
    assert os.listdir(tmp_path / "cli") == [name] and name.startswith("Seats Brighton \u2013 ")
    assert _cells(tmp_path / "cli" / name) == _cells(tmp_path / "map" / name)
    app.main(["stretch-seats", "--xml", xml, "--from", "Brighton", "--to", "HHE", "--between", "07:00-07:29",
              "--format", "pdf", "--out", str(tmp_path / "cli"), "--name", "early"])
    assert "1 train between" in capsys.readouterr().out and (tmp_path / "cli" / "early.pdf").stat().st_size


@pytest.mark.parametrize("more, code, said", [
    (["--to", "Nowhere"], 1, "Not found in the timetable: Nowhere"), (["--to", "BRGHTN"], 1, "are the same"),
    (["--to", "HYWRDSH", "--day", "Sun"], 1, "No trains run on Sunday"),
    (["--to", "HYWRDSH", "--between", "02:00-03:00"], 1, "No train runs between"),
    (["--to", "HYWRDSH", "--between", "09:00"], 2, "needs two times"),
    (["--to", "HYWRDSH", "--between", "09:00-08:00"], 2, "earlier time first"),
    (["--to", "HYWRDSH", "--day", "S"], 2, "one day of the week")])
def test_a_wrong_choice_is_said(tmp_path, monkeypatch, capsys, more, code, said):
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    with pytest.raises(SystemExit) as stopped:
        app.main(["stretch-seats", "--xml", C.write_plan(str(tmp_path)), "--from", "Brighton", *more, "--out",
                  str(tmp_path)])
    told = capsys.readouterr()
    assert stopped.value.code == code and said in told.out + told.err
