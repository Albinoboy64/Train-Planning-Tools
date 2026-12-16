"""The data watcher (stage 7 of the plan to 5.0): how new each of the network view's shipped data sets is
(rstools/network/datadates.py), run every week by .github/workflows/data-watch-weekly.yml.

    python packaging/data_watch.py check [--naptan FILE.csv] [--write] [--issues] [--today YYYY-MM-DD]

NaPTAN is open data with no account: its rail stations are fetched (or read from FILE.csv) and compared with the
shipped ones, and with --write the new list is written (stations.json.zst, and its date in datadates.py) for the
workflow to offer as a pull request. The track model, TPS and BPLAN need the owner's Rail Data Marketplace sign-in,
and OpenStreetMap a 2.2 GB download and an exclusive tidy, so for those (and NaPTAN) a data set older than
datadates.REFRESH_AFTER is listed, and with --issues one issue says which are due, unless one is open already. It
never changes anything but the stations list and its date."""
from __future__ import annotations

import datetime
import math
import os
import re
import subprocess
import sys
import tempfile
from typing import Dict, List, Optional, Sequence, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

NAPTAN_URL = "https://naptan.api.dft.gov.uk/v1/access-nodes?atcoAreaCodes=910&dataFormat=csv"
MOVED = 20.0                       # metres: a station moved further than this counts as moved
ISSUE_TITLE = "Map data to refresh"
LABEL = "map data"
DATES_FILE = os.path.join(ROOT, "rstools", "network", "datadates.py")


def compare(old: Dict[str, tuple], new: Dict[str, tuple]) -> Dict[str, List[str]]:
    """What changed between two station lists (TIPLOC -> (name, east, north)): added, gone, moved and renamed, each
    a sorted list of station names."""
    both = set(old) & set(new)
    return {"added": sorted(new[t][0] for t in set(new) - set(old)),
            "gone": sorted(old[t][0] for t in set(old) - set(new)),
            "moved": sorted(new[t][0] for t in both if math.dist(old[t][1:], new[t][1:]) > MOVED),
            "renamed": sorted(f"{old[t][0]} -> {new[t][0]}" for t in both if old[t][0] != new[t][0])}


def due(today: datetime.date) -> List[Tuple[str, str, int]]:
    """The data sets older than their REFRESH_AFTER days: (source, date, days old); a date not recorded is due."""
    from rstools.network import datadates
    out = []
    for key, source, iso in datadates.as_of():
        try:
            age = (today - datetime.date.fromisoformat(iso)).days
        except ValueError:
            out.append((source, "not recorded", -1))
            continue
        if age > datadates.REFRESH_AFTER.get(key, 90):
            out.append((source, iso, age))
    return out


def set_naptan_date(day: datetime.date, path: str = DATES_FILE) -> None:
    """NaPTAN's line in datadates.py set to `day` (its words and its date)."""
    with open(path, encoding="utf-8", newline="") as fh:
        text = fh.read()
    words = f"{day.day} {day.strftime('%B')} {day.year}"
    new, n = re.subn(r'("NaPTAN, Department for Transport", )"[^"]*", "[^"]*"',
                     lambda m: f'{m.group(1)}"{words}", "{day.isoformat()}"', text)
    if n != 1:
        raise SystemExit("NaPTAN's line was not found in datadates.py")
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(new)


def fetch_naptan(folder: str) -> str:
    """NaPTAN's rail stations (area 910) downloaded into folder; the file's path."""
    import urllib.request
    path = os.path.join(folder, "NAPTAN-910.csv")
    request = urllib.request.Request(NAPTAN_URL, headers={"User-Agent": "TrainPlanningTools-data-watch"})
    with urllib.request.urlopen(request, timeout=300) as got, open(path, "wb") as fh:   # noqa: S310 - fixed https
        while True:
            part = got.read(1 << 16)
            if not part:
                break
            fh.write(part)
    return path


def words(changes: Optional[Dict[str, List[str]]], late: Sequence[Tuple[str, str, int]]) -> str:
    """The run's findings as Markdown (for the log, the run's summary and the issue)."""
    lines = []
    if changes is None:
        lines.append("NaPTAN: not checked.")
    elif not any(changes.values()):
        lines.append("NaPTAN: the shipped station list is up to date.")
    else:
        lines.append("NaPTAN: " + ", ".join(f"{len(v)} {k}" for k, v in changes.items() if v) + ".")
        for kind, names in changes.items():
            if names:
                lines.append(f"- {kind.capitalize()}: " + ", ".join(names[:30]) + (" ..." if len(names) > 30 else ""))
    if late:
        lines.append("")
        lines.append("Due for a refresh:")
        lines += [f"- {source}: " + (f"{iso}, {age} days old" if age >= 0 else "date not recorded")
                  for source, iso, age in late]
    else:
        lines.append("Every map data set is within its refresh time.")
    return "\n".join(lines) + "\n"


def open_issue(text: str, run_url: str) -> None:
    """One issue listing the data sets due, unless one with its title is open already."""
    subprocess.run(["gh", "label", "create", LABEL, "--force", "--color", "0e8a16",
                    "--description", "Map data due for a refresh (weekly data watcher)"], check=True)
    listed = subprocess.run(["gh", "issue", "list", "--state", "open", "--limit", "200", "--json", "title",
                             "-q", ".[].title"], capture_output=True, text=True, check=True).stdout.splitlines()
    if ISSUE_TITLE in listed:
        print(f"Already open: {ISSUE_TITLE}")
        return
    body = (text + f"\nFound by the weekly data watcher ({run_url}). The track model, TPS and BPLAN are downloaded "
            "with the owner's Rail Data Marketplace sign-in; the rebuild commands are in CLAUDE.md's maintenance "
            "commands.")
    subprocess.run(["gh", "issue", "create", "--title", ISSUE_TITLE, "--body", body, "--label", LABEL], check=True)
    print(f"Opened: {ISSUE_TITLE}")


def main(argv: Sequence[str]) -> int:
    args = list(argv)
    if not args or args[0] != "check":
        print(__doc__)
        return 2

    def value(flag: str) -> Optional[str]:
        return args[args.index(flag) + 1] if flag in args and args.index(flag) + 1 < len(args) else None
    today = datetime.date.fromisoformat(value("--today") or datetime.date.today().isoformat())
    from rstools.network import stations
    changes = None
    with tempfile.TemporaryDirectory() as folder:
        csv_path = value("--naptan")
        try:
            csv_path = csv_path or fetch_naptan(folder)
        except OSError as exc:
            print(f"Warning: NaPTAN could not be fetched ({exc}).")
            csv_path = None
        if csv_path:
            new = stations.from_naptan(csv_path)
            shipped = {t: v for t, v in stations.load().items()     # (less the stations added while NaPTAN
                       if stations.NOT_IN_NAPTAN.get(t) != v}       # lacks them)
            changes = compare(shipped, new) if new else None
            if changes is not None and any(changes.values()) and "--write" in args:
                stations.write(new)
                set_naptan_date(today)
    late = due(today)
    text = words(changes, late)
    print(text, end="")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write("## Map data\n\n" + text)
    if "--issues" in args and late:
        server, repo, run = (os.environ.get(k, "") for k in ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_RUN_ID"))
        open_issue(text, f"{server}/{repo}/actions/runs/{run}" if run else "a local run")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
