"""The delay reason names (rstools.livefeed.reasons): the built-in list and its maker, on a synthetic page."""
import gzip
import json

import pytest

from rstools.livefeed import reasons

PAGE = """<html><body><table class="wikitable">
<tr><th>Lateness Code</th><th>Reason Text</th></tr>
<tr><td>100</td><td>This train has been delayed by a broken down train</td></tr>
<tr><td> 832 </td><td>This train has been delayed by a fault with the <b>signalling</b> system.</td></tr>
<tr><td>900</td><td>This train has been delayed by &quot;=SUM(A1)&quot; &amp; more</td></tr>
<tr><td>9999</td><td>This train has been delayed by too long a code</td></tr>
<tr><td>901</td><td>Something else entirely</td></tr>
</table></body></html>"""


def test_the_built_in_list_names_darwin_codes():
    assert reasons.name("832") == "A fault with the signalling system"
    assert reasons.name(" 895 ") == "A late running train being in front of this one"
    assert reasons.name("999") == "" and reasons.name("") == ""
    assert len(reasons.names()) >= 500


def test_a_saved_wiki_page_makes_the_list(tmp_path):
    page = tmp_path / "page.html"
    page.write_text(PAGE, encoding="utf-8")
    got = reasons.from_page(str(page))
    assert got == {"100": "A broken down train", "832": "A fault with the signalling system",
                   "900": '"=SUM(A1)" & more'}
    out = reasons.save(got, str(tmp_path / "list.json.gz"))
    with gzip.open(out, "rb") as fh:
        assert json.loads(fh.read()) == got
    assert reasons.names(out) == got
    again = reasons.save(got, str(tmp_path / "again.json.gz"))
    assert (tmp_path / "list.json.gz").read_bytes() == (tmp_path / "again.json.gz").read_bytes() and again


def test_a_page_with_no_reasons_is_refused(tmp_path):
    page = tmp_path / "other.html"
    page.write_text("<table><tr><td>1</td><td>x</td></tr></table>", encoding="utf-8")
    with pytest.raises(OSError, match="no late running reason codes"):
        reasons.from_page(str(page))
    assert reasons.names(str(tmp_path / "missing.json.gz")) == {}
