"""Large JSON documents read a part at a time, so the window stays quick while a helper thread reads one.

Python's json.loads keeps every other thread waiting for the whole of the call: the shipped network data (TPS's
model alone is 10 MB of text, about 175 ms to read) then holds the window still for as long, a visible stall as a
map is used. loads() gives the same result as json.loads, but reads the top object's members (and theirs) one
member at a time, so other threads get their turn between the parts."""
from __future__ import annotations

import json
import re
from typing import Any, Tuple

_DECODER = json.JSONDecoder()
WHITESPACE = re.compile(r"[ \t\n\r]*")   # (JSON's own white space)
DEPTH = 2                           # members this many levels down are read whole (each a small part)


def loads(text: str) -> Any:
    """json.loads(text), read in parts (module note); a ValueError (json.JSONDecodeError) for text that is not
    JSON, as json.loads gives."""
    i = _skip(text, 0)
    value, end = _value(text, i, DEPTH)
    end = _skip(text, end)
    if end != len(text):
        raise json.JSONDecodeError("Extra data", text, end)
    return value


def _skip(text: str, i: int) -> int:
    return WHITESPACE.match(text, i).end()  # type: ignore[union-attr]  # (it matches nothing, too)


def _value(text: str, i: int, depth: int) -> Tuple[Any, int]:
    if depth <= 0 or i >= len(text) or text[i] not in "[{":
        return _DECODER.raw_decode(text, i)
    close = "]" if text[i] == "[" else "}"
    is_list = close == "]"
    out: Any = [] if is_list else {}
    i = _skip(text, i + 1)
    if i < len(text) and text[i] == close:
        return out, i + 1
    while True:
        if is_list:
            item, i = _value(text, i, depth - 1)
            out.append(item)
        else:
            if i >= len(text) or text[i] != '"':
                raise json.JSONDecodeError("Expecting property name enclosed in double quotes", text, i)
            key, i = _DECODER.raw_decode(text, i)
            i = _skip(text, i)
            if i >= len(text) or text[i] != ":":
                raise json.JSONDecodeError("Expecting ':' delimiter", text, i)
            item, i = _value(text, _skip(text, i + 1), depth - 1)
            out[key] = item
        i = _skip(text, i)
        if i < len(text) and text[i] == ",":
            i = _skip(text, i + 1)
            continue
        if i < len(text) and text[i] == close:
            return out, i + 1
        raise json.JSONDecodeError(f"Expecting ',' delimiter or '{close}'", text, i)


__all__ = ["loads"]
