# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
import asyncio
import gc

import pytest
from fakes import FakeDaemon

from loraham_mt.daemon import Daemon, DaemonError


def run(coro):
    return asyncio.run(asyncio.wait_for(coro, 10))


async def settle(n=10):
    for _ in range(n):
        await asyncio.sleep(0)


async def opened(tmp_path):
    fake = FakeDaemon(tmp_path, "SX1262")
    await fake.start()
    d = Daemon(fake.conf_path, fake.data_path, lambda *a: None, lambda s: None)
    await d.open()
    return fake, d


def test_a_cancelled_send_keeps_its_result_from_the_next_frame(tmp_path):
    """The session that sent frame A ends while A is at the daemon; A's late TX_RESULT must not answer frame B."""
    async def go():
        fake, d = await opened(tmp_path)
        fake.tx_hold = asyncio.Event()
        fake.tx_status_for = lambda frame: 2 if frame.startswith(b"A") else 0   # A: CHANNEL_BUSY, B: OK
        a = asyncio.create_task(d.send(b"A" * 20))
        await fake.got_frame.wait()
        a.cancel()
        await settle()
        b = asyncio.create_task(d.send(b"B" * 20))
        await settle()
        fake.tx_hold.set()                     # A's result comes now, B's after it
        assert await asyncio.wait_for(b, 3) == "OK"
        assert fake.frames == [b"A" * 20, b"B" * 20]
        d.close()
        await fake.stop()
    run(go())


def test_a_send_waiting_for_its_result_ends_lost_when_the_link_closes(tmp_path):
    async def go():
        fake, d = await opened(tmp_path)
        fake.tx_hold = asyncio.Event()       # no TX_RESULT comes
        a = asyncio.create_task(d.send(b"A" * 20))
        await fake.got_frame.wait()
        d.close()
        done, _ = await asyncio.wait({a}, timeout=2)
        assert a in done and a.result() == "LOST"
        fake.tx_hold.set()
        await fake.stop()
    run(go())


def test_a_cancelled_senders_failed_transaction_is_logged_once_not_left_unretrieved(tmp_path, caplog):
    async def go():
        fake, d = await opened(tmp_path)
        go_on = asyncio.Event()

        async def failing_result():
            await go_on.wait()
            raise DaemonError("DATA write failed")
        d._result = failing_result
        unhandled = []
        asyncio.get_running_loop().set_exception_handler(lambda loop, ctx: unhandled.append(ctx))
        a = asyncio.create_task(d.send(b"A" * 20))
        await settle()
        a.cancel()
        await settle()
        go_on.set()
        await settle()
        gc.collect()
        await settle()
        assert not unhandled
        assert [r.getMessage() for r in caplog.records if "cancelled sender" in r.getMessage()] == [
            "the TX of a cancelled sender ended with DaemonError: DATA write failed"]
        d.close()
        await fake.stop()
    run(go())


def test_a_send_cancelled_while_it_waits_for_the_lock_sends_nothing(tmp_path):
    """Frame A holds the TX lock (its result is still out); B's sender ends while B waits for the lock: B must never
    reach the daemon, and the lock is free again after A."""
    async def go():
        fake, d = await opened(tmp_path)
        fake.tx_hold = asyncio.Event()
        a = asyncio.create_task(d.send(b"A" * 20))
        await fake.got_frame.wait()
        b = asyncio.create_task(d.send(b"B" * 20))
        await settle()
        b.cancel()
        await settle()
        fake.tx_hold.set()
        assert await asyncio.wait_for(a, 3) == "OK"
        await asyncio.sleep(0.2)
        assert fake.frames == [b"A" * 20]
        assert await asyncio.wait_for(d.send(b"C" * 20), 3) == "OK"   # the lock was released
        assert fake.frames == [b"A" * 20, b"C" * 20]
        d.close()
        await fake.stop()
    run(go())


def test_a_send_cancelled_in_the_tick_it_takes_the_lock_writes_nothing_after_the_cancel(tmp_path):
    """The sender ends in the same loop tick its send() takes the lock, before any other step of that send runs:
    nothing may reach the daemon after the cancel. The frame that went out before it keeps its own result, the lock
    is free again and the next frame gets its own result."""
    async def go():
        fake, d = await opened(tmp_path)
        writes, at_cancel = [], []
        real_write = d._data_w.write
        d._data_w.write = lambda data: (writes.append(data), real_write(data))[1]
        fake.tx_status_for = lambda frame: 2 if frame.startswith(b"A") else 0   # A: CHANNEL_BUSY, B: OK
        a = asyncio.create_task(d.send(b"A" * 20))

        def cancel():
            at_cancel.append(len(writes))
            a.cancel()
        asyncio.get_running_loop().call_soon(cancel)   # queued behind a's first step, before anything it starts
        await settle()
        assert len(writes) == at_cancel[0]
        with pytest.raises(asyncio.CancelledError):
            await a
        assert await asyncio.wait_for(d.send(b"B" * 20), 3) == "OK"
        assert fake.frames == [b"A" * 20, b"B" * 20]
        d.close()
        await fake.stop()
    run(go())


def test_a_frame_write_that_raises_frees_the_lock(tmp_path):
    async def go():
        fake, d = await opened(tmp_path)
        real_write = d._data_w.write

        def broken(data):
            raise ConnectionResetError("DATA link gone")
        d._data_w.write = broken
        with pytest.raises(ConnectionResetError):
            await d.send(b"A" * 20)
        d._data_w.write = real_write
        assert await asyncio.wait_for(d.send(b"B" * 20), 3) == "OK"
        assert fake.frames == [b"B" * 20]
        d.close()
        await fake.stop()
    run(go())
