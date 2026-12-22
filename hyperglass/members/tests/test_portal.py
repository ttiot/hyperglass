"""The portal's side: checks, relay, API and metrics."""

# Standard Library
import asyncio

# Third Party
import httpx
import pytest

# Project
from hyperglass.members.portal import PortalService
from hyperglass.models.api.members import Catalogue

# Local
from .conftest import AUTH, TOKEN, beat, catalogue

QUERY = {"queryLocation": "paris", "queryTarget": "192.0.2.0/24", "queryType": "bgp_route"}


def test_heartbeat_registers_and_checks_at_once(portal, registry, peer):
    response = portal.post("/api/members/heartbeat", headers=AUTH, json=beat())
    assert response.json() == {"status": "registered", "keepalive": 30}
    assert str(peer.requests[0].url) == "http://192.0.2.9:8001/api/portal/catalogue"
    assert peer.requests[0].headers["authorization"] == f"Bearer {TOKEN}"
    assert registry.state(registry.get("rmp")) == "up"


def test_heartbeat_with_an_address(portal, registry):
    portal.post("/api/members/heartbeat", headers=AUTH, json=beat(address="https://rmp.example/lg"))
    assert registry.get("rmp").url == "https://rmp.example/lg"


@pytest.mark.parametrize(
    "headers", [{}, {"Authorization": "Bearer nope"}, {"Authorization": TOKEN}]
)
def test_heartbeat_needs_the_token(portal, registry, headers):
    assert portal.post("/api/members/heartbeat", headers=headers, json=beat()).status_code == 401
    assert registry.all() == []


def test_heartbeat_refusals(portal, registry):
    portal.post("/api/members/heartbeat", headers=AUTH, json=beat())
    taken = portal.post("/api/members/heartbeat", headers=AUTH, json=beat(key="z" * 43))
    assert taken.status_code == 409
    registry.block("rmp")
    assert portal.post("/api/members/heartbeat", headers=AUTH, json=beat()).status_code == 403
    bad = portal.post("/api/members/heartbeat", headers=AUTH, json=beat(id="../x"))
    assert bad.status_code in (400, 422)


def test_a_newer_member_can_register(portal):
    response = portal.post("/api/members/heartbeat", headers=AUTH, json=beat(new_field=1))
    assert response.status_code == 200


@pytest.mark.parametrize(
    ("reply", "error"),
    [
        (lambda _: httpx.Response(401), "HTTP 401"),
        (lambda _: httpx.Response(302, headers={"location": "http://x"}), "HTTP 302"),
        (lambda _: httpx.Response(200, text="<html>"), "invalid catalogue"),
        (lambda _: httpx.Response(200, json={"devices": 1}), "invalid catalogue"),
    ],
)
def test_check_failures(config, joined, registry, peer, reply, error):
    peer.reply = reply
    asyncio.run(PortalService(config).check(joined()))
    member = registry.get("rmp")
    assert registry.state(member) == "degraded"
    assert error in member.error
    # What it offered stays shown.
    assert registry.catalogue("rmp") is not None


def test_one_lost_connection_is_not_an_outage(config, joined, registry, peer):
    def lost(_):
        if len(peer.requests) == 1:
            raise httpx.ReadError("closed")
        return httpx.Response(304)

    peer.reply = lost
    asyncio.run(PortalService(config).check(joined()))
    assert registry.state(registry.get("rmp")) == "up"

    def unreachable(_):
        raise httpx.ConnectError("refused")

    peer.reply = unreachable
    asyncio.run(PortalService(config).check(registry.get("rmp")))
    assert registry.get("rmp").error == "refused"


def test_an_unchanged_catalogue_is_not_sent_again(config, joined, registry, peer):
    peer.reply = lambda _: httpx.Response(304)
    asyncio.run(PortalService(config).check(joined()))
    assert peer.requests[0].headers["if-none-match"] == '"1"'
    assert registry.state(registry.get("rmp")) == "up"


def test_sweep_checks_only_members_that_are_there(config, joined, registry, peer):
    for name in ("rmp", "crs", "ocp"):
        joined(id=name, name=name)
    registry.block("crs")
    with registry._connect() as db:
        db.execute("UPDATE members SET last_seen = 0 WHERE id = 'ocp'")
    service = PortalService(config)
    service.registry.started = 0
    asyncio.run(service.sweep())
    assert [request.url.host for request in peer.requests] == ["rmp.example"]
    assert registry.state(registry.get("ocp")) == "down"


def test_list(portal, joined, registry):
    joined()
    joined(id="crs", name="CRS", maintenance="Upgrade")
    joined(id="ocp", name="OCP")
    registry.block("ocp")
    response = portal.get("/api/members")
    assert response.headers["cache-control"] == "no-store"
    crs, rmp = response.json()["members"]
    assert (crs["state"], crs["maintenance"]) == ("maintenance", "Upgrade")
    assert (rmp["state"], rmp["primaryAsn"], rmp["logos"]) == ("up", "65000", ["light"])
    [group] = rmp["devices"]
    [location] = group["locations"]
    assert group["group"] == "RMP / FR"
    assert location["id"] == "rmp:paris"
    assert location["member"] == {"id": "rmp", "name": "RMP", "available": True}
    assert crs["devices"][0]["locations"][0]["member"]["available"] is False


def test_reference(portal, joined, registry):
    joined()
    assert portal.get("/api/members").json()["members"][0]["reference"] is None
    registry.reached("rmp", catalogue=Catalogue(**catalogue(reference="paris")), etag='"2"')
    assert portal.get("/api/members").json()["members"][0]["reference"] == "rmp:paris"


def test_declared_prefixes(portal, joined, registry):
    joined()
    data = catalogue(prefixes=["10.0.0.0/8", "2001:db8::/32"], probe="10.0.0.1")
    registry.reached("rmp", catalogue=Catalogue(**data), etag='"2"')
    [member] = portal.get("/api/members").json()["members"]
    assert member["prefixes"] == ["10.0.0.0/8", "2001:db8::/32"]
    assert member["probe"] == "10.0.0.1"


def test_logo(portal, joined):
    joined()
    response = portal.get("/api/members/rmp/logo/light")
    assert (response.content, response.headers["content-type"]) == (b"<svg/>", "image/svg+xml")
    assert "sandbox" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff"
    assert portal.get("/api/members/rmp/logo/dark").status_code == 404
    assert portal.get("/api/members/nope/logo/light").status_code == 404


def test_relay(portal, joined, peer):
    joined()
    peer.reply = lambda _: httpx.Response(200, json={"output": "ok", "id": "x"})
    response = portal.post("/api/members/rmp/query", json={**QUERY, "force": True})
    assert (response.status_code, response.json()) == (200, {"output": "ok", "id": "x"})
    request = peer.requests[-1]
    assert str(request.url) == "http://rmp.example:8001/api/query"
    assert peer.body == {**QUERY, "queryVariables": {}, "force": True}
    assert "x-forwarded-for" in request.headers
    # The token is for the portal's own requests, not for a visitor's.
    assert "authorization" not in request.headers


def test_relay_keeps_the_members_refusal(portal, joined, peer):
    joined()
    peer.reply = lambda _: httpx.Response(
        429, json={"output": "Slow down", "level": "warning"}, headers={"Retry-After": "7"}
    )
    response = portal.post("/api/members/rmp/query", json=QUERY)
    assert (response.status_code, response.headers["retry-after"]) == (429, "7")
    assert response.json()["output"] == "Slow down"


@pytest.mark.parametrize(
    ("error", "status", "text"),
    [
        (httpx.ConnectError("refused"), 503, "RMP is not available"),
        (httpx.ReadTimeout("slow"), 504, "timed out"),
    ],
)
def test_relay_failures(portal, joined, peer, error, status, text):
    joined()

    def fail(_):
        raise error

    peer.reply = fail
    response = portal.post("/api/members/rmp/query", json=QUERY)
    assert response.status_code == status
    assert text in response.json()["output"]


def test_relay_refuses_an_answer_that_is_not_json(portal, joined, peer):
    joined()
    peer.reply = lambda _: httpx.Response(502, text="<html>Bad gateway</html>")
    response = portal.post("/api/members/rmp/query", json=QUERY)
    assert response.status_code == 503
    assert "html" not in response.text


def test_relay_only_to_available_members_and_known_devices(portal, joined, registry, peer):
    joined(maintenance="Upgrade")
    assert portal.post("/api/members/rmp/query", json=QUERY).status_code == 503
    joined()
    unknown = {**QUERY, "queryLocation": "lyon"}
    assert portal.post("/api/members/rmp/query", json=unknown).status_code == 404
    registry.block("rmp")
    assert portal.post("/api/members/rmp/query", json=QUERY).status_code == 404
    assert portal.post("/api/members/nope/query", json=QUERY).status_code == 404
    assert peer.requests == []


def test_portal_limits_queries(make_app, config, joined, peer):
    joined()
    peer.reply = lambda _: httpx.Response(200, json={"output": "ok"})
    members = {"enable": True, "token": TOKEN, "database": config.database}
    limit = {"enable": True, "client_limit": 1}
    with make_app(members=members, query_limit=limit) as client:
        codes = [client.post("/api/members/rmp/query", json=QUERY).status_code for _ in range(2)]
    assert codes == [200, 429]


def test_enrichment(portal, joined, peer):
    joined()
    peer.reply = lambda _: httpx.Response(200, json={"status": "complete"})
    query_id = f"hyperglass.query.{'a' * 64}"
    response = portal.get(f"/api/members/rmp/query/{query_id}/enrichment")
    assert response.json() == {"status": "complete"}
    assert str(peer.requests[-1].url).endswith(f"/api/query/{query_id}/enrichment")
    bad = portal.get("/api/members/rmp/query/..%2Finfo/enrichment")
    assert bad.status_code == 404 or bad.json() == {"status": "not_found"}
    assert len(peer.requests) == 1


def test_metrics(make_app, config, joined, registry):
    joined()
    joined(id="crs", name="CRS", maintenance="Upgrade")
    members = {"enable": True, "token": TOKEN, "database": config.database}
    with make_app(members=members, metrics={"enable": True}) as client:
        text = client.get("/metrics").text
        assert 'hyperglass_member_up{member="rmp"} 1.0' in text
        assert 'hyperglass_member_up{member="crs"} 0.0' in text
        assert 'state="maintenance"' in text
        assert "hyperglass_build_info" in text
        registry.remove("crs")
        assert 'member="crs"' not in client.get("/metrics").text


def test_a_portal_needs_no_device(monkeypatch):
    # Project
    from hyperglass.configuration import validate
    from hyperglass.exceptions.private import ConfigError

    monkeypatch.setattr(validate, "load_config", lambda *_, **__: {})
    assert list(validate.init_devices(required=False)) == []
    with pytest.raises(ConfigError):
        validate.init_devices()


def test_catalogue_ignores_what_it_does_not_know(config, joined, registry, peer):
    data = catalogue(new=1)
    data["devices"][0]["locations"][0]["new"] = 1
    data["devices"][0]["locations"][0]["directives"][0]["new"] = 1
    peer.reply = lambda _: httpx.Response(200, json=data)
    asyncio.run(PortalService(config).check(joined()))
    assert registry.get("rmp").error is None
