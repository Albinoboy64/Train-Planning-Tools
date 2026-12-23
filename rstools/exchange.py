"""The file exchange between the owner's home and work PCs (stage 3 of the plan to 5.0): files sent from one copy of
the app arrive in the other's *From my other PC* folder, through a private GitHub repository that holds only
encrypted copies.

- Each PC has an inbox: a release of the exchange repository (`to-home`, `to-work`), kept for good. A file sent is
  encrypted on this PC (rstools.filecrypt: AES-GCM through Windows' own cryptography, with a passphrase only the two
  PCs know; its name is inside the encryption) and attached to the other PC's inbox under a random name. Attachments
  are deleted once the other PC has them; anything committed to a repository would stay in its history.
- The key is the owner's own fine-grained GitHub key, limited to the exchange repository (and the public learning
  repository, stage 3 item 2). The key and the passphrase are kept protected by Windows for this Windows user
  (rstools.updater.protect), in exchange.json in the settings folder, and are never sent anywhere but GitHub (the key)
  or anywhere at all (the passphrase).
- While the app is open it looks in its inbox every minute, asking GitHub only whether the inbox changed (an ETag:
  an unchanged answer does not count against GitHub's limit). Until the owner confirms their employer's rules allow
  work files on it, only check reports and error logs can be sent (`work_files`).

Research and limits: TPT plans/research/04-stage3-github-exchange-and-encryption.md."""
from __future__ import annotations

import datetime
import json
import os
import re
import secrets
import tempfile
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, Tuple
from rstools.plainerror import because

if TYPE_CHECKING:                     # (web code loads only when the exchange is used: the window starts without it)
    import urllib.error
    import urllib.request

FILE = "exchange.json"
SIDES = ("home", "work")
INBOX = {"home": "to-home", "work": "to-work"}
FOLDER = "From my other PC"           # beside the outputs (rstools.fsutil.output_folder)
API = "https://api.github.com"
UPLOADS = "https://uploads.github.com"
TIMEOUT = 30
POLL_SECONDS = 60
STALE_DAYS = 14                       # files not fetched for this long are listed, to delete
SUFFIX = ".tptx"
MOST_BYTES = 2_000_000_000            # GitHub takes attachments under 2 GiB
REPO_NAME = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
# what may be sent before the owner confirms their employer allows work files on the exchange: the PC check's
# report and an exported error log, both made with no names, paths or file contents in them
REPORTS = (re.compile(r"^Train Planning Tools [–-] PC check [–-] \d{4}-\d\d-\d\d( \(\d+\))?\.txt$"),
           re.compile(r"^error log \d{4}-\d\d-\d\d( \(\d+\))?\.txt$"))


class ExchangeError(Exception):
    """A problem in plain words for the planner (GitHub's answer, the network, the setup)."""


# ---------------------------------------------------------------------------------------------------- settings
PASSPHRASE_LEAST = 12                 # characters in a new passphrase (one kept before 5.0.28 still works)


def check_passphrase(typed: str, kept: str = "") -> str:
    """The passphrase typed in Settings, or ExchangeError when it is new and too short to keep a file safe. The one
    already kept may be typed again, however short."""
    if typed != kept and len(typed.strip()) < PASSPHRASE_LEAST:
        raise ExchangeError(f"The passphrase is too short: use at least {PASSPHRASE_LEAST} characters (a few unrelated "
                            "words are best), the same on both PCs.")
    return typed


@dataclass
class Setup:
    repo: str = ""                    # 'owner/name' of the private exchange repository
    side: str = ""                    # 'home' or 'work': which PC this is
    work_files: bool = False          # the owner has confirmed work files may go on the exchange
    token: str = ""                   # the GitHub key (kept protected)
    passphrase: str = ""              # the exchange passphrase (kept protected)
    seen_etag: str = ""               # the inbox's last answer, so an unchanged one costs nothing
    fetched: List[int] = field(default_factory=list)     # files already fetched, kept until deleted from GitHub
    share_learning: bool = False      # Share what Live learns (stage 3 item 2: rstools/livefeed/sharing.py)
    learn_repo: str = ""              # 'owner/name' of the public repository Live's learning is shared through
    learn_token: str = ""             # its key, when not the exchange's own (kept protected)
    shared_on: str = ""               # the day Live's learning was last shared (YYYY-MM-DD)

    def ready(self) -> bool:
        return bool(self.repo and self.side in SIDES and self.token and self.passphrase)

    def other(self) -> str:
        return "work" if self.side == "home" else "home"

    def missing(self) -> List[str]:
        out = []
        if not self.repo:
            out.append("the exchange repository")
        if self.side not in SIDES:
            out.append("which PC this is")
        if not self.token:
            out.append("the GitHub key")
        if not self.passphrase:
            out.append("the passphrase")
        return out


def path(where: str = "") -> str:
    from rstools.branding import settings_dir
    return os.path.join(where or settings_dir(), FILE)


def load(where: str = "") -> Setup:
    from rstools import updater
    from rstools.fsutil import read_json
    try:
        data = read_json(path(where), "SETTINGS_CSV_MAX_BYTES", "file exchange settings")
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}

    def secret(key: str) -> str:
        kept = data.get(key, "")
        return updater.unprotect(kept) if isinstance(kept, str) and kept.startswith("dpapi:") else ""
    side = data.get("side", "")
    fetched = data.get("fetched")                   # (audit 5: a field of the wrong type gives its default)
    return Setup(repo=str(data.get("repo", "")), side=side if side in SIDES else "",
                 work_files=bool(data.get("work_files", False)), token=secret("token"),
                 passphrase=secret("passphrase"), seen_etag=str(data.get("seen_etag", "")),
                 fetched=[int(x) for x in (fetched if isinstance(fetched, list) else []) if isinstance(x, int)][-1000:],
                 share_learning=bool(data.get("share_learning", False)), learn_repo=str(data.get("learn_repo", "")),
                 learn_token=secret("learn_token"), shared_on=str(data.get("shared_on", ""))[:10])


def save(setup: Setup, where: str = "") -> None:
    """Kept in exchange.json; the key and passphrase protected by Windows. OSError when it cannot be kept."""
    from rstools import updater
    from rstools.fsutil import write_json
    data: Dict[str, Any] = {"repo": setup.repo.strip(), "side": setup.side, "work_files": setup.work_files,
                            "seen_etag": setup.seen_etag, "fetched": setup.fetched[-1000:],
                            "share_learning": setup.share_learning, "learn_repo": setup.learn_repo.strip(),
                            "shared_on": setup.shared_on}
    for key in ("token", "passphrase", "learn_token"):
        value = getattr(setup, key)
        if value:
            kept = updater.protect(value)
            if not kept.startswith("dpapi:"):
                raise OSError("The key and passphrase can only be kept protected on Windows.")
            data[key] = kept
    if not write_json(path(where), data):
        raise OSError("The file exchange settings could not be saved: check the settings folder can be written to.")


def save_state(setup: Setup, where: str = "") -> None:
    """Only what a check keeps (files fetched, the inbox's last answer, the day Live's learning was shared) saved,
    over the settings as they are in the file now: Settings may have saved a new key or passphrase while the check
    ran. OSError when it cannot be kept."""
    now = load(where)
    if (now.repo, now.side) == (setup.repo, setup.side):     # (another repository or side: its inbox is not ours)
        now.fetched, now.seen_etag = list(setup.fetched), setup.seen_etag
    now.shared_on = setup.shared_on
    save(now, where)


def check_repo(text: str) -> str:
    """'owner/name' from what was typed (a github.com address too); ExchangeError when it is not one."""
    text = text.strip().rstrip("/")
    text = re.sub(r"^(https?://)?(www\.)?github\.com/", "", text, flags=re.I)
    text = text[:-4] if text.lower().endswith(".git") else text
    if not REPO_NAME.match(text):
        raise ExchangeError("Give the exchange repository as owner/name, for example jsmith/tpt-exchange.")
    return text


def may_send(file_path: str, setup: Setup) -> bool:
    """Whether this file may go on the exchange: anything once work files are allowed, else reports only."""
    return setup.work_files or any(p.match(os.path.basename(file_path)) for p in REPORTS)


def received_folder(output_root: str = "") -> str:
    from rstools.fsutil import output_folder
    return os.path.join(output_folder(output_root), FOLDER)


# ---------------------------------------------------------------------------------------------------- GitHub
@dataclass
class Asset:
    id: int
    name: str
    size: int
    created: str                       # ISO time GitHub gives
    state: str = "uploaded"

    def age_days(self, now: Optional[datetime.datetime] = None) -> float:
        try:
            made = datetime.datetime.fromisoformat(self.created.replace("Z", "+00:00"))
        except ValueError:
            return 0.0
        now = now or datetime.datetime.now(datetime.timezone.utc)
        return (now - made).total_seconds() / 86400


@dataclass
class Inbox:
    id: int
    tag: str
    assets: List[Asset] = field(default_factory=list)


def _plain_http(code: int, what: str, repo: str = "the exchange repository") -> str:
    if code == 401:
        return "GitHub did not accept the key: check it in Settings > Accounts and keys (it may have expired)."
    if code == 403:
        return (f"GitHub refused: the key may not have Contents read and write on {repo}, or GitHub is asking the "
                "app to wait.")
    if code == 404:
        return f"GitHub could not find {repo}: check its name, and that the key covers it."
    return f"GitHub answered with error {code} while {what}. Try again later."


class Client:
    """The few GitHub calls the exchange makes, with the owner's key. `api`/`uploads` are changed only by tests (a
    local fake GitHub)."""

    def __init__(self, repo: str, token: str, api: str = API, uploads: str = UPLOADS,
                 called: str = "the exchange repository") -> None:
        self.repo, self.token, self.api, self.uploads = repo, token, api.rstrip("/"), uploads.rstrip("/")
        self.called = called           # what the messages call the repository
        self.paused_until = 0.0        # GitHub asked the app to wait (a 403 or 429 with its limit used)

    # (requests: the key goes only to the API and upload addresses; a download's signed link gets no key)
    def _request(self, method: str, url: str, data: Optional[bytes] = None, headers: Optional[Dict[str, str]] = None,
                 key: bool = True) -> urllib.request.Request:
        import urllib.request
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Accept", "application/vnd.github+json")
        req.add_header("X-GitHub-Api-Version", "2022-11-28")
        req.add_header("User-Agent", "TrainPlanningTools-exchange")
        if key:
            req.add_unredirected_header("Authorization", f"Bearer {self.token}")      # (never to a redirect's host)
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        return req

    def _open(self, req: urllib.request.Request, what: str, ok: Tuple[int, ...] = (200,)):
        import urllib.error
        import urllib.request
        if time.time() < self.paused_until:
            raise ExchangeError(f"GitHub asked the app to wait: the exchange is paused until "
                                f"{time.strftime('%H:%M', time.localtime(self.paused_until))}.")
        try:
            resp = urllib.request.urlopen(req, timeout=TIMEOUT)         # https GitHub addresses only
        except urllib.error.HTTPError as exc:
            if exc.code in ok:
                return exc
            self._note_limit(exc)
            body = exc.read(2000).decode("utf-8", "replace") if exc.fp is not None else ""
            exc.close()
            if exc.code in (403, 429) and self.paused_until > time.time():
                raise ExchangeError("GitHub asked the app to wait: the exchange is paused until "
                                    f"{time.strftime('%H:%M', time.localtime(self.paused_until))}.") from None
            if exc.code == 422 and "already_exists" in body:
                raise _Duplicate() from None
            raise ExchangeError(_plain_http(exc.code, what, self.called)) from None
        except (urllib.error.URLError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            raise ExchangeError(f"GitHub could not be reached while {what} ({_reason(reason)}). Check this PC is "
                                "online.") from None
        return resp

    def _note_limit(self, exc: urllib.error.HTTPError) -> None:
        if exc.code not in (403, 429):
            return
        retry = exc.headers.get("retry-after")
        if retry and retry.strip().isdecimal():
            self.paused_until = time.time() + max(60, int(retry))
        elif exc.headers.get("x-ratelimit-remaining") == "0":
            reset = exc.headers.get("x-ratelimit-reset", "")
            self.paused_until = float(reset) if reset.isdecimal() else time.time() + 60
        elif exc.code == 429:
            self.paused_until = time.time() + 60

    def _json(self, method: str, url: str, what: str, body: Optional[dict] = None, ok: Tuple[int, ...] = (200,)):
        from rstools.fsutil import loads_json
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = self._request(method, url, data, {"Content-Type": "application/json"} if data else None)
        with self._open(req, what, ok) as resp:
            raw = resp.read(5_000_000)
        try:
            return loads_json(raw.decode("utf-8")) if raw.strip() else None
        except ValueError:                 # (a network's filter page in place of GitHub's answer; UnicodeError too)
            raise _unreadable(what) from None

    def inbox(self, tag: str, about: str = "Encrypted files between Train Planning Tools copies. Each one is deleted "
              "once the other PC has it.") -> Inbox:
        """The inbox release (made, with the repository's newest commit, the first time; the repository needs one
        commit, which GitHub makes when it is created with a README)."""
        base = f"{self.api}/repos/{self.repo}/releases"
        try:
            got = self._json("GET", f"{base}/tags/{tag}", "looking for the inbox")
        except ExchangeError as exc:
            if "could not find" not in str(exc):
                raise
            try:
                got = self._json("POST", base, "making the inbox", {
                    "tag_name": tag, "name": tag, "body": about, "draft": False, "prerelease": True},
                    ok=(200, 201))
            except ExchangeError as exc2:
                raise ExchangeError(f"{exc2} (Making the inbox needs a repository with at least one commit: create "
                                    "it with a README.)") from None
        try:
            return Inbox(int(got["id"]), tag, [self._asset(a) for a in got.get("assets", [])])
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):     # (audit 5: "id": 1e999)
            raise _unreadable("looking for the inbox") from None

    @staticmethod
    def _asset(a: dict) -> Asset:
        return Asset(int(a["id"]), str(a.get("name", "")), int(a.get("size", 0)), str(a.get("created_at", "")),
                     str(a.get("state", "uploaded")))

    def assets(self, inbox_id: int, etag: str = "") -> Tuple[Optional[List[Asset]], str]:
        """The inbox's attachments, or None when they are as last seen (GitHub's 304, free of its limit)."""
        from rstools.fsutil import loads_json
        req = self._request("GET", f"{self.api}/repos/{self.repo}/releases/{inbox_id}/assets?per_page=100",
                            headers={"If-None-Match": etag} if etag else None)
        resp = self._open(req, "looking in the inbox", ok=(200, 304))
        with resp:
            if getattr(resp, "status", getattr(resp, "code", 200)) == 304:
                return None, etag
            raw = resp.read(5_000_000)
            new_etag = resp.headers.get("ETag", "") or ""
        try:
            return [self._asset(a) for a in loads_json(raw.decode("utf-8"))], new_etag
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            raise _unreadable("looking in the inbox") from None

    def upload(self, inbox_id: int, src: str, progress: Callable[[float], None] = lambda f: None,
               name: str = "") -> Asset:
        """`src` attached to the release, under `name` or a random name (another random one if GitHub has it)."""
        import urllib.parse
        from rstools.fsutil import loads_json
        size = os.path.getsize(src)
        if size >= MOST_BYTES:
            raise ExchangeError("The file is too large for the exchange (GitHub takes files under 2 GB).")
        given = name
        for _attempt in range(3):
            name = given or secrets.token_hex(12) + SUFFIX
            url = f"{self.uploads}/repos/{self.repo}/releases/{inbox_id}/assets?name={urllib.parse.quote(name)}"
            try:
                with open(src, "rb") as fh:               # (sent as it is read, not held in memory)
                    req = self._request("POST", url, fh,  # type: ignore[arg-type]
                                        {"Content-Type": "application/octet-stream", "Content-Length": str(size)})
                    with self._open(req, "sending the file", ok=(200, 201)) as resp:
                        raw = resp.read(5_000_000)
            except _Duplicate:
                if given:
                    raise ExchangeError(f"GitHub already has a file named {given}.") from None
                continue
            progress(1.0)
            try:
                return self._asset(loads_json(raw.decode("utf-8")))
            except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
                raise _unreadable("sending the file") from None
        raise ExchangeError("GitHub refused the file's name three times. Try again.")

    def download(self, asset: Asset, dest: str) -> None:
        """The attachment saved to `dest` (a new file); GitHub's signed download link gets no key."""
        import urllib.error
        import urllib.request

        class _NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None
        if asset.size >= MOST_BYTES:
            raise ExchangeError("A file in the inbox is too large to fetch.")
        req = self._request("GET", f"{self.api}/repos/{self.repo}/releases/assets/{asset.id}",
                            headers={"Accept": "application/octet-stream"})
        try:
            resp = urllib.request.build_opener(_NoRedirect).open(req, timeout=TIMEOUT)
        except urllib.error.HTTPError as exc:
            if exc.code not in (301, 302, 303, 307, 308):
                exc.close()
                raise ExchangeError(_plain_http(exc.code, "fetching a file", self.called)) from None
            location = exc.headers.get("Location") or ""
            exc.close()
            if not location.lower().startswith(("https://", self.api.lower())):
                raise ExchangeError("GitHub sent the file to an address that is not secure, so it was not fetched.")
            resp = self._open(self._request("GET", location, headers={"Accept": "application/octet-stream"},
                                            key=False), "fetching a file")
        except (urllib.error.URLError, OSError) as exc:
            raise ExchangeError(f"GitHub could not be reached while fetching a file "
                                f"({_reason(getattr(exc, 'reason', exc))}).") from None
        done = 0
        with resp, open(dest, "xb") as fh:
            while chunk := resp.read(256 * 1024):
                done += len(chunk)
                if done > max(asset.size, 1) + 1024:
                    raise ExchangeError("A file in the inbox was larger than GitHub said, so it was not used.")
                fh.write(chunk)
        if asset.size and done != asset.size:
            raise ExchangeError("A file from the inbox arrived incomplete. It is fetched again next time.")

    def delete(self, asset: Asset) -> None:
        req = self._request("DELETE", f"{self.api}/repos/{self.repo}/releases/assets/{asset.id}")
        try:
            with self._open(req, "deleting a file from the inbox", ok=(200, 204, 404)):
                pass
        except ExchangeError as exc:
            if "refused" in str(exc):
                raise ExchangeError("GitHub refused to delete a file from the inbox. If immutable releases are "
                                    "switched on for the exchange repository, switch them off.") from None
            raise


class _Duplicate(Exception):
    pass


def _unreadable(what: str) -> ExchangeError:
    return ExchangeError(f"GitHub's answer could not be read while {what}. Try again later: a network that filters "
                         "websites can cause this.")


def _reason(reason: object) -> str:
    text = str(reason).lower()
    if "timed out" in text:
        return "no answer"
    if "getaddrinfo" in text or "name or service" in text:
        return "the name could not be looked up"
    if "certificate" in text:
        return "the secure connection failed"
    return "the connection failed"


# ---------------------------------------------------------------------------------------------------- sending
@dataclass
class Received:
    path: str                          # where it was saved
    asset: Asset


def send(paths: List[str], setup: Setup, client: Optional[Client] = None,
         say: Callable[[str], None] = lambda text: None) -> int:
    """Encrypt and attach each file to the other PC's inbox; how many were sent. ExchangeError (nothing more sent)
    on the first that fails, or before any when one may not be sent."""
    from rstools import filecrypt
    if not setup.ready():
        raise ExchangeError("Set up the file exchange first (Settings > Accounts and keys): "
                            f"{', '.join(setup.missing())} still needed.")
    refused = [os.path.basename(p) for p in paths if not may_send(p, setup)]
    if refused:
        raise ExchangeError("Only check reports and error logs can be sent until you confirm your employer allows "
                            "work files on the exchange (Settings > Accounts and keys).")
    client = client or Client(setup.repo, setup.token)
    box = client.inbox(INBOX[setup.other()])
    sent = 0
    for p in paths:
        fd, tmp = tempfile.mkstemp(prefix="~tptx", suffix=SUFFIX)
        os.close(fd)
        try:
            say(f"Encrypting {os.path.basename(p)}...")
            try:
                filecrypt.encrypt_file(p, tmp, setup.passphrase, name=os.path.basename(p))
            except filecrypt.CryptError as exc:
                raise ExchangeError(f"{os.path.basename(p)} could not be encrypted: {because(exc)}") from None
            say(f"Sending {os.path.basename(p)}...")
            client.upload(box.id, tmp)
            sent += 1
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass
    return sent


def waiting(setup: Setup, client: Optional[Client] = None) -> Optional[List[Asset]]:
    """The files waiting in this PC's inbox, or None when it is as last looked at (setup.seen_etag is updated; save
    the setup to keep it)."""
    client = client or Client(setup.repo, setup.token)
    box = client.inbox(INBOX[setup.side])
    got, etag = client.assets(box.id, setup.seen_etag)
    if got is None:
        return None
    setup.seen_etag = etag
    return [a for a in got if a.state == "uploaded" and a.name.endswith(SUFFIX) and a.id not in setup.fetched]


_UNUSABLE: set = set()                   # files in the inbox that cannot be opened: tried once a session


def fetch(setup: Setup, folder: str, client: Optional[Client] = None, delete: bool = False,
          say: Callable[[str], None] = lambda text: None, problems: Optional[List[str]] = None) -> List[Received]:
    """Every file in this PC's inbox, decrypted into `folder` under its own name; each one deleted from GitHub only
    when `delete` (after the planner has confirmed) and only once it decrypted correctly. A file that fails is left
    in the inbox and the rest still come: what went wrong is added to `problems`, or raised as an ExchangeError at
    the end when no list is given. A file that cannot be opened is not tried again this session; one that could not
    be fetched (the network) is tried again at the next check."""
    from rstools import filecrypt
    client = client or Client(setup.repo, setup.token)
    box = client.inbox(INBOX[setup.side])
    got, _etag = client.assets(box.id)
    os.makedirs(folder, exist_ok=True)
    out: List[Received] = []
    failed: List[str] = []
    for asset in got or []:
        if asset.state != "uploaded" or not asset.name.endswith(SUFFIX):
            continue
        if asset.id in setup.fetched:            # (fetched before, not yet deleted: deleted now if asked)
            if delete:
                client.delete(asset)
                setup.fetched.remove(asset.id)
            continue
        if (setup.repo, asset.id, asset.name) in _UNUSABLE:
            continue
        fd, tmp = tempfile.mkstemp(prefix="~tptx", suffix=SUFFIX)
        os.close(fd)
        os.remove(tmp)                           # (download writes it as a new file)
        try:
            say("Fetching a file from your other PC...")
            try:
                client.download(asset, tmp)
            except ExchangeError as exc:
                setup.seen_etag = ""             # (so the next check looks again, though the inbox is unchanged)
                failed.append(str(exc))
                continue
            if not filecrypt.is_encrypted(tmp):
                _UNUSABLE.add((setup.repo, asset.id, asset.name))
                failed.append("A file in the inbox was not sent by Train Planning Tools, so it was left there.")
                continue
            try:
                saved = filecrypt.decrypt_file(tmp, folder, setup.passphrase)
            except filecrypt.CryptError as exc:
                _UNUSABLE.add((setup.repo, asset.id, asset.name))
                failed.append(f"A file from your other PC was left on GitHub. {exc}")
                continue
            out.append(Received(saved, asset))
            if delete:
                client.delete(asset)
            else:
                setup.fetched.append(asset.id)
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass
    failed = list(dict.fromkeys(failed))
    if problems is not None:
        problems.extend(failed)
    elif failed:
        raise ExchangeError(" ".join(failed))
    return out


def remove(assets: List[Asset], setup: Setup, client: Optional[Client] = None) -> int:
    """The files deleted from GitHub (fetched ones, once the planner confirms; or stale ones)."""
    client = client or Client(setup.repo, setup.token)
    for a in assets:
        client.delete(a)
        if a.id in setup.fetched:
            setup.fetched.remove(a.id)
    return len(assets)


def stale(setup: Setup, client: Optional[Client] = None, days: int = STALE_DAYS) -> List[Asset]:
    """Files sent from this PC that the other has not fetched for `days` days (to list for deleting)."""
    client = client or Client(setup.repo, setup.token)
    box = client.inbox(INBOX[setup.other()])
    got, _etag = client.assets(box.id)
    return [a for a in got or [] if a.age_days() >= days]
