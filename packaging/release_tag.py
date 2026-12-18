"""The app's version and its release tag, read the one way every script and workflow job reads them.

    python packaging/release_tag.py version           the version in cwn_compare/__init__.py (5.0.1)
    python packaging/release_tag.py latest v5.0.1     true when the tag would be the highest version released,
                                                      so GitHub's Latest goes to it (false for a late release of a
                                                      skipped middle version: the updater follows releases/latest)

Only the standard library, so the release jobs on Linux run it with the runner's own Python. The promote-push job
reads versions of other commits with sed (it runs no Python), the same pattern as VERSION_RE here."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from typing import Iterable, Optional, Sequence, Tuple

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
VERSION_RE = re.compile(r'^__version__\s*=\s*"([^"]+)"', re.M)


def version_in(text: str) -> str:
    """The version in the text of cwn_compare/__init__.py ('' when there is none)."""
    m = VERSION_RE.search(text)
    return m.group(1) if m else ""


def app_version(root: str = ROOT) -> str:
    """cwn_compare.__version__, read as text (ValueError when it is not there)."""
    with open(os.path.join(root, "cwn_compare", "__init__.py"), encoding="utf-8") as fh:
        version = version_in(fh.read())
    if not version:
        raise ValueError("__version__ not found in cwn_compare/__init__.py")
    return version


def vkey(version: str) -> Tuple[int, ...]:
    """A version's numbers, for comparing (v5.0.10 after v5.0.9)."""
    return tuple(int(p) for p in re.findall(r"\d+", version))


def is_latest(tag: str, tags: Iterable[str]) -> bool:
    """The tag is at least as high as every plain version tag (vX.Y.Z) already released."""
    plain = [t for t in tags if re.fullmatch(r"v\d+\.\d+\.\d+", t)]
    return not plain or vkey(tag) >= max(vkey(t) for t in plain)


def remote_tags(remote: str = "origin") -> list:
    out = subprocess.run(["git", "ls-remote", "--tags", remote, "refs/tags/v*"], capture_output=True, text=True,
                         check=True).stdout
    return [line.split("refs/tags/", 1)[1].removesuffix("^{}") for line in out.splitlines() if "refs/tags/" in line]


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ["version"]:
        print(app_version())
        return 0
    if len(args) == 2 and args[0] == "latest":
        print("true" if is_latest(args[1], remote_tags()) else "false")
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
