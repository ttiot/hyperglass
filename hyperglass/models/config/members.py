"""Validation models for the portal and its members.

A portal is a Hyperglass instance that queries other instances, its members. A member
sets `portal` and registers itself; the portal sets `members`.
"""

# Standard Library
import re
import typing as t
from pathlib import Path

# Third Party
from pydantic import (
    Field,
    HttpUrl,
    FilePath,
    SecretStr,
    PositiveInt,
    IPvAnyAddress,
    IPvAnyNetwork,
    BeforeValidator,
    field_validator,
    model_validator,
)

# Project
from hyperglass.settings import Settings

# Local
from ..main import HyperglassModel
from .logging import Http

__all__ = ("MEMBER_ID_PATTERN", "Members", "Portal", "member_id")

MEMBER_ID_PATTERN = r"^[a-z0-9][a-z0-9-]{0,62}$"

# A shorter token can be guessed.
MIN_TOKEN_LENGTH = 16

_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}


def _duration(value: t.Any) -> t.Any:
    """Read a duration such as `30s`, `12h`, `7d` or `2w` as seconds."""
    if isinstance(value, str):
        match = re.fullmatch(r"\s*(\d+)\s*([smhdw])\s*", value)
        if match is not None:
            return int(match[1]) * _UNITS[match[2]]
    return value


Duration = t.Annotated[int, BeforeValidator(_duration)]


def member_id(name: str) -> str:
    """Make a member id from a name: `Socle A` gives `socle-a`."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:63].strip("-")


class TokenModel(HyperglassModel):
    """A model with a token, given directly or in a file."""

    token: t.Optional[SecretStr] = None
    # Read each time it is needed, so a rotated token needs no restart.
    token_file: t.Optional[FilePath] = None

    def read_token(self) -> str:
        """Return the token.

        Raises:
            ValueError: There is no token, or it can't be read or is too short. The message
                never contains the token.
        """
        if self.token_file is not None:
            try:
                token = self.token_file.read_text().strip()
            except (OSError, UnicodeDecodeError) as error:
                raise ValueError(
                    f"can't read the token file ({type(error).__name__}): {self.token_file}"
                ) from None
        elif self.token is not None:
            token = self.token.get_secret_value()
        else:
            raise ValueError("set 'token' or 'token_file'")
        if len(token) < MIN_TOKEN_LENGTH or not token.isascii() or not token.isprintable():
            raise ValueError(
                f"the token needs at least {MIN_TOKEN_LENGTH} printable ASCII characters"
            )
        return token

    def _check_token(self) -> None:
        if self.token is not None and self.token_file is not None:
            raise ValueError("set either 'token' or 'token_file', not both")
        self.read_token()


class Portal(TokenModel):
    """The portal this instance registers with, which makes it a member."""

    # The portal's address.
    url: HttpUrl
    # This instance's address, as the portal reaches it. Without it, the portal uses the
    # address the registration comes from, with this instance's port, over HTTP.
    address: t.Optional[HttpUrl] = None
    # The name the portal shows. `site_title` by default.
    name: t.Optional[str] = Field(None, min_length=1, max_length=64)
    # Identifies this member on the portal. Made from the name by default.
    id: t.Optional[str] = Field(None, pattern=MEMBER_ID_PATTERN)
    description: str = Field("", max_length=256)
    # While set, the portal shows this message and sends no query to this member.
    maintenance: t.Optional[str] = Field(None, min_length=1, max_length=256)
    # Name or ID of the device the portal queries when it asks every member at once.
    reference: t.Optional[str] = Field(None, min_length=1)
    # The prefixes this network holds, for the portal to suggest it for their addresses.
    prefixes: t.List[IPvAnyNetwork] = Field([], max_length=10_000)
    # An address of this network that answers pings, for the portal to measure latency.
    probe: t.Optional[IPvAnyAddress] = None
    # Holds the key that proves this member's identity. Created at the first start.
    key_file: t.Optional[Path] = None
    verify_ssl: bool = True
    ca_cert: t.Optional[FilePath] = None

    @model_validator(mode="after")
    def check_portal(self) -> "Portal":
        """Require a usable token."""
        self._check_token()
        return self

    @property
    def key_path(self) -> Path:
        """Path of the file with this member's key."""
        return self.key_file or Settings.app_path / "portal.key"


class Members(TokenModel):
    """The members this instance is the portal of."""

    enable: bool = False
    # `auto` makes a member available when it registers. With `manual`, an administrator
    # first approves it with `hyperglass members approve`.
    approval: t.Literal["auto", "manual"] = "auto"
    # Time between two signs of life of a member.
    keepalive: Duration = Field(30, ge=5, le=3600)
    # Missed signs of life after which a member is down.
    down_after: PositiveInt = 3
    # Time a member stays down before it is removed.
    remove_after: Duration = Field(7 * 86400, ge=60)
    # Name of the query type that asks every member for a route. `null` hides the search.
    lookup: t.Optional[str] = "BGP Route"
    # Name of the query type that measures the latency between members. `null` hides it.
    latency: t.Optional[str] = "Ping"
    # Where to send the members' arrivals, outages, returns and removals.
    webhook: t.Optional[Http] = None
    # SQLite file with the registered members. It must survive a restart.
    database: t.Optional[Path] = None
    verify_ssl: bool = True
    ca_cert: t.Optional[FilePath] = None

    @field_validator("down_after")
    @classmethod
    def check_down_after(cls, value: int) -> int:
        """One late sign of life isn't an outage."""
        if value < 2:
            raise ValueError("members.down_after must be at least 2")
        return value

    @model_validator(mode="after")
    def check_members(self) -> "Members":
        """Require a usable token on a portal."""
        if self.enable:
            self._check_token()
        return self

    @property
    def database_path(self) -> Path:
        """Path of the members database."""
        return self.database or Settings.app_path / "members.db"

    @property
    def down_threshold(self) -> int:
        """Seconds without a sign of life after which a member is down."""
        return self.keepalive * self.down_after
