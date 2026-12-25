"""Run what GitHub's build runs for this change, before pushing it, and say plainly what passed, failed or was not
run. Each check's own exit code decides its result: output is never piped through anything that could hide it
(`mypy ... | tail -1 && git commit` committed mypy errors twice in 4.37.25).

    python packaging/prepush.py             the checks GitHub runs for the change since main
    python packaging/prepush.py --setup     first makes the two extra environments below if they are missing
    python packaging/prepush.py --quick     the quick part only: untracked files, the version, ruff and mypy
    python packaging/prepush.py --hook      installs a git pre-push hook that runs --quick before every push

What runs is decided as GitHub decides it (packaging/ci_scope.py), from the files changed since this branch left
origin/main, uncommitted changes included:
  - prose only (README, CHANGELOG, CLAUDE.md...): ruff, and the release, audit, hygiene and supply-chain tests;
  - anything else: ruff, mypy, every test with coverage and its floor (pyproject.toml), and pip-audit of the
    pinned packages; and the tests with the oldest versions requirements.txt allows when requirements.txt or
    pyproject.toml changed.
The checks run side by side, each writing its own log in build/prepush. The tests use 8 workers, about half this PC,
so a suite can share the PC with one other (CLAUDE.md, *Sharing the PC between chats*).

pip-audit and the oldest-versions tests need environments of their own, kept apart from the app's .venv as on GitHub:
.venv-audit (packaging/audit-requirements.txt, hash-checked) and .venv-lowest (requirements.txt's minimums and the
pinned test tools). `--setup` makes them; it downloads their packages from PyPI. Without them those checks are
reported as not run, and the result is not a pass.

The exe's smoke tests (packaging/smoke.py) run from the source. Not run here: the exe build itself, and the smoke
tests on the exe (`build_windows.bat` runs both).

When the STP macro workbook changed, its macros are also run in real Excel (packaging/macro_check_excel.py), which
GitHub has not got: without Excel here, or with its setting off, that is reported as not run.

The PC's heavy run lock (packaging/heavylock.py) is held for the whole run. When another project's full suite or
build holds it, the full suites are left to GitHub's runners (every push runs them there before anything is
released; the owner's choice, 15 Dec 2026) and the test files for the code changed run here in their place;
--wait waits for the PC instead.

Exit code: 0 every check passed, 1 a check failed, 2 none failed but one could not run.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ci_scope  # noqa: E402  (packaging/ci_scope.py: GitHub's own rule for what a push runs)
import release_tag  # noqa: E402

LOGS = os.path.join(ROOT, "build", "prepush")
WORKERS = 8                       # about half the owner's 16 threads: the shared lane of *Sharing the PC*
PROSE_TESTS = ["tests/test_release.py", "tests/test_audit.py", "tests/test_hygiene.py", "tests/test_supply_chain.py"]
LOWEST_TOOLS = ("pytest,pytest-xdist,execnet,pytest-randomly,pytest-qt,iniconfig,pluggy,pygments,packaging,colorama,"
                "typing_extensions")        # as .github/workflows/lowest.yml installs them


@dataclass
class Check:
    name: str
    argv: List[str]
    env: Dict[str, str] = field(default_factory=dict)
    missing: str = ""             # why it cannot run here (then argv is not run)
    suite: bool = False           # a full test suite: never two at once (half the PC each)
    cannot: int = 0               # the exit code that says the check could not run here (0: it has none)


# Advisories pip-audit lets through, each with the pin it was judged for (the owner's choice, 22 Dec 2026). The
# workflow's audit step ignores the same ones, and tests/test_release.py fails once the pin changes, so each is
# looked at again when the package is upgraded. CVE-2026-137940: Pillow's ImageMath can crash on a crafted TIFF;
# no fixed release yet, and the app ships neither ImageMath (PIL._imagingmath) nor Pillow's image format readers.
AUDIT_IGNORED = (("CVE-2026-137940", "pillow==13.0.0"),)


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True, cwd=ROOT).stdout.strip()


def changed_files() -> Optional[List[str]]:
    """Every file changed since this branch left origin/main: committed, staged, unstaged and untracked (not
    ignored). None when origin/main is not known (then everything runs, as on GitHub)."""
    try:
        base = _git("merge-base", "origin/main", "HEAD")
        files = set(_git("diff", "--name-only", "--no-renames", base).splitlines())
        files |= set(_git("ls-files", "--others", "--exclude-standard").splitlines())
    except (subprocess.CalledProcessError, OSError):
        return None
    return sorted(f for f in files if f)


def untracked() -> List[str]:
    """New files git does not track yet: the audit tests check tracked files only, and a push leaves them out."""
    try:
        return [f for f in _git("ls-files", "--others", "--exclude-standard").splitlines() if f]
    except (subprocess.CalledProcessError, OSError):
        return []


_version = release_tag.version_in             # (packaging/release_tag.py: the one way versions are read)
_vkey = release_tag.vkey


def version_note(here: str, main: str) -> Tuple[bool, str]:
    """(fails, words) for this version against main's: lower is refused by promote, the same makes no release."""
    if not here or not main:
        return False, "Note: the version could not be compared with main's."
    if _vkey(here) < _vkey(main):
        return True, (f"Error: version {here} is lower than main's {main}: promote would refuse it. Bump it above "
                      "main's.")
    if _vkey(here) == _vkey(main):
        return False, (f"Note: version {here} is main's: the push would be merged but not released (bump it for a "
                       "release).")
    return False, f"Version {here}, above main's {main}."


def coverage_floor() -> int:
    """fail_under in pyproject.toml's [tool.coverage.report] (the floor the workflow's coverage job checks)."""
    import tomllib
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as fh:
        return int(tomllib.load(fh)["tool"]["coverage"]["report"]["fail_under"])


def _venv_python(name: str) -> str:
    return os.path.join(ROOT, name, "Scripts", "python.exe")


def macros_changed(files: Optional[Sequence[str]]) -> bool:
    """Whether the change touches the STP macro workbook or its checks (or could: the change is not known)."""
    return files is None or any(f.startswith(("rstools/stpmacro/", "packaging/macro_check", "tests/test_stpmacro"))
                                for f in files)


def plan(prose: bool, lowest: bool, py: str = sys.executable, macros: bool = False) -> List[Check]:
    """The checks GitHub runs for a change of this kind (prose only, and whether the oldest versions are tested), and
    with `macros` the one it cannot run: the STP macro workbook in real Excel."""
    checks = [Check("ruff", [py, "-m", "ruff", "check", "."])]
    if prose:
        return checks + [Check("prose tests", [py, "-m", "pytest", "-q", "-p", "no:randomly", *PROSE_TESTS])]
    checks.append(Check("mypy", [py, "-m", "mypy"]))
    checks.append(Check("tests with coverage",
                        [py, os.path.join("packaging", "run_tests.py"), "-n", str(WORKERS), "-q", "tests", "--cov",
                         "--cov-report=term:skip-covered", f"--cov-fail-under={coverage_floor()}"],
                        env={"COVERAGE_FILE": os.path.join(LOGS, ".coverage")}, suite=True))
    # the exe's smoke tests (packaging/smoke.py) run from the source: a fault only they find shows before the push
    checks.append(Check("smoke tests from source", [py, os.path.join("packaging", "smoke.py"), "--source",
                                                    "--workers", "4"]))
    if macros:
        checks.append(Check("macros in Excel", [py, os.path.join("packaging", "macro_check_excel.py")], cannot=2))
    audit = _venv_python(".venv-audit")
    ignored = [arg for vuln, _pin in AUDIT_IGNORED for arg in ("--ignore-vuln", vuln)]
    checks.append(Check("pip-audit",
                        [audit, "-m", "pip_audit", "--strict", "--disable-pip", "--require-hashes", *ignored, "-r",
                         os.path.join("packaging", "build-requirements.txt")],
                        missing="" if os.path.exists(audit)
                        else "no .venv-audit (python packaging/prepush.py --setup)"))
    if lowest:
        low = _venv_python(".venv-lowest")
        checks.append(Check("oldest versions",
                            [low, os.path.join("packaging", "run_tests.py"), "-n", str(WORKERS), "-q", "tests"],
                            missing="" if os.path.exists(low)
                            else "no .venv-lowest (python packaging/prepush.py --setup)", suite=True))
    return checks


def light_tests(files: Optional[Sequence[str]], py: str = sys.executable) -> Optional[Check]:
    """In place of the full suite when the PC is busy: the test files that cover the changed files
    (changed_tests.tests_for: those changed, those importing changed code, those naming a changed file), or every
    test file when the test set-up or the packages changed; None when no test covers the change, or when every
    test would (that is the full suite, which waits for the PC: audit 5 found it quietly became --wait)."""
    import changed_tests
    picked = changed_tests.tests_for(files) if files is not None else None
    if not picked:
        return None
    return Check("changed code's tests", [py, os.path.join("packaging", "run_tests.py"), "-n", "4", "-q", *picked])


def setup(py: str = sys.executable) -> int:
    """Make .venv-audit and .venv-lowest where missing, as the workflow installs them (downloads from PyPI)."""
    steps: List[List[str]] = []
    audit, low = _venv_python(".venv-audit"), _venv_python(".venv-lowest")
    if not os.path.exists(audit):
        steps += [[py, "-m", "venv", ".venv-audit"],
                  [audit, "-m", "pip", "install", "--require-hashes", "-r",
                   os.path.join("packaging", "audit-requirements.txt")]]
    if not os.path.exists(low):
        os.makedirs(LOGS, exist_ok=True)
        lowest_txt, tools_txt = os.path.join(LOGS, "lowest.txt"), os.path.join(LOGS, "tools.txt")
        with open(os.path.join(ROOT, "requirements.txt"), encoding="utf-8") as fh:
            mins = fh.read().replace(">=", "==")
        with open(lowest_txt, "w", encoding="utf-8") as fh:
            fh.write(mins)
        with open(tools_txt, "w", encoding="utf-8") as fh:
            subprocess.run([py, os.path.join("packaging", "pins.py"), "select", "--only", LOWEST_TOOLS],
                           stdout=fh, check=True, cwd=ROOT)
        steps += [[py, "-m", "venv", ".venv-lowest"],
                  [low, os.path.join(ROOT, "packaging", "pins.py"), "install-pip"],   # as lowest.yml (hash-checked)
                  [low, "-m", "pip", "install", "-r", lowest_txt],
                  [low, "-m", "pip", "install", "--require-hashes", "--no-deps", "-r", tools_txt],
                  [low, "-m", "pip", "check"]]
    for argv in steps:
        print("> " + " ".join(argv), flush=True)
        if subprocess.run(argv, cwd=ROOT, check=False).returncode != 0:
            print("Error: that step failed, so the environment is not ready. Delete the half-made folder and try "
                  "again.")
            return 1
    print("Both environments are ready." if steps else "Both environments were already there.")
    return 0


HOOK = """#!/bin/sh
# Train Planning Tools: the quick checks before every push (packaging/prepush.py --quick: untracked files, the
# version, ruff and mypy). Installed by packaging/prepush.py --hook. The full checks: python packaging/prepush.py
top=$(git rev-parse --show-toplevel)
py="$top/.venv/Scripts/python.exe"
if [ ! -x "$py" ]; then
    echo "pre-push: no .venv in $top, so the quick checks did not run"
    exit 0
fi
if [ ! -f "$top/packaging/prepush.py" ]; then
    echo "pre-push: this branch has no packaging/prepush.py (Classic), so the quick checks did not run"
    exit 0
fi
exec "$py" "$top/packaging/prepush.py" --quick
"""


def install_hook() -> int:
    """Write the pre-push hook into git's hooks folder (shared by every worktree of the repository); a hook already
    there that is not this one is left alone."""
    hooks = _git("rev-parse", "--git-path", "hooks")
    path = os.path.join(ROOT, hooks) if not os.path.isabs(hooks) else hooks
    target = os.path.join(path, "pre-push")
    if os.path.exists(target):
        with open(target, encoding="utf-8", errors="replace") as fh:
            if fh.read() != HOOK:
                print(f"A different pre-push hook is already at {target}: left as it is.")
                return 1
    os.makedirs(path, exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(HOOK)
    print(f"Pre-push hook installed: {target}")
    return 0


def _tail(path: str, lines: int = 40) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return "".join(fh.readlines()[-lines:])
    except OSError:
        return ""


def shown_path(path: str) -> str:
    """A path as the log lines show it: from the repository when it is inside it, else whole (another drive has no
    relative path: GitHub's runner keeps the repository on D: and its temporary files on C:)."""
    try:
        rel = os.path.relpath(path, ROOT)
    except ValueError:
        return path
    return path if rel.startswith("..") else rel


def _count(path: str, words: str) -> int:
    """How many times a log says the words."""
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read().count(words)


def run(checks: Sequence[Check]) -> Dict[str, Tuple[str, float]]:
    """Every check to its own log: {name: (passed / failed... / not run: why, seconds)}. The checks run side by
    side, except that full test suites run one after another (each takes about half the PC)."""
    os.makedirs(LOGS, exist_ok=True)
    results: Dict[str, Tuple[str, float]] = {}
    todo = [c for c in checks if not c.missing]
    for c in checks:
        if c.missing:
            results[c.name] = (f"not run: {c.missing}", 0.0)
    first_suite = next((c for c in todo if c.suite), None)
    waves = [[c for c in todo if not c.suite or c is first_suite]]
    waves += [[c] for c in todo if c.suite and c is not first_suite]
    for wave in waves:
        started: Dict[str, Tuple[subprocess.Popen, float, str]] = {}
        try:
            for c in wave:
                log = os.path.join(LOGS, c.name.replace(" ", "-") + ".log")
                with open(log, "w", encoding="utf-8") as out:       # the child keeps its own handle
                    started[c.name] = (subprocess.Popen(c.argv, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT,
                                                        env={**os.environ, **c.env}), time.monotonic(), log)
            for name, (proc, t0, log) in started.items():
                code = proc.wait()
                cannot = code != 0 and code == next(c.cannot for c in wave if c.name == name)
                again = _count(log, "so the run was made again") if code == 0 else 0    # (macro_check.run_vba)
                results[name] = ("passed" + (f", but LibreOffice ended part way in a macro's run (see "
                                             f"{shown_path(log)}), which was made again" if again else "")
                                 if code == 0 else
                                 "not run: " + (_tail(log, 1).strip() or "it could not run here") if cannot else
                                 f"failed (exit code {code}; log {shown_path(log)})", time.monotonic() - t0)
                if code != 0 and not cannot:
                    print(f"\n----- {name}: the end of its log -----\n{_tail(log)}")
        finally:                    # (whatever went wrong, no check is left running or unwaited)
            for proc, _t0, _log in started.values():
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
    return results


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--setup", action="store_true", help="make .venv-audit and .venv-lowest first if missing")
    ap.add_argument("--wait", action="store_true", help="when another heavy run holds the PC, wait for it rather "
                                                        "than leave the full suite to GitHub")
    ap.add_argument("--quick", action="store_true", help="the quick part only (the pre-push hook runs it)")
    ap.add_argument("--hook", action="store_true", help="install the git pre-push hook that runs --quick")
    args = ap.parse_args(argv)
    if args.hook:
        return install_hook()
    if args.quick:
        return _main(args, "")
    from heavylock import HeavyRun, holder
    lock = HeavyRun("prepush checks", "SUITE")
    busy = "" if lock.take(wait=args.wait) else (holder() or "another heavy run")
    try:
        return _main(args, busy)
    finally:
        lock.release()


def _main(args, busy: str) -> int:
    if args.setup and setup() != 0:
        return 1
    try:
        _git("fetch", "-q", "origin", "main")
    except (subprocess.CalledProcessError, OSError):
        print("Note: origin/main could not be fetched; comparing with the copy already here.")
    files = changed_files()
    prose, lowest = ci_scope.decide(files)
    fails = 0
    if files is None:
        print("The change since main could not be worked out: everything runs.")
    else:
        print(f"{len(files)} files changed since main" + (": prose only." if prose else "."))
    new = untracked()
    if new:
        fails += 1
        print("Error: these files are not tracked by git, so the audit tests would not see them and a push would "
              "leave them out. git add them (or ignore them):\n  " + "\n  ".join(new))
    if not prose:
        here = _version(open(os.path.join(ROOT, "cwn_compare", "__init__.py"), encoding="utf-8").read())
        try:
            main_v = _version(_git("show", "origin/main:cwn_compare/__init__.py"))
        except (subprocess.CalledProcessError, OSError):
            main_v = ""
        bad, words = version_note(here, main_v)
        fails += bad
        print(words)
    checks = plan(prose, lowest, macros=macros_changed(files))
    if args.quick:
        checks = [c for c in checks if c.name in ("ruff", "mypy")]
    if busy and any(c.suite for c in checks):
        print(f"The PC is busy ({busy}): the full test suites are left to GitHub's runners, and the changed "
              "code's tests run here (--wait waits for the PC instead).")
        checks = [c for c in checks if not c.suite]
        light = light_tests(files)
        if light is not None:
            checks.append(light)
    print("Running: " + ", ".join(c.name for c in checks) + f" (logs in {shown_path(LOGS)})", flush=True)
    t0 = time.monotonic()
    results = run(checks)
    print(f"\nResults ({time.monotonic() - t0:.0f} s):")
    for c in checks:
        state, secs = results[c.name]
        print(f"  {c.name:<24} {state}" + (f" ({secs:.0f} s)" if secs else ""))
    if args.quick:
        print("  (the quick part only: python packaging/prepush.py runs everything GitHub runs)")
    elif not prose:
        print("  (not run here: the exe build, and the smoke tests on the exe; build_windows.bat runs them)")
    if busy and not prose:
        print("  (left to GitHub: the full test suite, as the PC was busy)")
    fails += sum(state.startswith("failed") for state, _s in results.values())
    if fails:
        print("Failed: fix the above before pushing.")
        return 1
    if any(state.startswith("not run") for state, _s in results.values()) or (busy and not prose):
        # (audit 5: with the full suite left to GitHub this once said everything passed, with exit code 0)
        print("Nothing failed, but not every check ran here" + (" (the full test suite was left to GitHub)"
              if busy and not prose else "") + ", so this is not yet what GitHub would pass.")
        return 2
    print("Everything GitHub runs for this change passed here.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
