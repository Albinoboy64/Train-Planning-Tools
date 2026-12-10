"""rstools.jsonparts: the same result as json.loads, read in parts."""
import json

import pytest

from rstools import jsonparts


@pytest.mark.parametrize("text", [
    "{}", "[]", " [ ] ", '{"a": 1}', '{"a": [1, 2, {"b": [3, {"c": null}]}], "d": "x\\"y", "e": true}',
    '[[1, 2], [], {"k": [1.5e3, -2]}]', "3", '"plain"', '{"nested": {"deeper": {"deepest": [1, [2, [3]]]}}}',
    '{"same": 1, "same": 2}',
])
def test_it_reads_what_json_reads(text):
    assert jsonparts.loads(text) == json.loads(text)


@pytest.mark.parametrize("text", ["", "{", '{"a" 1}', '{"a": 1,}', "[1 2]", "{} x", "{1: 2}", '["a",]'])
def test_text_that_is_not_json_is_refused_as_json_refuses_it(text):
    with pytest.raises(ValueError):
        json.loads(text)
    with pytest.raises(ValueError):
        jsonparts.loads(text)
