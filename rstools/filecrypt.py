"""Encrypted copies of files for the exchange between the home and work PCs (stage 3).

Each file is scrambled with AES-256-GCM from Windows' own cryptography (CNG, bcrypt.dll, through ctypes: no
package needed) under a key made from a passphrase that only the two PCs know (PBKDF2-HMAC-SHA256 with a fresh
random salt per file). The file's real name travels inside, encrypted too.

Layout of an encrypted file:

    header   MAGIC, format version (1 byte), salt (16), iterations (4), chunk size (4), nonce prefix (8)
    name     length (2) then the encrypted UTF-8 name and its 16-byte tag (nonce counter 0)
    body     the file in chunks of `chunk size` bytes, each followed by its 16-byte tag (counters 1, 2, ...)

Every piece's nonce is the file's random prefix plus a 4-byte counter, so no nonce repeats under one key. Each
piece's authenticated data holds the whole header, so changing any header byte fails; the body chunks' also hold
the chunk number and a last-chunk flag, so swapping, dropping or cutting off chunks fails. An empty file still has
one (empty, last) chunk. Files are read and written a chunk at a time, never whole.
"""
from __future__ import annotations

import ctypes
import errno
import hashlib
import os
import secrets
import struct
import sys

from rstools.fsutil import long_path, safe_stem, temp_path


MAGIC = b"TPTX"                  # first bytes of an encrypted file
VERSION = 1
ITERATIONS = 600_000             # PBKDF2-HMAC-SHA256 rounds (OWASP's figure for this hash)
MAX_ITERATIONS = 10_000_000      # a header asking for more is refused (it would hang the PC for minutes)
MAX_CHUNK = 64 << 20             # likewise for a chunk size over 64 MiB
MAX_NAME = 4096                  # bytes of UTF-8 in the stored name
SALT_LEN, PREFIX_LEN, NONCE_LEN, TAG_LEN, KEY_LEN = 16, 8, 12, 16, 32

_HEAD = struct.Struct(f">4sB{SALT_LEN}sII{PREFIX_LEN}s")     # magic, version, salt, iterations, chunk, prefix
_NAME_LEN = struct.Struct(">H")
_CHUNK_AAD = struct.Struct(">IB")                              # chunk number, last-chunk flag

_WRONG = ("The file could not be opened: the passphrase is wrong, or the file was damaged or changed on the way. "
          "Check the passphrase is the same on both PCs.")
_DAMAGED = "The file is damaged or incomplete: it was cut short or changed on the way. Send it again."
_NOT_OURS = "This is not a file encrypted by Train Planning Tools."


class CryptError(Exception):
    """A file that cannot be decrypted (wrong passphrase, damaged file, not one of ours), or CNG refusing a call.
    The message is in plain words for the user."""


# --- AES-GCM through Windows' CNG ------------------------------------------------------------------------------

_STATUS_AUTH_TAG_MISMATCH = 0xC000A002
_BCRYPT_AUTH_MODE_INFO_VERSION = 1


class _AuthInfo(ctypes.Structure):
    """BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO."""
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("dwInfoVersion", ctypes.c_ulong),
        ("pbNonce", ctypes.c_void_p),
        ("cbNonce", ctypes.c_ulong),
        ("pbAuthData", ctypes.c_void_p),
        ("cbAuthData", ctypes.c_ulong),
        ("pbTag", ctypes.c_void_p),
        ("cbTag", ctypes.c_ulong),
        ("pbMacContext", ctypes.c_void_p),
        ("cbMacContext", ctypes.c_ulong),
        ("cbAAD", ctypes.c_ulong),
        ("cbData", ctypes.c_ulonglong),
        ("dwFlags", ctypes.c_ulong),
    ]


_dll = None


def _bcrypt():
    """bcrypt.dll with the argument types of the calls used here (loaded once)."""
    global _dll
    if _dll is None:
        if sys.platform != "win32":
            raise CryptError("Encrypted files need Windows' own cryptography, which this PC does not have.")
        dll = ctypes.WinDLL("bcrypt")
        vp, ul, pul = ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong)
        dll.BCryptOpenAlgorithmProvider.argtypes = [ctypes.POINTER(vp), ctypes.c_wchar_p, ctypes.c_wchar_p, ul]
        dll.BCryptCloseAlgorithmProvider.argtypes = [vp, ul]
        dll.BCryptSetProperty.argtypes = [vp, ctypes.c_wchar_p, vp, ul, ul]
        dll.BCryptGenerateSymmetricKey.argtypes = [vp, ctypes.POINTER(vp), vp, ul, vp, ul, ul]
        dll.BCryptDestroyKey.argtypes = [vp]
        for f in (dll.BCryptEncrypt, dll.BCryptDecrypt):
            f.argtypes = [vp, vp, ul, ctypes.POINTER(_AuthInfo), vp, ul, vp, ul, pul, ul]
        for f in (dll.BCryptOpenAlgorithmProvider, dll.BCryptCloseAlgorithmProvider, dll.BCryptSetProperty,
                  dll.BCryptGenerateSymmetricKey, dll.BCryptDestroyKey, dll.BCryptEncrypt, dll.BCryptDecrypt):
            f.restype = ctypes.c_long       # NTSTATUS: 0 is success
        _dll = dll
    return _dll


def _check(status: int, what: str) -> None:
    if status != 0:
        raise CryptError(f"Windows' cryptography refused to {what} (code 0x{status & 0xFFFFFFFF:08X}).")


class Gcm:
    """One AES-256-GCM key held by CNG. Use as a context manager, so its handles are always freed."""

    def __init__(self, key: bytes):
        if len(key) != KEY_LEN:
            raise ValueError("an AES-256 key is 32 bytes")
        dll = _bcrypt()
        self._alg = ctypes.c_void_p()
        self._key = ctypes.c_void_p()
        try:
            _check(dll.BCryptOpenAlgorithmProvider(ctypes.byref(self._alg), "AES", None, 0), "open AES")
            mode = ctypes.create_unicode_buffer("ChainingModeGCM")      # BCRYPT_CHAIN_MODE_GCM, with its ending 0
            _check(dll.BCryptSetProperty(self._alg, "ChainingMode", ctypes.cast(mode, ctypes.c_void_p),
                                         ctypes.sizeof(mode), 0), "choose GCM")
            kb = ctypes.create_string_buffer(key, len(key))
            _check(dll.BCryptGenerateSymmetricKey(self._alg, ctypes.byref(self._key), None, 0,
                                                  ctypes.cast(kb, ctypes.c_void_p), len(key), 0), "make the key")
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        dll = _bcrypt()
        if self._key:
            dll.BCryptDestroyKey(self._key)
            self._key = ctypes.c_void_p()
        if self._alg:
            dll.BCryptCloseAlgorithmProvider(self._alg, 0)
            self._alg = ctypes.c_void_p()

    def __enter__(self) -> Gcm:
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    def _run(self, decrypt: bool, nonce: bytes, data: bytes, aad: bytes, tag: bytes) -> tuple[bytes, bytes]:
        if len(nonce) != NONCE_LEN:
            raise ValueError("a GCM nonce here is 12 bytes")
        nb = ctypes.create_string_buffer(nonce, len(nonce))
        ab = ctypes.create_string_buffer(aad, max(len(aad), 1))
        tb = ctypes.create_string_buffer(tag, TAG_LEN) if decrypt else ctypes.create_string_buffer(TAG_LEN)
        ib = ctypes.create_string_buffer(data, max(len(data), 1))
        ob = ctypes.create_string_buffer(max(len(data), 1))
        info = _AuthInfo(                                                # BCRYPT_INIT_AUTH_MODE_INFO
            cbSize=ctypes.sizeof(_AuthInfo), dwInfoVersion=_BCRYPT_AUTH_MODE_INFO_VERSION,
            pbNonce=ctypes.cast(nb, ctypes.c_void_p), cbNonce=len(nonce),
            pbAuthData=ctypes.cast(ab, ctypes.c_void_p) if aad else None, cbAuthData=len(aad),
            pbTag=ctypes.cast(tb, ctypes.c_void_p), cbTag=TAG_LEN)
        done = ctypes.c_ulong()
        dll = _bcrypt()
        call = dll.BCryptDecrypt if decrypt else dll.BCryptEncrypt
        status = call(self._key, ctypes.cast(ib, ctypes.c_void_p) if data else None, len(data), ctypes.byref(info),
                      None, 0, ctypes.cast(ob, ctypes.c_void_p) if data else None, len(data), ctypes.byref(done), 0)
        if decrypt and status & 0xFFFFFFFF == _STATUS_AUTH_TAG_MISMATCH:
            raise CryptError(_WRONG)
        _check(status, "decrypt" if decrypt else "encrypt")
        return ob.raw[:done.value], tb.raw

    def encrypt(self, nonce: bytes, data: bytes, aad: bytes = b"") -> tuple[bytes, bytes]:
        """(ciphertext, 16-byte tag)."""
        return self._run(False, nonce, data, aad, b"")

    def decrypt(self, nonce: bytes, data: bytes, tag: bytes, aad: bytes = b"") -> bytes:
        """The plain bytes; CryptError when the tag does not match (wrong key, or anything changed)."""
        if len(tag) != TAG_LEN:
            raise CryptError(_DAMAGED)
        return self._run(True, nonce, data, aad, tag)[0]


# --- the file format -------------------------------------------------------------------------------------------

def _derive(passphrase: str, salt: bytes, iterations: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, iterations, KEY_LEN)


def _nonce(prefix: bytes, counter: int) -> bytes:
    return prefix + struct.pack(">I", counter)


def _read_exact(fh, n: int) -> bytes:
    data = fh.read(n)
    if len(data) != n:
        raise CryptError(_DAMAGED)
    return data


def _read_header(fh) -> tuple[bytes, bytes, int, int, bytes]:
    """(header bytes, salt, iterations, chunk size, nonce prefix), refusing what is not ours or not sensible."""
    head = fh.read(_HEAD.size)
    if head[:len(MAGIC)] != MAGIC:
        raise CryptError(_NOT_OURS)
    if len(head) != _HEAD.size:
        raise CryptError(_DAMAGED)
    _magic, version, salt, iterations, chunk, prefix = _HEAD.unpack(head)
    if version != VERSION:
        raise CryptError("This file was encrypted by a newer Train Planning Tools. Update the app on this PC.")
    if not 1 <= iterations <= MAX_ITERATIONS or not 1 <= chunk <= MAX_CHUNK:
        raise CryptError(_DAMAGED)
    return head, salt, iterations, chunk, prefix


def _read_name(fh, g: Gcm, head: bytes, prefix: bytes) -> str:
    (n,) = _NAME_LEN.unpack(_read_exact(fh, _NAME_LEN.size))
    if n > MAX_NAME:
        raise CryptError(_DAMAGED)
    body = _read_exact(fh, n + TAG_LEN)
    raw = g.decrypt(_nonce(prefix, 0), body[:n], body[n:], head + b"name")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise CryptError(_DAMAGED) from None


def encrypt_file(src: str, dst: str, passphrase: str, name: str = "", chunk: int = 1 << 20,
                 iterations: int = ITERATIONS) -> None:
    """Write an encrypted copy of `src` to `dst` (replacing it only once complete). `name`: the name to give the
    file when it is decrypted (default: `src`'s own name)."""
    if not passphrase:
        raise CryptError("Choose a passphrase first.")
    if not 1 <= chunk <= MAX_CHUNK or not 1 <= iterations <= MAX_ITERATIONS:
        raise ValueError("chunk size or iteration count out of range")
    raw_name = (name or os.path.basename(src)).encode("utf-8")
    if len(raw_name) > MAX_NAME:
        raise CryptError("The file name is too long to send.")
    salt, prefix = secrets.token_bytes(SALT_LEN), secrets.token_bytes(PREFIX_LEN)
    head = _HEAD.pack(MAGIC, VERSION, salt, iterations, chunk, prefix)
    tmp = long_path(temp_path(dst))
    try:
        with Gcm(_derive(passphrase, salt, iterations)) as g, open(long_path(src), "rb") as fin, \
                open(tmp, "xb") as fout:
            fout.write(head)
            ct, tag = g.encrypt(_nonce(prefix, 0), raw_name, head + b"name")
            fout.write(_NAME_LEN.pack(len(ct)) + ct + tag)
            number, piece = 1, fin.read(chunk)
            while True:
                after = fin.read(chunk)                  # read one ahead to know which chunk is the last
                if number > 0xFFFFFFFF:
                    raise CryptError("The file is too large to send.")
                ct, tag = g.encrypt(_nonce(prefix, number), piece, head + _CHUNK_AAD.pack(number, not after))
                fout.write(ct + tag)
                if not after:
                    break
                number, piece = number + 1, after
            fout.flush()
            os.fsync(fout.fileno())
        os.replace(tmp, long_path(dst))
    except BaseException:
        _remove(tmp)
        raise


def decrypt_file(src: str, folder: str, passphrase: str) -> str:
    """Decrypt `src` into `folder` under its original name (made safe, and unique if taken; nothing is ever
    written over). Returns the path written. A wrong passphrase or a damaged file raises CryptError and leaves
    nothing behind."""
    tmp = long_path(temp_path(os.path.join(folder, "x")))
    try:
        with open(long_path(src), "rb") as fin:
            head, salt, iterations, chunk, prefix = _read_header(fin)
            with Gcm(_derive(passphrase, salt, iterations)) as g:
                name = _read_name(fin, g, head, prefix)
                with open(tmp, "xb") as fout:
                    number, piece = 1, fin.read(chunk + TAG_LEN)
                    while True:
                        if len(piece) < TAG_LEN or number > 0xFFFFFFFF:
                            raise CryptError(_DAMAGED)
                        after = fin.read(chunk + TAG_LEN)
                        aad = head + _CHUNK_AAD.pack(number, not after)
                        fout.write(g.decrypt(_nonce(prefix, number), piece[:-TAG_LEN], piece[-TAG_LEN:], aad))
                        if not after:
                            break
                        if len(piece) != chunk + TAG_LEN:    # only the last chunk may be short
                            raise CryptError(_DAMAGED)
                        number, piece = number + 1, after
                    fout.flush()
                    os.fsync(fout.fileno())
        return _move_unique(tmp, folder, name)
    except BaseException:
        _remove(tmp)
        raise


def is_encrypted(path: str) -> bool:
    """True when the file starts as an encrypted file of ours does (it is not checked further)."""
    try:
        with open(long_path(path), "rb") as fh:
            return fh.read(len(MAGIC)) == MAGIC
    except OSError:
        return False


def safe_name(name: str) -> str:
    """A stored name as a plain file name: no folder parts, nothing Windows refuses or reserves."""
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    return safe_stem(name)


def _move_unique(tmp: str, folder: str, name: str) -> str:
    stem, ext = os.path.splitext(safe_name(name))
    if not stem:                              # a name such as '.gitignore'
        stem, ext = ext, ""
    n = 1
    while True:
        final = os.path.join(folder, stem + ext if n == 1 else f"{stem} ({n}){ext}")
        if not os.path.lexists(long_path(final)):
            try:
                os.rename(tmp, long_path(final))  # Windows refuses (FileExistsError) if it appeared meanwhile
                return final
            except FileExistsError:
                pass
            except OSError as exc:            # (audit 5: a name Windows refuses, such as one over 255 characters)
                if exc.errno in (errno.EINVAL, errno.ENAMETOOLONG):
                    raise CryptError("Its name cannot be used for a file on this PC.") from None
                raise
        n += 1


def _remove(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass
