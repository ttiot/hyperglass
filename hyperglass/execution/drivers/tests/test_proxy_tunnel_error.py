"""A proxy tunnel that fails to open is reported as a connection error."""

# Standard Library
import socket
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


@pytest.fixture
def log(monkeypatch):
    """Record the driver's log lines, and give it parameters."""
    log = Mock()
    monkeypatch.setattr(ssh, "log", log)
    monkeypatch.setattr(ssh, "use_state", lambda _: PARAMS)
    return log


def _connection(address="192.0.2.1", port=22):
    proxy = Proxy(
        address=address,
        port=port,
        credential={"username": "lg", "password": "lg-password"},
        platform="linux_ssh",
    )
    conn = object.__new__(ssh.SSHConnection)
    conn.device = SimpleNamespace(name="iosv", _target="192.0.2.10", port=22, proxy=proxy)
    return conn


def _assert_logged(log, address):
    log.bind.assert_called_once_with(device="iosv", proxy=address)
    log.bind.return_value.error.assert_called_once_with("Failed to connect to device via proxy")


def test_unreachable_proxy_is_a_connection_error(log, monkeypatch, tmp_path):
    """A real tunnel to a closed port: it fails when it starts, not when it is built."""
    # No SSH agent, and no keys or ~/.ssh/config of the user who runs the tests.
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("SSH_AUTH_SOCK", raising=False)
    # Bound but not listening: connections are refused, and nothing else can take the port.
    with socket.socket() as closed:
        closed.bind(("127.0.0.1", 0))
        conn = _connection("127.0.0.1", closed.getsockname()[1])
        with pytest.raises(ScrapeError) as exc, conn.setup_proxy()():
            pytest.fail("The tunnel opened")

    assert isinstance(exc.value.__cause__, BaseSSHTunnelForwarderError)
    _assert_logged(log, "127.0.0.1")


@pytest.mark.parametrize("active", (False, True))
def test_tunnel_that_does_not_start_is_closed(log, monkeypatch, active):
    """A session the proxy accepted is closed when the device is unreachable from it."""
    error = BaseSSHTunnelForwarderError("An error occurred while opening tunnels.")
    tunnel = Mock(is_active=active)
    tunnel.start.side_effect = error
    monkeypatch.setattr(ssh, "open_tunnel", Mock(return_value=tunnel))

    with pytest.raises(ScrapeError) as exc, _connection().setup_proxy()():
        pytest.fail("The tunnel opened")

    assert exc.value.__cause__ is error
    assert tunnel.stop.called is active
    _assert_logged(log, "192.0.2.1")


def test_device_error_is_not_a_proxy_error(log, monkeypatch):
    """An error inside the tunnel reaches the caller unchanged, and the tunnel is stopped."""
    tunnel = Mock()
    monkeypatch.setattr(ssh, "open_tunnel", Mock(return_value=tunnel))

    with pytest.raises(BaseSSHTunnelForwarderError), _connection().setup_proxy()():
        raise BaseSSHTunnelForwarderError("from the device session")

    tunnel.start.assert_called_once_with()
    tunnel.stop.assert_called_once_with()
    log.bind.assert_not_called()
