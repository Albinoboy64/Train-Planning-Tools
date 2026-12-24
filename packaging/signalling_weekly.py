"""Learn Live's signalling for every copy of the app (run by .github/workflows/signalling-weekly.yml).

Listens to Network Rail's train describer feed (all areas) for a few hours, learns what its signalling bits mean
and where the signalling tables' track sections are (rstools.livefeed.learn.for_everyone), and writes the result
over what every copy already shares (the built-in file and last week's, given with --previous) as one gzipped
JSON file (rstools.livefeed.shared), which the workflow publishes on the signalling-weekly release for Live to
fetch (shared.fetch_weekly). What was heard is kept only on the runner, in a folder of its own, and never
published: the file holds the meanings learned, not the messages.

The account comes from the environment (NR_FEED_USERNAME, NR_FEED_PASSWORD: the repository's secrets), never from
the command line, and is never printed. Nothing is written when nothing new was learned (exit code 0, the release
keeps last week's file).

GitHub starts this repository's scheduled jobs 2 to 20 hours late, and some not at all, so the workflow is started
several times before each of the week's three listening times and each run asks --plan what to do, as tsr_weekly.py's
do (5.0.39): it waits and then starts the next run of itself (which begins within minutes), listens, or ends at once.

    python packaging/signalling_weekly.py --out signalling.json.gz [--hours 4] [--previous last.json.gz]
    python packaging/signalling_weekly.py --plan        (step=listen|pass|done and wait=seconds, for $GITHUB_OUTPUT)
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# when to listen, UTC: Wednesday's morning peak, Thursday's evening peak and a Saturday (moves made only at weekends)
LISTEN_AT = ((2, dt.time(5, 30)), (3, dt.time(15, 30)), (5, dt.time(7, 0)))
LATE = dt.timedelta(hours=2)            # a run this long after one of those still listens
AHEAD = dt.timedelta(hours=24)          # and one this long before leads to it
PASS_AFTER = 320 * 60                   # the longest a run waits before starting the next (job limit 355)


def plan(now: dt.datetime) -> tuple:
    """What a run started at `now` (UTC) does: ("listen", 0), ("pass", seconds to wait before starting the next run)
    or ("done", 0)."""
    for day, at in LISTEN_AT:
        when = dt.datetime.combine(now.date() + dt.timedelta(days=(day - now.weekday()) % 7), at, now.tzinfo)
        if when <= now < when + LATE:
            return "listen", 0
        if now < when <= now + AHEAD:
            return "pass", int(min((when - now).total_seconds(), PASS_AFTER))
    return "done", 0


def contributions(folder: str, say=print):
    """The shared learning in `folder` (*.json.gz), each file read as Live reads the weekly one: a line that is not
    as it should be is left out, and a file too large or unreadable gives nothing."""
    from rstools.livefeed import shared
    out = shared.Shared()
    if not folder or not os.path.isdir(folder):
        return out
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".json.gz"):
            continue
        got = shared.read(os.path.join(folder, name))
        say(f"{name}: {len(got.meanings)} learned bits, {len(got.sections)} track sections")
        out = shared.merged(out, got)
    return out


def unchallenged(given, heard, say=print):
    """The shared learning less every bit the week's own listening heard otherwise (another kind, berth or level):
    what is heard on the day wins, however sure the shared file was."""
    dropped = [k for k, m in given.meanings.items() if k in heard.meanings
               and (m.kind, m.berth, m.level) != (heard.meanings[k].kind, heard.meanings[k].berth,
                                                  heard.meanings[k].level)]
    for k in dropped:
        given.meanings.pop(k)
    if dropped:
        say(f"{len(dropped)} shared bits left out: this week's listening heard them otherwise")
    return given


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="", help="the gzipped JSON file to write")
    ap.add_argument("--plan", action="store_true", help="say whether this run listens, hands on or ends")
    ap.add_argument("--hours", type=float, default=4.0, help="how long to listen")
    ap.add_argument("--previous", default="", help="last week's file, built on (optional)")
    ap.add_argument("--contributions", default="", help="a folder of the owner's PCs' shared learning (the "
                    "learned release's files, rstools/livefeed/sharing.py), each checked line by line and added")
    ap.add_argument("--host", default="", help=argparse.SUPPRESS)          # (the tests' fake feed)
    ap.add_argument("--port", type=int, default=0, help=argparse.SUPPRESS)
    ap.add_argument("--tick", type=float, default=60.0, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if args.plan:
        step, wait = plan(dt.datetime.now(dt.timezone.utc))
        print(f"step={step}\nwait={wait}")
        return 0
    if not args.out:
        ap.error("--out is needed")
    login, passcode = os.environ.get("NR_FEED_USERNAME", ""), os.environ.get("NR_FEED_PASSWORD", "")
    if not login or not passcode:
        print("NR_FEED_USERNAME and NR_FEED_PASSWORD are not set (the repository's secrets).", file=sys.stderr)
        return 2
    from rstools.livefeed import learn, shared

    def say(text: str) -> None:
        print(f"{dt.datetime.now(dt.timezone.utc):%H:%M:%S} {text}", flush=True)
    with tempfile.TemporaryDirectory(prefix="td-") as folder:
        got = learn.for_everyone(login, passcode, time.time() + args.hours * 3600, folder, host=args.host,
                                 port=args.port, tick=args.tick, say=say)
    given = unchallenged(contributions(args.contributions, say), got, say)
    if not got.meanings and not got.sections and not given:
        say("nothing learned")
        return 0
    base = shared.read(shared.BUILT_IN)
    if args.previous:            # (last week's learning, under the shipped tables: a corrected table line wins)
        base = shared.merged(shared.read(args.previous), base)
    written = shared.merged(shared.merged(base, given), got)
    shared.save(written, args.out)
    say(f"{len(written.meanings)} learned bits, {len(written.sections)} track sections placed and "
        f"{len(written.tables)} table lines written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
