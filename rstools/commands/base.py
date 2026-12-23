"""Shared by every command: its parser, how a failed run ends, and the options several commands read."""

import argparse
import os
import sys


def _parser(**kwargs) -> argparse.ArgumentParser:
    """A command's parser. Options must be spelt in full: an abbreviation could come to mean another option when
    one is added."""
    return argparse.ArgumentParser(allow_abbrev=False, **kwargs)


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
        ap.error(f"--out: the folder '{out}' does not exist. Create it first, or leave --out out to save to "
                 "Downloads.")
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
