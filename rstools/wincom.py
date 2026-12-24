"""Windows' shell objects through ctypes, for the two parts of the app that make them: the taskbar button's jump list
(rstools.jumplist) and the desktop shortcut (rstools.shortcut). An object is a pointer; its functions are called by
their place in its interface, as Windows' own headers list them."""
from __future__ import annotations

import contextlib
import ctypes
from typing import Any, Iterator

CLSID_LINK = "{00021401-0000-0000-C000-000000000046}"
IID_LINK = "{000214F9-0000-0000-C000-000000000046}"          # IShellLinkW


class GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]


def _ole32() -> Any:
    from rstools import winapi
    return winapi.dll("ole32")


@contextlib.contextmanager
def apartment() -> Iterator[None]:
    """Windows' objects made ready on this thread, and let go after."""
    ole32 = _ole32()
    ready = ole32.CoInitializeEx(None, 0x2) >= 0         # (below 0: this thread has them ready another way)
    try:
        yield
    finally:
        if ready:
            ole32.CoUninitialize()


def guid(text: str) -> GUID:
    out = GUID()
    _ole32().CLSIDFromString(text, ctypes.byref(out))
    return out


def create(clsid: str, iid: str) -> ctypes.c_void_p:
    ptr = ctypes.c_void_p()
    if _ole32().CoCreateInstance(ctypes.byref(guid(clsid)), None, 1, ctypes.byref(guid(iid)), ctypes.byref(ptr)):
        raise OSError("CoCreateInstance")
    return ptr


def _slot(obj: ctypes.c_void_p, index: int) -> Any:
    pointers = ctypes.POINTER(ctypes.c_void_p)
    return ctypes.cast(ctypes.cast(obj, pointers)[0], pointers)[index]


def method(obj: ctypes.c_void_p, index: int, *argtypes: Any) -> Any:
    return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(_slot(obj, index))


def release(obj: ctypes.c_void_p) -> None:
    if obj and obj.value:
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(_slot(obj, 2))(obj)


def query(obj: ctypes.c_void_p, iid: str) -> ctypes.c_void_p:
    out = ctypes.c_void_p()
    if method(obj, 0, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(obj, ctypes.byref(guid(iid)),
                                                                        ctypes.byref(out)):
        raise OSError("QueryInterface")
    return out
