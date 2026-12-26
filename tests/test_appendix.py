"""The Sectional Appendix reader (rstools.network.appendix): Table A pages read from their words, the drawn lines
and bars taken out of a scanned page, the index's names, finding a network place, the Details rows, the file kept in
the settings folder and, on Windows, a whole made-up book read through Windows' own text recognition."""
import gzip
import json
import os
import sys

import pytest

from rstools.network import appendix, model

# a Table A page as words: (text, centre x, centre y, width), fractions of the page; laid out as Network Rail's are
HEADER = [("LOR", 0.107, 0.149, 0.02), ("Seq.", 0.150, 0.147, 0.02), ("ELR", 0.646, 0.149, 0.02),
          ("S0999", 0.110, 0.172, 0.03), ("010", 0.155, 0.172, 0.02), ("Test", 0.190, 0.172, 0.03),
          ("Line", 0.215, 0.172, 0.03), ("TSTI", 0.635, 0.172, 0.03), ("01/02/2025", 0.850, 0.172, 0.05),
          ("Location", 0.156, 0.200, 0.04), ("Mileage", 0.270, 0.192, 0.04), ("December", 0.030, 0.920, 0.05),
          ("2009", 0.060, 0.920, 0.03)]
BODY = [("ALPHA", 0.120, 0.350, 0.04), ("11", 0.272, 0.350, 0.01), ("40", 0.289, 0.350, 0.01),
        ("Beta", 0.115, 0.500, 0.03), ("Jn", 0.135, 0.500, 0.01), ("12", 0.272, 0.500, 0.01),
        ("00", 0.289, 0.500, 0.01),
        ("GAMMA", 0.120, 0.650, 0.04), ("13", 0.272, 0.650, 0.01), ("05", 0.289, 0.650, 0.01),
        # line 1 (Up): 75 above Alpha, 50 below Gamma; line 2 (Down): 60 at the top, 80 above Gamma, 40/60 below
        ("75", 0.490, 0.300, 0.01), ("50", 0.490, 0.700, 0.01),
        ("60", 0.517, 0.260, 0.01), ("80", 0.517, 0.600, 0.01), ("40", 0.517, 0.745, 0.01),
        ("60", 0.517, 0.756, 0.01),
        ("25", 0.560, 0.480, 0.01),                                     # a crossover's speed, beside the lines
        ("1", 0.490, 0.836, 0.005), ("2", 0.517, 0.836, 0.005),         # the lines' labels at the foot
        ("TCB", 0.705, 0.242, 0.02), ("Test", 0.760, 0.242, 0.02), ("SB", 0.780, 0.242, 0.01),
        ("(T)", 0.795, 0.242, 0.01), ("RA8", 0.705, 0.257, 0.02), ("DC:", 0.790, 0.257, 0.01),
        ("Brighton", 0.810, 0.257, 0.03), ("GSM-R", 0.874, 0.226, 0.03),
        ("Axle", 0.710, 0.500, 0.02), ("counter", 0.730, 0.500, 0.03), ("area", 0.750, 0.500, 0.02),
        ("Other", 0.720, 0.560, 0.02), ("ROC", 0.740, 0.560, 0.02), ("(X)", 0.755, 0.560, 0.01),
        ("1", 0.704, 0.815, 0.005), ("Up", 0.715, 0.815, 0.01), ("Test", 0.730, 0.815, 0.02),
        ("2", 0.704, 0.833, 0.005), ("Down", 0.718, 0.833, 0.02), ("Test", 0.738, 0.833, 0.02)]
RAILS = [(0.490, 0.25, 0.82), (0.517, 0.25, 0.82)]
# the same page drawn for a scan: text starting at x (or centred on it, for figures on the lines), at height y
DRAWN = [("LOR", 0.098, 0.149), ("Seq.", 0.140, 0.147), ("ELR", 0.638, 0.149), ("SO999", 0.093, 0.172),
         ("010", 0.146, 0.172), ("Test Line", 0.178, 0.172), ("TST1", 0.625, 0.172), ("01/02/2025", 0.828, 0.172),
         ("Location", 0.140, 0.200), ("Mileage", 0.255, 0.192), ("December 2009", 0.017, 0.920),
         ("ALPHA", 0.100, 0.350), ("11", 0.265, 0.350), ("40", 0.282, 0.350), ("Beta Jn", 0.100, 0.500),
         ("12", 0.265, 0.500), ("00", 0.282, 0.500), ("GAMMA", 0.100, 0.650), ("13", 0.265, 0.650),
         ("05", 0.282, 0.650), ("TCB", 0.700, 0.242), ("Test SB (T)", 0.745, 0.242), ("RA8", 0.700, 0.257),
         ("DC: Brighton", 0.775, 0.257), ("GSM-R", 0.862, 0.226), ("Axle counter area", 0.700, 0.500),
         ("Other ROC (X)", 0.700, 0.560), ("1 Up Test", 0.700, 0.815), ("2 Down Test", 0.700, 0.833)]
CENTRED = [w[:3] for w in BODY if 0.317 < w[1] < 0.697]


def _page():
    page = appendix.read_page(HEADER + BODY, RAILS)
    assert page is not None
    return page, {r["name"]: r for r in page["rows"]}


def test_a_table_a_page_read_from_its_words():
    """The line of route as read put right (S0999 is SO999, TSTI is TST1); each location's mileage in miles; a Down
    line's speed is the last figure above a place and an Up line's the first below (mileage rises down the page);
    a figure stacked over another is both speeds; a figure off the lines is a junction speed; the signalling in force
    at each place, and the remarks beside it."""
    page, rows = _page()
    assert (page["lor"], page["seq"], page["route"], page["elr"]) == ("SO999", "010", "Test Line", "TST1")
    assert page["updated"] == "01/02/2025" and page["gsmr"]
    assert rows["ALPHA"]["miles"] == pytest.approx(11.5) and rows["ALPHA"]["station"]
    assert rows["Beta Jn"]["miles"] == 12.0 and not rows["Beta Jn"]["station"]
    assert rows["ALPHA"]["speeds"] == [["Up Test", "50"], ["Down Test", "60"]]
    assert rows["GAMMA"]["speeds"] == [["Up Test", "50"], ["Down Test", "80"]]
    assert rows["Beta Jn"]["junction"] == ["25"] and rows["ALPHA"]["junction"] == []
    assert rows["ALPHA"]["signalling"] == "TCB" and rows["ALPHA"]["ra"] == "RA8"
    assert rows["ALPHA"]["box"] == "Test SB (T)" and rows["ALPHA"]["power"] == "DC: Brighton"
    assert rows["GAMMA"]["box"] == "Other ROC (X)"                       # a new control area part way down
    assert rows["Beta Jn"]["remarks"] == ["Axle counter area"]
    marks = appendix._speed_marks([w for w in BODY if 0.317 < w[1] < 0.697])
    assert ("40/60", 0.517, pytest.approx(0.7505)) in marks


def test_a_line_counts_only_where_it_is_drawn_and_other_pages_are_left_out():
    """A line that starts lower down the page has no speed at a place above it; a page without Table A's header
    is not read; a lone figure is not taken for a mileage."""
    short = [(0.490, 0.55, 0.82), (0.517, 0.25, 0.82)]
    rows = {r["name"]: r for r in appendix.read_page(HEADER + BODY, short)["rows"]}
    assert rows["ALPHA"]["speeds"] == [["Down Test", "60"]]
    assert rows["GAMMA"]["speeds"] == [["Up Test", "50"], ["Down Test", "80"]]
    assert appendix.read_page(BODY, RAILS) is None
    lone = [w for w in BODY if w[0] != "11"]
    rows = {r["name"]: r for r in appendix.read_page(HEADER + lone, RAILS)["rows"]}
    assert rows["ALPHA"]["miles"] is None
    assert appendix._lor("S0510") == "SO510" and appendix._lor("EA1O12") == "EA1012" and appendix._lor("60") == ""
    assert appendix._label("4") and appendix._label("UM") and not appendix._label("60")
    assert appendix._line_label("USI") == "US1"


def test_bars_and_lines_taken_out_of_a_scan():
    """Long horizontal runs (the bar of 40 over 60, the table's rules) and long vertical ones (the lines, the sides
    of boxed speeds) are made white; a figure's own strokes are kept; the lines are found with where they run."""
    w, h = 400, 400
    pixels = bytearray(b"\xff" * (w * h))
    for x in range(50, 350):                       # a bar 300 pixels long
        pixels[100 * w + x] = 0
    for y in range(50, 350):                       # a line 300 pixels tall, 2 pixels wide
        pixels[y * w + 200] = pixels[y * w + 201] = 0
    for y in range(300, 304):                      # a stroke of a figure: 4 pixels
        pixels[y * w + 100] = 0
    clean, rails = appendix._cleaned(bytes(pixels), w, h)
    assert clean[100 * w + 60] == 255 and clean[200 * w + 200] == 255
    assert clean[301 * w + 100] == 0
    assert len(rails) == 1 and rails[0][0] == pytest.approx(200.5 / w) and rails[0][1] == pytest.approx(50 / h)


def test_the_index_gives_each_place_its_exact_name():
    index = {}
    appendix._index_lines("Index of Locations\nARUNDEL SO520-008-KSW2\nArundel Jn SO520-008-KSW2, SO630-008-KSW2\n"
                          "Location Table A - Module\nWaddon Substation SO510-010-KSW2", index)
    assert index["Arundel Jn"] == [("SO520", "008"), ("SO630", "008")] and "Location Table A - Module" not in index
    tables = [{"lor": "SO520", "seq": "008", "rows": [{"name": "ARUNDE1"}, {"name": "Arunde1 Jn"},
                                                      {"name": "Elsewhere"}]}]
    appendix._exact_names(tables, index)
    assert [r["name"] for r in tables[0]["rows"]] == ["ARUNDEL", "Arundel Jn", "Elsewhere"]


def _book(file="SA.pdf"):
    page, _rows = _page()
    other = {"lor": "SO660", "seq": "001", "route": "Branch", "elr": "BRA", "page": 7,
             "rows": [{"name": "(ALPHA)", "miles": 15.1, "station": True, "speeds": []},
                      {"name": "BRAMLEY (HAMPSHIRE)", "miles": 3.0, "station": True, "speeds": []}]}
    page["page"] = 4
    return {"file": file, "size": 1, "mtime": 0, "pages": 10, "index": {}, "tables": [page, other]}


def test_finding_a_network_place():
    """By name, the location on a route near the place first and a name in brackets (shown on another line's page)
    last; a looser name only on a route here; failing a name, a place of the same name near its mileage."""
    ap = appendix.Appendix([_book()])
    b, table, row = ap.find(["Alpha"], [("TST1", 11.5)])
    assert row["name"] == "ALPHA" and table["lor"] == "SO999" and ap.file_of((b, table, row)) == "SA.pdf"
    assert ap.find(["Alpha"])[2]["name"] == "ALPHA"
    assert ap.find(["Bramley (Hants)"], [("BRA", 3.0)])[2]["name"] == "BRAMLEY (HAMPSHIRE)"
    assert ap.find(["Bramley (West Yorks)"], [("XYZ", 3.0)]) is None
    assert ap.find(["Gamma Station"])[2]["name"] == "GAMMA"
    assert ap.find(["Beta Junction"])[2]["name"] == "Beta Jn"
    assert ap.find(["Gamma North Sidings"], [("TST1", 13.1)])[2]["name"] == "GAMMA"
    assert ap.find(["Delta"], [("TST1", 13.1)]) is None
    assert not appendix.Appendix([])


def test_details_rows_with_gtr_s_own_speed_limit():
    ap = appendix.Appendix([_book("C:/x/Kent Sectional Appendix.pdf")])
    found = ap.find(["Gamma"])
    rows = appendix.details(found, ap.file_of(found), 90, lambda m: f"{m:.2f}mi")
    text = dict(rows)
    assert text["Table A"] == "GAMMA: SO999 Test Line, TST1 13.06mi"
    assert ("Line speed", "Down Test: 80 mph") in rows and ("Signal box", "Other ROC (X)") in rows
    assert text["Electrification"] == "DC third rail (electrical control: Brighton)"
    assert text["Read from"].startswith("Kent Sectional Appendix, page 5 (Table A updated 01/02/2025)")
    assert appendix.capped("110", 100) == "110 mph (GTR trains 100 mph)"
    assert appendix.capped("60/75", 100) == "60/75 mph" and appendix.capped("95", 90) == "95 mph (GTR trains 90 mph)"
    assert appendix.looks_like_appendix("C:/a/Anglia Sectional Appendix December 2026.pdf")
    assert appendix.looks_like_appendix("Sectional_Appendix-KSW.pdf") and not appendix.looks_like_appendix("TPR.pdf")


def test_the_file_kept_in_the_settings_folder(tmp_path):
    where = str(tmp_path / appendix.FILE)
    assert appendix.load(where) == []
    appendix.save([_book()], where)
    assert appendix.load(where)[0]["tables"][0]["lor"] == "SO999"
    books = appendix.merged(appendix.load(where), _book("other.pdf"))
    assert len(books) == 2
    again = appendix.merged(books, _book("SA.pdf"))                    # a book read again replaces its old copy
    assert len(again) == 2 and again[-1]["file"] == "SA.pdf"
    with gzip.open(where, "wt", encoding="utf-8") as fh:
        json.dump({"version": appendix.VERSION + 1, "books": [_book()]}, fh)
    assert appendix.load(where) == []                                  # another version's file is not used
    (tmp_path / appendix.FILE).write_bytes(b"not gzip")
    assert appendix.load(where) == []
    # adding a book never saves over books read before that cannot be opened (damaged, or too large)
    with pytest.raises(appendix.AppendixError, match="could not be opened"):
        appendix.add_books([str(tmp_path / "missing.pdf")], where=where)
    assert (tmp_path / appendix.FILE).read_bytes() == b"not gzip"
    appendix.save([_book()], where)
    from rstools import limits
    limits.use({"APPENDIX_MAX_BYTES": 100})
    try:
        assert appendix.load(where) == []
        with pytest.raises(appendix.AppendixError):
            appendix.load(where, strict=True)
    finally:
        limits.reload()
    assert len(appendix.load(where, strict=True)) == 1
    appendix.forget(where)
    assert appendix.load(where, strict=True) == []                     # (none read yet: nothing to keep)
    appendix.forget(where)
    appendix.forget(where)                                             # already gone: no error
    assert not (tmp_path / appendix.FILE).exists()


def test_a_network_place_gets_its_table_a_rows():
    from tests.test_network import STATIONS, _routes
    from rstools.network import mileage
    net = model.build(_routes(), STATIONS)
    book = _book()
    book["tables"][0]["rows"][0]["name"] = "BETA"
    ap = appendix.Appendix([book])
    rows = model.place_details(net, "BBB", mileage.Mileages([]), appendix=ap)
    heads = [h for h, _t in rows]
    assert "Table A" in heads and "Signal box" in heads and heads.index("Table A") > heads.index("Kind")
    assert model.appendix_entry(net, "BBB", ap, mileage.Mileages([]))[2]["name"] == "BETA"
    assert model.appendix_entry(net, "BBB", None) is None
    assert "Table A" not in dict(model.place_details(net, "BBB", mileage.Mileages([])))
    place = net.places["BBB"]
    assert model.speed_cap(net, place) == (90 if model.grid_of(net, place)[1] < model.THAMES else 100)


def test_a_page_too_large_to_read_is_skipped_before_it_is_drawn(tmp_path, monkeypatch):
    import pypdfium2 as pdfium

    from rstools import winocr
    doc = pdfium.PdfDocument.new()
    doc.new_page(14400.0, 14400.0)                                      # (200 inches square)
    pdf = tmp_path / "big.pdf"
    doc.save(str(pdf))
    doc.close()

    class Ocr:
        max_size = 10000

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False
    monkeypatch.setattr(winocr, "Recognizer", Ocr)
    monkeypatch.setattr(pdfium.PdfPage, "render", lambda *a, **k: pytest.fail("the page was drawn"))
    assert appendix.read_pages(str(pdf), [0]) == []


def test_one_page_windows_cannot_read_leaves_the_others_and_a_damaged_book_the_next(tmp_path, monkeypatch):
    """A page Windows' text recognition failed on lost the whole book, and PDFium's own error (a RuntimeError) for
    a damaged PDF ended the run, so the books after it were never read (audit 4)."""
    import pypdfium2 as pdfium

    from rstools import winocr
    doc = pdfium.PdfDocument.new()
    for _ in range(2):
        doc.new_page(200.0, 100.0)
    pdf = tmp_path / "two.pdf"
    doc.save(str(pdf))
    doc.close()
    read = []

    class Ocr:
        max_size = 10000

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self, data, w, h):
            read.append(len(read))
            if len(read) == 1:
                raise TimeoutError("Windows' text recognition took too long on one page.")
            return []
    monkeypatch.setattr(winocr, "Recognizer", Ocr)
    assert appendix.read_pages(str(pdf), [0, 1]) == [] and read == [0, 1]       # the second page still read

    def damaged(path, *a, **k):
        if "bad" in path:
            raise RuntimeError("Failed to load document (PDFium: Data format error).")
        return {"tables": {"X": []}}
    monkeypatch.setattr(appendix, "read_book", damaged)
    monkeypatch.setattr(appendix, "merged", lambda books, book: books)
    monkeypatch.setattr(appendix, "save", lambda books, where: None)
    monkeypatch.setattr(appendix, "load", lambda where, strict=False: {})
    done, errors = appendix.add_books([str(tmp_path / "bad.pdf"), str(tmp_path / "good.pdf")])
    assert done == ["good.pdf"] and errors[0].startswith("bad.pdf: ")


def _lengths_page(path, continued=True):
    """A made-up book of one page: a table of platform lengths laid out as the reader expects. Every station,
    platform, signal and length is invented (no platform is 900 metres long)."""
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=(595, 842))
    c.setFont("Helvetica", 9)
    c.drawString(66, 780, "Made up Sectional Appendix Module TST1")
    for x, text in ((50, "Place"), (180, "Side"), (360, "Cars"), (440, "Length (metres)")):
        c.drawString(x, 760, text)
    rows = [("Alpha Halt", "Platform 41", "977", "911.5"), ("", "Platform 42", "7/6 (Q)", "922m"),
            ("Beta", "Platform Z", "966", "933"), ("Gamma", "Platform 51", "988", ""),
            ("Gamma Continued", "Platform 57 to Signal ZZ1", "988", "944.0"),
            ("", "Platform 57 to Signal ZZ2", "988", "955.0")]
    for n, row in enumerate(rows):
        for x, text in zip((50, 180, 370, 460), row):
            if text:
                c.drawString(x, 740 - 13 * n, text)
    c.showPage()
    c.drawString(66, 780, "Another page: Platform 45 is 999 metres")
    c.save()


def test_a_books_platform_lengths_are_read_from_its_text_tables(tmp_path):
    """Each platform's metres by its row, a station going on under '... Continued', the longest of a platform's
    lengths to several signals, and nothing for a row with no figure or from another page."""
    from rstools.network import platformlengths as PL
    _lengths_page(tmp_path / "SA.pdf")
    assert PL.read_lengths(str(tmp_path / "SA.pdf")) == {
        "Alpha Halt": {"41": 911.5, "42": 922.0}, "Beta": {"Z": 933.0}, "Gamma": {"57": 955.0}}
    assert PL.table_rows([("Platform 41", 180, 700), ("999", 460, 700)]) == []


def test_a_book_added_before_its_lengths_were_read_has_them_read_once(tmp_path, monkeypatch):
    from rstools import isolate
    from rstools.network import platformlengths as PL
    pdf, kept = tmp_path / "SA.pdf", str(tmp_path / "kept.json.gz")
    _lengths_page(pdf)
    calls = []
    monkeypatch.setattr(isolate, "run", lambda fn, path, name="": calls.append(name) or fn(path))
    stat = os.stat(pdf)
    book = {"file": str(pdf), "size": stat.st_size, "mtime": int(stat.st_mtime), "pages": 2,
            "index": {"Gamma": [["SO1", "001"]]}, "tables": []}
    appendix.save([book, {**book, "file": str(tmp_path / "Gone.pdf")},
                   {**book, "file": str(tmp_path / "Elsewhere.pdf"), "index": {"Delta": []}}], kept)
    for _again in range(2):
        held = PL.held_for("Gamma", kept)
        assert (held.metres, held.books, held.unread) == ({"57": 955.0}, ["SA.pdf"], ["Gone.pdf"])
    assert calls == ["SA.pdf"]                                    # (kept with the book)
    appendix.save([{**book, "size": 1}], kept)                    # (another PDF under that name now)
    assert PL.held_for("Gamma", kept).unread == ["SA.pdf"]
    assert PL.held_for("Gamma", str(tmp_path / "none.gz")) == PL.Held()


def _scanned_book(path):
    """A made-up Sectional Appendix: an index page of text, then a Table A page drawn as text, turned into a picture
    and put in as a scan (as Network Rail's are)."""
    pytest.importorskip("reportlab")
    pil = pytest.importorskip("PIL.Image")
    import pypdfium2 as pdfium
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    W, H = 842.0, 595.0
    drawn = path.with_name("drawn.pdf")
    c = canvas.Canvas(str(drawn), pagesize=(W, H))

    for s, x, y in DRAWN:
        c.setFont("Helvetica-Bold" if s.isupper() and len(s) > 3 else "Helvetica", 9)
        c.drawString(x * W, H - y * H - 3, s)
    c.setFont("Helvetica", 9)
    for s, x, y in CENTRED:
        c.drawCentredString(x * W, H - y * H - 3, s)
    c.setLineWidth(0.8)
    c.line(0.512 * W, H - 0.7505 * H, 0.522 * W, H - 0.7505 * H)                 # the bar of 40 over 60
    for x, top, bottom in RAILS:
        for a, b in ((top, 0.28), (0.32, 0.59), (0.61, 0.69), (0.71, 0.735), (0.765, bottom)):
            c.line(x * W, H - a * H, x * W, H - b * H)
    c.save()
    doc = pdfium.PdfDocument(str(drawn))
    picture = doc[0].render(scale=3.6, grayscale=True).to_pil()
    doc.close()
    book = canvas.Canvas(str(path), pagesize=(W, H))
    book.setFont("Helvetica", 10)
    book.drawString(60, 500, "Index of Locations")
    book.drawString(60, 480, "ALPHA SO999-010-KSW2")
    book.drawString(60, 465, "Beta Jn SO999-010-KSW2")
    book.showPage()
    book.drawImage(ImageReader(picture.convert("L") if isinstance(picture, pil.Image) else picture), 0, 0, W, H)
    book.showPage()
    book.save()
    return path


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' own text recognition")
def test_a_scanned_book_read_through_windows_text_recognition(tmp_path):
    from rstools import winocr
    try:
        winocr.Recognizer().close()
    except winocr.OcrUnavailable as exc:
        pytest.skip(str(exc))
    pdf = _scanned_book(tmp_path / "Test Sectional Appendix.pdf")
    count, pictures, index = appendix.survey(str(pdf))
    assert count == 2 and pictures == [1] and index["ALPHA"] == [("SO999", "010")]
    seen = []
    book = appendix.read_book(str(pdf), progress=lambda d, t: seen.append((d, t)), workers=1)
    assert seen[-1] == (1, 1)
    (table,) = book["tables"]
    assert table["lor"] == "SO999" and table["page"] == 1
    rows = {r["name"]: r for r in table["rows"]}
    assert set(rows) >= {"ALPHA", "Beta Jn", "GAMMA"}
    assert rows["ALPHA"]["miles"] == pytest.approx(11.5)
    assert rows["GAMMA"]["speeds"] == [["Up Test", "50"], ["Down Test", "80"]]
    assert rows["ALPHA"]["box"] == "Test SB (T)" and rows["GAMMA"]["box"] == "Other ROC (X)"
    where = str(tmp_path / appendix.FILE)
    done, errors = appendix.add_books([str(pdf), str(tmp_path / "missing.pdf")], where=where)
    assert done == [pdf.name] and len(errors) == 1 and "missing.pdf" in errors[0]
    assert appendix.load(where)[0]["file"].endswith(pdf.name)
    pixels, w, h = appendix.render_page(str(pdf), 1, width=600)
    assert w == 600 and len(pixels) == w * h
    with pytest.raises(appendix.AppendixError):
        appendix.render_page(str(pdf), 5)
