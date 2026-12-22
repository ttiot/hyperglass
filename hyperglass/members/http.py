"""HTTP client for requests between a portal and its members."""

# Standard Library
import typing as t
import logging

# Third Party
import httpx

# Project
from hyperglass.settings import Settings
from hyperglass.constants import __version__

if t.TYPE_CHECKING:
    # Project
    from hyperglass.models.config.members import Portal, Members

__all__ = ("bearer", "create_client", "endpoint")


def _is_not_heartbeat(record: logging.LogRecord) -> bool:
    """Drop httpx's line for each heartbeat, sent every few seconds: members log the changes."""
    return "/api/members/heartbeat" not in record.getMessage()


logging.getLogger("httpx").addFilter(_is_not_heartbeat)


def create_client(
    config: t.Union["Portal", "Members"], *, timeout: float = 10
) -> httpx.AsyncClient:
    """Create a client that trusts the CAs of the configuration.

    Redirects are not followed: the token must not go to an address nobody configured.
    """
    context = httpx.create_ssl_context(verify=config.verify_ssl)
    if config.verify_ssl:
        for ca_cert in (Settings.ca_cert, config.ca_cert):
            if ca_cert is not None:
                context.load_verify_locations(cafile=str(ca_cert))
    return httpx.AsyncClient(
        verify=context,
        timeout=timeout,
        follow_redirects=False,
        # Shorter than the 5 seconds after which Uvicorn closes an idle connection: a
        # request sent on one at that moment would fail.
        limits=httpx.Limits(max_connections=100, keepalive_expiry=2),
        headers={"User-Agent": f"hyperglass/{__version__}"},
    )


def bearer(config: t.Union["Portal", "Members"]) -> t.Dict[str, str]:
    """Return the header with the token, read now so a rotated token is used."""
    return {"Authorization": f"Bearer {config.read_token()}"}


def endpoint(base: t.Any, path: str) -> str:
    """Join a path to an address, which can itself have a path behind a proxy."""
    return f"{str(base).rstrip('/')}{path}"
