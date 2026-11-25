# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
"""A fake LoRaHAM daemon (CONF + framed DATA unix sockets) and a client that speaks like meshtasticd's
transparent radio (PR #12299 TransparentRadio.cpp: wake run, want_config 69420, set_config + get_config)."""

import asyncio
import contextlib
import struct

from loraham_mt.node import Bridge
from loraham_mt.pb import admin_pb2, config_pb2, mesh_pb2, portnums_pb2
from loraham_mt.stream import START2, Deframer, frame

ONLY_CONFIG = 69420
WAIT_S = 3.0


class FakeDaemon:
    def __init__(self, tmp_path, chip="SX127x"):
        self.conf_path, self.data_path = str(tmp_path / "c"), str(tmp_path / "d")
        self.chip = chip
        self.lines: list[str] = []        # every command line received
        self.frames: list[bytes] = []     # every TX_PACKET payload
        self.set_reply = "OK"
        self.tx_status = 0
        self.tx_status_for = None  # callable(frame) -> status, else tx_status for every frame
        self.radio = "READY"
        self.state = {"MODE": "LORA", "LDRO": "AUTO", "FREQ": "869.525", "SF": "11", "BW": "250.0", "CR": "5", "PREAMBLE": "16", "SYNC": "0x2B",
                      "POWER": "10"}
        self.readback_override: dict = {}  # a GET RADIO value that differs from what was SET
        self.tx_hold: asyncio.Event | None = None  # set: TX_RESULTs wait for it
        self.after_readback: list[str] = []        # RADIO= lines written together with the next GET RADIO reply
        self._conf_w: list = []
        self._data_w: list = []
        self._servers: list = []
        self.got_frame = asyncio.Event()

    async def start(self):
        self._servers = [await asyncio.start_unix_server(self._conf, self.conf_path),
                         await asyncio.start_unix_server(self._data, self.data_path)]

    async def stop(self):
        for s in self._servers:
            s.close()
        for w in self._conf_w + self._data_w:
            w.close()
        self._conf_w, self._data_w = [], []

    def sets(self):
        return [line for line in self.lines if line.startswith("SET ") and not line.startswith("SET TXRESULT")]

    async def _conf(self, r, w):
        self._conf_w.append(w)
        with contextlib.suppress(ConnectionError):
            while line := await r.readline():
                text = line.decode().strip()
                self.lines.append(text)
                if text == "SET TXRESULT=1":
                    reply = "OK"
                elif text == "GET STATUS":
                    reply = f"STATUS RADIO={self.radio} TX=0 TXRESULT=1 CHIPFAMILY={self.chip} POWER=-"
                elif text == "GET RADIO":
                    v = {**self.state, **self.readback_override}
                    reply = (f"RADIO RADIO={self.radio} MODE={v['MODE']} FREQ={v['FREQ']} SF={v['SF']} BW={v['BW']} "
                             f"CR={v['CR']} PREAMBLE={v['PREAMBLE']} SYNC={v['SYNC']} CRC=1 LDRO={v['LDRO']} "
                             f"POWER={v['POWER']}")
                    if self.after_readback:  # lines the daemon sends in the same write as the reply
                        reply += "\n" + "\n".join(self.after_readback)
                        for line in self.after_readback:
                            self.radio = line.removeprefix("RADIO=")
                        self.after_readback = []
                else:
                    reply = self.set_reply
                    if reply == "OK":
                        for key, value in (t.split("=", 1) for t in text.split()[1:]):
                            self.state[key] = f"{float(value):.1f}" if key == "BW" else value
                w.write(reply.encode() + b"\n")

    async def _data(self, r, w):
        self._data_w.append(w)
        with contextlib.suppress(asyncio.IncompleteReadError, ConnectionError):
            while True:
                kind, length = struct.unpack("<BH", await r.readexactly(3))
                payload = await r.readexactly(length)
                if kind == 2:
                    self.frames.append(payload)
                    self.got_frame.set()
                    if self.tx_hold:
                        await self.tx_hold.wait()
                    status = self.tx_status_for(payload) if self.tx_status_for else self.tx_status
                    w.write(struct.pack("<BHBBH", 4, 4, status, 0, len(self.frames)))

    def set_radio(self, state: str):
        self.radio = state
        self.broadcast(f"RADIO={state}")

    def write_conf(self, data: bytes):
        for w in self._conf_w:
            w.write(data)

    def broadcast(self, line: str):
        for w in self._conf_w:
            w.write(line.encode() + b"\n")

    def rx(self, rf: bytes, rssi_cdbm: int, snr_cdb: int):
        payload = struct.pack("<hh", rssi_cdbm, snr_cdb) + rf
        for w in self._data_w:
            w.write(struct.pack("<BH", 1, len(payload)) + payload)


class Client:
    def __init__(self, reader, writer):
        self.r, self.w = reader, writer
        self.deframer = Deframer()
        self.pending: list[mesh_pb2.FromRadio] = []

    @classmethod
    async def connect(cls, port: int):
        return cls(*await asyncio.open_connection("127.0.0.1", port))

    def send(self, **variant):
        self.w.write(frame(mesh_pb2.ToRadio(**variant).SerializeToString()))

    async def recv(self) -> mesh_pb2.FromRadio:
        while not self.pending:
            data = await asyncio.wait_for(self.r.read(1024), WAIT_S)
            if not data:
                raise EOFError("bridge closed the link")
            for payload in self.deframer.feed(data):
                f = mesh_pb2.FromRadio()
                f.ParseFromString(payload)
                self.pending.append(f)
        return self.pending.pop(0)

    async def recv_kind(self, kind: str) -> mesh_pb2.FromRadio:
        while True:
            f = await self.recv()
            if f.WhichOneof("payload_variant") == kind:
                return f

    async def config_dump(self) -> list[mesh_pb2.FromRadio]:
        self.w.write(bytes([START2]) * 32)
        self.send(want_config_id=ONLY_CONFIG)
        out = []
        while True:
            f = await self.recv()
            out.append(f)
            if f.WhichOneof("payload_variant") == "config_complete_id":
                return out

    def admin(self, to: int, pid: int, msg: admin_pb2.AdminMessage, want_response=False):
        p = mesh_pb2.MeshPacket(to=to, id=pid, decoded=mesh_pb2.Data(
            portnum=portnums_pb2.ADMIN_APP, want_response=want_response, payload=msg.SerializeToString()))
        self.send(packet=p)

    async def push(self, node: int, lora: config_pb2.Config.LoRaConfig) -> config_pb2.Config.LoRaConfig:
        """set_config then the read-back, as meshtasticd's pushConfig(); returns the device's answer."""
        self.admin(node, 100, admin_pb2.AdminMessage(set_config=config_pb2.Config(lora=lora)))
        self.admin(node, 101, admin_pb2.AdminMessage(
            get_config_request=admin_pb2.AdminMessage.ConfigType.LORA_CONFIG), want_response=True)
        skipped = []  # everything else stays for the test, in order
        while True:
            f = await self.recv()
            if f.WhichOneof("payload_variant") == "packet" and f.packet.decoded.request_id == 101:
                self.pending[:0] = skipped
                a = admin_pb2.AdminMessage()
                a.ParseFromString(f.packet.decoded.payload)
                return a.get_config_response.lora
            skipped.append(f)


def long_fast(**kw) -> config_pb2.Config.LoRaConfig:
    LoRa = config_pb2.Config.LoRaConfig
    fields = {"region": LoRa.RegionCode.EU_868, "use_preset": True, "modem_preset": LoRa.ModemPreset.LONG_FAST,
              "channel_num": 1, "tx_enabled": True, "tx_power": 0, "transparent_mode": True, "coding_rate": 5}
    fields.update(kw)
    return LoRa(**fields)


def encrypted(pid=0x1234, sender=0xC0DE0001, payload=b"\x01" * 13, **kw) -> mesh_pb2.MeshPacket:
    p = mesh_pb2.MeshPacket(to=0xFFFFFFFF, id=pid, channel=8, hop_limit=0, hop_start=0, encrypted=payload, **kw)
    setattr(p, "from", sender)
    return p


class Rig:
    """A bridge on an ephemeral loopback port in front of a fake daemon."""

    NODE = 0x4C484D54

    def __init__(self, tmp_path, max_power=10, chip="SX127x"):
        self.daemon = FakeDaemon(tmp_path, chip)
        self.bridge = Bridge(self.daemon.conf_path, self.daemon.data_path, max_power, self.NODE)
        self.tasks: list = []

    async def __aenter__(self):
        await self.daemon.start()
        self.server = await asyncio.start_server(self.bridge.serve_client, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]
        self.tasks.append(asyncio.create_task(self.bridge.keep_daemon()))
        await until(lambda: self.bridge.daemon is not None)
        return self

    async def __aexit__(self, *exc):
        for t in self.tasks:
            t.cancel()
        self.server.close()
        if self.bridge.daemon:
            self.bridge.daemon.close()
        await self.daemon.stop()

    async def ready_client(self, **lora) -> tuple[Client, config_pb2.Config.LoRaConfig]:
        c = await Client.connect(self.port)
        await c.config_dump()
        await c.recv_kind("queueStatus")  # the dump's, free 0
        got = await c.push(self.NODE, long_fast(**lora))
        await c.recv_kind("queueStatus")
        return c, got


async def until(cond, timeout=WAIT_S):
    async with asyncio.timeout(timeout):
        while not cond():
            await asyncio.sleep(0.01)
