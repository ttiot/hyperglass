"""The SSH host keys of devices and proxies are checked before any login."""

# Standard Library
import os
import socket
import threading
from types import SimpleNamespace

# Third Party
import pytest
import paramiko
from paramiko.hostkeys import HostKeys
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat

# Project
from hyperglass.log import log
from hyperglass.settings import Settings
from hyperglass.exceptions.public import ScrapeError
from hyperglass.execution.drivers import ssh, ssh_netmiko
from hyperglass.models.config.devices import Device
from hyperglass.models.config.ssh_host_keys import SshHostKeys
from hyperglass.execution.drivers._host_keys import (
    HostKeyCheck,
    HostKeyError,
    host_name,
    parse_known_hosts,
    verified_transport,
)
from hyperglass.execution.drivers._legacy_ssh import LegacyTransport


def ed25519_key(tmp_path_factory):
    path = tmp_path_factory.mktemp("key") / "key"
    path.write_bytes(
        ed25519.Ed25519PrivateKey.generate().private_bytes(
            Encoding.PEM, PrivateFormat.OpenSSH, NoEncryption()
        )
    )
    return paramiko.Ed25519Key.from_private_key_file(str(path))


@pytest.fixture(scope="module")
def keys(tmp_path_factory):
    """Provide host keys; `other` has the type of `ed25519`."""
    return SimpleNamespace(
        rsa=paramiko.RSAKey.generate(2048),
        ecdsa=paramiko.ECDSAKey.generate(),
        ed25519=ed25519_key(tmp_path_factory),
        other=ed25519_key(tmp_path_factory),
    )


def line(name, key):
    return f"{name} {key.get_name()} {key.get_base64()}\n"


def config(mode, file):
    return SshHostKeys(mode=mode, file=file)


class Server(paramiko.ServerInterface):
    """A router that answers every command, or a jump host."""

    def __init__(self, logins):
        self.logins = logins
        self.destination = None

    def check_auth_password(self, username, password):
        """Accept any password."""
        self.logins.append(username)
        return paramiko.AUTH_SUCCESSFUL

    def get_allowed_auths(self, username):
        """Allow passwords only."""
        return "password"

    def check_channel_request(self, kind, chanid):
        """Accept sessions."""
        return paramiko.OPEN_SUCCEEDED

    def check_channel_pty_request(self, *args):
        """Accept a terminal."""
        return True

    def check_channel_shell_request(self, channel):
        """Accept a shell."""
        return True

    def check_channel_direct_tcpip_request(self, chanid, origin, destination):
        """Accept a tunnel."""
        self.destination = destination
        return paramiko.OPEN_SUCCEEDED


def _pump(source, sink):
    try:
        while data := source.recv(4096):
            sink.sendall(data)
    except (OSError, EOFError):
        pass
    source.close()
    sink.close()


def _shell(channel):
    channel.sendall(b"router$ ")
    pending = b""
    while data := channel.recv(1024):
        pending += data
        while b"\n" in pending:
            command, pending = pending.split(b"\n", 1)
            answer = b"ANSWER\r\n" if b"show" in command else b""
            channel.sendall(command.strip() + b"\r\n" + answer + b"router$ ")


def _session(sock, host_keys, logins):
    transport = paramiko.Transport(sock)
    for key in host_keys:
        transport.add_server_key(key)
    server = Server(logins)
    try:
        transport.start_server(server=server)
        while transport.is_active():
            channel = transport.accept(0.2)
            if channel is None:
                continue
            if server.destination is None:
                _shell(channel)
                continue
            remote = socket.create_connection(server.destination)
            server.destination = None
            for pair in ((channel, remote), (remote, channel)):
                threading.Thread(target=_pump, args=pair, daemon=True).start()
    except (OSError, EOFError, paramiko.SSHException):
        pass
    finally:
        transport.close()


def _accept(listener, host_keys, logins):
    while True:
        try:
            sock, _ = listener.accept()
        except OSError:
            return
        threading.Thread(target=_session, args=(sock, host_keys, logins), daemon=True).start()


@pytest.fixture
def serve():
    """Start SSH servers, and return each one's port and logins."""
    listeners = []

    def _serve(*host_keys):
        listener = socket.create_server(("127.0.0.1", 0))
        listeners.append(listener)
        logins = []
        threading.Thread(target=_accept, args=(listener, host_keys, logins), daemon=True).start()
        return SimpleNamespace(port=listener.getsockname()[1], logins=logins)

    yield _serve
    for listener in listeners:
        listener.close()


@pytest.fixture(autouse=True)
def no_personal_keys(monkeypatch, tmp_path_factory):
    """Keep the SSH agent and `~/.ssh` of whoever runs the tests out of the tunnel's logins."""
    monkeypatch.delenv("SSH_AUTH_SOCK", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path_factory.mktemp("home")))


@pytest.fixture
def query(monkeypatch):
    """Run a command on a device, through its proxy if it has one."""

    async def _query(host_keys, router, proxy=None, **extra):
        params = SimpleNamespace(
            request_timeout=10,
            logging=SimpleNamespace(session_log=False),
            ssh_host_keys=host_keys,
        )
        for module in (ssh, ssh_netmiko):
            monkeypatch.setattr(module, "use_state", lambda _: params)
        credential = {"username": "lg", "password": "test"}
        device = Device(
            name="r1",
            address="127.0.0.1",
            port=router.port,
            platform="frr",
            credential=credential,
            proxy=proxy
            and {
                "address": "127.0.0.1",
                "port": proxy.port,
                "platform": "linux_ssh",
                "credential": credential,
            },
            **extra,
        )
        driver = object.__new__(ssh_netmiko.NetmikoConnection)
        driver.device, driver.query, driver.query_data = device, ["show version"], None
        if proxy is None:
            return await driver.collect()
        with driver.setup_proxy()() as tunnel:
            return await driver.collect(tunnel.local_bind_host, tunnel.local_bind_port)

    return _query


@pytest.fixture
def logged():
    lines = []
    sink = log.add(lines.append, level="WARNING", format="{message} {extra}")
    yield lines
    log.remove(sink)


# Sessions


@pytest.mark.asyncio
async def test_ignore_accepts_any_key(serve, query, keys, tmp_path):
    router = serve(keys.ed25519)

    assert "ANSWER" in (await query(config("ignore", tmp_path / "known"), router))[0]
    assert not (tmp_path / "known").exists()


@pytest.mark.asyncio
@pytest.mark.parametrize("legacy", (False, True))
@pytest.mark.parametrize("paging", (False, True))
async def test_strict_accepts_a_known_key(serve, query, keys, tmp_path, legacy, paging):
    router = serve(keys.ed25519)
    known = tmp_path / "known"
    known.write_text(line(f"[127.0.0.1]:{router.port}", keys.ed25519))

    output = await query(
        config("strict", known), router, ssh_legacy_algorithms=legacy, disable_paging=paging
    )

    assert "ANSWER" in output[0]


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ("strict", "accept_new"))
@pytest.mark.parametrize("paging", (False, True))
async def test_changed_key_gets_no_login(serve, query, keys, tmp_path, logged, mode, paging):
    router = serve(keys.other)
    known = tmp_path / "known"
    content = line(f"[127.0.0.1]:{router.port}", keys.ed25519)
    known.write_text(content)

    with pytest.raises(ScrapeError) as error:
        await query(config(mode, known), router, disable_paging=paging)

    assert router.logins == []
    assert known.read_text() == content
    # The visitor learns neither the address, the key nor the path.
    assert error.value.message == ("Error connecting to r1: its SSH host key could not be verified")
    assert keys.other.fingerprint in "".join(logged)
    assert str(known) in "".join(logged)


@pytest.mark.asyncio
async def test_strict_refuses_an_unknown_host(serve, query, keys, tmp_path):
    router = serve(keys.ed25519)
    known = tmp_path / "known"
    for content in (None, "", line("192.0.2.1", keys.ed25519)):
        if content is not None:
            known.write_text(content)
        with pytest.raises(ScrapeError):
            await query(config("strict", known), router)

    assert router.logins == []


@pytest.mark.asyncio
async def test_accept_new_records_once_then_checks(serve, query, keys, tmp_path):
    router = serve(keys.ed25519)
    known = tmp_path / "known"
    host_keys = config("accept_new", known)

    for _ in range(2):
        assert "ANSWER" in (await query(host_keys, router))[0]

    assert known.read_text() == line(f"[127.0.0.1]:{router.port}", keys.ed25519)
    assert known.stat().st_mode & 0o777 == 0o600


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ("rsa", "ecdsa", "ed25519"))
async def test_known_key_type_is_negotiated(serve, query, keys, tmp_path, name):
    """The server has three keys, and the file only one of them."""
    router = serve(keys.rsa, keys.ecdsa, keys.ed25519)
    known = tmp_path / "known"
    known.write_text(line(f"[127.0.0.1]:{router.port}", getattr(keys, name)))

    assert "ANSWER" in (await query(config("strict", known), router))[0]


@pytest.mark.asyncio
async def test_proxy_and_device_are_both_checked(serve, query, keys, tmp_path):
    router, proxy = serve(keys.ed25519), serve(keys.ecdsa)
    known = tmp_path / "known"

    assert "ANSWER" in (await query(config("accept_new", known), router, proxy))[0]

    # The device under its own address, not the tunnel's local port.
    assert known.read_text() == (
        line(f"[127.0.0.1]:{proxy.port}", keys.ecdsa)
        + line(f"[127.0.0.1]:{router.port}", keys.ed25519)
    )
    assert "ANSWER" in (await query(config("strict", known), router, proxy))[0]


@pytest.mark.asyncio
async def test_changed_proxy_key_gets_no_login(serve, query, keys, tmp_path, logged):
    router, proxy = serve(keys.ed25519), serve(keys.other)
    known = tmp_path / "known"
    known.write_text(line(f"[127.0.0.1]:{proxy.port}", keys.ed25519))

    with pytest.raises(ScrapeError) as error:
        await query(config("accept_new", known), router, proxy)

    assert (proxy.logins, router.logins) == ([], [])
    assert error.value.message.endswith("the SSH host key of its proxy could not be verified")
    assert "Refused the proxy's SSH host key" in "".join(logged)


@pytest.mark.asyncio
async def test_changed_device_key_behind_a_proxy(serve, query, keys, tmp_path):
    router, proxy = serve(keys.other), serve(keys.ecdsa)
    known = tmp_path / "known"
    known.write_text(
        line(f"[127.0.0.1]:{proxy.port}", keys.ecdsa)
        + line(f"[127.0.0.1]:{router.port}", keys.ed25519)
    )

    with pytest.raises(ScrapeError):
        await query(config("strict", known), router, proxy)

    assert (proxy.logins, router.logins) == (["lg"], [])


# The file


@pytest.mark.parametrize(
    "address,port,name",
    (
        ("192.0.2.1", 22, "192.0.2.1"),
        ("192.0.2.1", 2222, "[192.0.2.1]:2222"),
        ("R1.Example", 22, "r1.example"),
        ("2001:db8::1", 22, "2001:db8::1"),
        ("2001:db8::1", 2222, "[2001:db8::1]:2222"),
    ),
)
def test_host_names(address, port, name):
    assert host_name(address, port) == name


def test_file_syntax(keys, tmp_path, logged):
    text = (
        "# comment\n\n"
        + line("other,R1.example", keys.rsa).replace(" ", "  \t")
        + line(HostKeys.hash_host("r1.example"), keys.ecdsa)
        + line(HostKeys.hash_host("r2.example"), keys.other)
        + "r1.example ssh-ed25519 !!!\n"
        + "|1|bad|bad ssh-ed25519 AAAA\n"
        + "|1| ssh-ed25519 "
        + keys.other.get_base64()
        + "\n"
        + "r1.example\n"
        + "r1.example ssh-unknown AAAA\n"
        + "@cert-authority "
        + line("r1.example", keys.other)
        + "@revoked "
        + line("r1.example", keys.other)
        + line("r1.example", keys.ed25519).rstrip("\n")
        + " comment"
    )

    known = parse_known_hosts(text, "r1.example", tmp_path)

    assert [k.fingerprint for k in known.trusted] == [
        k.fingerprint for k in (keys.rsa, keys.ecdsa, keys.ed25519)
    ]
    assert [k.fingerprint for k in known.revoked] == [keys.other.fingerprint]
    assert "Skipped an unreadable entry" in "".join(logged)


def test_revoked_key_of_a_new_host_is_refused(keys, tmp_path):
    known = tmp_path / "known"
    known.write_text("@revoked " + line("r1", keys.other))
    check = HostKeyCheck(config("accept_new", known), "r1", 22)

    with pytest.raises(HostKeyError, match="revoked"):
        check.verify(keys.other)
    check.verify(keys.ed25519)


def test_new_entry_starts_on_its_own_line(keys, tmp_path):
    known = tmp_path / "known"
    known.write_text(line("r1", keys.rsa).rstrip("\n"))

    HostKeyCheck(config("accept_new", known), "r2", 22).verify(keys.ed25519)

    assert known.read_text() == line("r1", keys.rsa) + line("r2", keys.ed25519)


def test_workers_record_a_new_host_once(keys, tmp_path):
    """The workers read the file before any of them writes it."""
    known = tmp_path / "known"
    check = HostKeyCheck(config("accept_new", known), "r1", 22)
    threads = [threading.Thread(target=check._record, args=(keys.ed25519,)) for _ in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert known.read_text() == line("r1", keys.ed25519)
    with pytest.raises(HostKeyError, match="changed"):
        check._record(keys.other)


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
@pytest.mark.parametrize("mode", ("strict", "accept_new"))
def test_unreadable_file_refuses(keys, tmp_path, mode):
    known = tmp_path / "known"
    known.write_text(line("r1", keys.ed25519))
    known.chmod(0)

    with pytest.raises(HostKeyError, match="can't be read"):
        HostKeyCheck(config(mode, known), "r1", 22).verify(keys.ed25519)


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
def test_accept_new_refuses_what_it_can_not_record(keys, tmp_path):
    known = tmp_path / "known"
    known.write_text(line("r1", keys.ed25519))
    known.chmod(0o400)
    host_keys = config("accept_new", known)

    HostKeyCheck(host_keys, "r1", 22).verify(keys.ed25519)
    with pytest.raises(HostKeyError, match="can't be recorded"):
        HostKeyCheck(host_keys, "r2", 22).verify(keys.ed25519)


def test_rsa_key_prefers_every_rsa_signature(keys, tmp_path):
    known = tmp_path / "known"
    known.write_text(line("r1", keys.rsa))

    transport = verified_transport(LegacyTransport, config("strict", known), "r1", 22)

    assert transport._preferred_keys[:3] == ("rsa-sha2-512", "rsa-sha2-256", "ssh-rsa")
    assert set(transport._preferred_keys) == set(LegacyTransport._preferred_keys)


# The config


def test_defaults():
    host_keys = SshHostKeys()
    assert host_keys.mode == "ignore"
    assert host_keys.file == Settings.app_path / "known_hosts"
    assert SshHostKeys(file="ssh/known").file == Settings.app_path / "ssh/known"


def test_unknown_mode_is_refused():
    with pytest.raises(ValueError):
        SshHostKeys(mode="off")
