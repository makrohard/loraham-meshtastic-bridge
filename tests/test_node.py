# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
"""The bridge through its public path: a client speaking as meshtasticd's transparent radio over TCP,
the bridge, and a fake daemon on unix sockets."""

import asyncio
import contextlib
import gc
import pathlib
import re
import socket
import weakref

import pytest
from fakes import WAIT_S, Client, Rig, encrypted, long_fast, until

from loraham_mt import header, node
from loraham_mt.pb import admin_pb2, config_pb2, mesh_pb2
from loraham_mt.stream import frame

LONG_FAST_SET = "SET MODE=LORA FREQ=869.525 SF=11 BW=250 CR=5 SYNC=0x2B PREAMBLE=16 CRC=1 LDRO=AUTO POWER=10"


@pytest.fixture(autouse=True)
def fast_reconnect(monkeypatch):
    monkeypatch.setattr(node, "RECONNECT_S", 0.05)


def run(coro):
    asyncio.run(asyncio.wait_for(coro, 20))


async def link_closed(c: Client) -> bool:
    try:
        while True:
            await c.recv()
    except EOFError:
        return True


async def nothing_sent(rig: Rig, settle=0.2):
    await asyncio.sleep(settle)
    return rig.daemon.frames == []


# -- handshake and config ----------------------------------------------------

def test_the_config_dump_is_what_meshtasticd_waits_for(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c = await Client.connect(rig.port)
            kinds = [f.WhichOneof("payload_variant") for f in await c.config_dump()]
            assert kinds == ["my_info", "metadata", "config", "config_complete_id"]
            c.pending.clear()
    run(go())


def test_the_version_is_honest_and_not_a_meshtastic_one(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c = await Client.connect(rig.port)
            dump = await c.config_dump()
            v = dump[1].metadata.firmware_version
            assert v.startswith("loraham-mt ") and not re.match(r"\d+\.\d+\.\d+", v)
            assert dump[0].my_info.my_node_num == Rig.NODE
            assert dump[3].config_complete_id == 69420
    run(go())


def test_the_metadata_fits_meshtasticds_nanopb_limit():
    """meshtasticd decodes FromRadio with nanopb: a string over its max_size makes the whole frame undecodable."""
    options = (pathlib.Path(__file__).parents[1] / "protobufs" / "meshtastic" / "mesh.options").read_text()
    max_size = int(re.search(r"^\*DeviceMetadata\.firmware_version max_size:(\d+)", options, re.MULTILINE).group(1))
    assert len(node.VERSION.encode()) <= max_size - 1      # nanopb counts the terminating NUL


def test_no_free_before_the_read_back(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c = await Client.connect(rig.port)
            await c.config_dump()
            qs = (await c.recv_kind("queueStatus")).queueStatus
            assert qs.free == 0 and qs.maxlen == node.QUEUE_MAX
            assert rig.daemon.sets() == []
    run(go())


def test_a_push_is_set_read_back_and_opens_the_gate(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            _c, got = await rig.ready_client()
            assert rig.daemon.sets() == [LONG_FAST_SET]
            assert rig.daemon.lines[-1] == "GET RADIO"
            assert got.transparent_mode and got.tx_power == 10   # tx_power 0 clamped to max_power
            assert rig.bridge.confirmed
    run(go())


def test_the_queue_status_after_the_read_back_shows_free(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c = await Client.connect(rig.port)
            await c.config_dump()
            await c.recv_kind("queueStatus")
            await c.push(Rig.NODE, long_fast())
            assert (await c.recv_kind("queueStatus")).queueStatus.free == node.QUEUE_MAX
    run(go())


def test_a_read_back_that_differs_keeps_the_old_config_and_the_gate_shut(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            rig.daemon.readback_override = {"POWER": "17"}
            c = await Client.connect(rig.port)
            await c.config_dump()
            got = await c.push(Rig.NODE, long_fast())
            assert not got.transparent_mode            # refused whole: meshtasticd reads Refused
            assert (await c.recv_kind("queueStatus")).queueStatus.free == 0
            assert not rig.bridge.confirmed
    run(go())


def test_no_tx_packet_before_the_read_back(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c, _ = await rig.ready_client()
            rig.daemon.readback_override = {"SF": "9"}
            got = await c.push(Rig.NODE, long_fast(modem_preset=long_fast().ModemPreset.SHORT_FAST))
            assert got.modem_preset == long_fast().ModemPreset.LONG_FAST and got.transparent_mode
            await c.recv_kind("queueStatus")
            c.send(packet=encrypted())
            qs = (await c.recv_kind("queueStatus")).queueStatus
            assert qs.res == header.BAD_REQUEST and qs.free == 0
            assert await nothing_sent(rig)
    run(go())


def test_a_daemon_refusal_keeps_the_old_config(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            rig.daemon.set_reply = "ERR INVALID"
            c = await Client.connect(rig.port)
            await c.config_dump()
            assert not (await c.push(Rig.NODE, long_fast())).transparent_mode
            assert "GET RADIO" not in rig.daemon.lines
    run(go())


def test_an_eu_433_push_is_set_and_read_back(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            _c, got = await rig.ready_client(region=long_fast().RegionCode.EU_433, channel_num=4)
            assert rig.daemon.sets() == [LONG_FAST_SET.replace("FREQ=869.525", "FREQ=433.875")]
            assert got.region == long_fast().RegionCode.EU_433 and got.transparent_mode and got.tx_power == 10
            assert rig.bridge.confirmed
    run(go())


def test_a_setting_outside_the_table_never_reaches_the_daemon(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c = await Client.connect(rig.port)
            await c.config_dump()
            got = await c.push(Rig.NODE, long_fast(region=long_fast().RegionCode.US))
            assert got.region == long_fast().RegionCode.EU_868 and not got.transparent_mode
            assert rig.daemon.sets() == []
    run(go())


def test_below_the_power_floor_the_config_is_taken_but_the_gate_stays_shut(tmp_path, caplog):
    async def go():
        async with Rig(tmp_path, chip="SX127x") as rig:
            c = await Client.connect(rig.port)
            await c.config_dump()
            await c.recv_kind("queueStatus")
            got = await c.push(Rig.NODE, long_fast(tx_power=1))
            assert got.tx_power == 1 and got.transparent_mode
            assert "POWER" not in rig.daemon.sets()[0]
            assert (await c.recv_kind("queueStatus")).queueStatus.free == 0
            c.send(packet=encrypted())
            assert (await c.recv_kind("queueStatus")).queueStatus.res == header.BAD_REQUEST
            assert await nothing_sent(rig)
    run(go())
    assert any(r.levelname == "ERROR" and "not confirmed" in r.getMessage() for r in caplog.records)


def test_a_frame_waiting_when_the_gate_shuts_is_not_sent(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c, _ = await rig.ready_client()
            rig.daemon.tx_hold = asyncio.Event()
            c.send(packet=encrypted(pid=1))
            c.send(packet=encrypted(pid=2))
            await asyncio.wait_for(rig.daemon.got_frame.wait(), 3)      # frame 1 on air, frame 2 queued
            rig.daemon.readback_override = {"SF": "9"}
            c.admin(Rig.NODE, 100, admin_pb2.AdminMessage(set_config=config_pb2.Config(lora=long_fast(tx_power=5))))
            await until(lambda: not rig.bridge.confirmed)
            rig.daemon.tx_hold.set()
            await until(lambda: "GET RADIO" in rig.daemon.lines[-1:])
            await asyncio.sleep(0.2)
            assert len(rig.daemon.frames) == 1
    run(go())


def test_a_clamped_power_is_pushed_again_on_reconnect_harmlessly(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c, _ = await rig.ready_client()
            c.w.close()
            await until(lambda: rig.bridge.session is None)
            c2 = await Client.connect(rig.port)
            lora = (await c2.config_dump())[2].config.lora
            assert lora.transparent_mode and lora.tx_power == 10   # meshtasticd's 0 differs: it pushes again
            got = await c2.push(Rig.NODE, long_fast())
            assert got.tx_power == 10 and rig.daemon.sets() == [LONG_FAST_SET, LONG_FAST_SET]
    run(go())


# -- frames --------------------------------------------------------------------

def test_a_frame_goes_out_and_its_result_comes_back(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c, _ = await rig.ready_client()
            p = encrypted(pid=0xABCD)
            c.send(packet=p)
            taken = (await c.recv_kind("queueStatus")).queueStatus
            assert (taken.res, taken.mesh_packet_id, taken.free) == (0, 0xABCD, node.QUEUE_MAX - 1)
            qs = (await c.recv_kind("queueStatus")).queueStatus
            assert (qs.res, qs.mesh_packet_id, qs.free) == (0, 0xABCD, node.QUEUE_MAX)
            assert rig.daemon.frames == [header.encode(p)]
    run(go())


async def statuses(c: Client, secs=0.3) -> list[tuple[int, int, int]]:
    """(id, res, free) of every QueueStatus the client gets within `secs`."""
    out = []
    loop = asyncio.get_running_loop()
    end = loop.time() + secs
    while (left := end - loop.time()) > 0:
        try:
            f = await asyncio.wait_for(c.recv(), left)
        except TimeoutError:
            break
        if f.WhichOneof("payload_variant") == "queueStatus":
            out.append((f.queueStatus.mesh_packet_id, f.queueStatus.res, f.queueStatus.free))
    return out


def test_each_taken_frame_reports_the_free_slots_down_to_0(tmp_path, caplog):
    caplog.set_level("INFO", logger="loraham_mt")

    async def go():
        async with Rig(tmp_path) as rig:
            c, _ = await rig.ready_client()
            rig.daemon.tx_hold = asyncio.Event()                  # no TX_RESULT yet: the queue fills
            for pid in range(1, node.QUEUE_MAX + 2):
                c.send(packet=encrypted(pid=pid))
            got = await statuses(c)
            assert got == [(1, 0, 3), (2, 0, 2), (3, 0, 1), (4, 0, 0), (5, node.ERRNO_UNKNOWN, 0)]
            rig.daemon.tx_hold.set()
            assert [s[0] for s in await statuses(c, 1.0)] == [1, 2, 3, 4]   # then one per TX_RESULT
    run(go())
    lines = [r.getMessage() for r in caplog.records]
    for pid, free in ((1, 3), (2, 2), (3, 1), (4, 0)):
        assert f"QueueStatus res=0 free={free}/4 id=0x{pid:08x}" in lines
    assert "frame 0x00000005 dropped: queue full or radio not ready" in lines


@pytest.mark.parametrize("case", ["no-sender", "too-large", "hop-bits", "not-confirmed", "not-transparent"])
def test_each_refused_frame_gets_exactly_one_queue_status(tmp_path, case):
    async def go():
        async with Rig(tmp_path) as rig:
            if case == "not-transparent":
                c = await Client.connect(rig.port)
                await c.config_dump()
                await c.recv_kind("queueStatus")
            else:
                c, _ = await rig.ready_client(**({"tx_power": 1} if case == "not-confirmed" else {}))
            p = {"no-sender": encrypted(pid=9, sender=0), "too-large": encrypted(pid=9, payload=b"x" * 240),
                 "hop-bits": encrypted(pid=9), "not-confirmed": encrypted(pid=9),
                 "not-transparent": encrypted(pid=9)}[case]
            if case == "hop-bits":
                p.hop_limit = 8                                       # over the header's 3 bits
            c.send(packet=p)
            got = [s for s in await statuses(c) if s[0] == 9]
            assert len(got) == 1 and got[0][1] != 0
            assert await nothing_sent(rig)
    run(go())


def test_every_queue_status_and_frame_is_logged_for_the_proof(tmp_path, caplog):
    caplog.set_level("INFO", logger="loraham_mt")

    async def go():
        async with Rig(tmp_path) as rig:
            c, _ = await rig.ready_client()
            c.send(packet=encrypted(pid=0xABCD, sender=0x11223344))
            await c.recv_kind("queueStatus")
            await c.recv_kind("queueStatus")
            rig.daemon.rx(header.encode(encrypted(pid=0x77, sender=0x55667788)), -9100, 1225)
            await c.recv_kind("packet")
    run(go())
    lines = [r.getMessage() for r in caplog.records]
    statuses = [line for line in lines if line.startswith("QueueStatus ")]
    assert "QueueStatus res=0 free=0/4 id=0x00000000" in statuses           # the dump's, gate shut
    assert "QueueStatus res=0 free=3/4 id=0x0000abcd" in statuses           # the frame taken
    assert "QueueStatus res=0 free=4/4 id=0x0000abcd" in statuses           # the frame's result
    assert "TX 0x0000abcd from 0x11223344 to 0xffffffff 29 B: TX_RESULT OK" in lines
    assert "RX 0x00000077 from 0x55667788 to 0xffffffff 29 B rssi -91.0 snr 12.25" in lines


def test_a_busy_channel_is_reported(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c, _ = await rig.ready_client()
            rig.daemon.tx_status = 2
            c.send(packet=encrypted())
            assert (await c.recv_kind("queueStatus")).queueStatus.res == 0       # taken
            assert (await c.recv_kind("queueStatus")).queueStatus.res == node.ERRNO_UNKNOWN
    run(go())


def test_no_frame_before_transparent_mode(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c = await Client.connect(rig.port)
            await c.config_dump()
            await c.recv_kind("queueStatus")
            c.send(packet=encrypted())
            assert (await c.recv_kind("queueStatus")).queueStatus.res == node.ERRNO_DISABLED
            assert await nothing_sent(rig)
    run(go())


def test_a_frame_the_node_rules_refuse_is_not_sent(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c, _ = await rig.ready_client()
            c.send(packet=encrypted(payload=b"x" * 240))
            assert (await c.recv_kind("queueStatus")).queueStatus.res == header.TOO_LARGE
            assert await nothing_sent(rig)
    run(go())


def test_a_decoded_packet_for_another_node_is_disabled(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c, _ = await rig.ready_client()
            c.send(packet=mesh_pb2.MeshPacket(to=0xFFFFFFFF, id=7, decoded=mesh_pb2.Data(payload=b"hi")))
            qs = (await c.recv_kind("queueStatus")).queueStatus
            assert (qs.res, qs.mesh_packet_id) == (node.ERRNO_DISABLED, 7)
            assert await nothing_sent(rig)
    run(go())


def test_received_frames_reach_the_client_with_rssi_and_snr(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c, _ = await rig.ready_client()
            rf = header.encode(encrypted(pid=99))
            rig.daemon.rx(rf[:4] + bytes(4) + rf[8:], -9000, 100)   # no sender: dropped
            rig.daemon.rx(rf, -9100, 1225)
            p = (await c.recv_kind("packet")).packet
            assert (p.id, p.rx_rssi, p.rx_snr) == (99, -91, pytest.approx(12.25))
    run(go())


def test_received_frames_wait_for_transparent_mode(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c = await Client.connect(rig.port)
            await c.config_dump()
            rig.daemon.rx(header.encode(encrypted(pid=1)), -9000, 100)
            await asyncio.sleep(0.2)
            await c.push(Rig.NODE, long_fast())
            rig.daemon.rx(header.encode(encrypted(pid=2)), -9000, 100)
            seen = []
            while 2 not in seen:
                f = await c.recv()
                if f.WhichOneof("payload_variant") == "packet" and not f.packet.decoded.request_id:
                    seen.append(f.packet.id)
            assert seen == [2]
    run(go())


# -- unplug and daemon loss -----------------------------------------------------

def test_the_link_closes_when_the_radio_is_not_ready(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c, _ = await rig.ready_client()
            rig.daemon.set_radio("UNPLUGGED")
            assert await link_closed(c)
            assert not rig.bridge.confirmed
            c2 = await Client.connect(rig.port)            # refused while not READY, newest wins or not
            assert await asyncio.wait_for(link_closed(c2), 3) and rig.bridge.session is None
    run(go())


def test_after_a_replug_the_config_is_set_and_read_back_again(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c, _ = await rig.ready_client()
            rig.daemon.set_radio("UNPLUGGED")
            await link_closed(c)
            rig.daemon.set_radio("READY")
            await until(lambda: rig.bridge.confirmed)
            assert rig.daemon.sets() == [LONG_FAST_SET, LONG_FAST_SET]
            c2 = await Client.connect(rig.port)
            await c2.config_dump()
            assert (await c2.recv_kind("queueStatus")).queueStatus.free == node.QUEUE_MAX
            c2.send(packet=encrypted())
            await asyncio.wait_for(rig.daemon.got_frame.wait(), 3)
    run(go())


def test_after_a_replug_with_a_differing_read_back_nothing_is_sent(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c, _ = await rig.ready_client()
            rig.daemon.set_radio("UNPLUGGED")
            await link_closed(c)
            rig.daemon.readback_override = {"FREQ": "869.4625"}
            rig.daemon.set_radio("READY")
            await until(lambda: len(rig.daemon.sets()) == 2)
            await asyncio.sleep(0.1)
            assert not rig.bridge.confirmed
            c2 = await Client.connect(rig.port)
            await c2.config_dump()
            assert (await c2.recv_kind("queueStatus")).queueStatus.free == 0
            c2.send(packet=encrypted())
            assert (await c2.recv_kind("queueStatus")).queueStatus.res == header.BAD_REQUEST
            assert await nothing_sent(rig)
    run(go())


def test_an_unplug_that_arrives_with_the_read_back_leaves_the_gate_shut(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c, _ = await rig.ready_client()
            rig.daemon.after_readback = ["RADIO=UNPLUGGED"]
            c.admin(Rig.NODE, 100, admin_pb2.AdminMessage(set_config=config_pb2.Config(lora=long_fast(tx_power=5))))
            assert await link_closed(c)
            await asyncio.sleep(0.2)
            assert not rig.bridge.confirmed and rig.bridge.daemon.radio == "UNPLUGGED"
    run(go())


def test_an_unplug_and_return_with_the_read_back_set_and_read_again_before_any_frame(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c, _ = await rig.ready_client()
            n = len(rig.daemon.sets())
            rig.daemon.after_readback = ["RADIO=UNPLUGGED", "RADIO=READY"]
            c.admin(Rig.NODE, 100, admin_pb2.AdminMessage(set_config=config_pb2.Config(lora=long_fast(tx_power=5))))
            c.send(packet=encrypted())
            await until(lambda: len(rig.daemon.sets()) - n == 2)   # the push, then the re-establish after READY
            await until(lambda: rig.bridge.confirmed)
            assert rig.daemon.frames == []               # the link closed on UNPLUGGED, the frame with it
    run(go())


def test_free_is_0_while_the_radio_is_not_ready_even_if_confirmed(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c, _ = await rig.ready_client()
            rig.bridge.daemon.radio = "FAILED"           # no broadcast: the link stays, the belt must hold
            assert rig.bridge.confirmed and rig.bridge.session.free() == 0
            c.send(packet=encrypted())
            assert (await c.recv_kind("queueStatus")).queueStatus.free == 0
            assert await nothing_sent(rig)
    run(go())


def test_a_queued_frame_is_not_sent_once_the_radio_is_not_ready(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c, _ = await rig.ready_client()
            rig.daemon.tx_hold = asyncio.Event()
            c.send(packet=encrypted(pid=1))
            c.send(packet=encrypted(pid=2))
            await asyncio.wait_for(rig.daemon.got_frame.wait(), 3)
            await until(lambda: rig.bridge.session.txq.qsize() == 1)
            rig.bridge.daemon.radio = "FAILED"           # no broadcast, still confirmed
            rig.daemon.tx_hold.set()
            await asyncio.sleep(0.3)
            assert len(rig.daemon.frames) == 1 and rig.bridge.confirmed
    run(go())


def test_a_radio_return_without_an_unplug_tells_the_client_the_free_slots_again(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c, _ = await rig.ready_client()
            rig.daemon.broadcast("RADIO=READY")                     # the gate shuts, the config is set again
            await until(lambda: len(rig.daemon.sets()) == 2)
            await until(lambda: rig.bridge.confirmed)
            assert await free_reported(c) == node.QUEUE_MAX
    run(go())


async def free_reported(c: Client, wait=1.0):
    """The free count of the next QueueStatus, or None when none comes."""
    try:
        return (await asyncio.wait_for(c.recv_kind("queueStatus"), wait)).queueStatus.free
    except TimeoutError:
        return None


def test_an_over_long_conf_line_ends_the_daemon_link_cleanly(tmp_path, caplog):
    errors = []

    async def go():
        asyncio.get_running_loop().set_exception_handler(lambda loop, ctx: errors.append(ctx))
        async with Rig(tmp_path) as rig:
            c, _ = await rig.ready_client()
            first = weakref.ref(rig.bridge.daemon)    # no strong ref: the old link can be collected
            rig.daemon.write_conf(b"x" * 70_000 + b"\n")               # over asyncio's 64 KiB line limit
            assert await link_closed(c)
            await until(lambda: rig.bridge.daemon is not None and rig.bridge.daemon is not first())  # reconnected
            gc.collect()                       # a reader task that died with an exception reports it now
            await asyncio.sleep(0.05)
    run(go())
    assert [e.get("message") for e in errors] == []
    assert any("CONF reader ended: ValueError" in r.getMessage() for r in caplog.records)


def test_a_lost_daemon_closes_the_link_and_a_new_one_is_set_again(tmp_path):
    async def go():
        async with Rig(tmp_path) as rig:
            c, _ = await rig.ready_client()
            await rig.daemon.stop()
            assert await link_closed(c)
            await until(lambda: rig.bridge.daemon is None)
            await rig.daemon.start()
            await until(lambda: rig.bridge.confirmed)
            assert rig.daemon.sets() == [LONG_FAST_SET, LONG_FAST_SET]
    run(go())


def test_a_new_client_replaces_the_previous_one(tmp_path, monkeypatch):
    """The newest client wins, as the device's API server does: with an older link still open, the new one
    gets through."""
    monkeypatch.setattr(node, "CLOSE_WAIT_S", 10)          # served at once: the old link is closed, not waited out
    async def go():
        async with Rig(tmp_path) as rig:
            first, _ = await rig.ready_client()      # held open by its client
            c2, got = await asyncio.wait_for(rig.ready_client(), 3)   # the old link was closed, not waited out
            assert got.transparent_mode and await asyncio.wait_for(link_closed(first), 3)   # the first gets EOF
            rig.daemon.rx(header.encode(encrypted(pid=0x99, sender=0x55667788)), -9000, 500)
            assert (await c2.recv_kind("packet")).packet.id == 0x99
    run(go())


def test_a_stale_previous_link_neither_blocks_the_new_client_nor_takes_it_along_when_it_ends(tmp_path, monkeypatch):
    """An older link nobody reads: its close need not finish in time. The new client
    is served within the bounded wait, and the old link's late end leaves the new session in place."""
    monkeypatch.setattr(node, "CLOSE_WAIT_S", 0.3)
    async def go():
        async with Rig(tmp_path) as rig:
            first, _ = await rig.ready_client()           # never read again
            stale = rig.bridge.session
            end_it, stale.close = stale.close, lambda: None  # its close does not finish
            c2, got = await asyncio.wait_for(rig.ready_client(), 3)
            assert got.transparent_mode and rig.bridge.session is not stale
            end_it()                                         # the old link ends, after the new one was served
            await asyncio.wait_for(stale.ended.wait(), 3)
            assert await asyncio.wait_for(link_closed(first), 3)
            rig.daemon.rx(header.encode(encrypted(pid=0x9A, sender=0x55667788)), -9000, 500)
            assert (await asyncio.wait_for(c2.recv_kind("packet"), 3)).packet.id == 0x9A
    run(go())


async def packet_or_end(c: Client, secs=1.0):
    """The id of the first packet the client gets, "end" on EOF, or "open" when nothing comes."""
    try:
        while True:
            f = await asyncio.wait_for(c.recv(), secs)
            if f.HasField("packet"):
                return f.packet.id
    except EOFError:
        return "end"
    except TimeoutError:
        return "open"


def test_two_clients_during_the_wait_for_a_stale_link_leave_one_session_the_newest(tmp_path, monkeypatch):
    monkeypatch.setattr(node, "CLOSE_WAIT_S", 0.3)
    async def go():
        async with Rig(tmp_path) as rig:
            _held, _ = await rig.ready_client()             # held open: a dropped client would close its link
            rig.bridge.session.close = lambda: None          # stale: its close does not finish
            b = await Client.connect(rig.port)
            c = await Client.connect(rig.port)              # both connect while the bridge waits for the stale one
            await asyncio.sleep(0.8)
            rig.daemon.rx(header.encode(encrypted(pid=0x9B, sender=0x55667788)), -9000, 500)
            assert [await packet_or_end(b), await packet_or_end(c)] == ["end", 0x9B]
    run(go())


class _Transport:
    """A client transport with a set amount of unsent data; after abort() it drops writes, as asyncio's does."""

    def __init__(self, unsent):
        self.unsent, self.aborts = unsent, 0

    def get_write_buffer_size(self):
        return self.unsent

    def abort(self):
        self.aborts += 1
        self.unsent = -1          # closing: nothing is buffered any more

    def write(self, data):
        if self.unsent >= 0:
            self.unsent += len(data)


def test_a_client_that_does_not_read_is_aborted():
    """Each send was buffered without a bound: a client that asks for the config again and again and never reads
    grew the bridge's memory. Past SEND_BUFFER_MAX the link is aborted (close() would wait to flush first)."""
    msg = {"queueStatus": mesh_pb2.QueueStatus(free=1)}
    size = len(frame(mesh_pb2.FromRadio(id=1, **msg).SerializeToString()))
    transport = _Transport((1 << 20) - size)              # the first send lands exactly at the 1 MiB bound
    writer = type("W", (), {"transport": transport, "write": staticmethod(transport.write),
                            "close": staticmethod(lambda: None)})()     # close() flushes first: no EOF, no end
    link = node.Session(None, None, writer)
    link._send(**msg)
    assert (transport.aborts, transport.unsent) == (0, 1 << 20), "exactly 1 MiB unsent keeps the link"
    link._send(**msg)
    assert transport.aborts == 1, "the send over 1 MiB cuts the link"
    link._send(**msg)
    assert (transport.aborts, transport.unsent) == (1, -1), "a send after the abort buffers nothing"


def test_a_client_that_asks_but_never_reads_loses_its_link(tmp_path, monkeypatch):
    """The same through a real socket: config requests in a loop, nothing read; the bridge ends that link."""
    monkeypatch.setattr(node, "SEND_BUFFER_MAX", 4096, raising=False)
    async def go():
        async with Rig(tmp_path) as rig:
            # small kernel buffers on both ends, so the bridge's own buffer fills after a few dumps
            rig.server.sockets[0].setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
            sock = socket.socket()
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
            sock.setblocking(False)                         # a bounded connect: a blocking one would stall the loop
            await asyncio.wait_for(asyncio.get_running_loop().sock_connect(sock, ("127.0.0.1", rig.port)), WAIT_S)
            c = Client(*await asyncio.open_connection(sock=sock))
            await until(lambda: rig.bridge.session)
            link = rig.bridge.session
            with contextlib.suppress(ConnectionError):      # the cut link may reset the client's writes
                async with asyncio.timeout(WAIT_S):
                    while not link.ended.is_set():
                        c.send(want_config_id=1)
                        await c.w.drain()
                        await asyncio.sleep(0)               # let the bridge answer each request
            await until(link.ended.is_set)
    run(go())


def test_a_replaced_link_stops_handling_its_leftover_messages():
    """A replaced link was closed, but went on handling the messages left in its last read, so a stale link
    could still push an admin config after the new one took over."""
    two = b"".join(frame(mesh_pb2.ToRadio(heartbeat=mesh_pb2.Heartbeat()).SerializeToString()) for _ in range(2))
    reads = [two, b""]
    reader = type("R", (), {"read": staticmethod(lambda n: asyncio.sleep(0, reads.pop(0)))})()
    writer = type("W", (), {"close": staticmethod(lambda: None)})()
    bridge = type("B", (), {})()
    link = node.Session(bridge, reader, writer)
    bridge.session = link
    handled = []

    async def handle(msg):
        handled.append(msg)
        bridge.session = object()                      # the newer link takes over after the first message

    link._handle = handle
    run(link.run())
    assert len(handled) == 1 and link.ended.is_set()


class SlowDaemon:
    """Each apply() waits until the test answers it (reply, read-back)."""
    radio, chip_family = "READY", "SX1262"

    def __init__(self):
        self.calls: list[tuple[str, asyncio.Future]] = []

    async def apply(self, line: str):
        fut = asyncio.get_running_loop().create_future()
        self.calls.append((line, fut))
        return await fut


def readback_of(set_line: str, **differ) -> str:
    fields = dict(t.split("=", 1) for t in set_line.split()[1:])
    return "RADIO RADIO=READY " + " ".join(f"{k}={v}" for k, v in {**fields, **differ}.items())


async def settle(n=10):
    for _ in range(n):
        await asyncio.sleep(0)


def test_a_push_during_a_recovery_waits_and_its_failed_read_back_leaves_the_gate_shut(tmp_path):
    """A recovery's apply and a push overlap: the push's read-back differs, so the gate must stay shut even though
    the recovery's own apply was confirmed (free 0, no TX_PACKET: both go through tx_open)."""
    async def go():
        b = node.Bridge(str(tmp_path / "conf"), str(tmp_path / "data"), 10, 0x4C484D54)
        d = b.daemon = SlowDaemon()
        want = node.initial_lora(10)
        recovery = asyncio.create_task(b.apply(want))
        push = asyncio.create_task(b.apply(want))
        await settle()
        line, answer = d.calls[0]
        answer.set_result(("OK", readback_of(line)))
        assert await recovery
        await settle()
        assert len(d.calls) == 2
        line, answer = d.calls[1]
        answer.set_result(("OK", readback_of(line, SF="12")))
        assert not await push
        assert not b.confirmed and not b.tx_open()
    run(go())


def test_one_apply_at_a_time(tmp_path):
    async def go():
        b = node.Bridge(str(tmp_path / "conf"), str(tmp_path / "data"), 10, 0x4C484D54)
        d = b.daemon = SlowDaemon()
        first = asyncio.create_task(b.apply(node.initial_lora(10)))
        second = asyncio.create_task(b.apply(node.initial_lora(10)))
        await settle()
        assert len(d.calls) == 1          # the second SET waits for the first read-back
        d.calls[0][1].set_result(("OK", readback_of(d.calls[0][0])))
        await first
        await settle()
        assert len(d.calls) == 2
        d.calls[1][1].set_result(("OK", readback_of(d.calls[1][0])))
        assert await second and b.confirmed
    run(go())
