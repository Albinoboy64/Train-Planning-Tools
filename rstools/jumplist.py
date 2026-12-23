"""The jump list on the app's taskbar button (right-click it, or the pinned app): a 'Recent outputs' list of the
outputs saved lately (rstools.recent_outputs), each opening in its own program (Excel, Word, a PDF reader).

Windows' ICustomDestinationList is used through ctypes, with a shortcut (IShellLink) to each output, named by its
file name (IPropertyStore, PKEY_Title) with its full path as the tip. Outputs the user removed from the list are left
out, as Windows asks. Windows only; anything that goes wrong is left silent, as this is only an extra."""
from __future__ import annotations

import os
import sys
from typing import Optional, Sequence

_CLSID_LIST = "{77f10cf0-3db5-4966-b520-b7c54fd35ed6}"
_IID_LIST = "{6332debf-87b5-4670-90c0-5e57b408a49e}"
_CLSID_COLLECTION = "{2d3468c1-36a7-43b6-ac24-d3f02fd9607a}"
_IID_COLLECTION = "{5632b1a4-e38a-400a-928a-d4cd63230295}"
_IID_ARRAY = "{92ca9dcd-5622-4bba-a805-5e9f541bd8c9}"
_CLSID_LINK = "{00021401-0000-0000-C000-000000000046}"
_IID_LINK = "{000214F9-0000-0000-C000-000000000046}"
_IID_STORE = "{886d8eeb-8cf2-4446-8d02-cdba1dbdcf99}"
_PKEY_TITLE = ("{F29F85E0-4FF9-1068-AB91-08002B27B3D9}", 2)
CATEGORY = "Recent outputs"


def update(paths: Sequence[str], app_id: Optional[str] = None) -> bool:
    """Make the jump list's 'Recent outputs' the files in `paths` (newest first) that are still there; an empty list
    takes the jump list away. `app_id` names another app's list (for the tests). True when Windows took it."""
    if not sys.platform.startswith("win"):
        return False
    try:
        return _update([p for p in paths if os.path.isfile(p)], app_id)
    except (OSError, AttributeError, ValueError):
        return False


def _update(paths, app_id) -> bool:
    import ctypes
    from ctypes import wintypes as W

    from rstools import winapi
    ole32 = winapi.dll("ole32")
    ole32.CoInitializeEx(None, 0x2)

    class GUID(ctypes.Structure):
        _fields_ = [("a", W.DWORD), ("b", W.WORD), ("c", W.WORD), ("d", ctypes.c_ubyte * 8)]

    class PROPERTYKEY(ctypes.Structure):
        _fields_ = [("fmtid", GUID), ("pid", W.DWORD)]

    class PROPVARIANT(ctypes.Structure):
        _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort),
                    ("r3", ctypes.c_ushort), ("value", ctypes.c_void_p), ("pad", ctypes.c_void_p)]

    def guid(text):
        out = GUID()
        ole32.CLSIDFromString(text, ctypes.byref(out))
        return out

    def create(clsid, iid):
        ptr = ctypes.c_void_p()
        if ole32.CoCreateInstance(ctypes.byref(guid(clsid)), None, 1, ctypes.byref(guid(iid)), ctypes.byref(ptr)):
            raise OSError("CoCreateInstance")
        return ptr

    def method(obj, index, *argtypes):
        table = ctypes.cast(ctypes.cast(obj, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(table[index])

    def release(obj):
        if obj and obj.value:
            ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(
                ctypes.cast(ctypes.cast(obj, ctypes.POINTER(ctypes.c_void_p))[0],
                            ctypes.POINTER(ctypes.c_void_p))[2])(obj)

    def query(obj, iid):
        out = ctypes.c_void_p()
        if method(obj, 0, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(obj, ctypes.byref(guid(iid)),
                                                                           ctypes.byref(out)):
            raise OSError("QueryInterface")
        return out

    dest = create(_CLSID_LIST, _IID_LIST)
    made = []
    try:
        if app_id:
            method(dest, 3, W.LPCWSTR)(dest, app_id)                                   # SetAppID
        if not paths:
            method(dest, 10, W.LPCWSTR)(dest, app_id)                                  # DeleteList
            return True
        slots, removed = W.UINT(), ctypes.c_void_p()
        if method(dest, 4, ctypes.POINTER(W.UINT), ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(
                dest, ctypes.byref(slots), ctypes.byref(guid(_IID_ARRAY)), ctypes.byref(removed)):   # BeginList
            return False
        made.append(removed)
        gone = set()
        count = W.UINT()
        method(removed, 3, ctypes.POINTER(W.UINT))(removed, ctypes.byref(count))      # IObjectArray.GetCount
        for i in range(count.value):
            item = ctypes.c_void_p()
            if method(removed, 4, W.UINT, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(
                    removed, i, ctypes.byref(guid(_IID_LINK)), ctypes.byref(item)) == 0:  # GetAt as IShellLinkW
                buf = ctypes.create_unicode_buffer(1024)
                method(item, 3, W.LPWSTR, ctypes.c_int, ctypes.c_void_p, W.DWORD)(item, buf, 1024, None, 0)
                gone.add(os.path.normcase(buf.value))
                release(item)
        collection = create(_CLSID_COLLECTION, _IID_COLLECTION)
        made.append(collection)
        key = PROPERTYKEY(guid(_PKEY_TITLE[0]), _PKEY_TITLE[1])
        added = 0
        for path in paths[:max(int(slots.value), 1)]:
            if os.path.normcase(path) in gone:
                continue
            link = create(_CLSID_LINK, _IID_LINK)
            made.append(link)
            method(link, 20, W.LPCWSTR)(link, path)                                    # SetPath
            method(link, 7, W.LPCWSTR)(link, path)                                     # SetDescription (the tip)
            method(link, 9, W.LPCWSTR)(link, os.path.dirname(path))                    # SetWorkingDirectory
            store = query(link, _IID_STORE)
            made.append(store)
            title = ctypes.create_unicode_buffer(os.path.basename(path))
            value = PROPVARIANT(31, 0, 0, 0, ctypes.cast(title, ctypes.c_void_p), None)   # VT_LPWSTR
            method(store, 6, ctypes.POINTER(PROPERTYKEY), ctypes.POINTER(PROPVARIANT))(
                store, ctypes.byref(key), ctypes.byref(value))                         # SetValue
            method(store, 7)(store)                                                    # Commit
            method(collection, 5, ctypes.c_void_p)(collection, link)                   # AddObject
            added += 1
        if added:
            array = query(collection, _IID_ARRAY)
            made.append(array)
            method(dest, 5, W.LPCWSTR, ctypes.c_void_p)(dest, CATEGORY, array)         # AppendCategory
        return method(dest, 8)(dest) == 0                                              # CommitList
    finally:
        for obj in reversed(made):
            release(obj)
        release(dest)
