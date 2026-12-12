"""Learning the signalling without the window (`TrainPlanningTools live-learn`): listening to the train describer
for hours with the planner's saved account, learning as messages arrive and recording them (`listen`), and working
every bit out again from the recordings (`work_out`), with a report of each answer and, where the planner has added
Network Rail's signalling tables, how many agree with them."""
from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from rstools.livefeed.solve import SignallingError

SAVE_EVERY = 60.0                   # seconds between saving what was learned and recorded
REPORT_COLUMNS = ("Area", "Address", "Bit", "Meaning", "Signal or berth", "Value when on", "How sure", "Changes",
                  "Changes that fit", "Network Rail's table")


def listen(hours: float, record: bool = True, said: Callable[[str], None] = print,
           stop: Optional[threading.Event] = None, client_factory=None) -> int:
    """Listen to the train describer for `hours` (or until `stop` is set), learning what each bit means and keeping
    the messages; the number of bits whose meaning is known at the end. SignallingError when there is no account."""
    from rstools.livefeed import account, model, sclass, stomp
    email, password = account.load()
    if not email or not password:
        raise SignallingError("Live trains needs your own Network Rail open data account: add it in the window's "
                              "Settings > Live data first.")
    live = model.LiveState()
    live.signalling = sclass.Signalling()
    from rstools.livefeed import shared
    live.signalling.adopt(sclass.load(), sclass.load_tables(), shared.load())
    live.recording = [] if record else None
    stop = stop or threading.Event()
    factory = client_factory or stomp.Client
    client = factory(email, password, stomp.topics_for(True, False), live.take,
                     lambda text: said(f"Feed: {text}"))
    client.start()
    end = time.monotonic() + hours * 3600
    try:
        while not stop.is_set() and time.monotonic() < end:
            stop.wait(min(SAVE_EVERY, max(0.0, end - time.monotonic())))
            _save(live, record, said)
    finally:
        client.stop(wait=2.0)
        _save(live, record, said)
    return len(live.signalling.known())


def _save(live, record: bool, said: Callable[[str], None]) -> None:
    from rstools.livefeed import recording
    from rstools.naming import plural
    live.signalling.keep()
    if record:
        try:
            recording.append(live.take_recording())
        except OSError as exc:
            said(f"WARNING: the recording could not be kept: {exc}")
    known = live.signalling.learned()
    areas = {k[0] for k in known}
    said(f"{time.strftime('%H:%M')} {plural(live.messages, 'message')} heard; "
         f"{plural(len(known), 'bit')} learned in {plural(len(areas), 'area')}")


@dataclass
class Worked:
    found: Dict = field(default_factory=dict)      # BitKey -> Meaning
    tried: Dict[str, int] = field(default_factory=dict)
    score: str = ""
    sections: int = 0                               # track sections of the tables placed in their berths
    report: str = ""
    summary: str = ""


def work_out(folder: str = "", areas: Optional[List[str]] = None, out: str = "", name: str = "",
             keep: bool = True, said: Callable[[str], None] = print) -> Worked:
    """Every bit worked out from the recordings in `folder` (the ones Live keeps by default), kept with what was
    learned (unless `keep` is False), and a report saved as CSV in `out` (Downloads by default)."""
    from rstools.livefeed import recording, sclass, solve
    from rstools.naming import plural
    paths = recording.files(folder or None)
    if not paths:
        raise SignallingError("No train describer recordings were found" + (f" in {folder}" if folder else "") +
                              ". Switch Live trains on, or run live-learn --hours, to record some first.")
    said(f"Reading {plural(len(paths), 'recording')}...")
    found, tried = solve.solve(recording.read(paths, areas), said)
    table = sclass.load_tables()
    changed: List[tuple] = []                       # (the tables' areas' bits that changed often enough)
    if table:
        msgs = recording.read(paths, sorted({k[0] for k in table} & set(tried)))
        for area_name, area in solve.gather(msgs).items():
            changed += [(area_name, k[0], k[1]) for k, c in area.changes.items() if len(c) >= solve.LEAST_CHANGES]
    res = Worked(found, tried)
    res.score = solve.score_words(solve.score(found, table, changed)) if table else ""
    placed = sections(paths, table, said) if any(m.kind == "section" for m in table.values()) else None
    if placed is not None:
        res.sections = sum(1 for key in placed.occupied if placed.section_berths(key))
    if keep:
        learner = sclass.load()
        learner.solved.update(found)
        if placed is not None:                      # (the recordings hold all Live heard: they replace the counts)
            learner.occupied.update(placed.occupied)
            learner.inside.update(placed.inside)
            learner.area_occupied.update(placed.area_occupied)
            learner.area_inside.update(placed.area_inside)
        if not sclass.save(learner):
            said("WARNING: what was worked out could not be kept in the Live data folder.")
    res.report = _report(found, table, out, name)
    total = sum(tried.values())
    res.summary = (f"Worked out {plural(len(found), 'bit')} of {total} that changed often enough, in "
                   f"{plural(len([a for a in tried if tried[a]]), 'area')}.")
    if placed is not None:
        res.summary += f" Placed {plural(res.sections, 'track section')} of the signalling tables in their berths."
    return res


def sections(paths: List[str], table: Dict, said: Callable[[str], None] = print,
             stop: Optional[Callable[[], bool]] = None):
    """The signalling tables' track sections counted against the berths trains were in, from the recordings
    (played through a Signalling of its own, as Live would have heard them): a sclass.Learner with those counts, or
    None when `stop` says so part way."""
    from rstools.livefeed import recording, sclass
    said("Placing the track sections in their berths...")
    sig = sclass.Signalling()
    sig.table = dict(table)
    sig.clock = lambda: float("inf")              # (the recordings' own times: never ahead of this PC)
    areas = sorted({k[0] for k, m in table.items() if m.kind == "section"})
    for n, (ms, area, kind, a, b, _descr) in enumerate(recording.read(paths, areas)):
        if stop is not None and n % 100000 == 0 and stop():
            return None
        when = ms / 1000.0
        if kind == "CA":
            sig.step(area, a, b, when)
        elif kind in ("SF", "SG", "SH"):
            sig.take(kind, {"area_id": area, "address": a, "data": b}, when)
    sig.latest = float("inf")                     # (every change counted, the last ones too)
    sig._settle()
    return sig.learner


def sections_at_start(learner, table: Dict, stop: Optional[Callable[[], bool]] = None, folder: str = ""):
    """When Live starts with signalling tables that have track sections, none of them counted yet (`learner`, as
    kept) and recordings kept: their counts from the recordings (`sections`), so the sections show at once rather
    than once Live has heard them for a while; else None. Once kept, they are counted as Live hears them."""
    from rstools.livefeed import recording
    if learner.occupied or not any(m.kind == "section" for m in table.values()):
        return None
    paths = recording.files(folder or None)
    return sections(paths, table, lambda _text: None, stop) if paths else None


def _report(found: Dict, table: Dict, out: str, name: str) -> str:
    from rstools import csvfile
    from rstools.fsutil import atomic_new_path, output_folder, unique_stem
    folder = output_folder(out)
    stem = unique_stem(folder, name or f"Signalling worked out {time.strftime('%Y-%m-%d')}", tails=(".csv",))
    rows = []
    for (area, address, bit), m in sorted(found.items()):
        t = table.get((area, address, bit))
        rows.append({"Area": area, "Address": f"{address:02X}", "Bit": str(bit),
                     "Meaning": "Signal off" if m.kind == "signal" else "Track circuit occupied",
                     "Signal or berth": m.berth, "Value when on": str(m.level), "How sure": f"{m.confidence:.2f}",
                     "Changes": str(m.changes), "Changes that fit": str(m.fits), "Network Rail's table": t.name if t
                     else ""})
    path = os.path.join(folder, stem + ".csv")
    data = csvfile.text(REPORT_COLUMNS, rows)
    with atomic_new_path(path) as tmp, open(tmp, "x", encoding="utf-8-sig", newline="") as fh:
        fh.write(data)
    return path


def for_everyone(login: str, passcode: str, until: float, folder: str, host: str = "", port: int = 0,
                 tick: float = SAVE_EVERY, say: Callable[[str], None] = print, client_factory=None):
    """The weekly GitHub job's learning (packaging/signalling_weekly.py): listen to the train describer until
    `until` (seconds since 1970) with the account given, learning and recording into `folder`, then work every bit
    out from the recordings and place the tables' track sections, starting from what every copy already shares.
    The learned signalling as an rstools.livefeed.shared.Shared, made today (empty when nothing was heard)."""
    from rstools.livefeed import model, recording, sclass, shared, solve, stomp
    common = shared.load()
    live = model.LiveState()
    live.signalling = sclass.Signalling()
    live.signalling.adopt(sclass.Learner(), {}, common)
    live.recording = []
    factory = client_factory or stomp.Client
    client = factory(login, passcode, stomp.topics_for(True, False), live.take, lambda text: say(f"Feed: {text}"),
                     host=host, port=port)
    client.start()
    try:
        while time.time() < until:
            time.sleep(min(tick, max(0.05, until - time.time())))
            recording.append(live.take_recording(), folder, keep_days=10 ** 6)
    finally:
        client.stop(wait=2.0)
        recording.append(live.take_recording(), folder, keep_days=10 ** 6)
    paths = recording.files(folder)
    learner = live.signalling.learner
    if not paths:
        return shared.Shared()
    found, _tried = solve.solve(recording.read(paths), lambda _t: None)
    learner.solved.update(found)
    table = live.signalling.table
    placed = sections(paths, table, lambda _t: None)
    if placed is not None:
        learner.occupied, learner.inside = placed.occupied, placed.inside
        learner.area_occupied, learner.area_inside = placed.area_occupied, placed.area_inside
    got = shared.from_learned(learner, {})
    got.meanings = {k: m for k, m in got.meanings.items() if k not in table}       # (a table names those)
    got.sections = {k: v for k, v in ((k, learner.section_berths(k)) for k, m in table.items()
                                      if m.kind == "section") if v}
    say(f"Heard {live.messages} messages: {len(got.meanings)} bits learned, {len(got.sections)} track sections "
        "placed")
    return got
