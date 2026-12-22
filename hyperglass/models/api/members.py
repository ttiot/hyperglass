"""Models exchanged between a portal, its members and the portal's UI."""

# Standard Library
import typing as t

# Third Party
from pydantic import Field, HttpUrl, BaseModel, ConfigDict, IPvAnyAddress, IPvAnyNetwork

# Project
from hyperglass.util import snake_to_camel

# Local
from ..ui import UIDevices, UILocation, UIDirective
from .query import QueryType, QueryTarget, QueryLocation
from ..config.members import MEMBER_ID_PATTERN

__all__ = ("Catalogue", "Heartbeat", "HeartbeatReply", "MemberLogo", "RelayQuery")

LogoType = t.Literal["image/svg+xml", "image/png", "image/jpeg", "image/webp", "image/gif"]


class PeerModel(BaseModel):
    """Data from another instance, which can run another version.

    Unknown fields are ignored, so a newer member can register with an older portal.
    """

    model_config = ConfigDict(extra="ignore", alias_generator=snake_to_camel, populate_by_name=True)


class Heartbeat(PeerModel):
    """A member's registration and sign of life: both are the same request."""

    id: str = Field(pattern=MEMBER_ID_PATTERN)
    name: str = Field(min_length=1, max_length=64)
    # Proves the identity of a registered member. The portal stores its hash.
    key: str = Field(min_length=32, max_length=128)
    address: t.Optional[HttpUrl] = None
    port: int = Field(8001, ge=1, le=65535)
    version: str = Field(max_length=32)
    description: str = Field("", max_length=256)
    maintenance: t.Optional[str] = Field(None, max_length=256)


class HeartbeatReply(PeerModel):
    """The portal's answer to a sign of life."""

    status: t.Literal["pending", "registered"]
    keepalive: int = Field(ge=1, le=3600)


class CatalogueDirective(UIDirective):
    """A member's query type."""

    model_config = ConfigDict(extra="ignore")

    retain: bool = False


class CatalogueLocation(UILocation):
    """A member's device."""

    model_config = ConfigDict(extra="ignore")

    directives: t.List[CatalogueDirective] = []


class CatalogueGroup(UIDevices):
    """A member's device group."""

    model_config = ConfigDict(extra="ignore")

    locations: t.List[CatalogueLocation] = []


class MemberLogo(PeerModel):
    """A member's logo, base64-encoded."""

    media_type: LogoType
    data: str = Field(max_length=400_000)


class Catalogue(PeerModel):
    """What a member offers: read by the portal, which also shows it can reach the member."""

    organization: str = Field("", max_length=256)
    primary_asn: str = Field("", max_length=32)
    devices: t.List[CatalogueGroup] = []
    logos: t.Dict[t.Literal["light", "dark"], MemberLogo] = {}
    # ID of the device to query when the portal asks every member.
    reference: t.Optional[str] = None
    prefixes: t.List[IPvAnyNetwork] = Field([], max_length=10_000)
    probe: t.Optional[IPvAnyAddress] = None


class RelayQuery(PeerModel):
    """A query the portal sends to a member, which validates it as its own."""

    query_location: QueryLocation
    query_target: t.Union[t.List[QueryTarget], QueryTarget]
    query_type: QueryType
    query_variables: t.Dict[str, str] = {}
    force: bool = False
