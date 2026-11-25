# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
"""The 16-byte Meshtastic radio header in front of the ciphertext, and the node-side frame rules.

Layout (meshtastic/firmware 84ba952a src/mesh/RadioInterface.h:36-56 PacketHeader, little-endian):
to, from, id as uint32, then flags (hop_limit bits 0-2, want_ack bit 3, via_mqtt bit 4, hop_start
bits 5-7, :26-30), channel hash, next_hop and relay_node as one byte each; encoded as
RadioInterface.cpp:1617-1650 does. The rules are the ones a transparent-mode node applies (#12283):
no sender, or a hop field over 3 bits, is a bad request (src/mesh/MeshService.cpp:365-383); a
payload over what fits behind the header (RadioInterface.h:74) is too large (src/mesh/Router.cpp:
634-652); a received frame without a sender is dropped and one without hop_start carries no
next_hop/relay_node (src/mesh/RadioLibInterface.cpp:930-957).
"""

import struct

from .pb import mesh_pb2

HEADER = struct.Struct("<IIIBBBB")
MAX_LORA_PAYLOAD = 255
MAX_PAYLOAD = MAX_LORA_PAYLOAD - HEADER.size
HOP_MAX = 7
NODENUM_BROADCAST_NO_LORA = 1

BAD_REQUEST = mesh_pb2.Routing.Error.BAD_REQUEST
TOO_LARGE = mesh_pb2.Routing.Error.TOO_LARGE


class FrameRefused(Exception):
    """A frame the node does not send; `code` is the QueueStatus result it reports."""

    def __init__(self, code: int, why: str):
        super().__init__(why)
        self.code = code


def encode(p: mesh_pb2.MeshPacket) -> bytes:
    if p.WhichOneof("payload_variant") != "encrypted":
        raise FrameRefused(BAD_REQUEST, "not an encrypted packet")
    if getattr(p, "from") == 0:
        raise FrameRefused(BAD_REQUEST, "no sender")
    if p.hop_limit > HOP_MAX or p.hop_start > HOP_MAX:
        raise FrameRefused(BAD_REQUEST, "hop field over 3 bits")
    if p.to == NODENUM_BROADCAST_NO_LORA:
        raise FrameRefused(BAD_REQUEST, "a no-LoRa destination")
    if len(p.encrypted) > MAX_PAYLOAD:
        raise FrameRefused(TOO_LARGE, f"{len(p.encrypted)} payload bytes, over {MAX_PAYLOAD}")
    flags = p.hop_limit | (0x08 if p.want_ack else 0) | (0x10 if p.via_mqtt else 0) | (p.hop_start << 5)
    return HEADER.pack(p.to, getattr(p, "from"), p.id, flags, p.channel & 0xFF, p.next_hop & 0xFF,
                       p.relay_node & 0xFF) + p.encrypted


def decode(rf: bytes) -> mesh_pb2.MeshPacket | None:
    """The received frame as an encrypted MeshPacket, or None for one a node drops."""
    if len(rf) < HEADER.size:
        return None
    to, sender, pid, flags, channel, next_hop, relay = HEADER.unpack_from(rf)
    if sender == 0:
        return None
    p = mesh_pb2.MeshPacket(to=to, id=pid, channel=channel, encrypted=rf[HEADER.size:],
                            hop_limit=flags & 0x07, want_ack=bool(flags & 0x08),
                            via_mqtt=bool(flags & 0x10), hop_start=flags >> 5,
                            transport_mechanism=mesh_pb2.MeshPacket.TransportMechanism.TRANSPORT_LORA)
    setattr(p, "from", sender)
    if p.hop_start:
        p.next_hop, p.relay_node = next_hop, relay
    return p
