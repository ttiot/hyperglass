"""Operator commands for a portal's members."""

# Third Party
import pytest
from typer.testing import CliRunner

# Project
from hyperglass.cli import cli
from hyperglass.members.registry import Registry
from hyperglass.models.api.members import Heartbeat
from hyperglass.models.config.params import Params

TOKEN = "test-token-0123456789"  # noqa: S105


@pytest.fixture
def params(monkeypatch, tmp_path):
    members = {"enable": True, "token": TOKEN, "database": tmp_path / "members.db"}
    params = Params(members=members)
    monkeypatch.setattr("hyperglass.configuration.validate.init_params", lambda: params)
    return params


@pytest.fixture
def registry(params):
    registry = Registry(params.members)
    registry.create()
    beat = {"id": "rmp", "name": "RMP", "key": "k" * 43, "version": "3.0.0"}
    registry.register(Heartbeat(**beat), "http://192.0.2.1:8001")
    return registry


def invoke(*args):
    return CliRunner().invoke(cli, ["members", *args], terminal_width=200)


def test_list(registry):
    registry.unreachable("rmp", "line 1\nline 2")
    result = invoke("list")
    assert result.exit_code == 0, result.output
    [row] = [line for line in result.output.splitlines() if line.startswith("rmp\t")]
    assert row.split("\t")[1:3] == ["RMP", "degraded"]
    assert row.endswith("line 1 line 2")


def test_actions(registry):
    assert "Blocked" in invoke("block", "rmp").output
    assert registry.get("rmp").blocked is True
    assert invoke("unblock", "rmp").exit_code == 0
    assert invoke("approve", "rmp").exit_code == 0
    removed = invoke("remove", "rmp")
    assert "register again" in removed.output
    assert registry.all() == []
    assert "No members" in invoke("list").output


@pytest.mark.parametrize("action", ["approve", "block", "unblock", "remove"])
def test_unknown_member(registry, action):
    result = invoke(action, "nope")
    assert result.exit_code == 1
    assert "not found" in result.output


def test_portal_not_started(params):
    result = invoke("list")
    assert result.exit_code == 1
    assert "start Hyperglass first" in " ".join(result.output.split())
    # Looking at a missing database doesn't create it.
    assert not params.members.database_path.exists()


def test_not_a_portal(monkeypatch):
    monkeypatch.setattr("hyperglass.configuration.validate.init_params", Params)
    result = invoke("list")
    assert result.exit_code == 1
    assert "not a portal" in result.output
