"""The weekly hunt for flaky window tests (stage 2 of the plan to 5.0; .github/workflows/flaky-weekly.yml).

    python packaging/flaky_hunt.py run 5 OUT [--visible] [pytest arguments]
                                                                    the tests (by default every file that drives the
                                                                    window) run 5 times, each round in a
                                                                    new random order, each round's results saved as
                                                                    OUT/round-N.xml (JUnit XML)
    python packaging/flaky_hunt.py report OUT [--issues]            which tests failed in some rounds but not all
                                                                    (flaky) and which in every round (broken); with
                                                                    --issues, a GitHub issue for each (gh), unless one
                                                                    for that test is already open

A flaky test is fixed, or set aside with the owner's OK, an issue and the reason (stage 1's rule): never rerun to
green. The rounds go through run_tests.py, and the hunt holds the PC's heavy run lock for every round (audit 5:
named test files did not count as a full run, so no round took it)."""
from __future__ import annotations

import os
import random
import re
import subprocess
import sys
import xml.etree.ElementTree as ET  # nosec B405 - reads only the JUnit files the rounds themselves wrote
from typing import Dict, List, Sequence, Tuple

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
LABEL = "flaky test"
TITLE = "Flaky test: {}"
_DRIVES = re.compile(r"\bqtbot\b|^\s*from tpt_qt|^\s*import tpt_qt|importorskip\(\"PySide6", re.M)


def window_tests() -> List[str]:
    """Every test file that drives the window, whatever its name (audit 5: 16 files, two of them flaky on GitHub's
    runner, were not test_qt_*.py and were never hunted)."""
    folder = os.path.join(ROOT, "tests")
    out = []
    for name in sorted(os.listdir(folder)):
        if name.startswith("test_") and name.endswith(".py"):
            with open(os.path.join(folder, name), encoding="utf-8") as fh:
                if _DRIVES.search(fh.read()):
                    out.append(f"tests/{name}")
    return out


def run_rounds(rounds: int, out: str, args: Sequence[str], visible: bool = False) -> List[Tuple[int, int]]:
    """Each round's (seed, exit code)."""
    os.makedirs(out, exist_ok=True)
    done = []
    for n in range(1, rounds + 1):
        seed = random.randrange(1, 10**9)
        argv = [sys.executable, os.path.join(ROOT, "packaging", "run_tests.py"), *(["--visible"] if visible else []),
                "-q", *(args or window_tests()), f"--randomly-seed={seed}",
                f"--junitxml={os.path.join(out, f'round-{n}.xml')}"]
        code = subprocess.call(argv, cwd=ROOT)
        print(f"Round {n} of {rounds}: {'passed' if code == 0 else 'failed'} (--randomly-seed={seed})", flush=True)
        done.append((seed, code))
    return done


def outcomes(xml_files: Sequence[str]) -> Dict[str, List[bool]]:
    """Each test's results, one per round it ran in (True: passed or skipped)."""
    seen: Dict[str, List[bool]] = {}
    for path in xml_files:
        root = ET.parse(path).getroot()  # nosec B314 - a file this script's own rounds wrote
        for case in root.iter("testcase"):
            name = f"{case.get('classname', '')}::{case.get('name', '')}"
            bad = any(child.tag in ("failure", "error") for child in case)
            seen.setdefault(name, []).append(not bad)
    return seen


def sort_out(seen: Dict[str, List[bool]]) -> Tuple[List[Tuple[str, int, int]], List[str]]:
    """(flaky: test, rounds failed, rounds run), broken: the tests that failed in every round they ran."""
    flaky, broken = [], []
    for name, results in sorted(seen.items()):
        failed = results.count(False)
        if failed and failed < len(results):
            flaky.append((name, failed, len(results)))
        elif failed:
            broken.append(name)
    return flaky, broken


def report(out: str) -> Tuple[List[Tuple[str, int, int]], List[str], int]:
    files = sorted(os.path.join(out, f) for f in os.listdir(out) if f.startswith("round-") and f.endswith(".xml"))
    flaky, broken = sort_out(outcomes(files))
    return flaky, broken, len(files)


def words(flaky: Sequence[Tuple[str, int, int]], broken: Sequence[str], rounds: int) -> str:
    lines = [f"{rounds} rounds of the window tests, each in its own random order."]
    if not flaky and not broken:
        lines.append("Every test passed in every round.")
    for name, failed, ran in flaky:
        lines.append(f"- Flaky: `{name}` failed in {failed} of {ran} rounds.")
    for name in broken:
        lines.append(f"- Failed in every round: `{name}`.")
    return "\n".join(lines) + "\n"


def open_issues(flaky: Sequence[Tuple[str, int, int]], broken: Sequence[str], run_url: str) -> None:
    """A GitHub issue for each flaky or broken test, unless one with its title is open already."""
    subprocess.run(["gh", "label", "create", LABEL, "--force", "--color", "d93f0b",
                    "--description", "Failed in some rounds of the weekly flaky test hunt"], check=True)
    listed = subprocess.run(["gh", "issue", "list", "--state", "open", "--limit", "200", "--json", "title",
                             "-q", ".[].title"], capture_output=True, text=True, check=True).stdout.splitlines()
    for name, why in ([(n, f"failed in {f} of {r} rounds") for n, f, r in flaky]
                      + [(n, "failed in every round") for n in broken]):
        title = TITLE.format(name)
        if title in listed:
            print(f"Already open: {title}")
            continue
        body = (f"`{name}` {why} of the weekly flaky test hunt ({run_url}). Each round ran the window tests in a new "
                "random order on GitHub's Windows runner; the run's files hold each round's seed and results.\n\n"
                "Fix it, or set it aside with the owner's OK and the reason here: a flaky test is never rerun to "
                "green.")
        subprocess.run(["gh", "issue", "create", "--title", title, "--body", body, "--label", LABEL], check=True)
        print(f"Opened: {title}")


def main(argv: Sequence[str]) -> int:
    args = list(argv)
    if len(args) >= 3 and args[0] == "run" and args[1].isdigit():
        rest = args[3:]
        visible = "--visible" in rest
        done = run_rounds(int(args[1]), args[2], [a for a in rest if a != "--visible"], visible)
        lost = [n for n, (_seed, code) in enumerate(done, 1)
                if code != 0 and not os.path.exists(os.path.join(args[2], f"round-{n}.xml"))]
        if lost:                                     # (audit 5: a round that never ran counted as a clean one)
            print(f"Error: round {', '.join(map(str, lost))} ended without running the tests (no results file).")
            return 1
        return 0
    if len(args) >= 2 and args[0] == "report":
        flaky, broken, rounds = report(args[1])
        if not rounds:
            print("Error: no round left its results, so nothing was checked.")
            return 1
        text = words(flaky, broken, rounds)
        print(text, end="")
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            with open(summary, "a", encoding="utf-8") as fh:
                fh.write("### Flaky test hunt\n\n" + text)
        if "--issues" in args and (flaky or broken):
            url = (f"{os.environ.get('GITHUB_SERVER_URL', '')}/{os.environ.get('GITHUB_REPOSITORY', '')}/actions/runs/"
                   f"{os.environ.get('GITHUB_RUN_ID', '')}")
            open_issues(flaky, broken, url)
        return 1 if flaky or broken else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    from heavylock import run_held
    sys.exit(run_held("flaky window test hunt", "SUITE", lambda: main(sys.argv[1:])))
