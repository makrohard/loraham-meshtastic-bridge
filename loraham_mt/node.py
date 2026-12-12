# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
"""The transparent-mode node that meshtasticd's `Lora: Module: transparent` connects to.

It answers the client API the way a transparent-mode device does (firmware #12283) and puts the
frames on the LoRaHAM daemon's radio. The client side it answers is meshtasticd's
src/platform/portduino/TransparentRadio.cpp (meshtastic/firmware PR #12299 head 84ba952a):
- want_config (:213-233): my_info, metadata, the LoRa config, config_complete_id (:287-312). The
  metadata carries this bridge's own version; the %u.%u.%u gate (:23-35) lets an unparseable one
  through to the read-back;
- admin set_config(lora) + get_config_request (:380-431): applied to the daemon through the fixed
  table, or refused whole; the reply is the config in effect, compared without tx_power (:447,
  :37-55), so a clamped power is accepted; transparent_mode false after agreeing RF settings reads
  as an old device (:455-460);
- QueueStatus (:313-318): meshtasticd holds its frames while the last `free` it heard is 0
  (:573-576), so `free` is the TX gate as meshtasticd sees it;
- an encrypted packet (:509-529): one TX_PACKET; a QueueStatus when it is taken (the free slots
  after it, as the device sends one per frame, src/mesh/MeshService.cpp:365-383) and one with its
  TX_RESULT; free is an absolute value at meshtasticd (:313-314), so two never count twice;
- a received frame: an encrypted packet with the daemon's RSSI/SNR, once transparent mode is on
  (taken only while Ready, :323-327).
A transparent-mode device answers a decoded packet not addressed to itself with ERRNO_DISABLED
(src/mesh/MeshService.cpp:296-305); the error numbers are src/mesh/MeshTypes.h:15-19. Nothing of the
node's own ever goes on air. One client at a time, the newest wins (as the device's API server), on
loopback only.
"""

import asyncio
import contextlib
import logging

from . import __version__, header, radio
from .daemon import Daemon, DaemonError
from .pb import admin_pb2, config_pb2, mesh_pb2, portnums_pb2
from .stream import Deframer, frame

log = logging.getLogger(__name__)

# meshtasticd's %u.%u.%u gate does not parse it; at most 17 bytes, or meshtasticd's nanopb drops the whole metadata
# frame as undecodable (DeviceMetadata.firmware_version max_size:18 with its NUL, protobufs mesh.options:98)
VERSION = f"loraham-mt {__version__}"
QUEUE_MAX = 4
SEND_BUFFER_MAX = 1 << 20  # unsent bytes to a client; past it the client does not read and its link is cut
ERRNO_OK, ERRNO_UNKNOWN, ERRNO_DISABLED = 0, 32, 34   # firmware src/mesh/MeshTypes.h
TX_RESULT_CODE = {"OK": ERRNO_OK, "RADIO_NOT_READY": ERRNO_DISABLED}  # everything else: ERRNO_UNKNOWN
RECONNECT_S = 5.0
CLOSE_WAIT_S = 2.0  # the previous client link winds down within this


def initial_lora(max_power: int) -> radio.LoRa:
    # only reported in the config dump, never applied (transparent_mode false): meshtasticd then always pushes its
    # own config, region included (firmware TransparentRadio.cpp:473-478), so a 433 radio needs no option here
    return radio.LoRa(region=radio.Region.EU_868, use_preset=True, modem_preset=radio.Preset.LONG_FAST,
                      channel_num=1, tx_enabled=True, tx_power=max_power, transparent_mode=False)


class Bridge:
    """The node's state across client connections, and its one link to the daemon.

    The TX gate (`tx_open`): a positive QueueStatus.free and any TX_PACKET need `confirmed` and
    RADIO=READY. Only a SET the daemon answered OK and read back equal (GET RADIO, every key of the
    SET) with RADIO=READY sets `confirmed`, and only when no RADIO change and no daemon reconnect came
    while the SET and its read-back were on their way (`_generation`). Any RADIO change, a daemon
    reconnect or a refused push clears it. A radio that is not READY closes the client link (the one
    unplug policy); on READY the config is set and read back again before the gate opens.
    meshtasticd's push is translated through the fixed table, never passed on; that the bridge is the
    radio's only config writer is an operating rule (README).
    """

    def __init__(self, conf_path: str, data_path: str, max_power: int, node_num: int):
        self.conf_path, self.data_path = conf_path, data_path
        self.max_power = radio.check_max_power(max_power)
        self.node_num = node_num
        self.lora = initial_lora(self.max_power)  # the node's config; survives client reconnects
        self.confirmed = False
        self.daemon: Daemon | None = None
        self.session: Session | None = None
        self._tasks: set[asyncio.Task] = set()
        self._generation = 0  # bumped by every RADIO change and daemon (re)connect
        self._apply_lock = asyncio.Lock()  # one SET and its read-back at a time

    async def keep_daemon(self):
        while True:
            d = Daemon(self.conf_path, self.data_path, self._on_rx, self._on_radio)
            try:
                await d.open()
            except (OSError, DaemonError) as exc:
                log.warning("daemon not reachable (%s); retrying in %.0f s", exc, RECONNECT_S)
                d.close()
                await asyncio.sleep(RECONNECT_S)
                continue
            self.daemon, self.confirmed = d, False
            self._generation += 1
            await self._reestablish()  # the daemon may have restarted with its boot values
            await d.closed.wait()
            self.daemon, self.confirmed = None, False
            self._generation += 1
            if self.session:
                self.session.close()
            await asyncio.sleep(RECONNECT_S)

    def tx_open(self) -> bool:
        return self.confirmed and self.daemon is not None and self.daemon.radio == "READY"

    async def serve_client(self, reader, writer):
        if not self.daemon or self.daemon.radio != "READY":
            log.warning("client refused: %s", "no daemon" if not self.daemon else "radio not ready")
            writer.close()
            return
        if old := self.session:
            # a new client connection replaces an older one (newest wins), as the device's API server does
            # (src/mesh/api/ServerAPI.cpp:126-140)
            log.warning("a new client: closing the previous link")
            old.close()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(old.ended.wait(), CLOSE_WAIT_S)
        if self.session:  # still the stale one, or a client that took the slot during the wait: the last one wins
            self.session.close()
        session = self.session = Session(self, reader, writer)
        try:
            await session.run()
        finally:
            if self.session is session:
                self.session = None

    async def apply(self, want: radio.LoRa) -> bool:
        """True when applied and confirmed; a refusal (logged with its reason) keeps the previous config whole.
        One apply at a time (a recovery and a push may overlap): each starts with the gate shut, and only its own
        confirmed read-back opens it, so a later failed apply never leaves an earlier one's gate open."""
        async with self._apply_lock:
            return await self._apply(want)

    async def _apply(self, want: radio.LoRa) -> bool:
        self.confirmed = False
        try:
            p = radio.plan(want, self.max_power, self.daemon.chip_family if self.daemon else None)
        except radio.Refused as why:
            log.warning("LoRa config refused: %s is outside the supported table", why)
            return False
        if not self.daemon:
            return False
        generation = self._generation
        try:
            reply, readback = await self.daemon.apply(p.set_line)
        except DaemonError as exc:
            reply, readback = str(exc), ""
        if reply != "OK":
            log.warning("daemon refused %r: %s", p.set_line, reply)
            return False
        if differs := radio.readback_difference(p, readback):
            log.error("daemon read-back %r differs in %s from %r: nothing is sent", readback, differs, p.set_line)
            return False
        if self._generation != generation:  # the radio changed under the SET: its re-establish follows
            log.warning("radio changed while %r was read back: not confirmed", p.set_line)
            return False
        if p.note:
            (log.info if p.tx_allowed else log.error)(p.note)
        self.lora, self.confirmed = p.applied, p.tx_allowed
        log.info("applied and read back: %s", p.set_line)
        return self.confirmed

    async def _reestablish(self):
        if not (self.lora.transparent_mode and self.daemon and self.daemon.radio == "READY"):
            return
        if await self.apply(self.lora) and self.session:
            self.session.queue_status()  # its last QueueStatus may have said free 0; meshtasticd only learns from us

    def _on_rx(self, rf: bytes, rssi: float | None, snr: float | None):
        if self.session and self.lora.transparent_mode:
            self.session.received(rf, rssi, snr)

    def _on_radio(self, state: str):
        log.info("daemon radio %s", state)
        self.confirmed = False
        self._generation += 1
        if state != "READY":
            if self.session:
                log.warning("radio %s: closing the client link", state)
                self.session.close()
        else:
            t = asyncio.get_running_loop().create_task(self._reestablish())
            self._tasks.add(t)
            t.add_done_callback(self._tasks.discard)


class Session:
    def __init__(self, bridge: Bridge, reader, writer):
        self.bridge, self.reader, self.writer = bridge, reader, writer
        self.txq: asyncio.Queue = asyncio.Queue()
        self.in_flight = 0  # the frame the worker has at the daemon: 0 or 1
        self.ended = asyncio.Event()
        self._from_id = 0
        self._packet_id = 0

    def close(self):
        self.writer.close()

    async def run(self):
        worker = asyncio.create_task(self._tx_worker())
        deframer = Deframer()
        try:
            while data := await self.reader.read(1024):
                for payload in deframer.feed(data):
                    msg = mesh_pb2.ToRadio()
                    try:
                        msg.ParseFromString(payload)
                    except Exception:  # a bad frame is skipped, as the device does
                        log.warning("undecodable ToRadio (%d bytes)", len(payload))
                        continue
                    if self.bridge.session is not self:  # a newer link took over: the rest of this chunk is stale
                        return
                    await self._handle(msg)
        except ConnectionError:
            pass
        finally:
            worker.cancel()
            self.writer.close()
            self.ended.set()

    # -- to the client -----------------------------------------------------

    def _send(self, **variant):
        self._from_id += 1
        self.writer.write(frame(mesh_pb2.FromRadio(id=self._from_id, **variant).SerializeToString()))
        if self.writer.transport.get_write_buffer_size() > SEND_BUFFER_MAX:
            # abort, not close: close() waits to flush first, so a client that does not read would never get EOF
            log.warning("the client reads nothing (over %d bytes unsent): cutting its link", SEND_BUFFER_MAX)
            self.writer.transport.abort()

    def _next_packet_id(self) -> int:
        self._packet_id = (self._packet_id + 1) & 0xFFFFFFFF or 1
        return self._packet_id

    def free(self) -> int:
        if not self.bridge.tx_open():
            return 0
        return max(0, QUEUE_MAX - self.txq.qsize() - self.in_flight)

    def queue_status(self, res: int = ERRNO_OK, packet_id: int = 0):
        free = self.free()
        log.info("QueueStatus res=%d free=%d/%d id=0x%08x", res, free, QUEUE_MAX, packet_id)  # the proof's free==0 oracle
        self._send(queueStatus=mesh_pb2.QueueStatus(res=res, free=free, maxlen=QUEUE_MAX, mesh_packet_id=packet_id))

    def received(self, rf: bytes, rssi: float | None, snr: float | None):
        p = header.decode(rf)
        if p is None:
            log.info("RX %d B dropped: no sender or shorter than the header", len(rf))
            return
        log.info("RX 0x%08x from 0x%08x to 0x%08x %d B rssi %s snr %s", p.id, getattr(p, "from"), p.to, len(rf), rssi, snr)
        if rssi is not None:
            p.rx_rssi = round(rssi)
        if snr is not None:
            p.rx_snr = snr
        self._send(packet=p)

    # -- from the client ---------------------------------------------------

    async def _handle(self, msg: mesh_pb2.ToRadio):
        kind = msg.WhichOneof("payload_variant")
        if kind == "want_config_id":
            self._config_dump(msg.want_config_id)
        elif kind == "packet":
            p = msg.packet
            if p.WhichOneof("payload_variant") == "encrypted":
                self._enqueue(p)
            elif p.to in (0, self.bridge.node_num) and p.decoded.portnum == portnums_pb2.ADMIN_APP:
                await self._admin(p)
            else:  # a transparent node only takes decoded packets addressed to itself
                self.queue_status(ERRNO_DISABLED, p.id)
        elif kind == "disconnect":
            self.writer.close()
        # heartbeat (TransparentRadio.cpp:483-488, a keepalive) and the rest need no answer

    def _config_dump(self, nonce: int):
        b = self.bridge
        self._send(my_info=mesh_pb2.MyNodeInfo(my_node_num=b.node_num))
        self._send(metadata=mesh_pb2.DeviceMetadata(firmware_version=VERSION, hw_model=mesh_pb2.PRIVATE_HW))
        self._send(config=config_pb2.Config(lora=b.lora))
        self._send(config_complete_id=nonce)
        self.queue_status()  # free is 0 until the settings are confirmed, so meshtasticd holds its frames

    async def _admin(self, p: mesh_pb2.MeshPacket):
        a = admin_pb2.AdminMessage()
        try:
            a.ParseFromString(p.decoded.payload)
        except Exception:
            log.warning("undecodable admin message")
            return
        kind = a.WhichOneof("payload_variant")
        if kind == "set_config" and a.set_config.WhichOneof("payload_variant") == "lora":
            await self.bridge.apply(a.set_config.lora)
        elif kind == "get_config_request" and a.get_config_request == admin_pb2.AdminMessage.ConfigType.LORA_CONFIG:
            reply = admin_pb2.AdminMessage(get_config_response=config_pb2.Config(lora=self.bridge.lora))
            out = mesh_pb2.MeshPacket(to=getattr(p, "from"), id=self._next_packet_id(),
                                      decoded=mesh_pb2.Data(portnum=portnums_pb2.ADMIN_APP, request_id=p.id,
                                                     payload=reply.SerializeToString()))
            setattr(out, "from", self.bridge.node_num)
            self._send(packet=out)
            self.queue_status()  # meshtasticd learns the free slots before its first frame
        else:
            log.info("admin %s not handled", kind)

    def _enqueue(self, p: mesh_pb2.MeshPacket):
        b = self.bridge
        if not b.lora.transparent_mode:
            self.queue_status(ERRNO_DISABLED, p.id)
            return
        if not b.confirmed:
            log.error("frame 0x%08x not sent: the radio settings are not confirmed", p.id)
            self.queue_status(header.BAD_REQUEST, p.id)
            return
        try:
            rf = header.encode(p)
        except header.FrameRefused as why:
            log.warning("frame 0x%08x refused: %s", p.id, why)
            self.queue_status(why.code, p.id)
            return
        if self.free() == 0:
            log.warning("frame 0x%08x dropped: queue full or radio not ready", p.id)
            self.queue_status(ERRNO_UNKNOWN, p.id)
            return
        self.txq.put_nowait((p.id, rf))
        self.queue_status(ERRNO_OK, p.id)  # one per accepted frame, as the device (MeshService.cpp:365-383)

    async def _tx_worker(self):
        while True:
            pid, rf = await self.txq.get()
            self.in_flight = 1
            if self.bridge.tx_open():
                status = await self.bridge.daemon.send(rf)
            else:  # the gate closed while the frame waited
                status = "RADIO_NOT_READY"
            self.in_flight = 0
            to, sender = header.HEADER.unpack_from(rf)[:2]
            (log.info if status == "OK" else log.warning)("TX 0x%08x from 0x%08x to 0x%08x %d B: TX_RESULT %s",
                                                          pid, sender, to, len(rf), status)
            self.queue_status(TX_RESULT_CODE.get(status, ERRNO_UNKNOWN), pid)
