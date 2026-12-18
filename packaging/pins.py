"""Read and maintain the hash-pinned requirements files (packaging/build-requirements.txt and
packaging/audit-requirements.txt).

Every package is pinned as name==version with the SHA-256 of each of its files on PyPI, so pip installs them with
--require-hashes: a file changed on PyPI (or on the way) is refused. The file keeps pip's own format, as Dependabot
writes it:

    openpyxl==3.1.5 \\
        --hash=sha256:... \\
        --hash=sha256:...

    python packaging/pins.py select [--only a,b] [--without a,b] [FILE]   requirement lines for pip, one per package
    python packaging/pins.py hash [FILE ...]                              add or refresh the hashes from PyPI
    python packaging/pins.py install-pip                                  pip itself, from build-requirements.txt

'select' is how the workflow installs part of the file (only ruff for the lint job, everything but the exe builder
for the type-check job) without losing the hashes. 'hash' is for maintainers after changing a version; it reads only
PyPI's JSON API and writes the file atomically (a new file beside it, then a rename)."""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import urllib.request
from typing import Dict, Iterable, List, NamedTuple, Optional, Sequence

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BUILD = os.path.join(ROOT, "packaging", "build-requirements.txt")
AUDIT = os.path.join(ROOT, "packaging", "audit-requirements.txt")
PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9_.\-]*)==([A-Za-z0-9_.\-+!]+)$")
HASH = re.compile(r"^--hash=sha256:([0-9a-f]{64})$")


class Pin(NamedTuple):
    section: str                    # the '# ...' comment line above it ('' before the first one)
    name: str
    version: str
    hashes: tuple

    def requirement(self) -> str:
        return " ".join([f"{self.name}=={self.version}"] + [f"--hash=sha256:{h}" for h in self.hashes])


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()        # PEP 503


def _logical_lines(text: str) -> Iterable[str]:
    """The file's lines with pip's backslash continuations joined (comments stay on their own line)."""
    buf = ""
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.endswith("\\"):
            buf += line[:-1] + " "
            continue
        yield buf + line
        buf = ""
    if buf:
        yield buf


def read(path: str = BUILD) -> List[Pin]:
    """Every pin in the file, in order. ValueError for anything that is not name==version with sha256 hashes."""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    pins: List[Pin] = []
    section = ""
    for line in _logical_lines(text):
        line = line.strip()
        if line.startswith("#"):
            section = line
            continue
        line = line.split(" #")[0].strip()
        if not line:
            continue
        first, *rest = line.split()
        m = PIN.match(first)
        if not m:
            raise ValueError(f"'{first}' in {os.path.basename(path)} is not pinned as name==version")
        hashes = []
        for part in rest:
            h = HASH.match(part)
            if not h:
                raise ValueError(f"'{part}' after {first} in {os.path.basename(path)} is not a --hash=sha256:...")
            hashes.append(h.group(1))
        pins.append(Pin(section, m.group(1), m.group(2), tuple(hashes)))
    return pins


def select(pins: Sequence[Pin], only: Optional[Iterable[str]] = None, without: Iterable[str] = ()) -> List[Pin]:
    keep = {norm(n) for n in only} if only is not None else None
    drop = {norm(n) for n in without}
    unknown = ((keep or set()) | drop) - {norm(p.name) for p in pins}
    if unknown:
        raise ValueError(f"not pinned: {', '.join(sorted(unknown))}")
    return [p for p in pins if (keep is None or norm(p.name) in keep) and norm(p.name) not in drop]


def pypi_hashes(name: str, version: str) -> List[str]:
    """The SHA-256 of every file of that release on PyPI (wheels for every platform, and the source), sorted."""
    url = f"https://pypi.org/pypi/{norm(name)}/{version}/json"
    with urllib.request.urlopen(url, timeout=60) as resp:            # noqa: S310 (a fixed https URL)
        data = json.load(resp)
    hashes = sorted({f["digests"]["sha256"] for f in data.get("urls", []) if f.get("digests", {}).get("sha256")})
    if not hashes:
        raise ValueError(f"PyPI lists no files for {name}=={version}")
    return hashes


def render(text: str, hashes: Dict[str, List[str]]) -> str:
    """The file with each pin's hashes replaced by hashes[norm(name)] (pip's multi-line form); comments,
    blank lines and order are kept."""
    out: List[str] = []
    for line in _logical_lines(text):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            out.append(line)
            continue
        first = stripped.split()[0]
        m = PIN.match(first)
        if not m:
            raise ValueError(f"'{first}' is not pinned as name==version")
        out.append(" \\\n".join([first] + [f"    --hash=sha256:{h}" for h in hashes[norm(m.group(1))]]))
    return "\n".join(out) + "\n"


def write_hashes(path: str) -> None:
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    hashes = {norm(p.name): pypi_hashes(p.name, p.version) for p in read(path)}
    new = render(text, hashes)
    fd, tmp = tempfile.mkstemp(prefix=".pins-", suffix=".tmp", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(new)
        os.replace(tmp, path)
    except BaseException:
        os.remove(tmp)
        raise
    print(f"{os.path.relpath(path, ROOT)}: hashes for {len(hashes)} packages")


def install_pip() -> int:
    """The pinned pip installed into the Python running this, hash-checked (pip's own upgrade was the one unhashed
    install left: python -m pip install pip==...). Its exit code."""
    import subprocess
    with tempfile.TemporaryDirectory() as folder:
        req = os.path.join(folder, "pip.txt")
        with open(req, "w", encoding="utf-8") as fh:
            fh.writelines(pin.requirement() + "\n" for pin in select(read(BUILD), ["pip"], []))
        return subprocess.call([sys.executable, "-m", "pip", "install", "--require-hashes", "--no-deps", "-r", req])


def main(argv: List[str]) -> int:
    if not argv or argv[0] not in ("select", "hash", "install-pip"):
        print(__doc__)
        return 2
    if argv[0] == "install-pip":
        return install_pip()
    if argv[0] == "hash":
        for path in argv[1:] or [BUILD, AUDIT]:
            write_hashes(path)
        return 0
    only: Optional[List[str]] = None
    without: List[str] = []
    files: List[str] = []
    args = iter(argv[1:])
    for arg in args:
        if arg == "--only":
            only = next(args, "").split(",")
        elif arg == "--without":
            without = next(args, "").split(",")
        else:
            files.append(arg)
    for pin in select(read(files[0] if files else BUILD), only, without):
        print(pin.requirement())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
