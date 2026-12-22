"""A device never has more sessions than its limit, whichever worker opens them."""

# Standard Library
import asyncio
import threading
from types import SimpleNamespace

# Third Party
import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

# Project
from hyperglass.log import log
from hyperglass.state import use_state
from hyperglass.execution import main, sessions
from hyperglass.execution.pool import run_session
from hyperglass.exceptions.public import DeviceBusy, DeviceTimeout
from hyperglass.execution.sessions import slot_key, device_session
from hyperglass.models.config.params import Params
from hyperglass.models.config.devices import Device

PROXY = {
    "address": "192.0.2.9",
    "platform": "linux_ssh",
    "credential": {"username": "lg", "password": "test"},
}


def device(name="r1", **extra):
    return Device(
        **{
            "name": name,
            "address": "192.0.2.1",
            "platform": "frr",
            "credential": {"username": "lg", "password": "test"},
            **extra,
        }
    )


def used(target) -> int:
    return use_state("redis").instance.zcard(slot_key(target))


@pytest.fixture(autouse=True)
def fast_poll(monkeypatch):
    monkeypatch.setattr(sessions, "POLL_INTERVAL", 0.02)


class Sessions:
    """Count the sessions open at the same time."""

    def __init__(self):
        self.open = 0
        self.most = 0

    async def hold(self, target, *, seconds=0.05, wait=5.0):
        """Keep one session open for a while."""
        async with device_session(target, wait=wait):
            self.open += 1
            self.most = max(self.most, self.open)
            await asyncio.sleep(seconds)
            self.open -= 1


@pytest.mark.asyncio
@pytest.mark.parametrize("limit", (1, 2))
async def test_sessions_stay_within_the_limit(limit):
    target, counter = device(max_sessions=limit), Sessions()

    await asyncio.gather(*(counter.hold(target) for _ in range(6)))

    assert counter.most == limit
    assert used(target) == 0


@pytest.mark.asyncio
async def test_no_limit_by_default():
    target, counter = device(), Sessions()

    await asyncio.gather(*(counter.hold(target) for _ in range(6)))

    assert counter.most == 6
    assert use_state("redis").instance.exists(slot_key(target)) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("own,expected", ((None, 1), (3, 3)))
async def test_device_limit_overrides_the_global_one(own, expected):
    use_state("redis").set("params", Params(max_device_sessions=1))
    target, counter = device(max_sessions=own), Sessions()

    await asyncio.gather(*(counter.hold(target) for _ in range(4)))

    assert counter.most == expected


def test_slots_belong_to_the_address():
    """A router has one device entry per VRF."""
    assert slot_key(device("a")) == slot_key(device("b", vrf="CUST"))
    assert slot_key(device("a", address="R1.example")) == slot_key(device(address="r1.EXAMPLE"))
    others = (device(port=2222), device(address="192.0.2.2"), device(proxy=PROXY))
    assert len({slot_key(d) for d in (device("a"), *others)}) == 4


@pytest.mark.asyncio
async def test_busy_device():
    target = device("Paris", max_sessions=1)
    async with device_session(target, wait=1):
        with pytest.raises(DeviceBusy) as error:
            await Sessions().hold(target, wait=0.05)

    assert error.value.status_code == 503
    assert error.value.message == (
        "Paris is busy with other queries. Please try again in a moment."
    )
    assert used(target) == 0


@pytest.mark.asyncio
async def test_slot_is_freed_after_an_error():
    target = device(max_sessions=1)
    with pytest.raises(ValueError):
        async with device_session(target, wait=1):
            raise ValueError

    assert used(target) == 0


@pytest.mark.asyncio
async def test_slot_of_a_dead_worker_expires(monkeypatch):
    """The slot is never freed, so it must stop counting by itself."""
    target = device(max_sessions=1)
    monkeypatch.setattr(sessions, "SLOT_TIMEOUTS", 0)
    monkeypatch.setattr(sessions, "SLOT_MARGIN", 0.2)
    await sessions._take_slot(target, 1, 1)

    with pytest.raises(DeviceBusy):
        await Sessions().hold(target, wait=0.05)
    await Sessions().hold(target, wait=1)


@pytest.mark.asyncio
async def test_slot_follows_a_session_that_outlives_its_query(monkeypatch):
    """The request timeout can't stop a session's thread: the device still has the session."""
    end = threading.Event()

    class Driver:
        async def collect(self):
            return await run_session(end.wait, 10)

    target = device(max_sessions=1)
    query = SimpleNamespace(device=target)
    try:
        with pytest.raises(DeviceTimeout):
            await main._collect(Driver(), query, 0.1)
        assert used(target) == 1
    finally:
        end.set()

    for _ in range(100):
        if used(target) == 0:
            break
        await asyncio.sleep(0.02)
    assert used(target) == 0


@pytest.mark.asyncio
async def test_query_that_waits_reports_a_busy_device():
    """Not a timeout: the device was never contacted."""

    class Driver:
        async def collect(self):
            raise AssertionError("The device must not be contacted")

    target = device(max_sessions=1)
    async with device_session(target, wait=1):
        with pytest.raises(DeviceBusy):
            await main._collect(Driver(), SimpleNamespace(device=target), 0.3)


@pytest.mark.asyncio
async def test_redis_failure_lets_the_query_run(monkeypatch):
    target, lines = device(max_sessions=1), []

    def fail(*args, **kwargs):
        raise RedisConnectionError("down")

    monkeypatch.setattr(use_state("redis").instance, "eval", fail)
    sink = log.add(lines.append, level="WARNING", format="{message}")
    try:
        counter = Sessions()
        await asyncio.gather(*(counter.hold(target) for _ in range(2)))
    finally:
        log.remove(sink)

    assert counter.most == 2
    assert "Device session limit skipped" in "".join(lines)


@pytest.mark.parametrize("value", (0, -1))
def test_limit_must_be_positive(value):
    with pytest.raises(ValueError):
        device(max_sessions=value)
    with pytest.raises(ValueError):
        Params(max_device_sessions=value)
