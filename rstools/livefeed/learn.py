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
    live.signalling.adopt(sclass.load(), sclass.load_tables())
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
    if keep:
        learner = sclass.load()
        learner.solved.update(found)
        if not sclass.save(learner):
            said("WARNING: what was worked out could not be kept in the Live data folder.")
    res.report = _report(found, table, out, name)
    total = sum(tried.values())
    res.summary = (f"Worked out {plural(len(found), 'bit')} of {total} that changed often enough, in "
                   f"{plural(len([a for a in tried if tried[a]]), 'area')}.")
    return res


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
