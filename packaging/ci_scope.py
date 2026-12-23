"""What a push needs from the build (run by the workflow's 'reuse' job): prose=true when it changes only prose files
(the notes below), so the exe, the tests and the other checks are left out and only lint and the release and audit
tests run; lowest=true when requirements.txt or pyproject.toml changed, so the tests with the oldest allowed versions
run (they also run every Monday on main: .github/workflows/lowest.yml).

A branch push is compared with where it left main (git merge-base), a push to main with the commit before it. Any
other event (a tag, a run by hand, promote's run of a merge commit) or a base that cannot be found runs everything,
as does an empty change.

    python packaging/ci_scope.py        (reads GITHUB_EVENT_NAME, GITHUB_REF, BEFORE, SHA_INPUT; writes GITHUB_OUTPUT)
"""
from __future__ import annotations

import os
import subprocess
from typing import List, Optional, Tuple

# files no part of the app, its build or its tests reads as code (the README's version history and the CHANGELOG are
# checked by tests/test_release.py, which the prose run keeps)
PROSE = frozenset({"README.md", "CHANGELOG.md", "CHANGELOG-3.md", "COMMANDS.md", "CLAUDE.md", "CONTRIBUTING.md",
                   "SECURITY.md"})
# the files that set the oldest versions the app allows (requirements.txt) or the Python and test set-up
LOWEST = frozenset({"requirements.txt", "pyproject.toml"})
# never prose, whatever PROSE says: this script, the workflows and the tests (an edit widening PROSE must not
# be able to mark itself as prose and skip the checks that test it)
NEVER_PROSE = ("packaging/ci_scope.py", ".github/", "tests/")


def decide(files: Optional[List[str]]) -> Tuple[bool, bool]:
    """(prose, lowest) for the files a push changed; None (not known) or nothing changed: everything runs."""
    if not files:
        return False, True
    prose = all(f in PROSE and not f.startswith(NEVER_PROSE) for f in files)
    return prose, not prose and any(f in LOWEST for f in files)


def _git(*args: str, cwd: Optional[str] = None) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True, cwd=cwd).stdout.strip()


def changed(event: str, ref: str, before: str, sha_input: str, cwd: Optional[str] = None) -> Optional[List[str]]:
    """The files this push changed, or None when it is not a plain push of a branch or of main."""
    if event != "push" or sha_input or not ref.startswith("refs/heads/"):
        return None
    try:
        if ref == "refs/heads/main":
            if not before or set(before) == {"0"}:
                return None
            if not _released(cwd):
                return None              # this version is not released yet (its run failed?): the full build makes it
            base = before
        else:
            base = _git("merge-base", "origin/main", "HEAD", cwd=cwd)
        # --no-renames: a renamed file is its old path deleted and its new one added (code renamed to a .md name
        # is not prose)
        return [f for f in _git("diff", "--name-only", "--no-renames", base, "HEAD", cwd=cwd).splitlines() if f]
    except (subprocess.CalledProcessError, OSError):
        return None


def _released(cwd: Optional[str] = None) -> bool:
    """The version in cwn_compare/__init__.py has its release tag (v<version>)."""
    from release_tag import version_in      # (beside this script, which is run from packaging/)
    try:
        text = _git("show", "HEAD:cwn_compare/__init__.py", cwd=cwd)
    except (subprocess.CalledProcessError, OSError):
        return False
    version = version_in(text)
    return bool(version) and bool(_git("tag", "-l", f"v{version}", cwd=cwd))


def main() -> int:
    env = os.environ
    files = changed(env.get("GITHUB_EVENT_NAME", ""), env.get("GITHUB_REF", ""), env.get("BEFORE", ""),
                    env.get("SHA_INPUT", ""))
    prose, lowest = decide(files)
    if files is None:
        print("Not a plain push, or its base was not found: everything runs.")
    else:
        print(f"{len(files)} files changed: " + ", ".join(files[:20]) + (" ..." if len(files) > 20 else ""))
        print("Prose only: lint and the release and audit tests run, not the build or the other tests." if prose
              else "Code changed: the checks, the tests and the build run"
              + ("" if lowest else " (the oldest-versions tests only when requirements.txt or pyproject.toml "
                                   "change, and on Mondays)") + ".")
    out = env.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(f"prose={'true' if prose else 'false'}\nlowest={'true' if lowest else 'false'}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
