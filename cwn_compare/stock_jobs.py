"""The Stock Tools tab's work, run on a helper thread, and the wording of its results. No window code: each job takes
the tab's queue `q` and puts its messages there, `(kind, ...)`, for the window to show (`stock_tab` reads them):
'prog' (fraction, text), 'log' (text), 'error' (text), and a result kind for each job."""
from __future__ import annotations

import os
from typing import TYPE_CHECKING, Callable, List, Optional, Sequence

from rstools import errorlog
from rstools.naming import plural

from .loader import LoadError
from .options import Options, colour_name
from .stock_specs import OWN_TABS

if TYPE_CHECKING:                      # the berthing engine itself is imported only when a task runs
    from rstools.berthing.engine import Result


def _log(q) -> Callable[[str], None]:
    return lambda m: q.put(("log", m))


def _prog(q) -> Callable[[float, str], None]:
    return lambda f, m: q.put(("prog", f, m))


# ------------------------------------------------------------------ runs
def compare(o: Options, q) -> None:
    """Compare two CWNs, or add a round to a comparison: 'done' (the engine's result)."""
    from .engine import RunError, run         # loaded on first use: the window opens faster
    try:
        res = run(o, progress=_prog(q), log=_log(q))
        q.put(("done", res))
    except (RunError, LoadError) as exc:
        q.put(("error", str(exc)))
    except Exception as exc:
        q.put(("error", errorlog.describe(exc)))


def reorder(o: Options, q) -> None:
    """Put each train's day variants in order: 'reorder_done'."""
    from .reorder import MergeRules, ReorderError, reorder_cwn
    try:
        res = reorder_cwn(o.original, o.output_dir, o.output_name, o.variant_order == "time",
                          log=_log(q), merge=o.merge_variants,
                          rules=MergeRules(o.merge_diagrams, o.merge_berths,
                                           o.merge_berths and o.merge_berth_diagrams),
                          progress=_prog(q))
        q.put(("reorder_done", res))
    except (ReorderError, LoadError) as exc:
        q.put(("error", str(exc)))
    except Exception as exc:
        q.put(("error", errorlog.describe(exc)))


def station_books(o: Options, entries: list, merge: List[str], others: Optional[List[str]], q) -> None:
    """One station working book ('book_done') or several ('books_done'). With one entry, `o` takes its station."""
    from rstools.stationbook import StationBookError, make_book, make_books
    earlier = o.book_earlier if o.book_compare else ""
    try:
        if len(entries) > 1:
            results = make_books(o.original, entries, o.output_dir, "", o.book_timetable,
                                 o.book_services, o.book_days, log=_log(q),
                                 progress=_prog(q), merge_xml=merge,
                                 book_operator=o.book_group, other_operators=others,
                                 cell_notes=o.book_notes, earlier=earlier, colour=o.colour)
            q.put(("books_done", results))
            return
        if entries:
            o.book_station, o.book_platforms = entries[0]
        path, warnings, summary = make_book(
            o.original, o.book_station, o.output_dir, o.output_name, "", o.book_timetable,
            o.book_services, o.book_label, o.book_platforms, o.book_days,
            log=_log(q), progress=_prog(q),
            merge_xml=merge, book_operator=o.book_group, other_operators=others,
            cell_notes=o.book_notes, earlier=earlier, colour=o.colour)
        q.put(("book_done", path, warnings, summary))
    except StationBookError as exc:
        q.put(("error", str(exc)))
    except Exception as exc:
        q.put(("error", errorlog.describe(exc)))


def _split(text: str) -> List[str]:
    return [p.strip() for p in text.split(";") if p.strip()]


def _made_chart(files: List[str], o: Options, others: List[str], log, prog) -> Result:
    """A berthing chart made from the XML: one chart, or one for each date-split part."""
    from rstools.berthing import engine
    op = o.berth_operator
    xml = [p for p in files[:2] if p]

    def chart(part: str = "") -> engine.Result:
        return engine.generate(xml, files[2] if op == "SNGX" else "",
                               o.output_dir, o.output_name, o.berth_issue, log, counts=o.berth_counts,
                               progress=prog, operator=op, leave_out=o.berth_leave_out.get(op, []),
                               add=o.berth_add.get(op, []), others=others,
                               show_notes=o.berth_notes, summary=o.berth_summary, next_day=o.berth_next,
                               split_dates=o.berth_split, split_names=_split_names(o),
                               activity_colours=_activity_colours(o) if o.berth_mark_acts else None,
                               split_colours=_split_colours(o), split_all=o.berth_split_all,
                               rule_files=o.berth_rule_files,
                               rule_colours=_rule_colours(o) if o.berth_mark_rules else None,
                               short_weeks=o.berth_short_weeks, part=part,
                               cell_notes=o.berth_cell_notes, only_changed=o.berth_only_changed,
                               calendar=o.berth_calendar, colour_key=o.berth_colour_key,
                               maint=o.berth_maint, rows=o.berth_box_rows,
                               depots_done=o.berth_depots_done)
    return (engine.each_part(xml, chart, op, log, o.berth_short_weeks,
                             files[2] if op == "SNGX" else "") if o.berth_split_files
            else chart())


def _dated_chart(files: List[str], o: Options, others: List[str], log, prog) -> Result:
    """A berthing chart for a period's dates (raises the dated chart's own errors)."""
    from rstools.berthing import dated
    from cwn_compare.stock_state import period_dates
    op = o.berth_operator
    first, last = period_dates(o.berth_period)
    return dated.generate(_split(files[0]), first, last, files[1] if op == "SNGX" else "",
                          o.output_dir, o.output_name, o.berth_issue, log, counts=o.berth_counts,
                          progress=prog, operator=op, leave_out=o.berth_leave_out.get(op, []),
                          add=o.berth_add.get(op, []), show_notes=o.berth_notes,
                          sheets=o.berth_period_sheets, cell_notes=o.berth_cell_notes,
                          others=others, summary=o.berth_summary, rule_files=o.berth_rule_files,
                          activity_colours=_activity_colours(o) if o.berth_mark_acts else None,
                          rule_colours=_rule_colours(o) if o.berth_mark_rules else None,
                          maint=o.berth_maint, rows=o.berth_box_rows,
                          depots_done=o.berth_depots_done)


def _own_tabs_cwn(files: List[str], o: Options, log, prog) -> Result:
    """A CWN's own tabs split by the XML's date splits (the periods' Own tabs layout)."""
    from rstools.berthing import engine
    from rstools.datesplit import load_names
    from .datesplit import split_cwn
    done = split_cwn(files[0], [p for p in (files[2], files[4]) if p], o.output_dir, o.output_name, o.colour,
                     load_names(), log, prog, o.berth_short_weeks, o.berth_split_files,
                     calendar=o.berth_calendar, only_changed=o.berth_only_changed)
    notes = list(done.get("notes", []))
    return engine.Result(done["path"], "", done["summary"], done["warnings"] + notes, notes,
                         [] if done["path"] else [done["summary"]])


def _next_day_list(files: List[str], o: Options, log, prog) -> Result:
    """The next-day workings list: one, or one for each date-split part."""
    from rstools.berthing import engine
    xml = [p for p in files[:2] if p]

    def listed(part: str = "") -> engine.Result:
        return engine.next_day_list(xml, o.output_dir, o.output_name, o.berth_next,
                                    o.berth_split, _split_names(o), log, prog, o.berth_rule_files,
                                    short_weeks=o.berth_short_weeks, part=part,
                                    operators=o.next_operators, cell_notes=o.berth_cell_notes)
    return (engine.each_part(xml, listed, "", log, o.berth_short_weeks) if o.berth_split_files
            else listed())


def _periods_cwn(files: List[str], o: Options, log, prog) -> Result:
    """CWNs combined by timetable period (other CWNs, or the Attune XML's parts)."""
    from rstools.berthing import engine
    from .periods import combine
    t = o.cwn_tools
    if t.get("layout") == OWN_TABS:
        return _own_tabs_cwn(files, o, log, prog)
    later, vpts = _split(files[1]), _split(files[3])
    names = [n.strip() for n in str(t.get("names", "")).split(";")]
    many = bool(later)
    done = combine(files[0], later, names, str(t.get("layout", "merged")), bool(t.get("only")),
                   bool(t.get("mark", True)), bool(t.get("whole")), bool(t.get("diagrams", True)),
                   not t.get("short"), bool(t.get("order")), out_dir=o.output_dir, name=o.output_name,
                   log=log, progress=prog, xml_path="" if many else files[2],
                   vpt_path=vpts[0] if vpts and not many else "", vpts=vpts if many else (),
                   all_changes=bool(t.get("all")))
    return engine.Result(done["path"], "", done["summary"], done["warnings"], look=done["look"])


def _places_list(files: List[str], o: Options, q, log, prog) -> Result:
    """The trains at chosen places, with real running where asked."""
    from rstools.berthing import engine
    from rstools.placelist import run as run_places
    from rstools.timetable.choices import places_query
    from .stock_state import places_state
    state = places_state(o.places, files)
    key = ""
    if state["pl_real"] in ("hsp", "both"):
        from rstools.livefeed import account
        key = account.hsp_key()
    trains_listed = run_places(places_query(state), o.output_dir, o.output_name, key, log=log, progress=prog,
                               stop=lambda: q.stopping)
    return engine.Result(trains_listed.path, "", trains_listed.summary, list(trains_listed.warnings))


def _merge_check(files: List[str], o: Options, log, prog) -> Result:
    """The merge check (day versions that could merge)."""
    from rstools.berthing import engine
    from rstools.statspack import merges
    from .stock_state import SPLIT_OPERATORS
    ops = () if set(o.split_operators) >= set(SPLIT_OPERATORS) else tuple(o.split_operators)
    path, summary = merges.run(files[0], o.output_dir, o.output_name, o.merge_days, ops, files[2], log,
                               prog, vpt=files[1])
    return engine.Result(path, "", summary, [])


def _blank_chart(files: List[str], o: Options, log, prog) -> Result:
    """A blank berthing chart."""
    from rstools.berthing import engine
    op = o.berth_operator
    from cwn_compare.stock_state import cover_dates
    start, end = cover_dates(o.berth_dates) if not files[0] else ("", "")
    return engine.blank(op, files[1] if op == "SNGX" else "", [p for p in files[:1] if p],
                        o.output_dir, o.output_name, o.berth_issue, o.berth_timetable, start, end,
                        leave_out=o.berth_leave_out.get(op, []), add=o.berth_add.get(op, []),
                        log=log, progress=prog, show_notes=o.berth_notes, summary=o.berth_summary)


def berthing(mode: str, files: List[str], o: Options, q) -> None:
    """A berthing chart task (made, blank, a round added, two compared), berthing added to platform workings or
    other operators' trains added: 'berth_done' (the engine's result). `files`: the task's boxes, in order."""
    from rstools.berthing import engine
    from rstools.berthing.xmlread import BerthingError
    from rstools.stpmacro import MacroError
    from rstools.statspack.merges import MergeError
    from rstools.livefeed.delays import DelayError
    from rstools.placelist import PlaceListError

    from .datesplit import SplitError
    from .fromxml import BuildError
    from .other_trains import OtherTrainsError
    from .periods import PeriodsError
    from .workings_berthing import WorkingsError
    from .xmlcheck import CwnCheckError
    log, prog = _log(q), _prog(q)
    try:
        mine = (lambda i: _split(files[i]) if o.use_others and i < len(files) else [])
        if mode == "work_berth":
            from .workings_berthing import add_berthing
            res = add_berthing(files[0], [p for p in files[1:2] if p], o.output_dir, o.output_name, log,
                               others=mine(2), cell_notes=o.berth_cell_notes)
        elif mode == "work_check":
            from .workings_check import run as check_workings
            got = check_workings(files[0], o.output_dir, o.output_name, log)
            res = engine.Result(got.path, "", got.summary, [], look=list(got.unchecked), check=bool(got.findings))
        elif mode == "stp_macro":
            from rstools import stpmacro
            path = stpmacro.build(o.output_dir, o.output_name, log=log)
            res = engine.Result(path, "", f"Saved as {os.path.basename(path)}. Copy it to the shared drive to try it.",
                                [], look=[n for n in [stpmacro.unread_note()] if n])
        elif mode == "add_others":
            from .other_trains import add_other_trains
            res = add_other_trains(files[0], _split(files[1]), o.output_dir, o.output_name, log)
        elif mode == "berth_make":
            res = _made_chart(files, o, mine(3), log, prog)
        elif mode == "berth_dated":
            from rstools.berthing import dated
            try:
                res = _dated_chart(files, o, mine(2), log, prog)
            except dated.NeedsFiles as exc:
                q.put(("berth_needs", str(exc)))
                return
            except dated.DatedError as exc:
                q.put(("error", str(exc)))
                return
        elif mode == "berth_next":
            res = _next_day_list(files, o, log, prog)
        elif mode == "cwn_build":
            from .fromxml import create_cwn
            t = o.cwn_tools
            done = create_cwn(files[0], files[1], files[2], str(t.get("days", "SX")), "", o.output_dir,
                              o.output_name, log=log, progress=prog)
            res = engine.Result(done["path"], "", done["summary"], done["warnings"])
        elif mode == "cwn_check":
            from .xmlcheck import run as check_cwn
            path, summary, check = check_cwn(files[0], files[1], files[2], o.output_dir, o.output_name, log, prog)
            res = engine.Result(path, "", summary, check.warnings, check=bool(check.found))
        elif mode == "cwn_periods":
            res = _periods_cwn(files, o, log, prog)
        elif mode == "date_check":
            from rstools.berthing import splitcheck
            from rstools.datesplit import load_names
            res = splitcheck.check([p for p in files[:2] if p], o.output_dir, o.output_name, load_names(), log, prog,
                                   o.split_staggers, o.split_operators, o.split_tabs,
                                   o.split_put_away)
        elif mode == "places":
            res = _places_list(files, o, q, log, prog)
        elif mode == "merges":
            res = _merge_check(files, o, log, prog)
        elif mode == "berth_blank":
            res = _blank_chart(files, o, log, prog)
        elif mode == "berth_round":
            res = engine.add_round(files[0], _split(files[1]), _split(files[2]), o.colour, o.output_dir,
                                   o.output_name, o.berth_issue, log, counts=o.berth_counts,
                                   progress=prog, others=mine(3), show_notes=o.berth_notes,
                                   summary=o.berth_summary, next_day=o.berth_next,
                                   cell_notes=o.berth_cell_notes, only_changed=o.berth_only_changed,
                                   colour_key=o.berth_colour_key, maint=o.berth_maint)
        else:
            res = engine.compare_charts(files[0], files[1], o.colour, o.output_dir, o.output_name, log,
                                        counts=o.berth_counts, progress=prog, summary=o.berth_summary,
                                        only_changed=o.berth_only_changed, colour_key=o.berth_colour_key)
        q.put(("berth_done", res))
    except (BerthingError, WorkingsError, OtherTrainsError, SplitError, BuildError, PeriodsError, MacroError,
            MergeError, PlaceListError, DelayError, CwnCheckError) as exc:
        q.put(("stopped",) if getattr(q, "stopping", False) else ("error", str(exc)))
    except Exception as exc:
        q.put(("error", errorlog.describe(exc)))


def _activity_colours(o: Options) -> dict:
    """Each kind of missing activity's colour on the chart: the planner's, else the built-in."""
    from rstools.berthing.activities import COLOURS
    return {k: o.berth_act_colours.get(k) or c for k, c in COLOURS.items()}


def _rule_colours(o: Options) -> dict:
    """Each kind of broken berthing rule's colour on the chart: the planner's, else the built-in."""
    from rstools.berthing.rules import RULE_COLOURS
    return {k: o.berth_act_colours.get(k) or c for k, c in RULE_COLOURS.items()}


def _split_colours(o: Options) -> Optional[dict]:
    """The colours kept for the date splits' changes (Name the date splits...), when they are marked; None when
    not."""
    if not (o.berth_split and o.berth_mark_splits):
        return None
    from rstools.datesplit import load_colours
    return load_colours()


def _split_names(o: Options) -> dict:
    """The planner's names for date splits (Name the date splits...), when tabs are split by date or each part is
    saved as its own file."""
    if not (o.berth_split or o.berth_split_files):
        return {}
    from rstools.datesplit import load_names
    return load_names()


def batch_pairs(o: Options, q) -> None:
    """Pair the CWNs of the two folders before a batch run: 'batch_pairs' (o, found or None, problem)."""
    from .batch import pair_files
    try:
        q.put(("batch_pairs", o, pair_files(o.original, o.updated), ""))
    except OSError as exc:
        q.put(("batch_pairs", o, None, errorlog.file_problem(exc)))


def batch(pairs: list, o: Options, q) -> None:
    """Compare each pair ('batch_one' as each ends, then 'batch_done'), with the whole batch's progress ('prog') as
    the pairs go. Stop keeps the pairs already compared, ends those being compared and starts no more
    ('batch_stopped'); it works inside a pair too (IMP-23)."""
    from rstools.cancel import Cancelled
    finished = [0]
    total = len(pairs)

    def one_done(n, total, a, b, res, err):
        finished[0] = n
        q.put(("batch_one", n, total, a, b, res, err))
        if q.stopping and n < total:   # Stop: the pairs already compared are kept, the rest not started
            raise Cancelled()

    def progress(frac: float, msg: str) -> None:
        if q.stopping:
            raise Cancelled()
        q.put_anyway(("prog", frac, msg))        # (never the 'stopped' message: the batch says what was kept)

    from .batch import run_batch
    try:
        results = run_batch(pairs, o, one_done, progress)
        q.put(("batch_done", results))
    except Cancelled:
        q.put_anyway(("batch_stopped", finished[0], total))
    except Exception as exc:
        q.put(("error", errorlog.describe(exc)))


# ------------------------------------------------------------------ what the boxes hold (read as they are filled)
def folder_pairs(a: str, b: str, token: int, q) -> None:
    """The pairs two folders give (listed under them): 'pairs' (token, found, None, or why they cannot be paired)."""
    from .batch import BatchError, check_folders, pair_files
    found: object = None
    try:
        if os.path.isdir(a) and os.path.isdir(b):
            check_folders(a, b)
            found = pair_files(a, b)
    except BatchError as exc:                   # (the same folder twice)
        found = str(exc)
    except OSError:
        found = None
    q.put(("pairs", token, found))


def cwn_days(paths: List[str], cache: dict, token: int, q) -> None:
    """Which days the CWNs cover: 'days' (token, {path: (mtime, days, assumed) or None})."""
    from .days import read_days_cached
    try:
        found = read_days_cached(paths, cache)
    except Exception:
        found = {p: None for p in paths}
    q.put(("days", token, found))


def sorted_drop(paths: List[str], args: tuple, box, q) -> None:
    """Files dropped from a network drive looked at: 'dropped' (stock_drop.Drop, the box they were dropped on)."""
    from .stock_drop import sort_drop
    q.put(("dropped", sort_drop(paths, *args), box))


def round_colour(path: str, token: int, q) -> None:
    """A berthing round's colour for the chart: 'roundcolour' (token, path, the first preset colour the chart does
    not use yet: rstools.berthing.engine.unused_colour). Nothing when the chart cannot be read (the run says why)."""
    try:
        from rstools.berthing.engine import unused_colour
        q.put(("roundcolour", token, path, unused_colour(path)))
    except Exception:  # only a default colour
        pass


def previous_rounds(path: str, token: int, q) -> None:
    """An earlier comparison's rounds: 'previnfo' (token, text, colours used)."""
    from .meta import read_meta_file
    try:
        meta = read_meta_file(path)
        if not meta:
            msg = ("This file was not made by Stock Tools in this app. Choose a comparison CWN it made "
                   "earlier.")
            cols = []
        else:
            rs = meta.get("rounds", [])
            cols = [r["colour"] for r in rs]
            msg = "Previous rounds: " + "; ".join(
                f"Round {r['round']} (" + ", ".join(x for x in (colour_name(r['colour']), r.get('updated', '')) if x)
                + ")" for r in rs)
        q.put(("previnfo", token, msg, cols))
    except LoadError as exc:
        q.put(("previnfo", token, str(exc), []))
    except Exception as exc:              # the details go to the error log, not the exception's words
        q.put(("previnfo", token, errorlog.workbook_problem(path, exc), []))


def chart_layout(op: str, xmls: List[str], layout: str, q) -> None:
    """The sheets of a chart chosen as the layout (for Choose locations): 'berth_layout' (op, xmls, layout,
    sheets or None, problem)."""
    from rstools.berthing import engine
    from rstools.berthing.xmlread import BerthingError
    try:
        q.put(("berth_layout", op, xmls, layout, engine.layout_sheets(layout, op), ""))
    except BerthingError as exc:
        q.put(("berth_layout", op, xmls, layout, None, str(exc)))
    except Exception as exc:              # shown, and the button is usable again
        q.put(("berth_layout", op, xmls, layout, None, errorlog.describe(exc)))


def road_ends(xmls: List[str], q) -> None:
    """Each road units berth on in the XML(s), with its guessed ends (for Road ends...): 'road_ends' (roads or
    None, problem)."""
    from rstools.berthing import engine, nextday
    from rstools.berthing.xmlread import BerthingError, read_xml
    try:
        engine._check_paths(xmls, "Attune XML")
        q.put(("road_ends", nextday.road_ends([read_xml(p, i) for i, p in enumerate(xmls)]), ""))
    except BerthingError as exc:
        q.put(("road_ends", None, str(exc)))
    except Exception as exc:              # shown, and the button is usable again
        q.put(("road_ends", None, errorlog.describe(exc)))


def date_splits(xmls: List[str], q, operator: str = "", short_weeks: bool = False, layout_path: str = "") -> None:
    """The XML(s)' date splits (for Name the date splits...): 'date_splits' ((spans, what each changes) or None,
    problem). `operator`: for its berthing chart (only the diagrams the chart shows count, `layout_path` the chart
    chosen as its layout); short weeks only with `short_weeks` (Show short weeks and small splits)."""
    from rstools.berthing import engine
    from rstools.berthing.xmlread import BerthingError
    try:
        q.put(("date_splits", engine.describe_date_splits(xmls, operator, short_weeks, layout_path), ""))
    except BerthingError as exc:
        q.put(("date_splits", None, str(exc)))
    except Exception as exc:              # shown, and the button is usable again
        q.put(("date_splits", None, errorlog.describe(exc)))


def book_operators(paths: List[str], token: int, q, xml: str = "") -> None:
    """The operators in other operators' files (for the station book), and why any cannot be merged into a book
    from `xml` (dates that do not overlap): 'bookops' (token, operators, problems)."""
    from rstools.stationbook import list_operators, merge_problems
    try:
        ops = list_operators(paths)
    except Exception:
        ops = []
    try:
        problems = merge_problems(xml, paths) if xml.lower().endswith(".xml") and os.path.isfile(xml) else []
    except Exception:
        problems = []
    q.put(("bookops", token, ops, problems))


def book_xml(path: str, token: int, q) -> None:
    """An Attune XML's stations, timetable, days and start: 'bookxml' (token, stations, timetable, days, problem,
    start)."""
    try:
        from rstools.stationbook import xml_summary
        stations, timetable, days, start = xml_summary(path)
        q.put(("bookxml", token, stations, timetable, days, "", start))
    except Exception as exc:
        q.put(("bookxml", token, [], "", [], str(exc), ""))


# ------------------------------------------------------------------ the wording of results
def comparison_words(r: dict) -> str:
    """What a comparison found, in a line."""
    return (f"{plural(r['changes'], 'change')} found"
            + (f", {plural(r['carried'], 'earlier change', 'earlier changes')} carried forward"
               if r.get('carried') else "") + ".")


def saved_words(path: str, report: str = "") -> str:
    """The files a run saved, a line each."""
    from rstools.run_texts import saved_words as saved
    return saved([path]) + (f"\nReport: {report}" if report else "")




MERGE_TIMINGS_NOTE = ("A train's times, platforms, route and notes must be the same on its tab. Saturday and "
                      "Sunday variants never merge into the week.")
MERGE_FIRST_NOTE = ("Check the timings side first: a variant whose timings differ never merges, whatever its "
                    "diagrams. Details lists the variants kept apart under each side.")


def apart_text(timings: Sequence[str], diagrams: Sequence[str]) -> str:
    """After merging: how many variants were kept apart on each side, timings first (the side to check first)."""
    if not timings and not diagrams:
        return ""
    parts = []
    if timings:
        parts.append(f"{plural(len(timings), 'variant')} on the timings side (check these first)")
    if diagrams:
        parts.append(f"{plural(len(diagrams), 'variant')} on the diagramming side")
    return "\n\nKept apart: " + " and ".join(parts) + ". Each one is listed under Details."


def reorder_text(n: int, tabs: int, merged: int, merge: bool = False) -> str:
    """Putting variants in order: what changed. `n` counts the trains whose variants moved or merged (K21: with
    merging, more trains change than are only put in order, so the words say both)."""
    if not n:
        return ("Every train's day variants are already in order" + (" and none can be merged" if merge else "")
                + ", so no copy was saved.")
    return (f"{plural(n, 'train')} on {plural(tabs, 'tab')} had their day variants put in order"
            + (f" or merged; {plural(merged, 'variant')} {'was' if merged == 1 else 'were'} merged into "
               "another that differs only in its days." if merged else "."))


def batch_summary(made: list) -> str:
    return (f"{plural(len(made), 'comparison')} made, {plural(sum(r['changes'] for r in made), 'change')} in all."
            if made else "No comparison was made.")


def not_compared(failed: int) -> str:
    """A batch's pairs that could not be compared ('' when all were)."""
    return f"{plural(failed, 'pair')} could not be compared. Details says why." if failed else ""


def nothing_matched(pairs: int) -> str:
    """A batch's pairs with nothing in common to compare ('' when none)."""
    return f"{plural(pairs, 'pair')} had no tab or train in common. Details lists them." if pairs else ""
