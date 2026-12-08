"""Darwin's late running and cancellation reason codes (100 to 921) in words, for the running report's Delay Reasons
(rstools.livefeed.running): 832 is 'A fault with the signalling system'. The two lists use the same codes for the
same causes ('This train has been delayed by ...' and '... cancelled because of ...'), so one name serves both.

The app ships the list as delay_reasons.json.gz, made from the Open Rail Data wiki's page 'Darwin:Late Running
reason codes and text' (National Rail Enquiries' Darwin reference data; the wiki's text is under CC BY-SA 4.0, and so
is the list made from it) with `python -m rstools.livefeed.reasons PAGE.html`."""
from __future__ import annotations

import gzip
import html
import json
import os
import re
from typing import Dict, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
BUILT_IN = os.path.join(HERE, "delay_reasons.json.gz")
LEAD = "This train has been delayed by "
MOST_BYTES = 16 * 1024 * 1024           # the wiki page (~85 KB) or the built-in list (~10 KB)


def from_page(path: str) -> Dict[str, str]:
    """The codes and their reasons from the wiki page saved as HTML (a table of Lateness Code and Reason Text).
    OSError when it has none."""
    with open(path, "rb") as fh:
        text = fh.read(MOST_BYTES).decode("utf-8", "replace")
    out: Dict[str, str] = {}
    for row in re.findall(r"<tr>(.*?)</tr>", text, re.S):
        cells = [html.unescape(re.sub(r"<[^>]+>", "", c)).strip()
                 for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S)]
        if len(cells) >= 2 and re.fullmatch(r"\d{3}", cells[0]) and cells[1].startswith(LEAD):
            words = cells[1][len(LEAD):].strip().rstrip(".")
            if words:
                out.setdefault(cells[0], words[0].upper() + words[1:])
    if not out:
        raise OSError(f"{os.path.basename(path)} has no late running reason codes: save the Open Rail Data wiki's "
                      "page 'Darwin:Late Running reason codes and text'.")
    return out


def save(names: Dict[str, str], out: str = BUILT_IN) -> str:
    from rstools.fsutil import atomic_path
    with atomic_path(out) as tmp:
        with open(tmp, "wb") as raw, gzip.GzipFile("", "wb", fileobj=raw, mtime=0) as fh:
            fh.write(json.dumps({k: names[k] for k in sorted(names)}, separators=(",", ":"),
                                ensure_ascii=False).encode("utf-8"))
    return out


_names: Optional[Dict[str, str]] = None


def names(path: str = BUILT_IN) -> Dict[str, str]:
    """The built-in list, read once ({} when it cannot be read: the report then shows the codes alone)."""
    global _names
    if _names is None or path != BUILT_IN:
        from rstools.fsutil import read_most
        try:
            with gzip.open(path, "rb") as fh:
                data = json.loads(read_most(fh, MOST_BYTES).decode("utf-8"))
        except (OSError, ValueError, EOFError):
            data = {}
        got = {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}
        if path != BUILT_IN:
            return got
        _names = got
    return _names


def name(code: str) -> str:
    """The reason in words ('' for a code not in the list)."""
    return names().get(str(code or "").strip(), "")


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m rstools.livefeed.reasons",
                                 description="Make the built-in delay reasons from the Open Rail Data wiki's page")
    ap.add_argument("page", help="'Darwin:Late Running reason codes and text' saved as HTML")
    ap.add_argument("--out", default=BUILT_IN)
    a = ap.parse_args(argv)
    got = from_page(a.page)
    print(f"{len(got):,} reasons written to {save(got, a.out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
