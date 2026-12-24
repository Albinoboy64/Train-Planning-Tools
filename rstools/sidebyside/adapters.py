"""Every comparison in the app, turned into what Side by side shows.

Each adapter runs the same reading and matching code as its tab (Stock Tools, Stats Pack,
Timing Tools), so Side by side always agrees with the reports; it only lays the result
out train by train (or row by row) instead of writing a file.
"""
from __future__ import annotations

import os
from collections import Counter, defaultdict
from typing import Callable, Dict, Iterable, List, Optional, Sequence, cast

from .model import ADDED, CHANGED, ISSUE, REMOVED, SAME, SideItem, SideResult, SideRow
from rstools.errors import SideError
from rstools.naming import plural

MODE_GROUPS = [        # the Task list: a group for each tab, its tasks in the order of that tab's own list
    ("Stock Tools", [("cwn", "Compare two CWNs or platform workings"),
                     ("cwn_round", "Add a new round to an earlier CWN comparison"),
                     ("date_check", "Check the date splits"),
                     ("sp_merges", "Check unit diagrams and trains for possible merges"),
                     ("berth_next", "Create next-day diagram numbers from an Attune XML"),
                     ("berth_round", "Add a round of changes to a berthing chart"),
                     ("berthing", "Compare two berthing charts"),
                     ("places", "List the trains at chosen locations")]),
    ("Stats Pack", [("sp_plans", "Compare the stats packs of two plans"),
                    ("sp_packs", "Compare two stats pack files you already have"),
                    ("units", "Compare the unit reports of two plans"),
                    ("capacity", "Compare the capacity reports of two plans"),
                    ("sp_summaries", "Compare two timetable summaries")]),
    ("Timing Tools", [("timetables", "Check the GTR timetable against Network Rail"),
                      ("print_tt", "Check a timetable against train prints"),
                      ("list_tt", "Check a timetable against an Attune train list"),
                      ("associations", "Check associations and RSIDs against the tracker"),
                      ("prints", "Compare two sets of train prints or VPT exports"),
                      ("lists", "Compare two Attune train lists"),
                      ("s4check", "Check an Attune XML against Section 4 possessions"),
                      ("tprcheck", "Check an Attune XML against the Timetable Planning Rules"),
                      ("s4docs", "Compare two sets of Section 4 documents"),
                      ("tprs", "Compare two sets of Timetable Planning Rules"),
                      ("running", "Check running against the plan (past trains, from HSP)"),
                      ("delays", "Check delays for chosen services (past trains, from HSP and Live records)"),
                      ("crowding", "Check crowding and performance"),
                      ("robustness", "Check how robust the plan is"),
                      ("changes", "Create a changes sheet from an Attune changes report"),
                      ("changesum", "Summarise the changes between two timetables"),
                      ("changecheck", "Check whether timetable changes worked")]),
]
Log = Callable[[str], None]


def compute(mode: str, files: Dict[str, List[str]], days: Optional[Sequence[int]] = None,
            log: Log = lambda m: None, passenger_only: bool = False, loose: bool = True,
            header: bool = True, timing: bool = True, seats: Optional[dict] = None,
            pack: Optional[dict] = None, running: Optional[dict] = None, next_day: str = "attune",
            stop: Callable[[], bool] = lambda: False, split: Optional[dict] = None,
            maint: bool = False, changes: Optional[dict] = None) -> SideResult:
    """files: box key -> paths (see the Live tab's FILES). passenger_only: leave out passing times and times shown
    in one file only (intermediate timing points). loose: CWN text compared ignoring spacing and punctuation, as
    the Stock Tools option 'Ignore spacing' (on by default). header / timing: whether train header differences and
    timing differences are checked (train prints and timetables). seats / pack: the Stats Pack tab's capacity
    choices and its days, operators, fleets, unit reports and mileage flag (StatsTab.pack_state), so a Stats Pack
    task compares what its report would. running: the running check's query (Timing Tools' choices and the HSP key:
    choices.running_query); next_day: Stock Tools' 'Next-day workings from' ('attune' or 'berths'); stop: asked
    between HSP's calls; maint: Stock Tools' 'Show MAINT units'."""
    if mode == "running":
        return running_check(running or {}, log, stop)
    if mode == "delays":
        return delay_check(running or {}, log, stop)
    if mode == "changecheck":
        return change_check(running or {}, log, stop)
    if mode == "crowding":
        return crowding(running or {}, log, stop)
    if mode == "robustness":
        return robustness(running or {}, log, stop)
    if mode == "places":
        return trains_at(running or {}, log, stop)
    if mode == "berth_next":
        return next_day_numbers(files["xa"][0], (files.get("xb") or [""])[0], log, next_day)
    if mode == "date_check":
        return date_splits(files["xa"][0], (files.get("xb") or [""])[0], log, **(split or {}))
    if mode == "changesum":
        return change_summary(files["xa"], files["xb"], log, changes)
    if mode in ("cwn", "cwn_round"):
        return cwn(files["a"][0], files["b"][0], days, log, passenger_only, loose, previous=mode == "cwn_round")
    if mode == "berth_round":
        return berthing_round(files["a"][0], files["xa"], files["xb"], files.get("tb", []), log, maint)
    if mode == "capacity":
        return capacity_plans(files["xa"][0], " ; ".join(files["ta"]), files["xb"][0], " ; ".join(files["tb"]),
                              seats or {}, log, pack)
    if mode == "sp_packs":
        return stats_packs(files["a"][0], files["b"][0], log, pack)
    if mode == "sp_summaries":
        return timetable_summaries(files["xa"][0], files["xb"][0], log, pack)
    if mode == "sp_merges":
        return merge_check(files["xa"][0], (files.get("xb") or [""])[0], log, pack, (files.get("tb") or [""])[0])
    if mode == "sp_plans":
        return stats_plans(files["xa"][0], " ; ".join(files["ta"]), files["xb"][0], " ; ".join(files["tb"]), log,
                           pack)
    if mode == "s4check":
        return section4_check(files["xa"][0], files.get("a", []), log, (files.get("xb") or [""])[0],
                              files.get("tb", []))
    if mode == "berthing":
        return berthing_charts(files["a"][0], files["b"][0], log)
    if mode == "associations":
        return associations(files["a"][0], files["xa"][0], files["xb"][0], log)
    if mode == "units":
        return unit_plans((files.get("xa") or [""])[0], " ; ".join(files["ta"]), (files.get("xb") or [""])[0],
                          " ; ".join(files["tb"]), log, pack)
    if mode == "tprcheck":
        return tpr_check(files["xa"][0], files["a"], log)
    if mode == "changes":
        return changes_sheet(files["a"][0], (files.get("xa") or [""])[0], (files.get("xb") or [""])[0],
                             files.get("tb", []), log)
    from rstools.timetable.engine import compare_files
    cmp = compare_files(mode, files["a"], files["b"], log=log, passenger_only=passenger_only)
    if mode == "prints":
        return prints(cmp, header, timing)
    if mode == "lists":
        return lists(cmp)
    if mode in ("s4docs", "tprs"):
        return documents(cmp)
    return timetables(cmp, passenger_only, header, timing)


def running_check(query: dict, log: Log, stop: Callable[[], bool] = lambda: False, opener=None) -> SideResult:
    """Check running against the plan, train by train: HSP's trains between the two stations (the report's reading,
    rstools.livefeed.running.fetch), each with the report's own figures (running.analyse: on time, up to 5 and more
    than 5 minutes late, no arrival recorded) and, under it, every run's calls with their booked and actual times.
    `query`: frm, to, t1, t2, d1, d2, days, tocs and key, the HSP key (choices.running_query)."""
    from rstools.livefeed import running as R
    from rstools.livefeed.hsp import DAY_TYPES, HspError
    from rstools.livefeed.reasons import name as reason
    from rstools.naming import nonzero
    frm, to = str(query.get("frm", "")).strip().upper(), str(query.get("to", "")).strip().upper()
    try:
        got = R.fetch(str(query.get("key", "")), frm, to, query["t1"], query["t2"], query["d1"], query["d2"],
                      query["days"], query.get("tocs", ()), log=log, stop=stop, opener=opener)
    except HspError as exc:
        raise SideError(str(exc)) from None
    names = R.station_names()
    res = R.analyse(got.services, got.details.runs, frm, to, names)
    by_rid = {run.rid: run for run in got.details.runs}

    def hh(t: str) -> str:
        return f"{t[:2]}:{t[2:]}" if t else ""

    def call_state(late: Optional[int], booked: str) -> str:
        if late is None:
            return ISSUE if booked else SAME            # (booked, but no time recorded)
        return SAME if late <= 0 else CHANGED if late <= 5 else ISSUE   # (on time: in the booked minute or earlier)
    items: List[SideItem] = []
    for svc, figures in zip(got.services, res.by_train):
        days, known, on_time, late_5, late_more, avg, most, none = figures[7:]
        rows: List[SideRow] = []
        for rid in svc.rids:
            run = by_rid.get(rid)
            when = f"{run.date:%d/%m/%Y}" if run is not None and run.date else rid
            calls = R.calls_between(run, frm, to) if run is not None else []
            if not calls:
                rows.append(SideRow([when, names(to), hh(svc.pta), "", "", "", "",
                                     "No arrival recorded (cancelled, or not recorded)"], ISSUE))
                continue
            for c in calls:
                arr, dep = R.minutes_late(c.pta, c.ata), R.minutes_late(c.ptd, c.atd)
                late, booked = (arr, c.pta) if c.pta else (dep, c.ptd)
                rows.append(SideRow([when, names(c.crs), hh(c.pta), hh(c.ata), hh(c.ptd), hh(c.atd),
                                     "" if late is None else str(late), reason(c.reason) if c.reason else ""],
                                    call_state(late, booked)))
        state = ISSUE if late_more or none else CHANGED if late_5 else SAME
        status = plural(days, "run") + ": " + nonzero(
            [(on_time, "on time"), (late_5, "up to 5 min late"), (late_more, "more than 5 min late"),
             (none, "with no arrival recorded")], none="no arrivals") + (f"; most {most} min late" if most else "")
        notes = [f"Arrivals recorded at {names(to)}: {known} of {days}."]
        if avg is not None:
            notes.append(f"Average {avg} min late at {names(to)}.")
        label = f"{hh(svc.ptd)} {names(svc.origin)} to {names(svc.destination)}"
        items.append(SideItem(f"{svc.ptd}|{svc.origin}|{svc.destination}|{svc.toc}", svc.toc or "Trains", label,
                              state, status, rows, notes, len(items)))
    warnings = []
    if got.details.missing:
        warnings.append(f"HSP gave no details for {plural(len(got.details.missing), 'run')}; they count as no "
                        "arrival recorded.")
    if got.details.unread:
        warnings.append(f"{R.cut_short(len(got.details.unread))} {got.details.ended}".strip())
    title = (f"Running against the plan: {names(frm)} to {names(to)}, {DAY_TYPES[query['days']].lower()} "
             f"{query['d1']:%d/%m/%Y} to {query['d2']:%d/%m/%Y}")
    return SideResult(title, ["Date", "Station", "Booked arr", "Actual arr", "Booked dep", "Actual dep", "Late (min)",
                              "Reason"], items, warnings)


def delay_check(query: dict, log: Log, stop: Callable[[], bool] = lambda: False, opener=None,
                records: Optional[str] = None) -> SideResult:
    """Check delays for chosen services, train by train: the report's reading (rstools.livefeed.delays.read_days)
    and its By Train figures, with each run under its train. `query`: {'query': delays.Query, 'key': the HSP key}
    (choices.running_query)."""
    from rstools.livefeed import delays as DL
    q = query["query"]
    try:
        found = DL.read_days(q, q.d1, q.d2, str(query.get("key", "")), log=log, stop=stop, opener=opener,
                             records=records)
    except DL.DelayError as exc:
        raise SideError(str(exc)) from None
    runs: Dict[object, list] = {}
    for d in found.days:
        runs.setdefault(d.service, []).append(d)
    measured = {(d.service, d.date, d.source) for d in DL.measured(found.days)}
    rows_of = {(r[0], r[1], r[2], r[3]): r for r in DL.by_train(found)}
    items: List[SideItem] = []
    for s in sorted(found.planned, key=DL.Service.sort_key):
        figures = rows_of[(s.headcode, DL._hm(s.dep), found.names(s.origin), found.names(s.dest))]
        on, t3, t15, ppm, casl, avg, most = figures[9:16]
        rows: List[SideRow] = []
        for d in sorted(runs.get(s, []), key=lambda d: (d.date, d.source)):
            stops = d.stops
            on_time = sum(1 for p in stops if (p.late or 0) < 60)
            late = "" if d.arrived is None else f"{d.arrived / 60:.1f}"
            state = ISSUE if d.arrived is None or d.arrived >= DL.CASL_SECONDS else \
                SAME if d.arrived < DL.PPM_SECONDS else CHANGED
            used = "" if (d.service, d.date, d.source) in measured else "not counted: HSP has this run"
            rows.append(SideRow([f"{d.date:%d/%m/%Y}", d.source, str(len(stops)), str(on_time),
                                 late if late else "No arrival recorded", ", ".join(dict.fromkeys(d.reasons)), used],
                                state))
        bad = [r for r in rows if r.state == ISSUE]
        state = ISSUE if bad else CHANGED if any(r.state == CHANGED for r in rows) else SAME
        status = plural(figures[7], "day") + " recorded of " + str(figures[6]) + (
            f"; PPM {ppm}%" if ppm is not None else "") + (f"; most {most} min late" if most else "")
        notes = [f"{m}: {v}" for m, v in zip(DL.MEASURES, (on, t3, t15, ppm, casl, avg, most)) if v is not None]
        label = f"{s.headcode} {DL._hm(s.dep)} {found.names(s.origin)} to {found.names(s.dest)}"
        items.append(SideItem(f"{s.headcode}|{s.dep}|{s.origin}|{s.dest}", s.headcode[:2], label, state, status,
                              rows, notes, len(items)))
    title = f"Delays: {q.picks}, {q.d1:%d/%m/%Y} to {q.d2:%d/%m/%Y}"
    return SideResult(title, ["Date", "Source", "Station stops", "On time", "Min late at destination", "Reasons",
                              "Note"], items, list(found.notes))


def change_summary(old: Sequence[str], new: Sequence[str], log: Log, changes: Optional[dict] = None) -> SideResult:
    """The change summary's groups, read only (rstools.changesummary: no evidence files, no real running): each
    group with its trains, what it leads to in the unit diagrams and its reason when an earlier summary gave one;
    then the smaller changes, one train each."""
    from rstools import changesummary as CS
    from rstools.timetable.choices import cs_view
    try:
        s = CS.summarise(old, new, real=False, log=log, view=cs_view(changes or {}))
    except CS.SummaryError as exc:
        raise SideError(str(exc)) from None
    items: List[SideItem] = []
    kinds = {CS.ADDED: ADDED, CS.REMOVED: REMOVED}
    for g in s.groups:
        rows = [SideRow([str(c) for c in r[:7]], kinds.get(g.kind, CHANGED))
                for r in CS.train_rows(g.items, s.names, None, s.fleet)]
        notes = [g.text] + list(g.knock_on) + ([f"{CS.REASON_LABEL} {g.reason}"] if g.reason else [])
        items.append(SideItem(g.ref, "Groups", g.heading, ISSUE if g.leads_on else kinds.get(g.kind, CHANGED),
                              plural(len({i.headcode for i in g.items}), "train"), rows, notes, len(items)))
    for r, it in zip(CS.train_rows(s.smaller, s.names, None, s.fleet), s.smaller):
        items.append(SideItem(f"small|{it.headcode}|{it.days}", "Smaller changes", f"{r[0]} {r[4]} {r[2]} to {r[3]}",
                              CHANGED, r[5], [SideRow([str(c) for c in r[:7]], CHANGED)], [r[6]] if r[6] else [],
                              len(items)))
    return SideResult(f"Changes: {', '.join(os.path.basename(p) for p in old)} to "
                      f"{', '.join(os.path.basename(p) for p in new)}",
                      ["Train", "Days", "From", "To", "Departs", "What changed", "Detail"], items, list(s.notes))


def change_check(query: dict, log: Log, stop: Callable[[], bool] = lambda: False, read=None) -> SideResult:
    """Check whether timetable changes worked: one item a reason and day type, its verdict as the list's colour
    (improved green, worse red, no clear change plain, not enough data yet amber) and the report's words as its
    notes, with the trains used as its rows. `query`: Timing Tools' change check choices (choices.running_query)."""
    from rstools import changecheck as CC
    try:
        rep = CC.run_check(query["summary"], query["old"], query["new"], query["periods"], query["source"],
                           str(query.get("key", "")), loadings=query.get("loadings", ((), ())), log=log,
                           stop=stop, read=read)
    except CC.CheckError as exc:
        raise SideError(str(exc)) from None
    state_of = {CC.IMPROVED: ADDED, CC.WORSE: ISSUE, CC.NO_CLEAR: SAME, CC.NOT_ENOUGH: CHANGED,
                CC.NO_VERDICT: CHANGED}
    items: List[SideItem] = []
    for j in rep.judged:
        if j.aim is None:                         # (a judged reason always has one)
            continue
        for r in j.results:
            ch = j.chosen.get(r.day_type)
            rows = [] if ch is None else [SideRow([what, k.label(rep.names)], SAME) for what, keys in (
                ("Changed", ch.changed_new), ("Comparison", ch.comparison), ("Just ahead or behind", ch.spill))
                for k in keys]
            notes = [f"Reason: {j.reason}", f"Understood as: {j.understood}."] + CC.result_lines(r, rep.names, j.aim)
            items.append(SideItem(f"{j.ref}|{r.day_type}", CC.DAY_WORDS[r.day_type], j.heading,
                                  state_of[r.headline.verdict], CC.VERDICT_WORDS[r.headline.verdict], rows, notes,
                                  len(items)))
        if j.aim.kind == CC.CROWDING:
            items.append(SideItem(f"{j.ref}|crowding", "Crowding", j.heading, SAME, "Loads before and after",
                                  [], [f"Reason: {j.reason}"] + j.crowding, len(items)))
    for heading, reason in rep.unread:
        items.append(SideItem(f"unread|{heading}", "Not understood", heading, CHANGED, "Reason not understood", [],
                              [f"Reason: {reason}", "Write it in one of these forms: " + "; ".join(CC.FORMS) + "."],
                              len(items)))
    return SideResult(f"Change check: {os.path.basename(rep.summary)}", ["Used as", "Train"], items,
                      list(rep.notes))


def crowding(query: dict, log: Log, stop: Callable[[], bool] = lambda: False, opener=None) -> SideResult:
    """Check crowding and performance: one item a train, the worst first (rstools.crowding's score), crowded trains
    an issue (red) and those 75% full or more changed (amber); its figures, suspected reasons and fixes as its notes.
    `query`: Timing Tools' choices (choices.running_query)."""
    from rstools import crowding as CR, crowdreport as RP
    try:
        rep = CR.run_check(query["query"], str(query.get("key", "")), log, stop=stop, opener=opener)
    except CR.CrowdingError as exc:
        raise SideError(str(exc)) from None
    fixes: Dict[int, List[str]] = {}
    for fx in rep.fixes:
        fixes.setdefault(id(fx.train), []).append(
            f"{'Proposed' if fx.proposed else 'Waiting'}: {fx.what} (about {round(fx.relieved)} fewer standing)"
            + ("" if fx.proposed else f"; {'; '.join(fx.problems)}"))
    items: List[SideItem] = []
    for c in rep.found:
        if c.score is None:
            continue
        f = c.fig
        state = ISSUE if (f.used or 0) >= CR.CROWDED else CHANGED if (f.used or 0) >= 75 else SAME
        cells = RP.worst_row(c, rep.names)
        figures = [f"{h}: {v}" for h, v in zip(RP.WORST_HEAD[6:], cells[6:]) if v != ""]
        items.append(SideItem(c.train.key + "|" + c.train.part, c.train.part,
                              f"{c.train.headcode} {CR.clock(c.train.dep)} {rep.names(c.train.origin)} to "
                              f"{rep.names(c.train.dest)}",
                              state, f"Score {c.score:g}", [],
                              ["; ".join(figures)] + c.evidence + fixes.get(id(c), []), len(items)))
    return SideResult(f"Crowding and performance: {', '.join(os.path.basename(x) for x in rep.query.xmls)}", [],
                      items, list(rep.notes))


def trains_at(query: dict, log: Log, stop: Callable[[], bool] = lambda: False) -> SideResult:
    """List the trains at chosen locations (rstools.placelist): a group a location, an item a train there (each
    date's own in a range); comparing, each train paired with its version on the other side, added, removed or
    changed as the report says. `query`: Timing Tools' choices (choices.running_query)."""
    from rstools import placelist as PL
    try:
        found = PL.listing(query["query"], str(query.get("key", "")), log=log, stop=stop)
    except PL.PlaceListError as exc:
        raise SideError(str(exc)) from None
    name = found.name_of
    items: List[SideItem] = []
    states = {"Added": ADDED, "Removed": REMOVED, "Changed": CHANGED, "Same": SAME}
    for label, tips, rows, theirs in found.tabs:
        if found.compare:
            for a, b in PL.pair(rows, theirs):
                cells, status = PL.compare_cells(a, b, name)
                r = b or a
                assert r is not None
                items.append(SideItem(f"{label}|{r.headcode}|{r.at}", label,
                                      f"{r.headcode} {PL.hhmm(r.arr if r.arr is not None else r.dep)} "
                                      f"{name(r.origin)} to {name(r.dest)}", states[status],
                                      cells[-1] or status, [SideRow([str(c) if c is not None else "" for c in
                                                                     cells[2:12]], states[status])],
                                      [n for n in cells[-1].split("; ") if n], len(items), where=tuple(tips)))
        else:
            for r in rows:
                cells = PL.list_cells(r, name, bool(found.q.real))
                items.append(SideItem(f"{label}|{r.date}|{r.headcode}|{r.at}", label,
                                      f"{r.date:%d/%m} {r.headcode} {PL.hhmm(r.arr if r.arr is not None else r.dep)} "
                                      f"{name(r.origin)} to {name(r.dest)}", SAME, r.kind,
                                      [SideRow([str(c) if c is not None else "" for c in cells[2:]], SAME)], [],
                                      len(items), where=tuple(tips)))
    q = found.q
    when = f"{q.d1:%d/%m/%Y}" + (f" to {q.d2:%d/%m/%Y}" if q.d2 != q.d1 else "")
    if found.compare:
        return SideResult(f"Trains at {', '.join(t[0] for t in found.tabs)}: {when} compared with "
                          f"{found.when_b:%d/%m/%Y}", PL.COMPARE_HEADERS[2:12], items, found.warnings + found.notes)
    heads = PL.LIST_HEADERS[2:] + (PL.REAL_HEADERS if q.real else [])
    return SideResult(f"Trains at {', '.join(t[0] for t in found.tabs)}: {when}", heads, items,
                      found.warnings + found.notes)


def robustness(query: dict, log: Log, stop: Callable[[], bool] = lambda: False, opener=None) -> SideResult:
    """Check how robust the plan is (rstools.robust): one item a row of the check's main table, the worst first;
    an issue (red) where it fails half its days or more (a turnaround too late, a connection missed, a replayed train
    5 minutes late on average) and changed (amber) from a fifth (3 minutes for the replay). `query`: Timing Tools'
    choices (choices.running_query)."""
    from rstools import robust as RB, robustreport as RP
    try:
        rep = RB.run_check(query["query"], str(query.get("key", "")), log, stop=stop, opener=opener)
    except RB.RobustError as exc:
        raise SideError(str(exc)) from None
    name = rep.names
    check = rep.query.check
    items: List[SideItem] = []

    def state_of(share: Optional[float], amber: float = 0.2, red: float = 0.5) -> str:
        return ISSUE if (share or 0) >= red else CHANGED if (share or 0) >= amber else SAME

    def figures(head: Sequence[str], row: list, skip: int) -> str:
        return "; ".join(f"{h}: {v}" for h, v in zip(head[skip:], row[skip:]) if v != "")
    if check == "crew":
        for x in RB.ranked_links(rep.links):
            row = RP.crew_row(x, name)
            items.append(SideItem(f"{x.inbound.key}|{x.outbound.key}|{x.loc}", ", ".join(x.units),
                                  f"{name(x.loc)}: {x.inbound.headcode} {RB.clock(x.arr)} to {x.outbound.headcode} "
                                  f"{RB.clock(x.dep)}", state_of(x.fail_share),
                                  f"Too late {row[RP.CREW_HEAD.index('Too late (%)')]:g}%", [],
                                  [figures(RP.CREW_HEAD, row, 7)], len(items)))
    elif check == "turnarounds":
        for x in RB.ranked_links(rep.links):
            row = RP.link_row(x, name)
            items.append(SideItem(f"{x.part}|{x.inbound.key}|{x.outbound.key}", x.part,
                                  f"{name(x.loc)}: {x.inbound.headcode} {RB.clock(x.arr)} to {x.outbound.headcode} "
                                  f"{RB.clock(x.dep)}", state_of(x.fail_share),
                                  f"Too late {row[14]:g}%", [], [figures(RP.LINK_HEAD, row, 8)], len(items)))
    elif check == "connections":
        for c in RB.ranked_connections(rep.connections):
            row = RP.conn_row(c, name)
            items.append(SideItem(f"{c.part}|{c.a.key}|{c.b.key}|{c.station.crs}", c.part,
                                  f"{c.station.name}: {c.a.headcode} {RB.clock(c.arr)} to {c.b.headcode} "
                                  f"{RB.clock(c.dep)} ({name(c.b.dest)})", state_of(c.share("missed")),
                                  f"Missed {row[15]:g}%", [], [figures(RP.CONN_HEAD, row, 9)], len(items)))
    elif check == "platforms":
        for r in rep.platforms:
            if not r.held and not r.overstays:
                continue
            row = RP.platform_row(rep, r)
            items.append(SideItem(f"{r.crs}|{r.hour}", row[0], f"{row[0]} {row[1]}",
                                  ISSUE if r.held_minutes >= 10 else CHANGED if r.held else SAME,
                                  f"Held {row[6]:g} min", [], [figures(RP.PLATFORM_HEAD, row, 2)], len(items)))
    else:
        results = rep.new or rep.own
        for row in RP.train_rows([r for r in results if r.runs], name):
            late = row[7] if isinstance(row[7], float) else 0.0
            items.append(SideItem(f"{row[1]}|{row[0]}|{row[3]}", row[1], f"{row[0]} {row[3]} {row[4]} to {row[5]}",
                                  ISSUE if late >= 5 else CHANGED if late >= 3 else SAME,
                                  f"{late:g} min late", [], [figures(RP.TRAIN_HEAD, row, 6)], len(items)))
    notes = list(rep.notes)
    if check == "replay":
        notes = RP.accuracy_paras(rep) + notes
    return SideResult(f"{RB.CHECK_TITLES[check]}: {', '.join(os.path.basename(x) for x in rep.query.xmls)}", [],
                      items, notes)


def next_day_numbers(xml: str, stp: str, log: Log, how: str = "attune") -> SideResult:
    """The next-day diagram numbers of an Attune XML (and its STP XML), unit by unit: the same working out and the
    same rows as Stock Tools' list (rstools.berthing.nextday: from_xmls, list_rows), over the whole timetable (no
    date splits). A red row there (it does not work at the berth) is an issue here, an amber one (Attune's notes
    give another diagram) changed. `how`: 'attune' (Attune's notes, checked against the berths) or 'berths'."""
    from rstools.berthing import nextday
    from rstools.berthing.engine import next_day_summary
    from rstools.berthing.xmlread import read_xml
    xmls = []
    for i, path in enumerate(p for p in (xml, stp) if p):
        log(f"Reading {os.path.basename(path)}")
        xmls.append(read_xml(path, i))
    worked = nextday.from_xmls(xmls, how if how in ("attune", "berths") else "attune")
    names: Dict[str, str] = {}
    for x in xmls:
        names.update(x.locations)
    rows, fills = nextday.list_rows(worked, names)
    heads = nextday.LIST_HEADERS
    at = {h: i for i, h in enumerate(heads)}
    marked_rows = {"review": ("Next-day diagram", "Attune's notes give", "Same as Attune"), "bad": ("Check",)}
    items: List[SideItem] = []
    for n, row in enumerate(rows):
        fill = fills.get(n, "")
        state = ISSUE if fill == "bad" else CHANGED if fill == "review" else SAME
        check = str(row[at["Check"]] or "")
        if not row[at["Diagram in"]]:                   # (a working nothing could be found for, and where)
            items.append(SideItem(f"flag|{check}", "To check", check.split(":")[0][:60] or "Working", ISSUE, check,
                                  [SideRow(["Check", check], ISSUE)], [check], len(items)))
            continue
        nxt, day, attune = row[at["Next-day diagram"]], row[at["Day"]], row[at["Attune's notes give"]]
        if fill == "bad":
            status = check
        elif fill == "review":
            status = f"Attune's notes give {attune}"
        else:
            status = f"Next: {nxt} ({day})" if nxt else "No next-day working found"
        details = [SideRow([h, "" if v is None else str(v)], state if h in marked_rows.get(fill, ()) else SAME)
                   for h, v in zip(heads, row)]
        night, tip, diagram, fleet = row[at["Night"]], row[at["TIPLOC"]], row[at["Diagram in"]], row[at["Unit type"]]
        items.append(SideItem(f"{night}|{tip}|{diagram}|{fleet}", f"{row[at['Location']]}, "
                              f"{row[at['Platform or road']]}", f"{diagram} ({night})", state, status, details,
                              [check] if check else [], len(items)))
    c = worked.counts()
    return SideResult(f"Next-day diagram numbers: {', '.join(os.path.basename(p) for p in (xml, stp) if p)}",
                      ["Detail", "Value"], items, [next_day_summary(c["links"], c["differ"], c["flagged"])])


PART_STATES = {"Main part": SAME, "Same": SAME, "Changed": CHANGED, "Not running": REMOVED}


def date_splits(xml: str, stp: str, log: Log, show_staggers: bool = False, operators: Sequence[str] = ()
                ) -> SideResult:
    """The date splits of an Attune XML (and its STP XML), as Stock Tools' Check the date splits reports them
    (rstools.berthing.splitcheck.survey, with the planner's names for parts): each part with what it changes, what
    needs checking, and each diagram that changes with what it does in each part."""
    from rstools.berthing import splitcheck as SPC
    from rstools.datesplit import load_names
    got = SPC.survey([p for p in (xml, stp) if p], load_names(), log, show_staggers=show_staggers,
                     operators=operators)
    made = ", ".join(os.path.basename(p) for p in (xml, stp) if p)
    if len(got.spans) < 2:
        return SideResult(f"Date splits: {made}", ["Item", "Detail"], [],
                          ["The XML has no date splits: its diagrams are the same throughout."])
    items: List[SideItem] = []
    for s in got.spans:
        si = got.info.get(s.dates())
        kind = got.kind(s)
        main = kind == "main"
        days = (s.end - s.start).days + 1
        rows = [["Dates", s.dates()], ["Days", str(days)], ["Kind", SPC.KINDS[kind]],
                ["A run", "Shows it" if main else SPC.RUN.get(kind, "Shows it")]]
        if si is not None and not main:
            rows += [["Diagrams that differ from the main part", str(si.diagrams)],
                     ["With no version in it", str(si.missing)], ["Likely cause", si.cause],
                     ["What changes", si.changes], ["Weekdays", si.days], ["Area", si.area]]
        if si is not None:
            rows += [["Operators", ", ".join(si.operators)], ["Service groups", ", ".join(si.groups)]]
        status = ("Main part" if main else
                  f"{SPC.KINDS[kind]}: {plural(si.diagrams, 'diagram')} differ" if si is not None else SPC.KINDS[kind])
        items.append(SideItem(f"part|{s.dates()}", "Parts", s.label(), SAME if main else CHANGED, status,
                              [SideRow(r, SAME if main or r[0] in ("Dates", "Days", "Kind", "A run") else CHANGED)
                               for r in rows if r[1]], [], len(items)))
    for n, text in enumerate(got.found):
        items.append(SideItem(f"check|{n}", "To check", text.split(":")[0][:60], ISSUE, text,
                              [SideRow(["To check", text], ISSUE)], [text], len(items)))
    names = [s.label() for s in got.spans]
    for cells in SPC.diagram_rows(got.xmls, got.spans):
        key, operator, fleet, states = cells[0], cells[1], cells[2], cells[3:]
        said = [f"{state.lower()} in {name}" for name, state in zip(names, states) if state in ("Changed",
                                                                                              "Not running")]
        each = [SideRow([name, state], PART_STATES.get(state, SAME)) for name, state in zip(names, states)]
        items.append(SideItem(f"diagram|{key}", f"Diagrams ({operator})" if operator else "Diagrams",
                              f"{key} ({fleet})" if fleet else key,
                              REMOVED if all("not running" in t for t in said) else CHANGED,
                              "; ".join(said)[:1].upper() + "; ".join(said)[1:], each, [], len(items)))
    changed = sum(1 for it in items if it.key.startswith("diagram|"))
    return SideResult(f"Date splits: {made}", ["Item", "Detail"], items,
                      [f"{plural(len(got.spans), 'date split')}: {', '.join(names)}; {plural(changed, 'diagram')} "
                       f"{'changes' if changed == 1 else 'change'}" + (f"; {plural(len(got.found), 'thing')} to check."
                                                                       if got.found else ".")])


def tpr_check(xml: str, pdfs: Sequence[str], log: Log) -> SideResult:
    """The Timetable Planning Rules check (the same as Timing Tools'), one item per train breaking a rule."""
    from rstools.timetable.engine import compare_files
    from rstools.trackmap.engine import clock
    res = compare_files("tprcheck", [xml], list(pdfs), log=log)
    by_train: Dict[str, List] = {}
    for b in res.breaches:
        by_train.setdefault(b.train, []).append(b)
    items: List[SideItem] = []
    for train, bs in sorted(by_train.items()):
        rows = [SideRow([b.kind, b.days_text(), b.place, clock(b.at), f"{b.required:g}", f"{b.given:g}",
                         b.other or b.rule], ISSUE) for b in bs]
        status = ", ".join(f"{plural(n, k.lower())}" for k, n in
                           sorted({b.kind: sum(1 for x in bs if x.kind == b.kind) for b in bs}.items()))
        items.append(SideItem(train, "TPR", f"{train[:4]} ({train})", ISSUE, status, rows,
                              where=tuple(dict.fromkeys(b.tips[0] for b in bs))))
    title = (f"Timetable Planning Rules: {plural(res.trains, 'train')} checked, "
             f"{plural(len(res.breaches), 'breach', 'breaches')}")
    from rstools.timetable.tprcheck import notes
    said = [n.replace(" (see 'Not checked').", ".") for n in notes(res)]     # (the report's sheet: not listed here)
    return SideResult(title, ["Rule", "Days", "Where", "At", "Needs (min)", "Given (min)", "Train ahead / rule"], items,
                      said)


def changes_sheet(report: str, xml: str, vpt: str, previous: Sequence[str], log: Log) -> SideResult:
    """The changes sheet (the same rows as Timing Tools makes): each row one item, its alteration and, with the plan
    now and the previous one, the train call by call in both, so a change can be checked against what NR have."""
    import difflib
    from rstools.timetable import tovr
    got = tovr.prepare(report, vpt, log=log, xml=xml, previous=previous)
    now = tovr.read_plans([p for p in (vpt, xml) if p]) if (vpt or xml) else tovr.Plans()
    old = tovr.read_plans(previous) if previous else tovr.Plans()
    names = {**old.names, **now.names}

    def place(code: str) -> str:
        return tovr.short(names.get(code, code))

    def call_text(c) -> str:
        times = " ".join(f"{w} {tovr.hhmm(t)}" for w, t in (("arr", c.arr), ("dep", c.dep)) if t is not None)
        kind = "" if c.stops else " pass"
        return f"{times}{kind}" + (f" P{c.plat}" if c.plat else "")
    items: List[SideItem] = []
    for r in got.rows:
        kinds = {e.kind for e in r.entries}
        group, state = ("Day splits", CHANGED) if r.alteration.startswith("Day split") else \
            ("Day merges", CHANGED) if r.alteration.startswith("Day merge") else \
            ("Cancelled", REMOVED) if kinds == {"Cancelled"} else \
            ("Additional", ADDED) if kinds == {"Additional"} else ("Amended", CHANGED)
        rows = [SideRow(["Alteration", "", r.alteration], state), SideRow(["Days run", "", r.days], SAME),
                SideRow(["From", "", r.origin], SAME), SideRow(["To", "", r.dest], SAME)]
        if r.operator:
            rows.append(SideRow(["Operator", "", r.operator], SAME))
        if r.before:
            rows.append(SideRow(["Against the previous plan", "", r.before], ISSUE if r.as_before else SAME))
        e = next((x for x in r.entries if x.kind != "Cancelled"), r.entries[0])
        t = tovr.find_train(now, e.tid, tovr.days_of(r.days) or e.dayset, e.time) \
            if e.kind != "Cancelled" else None
        was = tovr.find_train(old, e.tid, set(t.days) if t is not None else e.dayset,
                              tovr._first(t) if t is not None else e.time) if old.plans else None
        a, b = (was.calls if was is not None else []), (t.calls if t is not None else [])
        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=[c.loc for c in a], b=[c.loc for c in b],
                                                           autojunk=False).get_opcodes():
            for k in range(max(i2 - i1, j2 - j1)):
                c = a[i1 + k] if i1 + k < i2 else None
                d = b[j1 + k] if j1 + k < j2 else None
                before, after = (call_text(c) if c else ""), (call_text(d) if d else "")
                loc = d.loc if d is not None else c.loc if c is not None else ""
                rows.append(SideRow([place(loc), before, after],
                                    SAME if op == "equal" and before == after or not (a and b) else CHANGED,
                                    "details"))
        status = ("Back as NR have it: can come off the tracker" if r.as_before else r.alteration)[:120]
        where = tuple(x for x in ((b or a)[0].loc, (b or a)[-1].loc) if x) if (a or b) else ()
        items.append(SideItem(f"Row|{tovr.row_key(r)}", group, f"{r.tid} {r.days} {tovr.hhmm(r.time)}",
                              ISSUE if r.as_before else state, status, rows,
                              [w for w in got.warnings if w.startswith(r.tid)], len(items), where=where))
    return SideResult(f"Changes sheet: {os.path.basename(report)}", ["Detail", "Previous plan", "Now"], items,
                      got.warnings + got.trains + got.before)


# --------------------------------------------------------------------------- CWN
def model_of(path: str):
    """A CWN's trains, or the clean data stored in a comparison CWN made by this app. Module level, so it
    can run in a helper process (big files are read on several CPU cores at once)."""
    from cwn_compare.engine import load_model
    from cwn_compare.meta import is_comparison_output, read_meta_file
    from cwn_compare.model import model_from_dict
    if is_comparison_output(path):
        meta = read_meta_file(path) or {}
        if "baseline" not in meta:
            raise SideError(f"'{os.path.basename(path)}' is a comparison CWN without its stored data, so it cannot "
                             "be compared here. Compare the original CWNs instead.")
        return model_from_dict(meta["baseline"])
    return load_model(path)


def _unmatched(left: List[str], right: List[str]):
    """Positions on each side whose key has no partner on the other side (each partner used once)."""
    pool: Dict[str, List[int]] = defaultdict(list)
    for j, k in enumerate(right):
        pool[k].append(j)
    odd_left, used = set(), set()
    for i, k in enumerate(left):
        if pool[k]:
            used.add(pool[k].pop(0))
        else:
            odd_left.add(i)
    return odd_left, {j for j in range(len(right)) if j not in used}


def _unit_text(u) -> str:
    """An extra unit row of a coupled train: its stock, berths, diagram and portion."""
    parts = [(u.raw.get("unit") or u.unit), u.raw.get("am") and f"AM {u.raw.get('am')}",
             u.raw.get("pm") and f"PM {u.raw.get('pm')}", (u.raw.get("diag") or u.diag) and
             f"diagram {u.raw.get('diag') or u.diag}", u.raw.get("portion") or u.portion]
    return "  ".join(str(p) for p in parts if p)


def _entry_order(entry: tuple) -> int:
    """Where a matched or added block sorts (the new file's order), with removed blocks after them."""
    old, new = entry
    return new.order if new else 10 ** 6 + old.order


def _passes(blk) -> bool:
    """The train only passes this location tab (Start/Call/Pass column 'p')."""
    return blk is None or str(blk.raw.get("loc", "") or "").strip().lower().startswith("p")


def baseline_of(path: str):
    """The clean CWN stored inside a comparison CWN made by this app (what its last round compared against), as
    'Add a new round' uses it."""
    from cwn_compare.engine import RunError, baseline_model
    from cwn_compare.meta import read_meta_file
    meta = read_meta_file(path)
    if not meta:
        raise SideError(f"'{os.path.basename(path)}' is not a comparison CWN made by this app: choose the output of "
                        "an earlier comparison (Stock Tools).")
    try:
        return baseline_model(meta, path)
    except RunError as exc:
        raise SideError(str(exc))


def cwn(orig: str, upd: str, days: Optional[Sequence[int]], log: Log, passenger_only: bool = False,
        loose: bool = True, previous: bool = False) -> SideResult:
    """Two CWNs train by train; with `previous`, `orig` is an earlier comparison CWN and the new round's changes
    (against the clean CWN kept inside it) are shown, as 'Add a new round' highlights them."""
    from cwn_compare.compare import compare_models, match_blocks
    from cwn_compare.days import coverage, filter_model, label as day_label
    from cwn_compare.model import FIELD_LABELS
    from rstools.timetable.engine import read_jobs

    from cwn_compare.meta import is_comparison_output
    if is_comparison_output(upd, quiet=True):      # (as Stock Tools refuses it: its marks are not the plan)
        raise SideError(f"'{os.path.basename(upd)}' is a comparison CWN made by this app. Choose the clean updated "
                        "CWN instead.")
    log(f"Reading {os.path.basename(orig)} and {os.path.basename(upd)}")
    m_old, m_new = read_jobs([(baseline_of if previous else model_of, orig), (model_of, upd)])
    from cwn_compare.model import leave_out_unread
    warnings = list(m_old.warnings) + list(m_new.warnings)
    for label, m, path in (("original", m_old, orig), ("updated", m_new, upd)):
        if not m.sheets:
            raise SideError(f"No CWN location tabs (with an ID / TIME heading row) were found in the {label} CWN, "
                             f"{os.path.basename(path)}.")
    m_old, m_new, unread = leave_out_unread(m_old, m_new)
    warnings += unread
    if not m_old.sheets or not m_new.sheets:
        from cwn_compare.engine import NOTHING_LEFT
        raise SideError(NOTHING_LEFT)
    full_old = full_new = None
    if days:
        b_old, b_new = coverage(m_old, orig)[0], coverage(m_new, upd)[0]
        full_old, full_new = m_old, m_new
        m_old, m_new = filter_model(m_old, days, b_old), filter_model(m_new, days, b_new)
        warnings.append(f"Showing the trains running on {day_label(days)} only.")
    changes = compare_models(m_old, m_new, full_old=full_old, full_new=full_new, loose=loose,
                             chosen_days=len(set(days or ())))
    if passenger_only:
        warnings.append("Passenger times only: trains that only pass a location are left out of that tab.")
    by_block = defaultdict(list)
    for c in changes:
        by_block[(c.sheet, c.block_key, c.kind in ("remove_block",))].append(c)
    items: List[SideItem] = []
    cover_o, cover_n = coverage(full_old or m_old)[0], coverage(full_new or m_new)[0]
    keys = list(m_new.sheets) + [k for k in m_old.sheets if k not in m_new.sheets]
    for sk in keys:
        so, sn = m_old.sheets.get(sk), m_new.sheets.get(sk)
        sheet = sn or so
        assert sheet is not None                    # every key is a tab of one CWN or the other
        title, cols = sheet.title, list(sheet.cols)
        pairs, removed, added = match_blocks(so.blocks if so else [], sn.blocks if sn else [], cover_o, cover_n)
        entries = [(o, n) for o, n, _m in pairs] + [(o, None) for o in removed] + [(None, n) for n in added]
        entries.sort(key=_entry_order)
        for o, n in entries:
            blk = n or o
            assert blk is not None                  # (each entry has a block on one side or both)
            if passenger_only and _passes(o) and _passes(n):
                continue
            mine = by_block.get((sk, blk.key, n is None), [])
            fields_changed = {c.field for c in mine if c.target == "main"}
            other_changed = any(c.target != "main" for c in mine)
            rows: List[SideRow] = []
            for f in cols:
                a = o.raw.get(f, "") if o else ""
                b = n.raw.get(f, "") if n else ""
                if not a and not b:
                    continue
                state = ADDED if o is None else REMOVED if n is None else (CHANGED if f in fields_changed else SAME)
                rows.append(SideRow([FIELD_LABELS.get(f, f), str(a), str(b)], state))
            # extra rows, highlighted as the comparison judged them: notes and next-day workings are compared
            # as sets (order and day codes are not changes), so a line is marked only when that kind of change
            # was reported for the train and the line has no match on the other side
            for kind, get, key, reported in (
                    ("Unit", lambda x: [(_unit_text(u), _unit_text(u)) for u in x.units[1:]],     # unit 1 = main
                     lambda t: " ".join(t.split()).casefold(),
                     lambda c: c.target == "unit" or (c.target == "block_end" and c.field == "unit")),
                    ("Note", lambda x: [(t[2], t[1]) for t in x.notes], lambda t: t,
                     lambda c: c.field == "note"),
                    ("Next-day working", lambda x: [(t[2], t[1]) for t in x.nw], lambda t: t,
                     lambda c: c.target == "nw" or (c.target == "block_end" and c.field == "dest"))):
                left, right = (get(o) if o else []), (get(n) if n else [])
                odd_left: set = set()
                odd_right: set = set()
                if o is not None and n is not None and other_changed and any(reported(c) for c in mine):
                    odd_left, odd_right = _unmatched([key(k) for _t, k in left], [key(k) for _t, k in right])
                for i in range(max(len(left), len(right))):
                    a = left[i][0] if i < len(left) else ""
                    b = right[i][0] if i < len(right) else ""
                    state = (ADDED if o is None else REMOVED if n is None else
                             CHANGED if i in odd_left or i in odd_right else SAME)
                    rows.append(SideRow([f"{kind} {i + 1}" if max(len(left), len(right)) > 1 else kind, a, b], state))
            if o is None:
                state, status = ADDED, (mine[0].description if mine else "Added")
            elif n is None:
                state, status = REMOVED, (mine[0].description if mine else "Removed")
            elif mine:
                state = CHANGED
                status = ", ".join(dict.fromkeys(c.category.title().replace("_", " ") for c in mine)) + " change"
            else:
                state, status = SAME, "No change"
            items.append(SideItem(f"{sk}|{blk.key}|{'o' if n is None else 'n'}", title, blk.label(), state, status,
                                  rows, [c.description for c in mine], len(items), where=(title,)))
        if (so and so.footer) or (sn and sn.footer):         # also when only one file has the day's tab
            _footer_item(items, sk, title, so, sn, by_block)
    return SideResult(f"{os.path.basename(orig)} vs {os.path.basename(upd)}",
                      ["Field", "Original", "Updated"], items, warnings)


def _footer_item(items: List[SideItem], sk: str, title: str, so, sn, by_block):
    """Platform workings: a day's berthing arrangements as one entry, a row per platform or siding."""
    old = {e["label"].casefold(): e for e in (so.footer if so else [])}
    new = {e["label"].casefold(): e for e in (sn.footer if sn else [])}
    changed = {c.target_key.casefold(): c for c in _footer_changes(by_block, sk)}
    rows = []
    for k in list(new) + [k for k in old if k not in new]:          # lines only in the original come last
        if "berthing arrangements" in k:
            continue
        o, e = old.get(k), new.get(k)
        state = REMOVED if e is None else ADDED if o is None else CHANGED if k in changed else SAME
        label = (e or o or {}).get("label", "")
        rows.append(SideRow([label, o["text"] if o else "", e["text"] if e else ""], state))
    differs = bool(changed) or any(r.state != SAME for r in rows)
    head = next((e["label"] for e in list(new.values()) + list(old.values())
                 if "berthing arrangements" in e["label"].casefold()), f"{title} berthing arrangements")
    items.append(SideItem(f"{sk}|footer|n", title, head.rstrip(":- "), CHANGED if differs else SAME,
                          "Berthing arrangements changed" if differs else "No change", rows,
                          [c.description for c in changed.values()], len(items)))


def _footer_changes(by_block, sk):
    return [c for k, v in by_block.items() if k[0] == sk for c in v if c.target == "footer"]


# --------------------------------------------------------------------------- timetables (all three kinds)
def timetables(cmp, passenger_only: bool = False, header: bool = True, timing: bool = True) -> SideResult:
    from rstools.timetable.compare import ISSUE_MISSING, ISSUE_TIME
    B, O = cmp.base_label, cmp.other_label
    items: List[SideItem] = []
    for res in cmp.sections:
        gtr_locs = {(e.loc, e.role) for g in res.gtr_trains for e in g.events}
        for m in res.matches:
            n, g = m.nr, m.gtr
            issues = {i.at: i for i in m.issues}
            rows = []
            if g is not None:                           # the trains' days at the top, as in the prints view
                rows.append(SideRow(["Days run", "", n.days, g.days, "Same" if n.days == g.days else "Different"],
                                    "muted" if n.days == g.days or not header else CHANGED))   # unticked: greyed
            for at, e in enumerate(n.events):
                other = g.events[m.partners[at]] if g is not None and at in m.partners else None
                issue = issues.get(at)
                if g is None:
                    state, result = REMOVED, f"Train missing from {O}"
                elif issue:
                    state, result = (("muted" if not timing else CHANGED) if issue.summary == ISSUE_TIME
                                     else ISSUE), issue.summary              # timing unticked: greyed, as prints
                elif other is not None:
                    state, result = SAME, "Match"
                else:
                    state, result = "muted", f"Not in the {O} table (not compared)"
                    if passenger_only:
                        continue
                rows.append(SideRow([e.name, "Arr" if e.role == "arr" else "Dep", e.time,
                                     (issue.gtr_time if issue and issue.gtr_time else other.time if other else ""),
                                     result], state))
            seen = set(m.partners.values())
            for at, e in enumerate(g.events if g else []) if not passenger_only else []:
                if at not in seen:
                    rows.append(SideRow([e.name, "Arr" if e.role == "arr" else "Dep", "", e.time,
                                         f"{O} only (not compared)"], "muted"))
            checked = [i for i in m.issues if timing or i.summary != ISSUE_TIME]
            if g is None:
                state, status = REMOVED, f"Missing from {O}"
            elif checked:
                kinds = list(dict.fromkeys("Timing difference" if i.summary == ISSUE_TIME else "Missing time" if
                                           i.summary == ISSUE_MISSING else "Time shown wrongly" for i in checked))
                state, status = ISSUE, ", ".join(kinds)
            elif header and g.headcode != n.headcode:
                state, status = CHANGED, f"TID difference ({O} {g.headcode})"
            else:
                state, status = SAME, "Matches"
            notes = [f"{i.location} {i.role}: {i.summary} ({B} {i.nr_time}, {O} {i.gtr_time or '-'})"
                     for i in m.issues]
            if g is not None:
                notes.insert(0, f"Matched to {O} {g.raw_id or g.headcode} ({g.days}) – {m.status}, "
                                f"confidence {m.confidence:.1f}%")
            else:
                notes.append(f"No {O} train in {res.section} matches this {B} train (times, headcode, calling "
                             f"pattern and days were all checked). It is listed on the Missing Trains sheet.")
            items.append(SideItem(f"{res.section}|{n.raw_id or n.headcode}|{n.days}|{n.column}", res.section,
                                  f"{n.headcode or n.raw_id} {n.days}".strip(), state, status, rows, notes, len(items),
                                  (n, g), (B, O)))
        for gap in res.gaps:
            g = gap.gtr
            rows = [SideRow([e.name, "Arr" if e.role == "arr" else "Dep", "", e.time, f"Only in {O}"], ADDED)
                    for e in g.events if (e.loc, e.role) in gtr_locs]
            items.append(SideItem(f"{res.section}|gap|{g.raw_id}|{g.column}", res.section, f"{g.headcode} {g.days}",
                                  ADDED, f"Isolated {O} gap in {B}", rows,
                                  [f"Not in the {B} timetable, but sits in a gap of a regular {gap.group} pattern"],
                                  len(items)))
    notes = list(cmp.warnings)
    if passenger_only:
        notes.append("Passenger times only: times shown in one file only (not compared) are left out.")
    if not header or not timing:
        notes.append("Not checked: " + " and ".join(w for w, on in (("header differences (TID)", header),
                                                                  ("timing differences", timing)) if not on) + ".")
    return SideResult(f"{B} against {O}", ["Location", "Arr/Dep", B, O, "Result"], items, notes)


# --------------------------------------------------------------------------- train prints
def prints(cmp, header: bool = True, timing: bool = True) -> SideResult:
    """Each pair of trains laid out like the timetable comparison (a row per location and time, both
    prints side by side) with the prints' own details: public times, platform, line, activity codes,
    dwell and allowances; the train's days run, IDs and dates at the top."""
    from rstools.timetable.prints import SIDE_COLUMNS, compare_pair, kinds_text, side_by_side, train_details

    pax = getattr(cmp, "passenger_only", False)
    dates = getattr(cmp, "dates", True)

    def shown(i: int, n: int, cells, state: str) -> str:
        """The row's state: a difference in a part that is not being checked is only greyed."""
        if state != "changed":
            return state
        if i < n:
            return state if header else "muted"
        parts = [p.strip() for p in str(cells[-1]).split(",") if p.strip()]
        if not timing and parts and all(p.startswith(("Time", "Public time")) for p in parts):
            return "muted"
        return state

    def live_rows(a, b):
        n = len(train_details(a, b))                    # the train-detail rows come first
        return [SideRow(cells, shown(i, n, cells, state), "details" if i < n else "") for i, (cells, state) in
                enumerate(side_by_side(a, b, pax, dates))]
    items: List[SideItem] = []
    for a, b, how, _n in cmp.pairs:
        rows = live_rows(a, b)
        changes = compare_pair(a, b, pax, header, timing, dates)
        items.append(SideItem(f"pair|{a.label()}|{a.days}|{a.first_time}", a.source, f"{a.label()} {a.days}".strip(),
                              CHANGED if changes else SAME, kinds_text(changes),
                              rows, [f"{c.location}: {c.change} ({c.original} to {c.updated})" for c in changes]
                              + [f"Paired by {how}"], len(items), (a, b), ("Original", "Updated")))
    for t, state, word in [(t, REMOVED, "Removed") for t in cmp.removed] + [(t, ADDED, "Added") for t in cmp.added]:
        a, b = (t, None) if state == REMOVED else (None, t)
        rows = live_rows(a, b)
        items.append(SideItem(f"{word}|{t.label()}|{t.days}|{t.first_time}", t.source, f"{t.label()} {t.days}".strip(),
                              state, f"Train {word.lower()}", rows, [], len(items), (a, b), ("Original", "Updated")))
    notes = list(cmp.warnings)
    if pax:
        notes.append("Passenger times only: passing times and calls without a public time are left out.")
    if not header or not timing:
        notes.append("Not checked: " + " and ".join(w for w, on in (("header differences", header),
                                                                  ("timing differences", timing)) if not on)
                     + " (shown in grey).")
    return SideResult("Train prints", list(SIDE_COLUMNS), items, notes)


# --------------------------------------------------------------------------- Attune train lists
def lists(cmp) -> SideResult:
    from rstools.timetable.trainlist import train_ident
    a, b = cmp.original, cmp.updated
    changed: Dict[tuple, dict] = defaultdict(dict)
    for i, j, h, old, new in cmp.changes:
        changed[(i, j)][h] = (old, new)
    items: List[SideItem] = []
    seen: Dict[str, int] = {}

    def key(base: str) -> str:
        """The row's key from the train itself, not its row number (a row put in above must not change every
        key below it, which would lose their confirmations); a second identical train gets '#2'."""
        seen[base] = seen.get(base, 0) + 1
        return base if seen[base] == 1 else f"{base}#{seen[base]}"
    cols = cmp.columns
    for i, j in cmp.pairs:
        diff = changed.get((i, j), {})
        ra, rb = a.rows[i], b.rows[j]
        rows = [SideRow([h, ra[ca], rb[cb]], CHANGED if h in diff else SAME) for h, ca, cb in cols]
        label = " ".join(x for x in train_ident(a, i)[:3] if x)
        items.append(SideItem(key(f"pair|{'|'.join(train_ident(a, i))}"), "Paired", label, CHANGED if diff else SAME,
                              ", ".join(diff) + " changed" if diff else "No change", rows,
                              [f"{h}: {o or '-'} -> {n or '-'}" for h, (o, n) in diff.items()], len(items)))
    for lst, idxs, state, word in ((a, cmp.removed, REMOVED, "Removed"), (b, cmp.added, ADDED, "Added")):
        for r in idxs:
            rows = [SideRow([h, v if state == REMOVED else "", v if state == ADDED else ""], state)
                    for h, v in zip(lst.headers, lst.rows[r]) if v]
            ident = train_ident(lst, r)
            items.append(SideItem(key(f"{word}|{'|'.join(ident)}"), word, " ".join(x for x in ident[:3] if x), state,
                                  f"Train {word.lower()}", rows, [], len(items)))
    return SideResult("Attune train lists", ["Column", "Original", "Updated"], items, list(cmp.warnings))


# --------------------------------------------------------------------------- stats packs
def _table_items(group: str, old, new, items: List[SideItem], flag_over: Optional[float] = None):
    """Rows of one stats table matched by their key columns (rstools.statspack.compare.match_rows, as the stats
    pack comparison does). A mileage rise the comparison flags (over `flag_over` miles) is an issue."""
    from rstools.statspack.compare import key_columns, norm_value, show_value, diff_table, headers_of, match_rows
    from rstools.statspack.stats import Table
    ref = new or old
    try:
        headers = headers_of(ref)
    except Exception:
        headers = []
    kc = key_columns(ref)
    flagged = set()
    if flag_over and new is not None:
        try:
            marks = diff_table(old if old is not None else Table(new.name, [], has_day=new.has_day), new,
                               headers, flag_over)[0]
        except Exception:                       # a table the report does not compare either
            marks = {}
        flagged = {pos for pos, m in marks.items() if m == "flagged"}

    def label(r):
        return " / ".join(str(show_value(r.cells[c])) for c in kc
                          if c < len(r.cells) and r.cells[c] not in (None, "")) or "(row)"
    for k, oi, ni in match_rows(old, new):
        ro = old.rows[oi] if oi is not None else None
        rn = new.rows[ni] if ni is not None else None
        width = max(len(ro.cells) if ro else 0, len(rn.cells) if rn else 0)
        rows, diff, issue = [], [], []
        for c in range(width):
            a = ro.cells[c] if ro and c < len(ro.cells) else None
            b = rn.cells[c] if rn and c < len(rn.cells) else None
            if a in (None, "") and b in (None, ""):
                continue
            name = headers[c] if c < len(headers) and headers[c] else f"Column {c + 1}"
            st = (ADDED if ro is None else REMOVED if rn is None
                  else SAME if a == b or norm_value(a) == norm_value(b) else CHANGED)
            if (ni, c) in flagged:
                st = ISSUE
                issue.append(name)
            elif st == CHANGED:
                diff.append(name)
            rows.append(SideRow([name, str(show_value(a)), str(show_value(b))], st))
        state = (ISSUE if issue else ADDED if ro is None else REMOVED if rn is None else
                 (CHANGED if diff else SAME))
        status = ({ADDED: "Row added", REMOVED: "Row removed", SAME: "No change"}.get(state)
                  or ", ".join(diff) + " changed")
        if issue:
            status = ", ".join(issue) + f" up by more than {flag_over:g} miles" + (
                "; " + ", ".join(diff) + " changed" if diff else "")
        items.append(SideItem(f"{group}|{k}", group, label(rn or ro), state, status, rows, [], len(items)))


def _pack_options(pack: Optional[dict], common: Iterable[int]):
    """The Stats Pack tab's choices (days, operators, fleets) for a Live comparison of two plans, as its report
    uses them; with none given, every day both prints have, every operator and fleet."""
    from rstools.statspack.engine import PackOptions
    from rstools.statspack.model import OPERATORS
    pack = pack or {}
    chosen = pack.get("days")
    days = sorted(set(common) & set(chosen)) if chosen else sorted(common)
    if not days:
        raise SideError("The days ticked in Stats Pack are not diagram days of both TRENT unit prints."
                        if chosen else "The two TRENT unit prints have no diagram days in common.")
    ops = set(pack["operators"]) if pack.get("operators") else set(OPERATORS)
    fleets = set(pack["fleets"]) if pack.get("fleets") is not None else None
    return PackOptions(days=days, operators=ops, fleets=fleets, possible=pack.get("possible", "every"))


def merge_check(xml: str, after: str, log: Log, pack: Optional[dict] = None, vpt: str = "") -> SideResult:
    """The merge check (rstools.statspack.merges), with Stock Tools' day groups and operators: each
    diagram, train and crew turn that could be one version as an item, its versions now and what it could be, then
    each pair nearly the same; and, with the XML after the merges, each date that differs. `vpt`: the same plan's
    VPT, whose trains are compared in full."""
    from rstools.berthing.xmlread import BerthingError, read_xml
    from rstools.days import DAY_NAMES
    from rstools.statspack import merges as M
    from rstools.statspack.model import OPERATORS
    pack = pack or {}
    how = pack.get("merge_days") or "neighbours"
    ops = sorted(pack.get("operators") or OPERATORS)
    ops = [] if set(ops) >= set(OPERATORS) else ops
    log(f"Reading {os.path.basename(xml)}")
    try:
        x = read_xml(xml)
        y = read_xml(after, 1) if after else None
    except BerthingError as exc:
        raise SideError(str(exc))
    try:
        got = M.find(x, how, ops, M._crew_turns(), vpt)
    except M.MergeError as exc:
        raise SideError(str(exc))
    items: List[SideItem] = []
    for m in got.diagrams + got.after_renumber:
        group = "Next-day merges" if m.kind == "Next-day number only" else "Diagram merges"
        rows = [SideRow(["Unit type", m.fleet, ""], SAME), SideRow(["Plan and dates", M._dates(m.period), ""], SAME),
                SideRow(["Versions", ", ".join(M.days_code(d) for d in m.days), M.days_code(m.merged)], CHANGED),
                SideRow(["How alike", m.kind, ""], SAME)]
        items.append(SideItem(f"D|{m.key}|{m.period}|{sorted(m.merged)}|{m.kind}", group, m.key, CHANGED,
                              f"Could be one {M.days_code(m.merged)} version ({m.kind.lower()})", rows, [],
                              len(items)))
    for t in got.trains:
        merged = set().union(*t.days)
        rows = [SideRow(["Plan and dates", M._dates(t.period), ""], SAME),
                SideRow(["From", x.locations.get(t.origin, t.origin), ""], SAME),
                SideRow(["Departs", M._hhmm(t.dep), ""], SAME),
                SideRow(["Versions", ", ".join(M.days_code(d) for d in t.days), M.days_code(merged)], CHANGED)]
        items.append(SideItem(f"T|{t.headcode}|{t.period}|{sorted(merged)}", "Train merges", t.headcode, CHANGED,
                              f"Could be one {M.days_code(merged)} version", rows, [], len(items)))
    for c in got.turns:
        rows = [SideRow(["Versions", ", ".join(c.days), M.days_code(c.merged)], CHANGED),
                SideRow(["Trains worked", " ".join(c.trains), ""], SAME),
                SideRow(["A train merge too", "Yes" if c.trains_merge else "", ""], SAME)]
        items.append(SideItem(f"C|{c.turn}|{sorted(c.merged)}", "Crew turn merges", c.turn, CHANGED,
                              f"Could be one {M.days_code(c.merged)} version", rows, [], len(items)))
    for r in got.renumber:
        items.append(SideItem(f"R|{r.day}|{r.old}", "Suggested numbering", f"{DAY_NAMES[r.day]} {r.old}", CHANGED,
                              f"Renumber to {r.new}", [SideRow(["Number", r.old, r.new], CHANGED),
                                                       SideRow(["Depot and unit type", f"{r.depot} {r.fleet}", ""],
                                                               SAME)], [], len(items)))
    for n in sorted(got.near, key=lambda n: (n.kind != "Diagram", n.a.name, sorted(n.a.days), sorted(n.b.days))):
        why = "; ".join(n.differs)
        rows = [SideRow(["Kind", n.kind, ""], SAME), SideRow(["Plan", n.a.plan, ""], SAME),
                SideRow(["Days", M.days_code(n.a.days), ""], SAME),
                SideRow(["Other days", M.days_code(n.b.days), ""], SAME), SideRow(["What differs", why, ""], ISSUE)]
        items.append(SideItem(f"N|{n.kind}|{n.a.name}|{sorted(n.a.days)}|{sorted(n.b.days)}", "Nearly the same",
                              f"{n.a.name} ({n.kind.lower()})", ISSUE, f"Differs only in {why}", rows, [why],
                              len(items)))
    notes = []
    if y is not None:
        log(f"Checking {os.path.basename(after)} against it")
        rows_after, _counts = M.check_after(x, y, ops)
        for first, last, day, n, what, which, gone, new in rows_after:
            items.append(SideItem(f"A|{what}|{which}|{day}|{first}", "Check after the merges", f"{what} {which}",
                                  ISSUE, f"{day}s {first:%d/%m/%y} to {last:%d/%m/%y} ({plural(n, 'date')})",
                                  [SideRow(["Before", gone, ""], ISSUE), SideRow(["After", "", new], ISSUE)], [],
                                  len(items)))
        notes.append("After the merges: " + ("every train and diagram runs the same on every date." if not rows_after
                                             else f"{plural(len(rows_after), 'difference')} listed."))
    if not got.crew_read:
        notes.append("No crew prints read (Settings > Crew rules > Read crew prints...): no crew turn merges.")
    return SideResult(f"Merge check: {os.path.basename(xml)}", ["Detail", "Now", "Could be"], items, notes)


def timetable_summaries(xml_a: str, xml_b: str, log: Log, pack: Optional[dict] = None) -> SideResult:
    """Both plans' timetable summaries for the days, operators and fleets chosen on the Stats Pack tab: each
    service group, route and fleet as an item with its figures side by side (the Stats Pack's 'Compare two
    timetable summaries' lists what changed; here every row can be browsed)."""
    from rstools.days import DAY_NAMES
    from rstools.statspack import summary
    from rstools.statspack.engine import summary_trains
    from rstools.statspack.seats import default_headcode_groups
    from rstools.trackmap.route import RouteError, trains_on
    opts = _pack_options(pack, range(7))
    descriptions = dict(default_headcode_groups())
    cars_of, available = summary.fleet_figures()
    old_reps: list = []
    new_reps: list = []
    try:
        for day in opts.days:
            log(f"Reading both plans' trains of {DAY_NAMES[day]}...")
            for path, into in ((xml_a, old_reps), (xml_b, new_reps)):
                into += summary.summary_reports(summary.summarise(summary_trains(trains_on(path, day), opts), day,
                                                                  descriptions, cars_of, available))
    except RouteError as exc:
        raise SideError(str(exc))
    items = _report_items(old_reps, new_reps, lambda name: 2 if name.startswith("Routes") else 1)
    return SideResult(f"Timetable summary: {os.path.basename(xml_a)} vs {os.path.basename(xml_b)}",
                      ["Figure", "Original", "Updated"], items)


def stats_packs(old_path: str, new_path: str, log: Log, pack: Optional[dict] = None) -> SideResult:
    from rstools.statspack.compare import read_pack
    from rstools.timetable.engine import read_jobs
    log(f"Reading {os.path.basename(old_path)} and {os.path.basename(new_path)}")
    old_list, new_list = read_jobs([(read_pack, old_path), (read_pack, new_path)])
    old, new = dict(old_list), dict(new_list)
    items: List[SideItem] = []
    for name in list(new) + [n for n in old if n not in new]:
        if name == "Glossary":
            continue
        _table_items(name, old.get(name), new.get(name), items, (pack or {}).get("flag_miles"))
    return SideResult(f"{os.path.basename(old_path)} vs {os.path.basename(new_path)}",
                      ["Column", "Original", "Updated"], items)


def stats_plans(xml_a: str, trent_a: str, xml_b: str, trent_b: str, log: Log,
                pack: Optional[dict] = None) -> SideResult:
    """Both plans' stats packs, built with the days, operators and fleets chosen on the Stats Pack tab."""
    from cwn_compare import __version__
    from rstools.days import DAYS
    from rstools.statspack.engine import PlanInputs, plan_info, tables_by_key, build_pack, load_plan
    old = load_plan(PlanInputs(xml_a, trent_a), log)
    new = load_plan(PlanInputs(xml_b, trent_b), log)
    opts = _pack_options(pack, set(old.trent.days()) & set(new.trent.days()))
    days = opts.days
    log("Building both plans' stats...")
    old_pd, w_old = build_pack(old, opts, __version__)
    new_pd, w_new = build_pack(new, opts, __version__)
    week = len(days) > 1                      # one day: no week totals, as in the report (its single-day layout)
    old_t = tables_by_key(old_pd, plan_info(old, __version__), week)
    new_t = tables_by_key(new_pd, plan_info(new, __version__), week)
    items: List[SideItem] = []
    keys: List[object] = (["week"] if week else []) + list(days)
    for key in keys:
        label = "Week" if key == "week" else DAYS[cast(int, key)]
        names = list(new_t.get(key, {})) + [n for n in old_t.get(key, {}) if n not in new_t.get(key, {})]
        for name in names:
            if name != "Glossary":
                _table_items(f"{label} – {name}", old_t.get(key, {}).get(name), new_t.get(key, {}).get(name), items,
                             (pack or {}).get("flag_miles"))
    return SideResult(f"{os.path.basename(trent_a)} vs {os.path.basename(trent_b)}",
                      ["Column", "Original", "Updated"], items, list(old.warnings) + list(new.warnings)
                      + [f"Original plan – {w}" for w in w_old] + [f"Updated plan – {w}" for w in w_new])


# --------------------------------------------------------------------------- Section 4 and TPR documents
def documents(cmp) -> SideResult:
    """Two sets of Section 4 or TPR documents: each possession row / table row / paragraph, field by field."""
    from rstools.timetable.doccompare import shown         # (symbol-font glyphs and control characters left out)
    state_of = {"changed": CHANGED, "added": ADDED, "removed": REMOVED, "same": SAME}
    items: List[SideItem] = []
    for it in cmp.items:
        state = state_of.get(it.status, SAME)
        real = {f[0] for f in it.changes}
        rows = []
        for name, old, new in it.fields:
            if not old and not new:
                continue
            rs = ADDED if state == ADDED else REMOVED if state == REMOVED else (CHANGED if name in real else SAME)
            rows.append(SideRow([name, shown(old), shown(new)], rs))
        if it.where:
            rows.append(SideRow(["Pages", it.where, ""], "muted"))
        diff = [n for n, o, u in it.changes]
        status = {ADDED: "Added", REMOVED: "Removed", SAME: "No change"}.get(state, ", ".join(diff) + " changed")
        items.append(SideItem(it.key, shown(f"{it.book} – {it.group}" if it.book else it.group), shown(it.label),
                              state, status, rows,
                              [f"{n}: {shown(o) or '-'} -> {shown(u) or '-'}" for n, o, u in it.changes], len(items)))
    return SideResult(f"{cmp.kind}: original vs updated", ["Field", "Original", "Updated"], items,
                      list(cmp.warnings))


def _chart(read_chart, path: str, locations):
    """read_chart, kept while neither the chart nor the berth list has changed (Side by side re-compares as soon
    as one file is saved, and a chart takes a while to read)."""
    from rstools import filecache
    key, stamp = filecache.key_of(read_chart, path)
    try:
        list_stamp = os.stat(locations.path).st_mtime_ns if locations.path else 0
    except OSError:
        list_stamp = 0
    key = key and key + (os.path.abspath(locations.path or ""),)
    stamp = stamp and stamp + (list_stamp,)
    chart = filecache.get(key, stamp)
    if chart is None:
        chart = read_chart(path, locations)
        filecache.put(key, stamp, chart)
    return chart


# --------------------------------------------------------------------------- Section 4 check
def section4_check(xml: str, pdfs: Sequence[str], log: Log, vpt: str = "",
                   others: Sequence[str] = ()) -> SideResult:
    """The trains running in a Section 4 possession window (the same check as Timing Tools), one item per train,
    day and possession; lifted clashes and trains not checked are listed too."""
    from rstools import rules
    from rstools.stationbook import read_plan
    from rstools.timetable.section4 import DAY_SHORT, check, read_statement
    from rstools.timetable.engine import read_jobs
    from rstools.timetable.s4remarks import CHECK
    if pdfs:
        log("Reading the Section 4 PDFs")
        statement = read_statement(list(pdfs))
    else:
        stored = rules.load_set() if rules.active_set_info() else None
        if stored is None:
            raise SideError("Choose the Section 4 PDFs, or add a Section 4 rule set in Settings > Section 4 rules.")
        statement = stored
    log(f"Reading {os.path.basename(xml)}")
    from rstools.stationbook import plan_of
    (plan,) = read_jobs([(read_plan, xml)])
    own = plan_of(vpt) if vpt else None              # kept while unchanged, like the XML
    from rstools.timetable.choices import unique      # (the GTR VPT is not another operator's too: Timing Tools'
    theirs = [plan_of(o) for o in unique(others)     # section4_inputs, as the shared list may hold it)
              if not vpt or len(unique([o, vpt])) == 2]
    res = check(plan, statement, own, theirs)
    stale = rules.coverage_warning(statement, plan.start, plan.end)    # (as Timing Tools warns)
    items: List[SideItem] = []

    def rows_of(c) -> List[SideRow]:
        p = c.possession
        return [SideRow(["Section", f"{p.number} {p.section}", ""], SAME),
                SideRow(["Line of route", p.route, ""], "muted"),
                SideRow(["Period / night", f"{c.period.name} – {p.night}", ""], SAME),
                SideRow(["Possession", c.window.text, f"Runs {DAY_SHORT[c.day]}"], ISSUE if c.all_lines else CHANGED),
                SideRow([p.ends[0], "", c.at_a], SAME), SideRow([p.ends[-1], "", c.at_b], SAME),
                SideRow(["Blocked", p.blocked or "-", c.direction or "-"], SAME),
                *([SideRow(["Line used (VPT)", c.line, c.line_why], SAME)] if c.line else []),
                *([SideRow(["Operator", c.operator, ""], SAME)] if c.operator else []),
                SideRow(["Remarks", p.remarks or "-", c.remark or "-"],
                        CHANGED if c.outcome == CHECK else SAME)]
    for group, clashes, exempt in (("Clashes", res.clashes, False), ("Exempt", res.exempt, True)):
        for c in clashes:
            p = c.possession
            if exempt:
                state, status = SAME, "Exempt: " + (c.remark or "remarks")
            elif c.all_lines:
                state, status = ISSUE, "Every line blocked"
            else:
                state, status = CHANGED, "Some lines: check the line used"
            if not exempt and c.outcome == CHECK:
                status += " (check remark)"
            items.append(SideItem(f"{group}|{p.number}|{p.night}|{c.period.name}|{c.operator}|{c.train}|{c.day}", group,
                                  f"{c.train}{' [' + c.operator + ']' if c.operator else ''} "
                                  f"{DAY_SHORT[c.day]} – {p.number}", state, status, rows_of(c),
                                  [x for x in (c.remark,) if x], len(items),
                                  where=tuple(dict.fromkeys(t for t in (*c.tips_a[:1], *c.tips_b[:1]) if t))))
    for train, why in res.skipped:
        items.append(SideItem(f"Skipped|{train}", "Not checked", train, SAME, why,
                              [SideRow(["Not checked", why, ""], "muted")], [], len(items)))
    look = ([stale] if stale else []) + res.look
    for n, why in enumerate([w for w in statement.warnings + res.warnings if w not in look], 1):    # (routine: listed)
        items.append(SideItem(f"Left out|{n}", "Not checked", "Section 4", SAME, why,
                              [SideRow(["Not checked", why, ""], "muted")], [], len(items)))
    return SideResult(f"Section 4 check: {os.path.basename(xml)}", ["Item", "Section 4", "Train"], items, look)


# --------------------------------------------------------------------------- associations
def associations(base: str, xml: str, vpt: str, log: Log) -> SideResult:
    """The associations check of Timing Tools (rstools.associations.engine.analyse): each change in TPS, RSID
    issue and split that needs a longer dwell is one item, with the association's trains, station and times."""
    from rstools.associations import engine
    from rstools.associations.find import AssociationsError
    from rstools.clock import clock
    try:
        trk, _ents, changes, _matched, rsid, dwells, got = engine.analyse(base, xml, vpt, log)
    except AssociationsError as exc:
        raise SideError(str(exc))
    states = {"New": ADDED, "Back": ADDED, "Removed": REMOVED, "Changed": CHANGED, "Renumbered": CHANGED,
              "Timing": CHANGED}
    items: List[SideItem] = []

    def rows_of(e, base_row=None) -> List[SideRow]:
        if e is None:
            b = base_row
            return [SideRow(["Kind", b.kind, ""], SAME), SideRow(["Station", b.loc, ""], SAME),
                    SideRow(["Through train", b.through, ""], SAME), SideRow(["Portion", b.portion, ""], SAME),
                    SideRow(["Days", b.part.days, ""], SAME), SideRow(["Tracker row", f"{b.tab} {b.part.row}", ""],
                                                                    "muted")]
        a = e.a
        return [SideRow(["Kind", a.kind, ""], SAME), SideRow(["Station", e.loc, got.names.get(a.tiploc, "")], SAME),
                SideRow(["Through train", a.through, clock(a.through_time)], SAME),
                SideRow(["Portion", a.portion, clock(a.portion_time)], SAME),
                SideRow(["Days", e.days_text, f"date indicator {a.date_ind}"], SAME),
                SideRow(["RSID", (e.ph.rsid if e.ph else "") or "-",
                         f"portions {e.th.portion if e.th else '-'} / {e.ph.portion if e.ph else '-'}"], SAME)]

    def label(e, b) -> str:
        return (f"{e.a.portion[:4]} / {e.a.through[:4]} at {e.loc}" if e is not None
                else f"{b.portion} / {b.through} at {b.loc}")
    for c in changes:
        items.append(SideItem(f"Change|{c.kind}|{c.tab}|{label(c.entry, c.base)}|{c.text}", f"Changes – {c.tab}",
                              label(c.entry, c.base), states[c.kind], c.kind + (f": {c.text}" if c.text else ""),
                              rows_of(c.entry, c.base), [c.text] if c.text else [], len(items),
                              where=(c.entry.a.tiploc,) if c.entry is not None else (c.base.loc,)))
    for i in rsid:
        name = i.text.split(":", 1)[0] if i.entry is not None else i.text
        items.append(SideItem(f"RSID|{i.tab}|{i.kind}|{i.text}", f"RSID issues – {i.tab}", name, ISSUE,
                              f"{i.kind}: {i.text.split(': ', 1)[-1]}", rows_of(i.entry) if i.entry else
                              [SideRow(["Issue", i.text, ""], SAME)], [i.text], len(items),
                              where=(i.entry.a.tiploc,) if i.entry is not None else ()))
    for e, need in dwells:
        items.append(SideItem(f"Dwell|{e.tab}|{label(e, None)}", f"Short dwells – {e.tab}", label(e, None), ISSUE,
                              f"{e.a.portion[:4]} needs a {need / 60:g} min dwell (TPS gives 1)", rows_of(e),
                              [], len(items), where=(e.a.tiploc,)))
    for n, line in enumerate(got.cross_check + trk.issues):
        group = "Cross-check" if n < len(got.cross_check) else "Tracker issues"
        items.append(SideItem(f"{group}|{line}", group, line.split(":", 1)[0], ISSUE, line.split(": ", 1)[-1],
                              [SideRow([group, line, ""], SAME)], [line], len(items)))
    return SideResult(f"Associations and RSIDs: {os.path.basename(xml)}", ["Item", "Timetable", "Detail"], items)


# --------------------------------------------------------------------------- berthing charts
def berthing_charts(old_path: str, new_path: str, log: Log) -> SideResult:
    """Two berthing charts, berth by berth (rstools.berthing.compare.diff, as the change report). Each berth with a
    difference is one item; its rows are its cells side by side - [column, older chart, newer chart] - with the
    changed, added and removed cells marked, and the berth's unchanged cells (state 'same') between them in column
    order, so a change is seen in context. Berths with no difference are not listed."""
    from rstools.berthing.compare import other_days
    from rstools.berthing.layout import read_chart
    from rstools.berthing.mapping import load as load_locations
    from rstools.fsutil import same_file
    if same_file(old_path, new_path):
        raise SideError("The two charts selected are the same file.")
    locations = load_locations()
    log(f"Reading {os.path.basename(old_path)} and {os.path.basename(new_path)}")
    old, new = _chart(read_chart, old_path, locations), _chart(read_chart, new_path, locations)
    wrong = other_days(old, new)
    if wrong:
        raise SideError(wrong)
    return _berth_result(old, new, f"{os.path.basename(old_path)} vs {os.path.basename(new_path)}",
                         ["Column", "Original chart", "Updated chart"], "No differences between the charts.")


def berthing_round(chart: str, original: Sequence[str], updated: Sequence[str], others: Sequence[str],
                   log: Log, maint: bool = False) -> SideResult:
    """'Add changes to a berthing chart' berth by berth: the chart filled from the original XML(s) against the
    chart filled from the updated XML(s) - the same filling and comparison as the chart that task saves."""
    from rstools.berthing.engine import round_layouts
    from rstools.berthing.xmlread import BerthingError
    try:
        _c, _x, before, after, warnings = round_layouts(chart, original, updated, others, log, maint=maint)
    except BerthingError as exc:
        raise SideError(str(exc))
    res = _berth_result(before, after, f"{os.path.basename(chart)}: "
                        f"{', '.join(map(os.path.basename, original))} vs {', '.join(map(os.path.basename, updated))}",
                        ["Column", "Original XML", "Updated XML"], "No differences between the two timetables.")
    res.warnings = list(warnings) + list(res.warnings)
    return res


def _berth_result(old, new, title: str, columns: List[str], none: str) -> SideResult:
    from rstools.berthing.compare import ADDED as B_ADDED, CHANGED as B_CHANGED, REMOVED as B_REMOVED, diff, same_cells
    from rstools.berthing.mapping import norm
    changes, _marked = diff(old, new)
    unchanged = same_cells(old, new)
    by_berth: Dict[tuple, list] = defaultdict(list)
    for c in changes:
        by_berth[(c.sheet, c.berth)].append(c)
    state_of = {B_CHANGED: CHANGED, B_ADDED: ADDED, B_REMOVED: REMOVED}
    items: List[SideItem] = []
    # chart order: by sheet, then by siding location (a sheet with several), then by berth
    for (sheet, berth), cs in sorted(by_berth.items(), key=lambda kv: (kv[0][0], kv[1][0].rank, kv[0][1])):
        kinds = {c.kind for c in cs}
        state = state_of[next(iter(kinds))] if len(kinds) == 1 else CHANGED
        rows = [(c.col, 1, SideRow([c.column or "-", c.old, c.new], state_of.get(c.kind, CHANGED))) for c in cs]
        rows += [(col, 0, SideRow([head, text, text], SAME))
                 for col, head, text in unchanged.get((norm(sheet), norm(berth)), [])]
        counts = Counter(c.kind for c in cs)
        status = f"{plural(len(cs), 'cell')}: " + ", ".join(f"{counts[k]} {k.lower()}" for k in (B_CHANGED, B_ADDED,
                                                                                              B_REMOVED) if counts[k])
        place = cs[0].section                                   # the location, on a sheet that has several
        items.append(SideItem(f"{sheet}|{berth}", f"{sheet} – {place}" if place else sheet, berth, state,
                              status, [r for _o, _k, r in sorted(rows, key=lambda t: (t[0], t[1]))],
                              [f"{c.column}: {c.kind.lower()} ({c.old or '-'} -> {c.new or '-'})" for c in cs],
                              len(items)))
    return SideResult(title, columns, items, [] if items else [none])


# --------------------------------------------------------------------------- unit reports
def unit_plans(xml_a: str, trent_a: str, xml_b: str, trent_b: str, log: Log,
               pack: Optional[dict] = None) -> SideResult:
    """Unit reports (washes and CETs, depot moves, captive units, fuel) of two plans, row by row, matched as in
    the unit report comparison: the reports, days, operators and fleets chosen on the Stats Pack tab."""
    from rstools.statspack.engine import PlanInputs, unit_report_list, load_plan
    old = load_plan(PlanInputs(xml_a, trent_a), log, xml_optional=True)
    new = load_plan(PlanInputs(xml_b, trent_b), log, xml_optional=True)
    opts = _pack_options(pack, set(old.trent.days()) & set(new.trent.days()))
    which = list((pack or {}).get("which") or ["washes", "cets", "depots", "captive", "fuel"])
    log("Following units in both plans...")
    old_reps, w_old = unit_report_list(old, opts, which, True)
    new_reps, w_new = unit_report_list(new, opts, which, True)
    return SideResult(f"Unit reports: {os.path.basename(trent_a)} vs {os.path.basename(trent_b)}",
                      ["Figure", "Original", "Updated"], _report_items(old_reps, new_reps),
                      [f"Original plan – {w}" for w in w_old] + [f"Updated plan – {w}" for w in w_new])


def capacity_plans(xml_a: str, trent_a: str, xml_b: str, trent_b: str, seats: dict, log: Log,
                   pack: Optional[dict] = None) -> SideResult:
    """The capacity report of two plans, row by row, for the group, corridor or journey (and time window, seating /
    standing choice) chosen on the Stats Pack tab - the same trains and figures as its 'compare two timetables'
    capacity report."""
    from rstools.statspack.engine import PlanInputs, StatsPackError, seats_list, load_plan, seats_group
    if not seats:
        raise SideError("Choose the capacity report's group, corridor or stations in Stats Pack first.")
    kind = seats.get("kind", "")
    try:
        group = seats_group(kind, seats.get("groups", {}).get(kind, ""), seats.get("corridor_dir", "both"),
                            tuple(seats.get("journey", ("", ""))))
    except StatsPackError as exc:
        raise SideError(str(exc))
    window = (seats.get("station", ""), seats.get("from", ""), seats.get("to", "")) if seats.get("window") else None
    direction = seats.get("direction", "both")
    if window and kind == "Station to station":
        window, direction = (seats.get("journey", ("", ""))[0], window[1], window[2]), "departing"
    old = load_plan(PlanInputs(xml_a, trent_a), log)
    new = load_plan(PlanInputs(xml_b, trent_b), log)
    opts = _pack_options(pack, set(old.trent.days()) & set(new.trent.days()))
    args = (bool(seats.get("week", True)), window, direction, lambda f, m: None, log,
            bool(seats.get("seating", True)), bool(seats.get("standing", True)))
    try:
        log("Counting capacity in both plans...")
        old_reps, _f0, w_old, _g0, _w0 = seats_list(old, opts, group, *args)
        new_reps, _f1, w_new, grp, _w1 = seats_list(new, opts, group, *args)
    except StatsPackError as exc:
        raise SideError(str(exc))
    return SideResult(f"Capacity ({grp.label}): {os.path.basename(trent_a)} vs {os.path.basename(trent_b)}",
                      ["Figure", "Original", "Updated"], _report_items(old_reps, new_reps),
                      [f"Original plan – {w}" for w in w_old] + [f"Updated plan – {w}" for w in w_new])


def _report_items(old_reps, new_reps, nkeys_of: Optional[Callable[[str], int]] = None) -> List[SideItem]:
    """Each row of each report of two plans, matched by its key columns as the report comparison does
    (rstools.statspack.report_compare; `nkeys_of(report name)` for reports it does not list), as one item with its
    figures side by side."""
    from rstools.statspack.report_compare import SKIP, SPEC, keyed_rows
    by_old = {r.name: r for r in old_reps}
    items: List[SideItem] = []
    for rep in new_reps:
        if rep.name == "Notes":
            continue
        base = by_old.get(rep.name)
        nkeys = nkeys_of(rep.name) if nkeys_of is not None else \
            SPEC.get(rep.name, (1, False))[0] + (1 if rep.name.endswith("by Fleet") and rep.headers[:1] == ["Day"]
                                                 else 0)
        nkeys = min(nkeys, len(rep.headers))
        a, b = keyed_rows(base.rows if base else [], nkeys), keyed_rows(rep.rows, nkeys)
        for k in list(b) + [k for k in a if k not in b]:
            ra, rb = a.get(k), b.get(k)
            rows, diff = [], []
            for i, head in enumerate(rep.headers):
                if head in SKIP and i >= nkeys:
                    continue
                va = ra[i] if ra is not None and i < len(ra) else None
                vb = rb[i] if rb is not None and i < len(rb) else None
                if va in (None, "") and vb in (None, ""):
                    continue
                st = ADDED if ra is None else REMOVED if rb is None else (SAME if va == vb else CHANGED)
                if st == CHANGED:
                    diff.append(head)
                rows.append(SideRow([head, "" if va is None else str(va), "" if vb is None else str(vb)], st))
            state = ADDED if ra is None else REMOVED if rb is None else (CHANGED if diff else SAME)
            status = {ADDED: "Only in the updated", REMOVED: "Only in the original", SAME: "No change"}.get(
                state, ", ".join(diff) + " changed")
            label = " / ".join(str(x) for x in k[:nkeys] if x not in (None, "")) or "(row)"
            items.append(SideItem(f"{rep.name}|{k}", rep.name, label, state, status, rows, [], len(items)))
    return items
