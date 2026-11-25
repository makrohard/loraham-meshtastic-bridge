# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
"""loraham-meshtastic-bridge: listen on loopback for meshtasticd, drive the daemon's radio."""

import argparse
import asyncio
import ipaddress
import logging

from . import __version__
from .node import Bridge
from .radio import check_max_power

LOOPBACK_ONLY = "the client API carries the node's admin: it listens on loopback only"


def parse_args(argv=None):
    ap = argparse.ArgumentParser(prog="loraham-meshtastic-bridge", description=__doc__)
    ap.add_argument("--listen", default="127.0.0.1:4403", help="loopback host:port meshtasticd connects to")
    ap.add_argument("--conf-socket", default="/run/loraham/loraconf868.sock", help="the daemon's CONF socket")
    ap.add_argument("--data-socket", default="/run/loraham/lora868f.sock", help="the daemon's framed DATA socket")
    ap.add_argument("--max-power", type=int, default=10, help="tx_power ceiling in dBm, 1 to 17 (default 10)")
    ap.add_argument("--node-num", type=lambda v: int(v, 0), default=0x4C484D54,
                    help="this node's number, seen only by meshtasticd (never on air)")
    ap.add_argument("--log-level", default="INFO")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    a = ap.parse_args(argv)
    host, _, port = a.listen.rpartition(":")
    try:
        if not ipaddress.ip_address(host.strip("[]")).is_loopback:
            ap.error(LOOPBACK_ONLY)
    except ValueError:
        ap.error(LOOPBACK_ONLY)
    try:
        check_max_power(a.max_power)
    except ValueError as exc:
        ap.error(f"--max-power: {exc}")
    if not 1 <= a.node_num < 0xFFFFFFFF:
        ap.error("--node-num: 1 to 0xFFFFFFFE")
    a.host, a.port = host.strip("[]"), int(port)
    return a


async def serve(a):
    bridge = Bridge(a.conf_socket, a.data_socket, a.max_power, a.node_num)
    server = await asyncio.start_server(bridge.serve_client, a.host, a.port)
    logging.getLogger(__name__).info("%s listening on %s:%d", __version__, a.host, a.port)
    async with server:
        await asyncio.gather(server.serve_forever(), bridge.keep_daemon())


def main(argv=None):
    a = parse_args(argv)
    logging.basicConfig(level=a.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    asyncio.run(serve(a))


if __name__ == "__main__":
    main()
