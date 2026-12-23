"""Guards for the XML the app reads: Attune XML exports (read as a stream), the XML parts of Word and Excel
files, and Network Rail's TPS extract (a stream unpacked from its archive, in its builder).

Attune exports and Office parts never contain a document type declaration, so any '<!DOCTYPE' or '<!ENTITY' is
refused before parsing: that rules out entity expansion ('billion laughs') and external entities / references
(files or web addresses pulled in by the XML) whatever the XML library would do with them. Sizes are checked
against rstools.limits. A truncated file or a bad character is reported by the parser as ET.ParseError, which every
reader already turns into its own plain message; UnsafeXMLError is a ParseError too, so it is reported the same way."""
from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET

from . import limits

HEAD_BYTES = 64 * 1024                  # the start of a file looked at for a declaration (it must come first)
_DECL = re.compile(rb"<!\s*(DOCTYPE|ENTITY)", re.I)
_ELEMENT = re.compile(rb"<[A-Za-z_]")       # the first element: a declaration can only come before it
# comments and processing instructions before the first element are skipped first, so an element-like '<a>'
# inside one cannot hide a declaration after it (an unclosed one hides everything after it)
_SKIP = re.compile(rb"<!--.*?(?:-->|\Z)|<\?.*?(?:\?>|\Z)", re.S)


_ENCODING = re.compile(rb"""\s*<\?xml[^>]*?encoding\s*=\s*["']([\w.\-]+)["']""", re.I)


class UnsafeXMLError(ET.ParseError):
    pass


def _probe(head: bytes) -> bytes:
    """The head as 8-bit text, whatever the encoding: the parser also reads UTF-16 / UTF-32 with no byte order
    mark (told by the zero bytes around the first '<'), so a declaration in those is found too."""
    codec = ""
    if head[:4] in (b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff"):
        codec = "utf-32"
    elif head[:2] in (b"\xff\xfe", b"\xfe\xff"):
        codec = "utf-16"
    elif head[:4] == b"<\x00\x00\x00":
        codec = "utf-32-le"
    elif head[:4] == b"\x00\x00\x00<":
        codec = "utf-32-be"
    elif len(head) >= 2 and head[0] and not head[1]:          # '<' or a space, then a zero byte
        codec = "utf-16-le"
    elif len(head) >= 2 and not head[0] and head[1]:
        codec = "utf-16-be"
    if not codec:
        return head
    return head.decode(codec, "ignore").encode("utf-8", "ignore")


def check_head(head: bytes, name: str):
    """Refuse the start of an XML file or part that has a declaration (or no element in its first 64 KB)."""
    if head[:4] == b"PK\x03\x04":                      # (chosen by its wrong extension: the parser's words say nothing)
        raise UnsafeXMLError(f"'{name}' is an Excel, Word or zip file, not an XML")
    text = _probe(head)
    named = _ENCODING.match(text.lstrip(b"\xef\xbb\xbf"))
    if named is not None and named.group(1).lower().replace(b"_", b"-").startswith((b"utf-7", b"utf-32")):
        raise UnsafeXMLError(f"'{name}' is saved as {named.group(1).decode('ascii', 'replace')}, which cannot be "
                             "read. Save it again as UTF-8, or export it again")
    start = text.lstrip(b"\xef\xbb\xbf \t\r\n")
    if start and start[:1] != b"<":
        raise UnsafeXMLError(f"'{name}' is not an XML")
    probe = _SKIP.sub(b" ", text)
    first = _ELEMENT.search(probe)
    if first is None and len(head) >= HEAD_BYTES:
        raise UnsafeXMLError(f"'{name}' does not start like an XML file (no element in its first "
                             f"{HEAD_BYTES // 1024} KB), so it was not read")
    if _DECL.search(probe[:first.start()] if first else probe):
        raise UnsafeXMLError(f"'{name}' has a document type declaration (DOCTYPE / ENTITY), which Attune and Office "
                             "files never have, so it was not read")


def check_file(path: str) -> str:
    """Check an XML file before it is parsed (size and declarations); returns the path."""
    limits.check_size(path, "XML_MAX_BYTES", "Attune XML")
    with open(path, "rb") as fh:
        check_head(fh.read(HEAD_BYTES), os.path.basename(path))
    return path


class _Capped:
    """A stream that refuses to give more than `most` bytes (an archive member's stated size is not trusted)."""

    def __init__(self, head: bytes, rest, most: int, name: str):
        self.head, self.rest, self.most, self.name, self.seen = head, rest, most, name, 0

    def read(self, n: int = -1) -> bytes:
        if self.head:
            out, self.head = (self.head, b"") if n < 0 or n >= len(self.head) else (self.head[:n], self.head[n:])
        else:
            out = self.rest.read(n)
        self.seen += len(out)
        if self.seen > self.most:
            raise UnsafeXMLError(f"'{self.name}' is larger than {limits.size_text(self.most)}, the most it is read "
                                 "to, so it was not read")
        return out


def iterparse(stream, name: str, limit: str, events=("end",)):
    """ET.iterparse of a stream (a file unpacked from an archive as it is read), after checking its start for a
    declaration, reading no more of it than the limit `limit` (a name in rstools.limits)."""
    head = stream.read(HEAD_BYTES)
    check_head(head, name)
    return ET.iterparse(_Capped(head, stream, limits.get(limit), name), events=events)


def fromstring(data: bytes, name: str = "XML") -> ET.Element:
    """ET.fromstring after checking the size and that there is no declaration (an Office file's XML part)."""
    limit = limits.get("XML_PART_MAX_BYTES")
    if len(data) > limit:
        raise UnsafeXMLError(f"'{name}' is larger than any real Office file part ({len(data) // limits.MB} MB), "
                             "so it was not read")
    check_head(data[:HEAD_BYTES], name)
    try:
        return ET.fromstring(data)
    except LookupError as exc:                # audit 2: encoding="utf-9" (damaged) is a parse error, as readers expect
        raise ET.ParseError(f"'{name}' names an encoding that does not exist ({exc})") from None
