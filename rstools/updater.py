"""Check GitHub for a newer Train Planning Tools and install it in place (no admin rights needed).

* The latest release is read from the GitHub API. The repository can be public, or private with
  a read-only access token that the user enters once (stored encrypted with Windows DPAPI).
* The release's TrainPlanningTools-portable.zip (the folder app) is downloaded beside the app and checked against
  the SHA-256 digest GitHub publishes for it, so a damaged or tampered download is never used, then unpacked into
  TrainPlanningTools-update.
* Once the window has closed, the new version is put in place by renaming (rstools.install.swap: the parts in use
  become '.old', undone if any rename fails) and started; if Windows refuses a rename (something still has a file
  open), a small script does the same after this app has ended. If the app's folder cannot be written to, or is on
  a network share (where colleagues on other PCs may be running it), the zip is saved to Downloads instead
  (`install_plan`).
"""
from __future__ import annotations

import base64
import hashlib
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Optional, Tuple
from rstools.plainerror import because

if TYPE_CHECKING:
    import urllib.request

REPO = "Albinoboy64/Train-Planning-Tools"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"
ASSET = "TrainPlanningTools-portable.zip"          # the folder app (rstools.install)
ASSET_API = f"https://api.github.com/repos/{REPO}/releases/assets/"      # the only address the token goes to
TIMEOUT = 20


class UpdateError(Exception):
    pass


class UpdateInPlace(UpdateError):
    """The new version is in place, but it could not be started (the message says what to do)."""


@dataclass
class Release:
    version: str
    tag: str
    notes: str
    page: str
    asset_api: str          # API URL of the zip asset (works for private repositories with a token)
    asset_size: int
    digest: str             # 'sha256:...' when GitHub provides it


def version_key(text: str) -> Tuple[int, ...]:
    """'v2.1.4' -> (2, 1, 4); '2.00' -> (2, 0)."""
    return tuple(int(p) for p in re.findall(r"\d+", text or "")) or (0,)


def is_newer(latest: str, current: str) -> bool:
    return version_key(latest) > version_key(current)


# ------------------------------------------------------------------ token storage (Windows DPAPI)
def protect(token: str) -> str:
    if not token:
        return ""
    data = token.encode("utf-8")
    if sys.platform.startswith("win"):
        data = _dpapi(data, encrypt=True)
        return "dpapi:" + base64.b64encode(data).decode("ascii")
    return "plain:" + base64.b64encode(data).decode("ascii")


def unprotect(stored: str) -> str:
    try:
        kind, _sep, payload = (stored or "").partition(":")
        data = base64.b64decode(payload)
        if kind == "dpapi":
            data = _dpapi(data, encrypt=False)
        return data.decode("utf-8") if kind in ("dpapi", "plain") else ""
    except Exception:
        return ""                                   # unreadable (e.g. copied from another PC)


def _dpapi(data: bytes, encrypt: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    from rstools import winapi

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    src = Blob(len(data), ctypes.cast(ctypes.create_string_buffer(data, len(data)), ctypes.POINTER(ctypes.c_char)))
    out = Blob()
    crypt = winapi.dll("crypt32")
    fn = crypt.CryptProtectData if encrypt else crypt.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("Windows could not protect the token.")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        winapi.dll("kernel32").LocalFree(out.pbData)


# ------------------------------------------------------------------ GitHub
def _request(url: str, token: str = "", accept: str = "application/vnd.github+json") -> urllib.request.Request:
    import urllib.request          # (the web code, with http and email, loads only for a check: not at start-up)
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "TrainPlanningTools-updater",
                                               "X-GitHub-Api-Version": "2022-11-28"})
    if token:                      # (to that address only: never carried on to where a redirect points)
        req.add_unredirected_header("Authorization", f"Bearer {token}")
    return req


def latest_release(token: str = "") -> Release:
    import http.client
    import urllib.error
    import urllib.request
    from rstools import errorlog, limits
    from rstools.fsutil import loads_json
    most = limits.get("WEB_LAYER_MAX_BYTES")       # (GitHub's reply about a release is a few KB: never read unbounded)
    try:
        with urllib.request.urlopen(_request(API, token), timeout=TIMEOUT) as resp:
            raw = resp.read(most + 1)
        if len(raw) > most:
            raise UpdateError("GitHub's reply about the latest release could not be read. Try again later.")
        data = loads_json(raw)
    except urllib.error.HTTPError as exc:
        exc.close()                                   # the error reply is a response too: close it
        if exc.code in (401, 403, 404):
            raise UpdateError("GitHub did not allow access to the releases. Check the internet connection; if "
                              "you use a private copy of the repository, add a read-only access token in "
                              f"Settings > Updates. (HTTP {exc.code})")
        raise UpdateError(f"GitHub returned an error (HTTP {exc.code}).")
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as exc:
        # (HTTPException: an answer cut off part way, IncompleteRead, which is not an OSError; urllib's own words,
        # '<urlopen error [Errno 11001] getaddrinfo failed>', go to the error log, not the message)
        errorlog.note_once("GitHub could not be reached for the latest release", exc)
        raise UpdateError("Could not reach GitHub. Check this PC is online (and the proxy, if one is used), then "
                          "try again.") from None
    try:
        if str(data.get("tag_name") or "").lower().startswith("classic-"):
            # Train Planning Tools Classic's releases (the tk-classic branch) are never GitHub's latest; one that
            # somehow is would not be this app's
            raise UpdateError("The latest release is not one of this app's. Try again later.")
        found = {a.get("name"): a for a in data.get("assets", []) if isinstance(a, dict)}
        asset = found.get(ASSET)
        if asset is None:
            raise UpdateError(f"The latest release has no {ASSET} to download.")
        if not str(asset["url"]).startswith(ASSET_API):      # the access token is sent there: GitHub's API only
            raise UpdateError("GitHub's reply gave a download address outside this app's releases, so it was "
                              "not used.")
        return Release(version=str(data.get("tag_name") or "").lstrip("vV"), tag=str(data.get("tag_name") or ""),
                       notes=whats_new(str(data.get("body") or "")), page=_safe_page(data.get("html_url")),
                       asset_api=str(asset["url"]), asset_size=int(asset.get("size") or 0),
                       digest=str(asset.get("digest") or ""))
    except (AttributeError, KeyError, TypeError, ValueError):     # not the reply GitHub normally sends
        raise UpdateError("GitHub's reply about the latest release could not be read. Try again later.")


def whats_new(body: str) -> str:
    """The part of a release's notes about that version, as plain text (UI-6): its 'What's new' section when the
    notes have one (the app's introduction and the checksum before it are for the release page), without the
    markdown marks (bold, italics, code) that the update window would show as they are."""
    text = body.replace("\r\n", "\n").strip()
    m = re.search(r"^#+\s*What's new[^\n]*\n", text, re.M | re.I)
    if m:
        text = text[m.end():].strip()
    text = re.sub(r"^#+\s*", "", text, flags=re.M)                 # headings
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)                    # bold
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\1", text)   # italics
    text = re.sub(r"`([^`]*)`", r"\1", text)                        # code
    text = re.sub(r"^\* ", "\u2022 ", text, flags=re.M)            # list bullets
    return text


def _safe_page(url) -> str:
    """The release page to open in the browser: GitHub's address only (never another scheme or site)."""
    url = str(url or "")
    return url if url.startswith("https://github.com/") else RELEASES_PAGE


def download(rel: Release, dest: str, token: str = "", progress: Callable[[float], None] = lambda f: None) -> str:
    """Download the release's zip, verifying its size and SHA-256 digest, then unpack it into `dest` (the folder
    TrainPlanningTools-update beside the app) or, for a `dest` ending '.zip' (Downloads), save it there."""
    import urllib.error
    import urllib.request

    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    opener = urllib.request.build_opener(_NoRedirect)
    from rstools import limits
    most = limits.get("UPDATE_MAX_BYTES")            # (the size GitHub states is a limit too, never above this one)
    if rel.asset_size > most:
        raise UpdateError(f"The update is {limits.over('UPDATE_MAX_BYTES')}, so it was not downloaded.")
    req = _request(rel.asset_api, token, accept="application/octet-stream")
    fd, tmp = tempfile.mkstemp(prefix="~tptdl", suffix=".part", dir=os.path.dirname(os.path.abspath(dest)))
    os.close(fd)                             # a new, unique file: nothing already there is overwritten
    try:
        try:
            resp = opener.open(req, timeout=TIMEOUT)
        except urllib.error.HTTPError as exc:          # GitHub redirects to a signed download link
            if exc.code not in (301, 302, 303, 307, 308):
                raise
            location = exc.headers.get("Location") or ""
            exc.close()
            if not location.lower().startswith("https://"):
                raise UpdateError("GitHub sent the download to an address that is not secure (https), so it was "
                                  "not used.")
            # the token is deliberately not sent on: the link is already signed
            resp = urllib.request.urlopen(_request(location, accept="application/octet-stream"), timeout=TIMEOUT)
        sha = hashlib.sha256()
        done = 0
        with resp, open(tmp, "wb") as fh:
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                fh.write(chunk)
                sha.update(chunk)
                done += len(chunk)
                if done > min(rel.asset_size or most, most):
                    raise UpdateError("The download was larger than expected, so it was not used.")
                if rel.asset_size:
                    progress(min(done / rel.asset_size, 1.0))
    except BaseException as exc:             # network, disk, a cut connection (IncompleteRead), or too large
        if isinstance(exc, urllib.error.HTTPError):
            exc.close()
        try:
            os.remove(tmp)                   # never leave a half-downloaded file behind
        except OSError:
            pass
        if isinstance(exc, UpdateError) or not isinstance(exc, Exception):
            raise
        from rstools import errorlog
        errorlog.note_once("The update download failed", exc)
        if isinstance(exc, urllib.error.HTTPError):
            raise UpdateError(f"The download failed (GitHub answered with error {exc.code}). Try again later."
                              ) from None
        raise UpdateError(errorlog.file_problem(exc) or "The download failed. Check this PC is online, then try "
                          "again.") from None
    if rel.asset_size and done != rel.asset_size:
        os.remove(tmp)
        raise UpdateError("The download was incomplete. Try again.")
    expected = expected_sha256(rel)
    if not expected:
        os.remove(tmp)
        raise UpdateError("GitHub gave no checksum for this download, so it could not be checked and was not "
                          "used. Download it from the release page instead.")
    if sha.hexdigest() != expected:
        os.remove(tmp)
        raise UpdateError("The downloaded file did not match GitHub's checksum, so it was not used.")
    if not dest.lower().endswith(".zip"):
        from rstools import install
        try:
            progress(1.0)                      # (a caller that cancels does so here, before anything is unpacked)
            install.unpack(tmp, dest, limits.get("UPDATE_MAX_BYTES"), limits.get("ZIP_MAX_ENTRIES"))
        except install.InstallError as exc:
            raise UpdateError(str(exc))
        finally:
            os.remove(tmp)
        for name in (install.EXE, install.CLI):
            program = os.path.join(dest, name)
            state = signature_state(program) if os.path.isfile(program) else "good"
            if state == "bad" or (state != "good" and running_exe_signed()):
                install.remove(dest)
                raise UpdateError("The download has a digital signature that Windows does not accept, so it was not "
                                  "used." if state == "bad" else
                                  "This copy of the app is digitally signed but the download is not, so it was not "
                                  "used. Download it from the release page and check it with your IT team.")
        return dest
    import zipfile
    if not zipfile.is_zipfile(tmp):
        os.remove(tmp)
        raise UpdateError("The download is not a readable zip file, so it was not used.")
    from rstools.fsutil import move_new
    move_new(tmp, dest)                        # in Downloads: never over a file already there
    return dest


def discard(path: str) -> None:
    """A download no longer wanted (cancelled as it finished): the folder it was unpacked to, or its zip, removed."""
    from rstools import install
    if os.path.isdir(path):
        install.remove(path)
        return
    try:
        os.remove(path)
    except OSError:
        pass


def signature_state(path: str) -> str:
    """'good' if Windows accepts the file's Authenticode signature, 'none' if it is unsigned (or this is not
    Windows), 'bad' if it is signed but the signature is not valid (tampered with, or an untrusted signer)."""
    if not sys.platform.startswith("win"):
        return "none"
    try:
        import ctypes
        from ctypes import wintypes

        from rstools import winapi

        class GUID(ctypes.Structure):
            _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD),
                        ("d", ctypes.c_ubyte * 8)]

        class FILE_INFO(ctypes.Structure):
            _fields_ = [("cbStruct", wintypes.DWORD), ("pcwszFilePath", wintypes.LPCWSTR),
                        ("hFile", wintypes.HANDLE), ("pgKnownSubject", ctypes.c_void_p)]

        class TRUST_DATA(ctypes.Structure):
            _fields_ = [("cbStruct", wintypes.DWORD), ("pPolicyCallbackData", ctypes.c_void_p),
                        ("pSIPClientData", ctypes.c_void_p), ("dwUIChoice", wintypes.DWORD),
                        ("fdwRevocationChecks", wintypes.DWORD), ("dwUnionChoice", wintypes.DWORD),
                        ("pFile", ctypes.POINTER(FILE_INFO)), ("dwStateAction", wintypes.DWORD),
                        ("hWVTStateData", wintypes.HANDLE), ("pwszURLReference", wintypes.LPCWSTR),
                        ("dwProvFlags", wintypes.DWORD), ("dwUIContext", wintypes.DWORD),
                        ("pSignatureSettings", ctypes.c_void_p)]
        action = GUID(0xAAC56B, 0xCD44, 0x11D0, (ctypes.c_ubyte * 8)(0x8C, 0xC2, 0x00, 0xC0, 0x4F, 0xC2, 0x95, 0xEE))
        info = FILE_INFO(ctypes.sizeof(FILE_INFO), path, None, None)
        data = TRUST_DATA(cbStruct=ctypes.sizeof(TRUST_DATA), dwUIChoice=2, fdwRevocationChecks=0,
                          dwUnionChoice=1, pFile=ctypes.pointer(info), dwStateAction=0, dwProvFlags=0x1000)
        verify = winapi.dll("wintrust").WinVerifyTrust
        result = verify(None, ctypes.byref(action), ctypes.byref(data)) & 0xFFFFFFFF
    except Exception:
        return "none"                        # cannot check here: the checksum above still applies
    if result == 0:
        return "good"
    if result in (0x800B0100, 0x800B0003, 0x800B0001):    # no signature / unknown subject or provider
        return "none"
    return "bad"


def running_exe_signed() -> bool:
    """True when the running exe has a signature Windows accepts: from then on every update must be signed too, so
    a release made with the repository (or the account) but not the signing certificate is refused."""
    exe = running_exe()
    return exe is not None and signature_state(exe) == "good"


def expected_sha256(rel: Release) -> str:
    """The SHA-256 the download must have: GitHub's own digest of the file, or else the first SHA-256 printed in
    the release notes. '' if neither is available. The notes named the downloaded file's own checksum only up to
    3.42.142 (the one-file exe); since the folder app they name the exe inside the zip, so a zip release that GitHub
    gave no digest for is refused as not matching, never taken unchecked."""
    if rel.digest.lower().startswith("sha256:"):
        value = rel.digest.split(":", 1)[1].strip().lower()
        if re.fullmatch(r"[0-9a-f]{64}", value):
            return value
    m = re.search(r"SHA-256[^0-9A-Fa-f]{0,40}([0-9A-Fa-f]{64})", rel.notes or "")
    return m.group(1).lower() if m else ""


# ------------------------------------------------------------------ installing
def running_exe() -> Optional[str]:
    """Path of the running exe (None when running from source)."""
    return sys.executable if getattr(sys, "frozen", False) else None


def on_network_share() -> bool:
    """True when the running app's folder is on a network share (a \\\\server\\share path, a mapped network drive or
    a link to one). Colleagues on other PCs may be running the same copy from there, and this PC cannot see them
    (`install.others_running` lists this PC's programs only), so such a copy is never updated in place."""
    exe = running_exe()
    if not exe:
        return False
    from rstools.fsutil import is_network_path
    return is_network_path(os.path.dirname(exe))


def can_replace_in_place() -> bool:
    """True for the folder app in a folder this user can write to that is not on a network share: an update is then
    put in place."""
    from rstools import install
    exe = running_exe()
    if not (exe and sys.platform.startswith("win") and install.is_folder_app()):
        return False
    if on_network_share():                             # (asked first: no test file is written on the share)
        return False
    from rstools.branding import _writable             # a real write test: os.access ignores Windows ACLs
    return _writable(os.path.dirname(exe))


@dataclass(frozen=True)
class InstallPlan:
    """How this copy takes an update, and the words the update window shows for it."""
    in_place: bool          # unpacked beside the app and put in place once the window closes
    shared: bool            # on a network share: saved to Downloads for whoever looks after the shared copy
    button: str             # the update window's button
    how: str                # follows "You have version X." in the update window

    def saved(self, path: str) -> str:
        """What to say once the new version's zip has been saved to Downloads."""
        if self.shared:
            return (f"The new version was saved to:\n{path}\n\nGive this file to whoever looks after the shared copy "
                    "of the app. To install it, wait until nobody has the app open, unzip the file and copy what is "
                    "in its Train Planning Tools folder over the shared copy.")
        return (f"The new version was saved to:\n{path}\n\nClose this app, unzip the new file and copy what is in its "
                "Train Planning Tools folder over your copy, so the TrainPlanningTools-data folder (your settings) "
                "stays beside it.")


def install_plan() -> InstallPlan:
    """In place for a copy this user can update where it is; otherwise the zip is saved to Downloads (the same size
    and checksum checks either way), with the reason: a copy on a network share may be in use on other PCs, which
    an update in place would change under them."""
    if can_replace_in_place():
        return InstallPlan(True, False, "Download and install",
                           "It is downloaded and checked, then the app closes, updates and opens again.")
    if on_network_share():
        return InstallPlan(False, True, "Save to Downloads",
                           "This copy runs from a network share, where colleagues may be using it, so it is not "
                           "updated in place. The new version can be saved to your Downloads folder for whoever looks "
                           "after the shared copy to install when nobody is using it.")
    return InstallPlan(False, False, "Save to Downloads",
                       "It is saved to your Downloads folder, because this copy cannot be updated where it is.")


def download_target(rel: Release) -> str:
    """Where the new version goes: unpacked beside the app (TrainPlanningTools-update) when it can be updated in
    place, else its zip saved in Downloads."""
    from rstools import install
    exe = running_exe()
    if exe and can_replace_in_place():
        return os.path.join(os.path.dirname(exe), install.STAGING)
    from rstools.fsutil import downloads_dir          # where Windows keeps it, even when moved or renamed
    from rstools.fsutil import unique_stem
    folder = downloads_dir()
    version = re.sub(r"\.{2,}", ".", re.sub(r"[^0-9A-Za-z.\-]", "", rel.version or "")).strip(".")[:40] or "latest"
    return os.path.join(folder, unique_stem(folder, f"TrainPlanningTools-{version}", (".zip",)) + ".zip")


def _fresh_env() -> dict:
    """Environment for starting the new version as an independent app (not sharing this copy's
    unpacked files, which are removed when it closes)."""
    env = dict(os.environ)
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)


def install_and_restart(staging: str):
    """Put the unpacked new version (in `staging`, beside the app) in place and start it. Call it only after the
    window has closed and everything is saved, and quit straight after (`install_after_close` does both).

    The parts are renamed (rstools.install.swap), which Windows allows while this copy runs; where it refuses (a file
    in the app folder still open, e.g. by antivirus), a small script does the same once this app has ended.

    Once the new version is in place this copy must run no more of its own code that is not loaded yet: a module
    loaded now would be read from the new version's files, found by the same path (reading the old one-file exe's
    archive this way once gave 'Error -3 while decompressing data: incorrect header check'). So nothing here imports
    after the swap, and the icons are refreshed by the new version when it starts (`after_start`)."""
    from rstools import install
    exe = running_exe()
    if not exe or not sys.platform.startswith("win"):
        raise UpdateError("Updating in place only works for the Windows app.")
    root = os.path.dirname(exe)
    if on_network_share():                             # (install_plan never offers it: a last check)
        raise UpdateError("This copy runs from a network share, where colleagues may be using it, so it was not "
                          "updated in place. Save the update to Downloads from Help > Check for updates... instead.")
    if not os.path.isfile(os.path.join(staging, install.EXE)):
        raise UpdateError("The downloaded update is no longer there. Check for updates again.")
    target = os.path.join(root, install.EXE)
    others = install.others_running(root)
    if others:
        raise UpdateError(f"Another copy of the app is open from this folder ({naming_copies(others)}). Close it, "
                          "then check for updates again.")
    try:
        install.swap(staging, root)
    except OSError:
        return _install_with_script(staging, root)
    try:
        subprocess.Popen([target], env=_fresh_env(), creationflags=_FLAGS, close_fds=True, cwd=root)
    except OSError as exc:
        raise UpdateInPlace(f"The new version is in place but could not be started ({because(exc)}). Open the app "
                            "again from its folder to use it.")


def naming_copies(count: int) -> str:
    """'1 more copy' / '2 more copies' (no import of the app's naming module: see install_and_restart)."""
    return f"{count} more cop{'y' if count == 1 else 'ies'}"


def install_after_close(staging: str):
    """Install the downloaded update once the app's window has closed (settings, Side by side progress and
    helper processes already dealt with), start the new version and end this process at once, so no
    clean-up code of the old version runs from the replaced exe. Raises UpdateError / OSError (with the
    current version left in place) if the update could not be installed."""
    import logging
    logging.shutdown()                             # flush the logs while this version's code can still load
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream:
                stream.flush()
        except (OSError, ValueError):
            pass
    install_and_restart(staging)
    os._exit(0)


def _cmd_path(path: str) -> str:
    """A path for a .cmd script: '%' doubled so cmd does not expand it as a variable."""
    if '"' in path or "\n" in path or "\r" in path:
        raise UpdateError("The app's folder name cannot be used by the updater – download the new version "
                          "from the release page instead.")
    return path.replace("%", "%%")


def _install_with_script(staging: str, root: str, pid: int = 0, waits: int = 120, tries: int = 150):
    """The swap done by a script once this app (process `pid`, this one by default) has ended: for each new part,
    the one in use is renamed '.old' and the new one takes its name, then the new version is started. A rename
    Windows refuses (a file still locked a moment after the app ends, by antivirus say) is tried again, about once a
    second, up to `tries` times; each part remembers what it has done (cmd variables), so a try again never moves a
    part twice, and if it gives up every part it moved is put back and the version in use is started again.
    Written in the OEM code page, as cmd reads a batch file (a folder named with an accent was misread in ANSI)."""
    from rstools import install
    pid = pid or os.getpid()
    # Windows' own tools by their full path: another 'find' earlier on PATH (Git's, say) fails, and the script then
    # went straight on without waiting for the app to end
    tool = '"%SystemRoot%\\System32\\{}"'.format
    wait = f"{tool('PING.EXE')} -n 2 127.0.0.1 >nul"                   # 'timeout' needs a console: ping waits
    # (delayed expansion off whatever the registry says: a folder named with '!' was mangled with it on)
    lines = ["@echo off", "setlocal DisableDelayedExpansion", "set /a waits=0", "set /a tries=0",
             ":wait", f'{tool("tasklist.exe")} /FI "PID eq {pid}" | {tool("find.exe")} "{pid}" >nul || goto swap',
             "set /a waits+=1", f"if %waits% geq {waits} goto end", wait, "goto wait",
             ":swap"]
    parts = []
    for i, part in enumerate(install.PARTS + install.EXTRAS):
        new = os.path.join(staging, part)
        if not os.path.lexists(new):
            continue
        cur, new = _cmd_path(os.path.join(root, part)), _cmd_path(new)
        old = cur + ".old"
        parts.append((i, cur, new, old))
        lines += [f"if defined placed{i} goto done{i}",
                  f"if defined moved{i} goto put{i}",
                  f'if not exist "{cur}" goto put{i}',
                  f'if exist "{old}\\" (rmdir /s /q "{old}") else if exist "{old}" del /f /q "{old}"',
                  # an old '.old' not removed (a file in it still open): 'move' would put the part inside it
                  f'if exist "{old}" goto again',
                  f'move /y "{cur}" "{old}" >nul || goto again',
                  f"set moved{i}=1",
                  f":put{i}",
                  f'move /y "{new}" "{cur}" >nul || goto again',
                  f"set placed{i}=1",
                  f":done{i}"]
    exe = _cmd_path(os.path.join(root, install.EXE))
    lines += [f'rmdir /s /q "{_cmd_path(staging)}" 2>nul', f'start "" "{exe}"', "goto end",
              ":again", "set /a tries+=1", f"if %tries% geq {tries} goto giveup", wait, "goto swap",
              ":giveup"]                                              # put back what was moved: the old version
    for i, cur, new, old in reversed(parts):
        lines += [f'if defined placed{i} move /y "{cur}" "{new}" >nul',
                  f'if defined moved{i} move /y "{old}" "{cur}" >nul']
    lines += [f'start "" "{exe}"', ":end", 'del "%~f0"']
    fd, script = tempfile.mkstemp(prefix="tpt_update_", suffix=".cmd")     # unique, only this user can write
    os.close(fd)
    try:
        with open(script, "w", encoding="oem", newline="") as fh:       # the lines end CR LF, written as they are
            fh.write("\r\n".join(lines) + "\r\n")
    except (UnicodeError, LookupError) as exc:              # a folder name the console's code page cannot write
        os.remove(script)
        raise UpdateError("The app's folder name cannot be used by the updater – download the new version "
                          f"from the release page instead. ({because(exc)})")
    # a hidden console of its own (CREATE_NO_WINDOW), not none (DETACHED_PROCESS): without a console, tasklist never
    # finished and the script waited for ever, so the update was never put in place
    # cmd by its full path (never one in the app's or the current folder), and /d: the user's AutoRun command (a
    # 'chcp 65001', say) would make cmd misread the script's OEM-written folder names
    subprocess.Popen(_script_command(script), env=_fresh_env(), close_fds=True,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _script_command(script: str) -> str:
    """cmd's command line for a script. /s and the outer quotes: cmd takes them off and reads the rest as it is, so
    the script's own path stays quoted (a profile folder with '&' or a comma in its name ended the update before it
    began)."""
    return f'"{_cmd_exe()}" /d /s /c ""{script}""'


def _cmd_exe() -> str:
    return os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "System32", "cmd.exe")


def remove_previous_version(older_than: float = 3600):
    """Delete what an update left (rstools.install.clean: the replaced parts, quietly retried on later starts if
    still in use, an unpacked update never put in place once it is an hour old) and half-finished downloads."""
    from rstools import install
    exe = running_exe()
    if exe:
        install.clean(os.path.dirname(exe), older_than)
    remove_partial_downloads(os.path.dirname(exe) if exe else "")


def remove_partial_downloads(*folders: str, older_than: float = 3600):
    """Delete half-finished update downloads ('~tptdl*.part') left when the app was closed mid-download."""
    import glob
    import time
    from rstools.fsutil import downloads_dir
    for folder in [f for f in folders if f] + [downloads_dir()]:
        for path in glob.glob(os.path.join(folder, "~tptdl*.part")):
            try:
                if time.time() - os.path.getmtime(path) > older_than:
                    os.remove(path)
            except OSError:
                pass


# ------------------------------------------------------------------ keeping the logo after an update
_SHORTCUT_NAMES = ("train planning", "trainplanning", "rolling stock", "rollingstock", "cwn")


def _shortcut_folders():
    env = os.environ.get
    roaming, home = env("APPDATA", ""), os.path.expanduser("~")
    from rstools import shortcut
    return [*dict.fromkeys((os.path.join(home, "Desktop"), shortcut.desktop_dir())),     # (OneDrive can move it)
            os.path.join(env("PUBLIC", ""), "Desktop") if env("PUBLIC") else "",
            os.path.join(roaming, "Microsoft", "Windows", "Start Menu", "Programs"),
            os.path.join(roaming, "Microsoft", "Internet Explorer", "Quick Launch", "User Pinned", "TaskBar"),
            os.path.join(roaming, "Microsoft", "Internet Explorer", "Quick Launch")]


def refresh_icons(exe: Optional[str] = None):
    """Tell Windows the app's icon may have changed, so Explorer, desktop / Start menu shortcuts and
    pinned taskbar buttons show the logo of the version now installed, not a cached older one (or a
    blank icon). Windows caches icons by file path, and an update keeps the same path."""
    exe = exe or running_exe()
    if not exe or not sys.platform.startswith("win"):
        return
    try:
        import ctypes

        from rstools import winapi
        notify = winapi.dll("shell32").SHChangeNotify
        SHCNE_UPDATEITEM, SHCNE_ASSOCCHANGED, SHCNF_PATHW, SHCNF_IDLIST = 0x2000, 0x08000000, 0x0005, 0x0000
        targets = [exe]
        for folder in _shortcut_folders():
            if not folder or not os.path.isdir(folder):
                continue
            for root, _dirs, files in os.walk(folder):
                targets += [os.path.join(root, f) for f in files
                            if f.lower().endswith(".lnk") and any(n in f.lower() for n in _SHORTCUT_NAMES)]
                if root.count(os.sep) - folder.count(os.sep) >= 2:
                    _dirs[:] = []                    # Start menu: the app's own folder is enough depth
        for path in targets:
            notify(SHCNE_UPDATEITEM, SHCNF_PATHW, ctypes.c_wchar_p(path), None)
        notify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, None, None)     # refresh the shell's icon cache
    except Exception:
        pass                                          # cosmetic only: never stop the app starting


def after_start(stamp_file: str):
    """On each start: remove the replaced copy, and when this exe is not the one that ran last time
    (it was updated, by the app or by hand), refresh the icons Windows shows for it."""
    remove_previous_version()
    exe = running_exe()
    if not exe:
        return
    try:
        st = os.stat(exe)
        stamp = f"{os.path.abspath(exe)}|{st.st_size}|{int(st.st_mtime)}"
    except OSError:
        return
    try:
        with open(stamp_file, encoding="utf-8") as fh:
            if fh.read().strip() == stamp:
                return
    except OSError:
        pass
    refresh_icons(exe)
    try:
        with open(stamp_file, "w", encoding="utf-8") as fh:
            fh.write(stamp)
    except OSError:
        pass
