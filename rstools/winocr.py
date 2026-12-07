"""Windows' own text recognition (Windows.Media.Ocr, part of Windows 10 and 11) through ctypes, so nothing needs
installing. It reads the Sectional Appendix's Table A pages, which are scanned pictures. It is native code: call it
in a helper process (rstools.isolate)."""
from __future__ import annotations

import ctypes
import sys
import time
import uuid
from ctypes import POINTER, byref, c_float, c_int32, c_ubyte, c_uint32, c_ulong, c_void_p
from typing import Any, Callable, List, NamedTuple, Optional

GRAY8 = 62                          # Windows.Graphics.Imaging.BitmapPixelFormat.Gray8
WAIT_FOR = 120.0                    # seconds one page may take before it is given up
_IID = {
    "OcrEngineStatics": "5bffa85a-3384-3540-9940-699120d428a8",
    "SoftwareBitmapStatics": "df0385db-672f-4a9d-806e-c2442f343e86",
    "BufferFactory": "71af914d-c10f-484b-bc50-14bc623b3a27",
    "BufferByteAccess": "905a0fef-bc53-11df-8c49-001e4fc686da",
    "AsyncInfo": "00000036-0000-0000-c000-000000000046",
    "LanguageFactory": "9b0252ac-0c27-44f8-b792-9793fb66c63e",
}


class OcrUnavailable(OSError):
    """Windows' text recognition can't be used here (not Windows 10 or later, or no language it reads)."""


class Word(NamedTuple):
    text: str
    x: float                        # the word's box, in the picture's pixels
    y: float
    w: float
    h: float


class Line(NamedTuple):
    text: str
    words: tuple                    # Word, left to right


class _GUID(ctypes.Structure):
    _fields_ = [("data", c_ubyte * 16)]


class _Rect(ctypes.Structure):
    _fields_ = [("x", c_float), ("y", c_float), ("w", c_float), ("h", c_float)]


def _guid(name: str) -> _GUID:
    return _GUID.from_buffer_copy(uuid.UUID(_IID[name]).bytes_le)


def _method(obj: c_void_p, index: int, *argtypes) -> Callable[..., Any]:
    """The COM method at `index` of obj's table, called with obj first; a failing HRESULT raises OSError."""
    table = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
    fn = ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, *argtypes)(table[index])
    return lambda *args: fn(obj, *args)


def _release(obj: c_void_p) -> None:
    if obj:
        table = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
        ctypes.WINFUNCTYPE(c_ulong, c_void_p)(table[2])(obj)


def _query(obj: c_void_p, name: str) -> c_void_p:
    out = c_void_p()
    _method(obj, 0, POINTER(_GUID), POINTER(c_void_p))(byref(_guid(name)), byref(out))
    return out


class Recognizer:
    """One text recognition engine, for many pictures in a row: `with Recognizer() as ocr: ocr.read(...)`."""

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise OcrUnavailable("Reading scanned pages needs Windows 10 or later.")
        try:
            self._com = ctypes.WinDLL("combase")
        except OSError:
            raise OcrUnavailable("Reading scanned pages needs Windows 10 or later.") from None
        c = self._com
        c.WindowsCreateString.argtypes = (ctypes.c_wchar_p, c_uint32, POINTER(c_void_p))
        c.WindowsDeleteString.argtypes = (c_void_p,)
        c.WindowsGetStringRawBuffer.argtypes = (c_void_p, POINTER(c_uint32))
        c.WindowsGetStringRawBuffer.restype = c_void_p
        c.RoGetActivationFactory.argtypes = (c_void_p, POINTER(_GUID), POINTER(c_void_p))
        c.RoInitialize.argtypes = (c_int32,)
        c.RoInitialize(1)                            # multithreaded; already set up on this thread is fine
        self._held: List[c_void_p] = []
        try:
            statics = self._factory("Windows.Media.Ocr.OcrEngine", "OcrEngineStatics")
            self._max = c_uint32()
            _method(statics, 6, POINTER(c_uint32))(byref(self._max))
            self._engine = self._hold(self._create(statics))
            self._bitmaps = self._factory("Windows.Graphics.Imaging.SoftwareBitmap", "SoftwareBitmapStatics")
            self._buffers = self._factory("Windows.Storage.Streams.Buffer", "BufferFactory")
        except OSError as e:
            self.close()
            raise OcrUnavailable(f"Windows' text recognition could not be started ({e.strerror or e}).") from None

    def _create(self, statics: c_void_p) -> c_void_p:
        engine = c_void_p()
        _method(statics, 10, POINTER(c_void_p))(byref(engine))       # TryCreateFromUserProfileLanguages
        if engine:
            return engine
        languages = self._factory("Windows.Globalization.Language", "LanguageFactory")
        for tag in ("en-GB", "en-US"):
            lang = c_void_p()
            name = self._string(tag)
            try:
                _method(languages, 6, c_void_p, POINTER(c_void_p))(name, byref(lang))
            except OSError:
                continue
            finally:
                self._com.WindowsDeleteString(name)
            try:
                _method(statics, 9, c_void_p, POINTER(c_void_p))(lang, byref(engine))   # TryCreateFromLanguage
            finally:
                _release(lang)
            if engine:
                return engine
        raise OcrUnavailable("Windows' text recognition has no English language installed. Add English in "
                             "Windows Settings > Time & language > Language & region, then try again.")

    def _string(self, text: str) -> c_void_p:
        out = c_void_p()
        hr = self._com.WindowsCreateString(text, len(text), byref(out))
        if hr:
            raise OSError(hr, "WindowsCreateString")
        return out

    def _text(self, hstring: c_void_p) -> str:
        if not hstring:
            return ""
        n = c_uint32()
        try:
            ptr = self._com.WindowsGetStringRawBuffer(hstring, byref(n))
            return ctypes.wstring_at(ptr, n.value) if ptr else ""
        finally:
            self._com.WindowsDeleteString(hstring)

    def _factory(self, cls: str, iid: str) -> c_void_p:
        name, out = self._string(cls), c_void_p()
        try:
            hr = self._com.RoGetActivationFactory(name, byref(_guid(iid)), byref(out))
        finally:
            self._com.WindowsDeleteString(name)
        if hr:
            raise OSError(hr & 0xFFFFFFFF, f"{cls} is not available")
        return self._hold(out)

    def _hold(self, obj: c_void_p) -> c_void_p:
        self._held.append(obj)
        return obj

    @property
    def max_size(self) -> int:
        """The widest or tallest picture Windows reads, in pixels."""
        return int(self._max.value)

    def read(self, pixels: bytes, width: int, height: int) -> List[Line]:
        """The lines of text in a greyscale picture (one byte a pixel, rows packed, top to bottom)."""
        if width <= 0 or height <= 0 or len(pixels) < width * height:
            raise ValueError("picture size does not match its pixels")
        if max(width, height) > self.max_size:
            raise ValueError(f"picture larger than {self.max_size} pixels")
        n = width * height
        buf, access, bitmap, op, info, result, lines = (c_void_p() for _ in range(7))
        try:
            _method(self._buffers, 6, c_uint32, POINTER(c_void_p))(n, byref(buf))
            access = _query(buf, "BufferByteAccess")
            data = POINTER(c_ubyte)()
            _method(access, 3, POINTER(POINTER(c_ubyte)))(byref(data))
            ctypes.memmove(data, pixels, n)
            _method(buf, 8, c_uint32)(n)                                  # put_Length
            _method(self._bitmaps, 9, c_void_p, c_int32, c_int32, c_int32, POINTER(c_void_p))(
                buf, GRAY8, width, height, byref(bitmap))                 # CreateCopyFromBuffer
            _method(self._engine, 6, c_void_p, POINTER(c_void_p))(bitmap, byref(op))   # RecognizeAsync
            info = _query(op, "AsyncInfo")
            status, start = c_int32(), time.monotonic()
            while True:
                _method(info, 7, POINTER(c_int32))(byref(status))
                if status.value:
                    break
                if time.monotonic() - start > WAIT_FOR:
                    _method(info, 9)()                                    # Cancel
                    raise TimeoutError("Windows' text recognition took too long on one page.")
                time.sleep(0.004)
            if status.value != 1:
                raise OSError(f"Windows' text recognition could not read a page (status {status.value}).")
            _method(op, 8, POINTER(c_void_p))(byref(result))              # GetResults
            _method(result, 6, POINTER(c_void_p))(byref(lines))
            return self._lines(lines)
        finally:
            for obj in (lines, result, info, op, bitmap, access, buf):
                _release(obj)

    def _lines(self, view: c_void_p) -> List[Line]:
        out: List[Line] = []
        count = c_uint32()
        _method(view, 7, POINTER(c_uint32))(byref(count))
        for i in range(count.value):
            line, words, text = c_void_p(), c_void_p(), c_void_p()
            try:
                _method(view, 6, c_uint32, POINTER(c_void_p))(i, byref(line))
                _method(line, 7, POINTER(c_void_p))(byref(text))
                line_text = self._text(text)
                _method(line, 6, POINTER(c_void_p))(byref(words))
                out.append(Line(line_text, tuple(self._words(words))))
            finally:
                _release(words)
                _release(line)
        return out

    def _words(self, view: c_void_p) -> List[Word]:
        out: List[Word] = []
        count = c_uint32()
        _method(view, 7, POINTER(c_uint32))(byref(count))
        for i in range(count.value):
            word, text, rect = c_void_p(), c_void_p(), _Rect()
            try:
                _method(view, 6, c_uint32, POINTER(c_void_p))(i, byref(word))
                _method(word, 6, POINTER(_Rect))(byref(rect))
                _method(word, 7, POINTER(c_void_p))(byref(text))
                out.append(Word(self._text(text), rect.x, rect.y, rect.w, rect.h))
            finally:
                _release(word)
        return out

    def close(self) -> None:
        while self._held:
            _release(self._held.pop())

    def __enter__(self) -> "Recognizer":
        return self

    def __exit__(self, *exc: Optional[object]) -> None:
        self.close()
