"""Share what Live learns (rstools/livefeed/sharing.py): off until ticked, once a day, one file per PC replaced on
the public repository's `learned` release, holding learned signalling only. GitHub is the fake one of
tests/test_exchange.py."""
from __future__ import annotations

import gzip
import json
import sys

import pytest

if sys.platform != "win32":
    pytest.skip("the key is kept by Windows (DPAPI)", allow_module_level=True)

from rstools import exchange  # noqa: E402
from rstools.livefeed import sclass, shared, sharing  # noqa: E402
from tests.test_exchange import github as fake_github  # noqa: E402  (the fake GitHub)

github = fake_github


def _setup(**kw) -> exchange.Setup:
    base = dict(repo="", side="home", token="the-key", share_learning=True, learn_repo="someone/tpt-exchange")
    base.update(kw)
    return exchange.Setup(**base)


def test_it_is_off_until_ticked_and_named_and_runs_once_a_day():
    assert "is off" in sharing.problem(_setup(share_learning=False))
    assert "public repository" in sharing.problem(_setup(learn_repo=""))
    assert "GitHub key" in sharing.problem(_setup(token=""))
    ready = _setup()
    assert sharing.due(ready, "2026-12-16")
    ready.shared_on = "2026-12-16"
    assert not sharing.due(ready, "2026-12-16") and sharing.due(ready, "2026-12-17")


def test_each_day_replaces_this_pcs_file_with_learned_signalling_only(github, tmp_path, monkeypatch):
    got = shared.Shared("2026-12-16")
    got.meanings[("ZZ", 3, 0)] = sclass.Meaning("signal", "0101", 1, 30, 31, 0.97)
    monkeypatch.setattr(shared, "from_folder", lambda folder: got)
    setup = _setup()
    assert sharing.share(setup, str(tmp_path), github.client()) == 1
    assert sharing.share(setup, str(tmp_path), github.client()) == 1          # (the second replaces the first)
    files = github.releases["learned"]["assets"]
    assert [a["name"] for a in files] == ["learned-home.json.gz"]
    data = json.loads(gzip.decompress(github.blobs[files[0]["id"]]))
    assert sorted(data) == ["links", "made", "meanings", "sections", "tables", "version"]
    assert setup.shared_on and not sharing.due(setup)


def test_nothing_is_sent_when_nothing_was_learned(github, tmp_path, monkeypatch):
    monkeypatch.setattr(shared, "from_folder", lambda folder: shared.Shared())
    said = []
    assert sharing.share(_setup(), str(tmp_path), github.client(), say=said.append) == 0
    assert not github.calls and "nothing to share" in said[0]
