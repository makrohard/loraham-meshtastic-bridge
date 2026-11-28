# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
"""The fixed table of LoRa settings the bridge supports, turned into one daemon SET line.

Supported: regions EU_868 and EU_433, each region's modem presets, their default frequency slots,
the preset's coding rate. Anything else is refused, and the node then keeps its previous settings whole, as a
device that rejects a LoRa config does. Power is never refused and never raised: the node acts
like a device that clamps tx_power down to its own limit (`max_power`, at most 17 dBm, and the
region's power limit), and meshtasticd's read-back accepts a clamped value.
"""

from dataclasses import dataclass

from .pb import config_pb2

LoRa = config_pb2.Config.LoRaConfig
Preset = LoRa.ModemPreset
Region = LoRa.RegionCode

POWER_CEILING = 17  # dBm; the RF permission never allows more
SYNC_WORD, PREAMBLE = 0x2B, 16

# meshtastic/firmware develop eb99f958 (the lines below are on it): src/mesh/MeshRadio.h:216-300
# modemPresetToParams, narrow LoRa (neither region is wide LoRa)
PRESET_PARAMS = {  # preset: (spreading factor, bandwidth Hz, coding rate 4/x)
    Preset.LONG_FAST: (11, 250_000, 5),
    Preset.LONG_SLOW: (12, 125_000, 8),
    Preset.MEDIUM_SLOW: (10, 250_000, 5),
    Preset.MEDIUM_FAST: (9, 250_000, 5),
    Preset.SHORT_SLOW: (8, 250_000, 5),
    Preset.SHORT_FAST: (7, 250_000, 5),
    Preset.LONG_MODERATE: (11, 125_000, 8),
    Preset.SHORT_TURBO: (7, 500_000, 5),
    Preset.LONG_TURBO: (11, 500_000, 8),
    Preset.MEDIUM_TURBO: (9, 500_000, 5),
}


@dataclass(frozen=True)
class Band:
    start_hz: int
    end_hz: int
    power_limit: int     # dBm, the region's limit
    presets: frozenset   # the region's modem presets


# src/mesh/RadioInterface.cpp:44-50 PRESETS_STD and PRESETS_EU_868, :92-93 PROFILE_STD and PROFILE_EU868 (no channel
# spacing, no padding), :131 RDEF(EU_433), :154 RDEF(EU_868)
REGIONS = {
    Region.EU_868: Band(869_400_000, 869_650_000, 27, frozenset(PRESET_PARAMS) - {
        Preset.SHORT_TURBO, Preset.LONG_TURBO, Preset.MEDIUM_TURBO}),
    Region.EU_433: Band(433_000_000, 434_000_000, 10, frozenset(PRESET_PARAMS)),
}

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
    band = REGIONS.get(want.region)
    if band is None:
        raise Refused("region")
    if not want.use_preset or want.modem_preset not in band.presets:
        raise Refused("modem preset")
    sf, bw, cr = PRESET_PARAMS[want.modem_preset]
    if 5 <= want.coding_rate <= 8 and want.coding_rate > cr:  # a higher custom rate wins (RadioInterface.cpp:1494-1506)
        raise Refused("coding rate")
    slots = round((band.end_hz - band.start_hz) / bw)
    if want.override_frequency or not 1 <= want.channel_num <= slots:
        raise Refused("frequency slot")
    if not want.tx_enabled:
        raise Refused("tx_enabled")
    freq = band.start_hz + bw // 2 + (want.channel_num - 1) * bw  # RadioInterface.cpp:1536-1553

    power = want.tx_power
    note = ""
    limit = min(max_power, band.power_limit)
    if power == 0 or power > limit:  # 0 means the region limit (RadioInterface.cpp:1519-1522); max_power caps it too
        note = f"tx_power {power} clamped to {limit} dBm"
        power = limit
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
