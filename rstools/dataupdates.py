"""Data updates (Help > Data updates...): the reference lists Network Rail publishes, kept up to date on this PC
without waiting for a release of the app.

- CORPUS (location codes) and SMART (train describer berths) are fetched with the planner's own Network Rail open
  data account (Settings > Accounts and keys). Live names places and places trains with them, and the capacity
  report's station codes (GTR's loadings, CRS -> TIPLOCs) are made again from CORPUS, as the built-in list is.
- A planner may use their own copy of any of the three instead (chosen in the Data updates window: own_file,
  set_own_file); the account's files are then not fetched.
- Train service codes (CORPUS Train Service Codes) are a Rail Data Marketplace product. The Marketplace lets a
  subscriber download its files only through its website (or an automatic transfer to the subscriber's own cloud
  storage), so the app cannot fetch them itself: it looks for the newest TSCyyyymmdd.xml.gz in the Downloads folder
  and offers it when it is newer than the list in use.

A check downloads the account's files into a folder of its own (`pending`) and keeps one only when it differs from
the file in use; applying an update reads it first (a file that cannot be read is never put in place), then moves
it into place and works out what changed. What is kept, in the settings folder's livefeed folder: the files in use,
and data_updates.json (when each list was last checked and updated, its date, and what changed last time)."""
from __future__ import annotations

import datetime as _dt
import gzip
import hashlib
import os
import re
import shutil
import time
import zlib
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

from rstools.naming import plural

STATE = "data_updates.json"
CHECK_EVERY = 20 * 3600          # seconds: the start-up check runs at most about once a day
EXAMPLES = 8                     # items named in a summary for each kind of change

CORPUS, SMART, SERVICE_CODES = "corpus", "smart", "service_codes"
NAMES = {CORPUS: "Location codes (CORPUS)", SMART: "Train describer berths (SMART)",
         SERVICE_CODES: "Train service codes"}
USES = {CORPUS: "Live trains' location names and the capacity report's station codes",
        SMART: "where Live trains places trains",
        SERVICE_CODES: "the service each train runs, in Live trains and the train details"}
MARKETPLACE_PAGE = ("https://raildata.org.uk/dashboard/dataProduct/P-2f008356-597c-4c12-8857-e9b5ece317eb/"
                    "dataFiles")
TSC_NAME = re.compile(r"^TSC(\d{8})(?: ?\(\d+\))?\.xml(?:\.gz)?$", re.IGNORECASE)


@dataclass
class Found:
    """A newer list found by a check: its file (downloaded into the pending folder, or in Downloads)."""
    key: str
    path: str
    dated: str = ""              # 'yyyymmdd' when the file says (train service codes); '' for the account's files

    @property
    def name(self) -> str:
        return NAMES[self.key]


@dataclass
class Change:
    """What an update changed in one list: a line for each kind of change ('12 locations added: ...')."""
    key: str
    lines: List[str] = field(default_factory=list)

    @property
    def name(self) -> str:
        return NAMES[self.key]


# --------------------------------------------------------------------------- #
# where things are kept
# --------------------------------------------------------------------------- #
def folder() -> str:
    from rstools.livefeed import download
    return download.store_dir()


def in_use_path(key: str, where: Optional[str] = None) -> str:
    """The kept file a list is read from (it may not be there yet)."""
    return os.path.join(where or folder(), {CORPUS: "corpus.json.gz", SMART: "smart.json.gz",
                                            SERVICE_CODES: "service_codes.json.gz"}[key])


def crs_path(where: Optional[str] = None) -> str:
    """The capacity report's station codes made from the kept CORPUS (used in place of the built-in list)."""
    return os.path.join(where or folder(), "crs.json.gz")


def pending_dir(where: Optional[str] = None) -> str:
    return os.path.join(where or folder(), "pending")


def read_state(where: Optional[str] = None) -> dict:
    from rstools.fsutil import read_json
    try:
        data = read_json(os.path.join(where or folder(), STATE), "SETTINGS_CSV_MAX_BYTES", "data updates file")
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_state(data: dict, where: Optional[str] = None) -> None:
    from rstools.fsutil import write_json
    base = where or folder()
    os.makedirs(base, exist_ok=True)
    write_json(os.path.join(base, STATE), data)


def _sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def due(where: Optional[str] = None, now: Optional[float] = None) -> bool:
    """The start-up check has not run for about a day."""
    try:
        last = float(read_state(where).get("checked", 0) or 0)
    except (TypeError, ValueError):
        last = 0.0
    return (now if now is not None else time.time()) - last >= CHECK_EVERY


def day_text(yyyymmdd: str) -> str:
    """'20261204' -> '04/12/2026' ('' when it is not a date)."""
    try:
        return _dt.datetime.strptime(yyyymmdd, "%Y%m%d").strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return ""


def _stamp_text(when) -> str:
    try:
        return time.strftime("%d/%m/%Y", time.localtime(float(when)))
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


# --------------------------------------------------------------------------- #
# the list in use
# --------------------------------------------------------------------------- #
def service_codes_date(where: Optional[str] = None) -> str:
    """The date of the train service codes list in use ('yyyymmdd'): your own file chosen in Data updates (its
    name's date, else the day it was saved, so a planner's own list renamed is not taken for an old one), else the
    kept copy's, else the built-in list's."""
    from rstools.livefeed import account, servicecodes
    chosen = account.service_codes_file()
    if chosen and os.path.isfile(chosen):
        m = TSC_NAME.match(os.path.basename(chosen))
        if m:
            return m.group(1)
        import time
        return time.strftime("%Y%m%d", time.localtime(os.path.getmtime(chosen)))
    kept = read_state(where).get(SERVICE_CODES, {})
    if os.path.isfile(in_use_path(SERVICE_CODES, where)) and isinstance(kept, dict) and kept.get("dated"):
        return str(kept["dated"])
    return servicecodes.BUILT_IN_DATE


def in_use_text(key: str, where: Optional[str] = None) -> str:
    """'From 04/12/2026', 'Updated 10/12/2026', 'Built in' or 'Not on this PC yet': for the Data updates window."""
    if key == SERVICE_CODES:
        dated = service_codes_date(where)
        from rstools.livefeed import account
        own = account.service_codes_file()
        if own and os.path.isfile(own):
            return f"Your own file, from {day_text(dated)}" if dated else "Your own file"
        gone = " (your own file is not there)" if own else ""
        if os.path.isfile(in_use_path(key, where)):
            return (f"From {day_text(dated)}" if dated else "Kept on this PC") + gone
        return (f"Built in, from {day_text(dated)}" if dated else "Built in") + gone
    from rstools.livefeed import account
    smart, corpus = account.files()
    own = corpus if key == CORPUS else smart
    if own:
        return "Your own file" if os.path.isfile(own) else "Your own file is not there"
    path = in_use_path(key, where)
    if not os.path.isfile(path):
        return "Built in" if key == CORPUS else "Not on this PC yet"
    return f"Updated {_stamp_text(os.path.getmtime(path))}"


OWN_HINT = {CORPUS: "Fetched each week with your account", SMART: "Fetched each week with your account",
            SERVICE_CODES: "Built-in list, or the newest kept on this PC"}
OWN_FILTER = {CORPUS: "CORPUS (*.json *.gz);;All files (*)", SMART: "SMART (*.json *.gz);;All files (*)",
              SERVICE_CODES: "Train service codes (*.xml *.gz *.json);;All files (*)"}


def own_file(key: str) -> str:
    """The planner's own copy of a list, used in place of the kept one ('' for none)."""
    from rstools.livefeed import account
    if key == SERVICE_CODES:
        return account.service_codes_file()
    smart, corpus = account.files()
    return corpus if key == CORPUS else smart


class NotThatList(ValueError):
    """A file chosen as the planner's own copy of a list that is not that list (its words are for the planner)."""


def _check_own(key: str, path: str) -> None:
    """NotThatList unless the file is Network Rail's list `key` (CORPUS or SMART)."""
    field, column, kind = (("TIPLOCDATA", "TIPLOC", "CORPUS") if key == CORPUS else ("BERTHDATA", "TOBERTH", "SMART"))
    try:
        good = any(column in r for r in _rows(path, field))
    except (OSError, ValueError, EOFError, zlib.error):
        good = False
    if not good:
        raise NotThatList(f"{NAMES[key]}: {os.path.basename(path)} is not Network Rail's {kind} file, so the list in "
                          "use was not changed. Choose the file downloaded from Network Rail (JSON, gzipped or not).")


def set_own_file(key: str, path: str) -> str:
    """Use the planner's own copy of a list ('' goes back to the kept or built-in one). Returns what to say. The file
    is read first: NotThatList, and nothing is changed, when it is not that list. OSError when the settings folder
    cannot be written."""
    from rstools.livefeed import account
    path = (path or "").strip().strip('"')
    if key == SERVICE_CODES:
        from rstools.livefeed import servicecodes
        try:
            codes = len(servicecodes.read(path)) if path else 0
        except OSError as exc:
            raise NotThatList(f"Train service codes: {exc} The list in use was not changed.") from None
        account.set_service_codes_file(path)
        servicecodes.forget()
        return (f"Train service codes: your own file has {plural(codes, 'code')}." if path else
                "Train service codes: the kept or built-in list is used again.")
    if path:
        _check_own(key, path)
    smart, corpus = account.files()
    account.set_files(path if key == SMART else smart, path if key == CORPUS else corpus)
    name = NAMES[key]
    return (f"{name}: your own file is used. Live trains uses it the next time it is switched on." if path else
            f"{name}: the list fetched with your account is used again.")


# --------------------------------------------------------------------------- #
# checking
# --------------------------------------------------------------------------- #
def newest_service_codes(places: List[str], since: str) -> Optional[Found]:
    """The newest TSCyyyymmdd.xml(.gz) in the folders given that is newer than `since` ('yyyymmdd')."""
    best: Optional[Tuple[str, str]] = None
    for place in places:
        try:
            names = os.listdir(place)
        except OSError:
            continue
        for name in names:
            m = TSC_NAME.match(name)
            path = os.path.join(place, name)
            if m and os.path.isfile(path) and m.group(1) > (since or "") and (best is None or m.group(1) > best[0]):
                best = (m.group(1), path)
    return Found(SERVICE_CODES, best[1], best[0]) if best else None


def check(email: str, password: str, where: Optional[str] = None, downloads: Optional[List[str]] = None,
          stop: Callable[[], bool] = lambda: False, progress: Callable[[str], None] = lambda text: None,
          now: Optional[float] = None) -> Tuple[List[Found], List[str]]:
    """Look for newer lists: (what was found, problems in words). CORPUS and SMART are fetched with the account
    (when one is saved and no file of the planner's own is chosen for them in Settings); train service codes are
    looked for in `downloads` (the Downloads folder). A failure every fetch would meet (Network Rail not reached,
    the account refused) leaves the rest unasked. A check stopped part way records nothing (the last check's finds
    stay waiting)."""
    from rstools.fsutil import downloads_dir
    from rstools.livefeed import account, download
    found: List[Found] = []
    problems: List[str] = []
    base = where or folder()
    smart_own, corpus_own = account.files()
    if email and password:
        pend = pending_dir(base)
        os.makedirs(pend, exist_ok=True)
        wanted = [(key, kind) for key, kind, own in ((CORPUS, "CORPUS", corpus_own), (SMART, "SMART", smart_own))
                  if not own]
        for n, (key, kind) in enumerate(wanted):
            if stop():
                break
            progress(f"Fetching Network Rail's {kind} file...")
            try:
                got = download.fetch(email, password, download.REFERENCE_URL.format(kind=kind),
                                     f"{key}.json.gz", pend, "LIVE_REFERENCE_MAX_BYTES", stop=stop)
            except download.GiveUp as exc:
                if not stop():
                    rest = [NAMES[k] for k, _kind in wanted[n:]]
                    named = " and ".join([rest[0]] + [r[0].lower() + r[1:] for r in rest[1:]])
                    problems.append(f"{named} {'were' if len(rest) > 1 else 'was'} not checked: {exc}")
                break
            except OSError as exc:
                if stop():
                    break
                problems.append(f"{NAMES[key]}: {download.in_words(exc)}")
                continue
            kept = in_use_path(key, base)
            if os.path.isfile(kept) and _sha(kept) == _sha(got):
                os.remove(got)
            else:
                found.append(Found(key, got))
    else:
        problems.append("Location codes and berths are kept up to date with your own Network Rail open data account."
                        " Add it in Settings > Accounts and keys.")
    if stop():
        return found, problems
    progress("Looking for a newer train service codes file...")
    tsc = newest_service_codes(downloads if downloads is not None else [downloads_dir()],
                               service_codes_date(base))
    if tsc is not None:
        found.append(tsc)
    state = read_state(base)
    state["checked"] = now if now is not None else time.time()
    state["found"] = [{"key": f.key, "path": f.path, "dated": f.dated} for f in found]
    _write_state(state, base)
    return found, problems


def waiting(where: Optional[str] = None) -> List[Found]:
    """What the last check found and has not been applied yet (its file still there)."""
    out = []
    for item in read_state(where).get("found", []) or []:
        if isinstance(item, dict) and item.get("key") in NAMES and os.path.isfile(str(item.get("path", ""))):
            out.append(Found(str(item["key"]), str(item["path"]), str(item.get("dated", ""))))
    return out


# --------------------------------------------------------------------------- #
# what changed
# --------------------------------------------------------------------------- #
def _rows(path: Optional[str], key: str) -> List[dict]:
    if not path or not os.path.isfile(path):
        return []
    from rstools.livefeed.model import reference_rows as rows
    return rows(path, key)


def _named(items: List[str]) -> str:
    shown = ", ".join(items[:EXAMPLES])
    return shown + (f" and {len(items) - EXAMPLES:,} more" if len(items) > EXAMPLES else "")


def _compare(old: Dict[str, object], new: Dict[str, object], word: str, many: str = "",
             label: Callable[[str], str] = lambda k: k) -> List[str]:
    added = sorted(k for k in new if k not in old)
    gone = sorted(k for k in old if k not in new)
    moved = sorted(k for k in new if k in old and new[k] != old[k])
    lines = []
    for keys, what in ((added, "added"), (gone, "removed"), (moved, "changed")):
        if keys:
            lines.append(f"{plural(len(keys), word, many)} {what}: {_named([label(k) for k in keys])}")
    return lines


def corpus_changes(old: Optional[str], new: str) -> List[str]:
    def table(path):
        return {str(r.get("TIPLOC", "")).strip(): (str(r.get("STANOX", "")).strip(), str(r.get("3ALPHA", "")).strip(),
                                                   str(r.get("NLCDESC", "")).strip())
                for r in _rows(path, "TIPLOCDATA") if str(r.get("TIPLOC", "")).strip()}
    before, after = table(old), table(new)
    if old is None:
        return [f"{plural(len(after), 'location')}: the first copy kept on this PC"]

    def label(tip: str) -> str:
        name = (after.get(tip) or before.get(tip) or ("", "", ""))[2]
        return f"{tip} ({name.title()})" if name else tip
    return _compare(before, after, "location", label=label)


def smart_changes(old: Optional[str], new: str) -> List[str]:
    def table(path):
        out: Dict[str, object] = {}
        for r in _rows(path, "BERTHDATA"):
            area = str(r.get("TD", "")).strip()
            key = f"{area} {str(r.get('FROMBERTH', '')).strip()}-{str(r.get('TOBERTH', '')).strip()}"
            out[key] = (str(r.get("STANOX", "")).strip(), str(r.get("PLATFORM", "")).strip(),
                        str(r.get("EVENT", "")).strip(), str(r.get("TOLINE") or r.get("FROMLINE") or "").strip())
        return out
    before, after = table(old), table(new)
    if old is None:
        count = len({k.split(" ", 1)[0] for k in after})
        return [f"{plural(len(after), 'berth step')} in {plural(count, 'train describer area')}: the first copy "
                "kept on this PC"]
    lines = _compare(before, after, "berth step")
    areas = sorted({k.split(" ", 1)[0] for k in set(before) ^ set(after)} |
                   {k.split(" ", 1)[0] for k in after if k in before and after[k] != before[k]})
    if areas:
        lines.append(f"In {plural(len(areas), 'train describer area')}: {_named(areas)}")
    return lines


def service_code_changes(old: Dict[str, object], new: Dict[str, object]) -> List[str]:
    def label(code: str) -> str:
        s = new.get(code) or old.get(code)
        return f"{code} ({getattr(s, 'description', '')})" if getattr(s, "description", "") else code
    return _compare(old, new, "service code", label=label)


def _crs_changes(old: Dict[str, List[str]], new: Dict[str, List[str]]) -> List[str]:
    return [f"Capacity report station codes: {line[0].lower()}{line[1:]}"
            for line in _compare(dict(old), dict(new), "station code")]


# --------------------------------------------------------------------------- #
# applying
# --------------------------------------------------------------------------- #
def apply(found: List[Found], where: Optional[str] = None,
          progress: Callable[[str], None] = lambda text: None) -> Tuple[List[Change], List[str]]:
    """Put each newer list in place, after reading it: (what changed, problems in words). A list that cannot be read
    is left as it was."""
    base = where or folder()
    os.makedirs(base, exist_ok=True)
    state = read_state(base)
    changes: List[Change] = []
    problems: List[str] = []
    done = set()
    for f in found:
        progress(f"Updating {NAMES[f.key].lower()}...")
        done.add(f.key)                                 # (a list that failed is not offered again until a new check)
        try:
            change = _apply_one(f, base, state)
        except (OSError, ValueError, KeyError, EOFError, gzip.BadGzipFile) as exc:
            problems.append(f"{f.name}: {exc} The list in use is unchanged.")
            continue
        changes.append(change)
    state["found"] = [item for item in state.get("found", []) or []
                      if isinstance(item, dict) and item.get("key") not in done]
    if changes:
        state["changes"] = [{"key": c.key, "lines": c.lines} for c in changes]
        state["updated"] = time.time()
    _write_state(state, base)
    forget()
    return changes, problems


def _apply_one(f: Found, base: str, state: dict) -> Change:
    kept = in_use_path(f.key, base)
    if f.key == SERVICE_CODES:
        from rstools.livefeed import account, servicecodes
        new = servicecodes.read(f.path)                                  # (OSError when it is not that list)
        old = servicecodes.codes()
        servicecodes.save(new, kept)
        lines = service_code_changes(dict(old), dict(new)) or ["No codes changed."]
        own = account.service_codes_file()
        if own:                                         # (the newer list is used in place of the older own file)
            account.set_service_codes_file("")
            lines.append(f"Used in place of your own file chosen in Data updates "
                         f"({os.path.basename(own)}).")
        state[SERVICE_CODES] = {"dated": f.dated, "updated": time.time()}
        return Change(f.key, lines)
    if f.key == CORPUS:
        from rstools.statspack import loadings
        rows = _rows(f.path, "TIPLOCDATA")
        if not rows:
            raise OSError("The file Network Rail sent has no locations.")
        table, _gone = loadings.near_station(loadings.from_corpus(f.path))
        lines = corpus_changes(kept if os.path.isfile(kept) else None, f.path)
        before = loadings.crs_table()
        _move(f.path, kept)
        loadings.write_crs(table, crs_path(base))
        lines += _crs_changes(before, table)
    else:
        if not _rows(f.path, "BERTHDATA"):
            raise OSError("The file Network Rail sent has no berths.")
        lines = smart_changes(kept if os.path.isfile(kept) else None, f.path)
        _move(f.path, kept)
    state[f.key] = {"updated": time.time()}
    return Change(f.key, lines or ["No entries changed."])


def _move(src: str, dest: str) -> None:
    """Put a checked file in place (the old one replaced only once the new one is whole on the disk)."""
    from rstools.fsutil import flush_to_disk
    flush_to_disk(src)
    try:
        os.replace(src, dest)
    except OSError:                                     # (another drive: copied, then taken away)
        from rstools.fsutil import temp_path
        tmp = temp_path(dest)                           # (a new, unique name: never one already there)
        try:
            with open(src, "rb") as fh, open(tmp, "xb") as out:
                shutil.copyfileobj(fh, out, 1024 * 1024)
            flush_to_disk(tmp)
            os.replace(tmp, dest)
        except BaseException:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise
        os.remove(src)


def forget() -> None:
    """Read every list again next time it is needed (after an update)."""
    from rstools.livefeed import servicecodes
    from rstools.statspack import loadings
    servicecodes.forget()
    loadings.forget_crs()


def last_changes(where: Optional[str] = None) -> Tuple[str, List[Change]]:
    """When the last update was applied ('dd/mm/yyyy', '' never) and what it changed."""
    state = read_state(where)
    out = [Change(str(c["key"]), [str(x) for x in c.get("lines", [])])
           for c in state.get("changes", []) or [] if isinstance(c, dict) and c.get("key") in NAMES]
    return (_stamp_text(state["updated"]) if state.get("updated") else ""), out


def summary_text(changes: List[Change]) -> str:
    """The changes in plain text, a list at a time (for the Data updates window and copying)."""
    parts = []
    for c in changes:
        parts.append(c.name + "\n" + "\n".join(f"  {line}" for line in c.lines))
    return "\n\n".join(parts)


def updated_line(changes: List[Change]) -> str:
    """'Updated location codes, train service codes': the Data updates window's heading after an update."""
    return "Updated " + ", ".join(c.name.split(" (")[0].lower() for c in changes)


def first_line(found: List[Found]) -> str:
    """'Newer location codes and train service codes are available.' for the banner."""
    names = [NAMES[f.key].split(" (")[0].lower() for f in found]
    if not names:
        return ""
    said = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    return f"Newer {said} are available."

