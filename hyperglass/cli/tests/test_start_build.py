"""`start --build` starts the server, and `build-ui --timeout` is used."""

# Standard Library
from types import SimpleNamespace

# Third Party
import pytest
from typer.testing import CliRunner

# Project
from hyperglass import main
from hyperglass.cli import util
from hyperglass.cli.main import cli


@pytest.mark.parametrize("built,exit_code", ((True, 0), (False, 1)))
def test_start_with_build(monkeypatch, built, exit_code):
    started = []
    monkeypatch.setattr(util, "build_ui", lambda timeout: built)
    monkeypatch.setattr(main, "run", lambda workers: started.append(workers))
    result = CliRunner().invoke(cli, ["start", "--build", "--workers", "2"])
    assert result.exit_code == exit_code
    assert started == ([2] if built else [])


def test_build_timeout_is_passed(monkeypatch):
    timeouts = []
    monkeypatch.setattr(util, "build_ui", lambda timeout: timeouts.append(timeout) or True)
    assert CliRunner().invoke(cli, ["build-ui", "--timeout", "900"]).exit_code == 0
    assert timeouts == [900]


def test_build_result_is_returned(monkeypatch):
    # Project
    import hyperglass.state
    import hyperglass.frontend
    import hyperglass.configuration

    async def build_frontend(**_):
        return True

    settings = SimpleNamespace(app_path=None, dev_mode=False, port=8001)
    state = SimpleNamespace(settings=settings, ui_params=None)
    monkeypatch.setattr(hyperglass.state, "use_state", lambda: state)
    monkeypatch.setattr(hyperglass.configuration, "init_user_config", lambda: None)
    monkeypatch.setattr(hyperglass.frontend, "build_frontend", build_frontend)
    assert util.build_ui(timeout=1) is True
