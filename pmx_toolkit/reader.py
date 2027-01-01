"""Low-level binary reader helpers for the PMX format."""

from __future__ import annotations

import struct


class PMXError(ValueError):
    """Raised when a byte stream violates the PMX container structure."""


_INDEX_FORMATS = {
    (1, True): "<b",
    (2, True): "<h",
    (4, True): "<i",
    (1, False): "<B",
    (2, False): "<H",
    (4, False): "<I",
}


class ByteReader:
    """Bounds-checked sequential reader over an in-memory byte buffer."""

    def __init__(self, data: bytes):
        self.data = bytes(data)
        self.pos = 0

    def take(self, size: int) -> bytes:
        if size < 0:
            raise PMXError(f"Negative byte read size {size} at offset {self.pos}")
        end = self.pos + size
        if end > len(self.data):
            raise PMXError(
                f"Truncated PMX stream at offset {self.pos}: "
                f"requested {size} bytes, only {len(self.data) - self.pos} available"
            )
        result = self.data[self.pos:end]
        self.pos = end
        return result

    def skip(self, size: int) -> None:
        self.take(size)

    def number(self, fmt: str):
        size = struct.calcsize(fmt)
        return struct.unpack(fmt, self.take(size))[0]

    def text(self, encoding: str) -> str:
        size = self.number("<i")
        if size < 0:
            raise PMXError(f"Negative text byte length {size} at offset {self.pos}")
        return self.take(size).decode(encoding, errors="replace").rstrip("\x00")

    def index(self, size: int, signed: bool = True) -> int:
        fmt = _INDEX_FORMATS.get((size, signed))
        if fmt is None:
            raise PMXError(f"Invalid PMX index byte size {size}")
        return self.number(fmt)
