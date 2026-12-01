"""packaging/trackmap_check.py, the check of a track map change against the real books (run by hand: the books
never come into the repository). Here only its comparison and its rule that results stay outside the repository,
on made-up results."""
import importlib.util
import os

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _check():
    spec = importlib.util.spec_from_file_location("trackmap_check", os.path.join(ROOT, "packaging",
                                                                                  "trackmap_check.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _result():
    return {
        "pages": {"Book A": {"1": {"title": "Page 1", "tracks": {"running": [4, 900]}, "labels": ["Alpha", "P 1"]},
                             "2": {"title": "Page 2", "tracks": {"siding": [2, 100]}, "labels": ["Beta"]}}},
        "places": {"plan.xml": {"day": 0, "rows": {"Alpha": [2, 2, "Book A", "Page 1", []]}}},
        "legs": {"totals": {"train way": 10, "none": 2},
                 "each": {"Book A | 1 Page 1 | Alpha -> Beta": ["train way", 10],
                          "Book A | 2 Page 2 | Beta -> Gamma": ["none", 2]}},
    }


def test_the_same_result_is_no_change():
    assert _check().compare(_result(), _result()) == []


def test_a_page_a_place_and_a_leg_that_changed_are_each_reported():
    m = _check()
    new = _result()
    new["pages"]["Book A"]["2"] = {"title": "Page 2", "tracks": {"siding": [3, 140]}, "labels": ["Beta", "No.1"]}
    new["places"]["plan.xml"]["rows"]["Alpha"] = [1, 2, "Book A", "Page 1", ["P 2"]]
    new["legs"]["totals"] = {"train way": 12}
    new["legs"]["each"]["Book A | 2 Page 2 | Beta -> Gamma"] = ["train way", 2]
    report = "\n".join(m.compare(_result(), new))
    assert "Book A: 1 of 2 pages changed" in report
    assert "page 2 'Page 2': tracks {siding 2/100} -> {siding 3/140}" in report and "+['No.1']" in report
    assert "plan.xml: 1 places changed (roads found 2 -> 1)" in report and "missing ['P 2']" in report
    assert "VPT legs: none 2, train way 10 -> train way 12" in report
    assert "Beta -> Gamma: none x2 -> train way x2" in report


def test_a_book_added_or_gone_is_reported():
    m = _check()
    new = _result()
    new["pages"]["Book B"] = new["pages"].pop("Book A")
    report = m.compare(_result(), new)
    assert "Book gone: Book A" in report and "Book added: Book B" in report


def test_results_are_never_kept_inside_the_repository(tmp_path):
    m = _check()
    with pytest.raises(m.CheckError, match="inside the repository"):
        m.outside_repo(os.path.join(ROOT, "checks"))
    assert m.outside_repo(str(tmp_path)) == str(tmp_path)


def test_inputs_found_in_a_folder_leave_copies_out(tmp_path):
    m = _check()
    for name in ("Kent Track Diagrams.pdf", "TPR KT.pdf", "plan.xml", "plan - Copy.xml", "lines.vpt", "notes.txt"):
        (tmp_path / name).write_text("x")
    got = m.find_inputs(str(tmp_path))
    assert [os.path.basename(p) for p in got["books"]] == ["Kent Track Diagrams.pdf"]
    assert [os.path.basename(p) for p in got["xmls"]] == ["plan.xml"]
    assert [os.path.basename(p) for p in got["vpts"]] == ["lines.vpt"]
