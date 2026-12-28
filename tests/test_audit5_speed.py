"""The speed findings of the audit of 5.0.24: the same results from less work. Counts of the work done are checked,
never times. Made-up data only."""
import datetime as dt
import gc
import json
import os
import re
import sys
import threading
import zipfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SX = (0, 1, 2, 3, 4)


def test_a_places_station_code_does_not_look_for_the_data_folder_each_time(monkeypatch):
    from rstools import dataupdates
    from rstools.livefeed import delays
    from rstools.statspack import loadings
    loadings.forget_crs()
    asked = []
    real = dataupdates.crs_path
    monkeypatch.setattr(dataupdates, "crs_path", lambda *a: asked.append(1) or real(*a))
    got = {delays.place(t) for t in ("BRGHTN", "VICTRIC", "NOWHERE") for _ in range(50)}
    assert "BTN" in got and "NOWHERE" in got and len(asked) == 1
    loadings.forget_crs()                                      # (Data updates made new ones: looked for again)
    delays.place("BRGHTN")
    assert len(asked) == 2


def test_a_trains_crew_turns_are_found_without_reading_every_row(monkeypatch):
    from rstools.berthing import splitcrew as SC
    rows = [{"Train": f"1A{n % 40:02d}xx", "Days": ("SX", "SO", "")[n % 3], "Joins at": f"{n % 24:02d}:10", "Turn": n}
            for n in range(2000)]
    looked = []
    real = SC._days
    monkeypatch.setattr(SC, "_days", lambda c: looked.append(1) or real(c))
    crew = SC.Crew(work=rows)
    for hc in ("1A07", "1a39", "9Z99"):
        for days in (SX, (5,), (6,)):
            want = [r for r in rows if r["Train"][:4] == hc.upper() and real(r["Days"]) & set(days)]
            assert SC.turns_of(crew, hc, days, None) == want
    assert len(looked) == len(rows)
    rows.append({"Train": "9Z99", "Days": "", "Joins at": ""})             # (a row added later is found too)
    assert SC.turns_of(crew, "9Z99", SX, None) == rows[-1:]


def _tpr(path, name):
    from reportlab.pdfgen.canvas import Canvas
    c = Canvas(str(path))
    for page in range(2):
        c.setFont("Helvetica", 16)
        c.drawString(60, 760, f"5.2.{page + 1} {name} Values")
        c.setFont("Helvetica", 10)
        c.drawString(60, 700, f"{name} words on page {page + 1} of the rules.")
        c.showPage()
    c.save()
    return str(path)


def test_several_timing_rule_pdfs_read_side_by_side_give_the_same(tmp_path):
    from rstools.timetable import tpr
    paths = [_tpr(tmp_path / f"r{n}.pdf", name) for n, name in enumerate(("Headway", "Junction", "Platform"))]
    said = []
    together = tpr.read_tpr(paths, said.append)
    one_by_one = [tpr.read_tpr([p]) for p in paths]
    assert together.paragraphs == [x for d in one_by_one for x in d.paragraphs] and together.paragraphs
    assert together.files == paths and [s for s in said if s.startswith("Reading")] == [
        "Reading r0.pdf", "Reading r1.pdf", "Reading r2.pdf"]
    (tmp_path / "bad.pdf").write_bytes(b"not a pdf")
    with pytest.raises(tpr.TPRError, match="bad.pdf"):
        tpr.read_tpr([paths[0], str(tmp_path / "bad.pdf")])


def _history(n, trains=200):
    from rstools import changehistory as H
    out = []
    for i in range(n):
        out = H.record(out, [f"old{i}.xml"], [f"new{i}.xml"], [
            H.Kept(f"1A{t:03d}", SX, ("Retimed",), 1000 * i + t, 1000 * i + t + 300, "BRGHTN") for t in range(trains)],
            today=dt.date(2026, 12, 1))
    return out


def test_a_long_change_history_keeps_its_latest_and_stays_readable(tmp_path, monkeypatch):
    from rstools import changehistory as H
    from rstools import limits
    where = str(tmp_path / "h.json")
    entries = _history(30)
    one = len(json.dumps([[t.train, list(t.days), list(t.kinds), t.was, t.now, t.at] for t in entries[-1].trains]))
    real = limits.get
    monkeypatch.setattr(limits, "get", lambda k: one * 10 if k == "SETTINGS_MAX_BYTES" else real(k))
    assert H.save(entries, where)
    back = H.load(where)
    assert 5 <= len(back) < 30 and back == entries[-len(back):]            # (it read as empty)


def test_an_earlier_change_is_found_without_reading_every_change():
    from rstools import changehistory as H

    class Counted(tuple):                                                 # (a change's days, looked at)
        looks = 0

        def __iter__(self):
            Counted.looks += 1
            return super().__iter__()
    entries = _history(20)
    for e in entries:
        for k in e.trains:
            k.days = Counted(k.days)
    now = [H.Kept("1A005", SX, ("Retimed",), 19305, 19005, "BRGHTN")]
    assert [r.what for r in H.reversals(entries, ["a.xml"], ["b.xml"], now)] == ["retimed back to 05:16 at BRGHTN"]
    assert Counted.looks <= 20


def test_a_workbook_read_without_the_collector_can_still_be_let_go(monkeypatch):
    from rstools import quietgc
    froze = []
    monkeypatch.setattr(quietgc.gc, "freeze", lambda: froze.append(1))
    with quietgc.held(keep=False):
        assert not gc.isenabled()
    assert gc.isenabled() and not froze
    with quietgc.held():
        with quietgc.held(keep=False):
            pass
    assert gc.isenabled() and not froze                       # (a workbook among them: nothing is kept)
    with quietgc.held():
        pass
    assert froze


def test_loading_and_saving_a_workbook_hold_the_collector_off(tmp_path, monkeypatch):
    from openpyxl import Workbook

    from cwn_compare import loader
    from rstools import xlsave
    seen = []

    def watched(real):
        def spy(*a, **k):
            seen.append(gc.isenabled())
            return real(*a, **k)
        return spy
    monkeypatch.setattr(loader, "_load_native", watched(loader._load_native))
    monkeypatch.setattr(xlsave, "_fixed_parts", watched(xlsave._fixed_parts))
    wb = Workbook()
    wb.active["A1"] = "x"
    xlsave.save_workbook(wb, str(tmp_path / "a.xlsx"))
    assert loader.load_any(str(tmp_path / "a.xlsx")).active["A1"].value == "x"
    assert seen == [False, False] and gc.isenabled()


def test_a_pdf_tables_rows_measured_in_pieces_are_the_same_height(monkeypatch):
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import LongTable, Paragraph, TableStyle

    from rstools import docexport as D
    long = "a much longer note that runs over several lines of its narrow cell "
    sec = D.Section("T", ["Train", "Note", "Miles"],
                    [[f"1A{n:03d}", long * (n % 7) if n % 5 == 0 else "short", str(n)] for n in range(130)],
                    fills={(3, 1): "FFD966", (90, -1): "C6EFCE"}, bold_rows={64, 129})

    def heights():
        t = D._pdf_rows(sec, 300, colors, LongTable, TableStyle, Paragraph, ParagraphStyle).table()
        return list(t._argH)
    in_pieces = []
    for most in (10 ** 9, 40, 7):
        monkeypatch.setattr(D, "MEASURE_ROWS", most)
        in_pieces.append(heights())
    assert in_pieces[0] == in_pieces[1] == in_pieces[2] and len(set(in_pieces[0])) > 3 and len(in_pieces[0]) == 131


def test_a_pdf_laid_out_a_page_of_rows_at_a_time_is_the_same_file(tmp_path, monkeypatch):
    """A long table goes to reportlab a page's rows at a time (5.0.68). The file must be the one reportlab makes of the
    whole table, stroke for stroke: tables that start part-way down a page, end at a page's foot, have tall rows,
    fills in no order and bold rows."""
    import random
    import re

    from rstools import docexport as D
    words = "one two three four five six seven eight nine ten".split()

    def sections():
        r = random.Random(5)
        out = []
        for k, (nrows, ncols) in enumerate([(3, 4), (900, 6), (41, 12), (1, 3), (300, 9), (58, 5), (59, 5), (60, 5),
                                            (61, 5), (0, 3), (400, 14)]):
            rows = [[" ".join(r.choice(words) for _ in range(r.choice([1, 1, 2, 3, 30, 90]))) if c % 3 == 0
                     else str(r.randint(0, 99999)) for c in range(ncols)] for _ in range(nrows)]
            marked = [i for i in range(nrows) if r.random() < 0.15]
            r.shuffle(marked)
            fills = {(i, r.choice([-1, 0, ncols - 1])): r.choice(["FFFF00", "C6EFCE", "FFC7CE"]) for i in marked}
            fills.update({(i, 1): "FFD966" for i in marked[:5]})                 # a cell's fill over its row's
            out.append(D.Section(f"Section {k}", [f"Head {c}" + " and more words" * (c % 2) for c in range(ncols)],
                                 rows, fills, bold_rows={i for i in range(nrows) if r.random() < 0.05},
                                 note="A note" if k % 2 else ""))
        return out

    def written(name):
        D.write_pdf(str(tmp_path / name), "A made-up pack", sections())
        raw = (tmp_path / name).read_bytes()
        return re.sub(rb"/ID\s*\[[^\]]*\]", b"", re.sub(rb"/(CreationDate|ModDate) \(D:[^)]*\)", b"", raw))
    windows = []
    past = D._PdfRows.past

    def noted(self, at, avail):
        windows.append(past(self, at, avail))
        return windows[-1]
    monkeypatch.setattr(D._PdfRows, "past", noted)
    # (the first page says when the file was made, to the minute: one time for both, or the two differ whenever
    #  the minute changes between them - seen once in a full run, 28 Dec 2026)
    monkeypatch.setattr(D.made, "text", lambda: "01/01/2026 at 00:00")
    by_page = written("by page.pdf")
    monkeypatch.setattr(D._PdfRows, "past", lambda self, at, avail: None)       # (the whole table, as it was)
    whole = written("whole.pdf")
    assert by_page == whole and len(whole) > 200_000
    assert sum(1 for w in windows if w) > 100 and None in windows


def _loads(path, n=300):
    import test_loadings as L
    day = dt.date(2026, 11, 2)
    return L.write_book(str(path), [L.row(f"1A{i % 100:02d}", day + dt.timedelta(days=i % 9), "BTN", "Brighton",
                                          f"{6 + i % 12:02d}:{i % 60:02d}", 100 + i, ("377/4", "377/4+377/1")[i % 2])
                                    for i in range(n)])


def test_what_was_read_of_a_loadings_workbook_is_kept_until_it_changes(tmp_path, monkeypatch):
    from rstools import branding, filecache
    from rstools.statspack import loadings as LD
    monkeypatch.setattr(LD, "KEPT_LEAST", 0)
    path = _loads(tmp_path / "loads.xlsx")
    reads = []
    real = LD.read_file
    monkeypatch.setattr(LD, "read_file", lambda p, *a, **k: reads.append(p) or real(p, *a, **k))

    def again():
        with filecache._LOCK:                                 # (as a new run of the app)
            filecache._STORE.clear()
        return LD.read([path])
    first = again()
    second = again()
    assert len(reads) == 1 and first == second and first.rows == 300
    folder = os.path.join(branding.settings_dir(), LD.KEPT_FOLDER)
    kept = os.path.join(folder, os.listdir(folder)[0])
    with open(kept, "r+b") as fh:                             # damaged: read again, and kept again
        fh.seek(20)
        fh.write(b"\0" * 40)
    assert again() == first and len(reads) == 2
    _loads(path, 200)                                         # changed: read again
    os.utime(path, (1, 1))
    assert again().rows == 200 and len(reads) == 3
    for n in range(LD.KEPT_MOST + 3):
        path = _loads(tmp_path / f"more{n}.xlsx", 20)
        again()
    assert len(os.listdir(folder)) == LD.KEPT_MOST


def test_kept_loadings_changed_on_the_disk_are_read_again(tmp_path, monkeypatch):
    """NEW-2: one changed bit of the kept file often still read as good loads, with other figures."""
    from rstools import branding
    from rstools.statspack import loadings as LD
    monkeypatch.setattr(LD, "KEPT_LEAST", 0)
    path = _loads(tmp_path / "loads.xlsx")
    book = LD.read_or_kept(path)
    folder = os.path.join(branding.settings_dir(), LD.KEPT_FOLDER)
    kept = os.path.join(folder, os.listdir(folder)[0])
    with open(kept, "rb") as fh:
        good = fh.read()
    assert LD._load_kept(kept, path) == book
    for at in range(0, len(good) * 8, 13):
        bad = bytearray(good)
        bad[at // 8] ^= 1 << at % 8
        with open(kept, "wb") as fh:
            fh.write(bad)
        assert LD._load_kept(kept, path) in (None, book), at


def test_kept_loadings_are_never_backed_up():
    from rstools import backup
    assert backup._part_of("loadings/0123456789abcdef.json.zst") == ""


def test_the_packs_text_number_range_is_the_one_a_scan_finds():
    from rstools import xlsave
    from rstools.statspack import xlsxw
    wb = xlsxw.Workbook()
    sw = wb.new_sheet()
    sw.row([(1, "Title", 0)])
    sw.row([(1, "a", 0), (28, 5, 0), (30, None, 0)])
    sw.row([(2, "", 0), (3, None, 0)])
    xml = sw.xml([], [])
    said = re.search(r'<ignoredError sqref="([^"]+)"', xml).group(1)
    assert said == "A1:AB2" == xlsave._used_range(xml)
    assert 'sqref="A1"' in wb.new_sheet().xml([], [])


def test_a_workbook_made_a_row_at_a_time_shares_its_texts(tmp_path):
    from openpyxl import Workbook, load_workbook

    from rstools.xlsave import save_written
    wb = Workbook(write_only=True)
    ws = wb.create_sheet("BTN")
    for _ in range(50):
        ws.append(["1A01", "Brighton", None])
    out = str(tmp_path / "w.xlsx")
    save_written(wb, out)
    with zipfile.ZipFile(out) as z:
        sheet = z.read("xl/worksheets/sheet1.xml")
        assert b"inlineStr" not in sheet and z.read("xl/sharedStrings.xml").count(b"<si>") == 2
    assert [c.value for c in load_workbook(out)["BTN"][50]][:2] == ["1A01", "Brighton"]


@pytest.mark.skipif(os.name != "nt", reason="Windows' network paths")
def test_a_network_drive_that_does_not_answer_never_holds_the_window(monkeypatch):
    from rstools import fsutil
    go = threading.Event()
    asked = []

    def isfile(path):
        asked.append(path)
        go.wait(20)
        return True
    monkeypatch.setattr(fsutil.os.path, "isfile", isfile)
    monkeypatch.setattr(fsutil, "_ASKED", {})
    path = r"\\gone\plans\May.xml"
    assert not fsutil.there(path, wait=0.05) and fsutil.waiting_for(path)
    assert not fsutil.there(path, wait=0.05) and len(asked) == 1          # (asked once while it waits)
    go.set()
    for t in threading.enumerate():
        if t.name == "tpt-there":
            t.join(10)
    assert not fsutil.waiting_for(path) and fsutil.there(path)


def test_the_crowding_check_uses_the_kept_loadings_too(tmp_path, monkeypatch):
    """(It read the workbook itself, so a real one took over a minute each time: found by timing real files.)"""
    from rstools import crowding
    from rstools.statspack import loadings as LD
    path = _loads(tmp_path / "loads.xlsx")
    asked = []

    def kept(p):
        asked.append(p)
        raise LD.LoadingsError("the kept one was asked for")
    monkeypatch.setattr(LD, "read_or_kept", kept)
    with pytest.raises(crowding.CrowdingError, match="the kept one was asked for"):
        crowding.run_check(crowding.Query(("plan.xml",), (str(path),), source="none"))
    assert asked == [str(path)]


def test_the_change_summarys_diagrams_are_in_order_on_every_run():
    """The lines came in a set's order, which changes with Python's hash seed: the same files gave another document."""
    from types import SimpleNamespace

    from rstools import changesummary as CS
    keys = [f"BI{n}" for n in (173, 5, 21, 104, 9, 60, 33, 2)]
    old = CS._Work({}, {(k, "1A01"): ("2B02", 600) for k in keys}, {}, (0, None))
    new = CS._Work({"1A01": set(keys)}, {(k, "1A01"): ("2C03", 600) for k in keys}, {}, (0, None))
    lines, changed, _tight = CS.knock_on([SimpleNamespace(headcode="1A01", days=(0,))], {0: old}, {0: new})
    assert changed and [x.split(":")[0] for x in lines[1:7]] == ["BI2", "BI5", "BI9", "BI21", "BI33", "BI60"]


@pytest.mark.parametrize("each", [False, True])
def test_a_split_cwn_keeps_the_covers_links_and_drops_the_trains(tmp_path, each):
    """The headcodes' links (650,000 of them in a real one) go; the Cover's, which planners get about by, stay."""
    import openpyxl
    from test_nextday import split_plan, write_cwn

    from cwn_compare.datesplit import split_cwn
    xml, path = tmp_path / "split.xml", str(tmp_path / "cwn.xlsx")
    xml.write_text(split_plan())
    write_cwn(path)
    wb = openpyxl.load_workbook(path)
    ws = wb["HOVEY36"]
    ws["A1"].hyperlink, ws["A3"].hyperlink = "#'Cover'!A1", "#'HOVEY36'!A4"
    wb.save(path)
    got = split_cwn(path, [str(xml)], str(tmp_path), **({"separate": True} if each else {}))
    for out in got.get("paths") or [got["path"]]:
        with zipfile.ZipFile(out) as z:
            links = [m for n in z.namelist() if n.startswith("xl/worksheets/sheet")
                     for m in re.findall(rb'<hyperlink [^>]*ref="([A-Z]+[0-9]+)"', z.read(n))]
        assert links and set(links) == {b"A1"}, links
        assert openpyxl.load_workbook(out)["Cover"]["A1"].hyperlink is not None


@pytest.mark.skipif(os.name != "nt", reason="Windows' network paths")
def test_a_network_file_chosen_again_is_looked_for_at_once(monkeypatch):
    """NEW-7: a file put back on the network drive was said to be missing for 30 seconds, chosen again or not."""
    from rstools import fsutil
    here = {"there": False}
    monkeypatch.setattr(fsutil.os.path, "isfile", lambda _p: here["there"])
    monkeypatch.setattr(fsutil, "_ASKED", {})
    path = r"\\server\plans\May.xml"
    assert not fsutil.there(path, wait=5)
    here["there"] = True
    assert not fsutil.there(path, wait=5)                         # (the app's own looks: not every few moments)
    fsutil.look_again(path)
    assert fsutil.there(path, wait=5)


def test_the_collector_looks_less_often_during_a_run_and_as_before_after():
    import gc

    from rstools import quietgc
    before = gc.get_threshold()
    with quietgc.fewer():
        assert gc.get_threshold() == quietgc.FEWER
        with quietgc.fewer():                       # (a second run beside the first)
            pass
        assert gc.get_threshold() == quietgc.FEWER
    assert gc.get_threshold() == before and gc.isenabled()
