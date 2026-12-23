"""The network view's shipped data files, stored as Zstandard (.json.zst, 4.37.25): about 17% smaller than the
gzip they replaced (1.5 MB less in the download) and read as fast. Written at one fixed level with no time or
name in them, so the same data gives the same bytes. Read through read_most like any other shipped file: a damaged
file raises OSError (Zstandard's own error is not one), so every reader's own handling of a bad file still
applies. compression.zstd is loaded only when a file is read or written, never at start-up."""
from __future__ import annotations

from typing import IO, Any, Optional, Union

LEVEL = 19                      # (the smallest file without the very slow 20-22; read speed is the same at any)


def _reader_class() -> Any:
    from compression import zstd

    class Reading(zstd.ZstdFile):
        """A ZstdFile whose damaged data raises OSError."""

        def read(self, size: Optional[int] = -1) -> bytes:
            try:
                return super().read(size)
            except zstd.ZstdError as exc:
                raise OSError(f"The file is damaged: {exc}") from exc

        def read1(self, size: Optional[int] = -1) -> bytes:
            try:
                return super().read1(size)
            except zstd.ZstdError as exc:
                raise OSError(f"The file is damaged: {exc}") from exc

        def readinto(self, b: Any) -> int:
            try:
                return super().readinto(b)
            except zstd.ZstdError as exc:
                raise OSError(f"The file is damaged: {exc}") from exc
    return Reading


def open_read(path: str) -> Any:
    """A shipped .json.zst file opened for reading its bytes."""
    return _reader_class()(path, "rb")


def open_write(target: Union[str, IO[bytes]], level: int = LEVEL) -> Any:
    """A .json.zst file (a path, or a file already open for writing) to write bytes to. level: a low one for a file
    made while the planner waits."""
    from compression import zstd
    return zstd.ZstdFile(target, "wb", level=level)
