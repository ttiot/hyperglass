"""UI Configuration models."""

# Standard Library
import typing as t

# Local
from .main import HyperglassModel
from .config.web import WebPublic
from .config.params import ParamsPublic
from .config.messages import Messages

Alignment = t.Union[t.Literal["left"], t.Literal["center"], t.Literal["right"], None]
StructuredDataField = t.Tuple[str, str, Alignment]


class UIDirective(HyperglassModel):
    """UI: Directive."""

    id: str
    name: str
    field_type: t.Union[str, None]
    groups: t.List[str]
    description: str
    info: t.Optional[str] = None
    options: t.Optional[t.List[t.Dict[str, t.Any]]] = None
    variables: t.List[t.Dict[str, t.Any]] = []
    retain: bool
    multiple: bool = False


class UILocationMember(HyperglassModel):
    """UI: the portal member a location belongs to."""

    id: str
    name: str
    # Whether the portal can send it a query now.
    available: bool


class UILocation(HyperglassModel):
    """UI: Location (Device)."""

    id: str
    name: str
    group: t.Optional[str] = None
    avatar: t.Optional[str] = None
    description: t.Optional[str] = None
    directives: t.List[UIDirective] = []
    # Set on a portal, for the device of a member.
    member: t.Optional[UILocationMember] = None


class UIDevices(HyperglassModel):
    """UI: Devices."""

    group: t.Optional[str] = None
    locations: t.List[UILocation] = []


class UIContent(HyperglassModel):
    """UI: Content."""

    credit: str
    greeting: str


class UICacheRefresh(HyperglassModel):
    """UI: Cache refresh.

    Only `enable`: the UI learns the interval from `refresh_in` on each response.
    """

    enable: bool


class UICache(HyperglassModel):
    """UI: Cache.

    Only what the UI reads. The full `Cache` model would fill in server-only fields,
    such as `refresh.min_interval`, with their defaults rather than the configured values.
    """

    timeout: int
    show_text: bool
    refresh: UICacheRefresh


class UIShare(HyperglassModel):
    """UI: Share. Whether it is enabled and links are remembered, the times a visitor can keep a share for, and the default."""

    enable: bool
    remember_links: bool
    timeout: int
    timeout_choices: t.List[int]


class UIMembers(HyperglassModel):
    """UI: whether this instance is a portal, and how often to read its members."""

    enable: bool = False
    keepalive: int = 30
    lookup: t.Optional[str] = None
    latency: t.Optional[str] = None


MemberState = t.Literal["up", "maintenance", "degraded", "down"]


class UIMember(HyperglassModel):
    """UI: a member of the portal."""

    id: str
    name: str
    description: str
    organization: str
    primary_asn: str
    url: str
    version: str
    state: MemberState
    maintenance: t.Optional[str] = None
    # Seconds since the last sign of life, so the browser's clock doesn't matter.
    last_seen: int
    locations: int
    logos: t.List[t.Literal["light", "dark"]] = []
    # ID of the location to query when every member is asked.
    reference: t.Optional[str] = None
    # The prefixes the member declares, and its address that answers pings.
    prefixes: t.List[str] = []
    probe: t.Optional[str] = None
    devices: t.List[UIDevices] = []


class UIMemberEvent(HyperglassModel):
    """UI: something that happened to a member."""

    id: int
    name: str
    kind: t.Literal[
        "registered",
        "down",
        "back",
        "removed",
        "unreachable",
        "reachable",
        "maintenance",
        "maintenance_ended",
    ]
    # Seconds since it happened.
    age: int


class UIMemberList(HyperglassModel):
    """UI: response of `/api/members`."""

    members: t.List[UIMember]
    # The latest first.
    events: t.List[UIMemberEvent] = []


class UIConstants(HyperglassModel):
    """UI: Backend constants the UI reads instead of repeating them."""

    as_path_enrichment_max_asns: int
    asn_link_url: str
    traceroute_rtt_thresholds: t.Tuple[int, int]
    traceroute_loss_threshold: int


class UIParameters(ParamsPublic, HyperglassModel):
    """UI Configuration Parameters."""

    cache: UICache
    share: UIShare
    members: UIMembers = UIMembers()
    web: WebPublic
    messages: Messages
    version: str
    devices: t.List[UIDevices] = []
    parsed_data_fields: t.Tuple[StructuredDataField, ...]
    content: UIContent
    constants: UIConstants
    developer_mode: bool
