# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
"""W3 dry run: a fake LoRaHAM daemon on unix sockets (CONF text + framed DATA), no radio, no RF.

It answers like daemon 1.6.x (docs/conf-protocol.md GET STATUS / GET RADIO / SET, RADIO=<state>
broadcast; docs/data-protocol.md frames 1 RX_PACKET, 2 TX_PACKET, 4 TX_RESULT). Every line and frame
goes to a JSON-lines log. A control socket takes JSON lines to drive the scenario:
  {"op":"rx","hex":..,"rssi":-80.0,"snr":7.5}   one RX_PACKET to every framed client
  {"op":"radio","state":"UNPLUGGED"}             health change + RADIO= broadcast
  {"op":"tx_status","v":3}  {"op":"tx_delay","s":2.0}  {"op":"readback","override":{"POWER":"9"}}
  {"op":"stats"}                                  counters
A TX frame is decoded (16-byte header) and, with --psk, decrypted (AES-CTR, nonce id|from) so the
log carries the plaintext Data bytes: the TX oracle.
Usage: python fake_daemon.py DIR LOG [--chip SX1262] [--psk-b64 1PG7OiApB1nwvP+rz05pAQ==]
"""

import argparse
import asyncio
import base64
import contextlib
import json
import struct
import time

HDR = struct.Struct("<IIIBBBB")
TX_PACKET, RX_PACKET, TX_RESULT = 2, 1, 4


def ctr(key: bytes, pid: int, sender: int, data: bytes) -> bytes:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    nonce = struct.pack("<QII", pid, sender, 0)
    d = Cipher(algorithms.AES(key), modes.CTR(nonce)).decryptor()
    return d.update(data) + d.finalize()


class Fake:
    def __init__(self, a):
        self.dir, self.chip = a.dir, a.chip
        self.key = base64.b64decode(a.psk_b64) if a.psk_b64 else None
        self.log = open(a.log, "a", buffering=1)
        self.radio = "READY"
        self.state = {"MODE": "LORA", "FREQ": "869.525", "SF": "11", "BW": "250.0", "CR": "5", "PREAMBLE": "16",
                      "SYNC": "0x2B", "CRC": "1", "LDRO": "AUTO", "POWER": "10"}
        self.override: dict = {}
        self.tx_status, self.tx_delay = 0, 0.0
        self.conf_w: list = []
        self.data_w: list = []
        self.n = {"tx": 0, "rx": 0, "set": 0, "get_radio": 0, "conf_clients": 0, "data_clients": 0}
        self.txresult = False

    def ev(self, **kw):
        kw["t"] = round(time.time(), 3)
        self.log.write(json.dumps(kw) + "\n")

    async def conf(self, r, w):
        self.conf_w.append(w)
        self.n["conf_clients"] += 1
        self.ev(ev="conf-open")
        with contextlib.suppress(ConnectionError):
            while line := await r.readline():
                text = line.decode(errors="replace").strip()
                reply = self.answer(text)
                self.ev(ev="conf", rx=text, tx=reply)
                w.write(reply.encode() + b"\n")
        self.conf_w.remove(w)
        self.ev(ev="conf-close")

    def answer(self, text: str) -> str:
        if text == "SET TXRESULT=1":
            self.txresult = True
            return "OK"
        if text == "GET STATUS":
            return (f"STATUS RADIO={self.radio} TX=0 CAD=0 GETRSSI=0 TXRESULT={int(self.txresult)} TXMODE=MANAGED "
                    f"TXQUEUE=1 TXQ=0 CHIPFAMILY={self.chip} FREQ=- SF=- POWER=-")
        if text == "GET RADIO":
            self.n["get_radio"] += 1
            v = {**self.state, **self.override}
            return f"RADIO RADIO={self.radio} " + " ".join(
                f"{k}={v[k]}" for k in ("MODE", "FREQ", "SF", "BW", "CR", "PREAMBLE", "SYNC", "CRC", "LDRO", "POWER"))
        if text.startswith("SET "):
            self.n["set"] += 1
            if self.radio != "READY":
                return "ERR NOT_READY"
            try:
                kv = dict(t.split("=", 1) for t in text.split()[1:])
            except ValueError:
                return "ERR MALFORMED"
            for k, val in kv.items():
                self.state[k] = f"{float(val):.1f}" if k == "BW" else val
            return "OK"
        return "ERR UNKNOWN"

    async def data(self, r, w):
        self.data_w.append(w)
        self.n["data_clients"] += 1
        self.ev(ev="data-open")
        with contextlib.suppress(asyncio.IncompleteReadError, ConnectionError):
            while True:
                kind, length = struct.unpack("<BH", await r.readexactly(3))
                payload = await r.readexactly(length)
                if kind != TX_PACKET:
                    self.ev(ev="data-other", kind=kind, len=length)
                    continue
                self.n["tx"] += 1
                e = {"ev": "tx", "seq": self.n["tx"], "len": length, "hex": payload.hex(), "radio": self.radio,
                     "state": dict(self.state)}
                if length >= HDR.size:
                    to, fr, pid, flags, ch, nh, relay = HDR.unpack_from(payload)
                    e.update(to=f"0x{to:08x}", fr=f"0x{fr:08x}", id=f"0x{pid:08x}", hop_limit=flags & 7,
                             want_ack=bool(flags & 8), hop_start=flags >> 5, channel=ch, next_hop=nh, relay=relay)
                    if self.key:
                        e["plain"] = ctr(self.key, pid, fr, payload[HDR.size:]).hex()
                self.ev(**e)
                if self.tx_delay:
                    await asyncio.sleep(self.tx_delay)  # airtime stand-in
                status = self.tx_status if self.radio == "READY" else 3
                w.write(struct.pack("<BHBBH", TX_RESULT, 4, status, 0, self.n["tx"] & 0xFFFF))
                self.ev(ev="tx-result", seq=self.n["tx"], status=status)
        self.data_w.remove(w)
        self.ev(ev="data-close")

    def broadcast(self, line: str):
        for w in self.conf_w:
            w.write(line.encode() + b"\n")
        self.ev(ev="broadcast", line=line)

    async def ctl(self, r, w):
        with contextlib.suppress(ConnectionError):
            while line := await r.readline():
                c = json.loads(line)
                op, out = c["op"], {"ok": True}
                if op == "rx":
                    rf = bytes.fromhex(c["hex"])
                    p = struct.pack("<hh", round(c.get("rssi", -80.0) * 100), round(c.get("snr", 7.5) * 100)) + rf
                    for dw in self.data_w:
                        dw.write(struct.pack("<BH", RX_PACKET, len(p)) + p)
                    self.n["rx"] += 1
                    out["clients"] = len(self.data_w)
                elif op == "radio":
                    self.radio = c["state"]
                    self.broadcast(f"RADIO={self.radio}")
                elif op == "tx_status":
                    self.tx_status = int(c["v"])
                elif op == "tx_delay":
                    self.tx_delay = float(c["s"])
                elif op == "readback":
                    self.override = dict(c["override"])
                elif op == "stats":
                    out.update(self.n, radio=self.radio, state=self.state)
                else:
                    out = {"ok": False, "error": f"unknown op {op}"}
                self.ev(ev="ctl", cmd=c, out=out)
                w.write((json.dumps(out) + "\n").encode())
                await w.drain()


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("log")
    ap.add_argument("--chip", default="SX1262")
    ap.add_argument("--psk-b64", default="")
    a = ap.parse_args()
    f = Fake(a)
    servers = [await asyncio.start_unix_server(f.conf, f"{a.dir}/conf.sock"),
               await asyncio.start_unix_server(f.data, f"{a.dir}/data.sock"),
               await asyncio.start_unix_server(f.ctl, f"{a.dir}/ctl.sock")]
    f.ev(ev="start", chip=a.chip, dir=a.dir)
    await asyncio.gather(*(s.serve_forever() for s in servers))


if __name__ == "__main__":
    asyncio.run(main())
