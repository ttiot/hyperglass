"""Validation model for the SSH host key check."""

# Standard Library
import typing as t
from pathlib import Path

# Third Party
from pydantic import Field, field_validator

# Project
from hyperglass.settings import Settings

# Local
from ..main import HyperglassModel


class SshHostKeys(HyperglassModel):
    """How Hyperglass checks the identity of devices and SSH proxies before it logs in."""

    # `ignore` accepts any key. `accept_new` records the key of a host it does not know, and
    # refuses a different one later. `strict` refuses every host missing from the file.
    mode: t.Literal["ignore", "accept_new", "strict"] = "ignore"
    # OpenSSH known hosts file. A relative path starts from the application directory.
    file: Path = Field(default_factory=lambda: Settings.app_path / "known_hosts")

    @field_validator("file")
    def validate_file(cls, value: Path) -> Path:
        """Resolve a relative path from the application directory."""
        return Settings.app_path / value.expanduser()
