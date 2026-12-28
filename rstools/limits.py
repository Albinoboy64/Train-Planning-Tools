"""Size limits for the files the app reads, kept in one place.

Each limit is far above the largest real planning file seen (noted beside it), so ordinary files are never refused:
the limits are there to stop a damaged or hostile file filling the PC's memory or disk, or a reader running for
hours. A limit can be raised (or lowered) without a new release in 'limits.json' in the app's data folder
(TrainPlanningTools-data), e.g. {"XML_MAX_BYTES": 8589934592}; only the names below are read, and only positive
whole numbers are used."""
from __future__ import annotations

import json
import os
from typing import Dict, Optional

MB = 1024 * 1024
GB = 1024 * MB

DEFAULTS: Dict[str, int] = {
    "XML_MAX_BYTES": 4 * GB,            # an Attune XML (the largest full-timetable export seen is ~400 MB)
    "XML_PART_MAX_BYTES": 512 * MB,     # an XML part inside an Office file (the largest real CWN part is ~100 MB)
    "VPT_MAX_BYTES": 1 * GB,            # an Attune VPT export (a full timetable is ~60 MB)
    "PDF_MAX_BYTES": 500 * MB,          # a PDF: Section 4, TPR, train prints (the largest seen is ~40 MB)
    "PDF_MAX_PAGES": 20000,             # pages in one PDF (a whole Section 4 book is ~1,500)
    "TRACKMAP_MAX_BYTES": 2 * GB,       # a track map kept from a diagram PDF, unpacked (far larger than real ones)
    "XLS_MAX_BYTES": 512 * MB,          # an older Excel .xls CWN (the 65,536-row format limit keeps real ones small)
    "CSV_MAX_BYTES": 256 * MB,          # a train list exported as CSV (a full timetable's list is ~20 MB)
    "ZIP_PART_LIMIT": 512 * MB,         # one part of an Office file, unpacked (the largest real CWN part ~100 MB)
    "ZIP_TOTAL_LIMIT": 2 * GB,          # a whole Office file, unpacked
    "ZIP_RATIO_LIMIT": 200,             # unpacked / packed size of a part, or a whole file, over 50 MB (real: ~41)
    "ZIP_RATIO_FROM": 50 * MB,          # the size (a part's or the whole's) from which it is checked
    "ZIP_MAX_ENTRIES": 50000,           # parts in one Office file (a 300-tab CWN has ~1,000)
    "OFFICE_MAX_BYTES": 1 * GB,         # an Office file on disk, packed (the largest real CWN is ~60 MB)
    "META_MAX_BYTES": 256 * MB,         # the comparison data hidden in an output, unpacked (real ones are a few MB)
    "SETTINGS_MAX_BYTES": 64 * MB,      # the app's settings.json (real ones are well under 1 MB)
    "SETTINGS_CSV_MAX_BYTES": 16 * MB,  # a fleet, depot or units CSV kept in the data folder (real ones are a few KB)
    "PASTE_MAX_ROWS": 5000,             # rows pasted into a Settings list at once (the longest built-in list has 136)
    "PROGRESS_MAX_BYTES": 64 * MB,      # a saved Side by side progress file (real ones are well under 1 MB)
    "BERTH_NOTES_MAX_BYTES": 16 * MB,   # the berthing chart notes edited in the app (real ones are a few KB)
    "BERTH_NOTE_CHARS": 1000,           # one berthing chart note (the longest in a real chart is ~200 characters)
    "BERTH_SET_MAX_BYTES": 16 * MB,     # a berthing location set saved in the app (real ones are well under 1 MB)
    "RULESET_MAX_BYTES": 256 * MB,      # a saved Section 4 rule set, unpacked (a whole book's rules are ~5 MB)
    "CIF_MAX_BYTES": 2 * GB,            # a Network Rail CIF / MCA file (a full weekly extract is ~600 MB)
    "LOADINGS_MAX_ROWS": 10_000_000,    # counts in one of GTR's passenger loading files (a period's is ~650,000)
    "CONSISTS_MAX_BYTES": 2 * GB,       # a day of the PTAC archive (a day's file is ~60 MB gzipped)
    "CONSISTS_MAX_MESSAGES": 2_000_000,  # messages in a day of the PTAC archive (a weekday has ~52,000)
    "DELAYS_MAX_BYTES": 4 * GB,         # Network Rail's delay attribution file, unpacked (a year of every operator is
    #                                     ~1 GB as CSV)
    "WEB_LAYER_MAX_BYTES": 32 * MB,     # one answer for a map layer from the web: engineering works, flood or weather
    #                                     warnings (real ones are well under 1 MB)
    "KB_STATIONS_MAX_BYTES": 256 * MB,  # National Rail's stations feed (every station's details, as XML)
    "HSP_MAX_BYTES": 64 * MB,           # one HSP answer (a month of a busy corridor's trains is ~1 MB)
    "HSP_MAX_TRAINS": 20_000,           # runs asked for in one HSP report (a month of BTN-VIC peaks is ~1,500)
    "HSP_MAX_DAYS": 366,                # days in one HSP report
    "SERVICE_CODES_MAX_BYTES": 256 * MB,  # Network Rail's train service codes list, unpacked (~10 MB)
    "DELAY_REASONS_MAX_BYTES": 16 * MB,  # the late running reasons: the wiki page (~85 KB) or the built-in list
    #                                     (~10 KB, unpacked)
    "IMPORT_KEEP_MAX_BYTES": 4 * GB,    # a file copied into 'Imported files' (as large as the largest XML read)
    "IMPORT_TOTAL_MAX_BYTES": 2 * GB,   # every copy in 'Imported files' together (least recently used go first)
    "UPDATE_MAX_BYTES": 1 * GB,        # an update download, whatever size GitHub says (the zip is under 70 MB)
    "BPLAN_MAX_BYTES": 1 * GB,          # a BPLAN geography file (the whole network is ~90 MB)
    "TPS_MAX_BYTES": 8 * GB,            # Network Rail's TPS network model XML, unpacked (the whole network is ~650 MB)
    "OSM_MAX_BYTES": 4 * GB,            # an OpenStreetMap extract (Great Britain's is ~2.2 GB)
    "LIVE_REFERENCE_MAX_BYTES": 1 * GB,  # Network Rail's SMART or CORPUS reference file (each is tens of MB)
    "LIVE_KEPT_MAX_BYTES": 256 * MB,     # real train times kept a day (a day of every operator is ~60 MB)
    "LIVE_SCHEDULE_MAX_BYTES": 4 * GB,   # Network Rail's full daily timetable (SCHEDULE), gzipped
    "LIVE_SIGNALLING_MAX_BYTES": 64 * MB,  # the signalling meanings learned (every area of Great Britain: ~10 MB)
    "LIVE_RECORDING_MAX_BYTES": 1 * GB,  # a day's train describer recording, gzipped (all of Great Britain: ~100 MB)
    "BASEMAP_MAX_BYTES": 96 * MB,        # the background map, unpacked (the shipped one is ~25 MB)
    "STATIONS_MAX_BYTES": 16 * MB,      # the network view's station places, unpacked (the shipped list is ~250 KB)
    "NETWORK_DATA_MAX_BYTES": 256 * MB,  # a shipped network layer, unpacked (TPS, tracks, OpenStreetMap...: the
    #                                     largest, TPS, is ~13 MB)
    "APPENDIX_MAX_BYTES": 256 * MB,     # the Sectional Appendix books read, kept unpacked (a whole set is tens of MB)
    "STOMP_FRAME_MAX_BYTES": 8 * MB,    # one message from Network Rail's live feeds (real ones are a few KB)
    "LIVE_REFERENCE_UNPACKED_MAX_BYTES": 2 * GB,  # SMART or CORPUS unpacked (each is under 100 MB)
    "PBF_HEADER_MAX_BYTES": 64 * 1024,  # one block header of an OpenStreetMap PBF (the format's own limit)
    "PBF_BLOB_MAX_BYTES": 32 * MB,      # one block of an OpenStreetMap PBF, packed or unpacked (the format's own
    #                                     limit)
    "BACKUP_MAX_BYTES": 500_000_000,    # a backup of the data folder, unpacked, made or restored (real ones are a
    #                                     few MB to tens of MB)
    "TRACK_MODEL_PART_MAX_BYTES": 2 * GB,  # one layer of Network Rail's track model shapefiles, unpacked (the
    #                                       largest is about 45 MB)
    "RUN_RECORD_MAX_BYTES": 1 * GB,     # a month of the real running record, unpacked (a month of GTR's trains is
    #                                     about 100 MB)
}
FILE_NAME = "limits.json"

_cache: Optional[Dict[str, int]] = None


def _overrides() -> Dict[str, int]:
    try:
        from .branding import settings_dir
        with open(os.path.join(settings_dir(), FILE_NAME), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError, RecursionError):      # (nested too deeply: it once stopped every reader)
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items()
            if k in DEFAULTS and isinstance(v, int) and not isinstance(v, bool) and v > 0}


def get(name: str) -> int:
    """The limit `name` (one of DEFAULTS), with any override from limits.json (read once)."""
    global _cache
    if _cache is None:
        _cache = {**DEFAULTS, **_overrides()}
    return _cache[name]


def current() -> Dict[str, int]:
    """Every limit now in force (to hand to a helper process, see use)."""
    return {name: get(name) for name in DEFAULTS}


def use(values: Optional[Dict[str, int]]):
    """Use these limits (from current() in the app) instead of reading limits.json again."""
    global _cache
    if values:
        _cache = {**DEFAULTS, **values}


def reload():
    """Forget the limits read, so limits.json is read again (tests, or after editing it)."""
    global _cache
    _cache = None


def size_text(n: int) -> str:
    """A size as '2 GB', '1.5 GB', '500 MB' or '3 KB'."""
    if n >= GB:
        return f"{n // GB} GB" if n % GB == 0 else f"{n / GB:.1f} GB"
    return f"{n // MB} MB" if n >= MB else f"{max(1, n // 1024)} KB"


# each limit as Settings > File limits names it (and the messages that refuse a file)
LABELS = {"XML_MAX_BYTES": "Attune XML", "XML_PART_MAX_BYTES": "XML inside an Excel or Word file",
          "VPT_MAX_BYTES": "VPT", "PDF_MAX_BYTES": "PDF", "PDF_MAX_PAGES": "PDF pages",
          "TRACKMAP_MAX_BYTES": "Saved track map (unpacked)", "XLS_MAX_BYTES": "Older Excel (.xls) CWN",
          "CSV_MAX_BYTES": "Train list (CSV)", "ZIP_PART_LIMIT": "One part of an Excel or Word file (unpacked)",
          "ZIP_TOTAL_LIMIT": "Whole Excel or Word file (unpacked)",
          "ZIP_RATIO_LIMIT": "Times a part or file may grow when unpacked",
          "ZIP_RATIO_FROM": "Smallest size checked for growth", "META_MAX_BYTES": "Comparison data kept in an output",
          "SETTINGS_MAX_BYTES": "Settings file",
          "SETTINGS_CSV_MAX_BYTES": "Settings list (fleet, depots...)", "PROGRESS_MAX_BYTES": "Side by side progress",
          "PASTE_MAX_ROWS": "Rows pasted into a Settings list at once",
          "BERTH_NOTES_MAX_BYTES": "Berthing notes", "BERTH_NOTE_CHARS": "Characters in one berthing note",
          "BERTH_SET_MAX_BYTES": "Berthing location set", "CIF_MAX_BYTES": "Network Rail CIF",
          "LOADINGS_MAX_ROWS": "Counts in a GTR loading file",
          "CONSISTS_MAX_BYTES": "PTAC archive file", "CONSISTS_MAX_MESSAGES": "Messages in a PTAC archive file",
          "DELAYS_MAX_BYTES": "Network Rail delay file",
          "WEB_LAYER_MAX_BYTES": "Map layer from the web (works, warnings, station usage)",
          "KB_STATIONS_MAX_BYTES": "National Rail's station details",
          "HSP_MAX_BYTES": "One HSP answer", "HSP_MAX_TRAINS": "Runs in one HSP report",
          "HSP_MAX_DAYS": "Days in one HSP report", "SERVICE_CODES_MAX_BYTES": "Train service codes list",
          "DELAY_REASONS_MAX_BYTES": "Late running reasons list",
          "UPDATE_MAX_BYTES": "Update download", "STATIONS_MAX_BYTES": "Network station locations (unpacked)",
          "BPLAN_MAX_BYTES": "BPLAN file", "TPS_MAX_BYTES": "TPS network model",
          "OSM_MAX_BYTES": "OpenStreetMap file",
          "LIVE_REFERENCE_MAX_BYTES": "Live trains reference file", "LIVE_KEPT_MAX_BYTES": "Live records of one day",
          "LIVE_SCHEDULE_MAX_BYTES": "Live trains timetable file",
          "LIVE_SIGNALLING_MAX_BYTES": "Live trains signalling learned",
          "LIVE_RECORDING_MAX_BYTES": "One day's train describer recording", "BASEMAP_MAX_BYTES": "Background map",
          "IMPORT_KEEP_MAX_BYTES": "File kept in Imported files",
          "ZIP_MAX_ENTRIES": "Parts in one Excel or Word file",
          "IMPORT_TOTAL_MAX_BYTES": "All of Imported files together",
          "OFFICE_MAX_BYTES": "Excel or Word file", "RULESET_MAX_BYTES": "Saved Section 4 rule set",
          "NETWORK_DATA_MAX_BYTES": "Network map data (unpacked)",
          "APPENDIX_MAX_BYTES": "Sectional Appendix books read (unpacked)",
          "STOMP_FRAME_MAX_BYTES": "One Live trains feed message",
          "LIVE_REFERENCE_UNPACKED_MAX_BYTES": "Live trains reference file (unpacked)",
          "PBF_BLOB_MAX_BYTES": "One block of an OpenStreetMap file",
          "PBF_HEADER_MAX_BYTES": "One block header of an OpenStreetMap file",
          "BACKUP_MAX_BYTES": "Backup of the data folder (unpacked)",
          "TRACK_MODEL_PART_MAX_BYTES": "One track model layer (unpacked)",
          "RUN_RECORD_MAX_BYTES": "A month of the running record (unpacked)"
          }


def label(name: str) -> str:
    """A limit's name in Settings > File limits."""
    return LABELS.get(name, name)


class TooLargeError(OSError):           # an OSError, so every reader reports it as an unreadable file
    pass


def check_size(path: str, name: str, what: str = "file") -> int:
    """The file's size, after checking it is not over the limit `name`; raises TooLargeError if it is."""
    size = os.path.getsize(path)
    limit = get(name)
    if size > limit:
        raise TooLargeError(f"'{os.path.basename(path)}' is {size_text(size)}, larger than any real {what} "
                            f"(the limit is {size_text(limit)}), so it was not opened. If it is genuine, raise "
                            f"'{label(name)}' in Settings > File limits.")
    return size


def over(name: str) -> str:
    """'larger than the 64.0 MB the File limits allow ('One HSP answer' in Settings > File limits)', to follow what is
    too large in a message: the limit named, so it can be found and raised."""
    return f"larger than the {size_text(get(name))} the File limits allow ('{label(name)}' in Settings > File limits)"


def check_pages(count: int, path: str):
    """Refuse a PDF with more pages than PDF_MAX_PAGES."""
    limit = get("PDF_MAX_PAGES")
    if count > limit:
        raise TooLargeError(f"'{os.path.basename(path)}' has {count:,} pages, more than any real planning PDF "
                            f"(the limit is {limit:,}), so it was not read. If it is genuine, raise "
                            f"'{label('PDF_MAX_PAGES')}' in Settings > File limits.")


def check_pdf(path: str):
    """A PDF's size, checked before it is opened."""
    check_size(path, "PDF_MAX_BYTES", "PDF")
