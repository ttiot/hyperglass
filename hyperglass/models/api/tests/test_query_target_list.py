"""A list of targets is only for a directive that takes several."""

# Third Party
import pytest
from pydantic import ValidationError

# Project
from hyperglass.models.api import Query
from hyperglass.models.api.query import MAX_TARGET_LENGTH
from hyperglass.exceptions.public import InputInvalid
from hyperglass.execution.drivers._construct import Construct

COMMUNITY = {
    "community": {
        "name": "Community",
        "field": {"description": "Community"},
        "rules": [{"condition": "*", "command": "show bgp community {target}"}],
    }
}


@pytest.fixture
def ask(seeded_state):
    """Build a query for a custom directive that takes one target."""
    seeded_state(
        {
            "name": "r1",
            "address": "192.0.2.1",
            "platform": "cisco_ios",
            "credential": {"username": "lg", "password": "lg-password"},
            "directives": ["community", {"builtins": False}],
        },
        directives=[COMMUNITY],
    )
    return lambda target: Query(queryLocation="r1", queryTarget=target, queryType="community")


@pytest.mark.parametrize("targets", ([], ["65000:1", "65000:2"], ["65000:1"] * 5000))
def test_list_is_refused_without_multiple(ask, targets):
    """The whole list reached the device in one command, whatever `max_targets` allows."""
    with pytest.raises(InputInvalid):
        ask(targets)


@pytest.mark.parametrize("target", ("65000:1", ["65000:1"]))
def test_one_target_is_accepted(ask, target):
    result = ask(target)
    assert Construct(device=result.device, query=result).queries() == ["show bgp community 65000:1"]


def test_target_length_is_limited(ask):
    ask("1" * MAX_TARGET_LENGTH)
    with pytest.raises(ValidationError):
        ask("1" * (MAX_TARGET_LENGTH + 1))


def test_query_body_size_is_limited():
    # Project
    from hyperglass.api.routes import QUERY_MAX_BODY_SIZE, query

    assert query.request_max_body_size == QUERY_MAX_BODY_SIZE
