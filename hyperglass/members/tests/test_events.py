"""What happened to the members, and the webhook that tells it."""

# Standard Library
import asyncio

# Third Party
import httpx
import pytest

# Project
from hyperglass.members.events import send_events, format_event
from hyperglass.members.registry import MAX_STORED_EVENTS, Event, Registry
from hyperglass.models.api.members import Heartbeat
from hyperglass.models.config.logging import Http

# Local
from .conftest import beat


def kinds(registry):
    return [event.kind for event in reversed(registry.events(50))]


def test_life_of_a_member(joined, registry, clock):
    joined()
    clock.now += 1000
    registry.expire()
    joined(maintenance="Upgrade")
    joined(maintenance="Upgrade")
    joined()
    registry.unreachable("rmp", "refused")
    registry.unreachable("rmp", "timeout")
    registry.reached("rmp")
    registry.reached("rmp")
    clock.now += 1000
    registry.expire()
    clock.now += registry.config.remove_after + 1
    registry.expire()
    assert kinds(registry) == [
        "registered",
        "down",
        "back",
        "maintenance",
        "maintenance_ended",
        "unreachable",
        "reachable",
        "down",
        "removed",
    ]


def test_decisions_of_an_administrator(joined, registry):
    joined()
    assert registry.block("rmp") and registry.unblock("rmp") and registry.remove("rmp")
    assert not registry.remove("rmp")
    assert kinds(registry) == ["registered", "blocked", "unblocked", "removed"]


def test_old_events_are_dropped(joined, registry):
    joined()
    with registry._connect() as db:
        for _ in range(MAX_STORED_EVENTS + 5):
            registry._record(db, "rmp", "RMP", "down")
    events = registry.events(MAX_STORED_EVENTS * 2)
    assert len(events) == MAX_STORED_EVENTS
    assert {event.kind for event in events} == {"down"}


def test_visitors_see_no_decision_nor_detail(portal, joined, registry):
    joined()
    joined(id="crs", name="CRS")
    registry.unreachable("rmp", "http://10.0.0.1 refused")
    registry.block("crs")
    response = portal.get("/api/members")
    assert [(e["name"], e["kind"]) for e in response.json()["events"]] == [
        ("RMP", "unreachable"),
        ("RMP", "registered"),
    ]
    assert "refused" not in response.text


@pytest.fixture
def hook(monkeypatch):
    """Record what a webhook gets. `status` is its answer."""

    class Hook:
        status = 200
        bodies = []

    def answer(request):
        Hook.bodies.append(request.content)
        return httpx.Response(Hook.status, json={})

    client = httpx.AsyncClient
    monkeypatch.setattr(
        "hyperglass.external._base.httpx.AsyncClient",
        lambda **options: client(
            base_url=options["base_url"], transport=httpx.MockTransport(answer)
        ),
    )
    Hook.bodies = []
    return Hook


def test_webhook_delivers_once_and_retries(config, hook):
    http = Http(host="https://hooks.example/portal")
    registry = Registry(config.model_copy(update={"webhook": http}))
    registry.create()
    registry.register(Heartbeat(**beat()), "http://rmp.example")
    hook.status = 500
    asyncio.run(send_events(registry, http))
    assert len(registry.unsent()) == 1
    hook.status = 200
    asyncio.run(send_events(registry, http))
    asyncio.run(send_events(registry, http))
    assert len(hook.bodies) == 2
    assert b'"registered"' in hook.bodies[-1]
    assert registry.unsent() == []


def test_a_new_webhook_gets_no_old_event(joined, registry):
    joined()
    assert registry.unsent() == []


def test_formats():
    event = Event(id=1, at=0, member="rmp", name="RMP", kind="maintenance", detail="<!channel>")
    assert format_event(event, "slack") == {"text": "RMP is in maintenance: &lt;!channel&gt;"}
    [card] = format_event(event, "msteams")["attachments"]
    assert card["content"]["body"][0]["text"] == "RMP is in maintenance: <!channel>"
    generic = format_event(event, "generic")
    assert (generic["event"], generic["timestamp"]) == ("maintenance", "1970-01-01T00:00:00+00:00")
