"""rstools.filecrypt: AES-256-GCM through Windows' CNG, and the encrypted file format of the PC-to-PC exchange."""
import os
import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="AES comes from Windows' own cryptography")

from rstools import filecrypt  # noqa: E402
from rstools.filecrypt import MAGIC, CryptError, Gcm, decrypt_file, encrypt_file, is_encrypted  # noqa: E402

FAST = 1000          # PBKDF2 rounds for the tests (the real files use filecrypt.ITERATIONS)
PASS = "correct horse battery staple"

# The GCM specification's AES-256 test cases with 96-bit IVs (McGrew and Viega, cases 13 to 16; the same
# vectors as NIST SP 800-38D's validation set): key, IV, plaintext, additional data, ciphertext, tag.
_K = "feffe9928665731c6d6a8f9467308308feffe9928665731c6d6a8f9467308308"
_IV = "cafebabefacedbaddecaf888"
_P = ("d9313225f88406e5a55909c5aff5269a86a7a9531534f7da2e4c303d8a318a72"
      "1c3c0c95956809532fcf0e2449a6b525b16aedf5aa0de657ba637b391aafd255")
_C = ("522dc1f099567d07f47f37a32a84427d643a8cdcbfe5c0c97598a2bd2555d1aa"
      "8cb08e48590dbb3da7b08b1056828838c5f61e6393ba7a0abcc9f662898015ad")
VECTORS = [
    ("00" * 32, "00" * 12, "", "", "", "530f8afbc74536b9a963b4f1c4cb738b"),
    ("00" * 32, "00" * 12, "00" * 16, "", "cea7403d4d606b6e074ec5d3baf39d18", "d0d1c8a799996bf0265b98b5d48ab919"),
    (_K, _IV, _P, "", _C, "b094dac5d93471bdec1a502270e3cc6c"),
    (_K, _IV, _P[:120], "feedfacedeadbeeffeedfacedeadbeefabaddad2", _C[:120], "76fc6ece0f4e1768cddf8853bb2d551b"),
]


@pytest.mark.parametrize("key, iv, plain, aad, cipher, tag", VECTORS)
def test_cng_gives_the_published_aes_gcm_results(key, iv, plain, aad, cipher, tag):
    k, n, p, a = (bytes.fromhex(x) for x in (key, iv, plain, aad))
    with Gcm(k) as g:
        ct, t = g.encrypt(n, p, a)
        assert (ct.hex(), t.hex()) == (cipher, tag)
        assert g.decrypt(n, ct, t, a) == p


def test_cng_refuses_a_changed_tag_or_additional_data():
    k, n, p, a = (bytes.fromhex(x) for x in VECTORS[3][:4])
    with Gcm(k) as g:
        ct, t = g.encrypt(n, p, a)
        with pytest.raises(CryptError):
            g.decrypt(n, ct, bytes([t[0] ^ 1]) + t[1:], a)
        with pytest.raises(CryptError):
            g.decrypt(n, ct, t, a + b"x")


def _write(path, data: bytes) -> str:
    with open(path, "wb") as fh:
        fh.write(data)
    return str(path)


def _read(path) -> bytes:
    with open(path, "rb") as fh:
        return fh.read()


def _sealed(tmp_path, data: bytes, chunk: int = 64, name: str = "plan.xml") -> str:
    src = _write(tmp_path / "src.bin", data)
    dst = str(tmp_path / "sealed.tptx")
    encrypt_file(src, dst, PASS, name=name, chunk=chunk, iterations=FAST)
    return dst


@pytest.mark.parametrize("size", [0, 5, 64, 64 * 5 + 7, 64 * 4])
def test_files_come_back_byte_for_byte(tmp_path, size):
    data = os.urandom(size)
    sealed = _sealed(tmp_path, data)
    assert is_encrypted(sealed)
    assert data not in _read(sealed) or size == 0
    out = tmp_path / "out"
    out.mkdir()
    path = decrypt_file(sealed, str(out), PASS)
    assert path == os.path.join(str(out), "plan.xml")
    assert _read(path) == data
    assert os.listdir(out) == ["plan.xml"]


def test_the_default_chunk_and_name(tmp_path):
    data = os.urandom(3000)
    src = _write(tmp_path / "Week 12 plan.xlsx", data)
    sealed = str(tmp_path / "sealed.tptx")
    encrypt_file(src, sealed, PASS, iterations=FAST)
    out = tmp_path / "out"
    out.mkdir()
    got = decrypt_file(sealed, str(out), PASS)
    assert os.path.basename(got) == "Week 12 plan.xlsx" and _read(got) == data


def test_each_file_has_its_own_salt_and_nonces(tmp_path):
    src = _write(tmp_path / "a.txt", b"same text")
    encrypt_file(src, str(tmp_path / "1.tptx"), PASS, iterations=FAST)
    encrypt_file(src, str(tmp_path / "2.tptx"), PASS, iterations=FAST)
    assert _read(tmp_path / "1.tptx") != _read(tmp_path / "2.tptx")


def test_a_wrong_passphrase_leaves_nothing(tmp_path):
    sealed = _sealed(tmp_path, os.urandom(500))
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(CryptError, match="passphrase"):
        decrypt_file(sealed, str(out), "not the passphrase")
    assert os.listdir(out) == []


def _chunks(sealed: str, chunk: int = 64):
    """(the bytes before the body, the body's stored chunks)."""
    data = _read(sealed)
    (n,) = filecrypt._NAME_LEN.unpack_from(data, filecrypt._HEAD.size)
    start = filecrypt._HEAD.size + filecrypt._NAME_LEN.size + n + filecrypt.TAG_LEN
    size = chunk + filecrypt.TAG_LEN
    return data[:start], [data[i:i + size] for i in range(start, len(data), size)]


def _fails(tmp_path, damaged: bytes):
    bad = _write(tmp_path / "bad.tptx", damaged)
    out = tmp_path / "bad-out"
    out.mkdir(exist_ok=True)
    with pytest.raises(CryptError):
        decrypt_file(bad, str(out), PASS)
    assert os.listdir(out) == []


def test_any_change_to_the_file_is_refused(tmp_path):
    sealed = _sealed(tmp_path, os.urandom(64 * 4 + 10))
    data = _read(sealed)
    head, chunks = _chunks(sealed)
    assert len(chunks) == 5
    flip = len(head) + 70                                    # a byte inside the second chunk
    _fails(tmp_path, data[:flip] + bytes([data[flip] ^ 1]) + data[flip + 1:])
    _fails(tmp_path, data[:6] + bytes([data[6] ^ 1]) + data[7:])                     # the salt
    _fails(tmp_path, head + chunks[1] + chunks[0] + b"".join(chunks[2:]))           # swapped chunks
    _fails(tmp_path, head + b"".join(chunks[:2] + chunks[3:]))                      # a chunk dropped
    _fails(tmp_path, head + b"".join(chunks[:4]))                                   # cut at a chunk's end
    _fails(tmp_path, data[:-1])                                                     # cut short
    _fails(tmp_path, data[:len(head)])                                              # no body at all
    _fails(tmp_path, data + chunks[-1])                                             # a chunk added
    _fails(tmp_path, data[:20])                                                     # header cut


def test_an_empty_file_still_has_its_last_chunk(tmp_path):
    sealed = _sealed(tmp_path, b"")
    head, chunks = _chunks(sealed)
    assert [len(c) for c in chunks] == [filecrypt.TAG_LEN]
    _fails(tmp_path, head)


def test_not_our_file(tmp_path):
    other = _write(tmp_path / "other.xlsx", b"PK\x03\x04 some workbook")
    assert not is_encrypted(other)
    assert not is_encrypted(str(tmp_path / "missing.tptx"))
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(CryptError, match="not a file encrypted"):
        decrypt_file(other, str(out), PASS)
    assert os.listdir(out) == []


def test_absurd_header_values_are_refused(tmp_path):
    sealed = _sealed(tmp_path, b"abc")
    data = bytearray(_read(sealed))
    at = len(MAGIC) + 1 + filecrypt.SALT_LEN
    data[at:at + 4] = (filecrypt.MAX_ITERATIONS + 1).to_bytes(4, "big")
    _fails(tmp_path, bytes(data))
    data = bytearray(_read(sealed))
    data[len(MAGIC)] = 99                                    # a newer format
    out = tmp_path / "newer"
    out.mkdir()
    with pytest.raises(CryptError, match="newer"):
        decrypt_file(_write(tmp_path / "newer.tptx", bytes(data)), str(out), PASS)


@pytest.mark.parametrize("stored, made", [
    ("..\\..\\Windows\\evil.txt", "evil.txt"),
    ("/etc/passwd", "passwd"),
    ("C:\\Users\\x\\plan.xml", "plan.xml"),
    ('a<b>c:d"e|f?g*.txt', "a-b-c-d-e-f-g-.txt"),
    ("CON.txt", "_CON.txt"),
    ("notes. ", "notes"),
    ("..", "output"),
])
def test_stored_names_are_made_safe(tmp_path, stored, made):
    sealed = _sealed(tmp_path, b"text", name=stored)
    out = tmp_path / "out"
    out.mkdir()
    path = decrypt_file(sealed, str(out), PASS)
    assert os.path.dirname(path) == str(out)
    assert os.listdir(out) == [made]


def test_an_existing_file_is_never_written_over(tmp_path):
    sealed = _sealed(tmp_path, b"new", name="plan.xml")
    out = tmp_path / "out"
    out.mkdir()
    _write(out / "plan.xml", b"old")
    _write(out / "plan (2).xml", b"older")
    path = decrypt_file(sealed, str(out), PASS)
    assert os.path.basename(path) == "plan (3).xml"
    assert _read(out / "plan.xml") == b"old" and _read(out / "plan (2).xml") == b"older"
    assert _read(path) == b"new"


def test_a_failed_encryption_leaves_nothing(tmp_path):
    with pytest.raises(OSError):
        encrypt_file(str(tmp_path / "missing.bin"), str(tmp_path / "out.tptx"), PASS, iterations=FAST)
    assert os.listdir(tmp_path) == []
    with pytest.raises(CryptError):
        encrypt_file(_write(tmp_path / "a.bin", b"x"), str(tmp_path / "out.tptx"), "", iterations=FAST)
    assert os.listdir(tmp_path) == ["a.bin"]


def test_audit5_fuzz_a_stored_name_windows_refuses_is_a_crypt_error_and_leaves_nothing(tmp_path):
    """Audit 5 fuzz, filecrypt: a stored name of 300 characters (OSError from Windows) is a CryptError, and nothing
    is left in the folder."""
    sealed = _sealed(tmp_path, b"made up", name="x" * 300 + ".txt")
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(CryptError, match="Its name cannot be used"):
        decrypt_file(sealed, str(out), PASS)
    assert os.listdir(out) == []
