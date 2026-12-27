"""Orchestrates a comparison run (used by the GUI and the command line)."""
from __future__ import annotations

import dataclasses
import datetime as _dt
import os
import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
from multiprocessing import get_context
from typing import Callable, Optional

from rstools.run_texts import warned
from .days import coverage, filter_model, label as day_label
from .compare import CATEGORY_LABELS, Change, compare_models, workings_tab_pairs
from .loader import load_any
from .meta import is_comparison_output, read_meta_file, write_meta
from .model import TWO_KINDS, CWNModel, leave_out_unread, parse_workbook, model_to_dict, model_from_dict
from rstools import pools
from rstools.cancel import Cancelled, finishing
from rstools.docexport import ext_for
from rstools.isolate import end_with_app
from rstools.naming import plural

from .options import Options, default_name
from .report import write_report
from .writer import apply_changes
from rstools.xlsave import save_workbook

NOTHING_LEFT = ("No tabs are left to compare: every tab that could be read in one CWN could not be read in the "
                "other (see the warnings). Open the damaged file in Excel, save it and run again.")
NO_TABS = "No CWN or platform workings location tabs (with an ID / TIME heading row) were found in {}."


class RunError(Exception):
    pass


def _safe(name: str) -> str:
    from rstools.naming import output_stem
    return output_stem(name) or default_name()


OUTPUT_LABELS = {"full": "Full CWN (changes highlighted and noted)",
                 "highlight": "Full CWN (new and changed items highlighted only)",
                 "acwn": "ACWN (changes only)"}


def writing_options(opts: Options) -> Options:
    """The options the output CWN is written with. 'Highlighted only' shows the updated CWN as it is, with
    anything new or changed highlighted: no previous values struck through, no change notes and no
    cancelled trains put back (they are still listed in the change report)."""
    if opts.output_type != "highlight":
        return opts
    cats = {k: dict(v, show_old=False) for k, v in opts.categories.items()}
    cats["CANCELLED"] = dict(cats.get("CANCELLED", {}), cwn=False, show_old=False)
    return dataclasses.replace(opts, categories=cats)


def output_paths(opts: Options):
    from rstools.fsutil import output_folder
    folder = output_folder(opts.output_dir)
    name = opts.output_name.strip() or default_name(opts.original, opts.updated)
    if opts.days and not opts.output_name.strip():
        name += f" ({day_label(opts.days)})"
    from rstools.fsutil import unique_stem
    tails = (".xlsx", " – Change Report" + ext_for(opts.report_format))
    stem = unique_stem(folder, _safe(name), tails)    # short enough for Excel to open; never overwrites
    return os.path.join(folder, stem + tails[0]), os.path.join(folder, stem + tails[1])


def load_model(path: str) -> CWNModel:
    """Read a CWN that is only compared (not written): read-only mode, file closed afterwards."""
    wb = load_any(path, read_only=True)
    try:
        return parse_workbook(wb)
    finally:
        close = getattr(wb, "close", None)
        if close:
            close()


READ_APART = 1024 * 1024            # an original CWN this big is read in a helper process while the updated one
#                                     is read here (smaller: as quick or quicker to read here, measured in audit 4)


def _read_apart(path: str) -> bool:
    try:
        return os.path.getsize(path) >= READ_APART
    except OSError:
        return False


def baseline_model(meta: dict, path: str) -> CWNModel:
    """The trains a comparison CWN compares on from: every train of its updated CWN ('full_baseline', kept when
    that round checked chosen days only), so a later round on other days finds no false 'New train'."""
    try:
        return model_from_dict(meta.get("full_baseline") or meta["baseline"])
    except (KeyError, ValueError, TypeError, AttributeError):
        raise RunError(f"The comparison data inside '{os.path.basename(path)}' could not be used: it is damaged. "
                       "Compare the original and updated CWNs again instead.") from None


def _history(meta: dict, path: str):
    """The earlier rounds and changes stored in a comparison CWN, checked first: damaged data gives a RunError that
    says so, never an 'Unexpected error'."""
    damaged = RunError(f"The comparison data inside '{os.path.basename(path)}' is damaged, so a new round cannot be "
                       "added to it. Compare the original and updated CWNs again instead.")
    rounds, changes = meta.get("rounds", []), meta.get("changes", [])
    if not isinstance(rounds, list) or not all(
            isinstance(r, dict) and isinstance(r.get("round"), int) and not isinstance(r.get("round"), bool)
            and isinstance(r.get("colour"), str) for r in rounds):
        raise damaged
    if not isinstance(changes, list) or not all(isinstance(d, dict) for d in changes):
        raise damaged
    try:
        prev = [Change.from_dict(d) for d in changes]
    except (TypeError, ValueError):
        raise damaged from None
    if not all(isinstance(c.category, str) and isinstance(c.round, int) for c in prev):
        raise damaged
    return [c for c in prev if c.category in CATEGORY_LABELS], rounds


class _NameTaken(Exception):
    """The output's name was taken while it was being saved (it is chosen again)."""


def _save(fn, path):
    from rstools.fsutil import save_output
    save_output(fn, path, RunError)


def _workings_finish(wb, model: CWNModel, full: Optional[CWNModel], rounds: list):
    """Platform workings only: tabs of days that were not chosen are left out, and the cover's 'UPDATES
    HIGHLIGHTED IN <colour>' line names the colours of the rounds."""
    from .days import sheet_day
    if not any(sheet_day(sh) is not None for sh in model.sheets.values()):
        return
    if full is not None:
        for key, sh in full.sheets.items():
            if key not in model.sheets and sheet_day(sh) is not None and sh.title in wb.sheetnames:
                wb.remove(wb[sh.title])
    from cwn_compare.options import colour_name
    words = list(dict.fromkeys(colour_name(r["colour"]) for r in rounds))
    for ws in wb.worksheets:
        if ws.title in {sh.title for sh in model.sheets.values()}:
            continue
        for row in ws.iter_rows(max_row=40):
            for cell in row:
                v = cell.value
                if isinstance(v, str) and re.match(r"(?i)^\s*updates highlighted in\b", v):
                    text = "Updates highlighted in " + " and ".join(w.lower() for w in words)
                    cell.value = text.upper() if v.strip().isupper() else text


def _check_choices(opts: Options) -> None:
    """Refuses a run whose two files are missing, the same file, or whose updated file is a comparison output."""
    if not opts.original or not opts.updated:
        raise RunError("Choose both files.")
    for path in (opts.original, opts.updated):
        if not os.path.isfile(path):
            from rstools.fsutil import no_file
            raise RunError(no_file(path))
    from rstools.fsutil import same_file
    if same_file(opts.original, opts.updated):
        raise RunError("The two files selected are the same file.")
    if is_comparison_output(opts.updated):
        raise RunError("The updated file is a comparison output produced by this app.\n"
                       "Choose the clean updated CWN instead.")


def _first_file(opts: Options, cumulative: bool, p, lg):
    """The first file when it is a previous comparison: (its stored clean trains, its earlier changes, its
    rounds). The trains are None for an original CWN, which is read with the updated one."""
    # ---- first file: a previous comparison (use its stored clean data) or the original CWN
    p(0.02, "Reading first file...")
    lg(f"Reading {os.path.basename(opts.original)}")
    meta = read_meta_file(opts.original)              # None for a CWN that is not a comparison output
    if cumulative and not meta:
        raise RunError("The first file is not a comparison CWN generated by this app.\n"
                       "Choose a comparison CWN made earlier by this app (Stock Tools), or use "
                       "'Compare two CWNs or platform workings'.")
    prev_changes, rounds = [], []
    m_old: Optional[CWNModel] = None
    if meta:
        m_old = baseline_model(meta, opts.original)
        if cumulative:
            prev_changes, rounds = _history(meta, opts.original)
            lg(f"The earlier comparison contains {plural(len(rounds), 'round')} and "
               f"{plural(len(prev_changes), 'change')}")
            if opts.colour.upper()[-6:] in {r["colour"].upper()[-6:] for r in rounds}:
                lg("Warning: the highlight colour chosen is already used by a previous round – "
                   "new changes will not be distinguishable. Consider choosing another colour.")
        else:
            lg("The original file is a comparison output – using the clean CWN data stored inside it.")
    return m_old, prev_changes, rounds


def _read_both(opts: Options, m_old: Optional[CWNModel], p, lg):
    """Reads the updated CWN, and the original where the first file gave no trains (`m_old` None): a large one
    in a helper process meanwhile. Returns (the updated workbook, the original's trains, the updated's)."""
    executor = pending = None
    tracking = ExitStack()                            # lists the helper's pool so closing the window ends it
    if m_old is None:
        # read a large original in a second process while the updated CWN loads here (not when this run
        # is itself one of a batch running in helper processes - each already has its own core); a small one is
        # read here, after it, as starting the process takes longer than reading it (audit 4)
        import multiprocessing
        if multiprocessing.parent_process() is None and _read_apart(opts.original):
            try:
                executor = ProcessPoolExecutor(max_workers=1, mp_context=get_context("spawn"),
                                               initializer=end_with_app)
                tracking.enter_context(pools.tracked(executor))
                pending = executor.submit(load_model, opts.original)
            except Exception:
                if executor:
                    pools.stop_now(executor)
                executor = pending = None

    # ---- updated CWN (loaded fully - it becomes the output)
    p(0.15, "Reading updated CWN...")
    lg(f"Reading {os.path.basename(opts.updated)}")
    try:
        wb_new = load_any(opts.updated, progress=lambda f: p(0.15 + 0.3 * f, "Reading updated CWN..."))
        p(0.46, "Reading the trains...")
        m_new = parse_workbook(wb_new)
        if m_old is None:
            from .loader import LoadError
            try:
                m_old = pending.result() if pending else None
            except LoadError:                  # not a workbook: read here, where it says so in plain words
                m_old = None
            except Exception:
                from rstools import errorlog
                errorlog.write("The original CWN could not be read in a helper process, so it is read here:\n"
                               + errorlog.format_exc())
                m_old = None
            if m_old is None:                  # parallel read unavailable - read it here instead
                m_old = load_model(opts.original)
    except BaseException:
        if executor:                           # a stop or an error: don't wait for the original's read
            pools.stop_now(executor)
            executor = None
        raise
    finally:
        if executor:
            executor.shutdown(cancel_futures=True)
        tracking.close()
    return wb_new, m_old, m_new


def _readable_tabs(m_old: CWNModel, m_new: CWNModel, lg):
    """Logs both CWNs' warnings and returns the two with only the tabs read in both; a RunError when either has
    no tabs, or none are left."""
    for w in m_old.warnings + m_new.warnings:
        lg(warned(w))
    if not m_old.sheets:
        raise RunError(NO_TABS.format("the first file"))
    if not m_new.sheets:
        raise RunError(NO_TABS.format("the updated file"))
    if m_old.workings() != m_new.workings():
        raise RunError(TWO_KINDS)
    m_old, m_new, unread = leave_out_unread(m_old, m_new)
    for w in unread:
        lg(warned(w))
    if not m_old.sheets or not m_new.sheets:
        raise RunError(NOTHING_LEFT)
    return m_old, m_new


def _nothing_matched(m_old: CWNModel, m_new: CWNModel) -> str:
    """What to say first when the comparison had nothing to compare ('' when it had)."""
    pairs = {**{k: k for k in m_new.sheets if k in m_old.sheets}, **workings_tab_pairs(m_old, m_new)}
    if not pairs:
        return "Nothing was compared: the two CWNs have no location tab in common."
    if not any({b.base_id for b in m_new.sheets[n].blocks} & {b.base_id for b in m_old.sheets[o].blocks}
               for n, o in pairs.items()):
        return "No train is in both CWNs, so every train shows as cancelled or new. Check they are the right files."
    return ""


def _chosen_days(opts: Options, m_old: CWNModel, m_new: CWNModel, lg):
    """Keeps only the trains running on the chosen days, when days were chosen. Returns (m_old, m_new, the full
    original and updated CWNs or None for all days, the days the original covers, the days the updated covers)."""
    full_old = full_new = None
    base_old, guess_old = coverage(m_old, opts.original)       # the days each CWN covers
    base_new, guess_new = coverage(m_new, opts.updated)
    if opts.days:                                   # only the trains running on the chosen days
        chosen = set(opts.days)
        for label, base, guess in (("original", base_old, guess_old), ("updated", base_new, guess_new)):
            lg(f"The {label} CWN covers {day_label(base)}" + (" (assumed from its DAYS codes)" if guess else ""))
            missing = chosen - base
            if missing:
                lg(f"Warning: the {label} CWN does not cover {day_label(missing)}.")
        full_old, full_new = m_old, m_new
        m_old, m_new = filter_model(m_old, chosen, base_old), filter_model(m_new, chosen, base_new)
        lg(f"Checking {day_label(chosen)} only: {sum(len(s.blocks) for s in m_new.sheets.values()):,} of "
           f"{plural(sum(len(s.blocks) for s in full_new.sheets.values()), 'train entry', 'train entries')} in the "
           "updated CWN run then")
    lg(f"Found {plural(len(m_new.sheets), 'location tab')}, "
       f"{plural(sum(len(s.blocks) for s in m_new.sheets.values()), 'train entry', 'train entries')}")
    return m_old, m_new, full_old, full_new, base_old, base_new


def _carried_forward(prev_changes: list, m_old: CWNModel, m_new: CWNModel, lg) -> list:
    """The earlier rounds' changes that are still relevant in the updated CWN."""
    # carry forward earlier rounds that are still relevant
    kept_prev = []
    renamed = {o: n for n, o in workings_tab_pairs(m_old, m_new).items()}   # dated tabs of the next week
    gone = 0
    for c in prev_changes:
        if c.sheet in renamed:
            c.sheet = renamed[c.sheet]
            c.sheet_title = m_new.sheets[c.sheet].title
        sm = m_new.sheets.get(c.sheet)
        if sm is None:
            gone += 1
            continue
        if c.target == "footer":                      # a berthing arrangements line of platform workings
            if any(e["label"] == c.target_key for e in sm.footer):
                kept_prev.append(c)
            continue
        present = c.block_key in sm.block_by_key()
        if (c.kind == "remove_block") != present:     # skip re-instated trains and vanished ones
            kept_prev.append(c)
    if gone:
        lg(f"Warning: {plural(gone, 'earlier change')} not carried forward: "
           f"{'its' if gone == 1 else 'their'} tab is not in the updated CWN.")
    return kept_prev


def _output_cwn(opts: Options, wb_new, m_new: CWNModel, full_new: Optional[CWNModel], all_changes: list,
                rounds: list, this_round: int, lg):
    """Marks the changes in the updated workbook and stores the comparison's data in it. Returns (the writer's
    summary, the rounds with this one added)."""
    acwn = opts.output_type == "acwn"
    summary = apply_changes(wb_new, m_new, all_changes, writing_options(opts), acwn=acwn,
                            only_blocks=bool(opts.days))
    rounds = rounds + [{
        "round": this_round, "colour": opts.colour, "created": _dt.datetime.now().strftime("%d/%m/%Y %H:%M"),
        "original": os.path.basename(opts.original), "updated": os.path.basename(opts.updated),
        "days": day_label(opts.days) if opts.days else "",
    }]
    _workings_finish(wb_new, m_new, full_new, rounds)
    stored = {"rounds": rounds, "baseline": model_to_dict(m_new), "changes": [c.to_dict() for c in all_changes]}
    if full_new is not None:                        # the output holds the chosen days' trains; the next round
        stored["full_baseline"] = model_to_dict(full_new)     # compares from all of them
    write_meta(wb_new, stored)
    if acwn and not summary:
        lg("No changes to show – the ACWN contains only the cover/non-train tabs.")
    if not any(ws.sheet_state == "visible" for ws in wb_new.worksheets):
        wb_new.create_sheet("No Changes", 0)["A1"] = "No changes were found between the two CWNs."
    first_visible = next(i for i, ws in enumerate(wb_new.worksheets) if ws.sheet_state == "visible")
    wb_new.active = first_visible
    for i, ws in enumerate(wb_new.worksheets):
        ws.sheet_view.tabSelected = i == first_visible
    return summary, rounds


def _save_cwn(opts: Options, wb_new, p):
    """Saves the output CWN under a free name (chosen again, once, if another run takes it meanwhile). Returns
    (the CWN's path, the report's path)."""
    cwn_path, rep_path = output_paths(opts)
    p(0.82, "Saving output CWN...")

    def save_cwn(path: str, retry: bool):
        try:
            save_workbook(wb_new, path, trim="data", progress=lambda f: p(0.82 + 0.1 * f, "Saving output CWN..."),
                          quick=True)
        except FileExistsError as exc:      # another run took this name since it was chosen
            if retry:
                raise _NameTaken() from exc
            raise
    try:
        _save(lambda: save_cwn(cwn_path, True), cwn_path)
    except _NameTaken:                      # the next free name, once (never written over)
        cwn_path, rep_path = output_paths(opts)
        _save(lambda: save_cwn(cwn_path, False), cwn_path)
    return cwn_path, rep_path


def _save_report(opts: Options, cumulative: bool, cwn_path: str, rep_path: str, all_changes: list,
                 rounds: list) -> None:
    """Writes the change report beside the saved CWN."""
    rep_changes = [c for c in all_changes if opts.cat(c.category, "report")]
    info = {
        "mode_label": ("Add a new round to an earlier CWN comparison"
                       if cumulative else "Compare two CWNs"),
        "original": opts.original, "updated": opts.updated, "output": cwn_path,
        "output_type_label": OUTPUT_LABELS.get(opts.output_type, "Full CWN"),
        "days_label": day_label(opts.days) if opts.days else "All days in the CWNs",
    }
    _save(lambda: write_report(rep_path, rep_changes, rounds, info), rep_path)


def run(opts: Options, progress: Optional[Callable[[float, str], None]] = None,
        log: Optional[Callable[[str], None]] = None) -> dict:
    saved: list = []            # once the CWN is saved a stop is too late: the run finishes, with its report

    def p(frac, msg):
        if progress:
            try:
                progress(frac, msg)
            except Cancelled:
                if not saved:
                    raise

    def lg(msg):
        if log:
            try:
                log(msg)
            except Cancelled:
                if not saved:
                    raise

    _check_choices(opts)
    cumulative = opts.mode == "cumulative"
    m_first, prev_changes, rounds = _first_file(opts, cumulative, p, lg)
    wb_new, m_old, m_new = _read_both(opts, m_first, p, lg)
    m_old, m_new = _readable_tabs(m_old, m_new, lg)
    m_old, m_new, full_old, full_new, base_old, base_new = _chosen_days(opts, m_old, m_new, lg)

    look = _nothing_matched(m_old, m_new)
    if look:
        lg("Warning: " + look)
    # ---- compare
    p(0.5, "Comparing trains...")
    this_round = max((r["round"] for r in rounds), default=0) + 1
    changes = compare_models(m_old, m_new,
                             progress=lambda i, n, t: p(0.5 + 0.15 * i / max(n, 1), f"Comparing {t}..."),
                             loose=opts.ignore_spacing, full_old=full_old, full_new=full_new,
                             chosen_days=len(set(opts.days or ())), cover_old=base_old, cover_new=base_new,
                             diagrams=opts.count_diagrams)
    for c in changes:
        c.round = this_round
        c.colour = opts.colour

    kept_prev = _carried_forward(prev_changes, m_old, m_new, lg)
    all_changes = kept_prev + changes
    left_out = Counter(c.category for c in changes
                       if not opts.cat(c.category, "cwn") and not opts.cat(c.category, "report"))
    lg(f"Round {this_round}: {plural(len(changes), 'change')} found"
       + (f" ({sum(left_out.values())} left out, as asked: "
          + ", ".join(f"{CATEGORY_LABELS.get(k, k)} {v}" for k, v in left_out.items()) + ")" if left_out else "")
       + (f"; {plural(len(kept_prev), 'earlier change')} carried forward" if cumulative else ""))

    # ---- output CWN
    p(0.7, "Writing output CWN...")
    summary, rounds = _output_cwn(opts, wb_new, m_new, full_new, all_changes, rounds, this_round, lg)

    cwn_path, rep_path = _save_cwn(opts, wb_new, p)
    saved.append(cwn_path)
    with finishing():               # the CWN is saved: a Stop now is too late, and the report is written too
        lg(f"Saved CWN: {cwn_path}")
        result = {"cwn": cwn_path, "report": None, "changes": len(changes) - sum(left_out.values()),
                  "carried": len(kept_prev), "tabs": len(summary), "look": look}
        if opts.make_report:
            p(0.93, "Writing change report...")
            _save_report(opts, cumulative, cwn_path, rep_path, all_changes, rounds)
            result["report"] = rep_path
            lg(f"Saved report: {rep_path}")
        p(1.0, "Done")
    return result
