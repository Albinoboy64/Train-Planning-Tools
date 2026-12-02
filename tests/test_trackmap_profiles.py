"""Book profiles (rstools.trackmap.pdfmap): each book is read as one drawing family, and a page that used a style rule
its family (or the book itself) does not use is read again without it, so a rule made for one book's drawings
cannot misread another's. Made-up pages only."""
import re

import pytest

from rstools.trackmap import pdfmap
from rstools.trackmap.pdfmap import FAMILY, RULES, STYLE_RULES, THIN


def _page(i, rules=None, thin=False, tracks=True):
    return {"index": i, "tracks": [{"kind": "running"}] if tracks else [], RULES: dict(rules or {}), THIN: thin}


def test_a_book_is_read_as_the_family_most_of_its_pages_are_drawn_in():
    assert pdfmap.book_family([_page(i, {"track_bands": 1}) for i in range(3)] + [_page(3)]) == "track bands"
    assert pdfmap.book_family([_page(0, {"line_bands": 1}), _page(1), _page(2), _page(3)]) == "line bands"
    assert pdfmap.book_family([_page(0, thin=True), _page(1, thin=True), _page(2)]) == "thin lines"
    assert pdfmap.book_family([_page(0, {"strip_black": 4}), _page(1), _page(2, {"track_bands": 1})]) == "strip"
    assert pdfmap.book_family([_page(0, tracks=False)]) == "strip"          # (nothing drawn: no family to find)
    blank = [_page(i, tracks=False, rules={"track_bands": 1}) for i in range(5)]
    assert pdfmap.book_family(blank + [_page(9, thin=True)]) == "thin lines"     # pages with no track don't count


def test_every_family_and_book_names_only_known_rules():
    for rules in list(pdfmap.FAMILY_RULES.values()) + list(pdfmap.BOOK_RULES_LEFT_OUT.values()):
        assert rules <= set(STYLE_RULES)
    with open(pdfmap.__file__, encoding="utf-8") as f:
        counted = set(re.findall(r"""rules\[["'](\w+)["']\]\s*\+=""", f.read()))
    assert counted and counted <= set(STYLE_RULES)                  # every rule the reader counts has its name
    assert "track_bands" in pdfmap.book_rules("strip", r"C:\maps\LNE Track Diagrams.pdf")       # (Moorgate)
    assert "track_bands" not in pdfmap.book_rules("strip", r"C:\maps\Anglia Track Diagrams.pdf")
    assert pdfmap.book_rules("strip") == pdfmap.FAMILY_RULES["strip"]


def test_only_pages_using_a_rule_the_family_does_not_are_read_again_without_it():
    pages = [_page(0, thin=True), _page(1, thin=True), _page(2, thin=True, rules={"red_roads": 2}),
             _page(3, thin=True, rules={"strip_black": 7})]                     # Slade Green's shed outlines
    asked = []

    def again(indexes, allow):
        asked.append((list(indexes), allow))
        return [{"index": i, "tracks": ["read again"], RULES: {}} for i in indexes]
    got, family = pdfmap._book_rules(pages, again, "Kent Track Diagrams.pdf")
    assert family == "thin lines" and asked == [([3], pdfmap.FAMILY_RULES["thin lines"])]
    assert got[3]["tracks"] == ["read again"] and got[2] is pages[2]
    assert pdfmap._family(got, family)[0][FAMILY] == "thin lines"


def _strip_page(path):
    """A strip-diagram page: a thick black running line, and a dash-dot black line (the EM book's slows)."""
    pytest.importorskip("reportlab")
    from reportlab.lib.colors import Color
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(path, pagesize=(842, 595))
    c.setStrokeColor(Color(0, 0, 0))
    c.setLineWidth(2.5)
    c.line(100, 300, 700, 305)
    c.setDash([6, 2, 1, 2])                    # dash-dot: four parts to its dashes
    c.line(100, 250, 700, 255)
    c.showPage()
    c.save()


def test_a_rule_left_out_is_not_used_and_what_was_used_is_kept_with_the_page(tmp_path):
    pytest.importorskip("pypdfium2")
    path = str(tmp_path / "strip.pdf")
    _strip_page(path)
    every = pdfmap.read_page_layout(path, 0)
    assert every[RULES].get("dash_dot") == 1
    assert sum(1 for t in every["tracks"] if t["kind"] == "running") == 2
    without = pdfmap.read_page_layout(path, 0, None, False, pdfmap.FAMILY_RULES["strip"] - {"dash_dot"})
    assert "dash_dot" not in without[RULES]
    assert sum(1 for t in without["tracks"] if t["kind"] == "running") == 1      # the dash-dot line: not a line
    assert all(v > 0 for v in every[RULES].values())                    # (only the rules that changed something)
