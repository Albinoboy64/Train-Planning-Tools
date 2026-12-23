"""Network Rail's train service codes (CORPUS Train Service Codes, Rail Data Marketplace P-2f008356): what each
8-digit service code in Network Rail's timetable (CIF and the SCHEDULE feed) stands for, with its operator, so a
train is named by its service ('LONDON - BRIGHTON (SOUTHERN)', 'DBC UK: TUNSTEAD - WASHWOOD HEATH') and not only by
its headcode or operator code ('ZZ' for every freight company).

Network Rail's file (TSCyyyymmdd.xml.gz, weekly) lists each code once a year it was used (<TSCDataItem> with
TrainServiceCode, Year, TSCDescription, Sector, SubSector, SectorCode and TOCCode); the latest year's entry is the
one kept. The app ships a copy (service_codes.json.gz, made with `python -m rstools.livefeed.servicecodes FILE`); a
newer one put in place by Help > Data updates (rstools.dataupdates, kept in the settings folder), or a file chosen
there, is used in its place. The licence lets the list be shared."""
from __future__ import annotations

import gzip
import json
import os
import re
import zlib
from dataclasses import dataclass
from typing import Dict, Optional

from rstools.plainerror import because
from rstools import limits

HERE = os.path.dirname(os.path.abspath(__file__))
BUILT_IN = os.path.join(HERE, "service_codes.json.gz")
SOURCE = "Network Rail CORPUS Train Service Codes (Rail Data Marketplace)"
BUILT_IN_DATE = "20261204"         # the date of the file the built-in list was made from (TSC20261204)
NS = "{http://tempuri.org/XMLSchema.xsd}"


@dataclass(frozen=True)
class Service:
    code: str                           # '24747000'
    description: str                    # 'LONDON - BRIGHTON (SOUTHERN)', as Network Rail writes it
    operator: str = ""                  # the operator's two-letter code ('SN'; 'ZZ' for freight and others)
    sector: str = ""                    # TRUST's sector code ('54': GB Railfreight), which tells the 'ZZ' companies
    #                                     apart (rstools.trackmap.operators)


def _code(text) -> str:
    t = str(text or "").strip()
    return t if re.fullmatch(r"\d{8}", t) else ""


def read(path: str) -> Dict[str, Service]:
    """Network Rail's file (gzipped or not): each code's latest year. OSError (with the file's name) when it cannot
    be read or is not that list."""
    import xml.etree.ElementTree as ET
    from rstools import safexml
    name = os.path.basename(path)
    if not os.path.isfile(path):
        raise OSError(f"{name} could not be found.")
    limits.check_size(path, "SERVICE_CODES_MAX_BYTES", "train service codes list")
    found: Dict[str, tuple] = {}
    try:
        with open(path, "rb") as raw:
            zipped = raw.read(2) == b"\x1f\x8b"
        with (gzip.open(path, "rb") if zipped else open(path, "rb")) as fh:
            for _ev, el in safexml.iterparse(fh, name, "SERVICE_CODES_MAX_BYTES"):
                if el.tag != NS + "TSCDataItem":
                    continue
                code = _code(el.findtext(NS + "TrainServiceCode"))
                try:
                    year = int(el.findtext(NS + "Year") or 0)
                except ValueError:
                    year = 0
                if code and (code not in found or year >= found[code][0]):
                    found[code] = (year, (el.findtext(NS + "TSCDescription") or "").strip(),
                                   (el.findtext(NS + "TOCCode") or "").strip(), _sector(el.findtext(NS + "Sector")))
                el.clear()
    except (ET.ParseError, EOFError, zlib.error, gzip.BadGzipFile, safexml.UnsafeXMLError) as exc:
        raise OSError(f"{name} could not be read as Network Rail's train service codes list "
                      f"({because(exc)}).") from None
    if not found:
        raise OSError(f"{name} has no train service codes: choose Network Rail's TSC file "
                      "(CORPUS Train Service Codes, TSCyyyymmdd.xml.gz).")
    return {k: Service(k, d, op, sec) for k, (_y, d, op, sec) in found.items()}


def _sector(text) -> str:
    """A TRUST sector (up to three digits) as a plain number; anything else is none."""
    t = str(text or "").strip()
    return str(int(t)) if t.isascii() and t.isdecimal() and len(t) <= 3 else ""   # (ASCII digits only)


def save(codes: Dict[str, Service], out: str = BUILT_IN) -> str:
    """The list as the app ships it: {code: [description, operator, sector]}, gzipped, in code order (written
    safely)."""
    from rstools.fsutil import atomic_path
    data = {k: [codes[k].description, codes[k].operator, codes[k].sector] for k in sorted(codes)}
    with (atomic_path(out) as tmp, open(tmp, "xb") as raw,
          gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as fh):    # (no file name or time kept)
        fh.write(json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    return out


def _load_built_in(path: str = BUILT_IN) -> Dict[str, Service]:
    from rstools.fsutil import read_most
    try:
        with gzip.open(path, "rb") as fh:
            data = json.loads(read_most(fh, limits.get("SERVICE_CODES_MAX_BYTES")).decode("utf-8"))
    except (OSError, ValueError, EOFError):
        return {}
    out: Dict[str, Service] = {}
    for k, v in (data.items() if isinstance(data, dict) else ()):
        if _code(k) and isinstance(v, list) and len(v) >= 2:
            out[k] = Service(k, str(v[0]), str(v[1]), _sector(v[2]) if len(v) > 2 else "")
    return out


def _with_sectors(got: Dict[str, Service]) -> Dict[str, Service]:
    """A list kept by an older version (no sectors): each code's sector taken from the built-in list."""
    if not got or any(s.sector for s in got.values()):
        return got
    built = _load_built_in()
    return {k: Service(k, s.description, s.operator, built[k].sector) if k in built else s for k, s in got.items()}


_cache: Dict[str, Dict[str, Service]] = {}
_chosen: Optional[str] = None          # the file chosen in Settings, read once (forget() reads it again)


def codes(chosen: Optional[str] = None) -> Dict[str, Service]:
    """The list in use: the file chosen in Help > Data updates when it can be read, else the copy Data updates
    keeps, else the built-in one (each read once)."""
    global _chosen
    if chosen is None:
        if _chosen is None:
            from rstools.livefeed import account
            _chosen = account.service_codes_file()
        chosen = _chosen
    key = chosen or ""
    if key not in _cache:
        got: Dict[str, Service] = {}
        if chosen and os.path.isfile(chosen):
            try:
                got = read(chosen)
            except OSError:
                got = {}
        if not got:
            from rstools import dataupdates
            kept = dataupdates.in_use_path(dataupdates.SERVICE_CODES)
            got = _with_sectors(_load_built_in(kept)) if os.path.isfile(kept) else {}
        _cache[key] = got or _load_built_in()
    return _cache[key]


def forget() -> None:
    """Read the list again next time (after the file chosen changes)."""
    global _chosen
    _cache.clear()
    _chosen = None


def lookup(code: str, chosen: Optional[str] = None) -> Optional[Service]:
    c = _code(code)
    return codes(chosen).get(c) if c else None


def service_text(code: str, chosen: Optional[str] = None) -> str:
    """'Service 24747000: LONDON - BRIGHTON (SOUTHERN)' for a train's details ('Service 24747000' when the list does
    not have it; '' with no code)."""
    c = _code(code)
    if not c:
        return ""
    s = lookup(c, chosen)
    from rstools.fsutil import clean_cell
    return f"Service {c}: {clean_cell(s.description)}" if s and s.description else f"Service {c}"


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m rstools.livefeed.servicecodes",
                                 description="Make the built-in train service codes list from Network Rail's file")
    ap.add_argument("file", help="TSCyyyymmdd.xml.gz from CORPUS Train Service Codes (Rail Data Marketplace)")
    ap.add_argument("--out", default=BUILT_IN)
    a = ap.parse_args(argv)
    got = read(a.file)
    print(f"{len(got):,} service codes written to {save(got, a.out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
