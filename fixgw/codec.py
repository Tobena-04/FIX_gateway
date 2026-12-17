from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Optional

SOH = b"\x01"
BEGIN_STRING = "FIX.4.4"


HEADER_TAGS = (35, 49, 56, 34, 52)


class FixDecodeError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class FixMessage:
    """
    Contains ordered list of pairs with helpers get, set and ovr __eq__ and __repr__
    """
    fields: list[tuple[int, str]] = field(default_factory=list)

    def get(self, tag: int, default: Optional[str] = None) -> Optional[str]:
        for t, v in self.fields:
            if t == tag:
                return v
        return default

    def set(self, tag: int, value: str) -> "FixMessage":
        value = str(value)
        for i, (t, _) in enumerate(self.fields):
            if t == tag:
                self.fields[i] = (tag, value)
                return self
        self.fields.append((tag, value))
        return self

    def __eq__(self, other: object) -> bool:
        return isinstance(other, FixMessage) and self.fields == other.fields

    def __repr__(self) -> str:
        return f"FixMessage({self.fields!r})"


def encode(msg: FixMessage, begin_string: str = BEGIN_STRING) -> bytes:
    """
    inserts header field, computes body_length and appends 10 + checkSUM and appropriate SOH
    """
    if msg.get(8) is not None or msg.get(9) is not None or msg.get(10) is not None:
        raise ValueError("Do not set tags 8, 9, or 10 manually")

    header_fields: list[tuple[int, str]] = []
    for tag in HEADER_TAGS:
        v = msg.get(tag)
        if v is not None:
            header_fields.append((tag, v))

    body_fields: list[tuple[int, str]] = [
        (t, v) for (t, v) in msg.fields if t not in HEADER_TAGS
    ]

    all_body = header_fields + body_fields
    body_bytes = b"".join(f"{t}={v}".encode("utf-8") + SOH for t, v in all_body)

    body_length = len(body_bytes)
    prefix = (
        f"8={begin_string}".encode("ascii")
        + SOH
        + f"9={body_length}".encode("ascii")
        + SOH
    )
    checksum_payload = prefix + body_bytes
    checksum = sum(checksum_payload) % 256
    trailer = f"10={checksum:03d}".encode("ascii") + SOH

    return checksum_payload + trailer


def _parse_fields(body: bytes) -> list[tuple[int, str]]:

    fields: list[tuple[int, str]] = []

    for token in body.split(SOH):
        if not token:
            continue
        eq = token.find(b"=")
        if eq < 0:
            raise FixDecodeError("MALFORMED_FIELD", f"Field missing '=': {token!r}")

        try:
            tag = int(token[:eq])
        except ValueError:
            raise FixDecodeError("MALFORMED_FIELD", f"Tag not integer: {token[:eq]!r}")

        value = token[eq + 1:].decode("utf-8", errors="replace")
        fields.append((tag, value))

    return fields


def decode(raw: bytes) -> FixMessage:
    """
    Validates beginstring, bodylength, checksum; raises a
    typed FixDecodeError with a reason
    """
    if not raw:
        raise FixDecodeError("EMPTY", "Empty message")

    soh1 = raw.find(SOH)
    if soh1 < 0:
        raise FixDecodeError("MISSING_SOH", "No SOH found")

    first = raw[:soh1]
    if not first.startswith(b"8="):
        raise FixDecodeError(
            "MISSING_BEGIN_STRING", "Message must start with 8="
            )

    begin_string = first[2:].decode("ascii", errors="replace")
    if begin_string != BEGIN_STRING:
        raise FixDecodeError(
            "UNSUPPORTED_BEGIN_STRING", f"Unsupported BeginString: {begin_string}"
            )

    soh2 = raw.find(SOH, soh1 + 1)
    if soh2 < 0:
        raise FixDecodeError(
            "MISSING_SOH", "No second SOH found"
        )

    second = raw[soh1 + 1: soh2]
    if not second.startswith(b"9="):
        raise FixDecodeError(
            "MISSING_BODY_LENGTH", "Second field must be 9="
            )

    try:
        body_length = int(second[2:])
    except ValueError:
        raise FixDecodeError(
            "INVALID_BODY_LENGTH", "BodyLength must be integer"
        )

    body_start = soh2 + 1
    body_end = body_start + body_length
    trailer_end = body_end + 7
    if len(raw) < trailer_end:
        raise FixDecodeError(
            "TRUNCATED", "Message shorter than declared length"
        )
    if len(raw) > trailer_end:
        raise FixDecodeError(
            "TRAILING_DATA", "Unexpected bytes after trailer"
        )

    trailer = raw[body_end:trailer_end]
    if not trailer.startswith(b"10=") or trailer[-1:] != SOH:
        raise FixDecodeError(
            "MISSING_TRAILER", "Trailer must be 10=###<SOH>"
        )

    try:
        declared = int(trailer[3:6])
    except ValueError:
        raise FixDecodeError(
            "INVALID_CHECKSUM", "Checksum must be 3 digits"
        )

    actual = sum(raw[:body_end]) % 256
    if actual != declared:
        raise FixDecodeError(
            "BAD_CHECKSUM",
            f"Checksum mismatch: declared={declared}, actual={actual}"
        )

    fields = _parse_fields(raw[body_start:body_end])
    return FixMessage(fields=fields)


def iter_messages(buf: bytes) -> Iterable[bytes]:
    """
    Convenience: yield complete FIX messages froma buffer (no partials)
    """

    while buf:
        soh1 = buf.find(SOH)
        if soh1 < 0:
            return
        soh2 = buf.find(SOH, soh1 + 1)
        if soh2 < 0:
            return

        try:
            body_length = int(buf[soh1 + 2:soh2])
        except ValueError:
            return

        total = soh2 + 1 + body_length + 7
        if len(buf) < total:
            return
        yield buf[:total]
        buf = buf[total:]
