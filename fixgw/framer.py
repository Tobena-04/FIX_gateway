"""
TCP stream framer: accumulate bytes, yield complete FIX messages.

TCP gives you arbitrary chunk boundaries. The framer's job is to keep a
byte buffer, find `8=`, read `9=<len>`, compute the total message size,
and slice off complete messages.
"""


from __future__ import annotations

from typing import Optional


SOH = b"\x01"
TRAILER_LEN = 7


class Framer:
    def __init__(self):
        self.buffer: bytes = b""

    def feed(self, data: bytes) -> list[bytes]:
        """
        Feed incoming bytes; return zero or more complete raw messages
        """
        self.buffer += data
        messages: list[bytes] = []

        while True:
            msg = self._try_extract()
            if msg is None:
                break
            messages.append(msg)
        return messages

    def _try_extract(self) -> Optional[bytes]:
        buf = self.buffer

        start = buf.find(b"8=")
        if start < 0:
            if len(buf) > 1:
                self.buffer = buf[-1:]
            return None
        if start > 0:
            buf = buf[start:]
            self.buffer = buf

        soh1 = buf.find(SOH)
        if soh1 < 0:
            return None

        soh2 = buf.find(SOH, soh1 + 1)
        if soh2 < 0:
            return None

        length_field = buf[soh1 + 1: soh2]
        if not length_field.startswith(b"9="):
            self.buffer = buf[soh1 + 1:]
            return None

        try:
            body_length = int(length_field[2:])
        except ValueError:
            self.buffer = buf[soh1 + 1:]
            return None

        if body_length < 0:
            self.buffer = buf[soh1 + 1:]
            return None

        total = soh2 + 1 + body_length + TRAILER_LEN
        if len(buf) < total:
            return None

        msg = buf[:total]
        self.buffer = buf[total:]
        return msg
