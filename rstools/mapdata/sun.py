"""Sunrise and sunset anywhere in Great Britain, worked out in the app (the NOAA solar calculator's method: the
sun's declination and the equation of time for the day, then the hour angle at which its centre is 0.833 degrees
below the horizon, allowing for refraction and its size). Good to a minute or so, which is all the map needs: which
trains run in the dark, in autumn's railhead season above all. Times are UK clock time (GMT or BST)."""
from __future__ import annotations

import datetime as _dt
import math
from typing import Optional, Tuple

ZENITH = 90.833                     # degrees: the sun's centre at sunrise and sunset (refraction and its radius)


def _utc_offset(day: _dt.date) -> int:
    """Minutes ahead of UTC on that day in the UK: 60 from the last Sunday of March to the last Sunday of October."""
    def last_sunday(month: int) -> _dt.date:
        d = _dt.date(day.year, month, 31)
        return d - _dt.timedelta(days=(d.weekday() + 1) % 7)
    return 60 if last_sunday(3) <= day < last_sunday(10) else 0


def sun_times(lat: float, lon: float, day: _dt.date) -> Tuple[Optional[int], Optional[int]]:
    """(sunrise, sunset) as minutes past midnight, UK clock time; None for one that does not happen that day."""
    n = day.timetuple().tm_yday
    g = 2 * math.pi / 365 * (n - 1)                       # the fractional year (radians), at noon
    eqtime = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                       - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    phi = math.radians(lat)
    cos_h = (math.cos(math.radians(ZENITH)) / (math.cos(phi) * math.cos(decl))) - math.tan(phi) * math.tan(decl)
    if not -1 <= cos_h <= 1:
        return None, None                                 # (the sun never rises, or never sets)
    ha = math.degrees(math.acos(cos_h))
    noon = 720 - 4 * lon - eqtime                         # minutes past midnight UTC
    off = _utc_offset(day)
    return round(noon - 4 * ha + off), round(noon + 4 * ha + off)


def at_grid(east: float, north: float, day: _dt.date) -> Tuple[Optional[int], Optional[int]]:
    """sun_times at a British National Grid place (metres)."""
    from rstools.network.grid import BNG, from_grid
    lat, lon = from_grid(east, north, BNG)
    return sun_times(lat, lon, day)


def is_dark(minute: float, rise: Optional[int], set_: Optional[int]) -> bool:
    """Whether a time of day (minutes past midnight; past 24:00 wraps) is before sunrise or after sunset."""
    if rise is None or set_ is None:
        return False
    m = minute % 1440
    return m < rise or m >= set_


def words(rise: Optional[int], set_: Optional[int]) -> str:
    """'Sunrise 07:58, sunset 15:53 (7 h 55 min of daylight)'."""
    if rise is None or set_ is None:
        return "No sunrise or sunset today"
    span = set_ - rise
    return (f"Sunrise {rise // 60:02d}:{rise % 60:02d}, sunset {set_ // 60:02d}:{set_ % 60:02d} "
            f"({span // 60} h {span % 60} min of daylight)")
