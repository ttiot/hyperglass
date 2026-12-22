"""Routes between a portal and its members, and the portal's routes for its UI.

A portal has `PORTAL_HANDLERS`, registered with `members.enable`. A member has
`portal_catalogue`, registered with `portal`.
"""

# Standard Library
import re
import hmac
import time
import base64
import typing as t
import asyncio
import ipaddress

# Third Party
import httpx
from litestar import Request, Response, get, post
from litestar.di import Provide
from litestar.exceptions import HTTPException, NotAuthorizedException
from litestar.background_tasks import BackgroundTask

# Project
from hyperglass.log import log
from hyperglass.state import HyperglassState, keys
from hyperglass.models.ui import UIMember, UIMemberList, UIMemberEvent, UILocationMember
from hyperglass.members.member import build_catalogue
from hyperglass.members.registry import MemberBlocked, IdentityMismatch
from hyperglass.exceptions.public import MemberTimeout, MemberNotFound, MemberUnavailable
from hyperglass.models.api.members import Heartbeat, RelayQuery, HeartbeatReply

# Local
from .quota import query_limit_guard
from .state import get_state
from .metrics import record_member_query
from .client_address import client_address
from .error_handlers import not_found_handler

if t.TYPE_CHECKING:
    # Third Party
    from litestar.handlers import BaseRouteHandler
    from litestar.connection import ASGIConnection

    # Project
    from hyperglass.members.portal import PortalService
    from hyperglass.members.registry import Member
    from hyperglass.models.config.params import Params
    from hyperglass.models.config.members import Portal, Members

__all__ = ("PORTAL_HANDLERS", "portal_catalogue")

# Joins a member's id, which can't contain it, and its device's id in the ids the UI uses.
SEPARATOR = ":"

# States in which visitors see a member. The others are for the administrator only.
VISIBLE = ("up", "maintenance", "degraded", "down")

# Events visitors see. The others are an administrator's decisions.
PUBLIC_EVENTS = t.get_args(UIMemberEvent.model_fields["kind"].annotation)

# Latest events the page gets.
MAX_EVENTS = 50

_NO_STORE = {"Cache-Control": "no-store"}


def _check_token(connection: "ASGIConnection", config: t.Union["Portal", "Members"]) -> None:
    """Refuse a request without the token the portal and its members share."""
    scheme, _, given = connection.headers.get("authorization", "").partition(" ")
    try:
        expected = config.read_token()
    except ValueError as error:
        log.bind(error=str(error)).error("Can't check a portal token")
        raise HTTPException(status_code=503) from None
    if scheme.lower() != "bearer" or not hmac.compare_digest(
        given.strip().encode(), expected.encode()
    ):
        peer = connection.client.host if connection.client else None
        log.bind(peer=peer, path=connection.url.path).warning("Refused a wrong portal token")
        raise NotAuthorizedException("Wrong or missing token")


def member_guard(connection: "ASGIConnection", _: "BaseRouteHandler") -> None:
    """On the portal: accept its members only."""
    _check_token(connection, connection.app.state.portal.config)


def portal_guard(connection: "ASGIConnection", _: "BaseRouteHandler") -> None:
    """On a member: accept its portal only."""
    _check_token(connection, connection.app.state.portal_config)


def _peer_url(request: Request, params: "Params", port: int) -> str:
    """Return the address of a member that did not give its own."""
    try:
        address = ipaddress.ip_address(client_address(request, params.web.client_ip))
    except ValueError:
        raise HTTPException(
            status_code=400, detail="Set 'portal.address': this member's address is unknown"
        ) from None
    host = f"[{address}]" if address.version == 6 else str(address)
    return f"http://{host}:{port}"


@post(
    "/api/members/heartbeat",
    dependencies={"_state": Provide(get_state)},
    guards=[member_guard],
    request_max_body_size=16384,
    status_code=200,
    include_in_schema=False,
)
async def member_heartbeat(_state: HyperglassState, request: Request, data: Heartbeat) -> Response:
    """Register a member, or record that it is alive."""
    portal: "PortalService" = request.app.state.portal
    if data.address is not None:
        url = str(data.address)
    else:
        url = _peer_url(request, _state.params, data.port)
    try:
        member, check = await asyncio.to_thread(portal.registry.register, data, url)
    except IdentityMismatch:
        log.bind(member=data.id, url=url).warning("Refused a member: its key does not match")
        raise HTTPException(
            status_code=409,
            detail=f"'{data.id}' is already registered by another instance. Choose another "
            "'portal.id', or remove that member from the portal.",
        ) from None
    except MemberBlocked:
        raise HTTPException(status_code=403, detail="This member is blocked") from None
    reply = HeartbeatReply(
        status="registered" if member.approved else "pending", keepalive=portal.config.keepalive
    )
    return Response(
        reply.model_dump(by_alias=True),
        # At once, so a new member can be used now rather than at the next interval.
        background=BackgroundTask(portal.check, member) if check else None,
    )


@get(
    "/api/portal/catalogue",
    dependencies={"_state": Provide(get_state)},
    guards=[portal_guard],
    include_in_schema=False,
)
async def portal_catalogue(_state: HyperglassState, request: Request) -> Response:
    """Describe this member to its portal."""
    body, etag = await asyncio.to_thread(build_catalogue, _state)
    headers = {"ETag": etag, "Cache-Control": "private, no-cache"}
    if request.headers.get("if-none-match") == etag:
        return Response(None, status_code=304, headers=headers)
    return Response(body, media_type="application/json", headers=headers)


def _ui_member(portal: "PortalService", member: "Member", now: float) -> UIMember:
    """Describe a member to the UI, its devices under ids and groups of their own."""
    state = portal.registry.state(member, now)
    catalogue = portal.registry.catalogue(member.id) or {}
    owner = UILocationMember(id=member.id, name=member.name, available=state == "up")
    reference = catalogue.get("reference")
    devices = []
    for group in catalogue.get("devices", []):
        label = f"{member.name} / {group['group']}" if group.get("group") else member.name
        devices.append(
            {
                "group": label,
                "locations": [
                    {
                        **location,
                        "id": f"{member.id}{SEPARATOR}{location['id']}",
                        "group": label,
                        # A path on the member, which the portal doesn't have.
                        "avatar": None,
                        "member": owner,
                    }
                    for location in group["locations"]
                ],
            }
        )
    return UIMember(
        id=member.id,
        name=member.name,
        description=member.description,
        organization=catalogue.get("organization", ""),
        primary_asn=catalogue.get("primary_asn", ""),
        url=member.url,
        version=member.version,
        state=state,
        maintenance=member.maintenance,
        last_seen=max(0, int(now - member.last_seen)),
        locations=sum(len(group["locations"]) for group in devices),
        logos=list(catalogue.get("logos", {})),
        reference=f"{member.id}{SEPARATOR}{reference}" if reference else None,
        prefixes=catalogue.get("prefixes", []),
        probe=catalogue.get("probe"),
        devices=devices,
    )


def _list_members(portal: "PortalService") -> bytes:
    now = time.time()
    known = portal.registry.all()
    hidden = {m.id for m in known if portal.registry.state(m, now) not in VISIBLE}
    members = [_ui_member(portal, member, now) for member in known if member.id not in hidden]
    events = [
        # Without the detail, which can hold an address or an error.
        UIMemberEvent(
            id=event.id, name=event.name, kind=event.kind, age=max(0, int(now - event.at))
        )
        for event in portal.registry.events(MAX_EVENTS)
        if event.kind in PUBLIC_EVENTS and event.member not in hidden
    ]
    return UIMemberList(members=members, events=events).model_dump_json(by_alias=True).encode()


@get("/api/members", include_in_schema=False)
async def members_list(request: Request) -> Response:
    """List the members, their state and what they offer."""
    body = await asyncio.to_thread(_list_members, request.app.state.portal)
    return Response(body, media_type="application/json", headers=_NO_STORE)


async def _visible_member(portal: "PortalService", member_id: str) -> "Member":
    member = await asyncio.to_thread(portal.registry.get, member_id)
    if member is None or portal.registry.state(member) not in VISIBLE:
        raise MemberNotFound(member_id)
    return member


@get(
    "/api/members/{member_id:str}/logo/{mode:str}",
    exception_handlers={MemberNotFound: not_found_handler},
    include_in_schema=False,
)
async def member_logo(request: Request, member_id: str, mode: str) -> Response:
    """Return a member's logo: a visitor's browser may not reach the member."""
    portal: "PortalService" = request.app.state.portal
    member = await _visible_member(portal, member_id)
    catalogue = await asyncio.to_thread(portal.registry.catalogue, member.id) or {}
    logo = catalogue.get("logos", {}).get(mode)
    if logo is None:
        raise MemberNotFound(member_id)
    return Response(
        base64.b64decode(logo["data"]),
        media_type=logo["media_type"],
        headers={
            "Cache-Control": "public, max-age=3600",
            # An SVG file can hold scripts. Opened on its own, it must not run them here.
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
            "X-Content-Type-Options": "nosniff",
        },
    )


def _has_device(catalogue: t.Optional[t.Dict[str, t.Any]], device_id: str) -> bool:
    return any(
        location["id"] == device_id
        for group in (catalogue or {}).get("devices", [])
        for location in group["locations"]
    )


def _relayed(response: httpx.Response) -> t.Dict[str, t.Any]:
    """Read a member's answer, which must be a JSON object."""
    body = response.json()
    if not isinstance(body, dict):
        raise ValueError("not a JSON object")
    return body


@post(
    "/api/members/{member_id:str}/query",
    dependencies={"_state": Provide(get_state)},
    exception_handlers={MemberNotFound: not_found_handler},
    request_max_body_size=1024 * 1024,
    status_code=200,
    include_in_schema=False,
)
async def member_query(
    _state: HyperglassState, request: Request, member_id: str, data: RelayQuery
) -> Response:
    """Send a query to a member and return its answer.

    The member applies its own rules, limits and cache. The portal's `query_limit` applies
    first, as for its own devices.
    """
    portal: "PortalService" = request.app.state.portal
    params = _state.params
    member = await _visible_member(portal, member_id)
    if portal.registry.state(member) != "up":
        record_member_query(member.id, "unavailable")
        raise MemberUnavailable(member=member.name)
    catalogue = await asyncio.to_thread(portal.registry.catalogue, member.id)
    if not _has_device(catalogue, data.query_location):
        raise MemberNotFound(f"{member_id}{SEPARATOR}{data.query_location}")
    await query_limit_guard(request, params)

    _log = log.bind(member=member.id, location=data.query_location, type=data.query_type)
    started = time.monotonic()
    try:
        response = await portal.relay(
            member,
            data,
            client=client_address(request, params.web.client_ip),
            timeout=params.request_timeout - 1,
        )
        body = _relayed(response)
    except httpx.ReadTimeout:
        record_member_query(member.id, "timeout")
        _log.warning("Member did not answer in time")
        raise MemberTimeout() from None
    except (httpx.HTTPError, ValueError) as error:
        record_member_query(member.id, "unavailable")
        _log.bind(error=repr(error)).warning("Can't query member")
        raise MemberUnavailable(member=member.name) from None

    elapsed = time.monotonic() - started
    record_member_query(member.id, "success" if response.is_success else "error", elapsed)
    _log.bind(status=response.status_code, runtime=round(elapsed, 3)).info("Member answered")
    headers = dict(_NO_STORE)
    if "retry-after" in response.headers:
        headers["Retry-After"] = response.headers["retry-after"]
    return Response(body, status_code=response.status_code, headers=headers)


@get(
    "/api/members/{member_id:str}/query/{query_id:str}/enrichment",
    exception_handlers={MemberNotFound: not_found_handler},
    include_in_schema=False,
)
async def member_enrichment(request: Request, member_id: str, query_id: str) -> Response:
    """Return the enrichment of a member's result."""
    portal: "PortalService" = request.app.state.portal
    # The id goes into the address of a request to the member.
    if not re.fullmatch(keys.QUERY_ID_PATTERN, query_id):
        return Response({"status": "not_found"})
    member = await _visible_member(portal, member_id)
    try:
        response = await portal.enrichment(member, query_id)
        body = _relayed(response)
    except (httpx.HTTPError, ValueError):
        raise MemberUnavailable(member=member.name) from None
    return Response(body, status_code=response.status_code, headers=_NO_STORE)


PORTAL_HANDLERS = (member_heartbeat, members_list, member_logo, member_query, member_enrichment)
