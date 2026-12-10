"""This PC's cores, threads and memory, and the one rule for how many helpers a job gets (rstools/cores.py)."""
from __future__ import annotations

import pytest

from rstools import cores


def test_this_pc_is_read():
    assert cores.threads() >= cores.cores() >= 1
    total, free = cores.memory_mb()
    assert total is None or total >= (free or 0) > 0


@pytest.fixture
def pc(monkeypatch):
    def make(threads: int, free_mb):
        monkeypatch.setattr(cores, "threads", lambda: threads)
        monkeypatch.setattr(cores, "memory_mb", lambda: (64_000, free_mb))
    return make


def test_helpers_get_every_thread_but_one_within_the_jobs_and_memory(pc):
    pc(16, 32_000)
    assert cores.helpers() == 15                          # (one left for the window)
    assert cores.helpers(3) == 3 and cores.helpers(0) == 1
    assert cores.helpers(most=6) == 6
    assert cores.helpers(mb_each=4_000) == 5              # (70% of 32 GB free, 4 GB each)
    assert cores.helpers(mb_each=1) == 15                 # (a helper takes LEAST_MB at the least: still 15)
    pc(1, None)
    assert cores.helpers() == 1 and cores.helpers(10, mb_each=9_000) == 1     # (memory not known: not limited)


def test_the_processor_is_named_in_words(monkeypatch):
    monkeypatch.setattr(cores, "threads", lambda: 16)
    monkeypatch.setattr(cores, "cores", lambda: 8)
    assert cores.describe() == "8 cores, 16 threads"
    monkeypatch.setattr(cores, "threads", lambda: 4)
    monkeypatch.setattr(cores, "cores", lambda: 4)
    assert cores.describe() == "4 cores"
