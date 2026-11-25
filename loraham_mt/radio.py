# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
"""The fixed table of LoRa settings the bridge supports, turned into one daemon SET line.

Supported: region EU_868, the EU_868 modem presets, their default frequency slots, the preset's
coding rate. Anything else is refused, and the node then keeps its previous settings whole, as a
device that rejects a LoRa config does. Power is never refused and never raised: the node acts
like a device that clamps tx_power down to its own limit (`max_power`, at most 17 dBm), and
meshtasticd's read-back accepts a clamped value.
"""

from dataclasses import dataclass

from .pb import config_pb2

LoRa = config_pb2.Config.LoRaConfig
Preset = LoRa.ModemPreset
Region = LoRa.RegionCode

POWER_CEILING = 17  # dBm; the RF permission never allows more
SYNC_WORD, PREAMBLE = 0x2B, 16

# meshtastic/firmware 84ba952a: src/mesh/MeshRadio.h:216-310 modemPresetToParams (narrow LoRa) and
# src/mesh/RadioInterface.cpp:48-50 PRESETS_EU_868
EU_868_PRESETS = {  # preset: (spreading factor, bandwidth Hz, coding rate 4/x)
    Preset.LONG_FAST: (11, 250_000, 5),
    Preset.LONG_SLOW: (12, 125_000, 8),
    Preset.MEDIUM_SLOW: (10, 250_000, 5),
    Preset.MEDIUM_FAST: (9, 250_000, 5),
    Preset.SHORT_SLOW: (8, 250_000, 5),
    Preset.SHORT_FAST: (7, 250_000, 5),
    Preset.LONG_MODERATE: (11, 125_000, 8),
}
EU_868_START_HZ, EU_868_END_HZ = 869_400_000, 869_650_000  # RadioInterface.cpp:154 RDEF(EU_868), no spacing/padding

# the daemon's POWER floor per chip family (LoRaHAM daemon 1.6.0 d982a41 docs/conf-protocol.md:99)
POWER_FLOOR = {"SX127x": 2, "SX1262": 0}
UNKNOWN_FLOOR = 2


@dataclass(frozen=True)
class Plan:
    set_line: str        # the daemon command; no POWER when the power is below the floor
    applied: LoRa        # what the node reports back
    tx_allowed: bool     # False: the power is below what the radio can do, so nothing is sent
    expect: dict         # the GET RADIO values the SET must leave in effect
    note: str = ""


class Refused(Exception):
    """`str()` names the setting, as meshtasticd's own read-back names a difference."""


def check_max_power(value: int) -> int:
    if not 1 <= value <= POWER_CEILING:
        raise ValueError(f"max power {value} dBm: allowed 1 to {POWER_CEILING}")
    return value


def mhz(hz: int) -> str:
    whole, frac = divmod(hz, 1_000_000)
    return f"{whole}.{(f'{frac:06d}'.rstrip('0') or '0')}"


def plan(want: LoRa, max_power: int, chip_family: str | None) -> Plan:
    if want.region != Region.EU_868:
        raise Refused("region")
    if not want.use_preset or want.modem_preset not in EU_868_PRESETS:
        raise Refused("modem preset")
    sf, bw, cr = EU_868_PRESETS[want.modem_preset]
    if 5 <= want.coding_rate <= 8 and want.coding_rate > cr:  # a higher custom rate wins (RadioInterface.cpp:1397-1407)
        raise Refused("coding rate")
    slots = round((EU_868_END_HZ - EU_868_START_HZ) / bw)
    if want.override_frequency or not 1 <= want.channel_num <= slots:
        raise Refused("frequency slot")
    if not want.tx_enabled:
        raise Refused("tx_enabled")
    freq = EU_868_START_HZ + bw // 2 + (want.channel_num - 1) * bw  # RadioInterface.cpp:1441-1483

    power = want.tx_power
    note = ""
    if power == 0 or power > max_power:  # 0 means the region limit; this node's limit is max_power
        note = f"tx_power {power} clamped to {max_power} dBm"
        power = max_power
    floor = POWER_FLOOR.get(chip_family or "", UNKNOWN_FLOOR)
    tx_allowed = power >= floor
    # MODE=LORA first: a radio another client left in FSK comes back to LoRa; LDRO=AUTO: an earlier
    # client's fixed LDRO would otherwise stay (SF11/SF12 at 125 kHz need it on)
    line = (f"SET MODE=LORA FREQ={mhz(freq)} SF={sf} BW={bw // 1000} CR={cr} SYNC=0x{SYNC_WORD:02X} "
            f"PREAMBLE={PREAMBLE} CRC=1 LDRO=AUTO")
    if tx_allowed:
        line += f" POWER={power}"
    else:
        note = f"tx_power {power} dBm is below the radio's {floor} dBm: nothing is sent"
    expect = {"MODE": "LORA", "FREQ": freq, "SF": sf, "BW": bw, "CR": cr, "SYNC": SYNC_WORD, "PREAMBLE": PREAMBLE,
              "CRC": 1, "LDRO": "AUTO"}
    if tx_allowed:
        expect["POWER"] = power
    applied = LoRa()
    applied.CopyFrom(want)
    applied.tx_power = power
    return Plan(line, applied, tx_allowed, expect, note)


def _hz(mhz_text: str) -> int:
    whole, _, frac = mhz_text.partition(".")
    return int(whole) * 1_000_000 + int((frac + "000000")[:6])


READBACK = {"MODE": str, "LDRO": str, "FREQ": _hz, "BW": lambda v: _hz(v) // 1000, "SYNC": lambda v: int(v, 16),
            "SF": int, "CR": int, "PREAMBLE": int, "CRC": int, "POWER": int}


def readback_difference(p: Plan, radio_line: str) -> str | None:
    """The first key the daemon's `GET RADIO` line (conf-protocol.md:283-303: the values in effect and the
    radio health) does not hold as planned, "RADIO" when it is not READY, else None."""
    fields = dict(t.split("=", 1) for t in radio_line.split()[1:] if "=" in t)
    if not radio_line.startswith("RADIO ") or fields.get("RADIO") != "READY":
        return "RADIO"
    for key, want in p.expect.items():
        try:
            if READBACK[key](fields[key]) != want:
                return key
        except (KeyError, ValueError):
            return key
    if p.tx_allowed and not 0 < p.expect["POWER"] <= POWER_CEILING:
        return "POWER"
    return None
