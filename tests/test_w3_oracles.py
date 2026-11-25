# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
"""tools/w3/oracles.py: the dry run's S5c, S6a and S8b judge the evidence, also when it is wrong."""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("oracles", ROOT / "tools" / "w3" / "oracles.py")
oracles = importlib.util.module_from_spec(spec)
spec.loader.exec_module(oracles)

QS = "INFO loraham_mt.node: QueueStatus res=0 free={}/4 id=0x00000000"
APPLIED = "INFO loraham_mt.node: applied and read back: SET MODE=LORA FREQ=869.525 SF=11"


def test_free_after_the_read_back_passes():
    assert oracles.free_only_after_applied([QS.format(0), APPLIED, QS.format(4)])


def test_a_free_slot_before_the_read_back_fails():
    assert not oracles.free_only_after_applied([QS.format(4), APPLIED, QS.format(4)])


def test_no_free_slot_at_all_fails():
    assert not oracles.free_only_after_applied([QS.format(0), APPLIED, QS.format(0)])


def test_each_text_once_passes():
    assert oracles.each_text_once(["w3 tx 01", "w3 tx 02"], ["w3 tx 02", None, "w3 tx 01"])


def test_a_text_twice_fails():
    assert not oracles.each_text_once(["w3 tx 01", "w3 tx 02"], ["w3 tx 01", "w3 tx 02", "w3 tx 02"])


def test_a_missing_text_or_nothing_sent_fails():
    assert not oracles.each_text_once(["w3 tx 01", "w3 tx 02"], ["w3 tx 01"])
    assert not oracles.each_text_once([], [])


def test_eight_ids_each_once_pass():
    ids = list(range(1, 9))
    assert oracles.burst_ids_once(ids, [*ids, 99])   # another frame of the node may go out too


def test_eight_copies_of_one_packet_fail():
    assert not oracles.burst_ids_once([5] * 8, [5] * 8)


def test_seven_ids_missing_fail():
    ids = list(range(1, 9))
    assert not oracles.burst_ids_once(ids, [1, 1, 1, 1, 1, 1, 1, 1])


def test_an_id_twice_at_the_daemon_fails():
    ids = list(range(1, 9))
    assert not oracles.burst_ids_once(ids, [*ids, 3])
