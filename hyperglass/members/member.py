"""A member's side: register with the portal, and describe what this instance offers."""

# Standard Library
import os
import json
import base64
import typing as t
import asyncio
import hashlib
import secrets
import mimetypes
from pathlib import Path

# Third Party
import httpx
from pydantic import ValidationError

# Project
from hyperglass.log import log
from hyperglass.state import use_state
from hyperglass.constants import __version__
from hyperglass.exceptions.private import ConfigError
from hyperglass.models.api.members import Heartbeat, HeartbeatReply
from hyperglass.models.config.members import member_id

# Local
from .http import bearer, endpoint, create_client
from .periodic import Periodic

if t.TYPE_CHECKING:
    # Project
    from hyperglass.state import HyperglassState
    from hyperglass.models.ui import UIDevices
    from hyperglass.models.config.params import Params
    from hyperglass.models.config.members import Portal

__all__ = (
    "HeartbeatSender",
    "build_catalogue",
    "heartbeat_task",
    "read_key",
    "reference_device",
)

# Bytes. A bigger logo is left out.
MAX_LOGO_SIZE = 256 * 1024

# Seconds between attempts until the portal answers and sets the interval.
FIRST_INTERVAL = 10


def read_key(path: Path) -> str:
    """Return this member's key, created the first time. Only its owner can read it."""
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        key = path.read_text().strip()
        if len(key) < 32:
            raise ValueError(f"{path} doesn't hold a member key") from None
        return key
    with os.fdopen(descriptor, "w") as file:
        key = secrets.token_urlsafe(32)
        file.write(f"{key}\n")
    log.bind(path=str(path)).info("Created this member's key")
    return key


def _logo(path: Path) -> t.Optional[t.Dict[str, str]]:
    """Encode a logo, or return `None` when it can't be sent."""
    try:
        if path.stat().st_size > MAX_LOGO_SIZE:
            log.bind(path=str(path)).debug("Logo not sent to the portal: too large")
            return None
        data = path.read_bytes()
    except OSError as error:
        log.bind(path=str(path), error=str(error)).warning("Logo not sent to the portal")
        return None
    media_type, _ = mimetypes.guess_type(path.name)
    return {"mediaType": media_type or "", "data": base64.b64encode(data).decode()}


def reference_device(params: "Params", devices: t.Iterable["UIDevices"]) -> t.Optional[str]:
    """Return the ID of the device `portal.reference` names.

    Raises:
        ConfigError: There is no such device.
    """
    if params.portal is None or params.portal.reference is None:
        return None
    wanted = params.portal.reference
    for group in devices:
        for location in group.locations:
            if wanted in (location.id, location.name):
                return location.id
    raise ConfigError("portal.reference: no device is named '{name}'", name=wanted)


def build_catalogue(state: "HyperglassState") -> t.Tuple[bytes, str]:
    """Describe what this instance offers, as JSON, with its ETag.

    It has the same devices and query types as the web page: no address or credential.
    """
    params = state.params
    logos = {"light": _logo(params.web.logo.light), "dark": _logo(params.web.logo.dark)}
    allowed = ("image/svg+xml", "image/png", "image/jpeg", "image/webp", "image/gif")
    catalogue = {
        "organization": params.org_name,
        "primaryAsn": params.primary_asn,
        "reference": reference_device(params, state.ui_params.devices),
        "prefixes": [str(prefix) for prefix in params.portal.prefixes] if params.portal else [],
        "probe": str(params.portal.probe) if params.portal and params.portal.probe else None,
        "devices": [
            group.model_dump(mode="json", by_alias=True) for group in state.ui_params.devices
        ],
        "logos": {
            mode: logo
            for mode, logo in logos.items()
            if logo is not None and logo["mediaType"] in allowed
        },
    }
    body = json.dumps(catalogue, sort_keys=True).encode()
    return body, f'"{hashlib.sha256(body).hexdigest()}"'


class HeartbeatSender:
    """Send this member's registration and signs of life to its portal."""

    def __init__(self, config: "Portal", *, port: int) -> None:
        """Prepare the first request."""
        self.config = config
        self.port = port
        self.task: t.Optional[Periodic] = None
        # Log a change only: a portal that is down would otherwise fill the log.
        self._last: t.Optional[str] = None

    def _report(self, status: str, message: str, *, failed: bool = False, **extra: t.Any) -> None:
        changed, self._last = status != self._last, status
        logger = log.bind(portal=str(self.config.url), **extra)
        if not changed:
            logger.debug(message)
        elif failed:
            logger.error(message)
        else:
            logger.info(message)

    def heartbeat(self) -> Heartbeat:
        """Describe this member."""
        name = self.config.name or use_state("params").site_title
        identity = self.config.id or member_id(name)
        if not identity:
            raise ValueError("set 'portal.id': the name has no ASCII letter or digit")
        return Heartbeat(
            id=identity,
            name=name[:64],
            key=read_key(self.config.key_path),
            address=self.config.address,
            port=self.port,
            version=__version__,
            description=self.config.description,
            maintenance=self.config.maintenance,
        )

    async def send(self) -> None:
        """Send one sign of life. Errors are logged: the next one tries again."""
        try:
            beat = await asyncio.to_thread(self.heartbeat)
            headers = bearer(self.config)
        except (OSError, ValueError) as error:
            self._report(
                f"setup:{error}", "Can't register with the portal", failed=True, error=str(error)
            )
            return
        try:
            async with create_client(self.config) as client:
                response = await client.post(
                    endpoint(self.config.url, "/api/members/heartbeat"),
                    headers=headers,
                    json=beat.model_dump(mode="json", by_alias=True),
                )
        except httpx.HTTPError as error:
            self._report("unreachable", "Portal is unreachable", failed=True, error=repr(error))
            return
        if not response.is_success:
            self._report(
                f"refused:{response.status_code}",
                "Portal refused this member",
                failed=True,
                member=beat.id,
                code=response.status_code,
                reason=_reason(response),
            )
            return
        try:
            reply = HeartbeatReply.model_validate_json(response.content)
        except ValidationError:
            self._report("invalid", "Portal gave an invalid answer", failed=True)
            return
        if self.task is not None:
            self.task.interval = reply.keepalive
        message = (
            "Waiting for an administrator to approve this member"
            if reply.status == "pending"
            else "Registered with the portal"
        )
        self._report(reply.status, message, member=beat.id, keepalive=reply.keepalive)


def _reason(response: httpx.Response) -> str:
    """Return the portal's explanation of a refusal."""
    try:
        return str(response.json()["output"])[:256]
    except (ValueError, KeyError, TypeError):
        return response.reason_phrase


def heartbeat_task(config: "Portal", *, port: int) -> Periodic:
    """Create the task that keeps this member registered. The portal sets its interval."""
    sender = HeartbeatSender(config, port=port)
    sender.task = Periodic("heartbeat", FIRST_INTERVAL, sender.send)
    return sender.task
