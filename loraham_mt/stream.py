# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
"""The Meshtastic client-API stream framing: 0x94 0xC3, a big-endian 16-bit length, then a protobuf.

The parser is the StreamAPI state machine of the firmware (meshtastic/firmware 84ba952a
src/mesh/StreamAPI.cpp:95-125, mirrored by TransparentRadio.cpp:259-285), so a run of wake bytes
(TransparentRadio.cpp:21,224), line noise or an oversized length (src/mesh/PhoneAPI.h:19) are
skipped the same way.
"""

START1, START2 = 0x94, 0xC3
HEADER_LEN = 4
MAX_SIZE = 512  # MAX_TO_FROM_RADIO_SIZE


def frame(payload: bytes) -> bytes:
    if len(payload) > MAX_SIZE:
        raise ValueError(f"frame payload {len(payload)} bytes, over {MAX_SIZE}")
    return bytes((START1, START2, len(payload) >> 8, len(payload) & 0xFF)) + payload


class Deframer:
    """Feed it bytes as they arrive; it returns the complete payloads found so far."""

    def __init__(self):
        self._buf = bytearray()

    def feed(self, data: bytes) -> list[bytes]:
        out = []
        for c in data:
            ptr = len(self._buf)
            self._buf.append(c)
            if ptr == 0:
                if c != START1:
                    self._buf.clear()
            elif ptr == 1:
                if c != START2:
                    self._buf[:] = b"" if c != START1 else bytes((START1,))
            elif ptr >= HEADER_LEN - 1:
                length = (self._buf[2] << 8) | self._buf[3]
                if ptr == HEADER_LEN - 1 and length > MAX_SIZE:
                    self._buf.clear()
                elif ptr + 1 >= length + HEADER_LEN:
                    out.append(bytes(self._buf[HEADER_LEN:]))
                    self._buf.clear()
        return out
