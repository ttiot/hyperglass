"""Check the SSH host keys of devices and SSH proxies against a known hosts file.

The check runs in the transport, right after the key exchange: nothing is sent to log in
before the host has proved its identity. Netmiko and the SSH tunnel both build their
connection from a transport class, so one check covers both.
"""

# Standard Library
import os
import re
import fcntl
import typing as t
import binascii
from pathlib import Path

# Third Party
import paramiko
from paramiko.hostkeys import HostKeys, HostKeyEntry, InvalidHostKey

# Project
from hyperglass.log import log

if t.TYPE_CHECKING:
    # Project
    from hyperglass.models.config.ssh_host_keys import SshHostKeys

# Signature algorithms of an RSA host key, whose type is `ssh-rsa` in a known hosts file.
RSA_ALGORITHMS = ("rsa-sha2-512", "rsa-sha2-256", "ssh-rsa")

# What visitors read. The log has the host, its key and the file.
PUBLIC_MESSAGE = "its SSH host key could not be verified"


class HostKeyError(Exception):
    """A host key was refused.

    Not an `SSHException`: netmiko reports those as timeouts.
    """


class KnownKeys(t.NamedTuple):
    """The keys a known hosts file has for one host."""

    trusted: t.Tuple[paramiko.PKey, ...]
    revoked: t.Tuple[paramiko.PKey, ...]


def host_name(address: str, port: int) -> str:
    """Return the name OpenSSH gives a host in a known hosts file."""
    address = address.lower()
    return address if port == 22 else f"[{address}]:{port}"


def _matches(entry: HostKeyEntry, name: str) -> bool:
    """Compare a host with the names of an entry, plain or hashed."""
    return any(
        HostKeys.hash_host(name, known) == known
        if known.startswith("|1|")
        else known.lower() == name
        for known in entry.hostnames
    )


def parse_known_hosts(text: str, name: str, file: Path) -> KnownKeys:
    """Return the keys of one host. An entry that can't be read is logged and skipped."""
    trusted, revoked = [], []
    for number, raw in enumerate(text.splitlines(), start=1):
        line = re.sub(r"[ \t]+", " ", raw.strip())
        if not line or line.startswith("#"):
            continue
        keys = trusted
        if line.startswith("@"):
            marker, _, line = line.partition(" ")
            if marker != "@revoked":
                # `@cert-authority`: paramiko does not check host certificates.
                continue
            keys = revoked
        try:
            entry = HostKeyEntry.from_line(line, number)
            matches = entry is not None and _matches(entry, name)
        except (
            InvalidHostKey,
            paramiko.SSHException,
            binascii.Error,
            AssertionError,
            IndexError,
            ValueError,
        ) as error:
            log.bind(file=str(file), line=number, error=repr(error)).warning(
                "Skipped an unreadable entry of the SSH known hosts file"
            )
            continue
        if matches:
            keys.append(entry.key)
    return KnownKeys(tuple(trusted), tuple(revoked))


def _known(key: paramiko.PKey, keys: t.Iterable[paramiko.PKey]) -> bool:
    return any(key.asbytes() == other.asbytes() for other in keys)


class HostKeyCheck:
    """Check the key of one host."""

    def __init__(self, config: "SshHostKeys", address: str, port: int) -> None:
        """Name the host after its configured address, not a tunnel's local end."""
        self.accept_new = config.mode == "accept_new"
        self.file = config.file
        self.name = host_name(address, port)

    def _error(self, reason: str, key: t.Optional[paramiko.PKey] = None) -> HostKeyError:
        presented = f" It presented {key.get_name()} {key.fingerprint}." if key else ""
        return HostKeyError(f"{self.name}: {reason}.{presented} Known hosts file: {self.file}")

    def read(self) -> KnownKeys:
        """Read the host's keys. The file is read for each session, so edits apply at once."""
        try:
            text = self.file.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError as error:
            if self.accept_new:
                return KnownKeys((), ())
            raise self._error("the known hosts file does not exist") from error
        except OSError as error:
            raise self._error(f"the known hosts file can't be read ({error.strerror})") from error
        return parse_known_hosts(text, self.name, self.file)

    def _accepted(self, key: paramiko.PKey, known: KnownKeys) -> bool:
        """Return `False` for a host without any key, and raise if the key is refused."""
        if _known(key, known.revoked):
            raise self._error("the host key is revoked", key)
        if _known(key, known.trusted):
            return True
        if known.trusted:
            raise self._error(
                "the host key changed. Either the host was reinstalled or replaced, "
                "or another machine answers in its place",
                key,
            )
        return False

    def _record(self, key: paramiko.PKey) -> None:
        """Add the key of a new host, unless another worker just added one."""
        try:
            descriptor = os.open(self.file, os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o600)
            with os.fdopen(descriptor, "r+b") as file:
                # Released when the file closes.
                fcntl.flock(file, fcntl.LOCK_EX)
                content = file.read()
                text = content.decode("utf-8", errors="replace")
                if self._accepted(key, parse_known_hosts(text, self.name, self.file)):
                    return
                start = "\n" if content and not content.endswith(b"\n") else ""
                file.write(f"{start}{HostKeyEntry([self.name], key).to_line()}".encode())
                file.flush()
                os.fsync(file.fileno())
        except OSError as error:
            raise self._error(
                f"the key of this new host can't be recorded ({error.strerror})", key
            ) from error
        log.bind(host=self.name, key_type=key.get_name(), fingerprint=key.fingerprint).warning(
            "Recorded the SSH host key of a new host"
        )

    def verify(self, key: paramiko.PKey) -> None:
        """Raise `HostKeyError` unless the host may be trusted with a login."""
        if self._accepted(key, self.read()):
            return
        if not self.accept_new:
            raise self._error("the host is not in the known hosts file", key)
        self._record(key)

    def preferred(self, algorithms: t.Tuple[str, ...]) -> t.Tuple[str, ...]:
        """Put the algorithms of the host's known keys first.

        A server has several keys and presents the one the client prefers, which may not be
        the one in the file.
        """
        types = {key.get_name() for key in self.read().trusted}
        known = [
            a for a in algorithms if a in types or ("ssh-rsa" in types and a in RSA_ALGORITHMS)
        ]
        return (*known, *(a for a in algorithms if a not in known))


def verified_transport(
    base: t.Type[paramiko.Transport], config: "SshHostKeys", address: str, port: int
) -> t.Type[paramiko.Transport]:
    """Return a transport class that checks the host's key before any login."""
    if config.mode == "ignore":
        return base
    check = HostKeyCheck(config, address, port)

    class VerifiedTransport(base):
        """Transport to one host, whose key is checked."""

        _preferred_keys = check.preferred(base._preferred_keys)

        def start_client(self, event=None, timeout=None):
            """Exchange keys, then check the host's."""
            if event is not None:
                raise NotImplementedError("The host key check needs a blocking key exchange")
            super().start_client(timeout=timeout)
            try:
                check.verify(self.get_remote_server_key())
            except BaseException:
                self.close()
                raise

    return VerifiedTransport
