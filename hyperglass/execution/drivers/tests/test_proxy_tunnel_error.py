"""A proxy tunnel that fails to open is reported as a connection error."""

# Standard Library
from types import SimpleNamespace
from unittest.mock import Mock

# Third Party
import pytest

# Project
from hyperglass.compat import BaseSSHTunnelForwarderError
from hyperglass.exceptions.public import ScrapeError
from hyperglass.execution.drivers import ssh
from hyperglass.models.config.proxy import Proxy

# Local
from .test_legacy_ssh import PARAMS


def test_failed_proxy_tunnel_is_a_connection_error(monkeypatch):
    """The handler logs the proxy and raises `ScrapeError`.

    It read `proxy.name`, which the `Proxy` model does not have, so the query ended in
    an `AttributeError` instead.
    """
    error = BaseSSHTunnelForwarderError("Could not establish session to SSH gateway")
    monkeypatch.setattr(ssh, "open_tunnel", Mock(side_effect=error))
    monkeypatch.setattr(ssh, "use_state", lambda _: PARAMS)
    log = Mock()
    monkeypatch.setattr(ssh, "log", log)
    proxy = Proxy(
        address="192.0.2.1",
        credential={"username": "lg", "password": "lg-password"},
        platform="linux_ssh",
    )
    conn = object.__new__(ssh.SSHConnection)
    conn.device = SimpleNamespace(name="iosv", _target="192.0.2.10", port=22, proxy=proxy)

    with pytest.raises(ScrapeError) as exc:
        conn.setup_proxy()()

    assert exc.value.__cause__ is error
    log.bind.assert_called_once_with(device="iosv", proxy="192.0.2.1")
    log.bind.return_value.error.assert_called_once_with("Failed to connect to device via proxy")
