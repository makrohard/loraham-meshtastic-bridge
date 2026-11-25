# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
import pytest

from loraham_mt import header
from loraham_mt.pb import mesh_pb2

# A bench-recorded routing ACK on LongFast (id 3795803303, channel hash 8, 13 payload bytes), its node numbers
# replaced by synthetic ones (to 0xc0de0002, from 0xc0de0001, relay_node 0x01) and its payload encrypted again for
# the new sender; laid out from the firmware's little-endian PacketHeader with hop_limit 3, hop_start 3.
ACK_FRAME = bytes.fromhex("0200dec0" "0100dec0" "a75c3fe2" "63" "08" "00" "01" "08da96be7fe9c642ea24a0a740")


def packet(**kw):
    p = mesh_pb2.MeshPacket(to=0xC0DE0002, id=3795803303, channel=8, hop_limit=3, hop_start=3, relay_node=0x01,
                            encrypted=bytes.fromhex("08da96be7fe9c642ea24a0a740"))
    setattr(p, "from", 0xC0DE0001)
    for k, v in kw.items():
        setattr(p, k, v)
    return p


def test_the_recorded_frame_decodes_to_its_fields():
    p = header.decode(ACK_FRAME)
    assert (p.to, getattr(p, "from"), p.id, p.channel) == (0xC0DE0002, 0xC0DE0001, 3795803303, 8)
    assert (p.hop_limit, p.hop_start, p.want_ack, p.via_mqtt, p.next_hop, p.relay_node) == (3, 3, False, False, 0, 0x01)
    assert p.encrypted == ACK_FRAME[16:]
    assert p.transport_mechanism == mesh_pb2.MeshPacket.TransportMechanism.TRANSPORT_LORA


def test_the_packet_encodes_to_the_recorded_bytes():
    assert header.encode(packet()) == ACK_FRAME


def test_flag_bits():
    rf = header.encode(packet(hop_limit=5, hop_start=7, want_ack=True, via_mqtt=True))
    assert rf[12] == 5 | 0x08 | 0x10 | (7 << 5)


def test_without_hop_start_next_hop_and_relay_are_not_taken():
    rf = header.encode(packet(hop_start=0, hop_limit=0, next_hop=0x11, relay_node=0x22))
    p = header.decode(rf)
    assert (p.next_hop, p.relay_node) == (0, 0)
    assert header.decode(header.encode(packet(next_hop=0x11))).next_hop == 0x11


@pytest.mark.parametrize(("change", "code"), [
    ({"from": 0}, header.BAD_REQUEST),
    ({"hop_limit": 8}, header.BAD_REQUEST),
    ({"hop_start": 8}, header.BAD_REQUEST),
    ({"to": 1}, header.BAD_REQUEST),
    ({"encrypted": b"x" * (header.MAX_PAYLOAD + 1)}, header.TOO_LARGE),
])
def test_frames_a_transparent_node_refuses(change, code):
    with pytest.raises(header.FrameRefused) as e:
        header.encode(packet(**change))
    assert e.value.code == code


def test_the_largest_payload_fits_255_bytes():
    assert len(header.encode(packet(encrypted=b"x" * header.MAX_PAYLOAD))) == 255


def test_a_decoded_packet_is_not_a_frame():
    p = mesh_pb2.MeshPacket(to=1, decoded=mesh_pb2.Data(payload=b"x"))
    setattr(p, "from", 5)
    with pytest.raises(header.FrameRefused):
        header.encode(p)


def test_received_frames_a_node_drops():
    assert header.decode(ACK_FRAME[:15]) is None
    assert header.decode(ACK_FRAME[:4] + bytes(4) + ACK_FRAME[8:]) is None  # no sender
