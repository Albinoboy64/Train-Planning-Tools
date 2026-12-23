"""Phase 5 of the plan after 5.0.29: messages in a planner's words (UXR-10 to 12, UXR-4, UXW-11, CRW-11, TT-5)."""
import socket
import xml.etree.ElementTree as ET
from types import SimpleNamespace
from urllib.error import URLError

import pytest

from rstools import limits, run_texts
from rstools.plainerror import because, sentence

PYTHONS_WORDS = ("errno", "winerror", "unclosed", "line 1, column", "codec",
                 "traceback", "not well-formed", "getaddrinfo")


def _parse_error(text):
    with pytest.raises(ET.ParseError) as caught:
        ET.fromstring(text)
    return caught.value


@pytest.mark.parametrize("exc, says", [
    (FileNotFoundError(2, "No such file or directory", "C:/plans/May 27.xml"), ""),
    (PermissionError(13, "Permission denied", "C:/plans/May 27.xlsx"), "open in another program"),
    (URLError(socket.gaierror(11001, "getaddrinfo failed")), "check the internet connection"),
    (TimeoutError("timed out"), "no answer in time"),
    (IndexError("list index out of range"), "layout is not one this version reads"),
    (UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte"), "text that cannot be read"),
])
def test_a_reason_is_in_plain_words(exc, says):
    got = because(exc)
    assert says in got and not got.endswith(".") and not any(w in got.lower() for w in PYTHONS_WORDS), got
    whole = sentence(exc)
    assert whole.split("\n")[0].endswith(".") and not any(w in whole.lower() for w in PYTHONS_WORDS), whole


def test_an_xml_cut_short_says_so_and_not_the_parsers_words():
    got = because(_parse_error("<a>\n<b>\n<c>"))
    assert not any(w in got.lower() for w in PYTHONS_WORDS) and "line 3" in got
    assert "not an XML" in because(_parse_error("hello"))


def test_a_missing_file_is_named_and_its_path_put_below():
    assert sentence(FileNotFoundError(2, "No such file or directory", "C:\\plans\\May 27.xml")) == \
        ("May 27.xml could not be found. Check it has not been moved or renamed, then choose it again.\n"
         "C:\\plans\\May 27.xml")


def test_a_file_over_its_limit_names_the_setting_to_change():
    said = limits.over("DELAYS_MAX_BYTES")
    assert said.startswith("larger than the ") and "Settings > File limits" in said


def test_a_warning_is_marked_once_and_a_note_is_not_one_to_heed():
    once = run_texts.warned("Something is missing.")
    assert once == "Warning: Something is missing." and run_texts.warned(once) == once
    assert run_texts.warned("Note: For information.") == "Note: For information."
    assert run_texts.to_heed(["Note: For information.", once]) == [once]


def test_a_turns_times_that_differ_by_half_a_minute_are_told_apart():
    from rstools.crew.turnsplits import _apart
    assert _apart(21600, 21660) == ("06:00", "06:01")
    assert _apart(21630, 21600) == ("06:00½", "06:00")


def test_a_train_moved_over_midnight_is_not_a_day_earlier():
    from rstools.timetable.tovr import _moved
    assert _moved(23 * 3600 + 58 * 60, 120) == 240 and _moved(120, 23 * 3600 + 58 * 60) == -240
    assert _moved(6 * 3600, 7 * 3600) == 3600


def test_a_mistake_is_not_called_an_error_kind_in_the_log_window():
    from rstools import errorlog
    fault = SimpleNamespace(what="IndexError: list index out of range", where="rstools\\berthing\\engine.py (build)",
                            fault=True)
    assert errorlog.plain_what(fault) == "Fault in berthing charts"
    network = SimpleNamespace(what="URLError: no answer", where="", fault=False)
    assert errorlog.plain_what(network) == "no answer"


def test_a_note_too_long_for_the_chart_is_said_not_cut():
    from rstools.berthing import notes
    most = int(limits.get("BERTH_NOTE_CHARS"))
    assert notes.too_long(["x" * most]) == ""
    assert f"{most + 1:,} letters" in notes.too_long(["ok", "x" * (most + 1)])


def test_a_lists_headings_are_shown_in_sentence_case():
    from rstools.table_rows import shown_heading
    assert shown_heading("First Class Seated Capacity") == "First class seated capacity"
    assert shown_heading("GTR Brand") == "GTR brand" and shown_heading("TIPLOC") == "TIPLOC"
