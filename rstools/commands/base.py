"""Shared by every command: its parser, how a failed run ends, and the options several commands read."""

import argparse
import difflib
import os
import re
import sys
from typing import Iterable, NoReturn

from rstools import retired

# one whole command for each, at the end of its --help ('' is the CWN comparison, which has no command name)
EXAMPLES = {
    "": '--original "SX Dec 26.xlsx" --updated "SX May 27.xlsx" --name "SX May 27 comparison"',
    "reorder": '"SX May 27.xlsx" --by-time',
    "cwn-split": '"SX May 27.xlsx" --xml "May 27.xml"',
    "cwn-build": '"May 27.xml" --vpt "May 27.vpt" --days SX --week 2027-05-17',
    "cwn-check": '"SX May 27.xlsx" "May 27.xml" --vpt "May 27.vpt"',
    "cwn-periods": '"SX Dec 26.xlsx" "SX Feb 27.xlsx" --layout merged',
    "date-splits": '"May 27.xml" --operators SNGX,TLGN',
    "merge-check": '"May 27.xml" --vpt "May 27.vpt"',
    "change-summary": '--old "Dec 26.xml" --new "May 27.xml" --operators SNGX,TLGN',
    "change-check": '--summary "Change summary.docx" --old "Dec 26.xml" --new "May 27.xml" '
                    '--before 2027-04-12:2027-05-14 --after 2027-05-17:2027-06-18 --days SX',
    "crowding": '--xml "May 27.xml" --loadings "Loadings.xlsx" --days SX --source none',
    "robustness": '--check turnarounds --xml "May 27.xml" --days SX',
    "statspack": '--xml "May 27.xml" --trent "Vehicle layout.docx" --days MO,TO,WO,THO,FO',
    "timetable": '--prints "Dec 26.pdf" --vs "May 27.pdf" --passenger-only',
    "section4": '--xml "May 27.xml" --pdf "Section 4.pdf"',
    "stationbook": '--xml "May 27.xml" --station "London Kings Cross" --platforms 9-11',
    "berthing": '--xml "May 27.xml" --layout "Berthing chart.xlsx" --issue "Proof 1"',
    "workings-berthing": '--workings "Workings.xlsx" --xml "May 27.xml"',
    "workings-check": '"Workings.xlsx" --margin 3',
    "other-trains": '--file "Workings.xlsx" --others "Other operator.cif"',
    "associations": '--base "Tracker.xlsx" --xml "May 27.xml" --vpt "May 27.vpt"',
    "changes-sheet": '--report "Changes.pdf" --vpt "May 27.vpt"',
    "running": '--from BTN --to VIC --times 0700-1000 --dates 2026-11-02:2026-11-27 --days weekday',
    "delays": '"Dec 26.xml" --trains "1F23, 2H" --dates 2026-11-02:2026-11-27 --days SX',
    "trains-at": '"May 27.xml" --places "Brighton; HHE" --dates 2027-05-17',
    "late-running": '--dates 2026-11-02:2026-11-27 --days SX',
    "map-coverage": '--xml "May 27.xml" --day Sat',
    "stretch-seats": '--xml "May 27.xml" --from Brighton --to "Haywards Heath" --between 07:00-09:59',
    "speed-restrictions": '--xml "May 27.xml"',
    "signal-waits": '--xml "May 27.xml" --days SX',
    "live-learn": '--hours 2',
    "crew-rules": '--prints "Crew print.docx" --xml "May 27.xml"',
    "crew-changes": '--old "Dec 26.xml" --new "May 27.xml" --prints "Crew print.docx"',
    "crew-reliefs": '--xml "May 27.xml" --days SX --least 5',
    "crew-cancellations": '--dates 2026-11-02:2026-11-27 --days SX',
    "crew-check": '--xml "May 27.xml" --prints "Crew print.docx"',
    "schedule-check": '--xml "May 27.xml" --date 2027-06-16',
    "timetable-work": '"Dec 26.xml" "May 27.xml" --prints "Crew print.docx"',
    "rsid-check": '"May 27.vpt" --earlier "Dec 26.vpt"',
    "check-pc": '--samples-only',
    "stp-macro": '--name "STP macro"',
    "timetable-set": 'save "May 27" --xml "May 27.xml" --vpt "May 27.vpt"',
    "exchange": 'send "SX May 27.xlsx"',
}


def example(command: str) -> str:
    """The end of a command's --help: one whole command."""
    args = EXAMPLES.get(command, "")
    return "example: " + " ".join(x for x in ("TrainPlanningTools-cli", command, args) if x) if args else ""


class _Help(argparse.HelpFormatter):
    """--help with a plain word for what an option takes (FILE, STATION), never the code's own name for it."""
    _WORDS = {"out": "FOLDER", "original_folder": "FOLDER", "records": "FOLDER", "operators": "OPERATOR,...",
              "days": "DAYS", "service_groups": "GROUP,...", "seats_group": "GROUP", "seats_corridor": "CORRIDOR",
              "seats_from": "STATION", "seats_to": "STATION", "flag_miles": "MILES", "unit_reports": "REPORT,...",
              "compare_date": "DATE"}

    def _get_default_metavar_for_optional(self, action):
        if action.dest in self._WORDS:
            return self._WORDS[action.dest]
        if action.nargs in ("+", "*") or action.dest.endswith(("_xml", "_trent", "_pack", "_list")):
            return "FILE"
        return action.dest.rsplit("_", 1)[-1].upper()

    def _fill_text(self, text, width, indent):
        # (the example stays on one line, to be copied whole)
        return indent + text if text.startswith("example: ") else super()._fill_text(text, width, indent)


def nearest(word: str, known: Iterable[str]) -> str:
    """The one of `known` most like a mistyped word ('' when none is near)."""
    near = difflib.get_close_matches(word.lower(), list(known), n=1, cutoff=0.6)
    return near[0] if near else ""


class _Gone(argparse.Action):
    """An option's older name: the command ends with the name it has now (kept in `const`)."""

    def __call__(self, parser, _namespace, _values, option_string=None):
        parser.error(f"{option_string} is now {self.const}.")


class _Parser(argparse.ArgumentParser):
    """A command's parser: a mistake is answered with the one line that says what it is (and the option most like a
    mistyped one), then where the options are listed, not with the whole usage block above it."""

    def __init__(self, **kwargs) -> None:
        kwargs.setdefault("allow_abbrev", False)
        kwargs.setdefault("formatter_class", _Help)
        super().__init__(**kwargs)
        self.gone = retired.OPTIONS.get((self.prog.split() or [""])[-1], {})
        for old, now in self.gone.items():
            self.add_argument(old, action=_Gone, const=now, nargs="*", dest="gone_name", default=argparse.SUPPRESS,
                              help=argparse.SUPPRESS)

    def error(self, message: str) -> NoReturn:
        wrong = re.match(r"unrecognized arguments: (--[\w-]+)", message)
        near = nearest(wrong.group(1), [o for o in self._option_string_actions if o not in self.gone]) if wrong else ""
        self.exit(2, f"{self.prog}: error: {message}" + (f". Did you mean {near}?" if near else "")
                  + f"\nRun {self.prog} --help to see its options.\n")


def _parser(**kwargs) -> argparse.ArgumentParser:
    """A command's parser. Options must be spelt in full: an abbreviation could come to mean another option when
    one is added."""
    kwargs.setdefault("epilog", example(kwargs.get("prog", "").partition(" ")[2]))
    return _Parser(**kwargs)


def _fail(exc: BaseException):
    """End a run that failed: an Error: line and exit code 1. A message written for the user (a reader's or an
    engine's own error, or a file problem) is shown as it is; any other error is saved to error.log and the line
    says where, as the window does."""
    from rstools import errorlog
    from rstools.errors import user_errors
    plain = str(exc) if isinstance(exc, user_errors()) else errorlog.file_problem(exc)
    print("Error:", plain or errorlog.describe(exc))
    sys.exit(1)


def _local_out(ap, a):
    """--out must be a folder on this PC: outputs are never written to a network or shared drive."""
    from rstools.fsutil import NETWORK_REFUSED, is_network_path
    out = getattr(a, "out", "")
    if out and is_network_path(out):
        ap.error(NETWORK_REFUSED)
    if out and not os.path.isdir(out):     # never quietly saved somewhere else (as the window refuses it too)
        ap.error(f"--out: the folder '{out}' could not be found. Create it first, or leave --out out to save to "
                 "Downloads.")
    from rstools import formats
    from rstools.naming import name_change, output_stem
    changed = name_change(getattr(a, "name", ""))
    if changed:
        formats.say(f"Note: the output name used is {changed}")
    if isinstance(getattr(a, "name", None), str) and a.name:
        a.name = output_stem(a.name)       # (every engine saves under the name the note gives, a typed .xlsx gone)
    return a


def _colour(ap, text: str, default: str = "") -> str:
    """--colour as RRGGBB: a preset name as in the window (any case) or a hex colour, with or without '#'; `default`
    when it is not given. Anything else is a usage error."""
    from cwn_compare.options import PRESET_COLOURS
    if not text:
        return default
    named = {k.lower(): v for k, v in PRESET_COLOURS.items()}
    colour = named.get(text.strip().lower(), text.strip().lstrip("#"))
    if not (len(colour) == 6 and all(ch in "0123456789abcdefABCDEF" for ch in colour)):
        ap.error(f"--colour: '{text}' is not a colour: use a name ({', '.join(PRESET_COLOURS)}) or RRGGBB")
    return colour


def _operators(ap, text: str) -> list:
    """--operators (SNGX, TLGN, Other: rstools.statspack.model.OPERATORS, any case, separated by commas) in the
    order given; the date splits report, merge check and next-day list share it."""
    from rstools.statspack.model import OPERATORS
    known = {k.upper(): k for k in OPERATORS}
    ops = [o.strip() for o in (text or "").split(",") if o.strip()]
    bad = [o for o in ops if o.upper() not in known]
    if bad:
        ap.error(f"--operators takes {', '.join(OPERATORS)}, not {', '.join(bad)}")
    return list(dict.fromkeys(known[o.upper()] for o in ops))


def _date_span(ap, text: str, flag: str):
    """FIRST:LAST (2026-11-02:2026-11-27 or 02/11/2026:27/11/2026) as two dates, else the parser's error."""
    from rstools.statspack.period import PeriodError, parse_date
    parts = text.split(":")
    if len(parts) != 2:
        ap.error(f"{flag}: give the first and last dates as FIRST:LAST, e.g. 2026-11-02:2026-11-27")
    try:
        return parse_date(parts[0], "first date"), parse_date(parts[1], "last date")
    except PeriodError as exc:
        ap.error(f"{flag}: {exc}")
