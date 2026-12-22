"""A member's side: registration, signs of life and catalogue."""

# Standard Library
import stat
import asyncio
from types import SimpleNamespace

# Third Party
import httpx
import pytest

# Project
from hyperglass.log import log
from hyperglass.models.ui import UIDevices
from hyperglass.members.member import (
    HeartbeatSender,
    read_key,
    heartbeat_task,
    reference_device,
)
from hyperglass.members.periodic import Periodic
from hyperglass.exceptions.private import ConfigError
from hyperglass.models.config.members import Portal

# Local
from .conftest import AUTH, TOKEN

DEVICE = {
    "name": "Paris 1",
    "address": "192.0.2.1",
    "platform": "frr",
    "credential": {"username": "secret-user", "password": "secret-password"},
    "attrs": {"source4": "192.0.2.1", "source6": "2001:db8::1"},
}


@pytest.fixture
def config(tmp_path):
    return Portal(
        url="https://portal.example/lg/", token=TOKEN, name="RMP", key_file=tmp_path / "key"
    )


@pytest.fixture
def messages():
    records = []
    sink = log.add(lambda m: records.append((m.record["level"].name, m.record["message"])))
    yield records
    log.remove(sink)


def answer(**values):
    return lambda _: httpx.Response(200, json={"status": "registered", "keepalive": 5, **values})


def test_key_is_created_once(tmp_path):
    path = tmp_path / "key"
    key = read_key(path)
    assert len(key) == 43
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert read_key(path) == key
    path.write_text("")
    with pytest.raises(ValueError, match="member key"):
        read_key(path)


def test_sign_of_life(config, peer):
    peer.reply = answer()
    task = heartbeat_task(config, port=8001)
    asyncio.run(task.run())
    request = peer.requests[-1]
    assert str(request.url) == "https://portal.example/lg/api/members/heartbeat"
    assert request.headers["authorization"] == f"Bearer {TOKEN}"
    assert (peer.body["id"], peer.body["name"], peer.body["port"]) == ("rmp", "RMP", 8001)
    # The portal sets the pace.
    assert task.interval == 5


def test_only_changes_are_logged(config, peer, messages):
    def unreachable(_):
        raise httpx.ConnectError("refused")

    async def run():
        sender = HeartbeatSender(config, port=8001)
        for reply in (unreachable, unreachable, answer(), answer(), unreachable):
            peer.reply = reply
            await sender.send()

    asyncio.run(run())
    shown = [message for level, message in messages if level in ("INFO", "ERROR")]
    assert shown == [
        "Created this member's key",
        "Portal is unreachable",
        "Registered with the portal",
        "Portal is unreachable",
    ]


@pytest.mark.parametrize(
    "reply",
    [
        lambda _: httpx.Response(409, json={"output": "taken"}),
        lambda _: httpx.Response(302, headers={"location": "https://elsewhere.example"}),
        lambda _: httpx.Response(200, text="<html>"),
        lambda _: httpx.Response(502, text="<html>"),
    ],
)
def test_a_bad_answer_does_not_stop_the_member(config, peer, messages, reply):
    peer.reply = reply
    asyncio.run(HeartbeatSender(config, port=8001).send())
    assert messages[-1][0] == "ERROR"
    # A redirect isn't followed: the token would go with it.
    assert len(peer.requests) == 1


def test_catalogue(make_app):
    with make_app(DEVICE, portal={"url": "https://portal.example", "token": TOKEN}) as client:
        assert client.get("/api/portal/catalogue").status_code == 401
        response = client.get("/api/portal/catalogue", headers=AUTH)
        assert response.status_code == 200
        [group] = response.json()["devices"]
        assert group["locations"][0]["id"] == "paris_1"
        # No more than the web page shows.
        assert "secret" not in response.text
        assert "192.0.2.1" not in response.text
        same = client.get(
            "/api/portal/catalogue", headers={**AUTH, "If-None-Match": response.headers["etag"]}
        )
        assert (same.status_code, same.content) == (304, b"")
        # A member isn't a portal.
        assert client.get("/api/members").status_code == 404


def test_periodic_runs_in_one_worker():
    runs = []

    async def run():
        runs.append(1)

    async def ticks():
        workers = [Periodic("test", 10, run) for _ in range(3)]
        await asyncio.gather(*(worker.tick() for worker in workers))

    asyncio.run(ticks())
    assert len(runs) == 1


def test_periodic_survives_an_error(messages):
    async def run():
        raise RuntimeError("boom")

    asyncio.run(Periodic("test", 10, run).tick())
    assert ("ERROR", "Periodic task failed") in messages


@pytest.mark.parametrize(
    ("reference", "expected"), [(None, None), ("Paris 1", "paris_1"), ("paris_1", "paris_1")]
)
def test_reference_device(config, reference, expected):
    params = SimpleNamespace(portal=config.model_copy(update={"reference": reference}))
    devices = [UIDevices(locations=[{"id": "paris_1", "name": "Paris 1"}])]
    assert reference_device(params, devices) == expected
    assert reference_device(SimpleNamespace(portal=None), devices) is None


def test_reference_device_must_exist(config):
    params = SimpleNamespace(portal=config.model_copy(update={"reference": "Lyon"}))
    with pytest.raises(ConfigError, match="no device is named 'Lyon'"):
        reference_device(params, [])
