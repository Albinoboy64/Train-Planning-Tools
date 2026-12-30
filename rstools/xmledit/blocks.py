"""The text of an Attune XML's unit diagrams, changed in place: every part of a <unitDiagram> that is not asked for
stays as Attune wrote it, down to its spaces and line ends. A diagram is changed here and nowhere else."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from html import escape
from typing import Callable, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

from rstools import safexml
from rstools.attune_xml import RawDiagram, UnitDiagramParser, diagram_key

_LIST = re.compile(r"<unitDiagramList\b[^>]*>(.*)</unitDiagramList>", re.S)
_BLOCK = re.compile(r"\s*<unitDiagram\b.*?</unitDiagram>", re.S)
_HEAD = re.compile(r"<unitDiagram\b[^>]*>")
_JOURNEY = re.compile(r"<journey\b.*?</journey>", re.S)
_COUPLED = re.compile(r"\s*<coupled\b.*?</coupled>", re.S)
_STATIC = re.compile(r"\s*<diagStatic\b.*?</diagStatic>", re.S)
_TEXT = re.compile(r"(\s*)<text>(.*?)</text>", re.S)
_LEG = re.compile(r'(<diag(?:Movement|Static)\b[^>]*?\blegno=")(\d+)(")')
_ENCODING = re.compile(rb"""\A(?:\xef\xbb\xbf)?\s*<\?xml[^>]*?encoding\s*=\s*["']([\w.\-]+)["']""")


def decode(data: bytes) -> Tuple[str, str]:
    """An XML's text and the encoding to write it back in. Raises UnicodeError or LookupError as decoding does."""
    named = _ENCODING.match(data)
    encoding = named.group(1).decode("ascii").lower() if named else "utf-8"
    return data.decode(encoding), encoding


def encode(text: str, encoding: str) -> bytes:
    return text.encode(encoding, "xmlcharrefreplace")


def cut(text: str) -> Tuple[str, List[str], str]:
    """An XML's text as what comes before its unit diagrams, each diagram (with the space before it), and what comes
    after them: joined up again, they are the text."""
    found = _LIST.search(text)
    if found is None or "<!--" in text or "<![CDATA[" in text:
        return text, [], ""
    blocks = [m.group(0) for m in _BLOCK.finditer(found.group(1))]
    at = found.start(1)
    return text[:at], blocks, text[at + sum(map(len, blocks)):]


def _events(el: ET.Element) -> Iterator[Tuple[str, ET.Element]]:
    """An element and all in it, as a file read from start to end gives them."""
    yield "start", el
    for inner in el:
        yield from _events(inner)
    yield "end", el


def read(block: str) -> RawDiagram:
    """A diagram's text as every reader of the app reads it."""
    parser = UnitDiagramParser()
    for event, el in _events(safexml.fromstring(block.strip().encode("utf-8"), "a unit diagram")):
        raw = parser.feed(event, el.tag, el)
        if raw is not None:
            return raw
    raise ET.ParseError("no diagram")


# ------------------------------------------------------------------------------------------------ what it is
def _valued(text: str, name: str, value: str) -> str:
    """The first attribute of that name given another value."""
    return re.sub(rf'(\b{name}=")[^"]*(")', lambda m: m.group(1) + escape(value) + m.group(2), text, count=1)


def with_attrs(block: str, **values: str) -> str:
    """The diagram's own attributes (id, daysrun, startdate, enddate) changed."""
    head = _HEAD.search(block)
    assert head is not None
    new = head.group(0)
    for name, value in values.items():
        new = _valued(new, name, value) if f' {name}="' in new else f'{new[:-1]} {name}="{escape(value)}">'
    return block[:head.start()] + new + block[head.end():]


def _own(block: str, tag: str, value: str) -> str:
    """The id of the diagram's own <depot> or <res>, which come before its work."""
    at = block.find("<details")
    top, rest = (block[:at], block[at:]) if at >= 0 else (block, "")
    return re.sub(rf'(<{tag}\b[^>]*?\bid=")[^"]*(")', lambda m: m.group(1) + escape(value) + m.group(2), top,
                  count=1) + rest


def with_depot(block: str, depot: str) -> str:
    return _own(block, "depot", depot)


def with_unit(block: str, unit: str) -> str:
    return _own(block, "res", unit)


# --------------------------------------------------------------------------------------------- the units coupled
def _name(coupled: str) -> str:
    depot, number = (re.search(rf'<{tag}\b[^>]*?\bid="([^"]*)"', coupled) for tag in ("depot", "diagram"))
    return diagram_key(depot.group(1).strip() if depot else "", number.group(1).strip() if number else "")


def with_coupled(block: str, lists: Dict[int, Sequence[str]], ids: Callable[[str], Tuple[str, str]]) -> str:
    """The units coupled on some of a diagram's moves ({the n-th move: every unit, front first; none: it runs
    alone}). A unit already there keeps its text; `ids`: the depot and number to write for one that is not."""
    out, last = [], 0
    for n, m in enumerate(_JOURNEY.finditer(block)):
        if n not in lists:
            continue
        out += [block[last:m.start()], _coupled(m.group(0), lists[n], ids)]
        last = m.end()
    return "".join([*out, block[last:]])


def _coupled(journey: str, units: Sequence[str], ids: Callable[[str], Tuple[str, str]]) -> str:
    have = {_name(m.group(0)): m.group(0) for m in _COUPLED.finditer(journey)}
    bare = _COUPLED.sub("", journey)
    pad = re.search(r"(\s*)<activity\b", bare)
    out = pad.group(1) if pad else ""
    inner = out + "  " if "\n" in out else ""
    new = ""
    for place, key in enumerate(units, 1):
        text = have.get(key)
        if text is None:
            depot, number = ids(key)
            text = (f'{out}<coupled position="{place}">{inner}<diagram id="{escape(number)}"/>'
                    f'{inner}<depot id="{escape(depot)}"/>{out}</coupled>')
        new += _valued(text, "position", str(place))
    end = re.search(r"\s*</journey>\Z", bare)
    assert end is not None
    return bare[:end.start()] + new + bare[end.start():]


# ------------------------------------------------------------------------------------------------- its notes
def with_notes(block: str, change: Callable[[int, str], Optional[str]]) -> str:
    """Each note where the unit stands put through `change` (which note, its text), which gives its new text, or None
    to take it out; the line a note stood on goes with it when there is nothing else on it."""
    from html import unescape
    seen = -1

    def one(m: re.Match) -> str:
        nonlocal seen
        seen += 1
        was = unescape(m.group(2).strip())
        now = change(seen, was) if was else was
        if now == was:
            return m.group(0)
        return "" if now is None else f"{m.group(1)}<text>{escape(now, quote=False)}</text>"

    def static(m: re.Match) -> str:
        text = m.group(0)
        new = _TEXT.sub(one, text)
        gone = new != text and "<text>" not in new and re.search(r'<activity\b[^>]*\bid="\s*[^"\s]', new) is None
        return "" if gone else new
    new = _STATIC.sub(static, block)
    return _numbered(new) if new.count("<diagStatic") != block.count("<diagStatic") else new


def with_added(block: str, notes: Iterable[str], loc: str, time: str) -> str:
    """Notes put after the last of the diagram's work, each as Attune writes one: where the unit stands at the end."""
    end = re.search(r"\s*</details>", block)
    if end is None:                                          # (a diagram with no work: Attune writes none)
        return block
    last = list(re.finditer(r"(\s*)<diag(?:Movement|Static)\b", block))
    pad = last[-1].group(1) if last else end.group(0)[:-len("</details>")] + "  "
    legs = [int(m.group(2)) for m in _LEG.finditer(block)]
    step = "  " if "\n" in pad else ""
    new = ""
    for n, note in enumerate(notes, max(legs, default=0) + 1):
        new += (f'{pad}<diagStatic legno="{n}" loc="{escape(loc)}" time="{time}">{pad}{step}<activity id=" ">'
                f"{pad}{step * 2}<text>{escape(note, quote=False)}</text>{pad}{step}</activity>{pad}</diagStatic>")
    return block[:end.start()] + new + block[end.start():]


def _numbered(block: str) -> str:
    """The legs numbered 1, 2, 3... again after one is taken out."""
    n = 0

    def leg(m: re.Match) -> str:
        nonlocal n
        n += 1
        return f"{m.group(1)}{n}{m.group(3)}"
    return _LEG.sub(leg, block)
