"""Optional directive variables with fixed choices (#52)."""

# Standard Library
import typing as t
from types import SimpleNamespace

# Third Party
import pytest

# Project
from hyperglass.models.api import Query
from hyperglass.models.directive import Directive
from hyperglass.exceptions.public import InputInvalid
from hyperglass.exceptions.private import ConfigError, InputValidationError
from hyperglass.models.config.devices import Device

# Local
from .._construct import Construct
from .test_construct import state  # noqa: F401

VARIABLES = {
    "instance": {
        "name": "Routing Instance",
        "command": " instance ",
        "items": [{"name": "Internet", "value": "inet"}, {"name": "VPN", "value": "vpn 1"}],
    },
    "group": {"command": " group ", "items": [{"name": "party_x"}]},
}


@pytest.fixture
def devices():
    return [
        {
            "name": platform,
            "address": "127.0.0.1",
            "credential": {"username": "", "password": ""},
            "platform": platform,
            "directives": ["bgp_summary"],
        }
        for platform in ("juniper", "frr")
    ]


@pytest.fixture
def directives():
    return [
        {
            "bgp_summary": {
                "name": "BGP Summary",
                "field": None,
                "rules": [{"condition": None, "command": "show bgp summary{instance}{group}"}],
                "variables": VARIABLES,
            }
        }
    ]


def _commands(location: str, **variables: str) -> t.List[str]:
    query = Query(
        queryLocation=location,
        queryTarget="null",
        queryType="bgp_summary",
        queryVariables=variables,
    )
    return Construct(device=query.device, query=query).queries()


@pytest.mark.usefixtures("state")
def test_no_variables_selected():
    assert _commands("juniper") == ["show bgp summary"]


@pytest.mark.usefixtures("state")
def test_variables_selected():
    assert _commands("juniper", group="party_x", instance="inet") == [
        "show bgp summary instance inet group party_x"
    ]


@pytest.mark.usefixtures("state")
def test_shell_platform_quotes_values():
    assert _commands("frr", instance="vpn 1") == ["show bgp summary instance 'vpn 1'"]


@pytest.mark.usefixtures("state")
@pytest.mark.parametrize(
    "variables",
    ({"instance": "inet; id"}, {"unknown": "x"}, {"group": "party_y"}),
)
def test_rejects_values_outside_choices(variables):
    with pytest.raises(InputInvalid):
        _commands("juniper", **variables)


def test_required_variable():
    directive = Directive(
        id="x",
        name="X",
        field=None,
        variables={"group": {**VARIABLES["group"], "required": True}},
    )
    directive.validate_variables({"group": "party_x"})
    with pytest.raises(InputValidationError) as err:
        directive.validate_variables({})
    assert err.value.kwargs["error"] == "'{name}' is required"


@pytest.mark.usefixtures("state")
def test_cache_key_includes_variables():
    base = Query(queryLocation="juniper", queryTarget="null", queryType="bgp_summary")
    selected = Query(
        queryLocation="juniper",
        queryTarget="null",
        queryType="bgp_summary",
        queryVariables={"group": "party_x"},
    )
    assert base.digest() != selected.digest()


@pytest.mark.parametrize("name", ("target", "mask", "bad-name"))
def test_rejects_reserved_or_invalid_names(name):
    with pytest.raises(ValueError):
        Directive(id="x", name="X", field=None, variables={name: VARIABLES["group"]})


def test_frontend_exports_choices():
    directive = Directive(id="x", name="X", field=None, variables=VARIABLES)
    exported = directive.frontend()["variables"]
    assert exported[0]["id"] == "instance"
    assert exported[0]["name"] == "Routing Instance"
    assert exported[1]["options"] == [{"name": "party_x", "value": "party_x", "description": None}]


def test_device_attrs_skip_variables_only():
    directive = Directive(
        id="y",
        name="Y",
        field=None,
        rules=[{"condition": None, "command": "show {other}{group}"}],
        variables={"group": VARIABLES["group"]},
    )
    device = SimpleNamespace(name="z", directives=[directive], attrs={"other": "x"})
    Device._validate_directive_attrs(device)
    device.attrs = {}
    with pytest.raises(ConfigError, match="other"):
        Device._validate_directive_attrs(device)


# Free-form variables: a whole number in a range, or one word that matches a pattern.

TYPED = {
    "port": {
        "name": "Port",
        "description": "TCP port",
        "command": " ",
        "type": "int",
        "min": 1,
        "max": 65535,
    },
    "iface": {"command": " -I ", "pattern": r"eth[0-9]{1,2}"},
}


def _typed(**variable) -> Directive:
    return Directive(id="x", name="X", field=None, variables={"v": variable})


def _error(directive: Directive, value: str) -> str:
    with pytest.raises(InputValidationError) as err:
        directive.validate_variables({"v": value})
    return err.value.kwargs["error"]


@pytest.mark.parametrize(
    "variable",
    (
        {},
        {"items": []},
        {"items": [{"name": "a"}], "type": "int"},
        {"items": [{"name": "a"}], "pattern": "a"},
        {"type": "int", "pattern": "[0-9]+"},
        {"pattern": "a", "min": 1},
        {"items": [{"name": "a"}], "max": 1},
        {"type": "int", "min": 5, "max": 4},
        {"type": "float"},
        {"pattern": "("},
        {"type": "int", "max_length": 5},
        {"items": [{"name": "a"}], "max_length": 5},
        {"pattern": "a", "max_length": 0},
        {"pattern": "a", "max_length": 256},
    ),
)
def test_variable_needs_exactly_one_value_source(variable):
    with pytest.raises(ValueError):
        _typed(**variable)


@pytest.mark.parametrize("value", ("1", "443", "65535"))
def test_integer_accepts_numbers_in_range(value):
    _typed(type="int", min=1, max=65535).validate_variables({"v": value})


@pytest.mark.parametrize(
    "value,error",
    (
        ("0", "'{name}' must be from 1 to 65535"),
        ("65536", "'{name}' must be from 1 to 65535"),
        ("-1", "'{name}' must be from 1 to 65535"),
        ("", "'{name}' must be a whole number"),
        ("0443", "'{name}' must be a whole number"),
        ("-0", "'{name}' must be a whole number"),
        ("+443", "'{name}' must be a whole number"),
        ("4 43", "'{name}' must be a whole number"),
        ("443\n", "'{name}' must be a whole number"),
        ("443;id", "'{name}' must be a whole number"),
        ("4e2", "'{name}' must be a whole number"),
        ("0x1bb", "'{name}' must be a whole number"),
        ("４４３", "'{name}' must be a whole number"),
        ("1" * 40, "'{name}' must be a whole number"),
    ),
)
def test_integer_rejects_everything_else(value, error):
    assert _error(_typed(type="int", min=1, max=65535), value) == error


def test_integer_is_not_negative_unless_min_says_so():
    assert _typed(type="int").variables["v"].min == 0
    assert _error(_typed(type="int"), "-1") == "'{name}' must be at least 0"
    # Not a second spelling of 0, whatever the range.
    assert _error(_typed(type="int"), "-0") == "'{name}' must be a whole number"
    assert _error(_typed(type="int", min=-10), "-0") == "'{name}' must be a whole number"
    _typed(type="int").validate_variables({"v": "0"})
    _typed(type="int", min=-10).validate_variables({"v": "-10"})
    assert _error(_typed(type="int", min=-10), "-11") == "'{name}' must be at least -10"


@pytest.mark.parametrize("value", ("eth0", "eth12"))
def test_pattern_accepts_a_full_match(value):
    _typed(pattern=r"eth[0-9]{1,2}").validate_variables({"v": value})


@pytest.mark.parametrize(
    "pattern,value",
    (
        (r"eth[0-9]{1,2}", "eth123"),
        (r"eth[0-9]{1,2}", "xeth0"),
        (r"eth[0-9]{1,2}", ""),
        # One word, whatever the pattern allows: no whitespace and no control characters.
        (r".+", "eth0 -c 9"),
        (r"[\s\S]+", "eth0\nreload"),
        (r"[\s\S]+", "eth0\x00"),
        (r"[\s\S]+", "eth0 "),
        (r"[\s\S]+", "eth0 x"),
        # Not an option.
        (r".+", "-oProxyCommand=id"),
        (r".+", "x" * 65),
    ),
)
def test_pattern_rejects_everything_else(pattern, value):
    assert _error(_typed(pattern=pattern), value) == (
        "'{value}' is not an allowed value for '{name}'"
    )


def test_pattern_length_limit():
    """64 characters by default, and up to 255 when the variable says so."""
    _typed(pattern=r"x+").validate_variables({"v": "x" * 64})
    _typed(pattern=r"x+", max_length=255).validate_variables({"v": "x" * 255})
    _error(_typed(pattern=r"x+", max_length=5), "x" * 6)


@pytest.mark.parametrize("char", ";|&<>$`\\\"'()[]{}")
def test_command_syntax_is_refused_unless_quoted(char):
    """Without a shell, the value is not quoted: `ether1;/export` is two RouterOS commands."""
    directive = _typed(pattern=r"\S+")
    value = f"ether1{char}/export"
    _error(directive, value)
    directive.validate_variables({"v": value}, quoted=True)


def test_command_syntax_in_a_configured_choice_is_allowed():
    """The operator wrote the choice, so it is trusted."""
    _typed(items=[{"name": "a", "value": "a;b"}]).validate_variables({"v": "a;b"})


def test_required_free_variable():
    directive = _typed(type="int", required=True)
    with pytest.raises(InputValidationError) as err:
        directive.validate_variables({})
    assert err.value.kwargs["error"] == "'{name}' is required"


def test_frontend_exports_the_variable_type():
    directive = Directive(
        id="x", name="X", field=None, variables={**TYPED, "group": VARIABLES["group"]}
    )
    exported = {v["id"]: v for v in directive.frontend()["variables"]}
    assert exported["port"] == {
        "id": "port",
        "name": "Port",
        "description": "TCP port",
        "required": False,
        "type": "int",
        "min": 1,
        "max": 65535,
        "options": [],
    }
    assert exported["iface"]["type"] == "text"
    assert exported["iface"]["description"] is None
    # The pattern is validated by the server and not sent to the browser.
    assert "pattern" not in exported["iface"]
    assert exported["group"]["type"] == "select"
    assert exported["group"]["min"] is None and exported["group"]["max"] is None
    assert directive.export_api()["variables"] == directive.frontend()["variables"]


@pytest.fixture
def typed_directives():
    return [
        {
            "nc_tcp": {
                "name": "Netcat TCP",
                "field": {"description": "IP address"},
                "rules": [{"condition": "0.0.0.0/0", "command": "nc -w 3 -z -v {target}{port}"}],
                "variables": {"port": {**TYPED["port"], "required": True}},
            }
        },
        {
            "ping_if": {
                "name": "Ping",
                "field": {"description": "IP address"},
                "rules": [{"condition": "0.0.0.0/0", "command": "ping{iface} {target}"}],
                "variables": {"iface": TYPED["iface"]},
            }
        },
        {
            "ping_any": {
                "name": "Ping Any",
                "field": {"description": "IP address"},
                "rules": [{"condition": "0.0.0.0/0", "command": "ping{iface} {target}"}],
                "variables": {"iface": {"command": " -I ", "pattern": r"\S+"}},
            }
        },
    ]


@pytest.fixture
def typed_devices():
    return [
        {
            "name": platform,
            "address": "127.0.0.1",
            "credential": {"username": "", "password": ""},
            "platform": platform,
            "directives": ["nc_tcp", "ping_if", "ping_any"],
        }
        for platform in ("juniper", "linux_ssh")
    ]


def _typed_commands(location: str, query_type: str, **variables: str) -> t.List[str]:
    query = Query(
        queryLocation=location,
        queryTarget="192.0.2.1",
        queryType=query_type,
        queryVariables=variables,
    )
    return Construct(device=query.device, query=query).queries()


@pytest.fixture
def typed_state(seeded_state, typed_devices, typed_directives):
    """Initialize the Redis store with the typed devices and directives."""
    return seeded_state(*typed_devices, directives=typed_directives)


@pytest.mark.usefixtures("typed_state")
def test_port_is_its_own_argument_on_a_shell_platform():
    """The case this exists for: `nc host port`, with the port a separate argument."""
    assert _typed_commands("linux_ssh", "nc_tcp", port="443") == ["nc -w 3 -z -v 192.0.2.1 443"]


@pytest.mark.usefixtures("typed_state")
def test_free_values_on_a_platform_without_a_shell():
    assert _typed_commands("juniper", "nc_tcp", port="443") == ["nc -w 3 -z -v 192.0.2.1 443"]
    assert _typed_commands("juniper", "ping_if", iface="eth0") == ["ping -I eth0 192.0.2.1"]
    assert _typed_commands("juniper", "ping_if") == ["ping 192.0.2.1"]


@pytest.mark.usefixtures("typed_state")
@pytest.mark.parametrize("platform", ("juniper", "linux_ssh"))
@pytest.mark.parametrize(
    "query_type,variables",
    (
        ("nc_tcp", {}),
        ("nc_tcp", {"port": "0"}),
        ("nc_tcp", {"port": "443 -e /bin/sh"}),
        ("nc_tcp", {"port": "443;id"}),
        ("nc_tcp", {"port": "$(id)"}),
        ("ping_if", {"iface": "eth0;id"}),
        ("ping_if", {"iface": "eth0 -c 99999"}),
        ("ping_if", {"iface": "eth0\nreload"}),
    ),
)
def test_free_values_cannot_add_arguments_or_commands(platform, query_type, variables):
    with pytest.raises(InputInvalid):
        _typed_commands(platform, query_type, **variables)


@pytest.mark.usefixtures("typed_state")
def test_wide_pattern_cannot_add_a_command():
    """The value is quoted where a shell parses the command, and refused elsewhere."""
    assert _typed_commands("linux_ssh", "ping_any", iface="eth0;id") == [
        "ping -I 'eth0;id' 192.0.2.1"
    ]
    with pytest.raises(InputInvalid):
        _typed_commands("juniper", "ping_any", iface="eth0;id")


@pytest.mark.usefixtures("typed_state")
def test_free_values_are_part_of_the_cache_key():
    def digest(port):
        return Query(
            queryLocation="linux_ssh",
            queryTarget="192.0.2.1",
            queryType="nc_tcp",
            queryVariables={"port": port},
        ).digest()

    assert digest("443") != digest("80")
