"""A dash between words is an en dash everywhere the planner reads it (the owner's choice after 4.37.0): output file
names ('X – Changes sheet', 'X – Change Report'), the changes sheet's 'Cancelled – replaced by ...', messages,
labels, log lines, Side by side's labels and the user guide. A hyphen stays in window title bars (Windows' own
convention), in reading input documents, in minus signs and ranges. Names and words written by older versions (' - ')
are still recognised."""
from __future__ import annotations

import ast
import os
import sys
from typing import Iterator, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

EN = "\u2013"
DASH = f" {EN} "
SCANNED = ("cwn_compare", "rstools", "tpt_qt", "TrainPlanningTools.py")
TITLE_NAMES = {"APP_TITLE", "APP_NAME"}          # f"{APP_TITLE} - Settings": a window's title bar keeps the hyphen

# Where ' - ' is not a dash between words, or is text the app reads or quotes from an input. Kept small on purpose.
ALLOWED = {
    "rstools/statspack/trent.py": ("FROM - \\d",),                       # the TRENT print's own heading (a regex)
    "rstools/rules.py": ("  - Section 4 rule set in use", "  - Section 4: no rule set", "  - {} (built in)"),  # bullets
    "tpt_qt/live/tab.py": ("   - removed or missing",),                  # the legend's minus sign (a row's mark)
    "rstools/guide.py": (
        "Checks K - OUT SX",                                             # a sheet name in GTR's workbook
        "S4 - EC.pdf", "S4 - KS.pdf", "S4 - KS, - EC, - EMR",            # Network Rail's Section 4 file names
        "+ added, - removed",                                            # Side by side's row marks
        "label - (a hyphen)",                                            # the hyphen itself
        "+ and - zoom",                                                  # the minus key
        "LONDON - BRIGHTON", "TUNSTEAD - WASHWOOD",                      # Network Rail's service code names
        "Redhill - Tonbridge", "Kings Cross - Finsbury Park", "London Bridge - Rainham",  # corridors, as the built-in
                                                                         # list (Settings > Corridors) names them
    ),
}
EXACT = {"rstools/trackmap/lengths.py": {" - "}}                       # a route code's dashes read as one


def _files() -> Iterator[str]:
    for top in SCANNED:
        path = os.path.join(ROOT, top)
        if top.endswith(".py"):
            yield path
            continue
        for folder, _dirs, names in os.walk(path):
            if "__pycache__" not in folder:
                yield from (os.path.join(folder, n) for n in sorted(names) if n.endswith(".py"))


def _texts(path: str) -> Iterator[Tuple[int, str]]:
    """Every string the module could show or write (not docstrings or other bare strings): an f-string with its
    replacement fields as '{}', a window title's leading 'APP_TITLE - ' left out."""
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    bare = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr)}
    parts = {id(v) for n in ast.walk(tree) if isinstance(n, ast.JoinedStr) for v in n.values}
    for node in ast.walk(tree):
        if id(node) in bare or id(node) in parts:
            continue
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.lineno, node.value
        elif isinstance(node, ast.JoinedStr):
            values = list(node.values)
            if (len(values) > 1 and isinstance(values[0], ast.FormattedValue)
                    and isinstance(values[0].value, ast.Name) and values[0].value.id in TITLE_NAMES
                    and isinstance(values[1], ast.Constant) and str(values[1].value).startswith(" - ")):
                values = values[1:]
                values[0] = ast.Constant(str(values[0].value)[3:])                      # type: ignore[attr-defined]
            yield node.lineno, "".join(str(v.value) if isinstance(v, ast.Constant) else "{}" for v in values)


def test_no_hyphen_is_used_as_a_dash_in_what_the_planner_reads():
    found = []
    for path in _files():
        rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
        for line, text in _texts(path):
            if text in EXACT.get(rel, ()):
                continue
            for snippet in ALLOWED.get(rel, ()):
                text = text.replace(snippet, "")
            if " - " in text:
                found.append(f"{rel}:{line}: {text[:100]!r}")
    assert found == [], "a hyphen used as a dash (use an en dash, ' \u2013 '):\n" + "\n".join(found)


def test_every_allowed_hyphen_is_still_there():
    """The allow-list holds nothing stale: each snippet is still in its module."""
    for rel, snippets in list(ALLOWED.items()) + list(EXACT.items()):
        texts = [t for _n, t in _texts(os.path.join(ROOT, rel))]
        for snippet in snippets:
            assert any(snippet in t for t in texts), (rel, snippet)


def test_window_titles_keep_the_hyphen():
    from rstools.live import specs
    assert specs.TITLE.endswith(" - Side by side")


# ----------------------------------------------------------------------------- names written by older versions
def test_same_dash_reads_an_older_hyphen_as_the_en_dash():
    from rstools import naming
    assert naming.DASH == DASH
    assert naming.same_dash("Cancelled - replaced by 2S97BV") == f"Cancelled{DASH}replaced by 2S97BV"
    assert naming.same_dash(f"Cancelled{DASH}replaced by 2S97BV") == f"Cancelled{DASH}replaced by 2S97BV"
    assert naming.same_dash("07:00-10:00 and -387/2") == "07:00-10:00 and -387/2"      # (no spaced dash: kept)


def test_batch_folders_leave_out_change_reports_of_either_version(tmp_path):
    from cwn_compare import batch
    for name in ("BTN.xlsx", "BTN - Change Report.xlsx", f"BTN{DASH}Change Report.xlsx", f"BTN{DASH}Change Report.pdf"):
        (tmp_path / name).write_bytes(b"x")
    assert [os.path.basename(p) for p in batch.cwn_files(str(tmp_path))] == ["BTN.xlsx"]
    assert batch._key(f"C:/x/BTN{DASH}Proof 2.xlsx") == batch._key("C:/x/BTN - Proof 3.xlsx") == "btn"


def test_short_labels_drop_a_dash_of_either_kind():
    from rstools import naming
    for dash in (" - ", DASH):
        assert naming.short_label(f"C:/x/DEC26{dash}Proof 2.xlsx") == "DEC26 Proof 2"
        assert naming.short_label(f"C:/x/Plan{dash}TOVR.xlsx") == "Plan TOVR"


def test_a_tracker_row_written_by_an_older_version_is_not_added_twice(tmp_path):
    import openpyxl
    from rstools.timetable import tovr
    path = tmp_path / "tracker.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "SX"
    ws.append(list(tovr.HEADINGS))
    ws.append(["5C30XX", "SX", "06.00", "Brighton", "Victoria", "Cancelled - replaced by 5C31XX", None])
    wb.save(path)
    row = tovr.Row("5C30XX", "SX", 6 * 3600, "Brighton", "Victoria", f"Cancelled{DASH}replaced by 5C31XX", ("SX",))
    added = tovr.add_to_tracker(str(path), [row], str(tmp_path / "out.xlsx"))
    assert added.added["SX"] == 0 and added.already == ["5C30XX SX (SX, row 2)"]


def test_a_berthing_chart_cover_dated_by_an_older_version_is_redated():
    from rstools.berthing import writer
    from rstools.berthing.layout import COVER_DATES
    rewrite = writer.cover_rewriter("", "2027-05-16", "2027-12-11")
    for old in ("13/12/26 - 15/05/27", f"13/12/26{DASH}15/05/27"):
        assert COVER_DATES.fullmatch(old)
        assert rewrite(old) == f"16/05/27{DASH}11/12/27"
    assert not COVER_DATES.fullmatch("13/12/26 and 15/05/27")


def test_the_guide_tables_are_split_at_the_en_dash():
    from rstools import guide
    assert guide.dash_lead(f"Task{DASH}Choose the task.") == ("Task", f"{DASH}Choose the task.")
    assert guide.dash_lead("Task - Choose the task.") == ("", "Task - Choose the task.")
    leads = [guide.dash_lead(p)[0] for _c, sections in guide.GUIDE for _s, paras in sections for p in paras]
    assert sum(1 for x in leads if x) >= 35 and "Column" in leads


def test_a_custom_period_is_named_with_its_dates():
    import datetime
    from types import SimpleNamespace
    from rstools.statspack import engine, period
    per = period.Period(datetime.date(2027, 1, 4), datetime.date(2027, 1, 31), f"04/01/2027{DASH}31/01/2027", "dates")
    trent = SimpleNamespace(timetable="", diagrams=[], start="", end="")
    assert engine.period_name(trent, per).endswith("Mileage 04-01-2027 to 31-01-2027")


# ----------------------------------------------------------------------------------- default names, by tool
def test_stock_tools_names(tmp_path):
    from cwn_compare import datesplit
    from cwn_compare.engine import output_paths
    from cwn_compare.options import Options
    from rstools.berthing import engine as berthing
    from rstools.berthing.names import default_name
    cwn, report = output_paths(Options(original="C:/x/A.xlsx", updated="C:/x/B.xlsx", output_dir=str(tmp_path),
                                       output_name="Cmp"))
    assert os.path.basename(cwn) == "Cmp.xlsx" and os.path.basename(report) == f"Cmp{DASH}Change Report.xlsx"
    assert berthing.WITH_REPORT == (".xlsx", f"{DASH}Change Report.xlsx")
    assert default_name("round", ["C:/x/Chart.xlsx"], issue="Proof 2") == f"Chart{DASH}Proof 2"
    assert datesplit.default_stem("C:/x/BTN.xlsx") == f"BTN{DASH}date splits"


def test_timing_tools_names():
    from rstools.associations.names import default_stem as assoc
    from rstools.timetable import choices, daymerge, tovr
    assert tovr.default_stem("C:/x/changes.pdf") == f"changes{DASH}Changes sheet"
    assert tovr.default_stem("C:/x/changes.pdf", "C:/x/May tracker.xlsx") == f"May tracker{DASH}updated"
    assert daymerge.default_stem("C:/x/Plan.xml", "") == f"Plan{DASH}days that could merge"
    assert assoc("C:/x/Plan.xml") == f"Plan{DASH}Associations and RSIDs"
    blank = choices.defaults()
    assert choices.name_hint(choices.S4, "", "", "", "") == f"Section 4 check{DASH}[XML name]"
    assert choices.name_hint(choices.TOVR, "", "", "", "", blank) == f"[report name]{DASH}Changes sheet"
    assert choices.name_hint(choices.DAYMERGE, "", "", "", "", blank) == f"[XML name]{DASH}days that could merge"
    assert choices.name_hint(choices.ASSOC, "", "", "", "") == f"[XML name]{DASH}Associations and RSIDs"


def test_stats_pack_and_other_names():
    from rstools.statspack import choices, engine
    assert engine.summary_name("C:/x/DEC26.xml") == f"Timetable summary{DASH}DEC26"
    assert engine.summaries_name("C:/x/A.xml", "C:/x/B.xml") == f"Timetable summary{DASH}A vs B"
    assert choices.NAME_EXAMPLES["summary"] == f"Timetable summary{DASH}[XML]"
