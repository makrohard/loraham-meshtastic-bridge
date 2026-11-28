# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
"""The LoRaHAM daemon's CONF socket (text commands) and framed DATA socket (one RF packet per frame).

One packet is on its way at a time: the frame goes out, then its TX_RESULT is awaited (the bridge
turns on SET TXRESULT=1). A SET waits for that too, so it never meets a busy TX queue of its own.
Contracts (LoRaHAM daemon 1.6.0 d982a41): frames docs/data-protocol.md:48-107 (layout, RX_PACKET
metadata, TX_RESULT status), deferred TX_RESULT per client slot :125-131; CONF replies and ERR BUSY
docs/conf-protocol.md:363-389, TXRESULT :174, GET STATUS CHIPFAMILY :204-237, GET RADIO :283-303,
the RADIO=<state> broadcast :427-459.
"""

import asyncio
import logging
import struct

log = logging.getLogger(__name__)

RX_PACKET, TX_PACKET, ERROR, TX_RESULT = 1, 2, 3, 4
TX_STATUS = {0: "OK", 1: "BUSY", 2: "CHANNEL_BUSY", 3: "RADIO_NOT_READY", 4: "RADIO_ERROR",
             5: "INVALID_PACKET", 6: "INVALID_BAND"}
NO_SIGNAL = -32768
BROADCASTS = ("TX=", "CAD=", "RSSI=", "RADIO=")
REPLY_TIMEOUT_S = 5.0
RESULT_TIMEOUT_S = 30.0  # CAD wait + the longest frame (LONG_SLOW, the slowest preset of both regions), with room
BUSY_RETRIES, BUSY_PAUSE_S = 3, 0.5


class DaemonError(Exception):
    pass


def _orphan_ended(t: asyncio.Task):
    if not t.cancelled() and (exc := t.exception()) is not None:
        log.warning("the TX of a cancelled sender ended with %s: %s", type(exc).__name__, exc)


class Daemon:
    """`on_rx(rf, rssi_dbm, snr_db)` gets every received frame; `on_radio(state)` every RADIO= change."""

    def __init__(self, conf_path: str, data_path: str, on_rx, on_radio):
        self.conf_path, self.data_path = conf_path, data_path
        self.on_rx, self.on_radio = on_rx, on_radio
        self.radio = "UNINITIALIZED"
        self.chip_family: str | None = None
        self.closed = asyncio.Event()
        self._lock = asyncio.Lock()          # one TX or SET at a time
        self._replies: asyncio.Queue = asyncio.Queue()
        self._results: asyncio.Queue = asyncio.Queue()
        self._tasks: list[asyncio.Task] = []
        self._sends: set[asyncio.Task] = set()  # TX transactions still waiting for their TX_RESULT
        self._conf_w = self._data_w = None

    async def open(self):
        conf_r, self._conf_w = await asyncio.open_unix_connection(self.conf_path)
        data_r, self._data_w = await asyncio.open_unix_connection(self.data_path)
        self._tasks = [asyncio.create_task(self._read_conf(conf_r)), asyncio.create_task(self._read_data(data_r))]
        if (r := await self.command("SET TXRESULT=1")) != "OK":
            raise DaemonError(f"SET TXRESULT=1 answered {r!r}")
        fields = dict(t.split("=", 1) for t in (await self.command("GET STATUS")).split()[1:] if "=" in t)
        self.radio = fields.get("RADIO", "UNINITIALIZED")
        self.chip_family = fields.get("CHIPFAMILY")
        log.info("daemon radio %s, chip family %s", self.radio, self.chip_family or "unknown")

    def close(self):
        for t in [*self._tasks, *self._sends]:  # a closed link brings no TX_RESULT
            t.cancel()
        for w in (self._conf_w, self._data_w):
            if w:
                w.close()
        self.closed.set()

    async def command(self, line: str) -> str:
        """One reply line. Replies come in command order, so a caller holds `_lock` (or is `open`)."""
        self._conf_w.write(line.encode() + b"\n")
        await self._conf_w.drain()
        try:
            return await asyncio.wait_for(self._replies.get(), REPLY_TIMEOUT_S)
        except TimeoutError:
            self.close()  # a late reply would answer the next command
            raise DaemonError(f"no reply to {line!r}") from None

    async def apply(self, set_line: str) -> tuple[str, str]:
        """The daemon's reply to the SET (ERR BUSY, another client's queued TX, is tried again) and,
        after an OK, its GET RADIO line: the values in effect, read in the same hold of the radio."""
        async with self._lock:
            for _ in range(BUSY_RETRIES):
                reply = await self.command(set_line)
                if reply != "ERR BUSY":
                    break
                await asyncio.sleep(BUSY_PAUSE_S)
            return reply, (await self.command("GET RADIO") if reply == "OK" else "")

    async def send(self, rf: bytes) -> str:
        """The TX_RESULT status name of this frame, or "LOST" without one. A caller that is cancelled (its session
        ended) does not end the transaction: the frame is at the daemon, so its TX_RESULT is still waited for under
        the lock, and the next frame never takes it for its own. The frame is written in the same step the lock is
        taken, so a caller cancelled before that (while it waits for the lock) sends nothing, and one cancelled after
        it has its frame out."""
        await self._lock.acquire()  # cancellable: a frame not yet written is not sent later by an ended session
        try:  # no await from the lock to the write
            while not self._results.empty():  # a result that came after its frame's timeout
                self._results.get_nowait()
            self._data_w.write(struct.pack("<BH", TX_PACKET, len(rf)) + rf)
        except BaseException:
            self._lock.release()
            raise
        t = asyncio.ensure_future(self._result())
        t.add_done_callback(lambda _: self._lock.release())  # also when the task is cancelled before it starts
        self._sends.add(t)
        t.add_done_callback(self._sends.discard)
        try:
            return await asyncio.shield(t)
        except asyncio.CancelledError:
            if t.cancelled() and not asyncio.current_task().cancelling():  # the link closed under it
                return "LOST"
            t.add_done_callback(_orphan_ended)  # its caller is gone: nobody else takes its end
            raise

    async def _result(self) -> str:  # the frame is written; runs while send() holds the lock for it
        await self._data_w.drain()
        try:
            return await asyncio.wait_for(self._results.get(), RESULT_TIMEOUT_S)
        except TimeoutError:
            return "LOST"

    async def _read_conf(self, r: asyncio.StreamReader):
        try:
            while line := await r.readline():
                text = line.decode(errors="replace").strip()
                if text.startswith("RADIO="):
                    self.radio = text[6:]
                    self.on_radio(self.radio)
                elif not text.startswith(BROADCASTS):
                    self._replies.put_nowait(text)
        except (ConnectionError, ValueError) as exc:  # a reset, or a line over the stream limit
            log.warning("daemon CONF reader ended: %s: %s", type(exc).__name__, exc)
        finally:
            self._lost("CONF")

    async def _read_data(self, r: asyncio.StreamReader):
        try:
            while True:
                kind, length = struct.unpack("<BH", await r.readexactly(3))
                payload = await r.readexactly(length)
                if kind == RX_PACKET and length >= 4:
                    rssi, snr = struct.unpack_from("<hh", payload)
                    self.on_rx(payload[4:], None if rssi == NO_SIGNAL else rssi / 100,
                               None if snr == NO_SIGNAL else snr / 100)
                elif kind == TX_RESULT and length == 4:
                    self._results.put_nowait(TX_STATUS.get(payload[0], f"STATUS_{payload[0]}"))
                elif kind == ERROR:
                    log.error("daemon: %s", payload.decode(errors="replace"))
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            self._lost("DATA")

    def _lost(self, which: str):
        if not self.closed.is_set():
            log.warning("daemon %s socket closed", which)
            self.close()
