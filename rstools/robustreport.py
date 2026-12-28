"""The robustness checks' outputs (rstools.robust): for each check a Word report of the worst places, with what was
checked and how to read it, and a workbook of every row."""
from __future__ import annotations

import os
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from rstools.naming import agree, plural
from rstools.days import weekdays_text
from rstools.robust import (CAP, CHECK_TITLES, DISRUPTED_LATE, DISRUPTED_SHARE, FAIL, LEAST_DAYS, NINE_IN_TEN,
                            SOURCE_WORDS, TIGHT_OFTEN, WORST, Compared, Connection, Link, Query, Report, clock, mins,
                            ranked_connections, ranked_links, run_check)

TOP = 15
OFTEN = 0.1                 # a new plan row is listed when it would fail this share of days or more


def default_name(q: Query) -> str:
    from rstools.fsutil import safe_stem
    stem = os.path.splitext(os.path.basename(q.xmls[0]))[0] if q.xmls else "timetable"
    return safe_stem(f"{CHECK_TITLES[q.check]} – {stem}")


def _pct(v: Optional[float]):
    return "" if v is None else round(100 * v, 1)


def _num(v: Optional[float], places: int = 1):
    return "" if v is None else round(v, places)


_days = weekdays_text


def _rows(rows: List[list], width: int) -> List[list]:
    return rows or [["None identified"] + [""] * (width - 1)]


def what_was_checked(rep: Report) -> List[str]:
    q, runs = rep.query, rep.runs
    parts = [p for p in rep.parts if any(t.runs_on(d) for t in p.trains for d in runs.dates)] or rep.parts
    out = [f"Timetable that ran: {', '.join(os.path.basename(x) for x in q.xmls)} "
           f"({plural(len(parts), 'part')}: {'; '.join(p.label for p in parts)})."]
    if q.new_xmls:
        out.append(f"New timetable: {', '.join(os.path.basename(x) for x in q.new_xmls)} "
                   f"({plural(len(rep.new_parts), 'part')}: {'; '.join(p.label for p in rep.new_parts)}).")
    out.append(f"Days: {_days(q.weekdays)}" + (f"; operators {', '.join(q.operators)} only." if q.operators else "."))
    d1, d2 = rep.dates
    out.append(f"Real running: {SOURCE_WORDS[q.source]}, {d1:%d/%m/%Y} to {d2:%d/%m/%Y}: "
               f"{plural(len(runs.by), 'run')} matched to the timetable on {plural(len(runs.dates), 'day')}"
               + (f"; {plural(len(runs.disrupted), 'major-disruption day')} counted only, not measured"
                  if runs.disrupted else "") + ".")
    if q.tprs:
        out.append(f"Timetable Planning Rules: {', '.join(os.path.basename(x) for x in q.tprs)}.")
    return out


def how_to_read(check: str) -> List[str]:
    ordinary = (f"Only ordinary days are measured. On a major-disruption day ({round(100 * DISRUPTED_SHARE)}% or "
                f"more of the runs recorded arrived {DISRUPTED_LATE // 60} minutes late or more) Control swaps units "
                "and cancels trains, which makes margins look safer than they are, so those days are counted only. "
                "Even on ordinary days a swapped unit can hide a knock-on, so the margins here are, if anything, on "
                "the generous side.")
    nine = f"{round(100 * NINE_IN_TEN)}"
    if check == "turnarounds":
        return [
            "A turnaround here is two trains a unit diagram works one after the other at a place, the second "
            "leaving within 90 minutes: turning back (Turnaround) or going on as another train (Onward).",
            "A day counts as too late when the first train's real arrival plus the minimum turnaround is a minute "
            "or more after the second train's booked departure. The knock-on is how far after that departure the "
            "unit could be ready; how late the second train really left is shown beside it, as a late start can "
            "have other causes too.",
            f"Needed nine days in ten is the margin that would have worked on {nine}% of the days recorded: the "
            f"{nine}th percentile of the first train's arrival lateness, plus the minimum turnaround. Short by is "
            "how much more time than booked that needs.",
            f"Turnarounds with fewer than {plural(LEAST_DAYS, 'day')} recorded are in the workbook but not ranked.",
            ordinary]
    if check == "crew":
        return [
            "A changeover here is a crew leaving one train and joining another, from the crew prints read under "
            "Settings > Crew rules > Read crew prints...: a relief, a change of train or travelling as a passenger. "
            "The least time is the crew's own journey where the turn shows one: a taxi's or staff car's booked "
            "minutes, or for PASS the time from the train the crew must catch to the next train. Otherwise it is the "
            "walk between the two where the walking times list gives one, or, between platforms it does not list, the "
            "time the compendium allows; none on the same platform or where neither gives one (the crew may travel "
            "by train, taxi or staff car).",
            "A day counts as too late when the train left really arrived so late that, with the walk or journey, the "
            "crew could reach the next train a minute or more after its booked departure. The knock-on is how far "
            "after that departure; how late the next train really left is shown beside it, as a late start can have "
            "other causes too.",
            f"Needed nine days in ten is the {nine}th percentile of the arriving train's lateness, plus the walk or "
            "journey. After a tight turnaround names the place where the arriving train's unit turns round too late on "
            f"{round(100 * TIGHT_OFTEN)}% of days or more (the turnarounds check), so the two risks add up.",
            ordinary]
    if check == "connections":
        return [
            "The connections are booked ones: at each station in the interchange list, each arriving train's first "
            "departure on to each place it does not go itself, within the station's minimum connection time and "
            "longest wait, and not back the way it came. No connections policy is used.",
            "Made: the departure left at least a minute after the arrival plus the minimum connection time. "
            "Probably made: within a minute either way (HSP's times are to the minute). Held: the departure left "
            "late, close to when the connecting passengers could reach it, though it was there in time. Missed: "
            "the rest.",
            "Expected extra wait is the share missed times the wait for the next train on to the same place: a "
            "missed connection to an hourly train counts for more than one to a train every 15 minutes.",
            f"Needed nine days in ten is the {nine}th percentile of how much later the arrival was than the "
            "departure, plus the minimum connection time.",
            ordinary]
    if check == "platforms":
        return [
            "From Live's records of TRUST's reports (HSP has no platforms): the platform TRUST reported, else the "
            "timetable's. A terminating train's stay ends when its unit leaves again.",
            "An overstay is a stay a minute or more longer than booked. A train counts as held outside when it "
            "arrived at the same platform within three minutes of the train before leaving, having lost a minute or "
            "more since its last recorded point, and was due in before that train left; the minutes held are the "
            "smaller of the time it lost and how long before that train left it was due.",
            "Rows are by station and the hour of the booked arrival.",
            ordinary]
    return [
        f"Each run's estimated first-cause delay is its late start, less what its late inward unit explains, and "
        f"the minutes it lost on each section between two recorded points, each capped at {CAP // 60} minutes. The "
        "app cannot see the real first cause or who was responsible, so this estimate includes some knock-on "
        "delay, for example from following a late train.",
        "The replay puts each day's delays on the plan's trains in order of departure: a train starts late by its "
        "own delay or by what its inward unit or crew passes on (the minimum turnaround, or the walk or journey, "
        "allowed), loses what it lost that day on each section, and makes up time where its sections allowed it: "
        "as much as the fastest quarter of runs over that section ran early.",
        "Its accuracy comes first: the timetable that ran, replayed with its own days, against how it really ran. "
        "A new timetable's trains take the delays of the train they match in the timetable that ran (the same "
        "headcode, start and end at about the same time). They answer how the new plan would cope with last "
        "period's everyday knocks, not what would have happened.",
        "Crew reliefs come from the crew prints read under Settings > Crew rules > Read crew prints...; without "
        "them, only the units pass delay on.",
        ordinary]


# ------------------------------------------------------------------------------------------------------ turnarounds
LINK_HEAD = ["Part", "Days", "Place", "Units", "Arrives", "Booked arrival", "Leaves", "Booked departure", "Kind",
             "Booked gap (min)", "Minimum (min)", "Minimum from", "Days recorded", "Days too late", "Too late (%)",
             "Knock-on in all (min)", "Knock-on on a late day (min)", "Left late on average (min)",
             "Needed nine days in ten (min)", "Short by (min)"]


def link_row(x: Link, name: Callable[[str], str]) -> list:
    late_days = [s for s in x.samples if s[2] >= FAIL]
    left = [s[3] for s in x.samples if s[3] is not None]
    needed = x.needed
    return [x.part, _days(x.weekdays), name(x.loc), ", ".join(x.units), x.inbound.headcode, clock(x.arr),
            x.outbound.headcode, clock(x.dep), x.kind, _num(mins(x.gap)), _num(mins(x.least)), x.least_from,
            len(x.samples), len(late_days) if x.samples else "", _pct(x.fail_share),
            _num(mins(x.knock_total)) if x.samples else "",
            _num(mins(sum(s[2] for s in late_days) / len(late_days))) if late_days else "",
            _num(mins(sum(left) / len(left))) if left else "", _num(mins(needed)),
            _num(mins(max(0, needed - x.gap))) if needed is not None else ""]


COMPARE_HEAD = ["Status", "Part", "Place", "Arrives", "Booked arrival", "Leaves", "Booked departure",
                "Gap before (min)", "Gap now (min)", "Too late before (%)", "Too late now, estimated (%)",
                "Days measured"]
CONN_COMPARE_HEAD = ["Status", "Part", "Station", "Arrives", "Booked arrival", "Leaves", "Booked departure",
                     "Gap before (min)", "Gap now (min)", "Missed before (%)", "Missed now, estimated (%)",
                     "Days measured"]


def compare_row(c: Compared, name: Callable[[str], str]) -> list:
    w = c.what
    if isinstance(w, Link):
        where, a, b, ta, tb = name(w.loc), w.inbound.headcode, w.outbound.headcode, w.arr, w.dep
    else:
        where, a, b, ta, tb = w.station.name, w.a.headcode, w.b.headcode, w.arr, w.dep
    return [c.status, w.part, where, a, clock(ta), b, clock(tb), _num(mins(c.old_gap)), _num(mins(c.new_gap)),
            _pct(c.old_fail), _pct(c.new_fail), c.days or ""]


def _compare_listed(rep: Report) -> List[Compared]:
    """The new plan's rows worth reading: those that would fail OFTEN or more, and those it no longer has that
    failed that often."""
    rows = [c for c in rep.compared if (c.new_fail or 0) >= OFTEN or (c.status == "Gone" and (c.old_fail or 0)
                                                                       >= OFTEN)]
    order = {"Tighter": 0, "New": 1, "Same": 2, "Looser": 3, "Gone": 4}
    return sorted(rows, key=lambda c: (order.get(c.status, 5), -(c.new_fail or c.old_fail or 0)))


def _status_counts(rep: Report) -> str:
    counts: Dict[str, int] = defaultdict(int)
    for c in rep.compared:
        counts[c.status] += 1
    words = {"New": "new", "Tighter": "tighter", "Looser": "looser", "Same": "the same", "Gone": "no longer in it"}
    return "; ".join(f"{counts[k]:,} {v}" for k, v in words.items() if counts[k])


def turnaround_sections(rep: Report):
    from rstools.docexport import Section
    ranked = ranked_links(rep.links)
    worst = [x for x in ranked if x.fails][:WORST]
    secs = [Section("The turnarounds most often too late", LINK_HEAD,
                    _rows([link_row(x, rep.names) for x in worst], len(LINK_HEAD)),
                    note=f"{plural(len(worst), 'turnaround')} of the {len(ranked):,} with "
                         f"{plural(LEAST_DAYS, 'day')} or more recorded, the most often too late first.")]
    short = sorted((x for x in ranked if (x.needed or 0) > x.gap), key=lambda x: -((x.needed or 0) - x.gap))[:TOP]
    secs.append(Section("The turnarounds furthest short of nine days in ten", LINK_HEAD,
                        _rows([link_row(x, rep.names) for x in short], len(LINK_HEAD))))
    by_place: Dict[str, List[Link]] = defaultdict(list)
    for x in ranked:
        by_place[rep.names(x.loc)].append(x)
    places = sorted(by_place.items(), key=lambda kv: -sum(x.knock_total for x in kv[1]))[:TOP]
    secs.append(Section("Places with the most knock-on", ["Place", "Turnarounds measured", "Too late at least once",
                                                         "Knock-on in all (min)"],
                        _rows([[p, len(xs), sum(1 for x in xs if x.fails), _num(mins(sum(x.knock_total
                                                                                         for x in xs)))]
                               for p, xs in places], 4)))
    if rep.query.new_xmls:
        listed = _compare_listed(rep)[:WORST * 2]
        secs.append(Section("The new timetable's turnarounds", COMPARE_HEAD,
                            _rows([compare_row(c, rep.names) for c in listed], len(COMPARE_HEAD)),
                            note=f"Turnarounds in the new timetable: {_status_counts(rep)}. Listed: those that "
                                 f"would have been too late on {round(100 * OFTEN)}% of the days measured or more, "
                                 "and those no longer in it that were."))
    return secs


# ------------------------------------------------------------------------------------------------------ crew
CREW_HEAD = ["Days", "Place", "Turns", "Leaves train", "Booked arrival", "Joins train", "Booked departure",
             "Booked gap (min)", "Walk or journey (min)", "Walk or journey", "Days recorded", "Days too late",
             "Too late (%)", "Knock-on in all (min)", "Knock-on on a late day (min)", "Left late on average (min)",
             "Needed nine days in ten (min)", "Short by (min)", "After a tight turnaround at"]


def crew_row(x: Link, name: Callable[[str], str]) -> list:
    row = link_row(x, name)
    turns = ", ".join(x.units)
    # link_row: Part, Days, Place, Units, Arrives, Booked arrival, Leaves, Booked departure, Kind, Booked gap,
    # Minimum, Minimum from, then the measures
    return [row[1], row[2], turns, row[4], row[5], row[6], row[7], row[9], row[10], row[11]] + row[12:] + \
        [name(x.after) if x.after else ""]


def crew_sections(rep: Report):
    from rstools.docexport import Section
    ranked = ranked_links(rep.links)
    worst = [x for x in ranked if x.fails][:WORST]
    secs = [Section("The crew changeovers most often too late", CREW_HEAD,
                    _rows([crew_row(x, rep.names) for x in worst], len(CREW_HEAD)),
                    note=f"{plural(len(worst), 'changeover')} of the {len(ranked):,} with "
                         f"{plural(LEAST_DAYS, 'day')} or more recorded, the most often too late first.")]
    short = sorted((x for x in ranked if (x.needed or 0) > x.gap), key=lambda x: -((x.needed or 0) - x.gap))[:TOP]
    secs.append(Section("The changeovers furthest short of nine days in ten", CREW_HEAD,
                        _rows([crew_row(x, rep.names) for x in short], len(CREW_HEAD))))
    after = [x for x in ranked if x.after and x.fails][:TOP]
    if after:
        secs.append(Section("Changeovers after a tight unit turnaround", CREW_HEAD,
                            _rows([crew_row(x, rep.names) for x in after], len(CREW_HEAD)),
                            note="The arriving train's unit turns round too late often, so a late crew and a late "
                                 "unit come together here."))
    if rep.query.new_xmls:
        listed = _compare_listed(rep)[:WORST * 2]
        secs.append(Section("The new timetable's changeovers", COMPARE_HEAD,
                            _rows([compare_row(c, rep.names) for c in listed], len(COMPARE_HEAD)),
                            note=f"Changeovers in the new timetable: {_status_counts(rep)}. Listed: those that "
                                 f"would have been too late on {round(100 * OFTEN)}% of the days measured or more, "
                                 "and those no longer in it that were."))
    return secs


# ------------------------------------------------------------------------------------------------------ connections
CONN_HEAD = ["Part", "Days", "Station", "Arrives", "From", "Booked arrival", "Leaves", "To", "Booked departure",
             "Booked gap (min)", "Minimum connection (min)", "Days recorded", "Made (%)", "Probably made (%)",
             "Held (%)", "Missed (%)", "Next train after (min)", "Expected extra wait (min)",
             "Needed nine days in ten (min)"]


def conn_row(c: Connection, name: Callable[[str], str]) -> list:
    return [c.part, _days(c.weekdays), c.station.name, c.a.headcode, name(c.a.origin), clock(c.arr), c.b.headcode,
            name(c.b.dest), clock(c.dep), _num(mins(c.gap)), _num(mins(c.station.mct)), len(c.samples),
            _pct(c.share("made")), _pct(c.share("probably")), _pct(c.share("held")), _pct(c.share("missed")),
            _num(mins(c.next_gap)) if c.next_gap is not None else "None within 2 hours",
            _num(c.extra_wait, 2), _num(mins(c.needed))]


def connection_sections(rep: Report):
    from rstools.docexport import Section
    ranked = ranked_connections(rep.connections)
    worst = [c for c in ranked if c.share("missed")][:WORST]
    secs = [Section("The connections passengers lose most time on", CONN_HEAD,
                    _rows([conn_row(c, rep.names) for c in worst], len(CONN_HEAD)),
                    note=f"{plural(len(worst), 'connection')} of the {len(ranked):,} with "
                         f"{plural(LEAST_DAYS, 'day')} or more recorded, by expected extra wait.")]
    by_station: Dict[str, List[Connection]] = defaultdict(list)
    for c in ranked:
        by_station[c.station.name].append(c)
    rows = []
    for st in rep.stations:
        cs = by_station.get(st.name, [])
        samples = [s for c in cs for s in c.samples]
        missed = sum(1 for c in cs for s in c.samples if c.outcome(s) == "missed")
        rows.append([st.name, st.crs, _num(mins(st.mct)), sum(1 for c in rep.connections if c.station is st),
                     len(cs), len(samples), _pct(missed / len(samples)) if samples else "",
                     _num(sum(c.extra_wait or 0 for c in cs), 1)])
    secs.append(Section("By station", ["Station", "CRS", "Minimum connection (min)", "Connections booked",
                                       "Measured", "Connections recorded", "Missed (%)",
                                       "Expected extra wait in all (min)"], _rows(rows, 8)))
    if rep.query.new_xmls:
        listed = _compare_listed(rep)[:WORST * 2]
        secs.append(Section("The new timetable's connections", CONN_COMPARE_HEAD,
                            _rows([compare_row(c, rep.names) for c in listed], len(CONN_COMPARE_HEAD)),
                            note=f"Connections in the new timetable: {_status_counts(rep)}. Listed: those that "
                                 f"would have been missed on {round(100 * OFTEN)}% of the days measured or more, "
                                 "and those it breaks that were."))
    return secs


# ------------------------------------------------------------------------------------------------------ platforms
PLATFORM_HEAD = ["Station", "Hour", "Stays recorded", "Overstays", "Overstay in all (min)", "Trains held outside",
                 "Held in all (min)", "Platforms (min held)"]
PAIR_HEAD = ["Station", "Platform", "First train", "Booked to leave", "Then", "Booked to arrive", "Days held",
             "Held on average (min)", "First train over its booked stay on average (min)"]
RISK_HEAD = ["Part", "Station", "Platform", "First train", "Booked to leave", "Then", "Booked to arrive",
             "Booked gap (min)", "First train's usual overstay (min)", "Days measured"]


def _station_name(rep: Report, crs: str) -> str:
    """A station's name by its CRS: that of the first stop there (worked out once a report, 5.0.75: every row
    looked through the trains again)."""
    names = rep.__dict__.get("_by_crs")
    if names is None:
        firsts: Dict[str, str] = {}
        for p in rep.parts:
            for t in p.trains:
                for s in t.stops:
                    if s.crs and s.crs not in firsts:
                        firsts[s.crs] = s.loc
        names = rep.__dict__["_by_crs"] = firsts
    return rep.names(names[crs]) if crs in names else crs


def platform_row(rep: Report, r) -> list:
    plats = ", ".join(f"{p} ({m:.0f})" for p, m in sorted(r.platforms.items(), key=lambda kv: -kv[1])[:4])
    return [_station_name(rep, r.crs), f"{r.hour:02d}:00", r.stays, r.overstays, _num(r.over_minutes),
            r.held, _num(r.held_minutes), plats]


def pair_rows(rep: Report) -> List[list]:
    got: Dict[Tuple[str, str, str, str], list] = defaultdict(list)
    for h in rep.held:
        got[(h.then.crs, h.then.plat, h.first.train.key, h.then.train.key)].append(h)
    rows = []
    for (crs, plat, _a, _b), hs in sorted(got.items(), key=lambda kv: (-len(kv[1]), -sum(h.minutes for h in kv[1]))):
        f, t = hs[0].first, hs[0].then
        rows.append([_station_name(rep, crs), plat, f.train.headcode + (f" (as {f.out.headcode})" if f.out else ""),
                     clock(f.booked_dep), t.train.headcode, clock(t.booked_arr), len(hs),
                     _num(sum(h.minutes for h in hs) / len(hs)), _num(sum(h.first.over for h in hs) / len(hs) / 60)])
    return rows


def risk_row(rep: Report, r) -> list:
    return [r.part, _station_name(rep, r.crs), r.plat, r.first.headcode, clock(r.leave), r.then.headcode,
            clock(r.arrive), _num(mins(r.gap)), _num(mins(r.usual_over)), r.days]


def platform_sections(rep: Report):
    from rstools.docexport import Section
    busy = [r for r in rep.platforms if r.held or r.overstays][:WORST]
    secs = [Section("Where trains wait outside", PLATFORM_HEAD,
                    _rows([platform_row(rep, r) for r in busy], len(PLATFORM_HEAD)),
                    note="By station and hour, the most minutes held outside first."),
            Section("The pairs held most often", PAIR_HEAD, _rows(pair_rows(rep)[:WORST], len(PAIR_HEAD)))]
    if rep.query.new_xmls:
        secs.append(Section("The new timetable's tight platforms", RISK_HEAD,
                            _rows([risk_row(rep, r) for r in rep.risks[:WORST * 2]], len(RISK_HEAD)),
                            note="Platforms the new timetable books again sooner after a train leaves than that "
                                 "train's match in the timetable that ran overstays there three days in four."))
    return secs


# ------------------------------------------------------------------------------------------------------ replay
TRAIN_HEAD = ["Train", "Part", "Days", "Departs", "From", "To", "Days replayed", "Average late at the end (min)",
              "Days 5 minutes late or more", "Passed on by its unit, on average (min)",
              "Passed on by its crew, on average (min)"]
ROUTE_HEAD = ["From", "To", "Trains", "Runs replayed", "Average late at the end (min)",
              "5 minutes late or more (%)"]


def _by_train(results) -> Dict[str, list]:
    got: Dict[str, list] = defaultdict(list)
    for res in results:
        for r in res.runs:
            got[r.train.key].append(r)
    return got


def train_rows(results, name: Callable[[str], str]) -> List[list]:
    rows = []
    for rs in _by_train(results).values():
        t = rs[0].train
        rows.append(([t.headcode, t.part, _days(t.weekdays), clock(t.dep), name(t.origin), name(t.dest), len(rs),
                      _num(mins(sum(r.late for r in rs) / len(rs))), sum(1 for r in rs if r.late >= 300),
                      _num(mins(sum(r.from_unit for r in rs) / len(rs))),
                      _num(mins(sum(r.from_crew for r in rs) / len(rs)))], sum(r.late for r in rs) / len(rs)))
    rows.sort(key=lambda x: -x[1])
    return [r for r, _v in rows]


def route_rows(results, name: Callable[[str], str]) -> Dict[Tuple[str, str], list]:
    got: Dict[Tuple[str, str], list] = defaultdict(list)
    for res in results:
        for r in res.runs:
            got[(name(r.train.origin), name(r.train.dest))].append(r)
    return {k: [k[0], k[1], len({r.train.key for r in rs}), len(rs), _num(mins(sum(r.late for r in rs) / len(rs))),
                _pct(sum(1 for r in rs if r.late >= 300) / len(rs))] for k, rs in got.items()}


def passed_rows(results, links: Sequence[Link], name: Callable[[str], str]) -> List[list]:
    by_key = {x.timed: x for x in links}
    total: Dict[Tuple[str, str, str, int, int], float] = defaultdict(float)
    for res in results:
        for k, v in res.passed.items():
            total[k] += v
    rows = []
    for k, v in sorted(total.items(), key=lambda kv: -kv[1]):
        x = by_key.get(k)
        if x is not None:
            rows.append([name(x.loc), x.inbound.headcode, clock(x.arr), x.outbound.headcode, clock(x.dep),
                         _num(mins(x.gap)), _num(mins(x.least)), _num(v)])
    return rows


PASSED_HEAD = ["Place", "Arrives", "Booked arrival", "Leaves", "Booked departure", "Booked gap (min)",
               "Minimum (min)", "Passed on in all (min)"]


def accuracy_paras(rep: Report) -> List[str]:
    f = rep.fit
    if f is None or not f.pairs:
        return ["The replay could not be checked: no run of the timetable that ran was recorded at its last place "
                "on an ordinary day."]
    return [f"The timetable that ran, replayed with its own {plural(len(rep.runs.ordinary), 'ordinary day')}, "
            f"against how it really ran at each train's last place ({plural(f.pairs, 'run')}): "
            f"{_pct(f.within3)}% within 3 minutes; half within {_num(f.median_off)} "
            f"{'minute' if f.median_off == 1 else 'minutes'}; on average {_num(f.replay_mean, 2)} minutes late "
            f"replayed against {_num(f.real_mean, 2)} really.",
            "This uses the same days the delays came from, so it checks how the delays are carried through the "
            "plan, not how well they foretell another period."]


def replay_sections(rep: Report):
    from rstools.docexport import Section
    secs = [Section("How well the replay matches real running", [], [], paras=accuracy_paras(rep))]
    crews = (f"Crew reliefs carried through: {plural(rep.crews, 'relief')} matched from the crew prints' "
             f"{plural(rep.crew_rows, 'row')}." if rep.crew_rows else
             "Crew reliefs were not carried through: no crew prints have been read (Settings > Crew rules > Read crew "
             "prints...).")
    capped = f" {plural(rep.capped, 'delay')} over {CAP // 60} minutes {agree(rep.capped, 'was', 'were')} capped."
    secs.append(Section("What was replayed", [], [], paras=[crews + (capped if rep.capped else "")]))
    plans = [("The timetable that ran", rep.own)] + ([("The new timetable", rep.new)] if rep.new else [])
    for title, results in plans:
        results = [r for r in results if r.runs]
        if not results:
            continue
        unmatched = sum(r.unmatched for r in results)
        note = (f" {plural(unmatched, 'train')} had no match in the timetable that ran, so take only what others "
                "pass on." if unmatched and title != plans[0][0] else "")
        secs.append(Section(f"{title}: the trains that suffer most", TRAIN_HEAD,
                            _rows(train_rows(results, rep.names)[:WORST], len(TRAIN_HEAD)),
                            note="By average lateness at the end of the replay." + note))
        routes = sorted(route_rows(results, rep.names).values(), key=lambda r: -(r[4] or 0))[:TOP]
        secs.append(Section(f"{title}: routes", ROUTE_HEAD, _rows(routes, len(ROUTE_HEAD))))
        links = rep.all_links if title == plans[0][0] else rep.new_links
        secs.append(Section(f"{title}: turnarounds that pass on most delay", PASSED_HEAD,
                            _rows(passed_rows(results, links, rep.names)[:TOP], len(PASSED_HEAD))))
        crew: Dict[str, float] = defaultdict(float)
        for res in results:
            for k, v in res.crew_passed.items():
                crew[k] += v
        if crew:
            secs.append(Section(f"{title}: crew reliefs that pass on most delay",
                                ["Turn and relief", "Passed on in all (min)"],
                                [[k, _num(v)] for k, v in sorted(crew.items(), key=lambda kv: -kv[1])[:TOP]]))
    if rep.new:
        old = route_rows(rep.own, rep.names)
        new = route_rows(rep.new, rep.names)
        rows = []
        for route in sorted(set(old) | set(new)):
            a, b = old.get(route), new.get(route)
            av, bv = (a[4] if a else None), (b[4] if b else None)
            change = round(bv - av, 1) if isinstance(av, float) and isinstance(bv, float) else ""
            rows.append([route[0], route[1], av if av is not None else "", bv if bv is not None else "", change])
        rows.sort(key=lambda r: -(r[4] if isinstance(r[4], float) else 0))
        secs.append(Section("Routes: the timetable that ran against the new one",
                            ["From", "To", "Before: average late (min)", "New: average late (min)", "Change (min)"],
                            _rows(rows[:WORST], 5), note="The routes whose replayed lateness grows most first."))
    return secs


SECTIONS = {"turnarounds": turnaround_sections, "connections": connection_sections, "platforms": platform_sections,
            "replay": replay_sections, "crew": crew_sections}


def doc_sections(rep: Report):
    from rstools.docexport import Section
    secs = [Section("What was checked", [], [], paras=what_was_checked(rep)),
            Section("How to read this report", [], [], paras=how_to_read(rep.query.check))]
    secs += SECTIONS[rep.query.check](rep)
    if rep.notes:
        secs.append(Section("Notes", [], [], paras=list(rep.notes)))
    return secs


def workbook_sheets(rep: Report):
    """(sheet title, Section, column widths) for every row the check found."""
    from rstools.docexport import Section
    check, name = rep.query.check, rep.names
    out = []
    if check == "turnarounds":
        out.append(("All Turnarounds", Section("Every turnaround, the most often too late first", LINK_HEAD,
                                               [link_row(x, name) for x in ranked_links(rep.links)]
                                               + [link_row(x, name) for x in rep.links if len(x.samples) < LEAST_DAYS]),
                    [18, 10, 20, 12, 8, 8, 8, 8, 10]))
    elif check == "crew":
        out.append(("All Changeovers", Section("Every crew changeover, the most often too late first", CREW_HEAD,
                                               [crew_row(x, name) for x in ranked_links(rep.links)]
                                               + [crew_row(x, name) for x in rep.links if len(x.samples) < LEAST_DAYS]),
                    [10, 20, 18, 8, 8, 8, 8]))
    elif check == "connections":
        ranked = ranked_connections(rep.connections)
        out.append(("All Connections", Section("Every booked connection, measured ones first", CONN_HEAD,
                                               [conn_row(c, name) for c in ranked]
                                               + [conn_row(c, name) for c in rep.connections
                                                  if len(c.samples) < LEAST_DAYS]),
                    [18, 10, 18, 8, 18, 8, 8, 18, 8]))
        out.append(("Interchange List", Section("The interchange list (robustness_rules in the data folder)",
                                                ["Station", "CRS", "Minimum connection (min)", "Longest wait (min)",
                                                 "Source", "Confirmed"],
                                                [[s.name, s.crs, _num(mins(s.mct)), _num(mins(s.wait)), s.source,
                                                  "Yes" if s.confirmed else ""] for s in rep.stations]),
                    [24, 8, 12, 12, 40]))
    elif check == "platforms":
        out.append(("By Station and Hour", Section("Platform use by station and hour", PLATFORM_HEAD,
                                                   [platform_row(rep, r) for r in rep.platforms]), [24, 8]))
        out.append(("Held Pairs", Section("Trains held outside, by pair", PAIR_HEAD, pair_rows(rep)), [24, 8, 14]))
    else:
        plans = [("Ran", rep.own)] + ([("New", rep.new)] if rep.new else [])
        for short, results in plans:
            results = [r for r in results if r.runs]
            out.append((f"{short} – Trains", Section("Every train replayed, the latest first", TRAIN_HEAD,
                                                    train_rows(results, name)), [8, 18, 10, 8, 20, 20]))
            out.append((f"{short} – Routes", Section("Every route", ROUTE_HEAD,
                                                    sorted(route_rows(results, name).values(),
                                                           key=lambda r: -(r[4] or 0))), [24, 24]))
    if rep.query.new_xmls and check in ("turnarounds", "connections", "crew"):
        head = CONN_COMPARE_HEAD if check == "connections" else COMPARE_HEAD
        out.append(("New Timetable", Section("The new timetable against the one that ran", head,
                                             [compare_row(c, name) for c in rep.compared]), [10, 18, 20]))
    if rep.query.new_xmls and check == "platforms":
        out.append(("New Timetable", Section("The new timetable's tight platforms", RISK_HEAD,
                                             [risk_row(rep, r) for r in rep.risks]), [18, 24]))
    paras = what_was_checked(rep) + how_to_read(check) + list(rep.notes)
    if check == "replay":
        paras = accuracy_paras(rep) + paras
    out.append(("Notes", Section("Notes", ["Note"], [[p] for p in paras]), [120]))
    return out


def write_workbook(path: str, rep: Report) -> str:
    from rstools.fsutil import clean_cell
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    wb = new_workbook()
    sheets = workbook_sheets(rep)
    for title, sec, widths in sheets:
        cols = widths + [12] * (len(sec.headers) - len(widths))
        add_sheet(wb, title, sec.headers, [[clean_cell(c) for c in r] for r in _rows(sec.rows, len(sec.headers))],
                  cols, heading=sec.title, note=sec.note)
    from rstools import summarysheet
    summarysheet.add(wb, "What was checked", what_was_checked(rep))
    save(wb, path, sheets[0][1].title, [s for _t, s, _w in sheets])
    return path


def _measured(measured: int, late: int, days: str) -> str:
    """'12 measured on 20 ordinary days, 3 too late at least once'; 'none measured' when there was no running."""
    if not measured:
        return "none measured"
    return f"{measured:,} measured{days}, {late or 'none'} too late at least once"


def summary(rep: Report) -> str:
    check = rep.query.check
    days = f" on {plural(len(rep.runs.ordinary), 'ordinary day')}"
    if check == "turnarounds":
        ranked = ranked_links(rep.links)
        late = sum(1 for x in ranked if x.fails)
        return (f"{plural(len(rep.links), 'turnaround')}; {_measured(len(ranked), late, days)}."
                + (f" New timetable: {_status_counts(rep)}." if rep.compared else ""))
    if check == "crew":
        ranked = ranked_links(rep.links)
        late = sum(1 for x in ranked if x.fails)
        return (f"{plural(len(rep.links), 'crew changeover')}; {_measured(len(ranked), late, days)}."
                + (f" New timetable: {_status_counts(rep)}." if rep.compared else ""))
    if check == "connections":
        conns = ranked_connections(rep.connections)
        missed = sum(1 for c in conns if c.share("missed"))
        return (f"{plural(len(rep.connections), 'booked connection')} at {plural(len(rep.stations), 'station')}; "
                f"{len(conns):,} measured{days}, {missed:,} missed at least once."
                + (f" New timetable: {_status_counts(rep)}." if rep.compared else ""))
    if check == "platforms":
        over = sum(1 for s in rep.stays if s.over >= 60)
        return (f"{plural(len(rep.stays), 'platform stay')} recorded{days}; {plural(over, 'overstay')}; "
                f"{plural(len(rep.held), 'train')} held outside."
                + (f" New timetable: {plural(len(rep.risks), 'tight platform')}."
                                    if rep.query.new_xmls else ""))
    f = rep.fit
    return (f"Replayed {plural(len(rep.runs.ordinary), 'ordinary day')}"
            + (f"; {_pct(f.within3)}% of runs within 3 minutes of how they really ran" if f and f.pairs else "")
            + "." + (" The new timetable replayed too." if rep.new else ""))


def look(rep: Report) -> List[str]:
    """What needs looking at first in the check's result: that nothing was measured, and why."""
    check = rep.query.check
    had: Any = {"turnarounds": rep.links, "crew": rep.links, "connections": rep.connections,
                "platforms": rep.stays}.get(check)
    if not rep.runs.by:
        return ["Nothing was measured: no real running was found for these trains and dates."]
    if check != "replay" and not had:
        what = {"turnarounds": "turnarounds", "crew": "crew changeovers", "connections": "booked connections",
                "platforms": "platform stays"}[check]
        return [f"Nothing was measured: no {what} were found."]
    if check in ("turnarounds", "crew") and not ranked_links(rep.links) or (
            check == "connections" and not ranked_connections(rep.connections)):
        return ["Nothing was measured: too few runs were recorded on ordinary days."]
    if check == "replay" and not rep.runs.ordinary:
        return ["Nothing was replayed: there was no ordinary day of real running."]
    return []


@dataclass
class Done:
    path: str
    workbook: str
    report: Report
    summary: str
    look: List[str] = field(default_factory=list)       # what needs looking at first (nothing measured)


def run(q: Query, out_dir: str, name: str = "", key: str = "", log=lambda m: None, progress=lambda f, m: None,
        stop: Callable[[], bool] = lambda: False, opener=None, where: Optional[str] = None) -> Done:
    """Run a robustness check and write its Word report and workbook (new files, never over others)."""
    from rstools import cancel
    from rstools.docexport import write_docx
    from rstools.fsutil import output_folder, unique_stem
    rep = run_check(q, key, log, progress, stop, opener, where)
    first = look(rep)
    for text in first:
        log("Warning: " + text)
        if rep.runs.by:                                 # (with no running at all, the report's notes say so already)
            rep.notes.append(text)
    progress(0.95, "Writing the report...")
    folder = output_folder(out_dir)
    stem = unique_stem(folder, name or default_name(q), (".docx", ".xlsx"))
    path = os.path.join(folder, stem + ".docx")
    write_docx(path, CHECK_TITLES[q.check], doc_sections(rep))
    with cancel.finishing():                # (the report is saved: a Stop now would leave it without its workbook)
        book = write_workbook(os.path.join(folder, stem + ".xlsx"), rep)
    return Done(path, book, rep, summary(rep), first)
