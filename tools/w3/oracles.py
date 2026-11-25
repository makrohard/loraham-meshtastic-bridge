# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
"""The W3 dry run's oracles that judge several log entries together, as pure functions (tests/test_w3_oracles.py)."""

import re
from collections import Counter

QUEUE_STATUS = re.compile(r"QueueStatus res=(\d+) free=(\d+)/")
APPLIED = "applied and read back"


def free_only_after_applied(bridge_lines: list[str]) -> bool:
    """S5c: a QueueStatus with free > 0 comes, and none before the first 'applied and read back' line."""
    applied = seen_free = False
    for ln in bridge_lines:
        if APPLIED in ln:
            applied = True
        elif (m := QUEUE_STATUS.search(ln)) and int(m.group(2)) > 0:
            if not applied:
                return False
            seen_free = True
    return seen_free


def each_text_once(sent: list[str], decrypted: list[str | None]) -> bool:
    """S6a: every sent text reached the daemon exactly once, and no other text frame did."""
    return bool(sent) and Counter(t for t in decrypted if t is not None) == Counter(sent)


def burst_ids_once(sent_ids: list[int], tx_ids: list[int], n: int = 8) -> bool:
    """S8b: n distinct packets were sent, and each one's id reached the daemon exactly once."""
    at_daemon = Counter(tx_ids)
    return len(sent_ids) == n == len(set(sent_ids)) and all(at_daemon[i] == 1 for i in sent_ids)
