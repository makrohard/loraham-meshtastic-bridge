# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
"""W3 client of meshtasticd's API (127.0.0.1:PORT), one JSON line per event.
  info                     : my node number, LoRa config
  setradio POWER           : tx_power first, then the region (the B1 first-boot order); LONG_FAST preset
  setpre POWER ROLE        : device.role + tx_power only (region stays UNSET: nothing on air); read back with info
  setregion                : the region, LONG_FAST
  setpreset NAME           : modem preset (e.g. MEDIUM_FAST, LONG_FAST), region kept
  listen SECS              : every received packet (decoded text/port, rssi, snr, hops)
  send TEXT [GAP N [SECS]] : N broadcast texts, GAP s apart (text gets " NN"), then listen SECS
  data N GAP               : N PRIVATE_APP broadcasts, GAP s apart (no text rate limit)
Usage: python mtclient.py PORT MODE ...   (the region: W3_REGION, default EU_868)
"""
import json
import os
import sys
import threading
import time

from pubsub import pub

PORT, MODE, ARGS = int(sys.argv[1]), sys.argv[2], sys.argv[3:]
REGION = os.environ.get("W3_REGION", "EU_868")


def out(**d):
    d["t"] = round(time.time(), 3)
    print(json.dumps(d), flush=True)


def connect():
    import meshtastic.tcp_interface as ti
    return ti.TCPInterface(hostname="127.0.0.1", portNumber=PORT)


def on_rx(packet, interface):
    dec = packet.get("decoded", {})
    out(ev="rx", fr=packet.get("from"), to=packet.get("to"), id=packet.get("id"), port=dec.get("portnum"),
        text=dec.get("text"), snr=packet.get("rxSnr"), rssi=packet.get("rxRssi"), hop_limit=packet.get("hopLimit"),
        hop_start=packet.get("hopStart"), relay=packet.get("relayNode"),
        routing=(dec.get("routing") or {}).get("errorReason") if dec.get("portnum") == "ROUTING_APP" else None,
        request_id=dec.get("requestId"))


pub.subscribe(on_rx, "meshtastic.receive")
i = connect()
me = i.getMyNodeInfo() or {}
out(ev="me", num=me.get("num"), id=(me.get("user") or {}).get("id"))
lora = i.localNode.localConfig.lora
if MODE == "info":
    from meshtastic.protobuf import config_pb2
    dev = i.localNode.localConfig.device
    out(ev="lora", region=int(lora.region), preset=int(lora.modem_preset), tx_power=lora.tx_power,
        channel_num=lora.channel_num, transparent_mode=getattr(lora, "transparent_mode", None),
        role=config_pb2.Config.DeviceConfig.Role.Name(dev.role))
elif MODE == "setpre":
    from meshtastic.protobuf import config_pb2
    dev = i.localNode.localConfig.device
    dev.role = config_pb2.Config.DeviceConfig.Role.Value(ARGS[1])
    i.localNode.writeConfig("device")
    out(ev="set", key="role", value=ARGS[1])
    time.sleep(2)
    lora.tx_power = int(ARGS[0])
    i.localNode.writeConfig("lora")
    out(ev="set", key="tx_power", value=lora.tx_power)
    time.sleep(3)
elif MODE == "setregion":
    from meshtastic.protobuf import config_pb2
    lora.region = config_pb2.Config.LoRaConfig.RegionCode.Value(REGION)
    lora.use_preset = True
    lora.modem_preset = config_pb2.Config.LoRaConfig.ModemPreset.LONG_FAST
    i.localNode.writeConfig("lora")
    out(ev="set", key="region", value=REGION)
    time.sleep(3)
elif MODE == "setpreset":
    from meshtastic.protobuf import config_pb2
    lora.use_preset = True
    lora.modem_preset = config_pb2.Config.LoRaConfig.ModemPreset.Value(ARGS[0])
    i.localNode.writeConfig("lora")
    out(ev="set", key="preset", value=ARGS[0])
    time.sleep(3)
elif MODE == "setradio":
    from meshtastic.protobuf import config_pb2
    lora.tx_power = int(ARGS[0])
    i.localNode.writeConfig("lora")
    out(ev="set", key="tx_power", value=lora.tx_power)
    time.sleep(2)
    lora.region = config_pb2.Config.LoRaConfig.RegionCode.Value(REGION)
    lora.use_preset = True
    lora.modem_preset = config_pb2.Config.LoRaConfig.ModemPreset.LONG_FAST
    i.localNode.writeConfig("lora")
    out(ev="set", key="region", value=REGION)
    time.sleep(3)
elif MODE == "listen":
    time.sleep(float(ARGS[0]))
elif MODE == "send":
    text, gap, n = ARGS[0], float(ARGS[1]) if len(ARGS) > 1 else 0, int(ARGS[2]) if len(ARGS) > 2 else 1
    for k in range(n):
        p = i.sendText(f"{text} {k:02d}")
        out(ev="sent", k=k, id=p.id, text=f"{text} {k:02d}")
        time.sleep(gap)
    time.sleep(float(ARGS[3]) if len(ARGS) > 3 else 2)
elif MODE == "data":
    from meshtastic.protobuf import portnums_pb2
    n, gap = int(ARGS[0]), float(ARGS[1])
    for k in range(n):
        p = i.sendData(f"w3 data {k:02d}".encode(), portNum=portnums_pb2.PortNum.PRIVATE_APP)
        out(ev="sent", k=k, id=p.id, port="PRIVATE_APP")
        time.sleep(gap)
    time.sleep(2)
threading.Event().wait(0.5)
i.close()
