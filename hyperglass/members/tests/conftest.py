"""Fixtures for the portal and its members."""

# Standard Library
import json

# Third Party
import httpx
import pytest
from litestar.testing import TestClient

# Project
from hyperglass.settings import Settings
from hyperglass.members.registry import Registry
from hyperglass.models.api.members import Catalogue, Heartbeat
from hyperglass.models.config.members import Members

TOKEN = "test-token-0123456789"  # noqa: S105
KEY = "k" * 43
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def beat(**values):
    """Build a member's sign of life, as sent."""
    return {"id": "rmp", "name": "RMP", "key": KEY, "version": "3.0.0", "port": 8001, **values}


def catalogue(**values):
    """Build a member's catalogue, as sent."""
    directive = {
        "id": "bgp_route",
        "name": "BGP Route",
        "fieldType": "text",
        "groups": [],
        "description": "Prefix",
        "info": None,
        "retain": True,
    }
    location = {"id": "paris", "name": "Paris", "group": "FR", "directives": [directive]}
    return {
        "organization": "Socle RMP",
        "primaryAsn": "65000",
        "devices": [{"group": "FR", "locations": [location]}],
        "logos": {"light": {"mediaType": "image/svg+xml", "data": "PHN2Zy8+"}},
        **values,
    }


@pytest.fixture
def config(tmp_path):
    return Members(enable=True, token=TOKEN, database=tmp_path / "members.db")


@pytest.fixture
def registry(config):
    registry = Registry(config)
    registry.create()
    registry.started = 0
    return registry


@pytest.fixture
def clock(monkeypatch):
    """Control the time the registry reads."""

    class Clock:
        now = 1_000_000.0

    monkeypatch.setattr("hyperglass.members.registry.time.time", lambda: Clock.now)
    return Clock


@pytest.fixture
def joined(registry):
    """Register an available member."""

    def join(**values):
        data = Heartbeat(**beat(**values))
        registry.register(data, f"http://{data.id}.example:8001")
        registry.reached(data.id, catalogue=Catalogue(**catalogue()), etag='"1"')
        return registry.get(data.id)

    return join


class Peer:
    """Stands in for the network: records requests, and answers with `reply`."""

    def __init__(self):
        self.requests = []
        self.reply = lambda request: httpx.Response(200, json=catalogue(), headers={"ETag": '"1"'})

    def __call__(self, request):
        """Answer a request."""
        self.requests.append(request)
        return self.reply(request)

    def client(self, config, **_):
        """Replace `create_client`."""
        return httpx.AsyncClient(transport=httpx.MockTransport(self))

    @property
    def body(self):
        """Body of the last request."""
        return json.loads(self.requests[-1].content)


@pytest.fixture
def peer(monkeypatch):
    peer = Peer()
    monkeypatch.setattr("hyperglass.members.portal.create_client", peer.client)
    monkeypatch.setattr("hyperglass.members.member.create_client", peer.client)
    return peer


@pytest.fixture
def make_app(monkeypatch, seeded_state):
    """Create the application with a configuration."""
    monkeypatch.setattr(Settings, "disable_ui", True)

    def make(*devices, **params):
        state = seeded_state(*devices, params=params)
        # Project
        from hyperglass.api import create_app
        from hyperglass.state import recovery

        for key in recovery.REQUIRED_KEYS:
            if state.cache.get(key) is None:
                state.cache.set(key, None)
        monkeypatch.setattr(recovery, "ensure_state", lambda *_, **__: None, raising=False)
        return TestClient(create_app())

    return make


@pytest.fixture
def portal(make_app, config, registry, peer, monkeypatch):
    """Run a portal that shares `registry`'s database."""
    values = {"enable": True, "token": TOKEN, "database": config.database}
    monkeypatch.setattr("hyperglass.api.members.client_address", lambda *_: "192.0.2.9")
    with make_app(members=values) as client:
        client.app.state.portal.registry.started = 0
        yield client
