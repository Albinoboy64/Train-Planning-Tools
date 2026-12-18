"""Live's feeds checked once a day (run by .github/workflows/feed-health.yml): listens to Network Rail's train
describer (TD) and train movements (TRUST) for a few minutes, reads every message as Live does, and fetches the
weekly speed restrictions file (tsr-weekly, made each Friday) as Live does. What it saw (each kind of message and
the fields it had, never the messages themselves) is compared with what the days before saw (--previous), and
anything that changed is written as a short report (--report), which the workflow puts in a *Live feed health*
issue: a feed that went quiet, a kind of message or a field Live has never seen, a field gone, reports Live could
not read, a speed restrictions file missing, unreadable or more than eight days old.

The account comes from the environment (NR_FEED_USERNAME, NR_FEED_PASSWORD: the repository's secrets), never from
the command line, and is never printed.

    python packaging/feed_health.py --out seen.json [--previous seen.json] [--report report.md] [--minutes 5]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from typing import Callable, Dict, List, Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

TSR_OLDEST = 8 * 86400          # seconds: Network Rail sends the restrictions each Friday
MOST_UNREAD = 0.01              # the share of TRUST reports Live may fail to read before it is reported
FEEDS = ("td", "trust")


def _tally(seen: Dict, feed: str, kind: str, fields) -> None:
    kinds = seen[feed].setdefault("kinds", {})
    kinds[kind] = sorted(set(kinds.get(kind, [])) | {str(f) for f in fields})


def listen(login: str, passcode: str, seconds: float, host: str = "", port: int = 0, tick: float = 1.0,
           say: Callable[[str], None] = print, client_factory=None) -> Dict:
    """What the two feeds sent in `seconds`: per feed, the messages counted, each kind's fields and (TRUST) the
    reports Live could not read."""
    from rstools.livefeed import model, stomp
    seen: Dict = {f: {"messages": 0, "kinds": {}, "unread": 0} for f in FEEDS}
    live = model.LiveState()

    def take(topic: str, body: bytes) -> None:
        try:
            items = json.loads(body.decode("utf-8", "replace"))
        except ValueError:
            seen["td" if "TD" in topic else "trust"]["unread"] += 1
            return
        for item in items if isinstance(items, list) else [items]:
            if not isinstance(item, dict):
                continue
            if "header" in item and "body" in item:
                head, msg = item.get("header") or {}, item.get("body") or {}
                seen["trust"]["messages"] += 1
                if not (isinstance(head, dict) and isinstance(msg, dict)):
                    seen["trust"]["unread"] += 1
                    continue
                _tally(seen, "trust", str(head.get("msg_type", "?")), msg)
                try:
                    live._trust(head, msg)
                except (TypeError, ValueError, AttributeError, KeyError, OverflowError):
                    seen["trust"]["unread"] += 1
            else:
                for kind, msg in item.items():
                    seen["td"]["messages"] += 1
                    if isinstance(msg, dict):
                        _tally(seen, "td", str(kind), msg)
                    else:
                        seen["td"]["unread"] += 1
        live.take(topic, body)

    factory = client_factory or stomp.Client
    client = factory(login, passcode, stomp.topics_for(True, True), take, lambda text: say(f"Feed: {text}"),
                     host=host, port=port)
    client.start()
    try:
        until = time.time() + seconds
        while time.time() < until:
            time.sleep(min(tick, max(0.05, until - time.time())))
    finally:
        client.stop(wait=2.0)
    seen["trains"] = len(live.trains)
    say(f"TD: {seen['td']['messages']} messages; TRUST: {seen['trust']['messages']} reports, {len(live.trains)} "
        "trains followed")
    return seen


def tsr_state(url: str = "", now: Optional[float] = None) -> Dict:
    """The weekly speed restrictions file as Live fetches it: whether it was read, its route groups and
    restrictions, and how old its newest batch is."""
    from rstools.livefeed import tsr
    now = time.time() if now is None else now
    held = tsr.Restrictions()
    try:
        groups = tsr.fetch_weekly(held, url or tsr.WEEKLY_URL)
    except OSError as exc:
        return {"read": False, "problem": str(exc)}
    newest = max(held.received.values(), default=0.0)
    return {"read": True, "groups": len(groups), "restrictions": sum(len(v) for v in held.by_route.values()),
            "age_days": round((now - newest) / 86400, 1) if newest else None}


def changes(now: Dict, before: Dict) -> List[str]:
    """What is worth an issue, in plain words ([] when all is as before)."""
    out: List[str] = []
    for feed, name in (("td", "TD"), ("trust", "TRUST")):
        got, had = now.get(feed, {}), before.get(feed, {})
        if not got.get("messages"):
            out.append(f"{name} sent nothing in the minutes listened.")
            continue
        had_kinds = had.get("kinds", {})
        for kind, fields in sorted(got.get("kinds", {}).items()):
            if had_kinds and kind not in had_kinds:
                out.append(f"{name} sent a kind of message not seen before: {kind} (fields: {', '.join(fields)}).")
                continue
            new = sorted(set(fields) - set(had_kinds.get(kind, fields)))
            if new:
                out.append(f"{name} {kind} has fields not seen before: {', '.join(new)}.")
            gone = sorted(set(had_kinds.get(kind, [])) - set(fields))
            if gone and feed == "td":            # (TRUST's optional fields come and go; TD's are fixed)
                out.append(f"{name} {kind} no longer has: {', '.join(gone)}.")
        if got.get("unread", 0) > max(1, MOST_UNREAD * got["messages"]):
            out.append(f"{name}: Live could not read {got['unread']} of {got['messages']} messages.")
    if now.get("trust", {}).get("messages") and not now.get("trains"):
        out.append("TRUST reports came, but Live followed no train from them.")
    t = now.get("tsr", {})
    if not t.get("read"):
        out.append(f"The weekly speed restrictions file could not be read: {t.get('problem', 'no answer')}.")
    elif not t.get("groups"):          # (fetch_weekly takes nothing from a missing file, error 404, or an empty one)
        out.append("No weekly speed restrictions were published: the file is missing or empty, so the Friday "
                   "tsr-weekly job has not finished a run.")
    elif not t.get("restrictions"):
        out.append("The weekly speed restrictions file holds no restrictions.")
    elif t.get("age_days") is not None and t["age_days"] * 86400 > TSR_OLDEST:
        out.append(f"The weekly speed restrictions file is {t['age_days']:.0f} days old (the Friday job may not have "
                   "run).")
    return out


def remembered(before: Dict, now: Dict) -> Dict:
    """What later days compare with: every kind and field seen so far (TRUST's optional fields kept once seen)."""
    out = json.loads(json.dumps(now))
    for feed in FEEDS:
        kinds = out.setdefault(feed, {}).setdefault("kinds", {})
        for kind, fields in before.get(feed, {}).get("kinds", {}).items():
            if feed == "trust" or kind not in kinds:
                kinds[kind] = sorted(set(kinds.get(kind, [])) | set(fields))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True, help="what was seen, kept for tomorrow (JSON)")
    ap.add_argument("--previous", default="", help="what the days before saw (optional)")
    ap.add_argument("--report", default="", help="where to write what changed (Markdown; only when something did)")
    ap.add_argument("--minutes", type=float, default=5.0, help="how long to listen")
    ap.add_argument("--host", default="", help=argparse.SUPPRESS)          # (the tests' fake feed and file)
    ap.add_argument("--port", type=int, default=0, help=argparse.SUPPRESS)
    ap.add_argument("--tsr-url", default="", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    login, passcode = os.environ.get("NR_FEED_USERNAME", ""), os.environ.get("NR_FEED_PASSWORD", "")
    if not login or not passcode:
        print("NR_FEED_USERNAME and NR_FEED_PASSWORD are not set (the repository's secrets).", file=sys.stderr)
        return 2
    before: Dict = {}
    if args.previous and os.path.isfile(args.previous):
        try:
            with open(args.previous, encoding="utf-8") as fh:
                before = json.load(fh)
        except (OSError, ValueError):
            before = {}
    now = listen(login, passcode, args.minutes * 60, host=args.host, port=args.port)
    now["tsr"] = tsr_state(args.tsr_url)
    found = changes(now, before)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(remembered(before, now), fh, indent=1, sort_keys=True)
    if found:
        print("Changed:\n" + "\n".join(f"- {line}" for line in found))
        if args.report:
            with open(args.report, "w", encoding="utf-8") as fh:
                fh.write(f"The daily check of Live's feeds on {time.strftime('%Y-%m-%d')} found:\n\n"
                         + "\n".join(f"- {line}" for line in found)
                         + "\n\nLive may need a change to read the feeds as they are now. The check runs each day; "
                           "close this issue when it is dealt with.\n")
    else:
        print("All as before.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
