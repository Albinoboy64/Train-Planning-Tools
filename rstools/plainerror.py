"""An error's reason in plain words, for a message the planner reads: this app's own words as they are, and a plain
reason in place of Python's, Windows' or a library's ('[WinError 3] The system cannot find the path specified',
'unclosed token: line 1, column 898'), which go to the error log instead."""
from __future__ import annotations

import os
import re

_CUT_SHORT = (3, 5, 6)                      # expat's codes: no element found, unclosed token, partial character
_NETWORK = (51, 53, 55, 59, 64, 67, 1222, 1231, 1232)          # Windows' errors for a share that does not answer
# the words Python's own ValueErrors start with (one this app raised is already in words for the user)
_PYTHON_WORDS = ("invalid literal", "could not convert", "not enough values", "too many values", "time data",
                 "unconverted data", "month must", "day is out", "day must", "year ", "hour must", "minute must",
                 "invalid isoformat", "substring not found", "embedded null", "expecting ", "extra data",
                 "unterminated string", "invalid control", "invalid \\", "i/o operation", "buffer ")


def _parse_words(exc: BaseException) -> str:
    """Why an XML could not be read ('unclosed token: line 812, column 4' -> 'it stops part way through, at line
    812')."""
    line = (getattr(exc, "position", None) or (0, 0))[0]
    if getattr(exc, "code", 0) in _CUT_SHORT:
        return f"it stops part way through, at line {line:,}" if line > 1 else "it is empty or stops part way through"
    return f"it is damaged at line {line:,}" if line > 1 else "it is damaged or is not an XML"


def _windows_words(exc: OSError) -> str:
    import errno
    if isinstance(exc, FileNotFoundError):
        return "it could not be found"
    if isinstance(exc, PermissionError):
        return "it may be open in another program, or you may not have permission to use it"
    if isinstance(exc, IsADirectoryError):
        return "it is a folder, not a file"
    if exc.errno == errno.ENOSPC:
        return "the disk is full"
    if getattr(exc, "winerror", None) in _NETWORK:
        return "the network drive did not answer"
    if exc.errno == errno.ENAMETOOLONG or getattr(exc, "winerror", None) == 206:
        return "its path is too long for Windows"
    return "Windows could not open or save it"


def _own(exc: BaseException) -> bool:
    """True for an error whose words this app wrote."""
    if type(exc).__module__.split(".")[0] in ("cwn_compare", "rstools", "tpt_qt"):
        return True
    if type(exc).__module__.startswith("urllib") or isinstance(exc, (TimeoutError, ConnectionError)):
        return False                                    # (Python's words, though they come without a number)
    return isinstance(exc, OSError) and exc.errno is None and getattr(exc, "winerror", None) is None and bool(str(exc))


def sentence(exc: BaseException, path: str = "") -> str:
    """An error as a whole message: this app's own words as they are, else the file (`path`, or the one the error
    names) and the reason ("'plan.xml' could not be read: it could not be found.")."""
    if _own(exc):
        return str(exc)
    reason, name = because(exc), os.path.basename(path or str(getattr(exc, "filename", None) or ""))
    if name and isinstance(exc, FileNotFoundError):
        from rstools.fsutil import no_file
        return no_file(path or str(exc.filename))
    return f"'{name}' could not be read: {reason}." if name else f"{reason[:1].upper()}{reason[1:]}."


def because(exc: BaseException) -> str:
    """An error's reason, to go in brackets or after a colon in a message for the planner: this app's own words as
    they are (less the full stop), and a plain reason in place of Python's, Windows' or a library's ('[WinError 3]
    The system cannot find the path specified', 'unclosed token: line 1, column 898')."""
    kind, text = type(exc), str(exc).strip()
    if kind.__module__.split(".")[0] in ("cwn_compare", "rstools", "tpt_qt"):
        text = re.sub(r"^'[^']+' is not ", "it is not ", text)              # (the message round it names the file)
        return text.removesuffix(".") or "it could not be read"
    if kind.__name__ == "HTTPError":
        return f"the website answered with error {getattr(exc, 'code', '')}".rstrip()
    if isinstance(exc, TimeoutError):
        return "there was no answer in time"
    if kind.__name__ in ("URLError", "gaierror") or isinstance(exc, ConnectionError):
        return "there was no answer: check the internet connection"
    if kind.__name__ == "ParseError":
        # (one this app raised, a wrong encoding, has words of its own and no code)
        return _parse_words(exc) if getattr(exc, "code", None) is not None else text.removesuffix(".")
    if isinstance(exc, OSError):
        if exc.errno is None and getattr(exc, "winerror", None) is None and text:
            return text.removesuffix(".")               # (raised by this app, in words)
        return _windows_words(exc)
    if isinstance(exc, UnicodeError):
        return "it holds text that cannot be read"
    if "password" in text.lower():                      # (PDFium and zipfile, by their words alone)
        return "it needs a password"
    if isinstance(exc, MemoryError):
        return "there was not enough memory"
    if kind is ValueError and text and not text.lower().startswith(_PYTHON_WORDS):
        return text.removesuffix(".")
    from rstools import errorlog
    errorlog.note_once("The reason given for a file that could not be read", exc)      # (its own words, for the log)
    if isinstance(exc, (LookupError, AttributeError, TypeError, ArithmeticError)):
        return "its layout is not one this version reads"
    return "it may be damaged, or not the kind of file it should be"
