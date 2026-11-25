# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
import pytest

from loraham_mt import radio
from loraham_mt.node import Bridge

LoRa, P, R = radio.LoRa, radio.Preset, radio.Region


def cfg(**kw):
    f = {"region": R.EU_868, "use_preset": True, "modem_preset": P.LONG_FAST, "channel_num": 1, "tx_enabled": True,
         "tx_power": 0, "transparent_mode": True}
    f.update(kw)
    return LoRa(**f)


def test_long_fast_is_one_set_line():
    p = radio.plan(cfg(), 10, "SX127x")
    assert p.set_line == "SET MODE=LORA FREQ=869.525 SF=11 BW=250 CR=5 SYNC=0x2B PREAMBLE=16 CRC=1 LDRO=AUTO POWER=10"
    assert p.tx_allowed and p.applied.transparent_mode and p.applied.tx_power == 10


@pytest.mark.parametrize(("slot", "freq"), [(1, "869.4625"), (2, "869.5875")])
def test_the_125_khz_presets_have_two_slots(slot, freq):
    assert f"FREQ={freq} SF=12 BW=125 CR=8" in radio.plan(cfg(modem_preset=P.LONG_SLOW, channel_num=slot), 10, None).set_line


@pytest.mark.parametrize("preset", list(radio.EU_868_PRESETS))
def test_every_eu_868_preset_is_supported(preset):
    radio.plan(cfg(modem_preset=preset), 10, "SX1262")


@pytest.mark.parametrize(("change", "setting"), [
    ({"region": R.US}, "region"),
    ({"region": R.UNSET}, "region"),
    ({"modem_preset": P.SHORT_TURBO}, "modem preset"),
    ({"use_preset": False, "spread_factor": 9, "bandwidth": 250}, "modem preset"),
    ({"coding_rate": 6}, "coding rate"),
    ({"channel_num": 2}, "frequency slot"),
    ({"channel_num": 0}, "frequency slot"),
    ({"modem_preset": P.LONG_SLOW, "channel_num": 3}, "frequency slot"),
    ({"override_frequency": 869.5}, "frequency slot"),
    ({"tx_enabled": False}, "tx_enabled"),
])
def test_settings_outside_the_table_are_refused(change, setting):
    with pytest.raises(radio.Refused, match=setting):
        radio.plan(cfg(**change), 10, "SX127x")


def test_a_coding_rate_at_or_below_the_presets_is_the_preset():
    assert "CR=8" in radio.plan(cfg(modem_preset=P.LONG_SLOW, coding_rate=5), 10, None).set_line
    assert "CR=5" in radio.plan(cfg(coding_rate=5), 10, None).set_line


@pytest.mark.parametrize(("asked", "applied"), [(0, 10), (27, 10), (11, 10), (10, 10), (7, 7), (2, 2)])
def test_power_is_clamped_down_never_raised(asked, applied):
    p = radio.plan(cfg(tx_power=asked), 10, "SX127x")
    assert p.applied.tx_power == applied
    assert p.set_line.endswith(f" POWER={applied}") and p.expect["POWER"] == applied


@pytest.mark.parametrize("max_power", [18, 20, 27])
def test_a_bridge_configured_above_17_dbm_does_not_start(max_power):
    with pytest.raises(ValueError, match="1 to 17"):
        Bridge("c", "d", max_power, 1)


def test_the_ceiling_is_17_dbm():
    assert radio.plan(cfg(tx_power=0), 17, None).applied.tx_power == 17
    for bad in (0, 18, 20):
        with pytest.raises(ValueError):
            radio.check_max_power(bad)


@pytest.mark.parametrize(("asked", "family"), [(1, "SX127x"), (1, None), (-3, "SX1262")])
def test_below_the_radio_floor_the_config_is_taken_and_nothing_is_sent(asked, family):
    p = radio.plan(cfg(tx_power=asked), 10, family)
    assert not p.tx_allowed and "POWER" not in p.set_line and "POWER" not in p.expect
    assert p.applied.tx_power == asked  # never raised to the floor


def test_one_dbm_is_allowed_on_an_sx1262():
    assert radio.plan(cfg(tx_power=1), 10, "SX1262").set_line.endswith(" POWER=1")


READ = "RADIO RADIO=READY MODE=LORA FREQ=869.525 SF=11 BW=250.0 CR=5 PREAMBLE=16 SYNC=0x2B CRC=1 LDRO=AUTO POWER=10"


def test_a_matching_read_back():
    assert radio.readback_difference(radio.plan(cfg(), 10, "SX127x"), READ) is None


@pytest.mark.parametrize(("old", "new", "key"), [
    ("FREQ=869.525", "FREQ=869.4625", "FREQ"), ("SF=11", "SF=12", "SF"), ("BW=250.0", "BW=125.0", "BW"),
    ("CR=5", "CR=8", "CR"), ("PREAMBLE=16", "PREAMBLE=8", "PREAMBLE"), ("SYNC=0x2B", "SYNC=0x12", "SYNC"),
    ("POWER=10", "POWER=17", "POWER"), ("POWER=10", "POWER=?", "POWER"), ("RADIO=READY", "RADIO=UNPLUGGED", "RADIO"),
    (" POWER=10", "", "POWER"), ("MODE=LORA", "MODE=FSK", "MODE"), ("LDRO=AUTO", "LDRO=0", "LDRO"),
    ("LDRO=AUTO", "LDRO=1", "LDRO"), ("CRC=1", "CRC=0", "CRC"), (" CRC=1", "", "CRC"),
])
def test_a_read_back_that_differs_names_the_key(old, new, key):
    assert radio.readback_difference(radio.plan(cfg(), 10, "SX127x"), READ.replace(old, new)) == key


def test_an_error_reply_is_no_read_back():
    assert radio.readback_difference(radio.plan(cfg(), 10, "SX127x"), "ERR UNKNOWN") == "RADIO"
