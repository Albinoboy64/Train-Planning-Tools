"""The Met Office's National Severe Weather Warnings, from its regional RSS feeds (weather.metoffice.gov.uk/guides/rss):
each Great Britain region's warnings as one disc at the region's middle, yellow, amber or red. The feeds' terms ask
that the Met Office website is credited and that each warning links through to the full warning there, so every card
says where it is from, and right-clicking a disc opens the Met Office's own page for it. A heat, wind, snow or ice
warning often brings blanket speed restrictions."""
from __future__ import annotations

import datetime as _dt
import email.utils
import re
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from rstools.plainerror import because
from rstools import limits
from rstools.mapdata.stretches import Stretch

FEED = "https://www.metoffice.gov.uk/public/data/PWSCache/WarningsRSS/Region/{code}"
CREDIT = "Met Office Weather Warnings, from the Met Office website (metoffice.gov.uk)."
# Great Britain's warning regions: their names and roughly their middles (latitude, longitude), for the discs
REGIONS = {"os": ("Orkney & Shetland", 59.4, -2.6), "he": ("Highlands & Eilean Siar", 57.5, -4.9),
           "gr": ("Grampian", 57.2, -2.6), "st": ("Strathclyde", 55.8, -4.9),
           "ta": ("Central, Tayside & Fife", 56.4, -3.6), "dg": ("SW Scotland, Lothian Borders", 55.4, -3.3),
           "wl": ("Wales", 52.3, -3.7), "nw": ("North West England", 54.0, -2.7),
           "ne": ("North East England", 54.9, -1.8), "yh": ("Yorkshire & Humber", 53.9, -1.2),
           "wm": ("West Midlands", 52.5, -2.2), "em": ("East Midlands", 52.9, -0.9),
           "ee": ("East of England", 52.4, 0.7), "sw": ("South West England", 50.9, -3.6),
           "se": ("London & South East England", 51.3, -0.4)}
LEVELS = {"yellow": 1, "amber": 2, "red": 4}
UNREACHABLE = "The Met Office could not be reached. Check this PC is online, then try again."
WARNING_COLOURS = ("#F2C200", "#F2C200", "#F08A00", "#E0561F", "#C8161D")     # yellow, amber, red (by level)


class WeatherError(Exception):
    """Plain words for the planner: the warnings could not be had."""


class _Unreachable(WeatherError):
    """The Met Office could not be reached at all (offline, no name lookup, refused or timed out): every other
    region's feed would fail the same way, so the rest are not asked."""


@dataclass
class WeatherWarning:
    region: str                         # REGIONS' code
    title: str
    level: int                          # LEVELS' value
    description: str = ""
    link: str = ""
    issued: Optional[_dt.datetime] = None


def _get(url: str, opener: Optional[Callable], timeout: float) -> bytes:
    import http.client
    import urllib.error
    import urllib.request              # (web code, loaded only when the warnings are asked for)
    req = urllib.request.Request(url, headers={"Accept": "application/rss+xml, application/xml",
                                               "User-Agent": "TrainPlanningTools-weather"})
    most = limits.get("WEB_LAYER_MAX_BYTES")
    try:
        with (opener or urllib.request.urlopen)(req, timeout=timeout) as resp:
            raw = resp.read(most + 1)
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        raise WeatherError(f"The Met Office did not answer (error {code}). Try again in a few minutes.") from None
    except (urllib.error.URLError, TimeoutError, ConnectionRefusedError) as exc:
        raise _Unreachable(UNREACHABLE) from exc
    except (OSError, http.client.HTTPException) as exc:
        # (HTTPException: an answer cut off part way, IncompleteRead, which is not an OSError)
        raise WeatherError(UNREACHABLE) from exc
    if len(raw) > most:
        raise WeatherError(f"The weather warnings are {limits.over('WEB_LAYER_MAX_BYTES')}.")
    return raw


def _clean(text: Optional[str]) -> str:
    import html
    words = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    return " ".join(words.split())[:2000]


def warnings_in(data: bytes, region: str) -> Tuple[List[WeatherWarning], str]:
    """A region's feed: its warnings and the channel's own link (the region's warnings page)."""
    import xml.etree.ElementTree as ET

    from rstools import safexml
    try:
        root = safexml.fromstring(data, f"Met Office warnings ({region})")
    except ET.ParseError as exc:
        raise WeatherError(f"The Met Office's warnings could not be read ({because(exc)}).") from None
    channel = root.find("channel")
    if channel is None:
        raise WeatherError("The Met Office's answer was not a feed of warnings.")
    page = (channel.findtext("link") or "").strip()
    out = []
    for item in channel.findall("item"):
        title = _clean(item.findtext("title"))
        if not title:
            continue
        first = title.split()[0].lower()
        try:
            issued = email.utils.parsedate_to_datetime(item.findtext("pubDate") or "")
            issued = issued.astimezone().replace(tzinfo=None) if issued.tzinfo else issued
        except (TypeError, ValueError):
            issued = None
        out.append(WeatherWarning(region, title, LEVELS.get(first, 1), _clean(item.findtext("description")),
                                  (item.findtext("link") or "").strip(), issued))
    return out, page


def fetch(opener: Optional[Callable] = None, timeout: float = 30.0, stop: Callable[[], bool] = lambda: False
          ) -> Tuple[List[WeatherWarning], Dict[str, str]]:
    """Every Great Britain region's warnings, and each region's warnings page. A region that cannot be had is left
    out; WeatherError when none can. Once the Met Office cannot be reached at all, the rest are not asked."""
    found: List[WeatherWarning] = []
    pages: Dict[str, str] = {}
    failed: Optional[WeatherError] = None
    for code in REGIONS:
        if stop():
            break
        try:
            got, page = warnings_in(_get(FEED.format(code=code), opener, timeout), code)
        except _Unreachable as exc:
            failed = exc
            break
        except WeatherError as exc:
            failed = exc
            continue
        found += got
        pages[code] = page
    if not pages and failed is not None:
        raise failed
    return found, pages


def safe_link(url: str) -> str:
    """A link to open only when it is the Met Office's own https page."""
    url = (url or "").strip()
    return url if re.match(r"https://(www\.|weather\.)?metoffice\.gov\.uk/", url) else ""


def stretches(found: Sequence[WeatherWarning], pages: Dict[str, str], placer) -> List[Stretch]:
    """One disc for each region with warnings, at its middle, coloured by its most severe warning."""
    from rstools.network.grid import BNG, to_grid, wgs84_to_osgb36
    from rstools.network.model import UNIT
    north = getattr(placer.net, "north", 0)
    if not north:
        return []
    by_region: Dict[str, List[WeatherWarning]] = {}
    for w in found:
        by_region.setdefault(w.region, []).append(w)
    out = []
    for code, items in by_region.items():
        name, lat, lon = REGIONS[code]
        e, n = to_grid(*wgs84_to_osgb36(lat, lon), BNG)
        items = sorted(items, key=lambda w: -w.level)
        card = [(f"Weather warnings: {name}", "title")]
        for w in items[:4]:
            card.append((w.title, "warn" if w.level >= 2 else ""))
            if w.issued is not None:
                card.append((f"Issued {w.issued:%d/%m/%Y %H:%M}", ""))
        if items[0].description:
            d = items[0].description
            card.append((d if len(d) <= 240 else d[:237].rsplit(" ", 1)[0] + "...", ""))
        link = safe_link(items[0].link if len(items) == 1 else pages.get(code, "")) or safe_link(items[0].link)
        if link:
            card.append(("Right-click to open the Met Office's full warning", ""))
        card.append((CREDIT, ""))
        out.append(Stretch("weather", [(e / UNIT, (north - n) / UNIT)], items[0].level, card, WARNING_COLOURS,
                           link=link))
    out.sort(key=lambda s: s.level)
    return out


def summary(found: Sequence[WeatherWarning], shown: Sequence[Stretch]) -> str:
    from rstools.naming import plural
    if not found:
        return "Weather warnings: none in force in Great Britain. " + CREDIT
    return (f"Weather warnings: {plural(len(found), 'warning')} in {plural(len(shown), 'region')}. Right-click a "
            "disc to open the Met Office's full warning. " + CREDIT)
