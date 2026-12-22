"""Identical queries sent at the same time to `/api/query` run once."""

# Standard Library
import asyncio

# Third Party
import httpx
import pytest
from litestar import Litestar

# Project
from hyperglass.state import use_state
from hyperglass.exceptions import HyperglassError
from hyperglass.exceptions.public import DeviceBusy, DeviceTimeout, ResponseEmpty
from hyperglass.models.config.params import Params
from hyperglass.util.tests.test_query_refresh import (  # noqa: F401
    body,
    device,
    age_entry,
    cache_key,
)


@pytest.fixture
def send(device, monkeypatch):  # noqa: F811
    """Send queries together and return their responses."""
    # Project
    from hyperglass.api import shared_run
    from hyperglass.api.routes import query
    from hyperglass.api.error_handlers import app_handler, default_handler

    monkeypatch.setattr(shared_run, "POLL_INTERVAL", 0.02)
    app = Litestar(
        [query], exception_handlers={HyperglassError: app_handler, Exception: default_handler}
    )

    async def _send(*bodies):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await asyncio.gather(*(client.post("/api/query", json=b) for b in bodies))

    return _send


def leftovers():
    instance = use_state().redis.instance
    return [*instance.scan_iter("*.run")]


@pytest.mark.asyncio
async def test_identical_queries_run_once(send, device):  # noqa: F811
    device.delay = 0.2

    responses = await send(*[body()] * 5)

    assert device.calls == 1
    results = [r.json() for r in responses]
    assert {r["output"] for r in results} == {"output 1"}
    assert sorted(r["cached"] for r in results) == [False, True, True, True, True]
    assert leftovers() == []


@pytest.mark.asyncio
async def test_different_queries_run_apart(send, device):  # noqa: F811
    device.delay = 0.1

    await send(body("192.0.2.0/24"), body("198.51.100.0/24"))

    assert device.calls == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "make",
    (
        lambda d: DeviceTimeout(error=TimeoutError("slow"), device=d),
        lambda d: DeviceBusy(device=d),
    ),
)
async def test_waiting_queries_get_the_error(send, device, make):  # noqa: F811
    device.delay = 0.2
    device.error = make(use_state("devices")[0])

    responses = await send(*[body()] * 4)

    assert device.calls == 1
    assert len({r.text for r in responses}) == 1
    assert {r.status_code for r in responses} == {device.error.status_code}
    assert responses[0].json()["output"] == device.error.message
    assert leftovers() == []

    # Errors are not cached: a query sent later runs.
    device.error = None
    (later,) = await send(body())
    assert later.json()["output"] == "output 2"


@pytest.mark.asyncio
async def test_unexpected_error_is_not_shared(send, device):  # noqa: F811
    device.delay = 0.05
    device.error = RuntimeError("bug")

    responses = await send(*[body()] * 2)

    assert device.calls == 2
    assert [r.status_code for r in responses] == [500, 500]
    assert leftovers() == []


@pytest.mark.asyncio
async def test_query_takes_over_from_a_dead_worker(send, device):  # noqa: F811
    redis = use_state().redis
    redis.instance.set(redis.key(f"{cache_key()}.run"), "dead", px=200)

    (response,) = await send(body())

    assert device.calls == 1
    assert response.json()["cached"] is False
    assert leftovers() == []


@pytest.mark.asyncio
async def test_waiting_is_part_of_the_request_timeout(send, device):  # noqa: F811
    use_state().redis.set("params", Params(request_timeout=2))
    redis = use_state().redis
    redis.instance.set(redis.key(f"{cache_key()}.run"), "dead", px=500)
    # Alone, this run would fit in the timeout. After the wait, it does not.
    device.delay = 0.8

    started = asyncio.get_running_loop().time()
    (response,) = await send(body())

    assert asyncio.get_running_loop().time() - started < 1.25
    assert response.json()["output"].startswith("Request timed out")
    assert leftovers() == []


@pytest.mark.asyncio
async def test_wait_that_never_ends_times_out(send, device):  # noqa: F811
    use_state().redis.set("params", Params(request_timeout=2))
    redis = use_state().redis
    lease = redis.key(f"{cache_key()}.run")
    redis.instance.set(lease, "other", ex=60)

    (response,) = await send(body())

    assert device.calls == 0
    assert response.json()["output"].startswith("Request timed out")
    # The lease of the other request stays.
    assert redis.instance.get(lease) == b"other"


@pytest.mark.asyncio
async def test_forced_run_does_not_wait(send, device):  # noqa: F811
    """A forced query of a cached result has its own lease."""
    await send(body())
    age_entry(cache_key(), 60)

    (forced,) = await send(body(force=True))

    assert device.calls == 2
    assert forced.json()["cached"] is False


@pytest.mark.asyncio
async def test_without_a_cache_timeout_queries_run_together(send, device):  # noqa: F811
    use_state().redis.set("params", Params(cache={"timeout": 0}))
    device.delay = 0.1

    started = asyncio.get_running_loop().time()
    await send(*[body()] * 4)

    assert device.calls == 4
    assert asyncio.get_running_loop().time() - started < 0.35


def test_every_public_error_can_be_shared():
    """The error is stored without its constructor's arguments."""
    # Project
    from hyperglass.api.shared_run import SharedRun

    run = SharedRun(use_state("redis"), "hyperglass.query.x", Params())

    class Query:
        query_type = "ping"
        query_target = "192.0.2.1"

    original = ResponseEmpty(query=Query())
    assert run._lead()
    token = run.token
    run.__exit__(type(original), original, None)

    with pytest.raises(ResponseEmpty) as raised:
        run._raise_failure(token)
    assert raised.value.message == original.message
    assert raised.value.level == original.level
    assert sorted(raised.value.keywords) == sorted(original.keywords)
