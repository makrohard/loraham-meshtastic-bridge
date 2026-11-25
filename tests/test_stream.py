# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
import pytest

from loraham_mt.stream import MAX_SIZE, START1, START2, Deframer, frame


def test_a_frame_comes_back_whole():
    assert Deframer().feed(frame(b"abc") + frame(b"")) == [b"abc", b""]


def test_the_header_is_start_bytes_then_a_big_endian_length():
    assert frame(b"x" * 300)[:4] == bytes((0x94, 0xC3, 0x01, 0x2C))


def test_a_wake_run_and_noise_before_a_frame_are_skipped():
    assert Deframer().feed(bytes([START2]) * 32 + b"\x00\x94\x00junk" + frame(b"ok")) == [b"ok"]


def test_a_repeated_first_start_byte_still_starts_the_frame():
    assert Deframer().feed(bytes([START1]) + frame(b"ok")) == [b"ok"]


def test_bytes_arriving_one_at_a_time():
    d = Deframer()
    got = [p for b in frame(b"hello") for p in d.feed(bytes([b]))]
    assert got == [b"hello"]


def test_an_oversized_length_is_dropped_and_the_next_frame_parsed():
    bad = bytes((START1, START2, (MAX_SIZE + 1) >> 8, (MAX_SIZE + 1) & 0xFF))
    assert Deframer().feed(bad + frame(b"next")) == [b"next"]


def test_a_frame_over_the_maximum_is_not_built():
    with pytest.raises(ValueError):
        frame(b"x" * (MAX_SIZE + 1))
