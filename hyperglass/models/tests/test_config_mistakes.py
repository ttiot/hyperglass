"""Mistakes in directives and devices do not open access or reach the wrong router."""

# Standard Library
import typing as t

# Third Party
import pytest

# Project
from hyperglass.log import log
from hyperglass.models.config import devices as devices_module
from hyperglass.models.directive import Directive, RuleWithIPv4, RuleWithPattern
from hyperglass.exceptions.private import ConfigError, InputValidationError
from hyperglass.models.config.devices import Devices

PERMIT_ALL = {"condition": "0.0.0.0/0", "command": "ping {target}"}


def _directive(*rules: t.Dict[str, t.Any], **extra: t.Any) -> Directive:
    return Directive(id="ping", name="Ping", field={"description": "IP"}, rules=rules, **extra)


def _device(name: str = "r1", **extra: t.Any) -> t.Dict[str, t.Any]:
    return {
        "name": name,
        "address": "192.0.2.1",
        "platform": "cisco_ios",
        "credential": {"username": "lg", "password": "lg-password"},
        **extra,
    }


@pytest.fixture
def warnings():
    """Collect the warnings logged during a test."""
    lines: t.List[str] = []
    sink = log.add(lines.append, level="WARNING", format="{message} {extra}")
    yield lines
    log.remove(sink)


@pytest.mark.parametrize(
    "condition,suggestion",
    (
        ("8.8.0.1/16", "8.8.0.0/16"),
        ("2001:db8::1/32", "2001:db8::/32"),
        ("10.0.0.0/33", None),
        ("300.0.0.0/8", None),
    ),
)
def test_malformed_prefix_is_an_error(condition, suggestion):
    """As a regular expression, it made a `deny` rule match nothing."""
    with pytest.raises(ValueError, match="is not a valid prefix") as error:
        _directive({"condition": condition, "action": "deny", "command": "x"}, PERMIT_ALL)
    if suggestion is not None:
        assert f"Use '{suggestion}'" in str(error.value)


@pytest.mark.parametrize("condition", ("^10\\.", "65000:.*", "*", "[0-9]+/[0-9]+", "_65000_"))
def test_regular_expressions_are_still_patterns(condition):
    assert isinstance(
        _directive({"condition": condition, "command": "x"}).rules[0], RuleWithPattern
    )


def test_address_condition_is_an_ip_rule():
    assert isinstance(_directive({"condition": "192.0.2.1", "command": "x"}).rules[0], RuleWithIPv4)


def test_deny_without_condition_refuses_every_target():
    directive = _directive(
        {"condition": "192.0.2.0/24", "command": "x"},
        {"condition": None, "action": "deny", "command": "x"},
    )
    assert directive.validate_target("192.0.2.1") is True
    with pytest.raises(InputValidationError):
        directive.validate_target("8.8.8.8")


def test_devices_with_the_same_id_are_an_error(seeded_state):
    """Every query for the second device ran on the first."""
    seeded_state()
    with pytest.raises(ConfigError, match="have the same id"):
        Devices(_device("Paris (1)"), _device("Paris 1", address="192.0.2.2"))


def test_device_name_without_an_id_is_an_error(seeded_state):
    seeded_state()
    with pytest.raises(ConfigError, match="needs at least one ASCII letter or digit"):
        Devices(_device("東京"))


def test_misspelled_builtins_option_is_an_error(seeded_state):
    seeded_state()
    with pytest.raises(ValueError, match="builtin"):
        Devices(_device(directives=[{"builtin": False}]))


def test_unknown_names_are_logged(seeded_state, warnings):
    seeded_state(directives=[{"my_ping": {"name": "Ping", "field": None, "rules": [PERMIT_ALL]}}])
    Devices(_device(directives=["my_pin", {"builtins": ["bgp_rout_"]}]))
    _directive(PERMIT_ALL, plugins=["no_such_filter"])
    logged = "\n".join(warnings)
    assert "Did you mean 'my_ping'?" in logged
    assert "bgp_rout_" in logged
    assert "no_such_filter" in logged


def test_unresolvable_address_does_not_stop_the_other_devices(seeded_state, monkeypatch, warnings):
    seeded_state()
    monkeypatch.setattr(devices_module, "resolve_hostname", lambda _: iter(()))
    devices = Devices(_device("r1", address="r1.example.net"), _device("r2"))
    assert [device.id for device in devices] == ["r1", "r2"]
    assert "does not resolve" in "\n".join(warnings)
