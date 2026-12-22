"""SSH drivers read a credential's password file when they connect."""

# Standard Library
from types import SimpleNamespace
from unittest.mock import Mock, MagicMock

# Third Party
import pytest
import paramiko
from netmiko.cisco.cisco_ios import CiscoIosSSH

# Project
from hyperglass.exceptions.public import AuthError
from hyperglass.execution.drivers import ssh, ssh_netmiko
from hyperglass.models.config.credential import Credential
from hyperglass.execution.drivers._legacy_ssh import legacy_session_class

# Local
from .test_legacy_ssh import PARAMS, _close, _write_key, _netmiko_kwargs, _legacy_only_listener


def _device(credential, proxy=None):
    return SimpleNamespace(
        name="iosv", _target="192.0.2.10", port=22, proxy=proxy, credential=credential
    )


def _password_file(tmp_path, password="file-password"):  # noqa: S107 - test value
    path = tmp_path / "password"
    path.write_text(password + "\n")
    return path


def test_auth_args_read_the_password_file(tmp_path):
    credential = Credential(username="lg", password_file=_password_file(tmp_path))
    assert ssh_netmiko.auth_args(_device(credential), False) == {"password": "file-password"}


def test_auth_args_read_the_key_passphrase_from_the_file(tmp_path):
    key = tmp_path / "id_rsa"
    _write_key(key, password=b"file-password")
    credential = Credential(username="lg", key=key, password_file=_password_file(tmp_path))
    args = ssh_netmiko.auth_args(_device(credential), True)
    assert args["passphrase"] == "file-password"  # noqa: S105 - test value
    assert isinstance(args["pkey"], paramiko.RSAKey)


def test_missing_password_file_is_an_auth_error_without_the_path(tmp_path):
    path = _password_file(tmp_path)
    credential = Credential(username="lg", password_file=path)
    path.unlink()
    with pytest.raises(AuthError) as exc:
        ssh_netmiko.auth_args(_device(credential), False)
    assert str(path) not in str(exc.value)
    assert "file-password" not in str(exc.value)


def _login(listener, device):
    """Log in to the in-process SSH server with the arguments netmiko would use."""
    params = legacy_session_class(CiscoIosSSH)(
        **_netmiko_kwargs(listener, device)
    )._connect_params_dict()
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())  # noqa: S507 - in-process test server
    client.connect(**params)
    return client


def test_password_file_logs_in_and_follows_a_rotation(tmp_path):
    """A real SSH login uses the file's password, and the new one after a rotation."""
    path = _password_file(tmp_path, "first-password")
    device = _device(Credential(username="lg", password_file=path))

    for password in ("first-password", "second-password"):
        path.write_text(password + "\n")
        listener, servers = _legacy_only_listener("password", password=password)
        client = None
        try:
            client = _login(listener, device)
            assert client.get_transport().is_authenticated()
        finally:
            _close(listener, servers, client)


def test_stale_password_file_is_rejected_by_the_device(tmp_path):
    device = _device(Credential(username="lg", password_file=_password_file(tmp_path, "stale")))
    listener, servers = _legacy_only_listener("password", password="current")  # noqa: S106 - test server
    try:
        with pytest.raises(paramiko.AuthenticationException):
            _login(listener, device)
    finally:
        _close(listener, servers)


def _proxy(credential):
    return SimpleNamespace(
        _target="192.0.2.1", port=22, credential=credential, ssh_legacy_algorithms=False
    )


def test_proxy_tunnel_reads_the_password_file(monkeypatch, tmp_path):
    open_tunnel = MagicMock()
    monkeypatch.setattr(ssh, "open_tunnel", open_tunnel)
    monkeypatch.setattr(ssh, "use_state", lambda _: PARAMS)
    path = _password_file(tmp_path)
    conn = object.__new__(ssh.SSHConnection)
    conn.device = _device(None, _proxy(Credential(username="lg", password_file=path)))
    opener = conn.setup_proxy()

    with opener():
        pass
    assert open_tunnel.call_args.kwargs["ssh_password"] == "file-password"  # noqa: S105 - test value
    path.write_text("rotated\n")
    with opener():
        pass
    assert open_tunnel.call_args.kwargs["ssh_password"] == "rotated"  # noqa: S105 - test value


def test_proxy_tunnel_reads_the_key_passphrase_from_the_file(monkeypatch, tmp_path):
    open_tunnel = MagicMock()
    monkeypatch.setattr(ssh, "open_tunnel", open_tunnel)
    monkeypatch.setattr(ssh, "use_state", lambda _: PARAMS)
    key = tmp_path / "id_rsa"
    _write_key(key, password=b"file-password")
    credential = Credential(username="lg", key=key, password_file=_password_file(tmp_path))
    conn = object.__new__(ssh.SSHConnection)
    conn.device = _device(None, _proxy(credential))

    with conn.setup_proxy()():
        pass
    kwargs = open_tunnel.call_args.kwargs
    assert kwargs["ssh_pkey"] == key.as_posix()
    assert kwargs["ssh_private_key_password"] == "file-password"  # noqa: S105 - test value


def test_proxy_tunnel_missing_password_file_is_an_auth_error(monkeypatch, tmp_path):
    open_tunnel = Mock()
    monkeypatch.setattr(ssh, "open_tunnel", open_tunnel)
    monkeypatch.setattr(ssh, "use_state", lambda _: PARAMS)
    path = _password_file(tmp_path)
    conn = object.__new__(ssh.SSHConnection)
    conn.device = _device(None, _proxy(Credential(username="lg", password_file=path)))
    path.unlink()
    with pytest.raises(AuthError) as exc, conn.setup_proxy()():
        pass
    assert str(path) not in str(exc.value)
    open_tunnel.assert_not_called()
