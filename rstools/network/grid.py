"""Map grids for the network view's data: UTM zone 30N on WGS84 (Network Rail's track lines) to the British National
Grid on OSGB36 (the stations' places, NaPTAN), by the Ordnance Survey's published formulas ('A guide to coordinate
systems in Great Britain'): the Transverse Mercator projection both ways and a seven-parameter Helmert change of
datum, which is good to a few metres, far finer than the map is drawn. Used when the shipped track lines are made
(tracks.py), never while the app runs."""
from __future__ import annotations

import math
from typing import Tuple

# ellipsoids: (semi-major axis a, semi-minor axis b) in metres
WGS84 = (6378137.000, 6356752.3142)
AIRY1830 = (6377563.396, 6356256.909)

# projections: (ellipsoid, scale on the central meridian, true origin latitude and longitude in degrees,
# false easting, false northing)
UTM30N = (WGS84, 0.9996, 0.0, -3.0, 500000.0, 0.0)
BNG = (AIRY1830, 0.9996012717, 49.0, -2.0, 400000.0, -100000.0)

# WGS84 to OSGB36 (metres, parts per million, seconds of arc)
_TX, _TY, _TZ, _S, _RX, _RY, _RZ = -446.448, 125.157, -542.060, 20.4894, -0.1502, -0.2470, -0.8421


def _meridian(b: float, f0: float, n: float, phi: float, phi0: float) -> float:
    """M: the meridional arc from phi0 to phi (radians)."""
    d, s = phi - phi0, phi + phi0
    return b * f0 * ((1 + n + 5 / 4 * n ** 2 + 5 / 4 * n ** 3) * d
                     - (3 * n + 3 * n ** 2 + 21 / 8 * n ** 3) * math.sin(d) * math.cos(s)
                     + (15 / 8 * n ** 2 + 15 / 8 * n ** 3) * math.sin(2 * d) * math.cos(2 * s)
                     - 35 / 24 * n ** 3 * math.sin(3 * d) * math.cos(3 * s))


def to_grid(lat: float, lon: float, proj=BNG) -> Tuple[float, float]:
    """(easting, northing) of a latitude and longitude (degrees) on the projection's own ellipsoid."""
    (a, b), f0, lat0, lon0, e0, n0 = proj
    phi, lam, phi0, lam0 = map(math.radians, (lat, lon, lat0, lon0))
    e2 = 1 - b * b / (a * a)
    n = (a - b) / (a + b)
    s, c, t = math.sin(phi), math.cos(phi), math.tan(phi)
    nu = a * f0 / math.sqrt(1 - e2 * s * s)
    rho = a * f0 * (1 - e2) / (1 - e2 * s * s) ** 1.5
    eta2 = nu / rho - 1
    m = _meridian(b, f0, n, phi, phi0)
    i = m + n0
    ii = nu / 2 * s * c
    iii = nu / 24 * s * c ** 3 * (5 - t * t + 9 * eta2)
    iiia = nu / 720 * s * c ** 5 * (61 - 58 * t * t + t ** 4)
    iv = nu * c
    v = nu / 6 * c ** 3 * (nu / rho - t * t)
    vi = nu / 120 * c ** 5 * (5 - 18 * t * t + t ** 4 + 14 * eta2 - 58 * t * t * eta2)
    dl = lam - lam0
    north = i + ii * dl ** 2 + iii * dl ** 4 + iiia * dl ** 6
    east = e0 + iv * dl + v * dl ** 3 + vi * dl ** 5
    return east, north


MOST_ROUNDS = 100                   # the latitude settles in a few rounds for any place on Earth


def from_grid(east: float, north: float, proj=UTM30N) -> Tuple[float, float]:
    """(latitude, longitude) in degrees, on the projection's own ellipsoid, of an easting and northing (ValueError
    when they are not finite numbers, or the latitude does not settle)."""
    if not (math.isfinite(east) and math.isfinite(north)):
        raise ValueError(f"not a place on the grid: {east}, {north}")
    (a, b), f0, lat0, lon0, e0, n0 = proj
    phi0, lam0 = math.radians(lat0), math.radians(lon0)
    e2 = 1 - b * b / (a * a)
    n = (a - b) / (a + b)
    phi, m = phi0, 0.0
    for _ in range(MOST_ROUNDS):
        phi = (north - n0 - m) / (a * f0) + phi
        m = _meridian(b, f0, n, phi, phi0)
        if abs(north - n0 - m) < 0.00001:
            break
    else:
        raise ValueError(f"not a place on the grid: {east}, {north}")
    s, c, t = math.sin(phi), math.cos(phi), math.tan(phi)
    nu = a * f0 / math.sqrt(1 - e2 * s * s)
    rho = a * f0 * (1 - e2) / (1 - e2 * s * s) ** 1.5
    eta2 = nu / rho - 1
    vii = t / (2 * rho * nu)
    viii = t / (24 * rho * nu ** 3) * (5 + 3 * t * t + eta2 - 9 * t * t * eta2)
    ix = t / (720 * rho * nu ** 5) * (61 + 90 * t * t + 45 * t ** 4)
    x = 1 / (c * nu)
    xi = 1 / (c * 6 * nu ** 3) * (nu / rho + 2 * t * t)
    xii = 1 / (c * 120 * nu ** 5) * (5 + 28 * t * t + 24 * t ** 4)
    xiia = 1 / (c * 5040 * nu ** 7) * (61 + 662 * t * t + 1320 * t ** 4 + 720 * t ** 6)
    de = east - e0
    lat = phi - vii * de ** 2 + viii * de ** 4 - ix * de ** 6
    lon = lam0 + x * de - xi * de ** 3 + xii * de ** 5 - xiia * de ** 7
    return math.degrees(lat), math.degrees(lon)


def _cartesian(lat: float, lon: float, ell) -> Tuple[float, float, float]:
    a, b = ell
    e2 = 1 - b * b / (a * a)
    phi, lam = math.radians(lat), math.radians(lon)
    nu = a / math.sqrt(1 - e2 * math.sin(phi) ** 2)
    return (nu * math.cos(phi) * math.cos(lam), nu * math.cos(phi) * math.sin(lam),
            (1 - e2) * nu * math.sin(phi))


def _geodetic(x: float, y: float, z: float, ell) -> Tuple[float, float]:
    a, b = ell
    e2 = 1 - b * b / (a * a)
    p = math.hypot(x, y)
    phi = math.atan2(z, p * (1 - e2))
    for _ in range(10):
        nu = a / math.sqrt(1 - e2 * math.sin(phi) ** 2)
        phi = math.atan2(z + e2 * nu * math.sin(phi), p)
    return math.degrees(phi), math.degrees(math.atan2(y, x))


def wgs84_to_osgb36(lat: float, lon: float) -> Tuple[float, float]:
    """A WGS84 latitude and longitude as OSGB36 (the Helmert change, good to a few metres)."""
    x, y, z = _cartesian(lat, lon, WGS84)
    s = 1 + _S * 1e-6
    rx, ry, rz = (math.radians(r / 3600) for r in (_RX, _RY, _RZ))
    x2 = _TX + s * x - rz * y + ry * z
    y2 = _TY + rz * x + s * y - rx * z
    z2 = _TZ - ry * x + rx * y + s * z
    return _geodetic(x2, y2, z2, AIRY1830)


def utm30_to_bng(east: float, north: float) -> Tuple[float, float]:
    """A UTM zone 30N (WGS84) easting and northing as a British National Grid one (metres)."""
    lat, lon = from_grid(east, north, UTM30N)
    return to_grid(*wgs84_to_osgb36(lat, lon), BNG)
