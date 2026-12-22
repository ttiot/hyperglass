"""Limit the sessions open on one device at once, across all workers.

Each session holds a slot: a member of a Redis sorted set named after the device's address,
scored with the time it expires. A query that finds no free slot waits for one.

A slot follows the device session, not the request. A Netmiko session runs in a thread that
the request timeout cannot stop, so its slot is freed when the thread ends.
"""

# Standard Library
import time
import random
import typing as t
import asyncio
import hashlib
import threading
from uuid import uuid4
from contextlib import asynccontextmanager
from contextvars import ContextVar

# Third Party
from redis.exceptions import RedisError

# Project
from hyperglass.log import log
from hyperglass.state import use_state
from hyperglass.exceptions.public import DeviceBusy

if t.TYPE_CHECKING:
    # Standard Library
    from concurrent.futures import Future

    # Project
    from hyperglass.models.config.devices import Device

# Seconds between two attempts to take a slot, shortened at random so waiting queries spread out.
POLL_INTERVAL = 0.25

# A slot outlives the longest usual session, so it only expires when its worker died: up to
# half the request timeout to connect, then a full one to read a command's output.
SLOT_TIMEOUTS = 2
SLOT_MARGIN = 30

# Redis's own clock, because the workers of several hosts may share it.
_TAKE = """
local time = redis.call('TIME')
local now = time[1] * 1000 + math.floor(time[2] / 1000)
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now)
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[2]) then
    return 0
end
redis.call('ZADD', KEYS[1], now + ARGV[3], ARGV[1])
redis.call('PEXPIRE', KEYS[1], ARGV[3])
return 1
"""


class SessionSlot:
    """A slot in use by a query and by the session threads it started."""

    def __init__(self, free: t.Callable[[], None]) -> None:
        """Start with one user, the query itself."""
        self._free = free
        self._users = 1
        self._lock = threading.Lock()

    def track(self, future: "Future") -> None:
        """Keep the slot until a session thread ends."""
        with self._lock:
            self._users += 1
        future.add_done_callback(lambda _: self.leave())

    def leave(self) -> None:
        """Free the slot when its last user leaves."""
        with self._lock:
            self._users -= 1
            last = self._users == 0
        if last:
            self._free()


# The slot of the query that runs in this task, for `pool.run_session` to track its threads.
current_slot: ContextVar[t.Optional[SessionSlot]] = ContextVar("session_slot", default=None)


def session_limit(device: "Device") -> t.Optional[int]:
    """Return the most sessions the device accepts at once, or `None` for no limit."""
    limit = getattr(device, "max_sessions", None)
    return use_state("params").max_device_sessions if limit is None else limit


def slot_key(device: "Device") -> str:
    """Return the Redis key of the device's slots.

    Named after the address rather than the device: a router has one entry per VRF, and they
    all open sessions on it. The proxy is part of it, as two networks behind different proxies
    can use the same private addresses.
    """
    proxy = f"{device.proxy._target}:{device.proxy.port}" if device.proxy is not None else ""
    name = f"{proxy}|{device._target}:{device.port}".lower()
    return use_state("redis").key(("sessions", hashlib.sha256(name.encode()).hexdigest()))


async def _take_slot(device: "Device", limit: int, wait: float) -> SessionSlot:
    """Wait at most `wait` seconds for a free slot, and take it."""
    instance = use_state("redis").instance
    key, token = slot_key(device), uuid4().hex
    seconds = SLOT_TIMEOUTS * use_state("params").request_timeout + SLOT_MARGIN
    lifetime = int(seconds * 1000)

    def free() -> None:
        try:
            instance.zrem(key, token)
        except RedisError as error:
            log.bind(device=device.name, error=str(error)).error(
                "Failed to free a device session slot, which stays in use until it expires"
            )

    started = time.monotonic()
    waiting = False
    # Not in a thread: a query cancelled while it takes a slot could not free it.
    while not instance.eval(_TAKE, 1, key, token, limit, lifetime):
        if not waiting:
            waiting = True
            log.bind(device=device.name, limit=limit).debug("Waiting for a device session slot")
        if time.monotonic() - started >= wait:
            log.bind(device=device.name, limit=limit, waited=round(wait, 1)).warning(
                "Every session slot of the device stayed in use"
            )
            raise DeviceBusy(device=device)
        await asyncio.sleep(POLL_INTERVAL * random.uniform(0.5, 1))  # noqa: S311 (jitter)
    return SessionSlot(free)


@asynccontextmanager
async def device_session(device: "Device", *, wait: float) -> t.AsyncIterator[None]:
    """Hold one of the device's session slots, if it has a limit.

    Raises `DeviceBusy` when none is free within `wait` seconds. When Redis fails, the query
    runs without a slot: the limit must not add an outage of its own.
    """
    limit = session_limit(device)
    slot = None
    if limit is not None:
        try:
            slot = await _take_slot(device, limit, wait)
        except RedisError as error:
            log.bind(device=device.name, error=str(error)).warning(
                "Device session limit skipped: Redis failed"
            )
    if slot is None:
        yield
        return
    token = current_slot.set(slot)
    try:
        yield
    finally:
        current_slot.reset(token)
        slot.leave()
