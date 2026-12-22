"""The device API lists each device's query types with their ids (#812)."""

# Third Party
import pytest

# Project
from hyperglass.models.api import Query
from hyperglass.models.directive import Directive
from hyperglass.exceptions.public import InputInvalid, QueryTypeNotFound
from hyperglass.models.config.devices import Devices

KEYS = {"id", "name", "description", "field_type", "multiple", "options", "variables"}


def _devices() -> Devices:
    return Devices(
        {
            "name": "Router One",
            "address": "192.0.2.1",
            "platform": "frr",
            "group": "Lab",
            "credential": {"username": "test", "password": "test"},
            "attrs": {"source4": "192.0.2.1", "source6": "2001:db8::1"},
        }
    )


def test_device_lists_its_directive_ids():
    device = next(iter(_devices()))
    exported = device.export_api()

    assert {key: exported[key] for key in ("id", "name", "group")} == {
        "id": "router_one",
        "name": "Router One",
        "group": "Lab",
    }
    # The same directives, in the same order, as the UI receives.
    assert [d["id"] for d in exported["directives"]] == device.directive_ids
    assert [d["id"] for d in exported["directives"]] == [
        d.frontend()["id"] for d in device.directives
    ]
    assert exported["directives"]
    for directive in exported["directives"]:
        assert set(directive) == KEYS
        # Every id is one that POST /api/query accepts for this device.
        assert device.has_directives(directive["id"])


def test_devices_export_every_device():
    devices = _devices()
    assert devices.export_api() == [device.export_api() for device in devices]


def test_text_directive_has_no_options():
    directive = Directive(
        id="ping", name="Ping", field={"description": "IP Address"}, rules=[{"condition": "::/0"}]
    )
    assert directive.export_api() == {
        "id": "ping",
        "name": "Ping",
        "description": "IP Address",
        "field_type": "text",
        "multiple": False,
        "options": None,
        "variables": [],
    }


def test_select_directive_exports_options_and_variables():
    directive = Directive(
        id="summary",
        name="BGP Summary",
        field={
            "description": "Address family",
            "options": [{"value": "ipv4", "name": "IPv4"}, {"value": "ipv6", "name": "IPv6"}],
        },
        rules=[{"condition": "*"}],
        variables={
            "instance": {
                "name": "Routing Instance",
                "command": " instance ",
                "required": True,
                "items": [{"value": "party_x"}],
            }
        },
    )
    exported = directive.export_api()

    assert exported["field_type"] == "select"
    assert exported["options"] == [
        {"name": "IPv4", "description": None, "value": "ipv4"},
        {"name": "IPv6", "description": None, "value": "ipv6"},
    ]
    assert exported["variables"] == [
        {
            "id": "instance",
            "name": "Routing Instance",
            "description": None,
            "required": True,
            "type": "select",
            "min": None,
            "max": None,
            "options": [{"name": "party_x", "value": "party_x", "description": None}],
        }
    ]
    # The UI export keeps the same variables.
    assert directive.frontend()["variables"] == exported["variables"]


def test_directive_without_field():
    exported = Directive(id="x", name="X", field=None).export_api()
    assert exported["field_type"] is None
    assert exported["description"] == ""


def test_info_text_is_not_exported(tmp_path):
    info = tmp_path / "info.md"
    info.write_text("Help text")
    directive = Directive(id="x", name="X", field=None, info=info)
    assert directive.frontend()["info"] == "Help text"
    assert "info" not in directive.export_api()


def _frr(name: str, structured: bool) -> dict:
    return {
        "name": name,
        "address": "192.0.2.1",
        "platform": "frr",
        "structured_output": structured,
        "credential": {"username": "test", "password": "test"},
        "attrs": {"source4": "192.0.2.1", "source6": "2001:db8::1"},
    }


def test_listed_ids_are_the_query_types_a_query_accepts(seeded_state):
    """Each listed id selects that directive in a query to its device (#812)."""
    state = seeded_state(_frr("structured", True), _frr("text", False))

    listed = {d.id: [x["id"] for x in d.export_api()["directives"]] for d in state.devices}
    # A structured device offers the table form of a built-in query, a text device the
    # plain form, so a client has to read the id from the device it queries.
    assert "__hyperglass_frr_bgp_route_table__" in listed["structured"]
    assert "__hyperglass_frr_bgp_route__" not in listed["structured"]
    assert "__hyperglass_frr_bgp_route__" in listed["text"]

    built = 0
    for location, ids in listed.items():
        for query_type in ids:
            try:
                query = Query(
                    queryLocation=location, queryTarget="192.0.2.0/24", queryType=query_type
                )
            except QueryTypeNotFound:
                pytest.fail(f"{location} lists {query_type}, but a query rejects it")
            except InputInvalid:
                # The target suits only some query types; the type itself was accepted.
                continue
            # Selected directly, not by the name fallback for another device's id.
            assert query.query_type == query_type
            assert query.directive.id == query_type
            built += 1
    # BGP route, ping and traceroute take an IP target, on both devices.
    assert built == 6
