"""The user guide of 5.0.34: its shape, and its search (rstools.guidesearch): any order and any form of a word, the
best first, opened at the words found, and something said when nothing is found."""
import re

import pytest

from rstools import guide, guidesearch


def _found(text):
    return [hit.section for hit in guidesearch.search(text)]


def test_the_guides_shape():
    names = [chapter for chapter, _s in guide.GUIDE]
    assert names[0] == "Getting started" and names[-1] == "Glossary and command line" and len(names) == 14
    for chapter, sections in guide.GUIDE:
        assert len({name for name, _p in sections}) == len(sections), chapter
        for section, paras in sections:
            words = sum(len(p.split()) for p in paras)
            assert section == "Glossary" or words <= 640, (section, words)


def test_command_lines_are_only_in_the_appendix():
    for _chapter, sections in guide.GUIDE:
        for section, paras in sections:
            for p in paras:
                if not section.startswith("Appendix") and not p.startswith("This job runs from the command line only"):
                    assert not re.search(r"(?<!\w)--[a-z]|TrainPlanningTools-cli", p), (section, p[:80])


def test_the_appendix_has_every_commands_example():
    from rstools.commands.base import EXAMPLES
    lines = guide.sections("Glossary and command line")[-1][1]
    for command, args in EXAMPLES.items():
        assert " ".join(x for x in ("TrainPlanningTools-cli", command, args) if x) in lines, command


def test_the_glossary_is_in_order_and_each_term_is_shown_in_bold():
    terms = [guide.dash_lead(p)[0] for p in guide.sections("Glossary and command line")[0][1]]
    assert all(terms) and terms == sorted(terms, key=str.casefold)
    assert {"ACWN", "CET", "ECS", "RSID", "TIPLOC", "VPT", "Outberth"} <= set(terms)


def test_other_sections_named_in_the_guide_are_there():
    sections = {s for _c, secs in guide.GUIDE for s, _p in secs}
    text = " ".join(p for _c, secs in guide.GUIDE for _s, ps in secs for p in ps)
    names = re.findall(r"\(see ([A-Z][^()]*?)(?:, under [^()]*)?\)", text)
    assert len(names) >= 3
    for name in names:
        assert name in sections or name.startswith(("Settings >", "Side by side >")), name


@pytest.mark.parametrize("typed,first", [
    ("back up", "Backups"), ("backup", "Backups"), ("BACKUPS", "Backups"),
    ("limits of files", "File limits"), ("file limit", "File limits"),
    ("day variants order", "Put day variants in order"), ("compare berthing charts", "Compare two berthing charts"),
    ("robust", "Check how robust the plan is"),
    ("where do outputs go", "Where outputs are saved and how they are named"),
])
def test_words_in_any_order_and_form_find_their_section_first(typed, first):
    assert _found(typed)[0] == first


def test_the_old_spelling_and_a_word_only_begun_are_found():
    assert _found("turnround") == _found("turnaround") != []
    assert "Glossary" in _found("turnaroun")
    assert set(_found("berth")) >= set(_found("berthing"))


def test_every_word_is_wanted_and_the_paragraph_is_told():
    hit = next(h for h in guidesearch.search("password") if h.section == "File limits")
    paras = dict(guide.sections("Settings"))["File limits"]
    assert "password" in paras[hit.paragraphs[0]].casefold()
    assert _found("password xyzzy") == [] and _found("") == [] and _found("  ") == []


def test_the_words_found_are_marked_once_each():
    text = "Backups: back up your settings once a day."
    assert [text[a:b] for a, b in guidesearch.marks(text, "back up")] == ["Backups", "back", "up"]
    assert guidesearch.marks(text, "") == []


def test_a_mistyped_word_is_answered_with_the_nearest():
    assert _found("turnarond") == [] and "turnaround" in guidesearch.suggestions("turnarond")
    assert guidesearch.suggestions("qqqqqq") == []


# ------------------------------------------------------------------------------------- the window
@pytest.fixture
def win(qtbot):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QWidget

    from tpt_qt import dialogs
    parent = QWidget()
    qtbot.addWidget(parent)
    made = dialogs.guide_window(parent)
    yield made
    made.close()


def test_a_search_lists_the_best_first_and_enter_goes_through_the_matches(win):
    from PySide6.QtCore import Qt
    win.search.setText("back up")
    win.search.returnPressed.emit()                      # (Enter before typing has paused: searched now)
    assert win.list.topLevelItem(0).text(0) == "Backups  (Settings)"
    assert win.list.currentItem() is win.list.topLevelItem(0)
    html = win.page.toHtml()
    assert "background-color" in html and "Backups" in html
    seen = []
    for _press in range(12):
        seen.append((win.list.currentItem().data(0, Qt.ItemDataRole.UserRole)[1], win._at))
        win.search.returnPressed.emit()
    assert len(set(seen)) > 3 and seen[0] == ("Backups", 0) and len({s for s, _n in seen}) > 1


def test_a_chapters_page_has_its_sections_names(win):
    win.show_place("CWNs", None)
    lines = win.page.toPlainText().splitlines()
    assert [s for s, _p in guide.sections("CWNs")] == [x for x in lines if x in dict(guide.sections("CWNs"))]


def test_nothing_found_says_so_with_what_to_try(win):
    win.search.setText("turnarond")
    win._search_now()
    text = win.page.toPlainText()
    assert win.list.topLevelItemCount() == 0
    assert "Nothing found for \u201cturnarond\u201d" in text and "Did you mean turnaround" in text
    win.search.returnPressed.emit()                      # (nothing to go to, and no fault)
    win.search.clear()
    assert len(win.items()) == len(win.entries)
