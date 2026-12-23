"""Which Side by side items are listed, and how their confirmations read (no window code; the tab's list is
`tab_review`). The next or previous difference is `model.step_target`."""
from __future__ import annotations

from typing import List, Dict, Iterable, Iterator, Sequence, Set

from .specs import FILTERS, TICK


def visible(items: Iterable, filter_name: str, search: str, fresh: Set[str], confirmed: Dict[str, str],
            reopened: Set[str]) -> Iterator:
    """The items the filter (a FILTERS name) and the search text let through, in order."""
    want = FILTERS[filter_name]
    text = search.strip().casefold()
    for it in items:
        if want == "fresh":
            if it.key not in fresh:
                continue
        elif want == "unconfirmed":
            if it.key in confirmed:
                continue
        elif want == "confirmed":
            if it.key not in confirmed:
                continue
        elif want == "reopened":
            if it.key not in reopened:
                continue
        elif want is not None and it.state not in want:
            continue
        if text and text not in f"{it.group} {it.label} {it.status}".casefold():
            continue
        yield it


def tick(key: str, confirmed: Dict[str, str], reopened: Set[str]) -> str:
    """The list's first column: a tick for a confirmed train, '!' for one changed since it was confirmed."""
    return TICK if key in confirmed else ("!" if key in reopened else "")


def progress_text(keys: Iterable[str], confirmed: Dict[str, str], reopened: Set[str]) -> str:
    """'12 of 340 confirmed' (and how many changed since), for the items shown; '' when there are none."""
    keys = set(keys)
    if not keys:
        return ""
    done = len(set(confirmed) & keys)
    text = f"{done:,} of {len(keys):,} confirmed"
    if reopened:
        text += f"; {len(reopened)} changed since confirmed (!)"
    return text


def typical_texts(heading: str, texts: Sequence[str], last: bool = False, keep: int = 6) -> List[str]:
    """The texts a detail column is made wide enough for, for the window to measure as it draws them: its heading
    and the longest values up to nine in ten of `texts` (every value for the last column, which takes the pane's
    spare width anyway). One long value does not push the columns after it across the pane; a value cut short shows
    in full in the notes box when its row is picked. A few of them, as characters differ in width."""
    if not texts:
        return [heading]
    ordered = sorted(texts, key=len)
    cut = len(ordered) - 1 if last else min(len(ordered) - 1, (len(ordered) * 9) // 10)
    upto = ordered[:cut + 1]
    return [heading] + list(dict.fromkeys(reversed(upto)))[:keep]
