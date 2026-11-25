# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
import pytest

from loraham_mt.__main__ import parse_args


def test_defaults_listen_on_loopback_at_10_dbm():
    a = parse_args([])
    assert (a.host, a.port, a.max_power) == ("127.0.0.1", 4403, 10)


def test_ipv6_loopback_is_accepted():
    assert parse_args(["--listen", "[::1]:4500"]).host == "::1"


@pytest.mark.parametrize("argv", [
    ["--listen", "0.0.0.0:4403"], ["--listen", "192.168.1.5:4403"], ["--listen", "localhost:4403"],
    ["--max-power", "18"], ["--max-power", "0"], ["--node-num", "0"], ["--node-num", "0xFFFFFFFF"],
])
def test_refused_arguments(argv):
    with pytest.raises(SystemExit):
        parse_args(argv)
