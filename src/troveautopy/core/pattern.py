from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AobPattern:
    """Parsed array-of-bytes pattern with wildcard mask."""

    bytes_: bytes
    mask: bytes

    @property
    def size(self) -> int:
        return len(self.bytes_)


def parse_aob(pattern: str) -> AobPattern:
    """Parse patterns like '48 8B ?? XX 90' into bytes plus mask.

    Wildcards can be written as ??, ?, XX, or X. Separators may be spaces
    or commas. All concrete tokens must be full bytes.
    """

    cleaned = pattern.replace(",", " ")
    tokens = [token.strip() for token in cleaned.split() if token.strip()]
    data = bytearray()
    mask = bytearray()

    for token in tokens:
        upper = token.upper()
        if upper in {"?", "??", "X", "XX"}:
            data.append(0)
            mask.append(0)
            continue
        if len(upper) != 2:
            raise ValueError(f"Invalid AOB token: {token!r}")
        try:
            data.append(int(upper, 16))
        except ValueError as exc:
            raise ValueError(f"Invalid AOB byte: {token!r}") from exc
        mask.append(0xFF)

    if not data:
        raise ValueError("AOB pattern cannot be empty")
    return AobPattern(bytes(data), bytes(mask))


def find_aob(data: bytes, pattern: AobPattern) -> list[int]:
    """Return every offset where pattern matches data."""

    if pattern.size > len(data):
        return []

    hits: list[int] = []
    last_start = len(data) - pattern.size
    pattern_bytes = pattern.bytes_
    mask = pattern.mask

    for start in range(last_start + 1):
        for idx in range(pattern.size):
            if mask[idx] and data[start + idx] != pattern_bytes[idx]:
                break
        else:
            hits.append(start)
    return hits
