"""Where a run's tables go: an Excel workbook (the default) or a PDF / Word document.

Every Stats Pack output - packs, comparisons and the unit reports - is written through one of
these 'sinks', so all of them can be produced in any of the three formats.
"""
from __future__ import annotations

import datetime as _dt
from dataclasses import replace
from typing import List, Optional, Sequence

from rstools import made
from rstools.branding import APP_NAME
from rstools.docexport import Section, ext_for, write_document

from .compare import Diff, headers_of, write_differences
from .labels import DASH
from .model import round_half_up
from .stats import Clock, Dur, Table
from .xlsxw import (HIGHLIGHT, UNKNOWN, Workbook, _is_measure, fmt_clock, fmt_dur, render_contents, render_report,
                    render_summary, render_table)

MANY_TABS = 20                      # a workbook with more tabs than this has a Contents tab


def sink_for(fmt: str):
    return XlsxSink() if fmt in ("", "xlsx", None) else DocSink(fmt)


class XlsxSink:
    ext = ".xlsx"

    def __init__(self):
        self.wb = Workbook()
        self.made = False                    # the workbook says when it was made

    def table(self, sheet: str, title: str, table: Table, marks=None, extra=()):
        self.made = self.made or table.name == "Glossary"        # (its Created (version))
        render_table(self.wb, sheet, title, table, marks, extra)

    def differences(self, diffs: Sequence[Diff], title: str, summary=None, flag_miles: Optional[float] = None,
                    say_made: bool = True):
        write_differences(self.wb, diffs, title, summary, flag_miles, made.line() if say_made else "")
        self.made = self.made or say_made

    def reports(self, reps):
        """The tabs of a workbook with no Summary: its Made line goes last on Notes, or under the first tab's title."""
        reps = list(reps)
        at = next((i for i, r in enumerate(reps) if r.name == "Notes"), None)
        if at is not None:
            reps[at] = replace(reps[at], rows=[*reps[at].rows, [made.line()]])
        for i, rep in enumerate(reps):
            self.report(rep, made.line() if at is None and i == 0 else "")
        self.made = True

    def report(self, rep, said: str = ""):
        render_report(self.wb, rep.name, rep.title, rep.headers, rep.rows, rep.kinds, rep.note, said)

    def summary(self, heading: str, lines: Sequence[str]):
        """The Summary tab, put in front of the tabs written so far."""
        render_summary(self.wb, heading, [*lines, "" if self.made else made.line()])
        self.made = True

    def save(self, path: str, title: str = ""):
        if len(self.wb.sheets) > MANY_TABS:
            render_contents(self.wb)
        self.wb.save(path)


def _show(v, unknown: bool) -> str:
    if v is None:
        return UNKNOWN if unknown else ""
    if isinstance(v, Clock):
        return fmt_clock(v)
    if isinstance(v, Dur):
        return fmt_dur(v)
    if isinstance(v, float):                        # halves up, as the workbook shows them (Excel)
        return f"{round_half_up(v, 2):,.2f}"
    if isinstance(v, _dt.date):
        return f"{v:%d/%m/%Y}"
    return str(v)


class DocSink:
    def __init__(self, fmt: str):
        self.ext = ext_for(fmt)
        self.sections: List[Section] = []

    def table(self, sheet: str, title: str, table: Table, marks=None, extra=()):
        if table.name == "Glossary":
            created, inputs = table.rows[0].cells if table.rows else ("", "")
            self.sections.append(Section("Glossary", ["Created", "Input files"], [[str(created), str(inputs)]]))
            return
        rows = list(table.rows) + list(extra)
        shift = 1 if table.has_day else 0
        width = max([len(headers_of(table))] + [len(r.cells) for r in rows])
        unknown = [ci >= table.key_cols and _is_measure(table, ci - shift) for ci in range(width)]
        data = [[_show(v, unknown[ci]) for ci, v in enumerate(r.cells)] for r in rows]
        fills = {}
        for (ri, ci), mark in (marks or {}).items():
            fills[(ri, ci)] = HIGHLIGHT.get(mark.removeprefix("words:"), "FFFFFFFF")[2:]    # (PDF, Word: filled)
        n = len(table.rows)
        self.sections.append(Section(title, headers_of(table)[:width] + [""] * (width - len(headers_of(table))),
                                     data, fills, {i for i, r in enumerate(rows) if r.kind == "total"},
                                     key_cols=max(table.key_cols, 1),
                                     strike_rows=set(range(n, n + len(extra)))))

    def differences(self, diffs: Sequence[Diff], title: str, summary=None, flag_miles: Optional[float] = None,
                    say_made: bool = True):
        if summary:
            self.sections.append(Section(f"{title}{DASH}summary", ["Figure", "Original", "Updated", "Change"],
                                         [[str(c) for c in row] for row in summary]))
        if flag_miles:
            flagged = [d for d in diffs if d.flag]
            self.sections.append(Section(f"Mileage increases over {flag_miles:g} miles ({len(flagged)})",
                                         ["Tab", "Row", "Column", "Old", "New", "Change"],
                                         [[d.tab, d.key, d.column, _show(d.old, False), _show(d.new, False), d.change]
                                          for d in flagged] or [["None identified", "", "", "", "", ""]],
                                         {(i, -1): HIGHLIGHT["flagged"][2:] for i in range(len(flagged))}))
        self.sections.append(Section(title, ["Tab", "Row", "Column", "Old", "New", "Change"],
                                     [[d.tab, d.key, d.column, _show(d.old, False), _show(d.new, False), d.change]
                                      for d in diffs] or [["None identified", "", "", "", "", ""]]))

    def reports(self, reps):
        for rep in reps:                    # (a PDF or Word copy says when it was made under its title)
            self.report(rep)

    def report(self, rep):
        rows = [[_show(v, False) for v in r] for r in rep.rows] or [["None identified"] + [""] * (len(rep.headers) - 1)]
        self.sections.append(Section(rep.title, list(rep.headers), rows,
                                     bold_rows={i for i, k in enumerate(rep.kinds) if k == "total"}, note=rep.note))

    def summary(self, heading: str, lines: Sequence[str]):
        """(The Summary tab is the workbook's alone: a PDF or Word copy starts with its tables, as before.)"""

    def save(self, path: str, title: str = ""):
        write_document(path, title or APP_NAME, self.sections)


def save_sink(sink, path: str, title: str = "") -> None:
    """Save an output, a file that cannot be written giving a plain StatsPackError (open in Excel, read-only
    folder, path too long, name taken meanwhile) instead of an 'Unexpected error'."""
    from rstools.fsutil import save_output
    from .engine import StatsPackError
    save_output(lambda: sink.save(path, title), path, StatsPackError)
