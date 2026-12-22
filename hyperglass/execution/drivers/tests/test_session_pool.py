"""Blocking device sessions stay off the event loop and off asyncio's default pool."""

# Standard Library
import time
import asyncio
import threading
from types import SimpleNamespace
from contextlib import contextmanager

# Third Party
import httpx
import pytest
from netmiko.exceptions import ReadException

# Project
from hyperglass.execution import main
from hyperglass.execution.pool import MAX_SESSIONS, run_session, session_context
from hyperglass.exceptions.public import RestError, ScrapeError, DeviceTimeout
from hyperglass.execution.drivers import ssh_netmiko
from hyperglass.execution.drivers.http_client import HttpClient


async def _longest_stall(work) -> float:
    """Return the longest time the event loop was blocked while `work` ran."""
    gaps = [0.0]

    async def tick():
        last = time.monotonic()
        while True:
            await asyncio.sleep(0.01)
            gaps.append(time.monotonic() - last)
            last = time.monotonic()

    ticker = asyncio.create_task(tick())
    await asyncio.sleep(0.05)
    await work
    ticker.cancel()
    return max(gaps)


@pytest.mark.asyncio
async def test_hung_sessions_leave_the_default_pool_free():
    """Redis and the health check run in asyncio's default pool."""
    release = threading.Event()
    sessions = [asyncio.create_task(run_session(release.wait, 5)) for _ in range(MAX_SESSIONS)]
    try:
        await asyncio.sleep(0.1)
        assert await asyncio.wait_for(asyncio.to_thread(lambda: "ok"), 1) == "ok"
    finally:
        release.set()
        await asyncio.gather(*sessions)


@pytest.mark.asyncio
async def test_opening_a_proxy_tunnel_does_not_block_the_event_loop():
    stopped = []

    @contextmanager
    def tunnel():
        time.sleep(0.5)
        yield SimpleNamespace(local_bind_host="127.0.0.1", local_bind_port=2222)
        time.sleep(0.5)
        stopped.append(True)

    class Driver:
        def setup_proxy(self):
            return tunnel

        async def collect(self, host, port):
            return (f"{host}:{port}",)

        async def response(self, output):
            return output[0]

    query = SimpleNamespace(device=SimpleNamespace(name="r1", proxy=object()))
    assert await _longest_stall(main._collect(Driver(), query, 5)) < 0.3
    assert stopped == [True]


@pytest.mark.asyncio
async def test_tunnel_that_opens_after_the_timeout_is_closed():
    stopped = threading.Event()

    @contextmanager
    def tunnel():
        time.sleep(0.4)
        try:
            yield
        finally:
            stopped.set()

    class Driver:
        def setup_proxy(self):
            return tunnel

    query = SimpleNamespace(device=SimpleNamespace(name="r1", proxy=None))
    query.device.proxy = SimpleNamespace(address="192.0.2.1")
    with pytest.raises(DeviceTimeout):
        await main._collect(Driver(), query, 0.1)
    assert await asyncio.to_thread(stopped.wait, 3)


@pytest.mark.asyncio
async def test_context_error_reaches_the_caller_and_exits():
    exited = threading.Event()

    @contextmanager
    def manager():
        try:
            yield "value"
        finally:
            exited.set()

    with pytest.raises(KeyError):
        async with session_context(manager()) as value:
            assert value == "value"
            raise KeyError("inside")
    assert await asyncio.to_thread(exited.wait, 3)


@pytest.mark.parametrize("error", (ReadException("pattern"), EOFError(), OSError("reset")))
def test_broken_session_is_a_connection_error(error):
    """Not a bare HTTP 500."""
    assert isinstance(error, ssh_netmiko.SESSION_ERRORS)
    device = SimpleNamespace(name="r1", proxy=None)
    assert ScrapeError(error=error, device=device).level == "danger"


@pytest.mark.asyncio
async def test_refused_http_connection_is_a_connection_error():
    def refuse(request):
        raise httpx.ConnectError("Connection refused", request=request)

    driver = object.__new__(HttpClient)
    driver.device = SimpleNamespace(name="r1", proxy=None)
    driver.query_data = SimpleNamespace(query_target="t", query_location="r1", query_type="q")
    driver.config = SimpleNamespace(query=False, method="GET", path="/")
    driver.client = httpx.AsyncClient(
        transport=httpx.MockTransport(refuse), base_url="http://192.0.2.1"
    )
    with pytest.raises(RestError):
        await driver.collect()
