"""What a right-click on a place offers, on a track map page and on the network, without a window: which place a
click is on (the station or junction name nearest it), its TIPLOC, and the pages about it on live train sites
(Realtime Trains, OpenTrainTimes and Traksy; only its TIPLOC goes in the address)."""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple
from urllib.parse import quote

REACH = 40.0                        # page points: a click this near a place's name is on that place

LIVE_SITES = (
    ("Realtime Trains", "https://www.realtimetrains.co.uk/search/simple/gb-nr:{tip}"),
    ("OpenTrainTimes", "https://www.opentraintimes.com/location/{tip}"),
    ("Traksy", "https://traksy.uk/live"),
)


def _key(text: str) -> str:
    return " ".join(text.replace("&", " and ").casefold().split())


def place_at(labels: Sequence, at: Tuple[float, float], places: Sequence[str], reach: float = REACH
             ) -> Optional[str]:
    """The place (one of `places`, as the Place list names them) whose name is written nearest `at` on the page,
    within `reach` points; None when no name of a place is that near."""
    names = {_key(p): p for p in places}
    best: Optional[Tuple[float, str]] = None
    for lb in labels:
        name = names.get(_key(getattr(lb, "text", "")))
        if name is None:
            continue
        d = math.dist((lb.x, lb.y), at)
        if d <= reach and (best is None or d < best[0]):
            best = (d, name)
    return best[1] if best else None


def tiploc_of(routes: Sequence, name: str) -> str:
    """A place's TIPLOC, from the timing points of the day's trains that name it ('' when none does)."""
    want = _key(name)
    found: Dict[str, int] = {}
    for r in routes:
        for p in getattr(r, "points", ()):
            if _key(p.name) == want:
                found[p.loc] = found.get(p.loc, 0) + 1
    return max(found, key=lambda k: (found[k], k)) if found else ""


def live_links(tip: str) -> List[Tuple[str, str]]:
    """(site, address) of each live train site's page for a TIPLOC (Traksy's live map, which finds a place
    itself)."""
    if not tip:
        return [(site, url) for site, url in LIVE_SITES if "{tip}" not in url]
    return [(site, url.format(tip=quote(tip.strip().upper(), safe=""))) for site, url in LIVE_SITES]
