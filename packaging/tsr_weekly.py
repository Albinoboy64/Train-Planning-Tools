"""Collect Network Rail's weekly temporary speed restrictions for the app (run by .github/workflows/tsr-weekly.yml).

Network Rail sends the week's speed restrictions once, at 06:00 UTC on Friday, only to clients connected then. This
listens to the TSR topic from before then until the batches stop coming (or the time given), and writes them as one
JSON file (rstools.livefeed.tsr.Restrictions.as_data), which the workflow publishes on the tsr-weekly release. Live
fetches it from there (tsr.fetch_weekly), so planners have them whether or not their PC was on.

The account comes from the environment (NR_FEED_USERNAME, NR_FEED_PASSWORD: the repository's secrets), never from
the command line, and is never printed. Nothing is written when no batch came; the exit code is then 0 as well (the
workflow keeps last week's file), unless --need is given.

GitHub has started this repository's scheduled jobs anything from 1 to 17 hours late, and a job may run for 6 hours
at most, so the workflow is started several times from Thursday and each run asks --plan what to do: before Friday
02:15 it waits and then starts the next run of itself (a run started that way begins within minutes), from 02:15
it listens, and after 07:50 (or on any other day) it ends at once.

    python packaging/tsr_weekly.py --out tsr.json [--until 07:40] [--quiet 900] [--need]
    python packaging/tsr_weekly.py --plan        (step=listen|pass|done and wait=seconds, for $GITHUB_OUTPUT)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

LISTEN_FROM = dt.timedelta(hours=2, minutes=15)    # Friday 02:15 UTC: from then one run can listen until 07:50
LISTEN_UNTIL = dt.timedelta(hours=7, minutes=50)   # (the workflow's --until)
PASS_AFTER = 320 * 60                              # the longest a run waits before starting the next (job limit 355)


def deadline(hhmm: str, now: dt.datetime) -> float:
    """Today's hh:mm UTC as seconds since 1970, or now when it has passed.

    Network Rail sends the week's restrictions only at 06:00 on Friday, so a start after the time (a late or manual
    run) has nothing to wait for: waiting for tomorrow's hh:mm would only run into the job's timeout."""
    h, m = (int(x) for x in hhmm.split(":"))
    when = now.replace(hour=h, minute=m, second=0, microsecond=0)
    return max(when, now).timestamp()


def plan(now: dt.datetime) -> tuple:
    """What a run started at `now` (UTC) does: ("listen", 0), ("pass", seconds to wait before starting the next
    run) or ("done", 0). Only Thursday and Friday up to 07:50 lead to Friday's 06:00 batches."""
    day = now.weekday()
    if day not in (3, 4):
        return "done", 0
    friday = (now + dt.timedelta(days=4 - day)).replace(hour=0, minute=0, second=0, microsecond=0)
    if now >= friday + LISTEN_UNTIL:
        return "done", 0
    if now >= friday + LISTEN_FROM:
        return "listen", 0
    return "pass", int(min((friday + LISTEN_FROM - now).total_seconds(), PASS_AFTER))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="", help="the JSON file to write")
    ap.add_argument("--plan", action="store_true", help="say whether this run listens, hands on or ends")
    ap.add_argument("--until", default="07:40", help="listen until this time, UTC (hh:mm)")
    ap.add_argument("--quiet", type=float, default=900.0, help="stop this many seconds after the last batch")
    ap.add_argument("--need", action="store_true", help="fail when no batch came")
    ap.add_argument("--host", default="", help=argparse.SUPPRESS)          # (the tests' fake feed)
    ap.add_argument("--port", type=int, default=0, help=argparse.SUPPRESS)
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
    from rstools.livefeed import tsr
    until = deadline(args.until, dt.datetime.now(dt.timezone.utc))

    def say(text: str) -> None:
        print(f"{dt.datetime.now(dt.timezone.utc):%H:%M:%S} {text}", flush=True)
    got = tsr.collect(login, passcode, until, args.quiet, host=args.host, port=args.port, say=say)
    data = got.as_data()
    if not data["routes"]:
        say("no speed restrictions received")
        return 1 if args.need else 0
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, sort_keys=True, separators=(",", ":"))
    count = sum(len(rows) for rows in data["routes"].values())
    say(f"{count} speed restrictions in {len(data['routes'])} route groups written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
