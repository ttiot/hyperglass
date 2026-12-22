"""The portal's side: check the members and send them queries."""

# Standard Library
import time
import typing as t
import asyncio

# Third Party
import httpx
from pydantic import ValidationError
from prometheus_client.core import GaugeMetricFamily
from prometheus_client.registry import Collector

# Project
from hyperglass.log import log
from hyperglass.models.api.members import Catalogue

# Local
from .http import bearer, endpoint, create_client
from .events import send_events
from .registry import Registry

if t.TYPE_CHECKING:
    # Project
    from hyperglass.models.api.members import RelayQuery
    from hyperglass.models.config.members import Members

    # Local
    from .registry import Member

__all__ = ("MembersCollector", "PortalService", "RelayFailed")

# Seconds a member has to describe itself.
CHECK_TIMEOUT = 10

# Members checked at the same time.
MAX_CHECKS = 10


class RelayFailed(Exception):
    """A member did not give a usable answer."""


class PortalService:
    """Check the members of a portal, and send them queries."""

    def __init__(self, config: "Members") -> None:
        """Open the registry of the members."""
        self.config = config
        self.registry = Registry(config)
        self._client: t.Optional[httpx.AsyncClient] = None
        self._loop: t.Optional[asyncio.AbstractEventLoop] = None

    @property
    def client(self) -> httpx.AsyncClient:
        """The client for the members, which keeps its connections open between queries."""
        loop = asyncio.get_running_loop()
        if self._client is None or self._loop is not loop:
            self._client, self._loop = create_client(self.config), loop
        return self._client

    async def close(self, _: t.Any = None) -> None:
        """Close the connections when the application stops."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _fetch_catalogue(self, member: "Member") -> t.Tuple[t.Optional[Catalogue], str]:
        headers = bearer(self.config)
        if member.etag:
            headers["If-None-Match"] = member.etag
        response = await self.client.get(
            endpoint(member.url, "/api/portal/catalogue"), headers=headers, timeout=CHECK_TIMEOUT
        )
        if response.status_code == 304:
            return None, ""
        if response.status_code != 200:
            raise RelayFailed(f"HTTP {response.status_code} from {member.url}")
        # Off the event loop: a large catalogue takes a while to validate.
        catalogue = await asyncio.to_thread(Catalogue.model_validate_json, response.content)
        return catalogue, response.headers.get("etag", "")

    async def check(self, member: "Member") -> None:
        """Read what a member offers, and record whether the portal reaches it."""
        try:
            try:
                catalogue, etag = await self._fetch_catalogue(member)
            except httpx.TransportError:
                # One lost connection isn't an outage.
                catalogue, etag = await self._fetch_catalogue(member)
        except (httpx.HTTPError, RelayFailed, ValidationError, ValueError) as error:
            if isinstance(error, ValidationError):
                message = f"invalid catalogue: {error.error_count()} errors"
            else:
                message = str(error) or type(error).__name__
            logger = log.bind(member=member.id, url=member.url, error=message)
            if member.reachable or member.error != message[:256]:
                logger.warning("Can't reach member")
            await asyncio.to_thread(self.registry.unreachable, member.id, message)
            return
        if not member.reachable:
            log.bind(member=member.id, url=member.url).info("Member is available")
        await asyncio.to_thread(self.registry.reached, member.id, catalogue=catalogue, etag=etag)

    async def sweep(self) -> None:
        """Mark silent members down, remove old ones, and check the others."""
        await asyncio.to_thread(self.registry.expire)
        members = await asyncio.to_thread(self.registry.all)
        slots = asyncio.Semaphore(MAX_CHECKS)

        async def check(member: "Member") -> None:
            async with slots:
                await self.check(member)

        await asyncio.gather(
            *(
                check(member)
                for member in members
                if self.registry.state(member) in ("up", "degraded", "maintenance")
            )
        )
        if self.config.webhook is not None and self.config.webhook.enable:
            await send_events(self.registry, self.config.webhook)

    async def relay(
        self, member: "Member", query: "RelayQuery", *, client: str, timeout: float
    ) -> httpx.Response:
        """Send a query to a member, which checks and answers it as any other client's.

        `client` is the visitor's address, for the member's own rate limit and logs. The
        member reads it if it trusts the portal (`web.client_ip.trusted_proxies`).

        Raises:
            httpx.HTTPError: The member can't be reached or doesn't answer in time.
        """
        return await self.client.post(
            endpoint(member.url, "/api/query"),
            json=query.model_dump(mode="json", by_alias=True),
            headers={"X-Forwarded-For": client},
            timeout=httpx.Timeout(timeout, connect=min(timeout, CHECK_TIMEOUT)),
        )

    async def enrichment(self, member: "Member", query_id: str) -> httpx.Response:
        """Read the enrichment of a member's query result."""
        return await self.client.get(
            endpoint(member.url, f"/api/query/{query_id}/enrichment"), timeout=CHECK_TIMEOUT
        )


class MembersCollector(Collector):
    """Report the state of the members when Prometheus reads the metrics."""

    def __init__(self, registry: Registry) -> None:
        """Read the members from the portal's registry."""
        self.registry = registry

    def describe(self) -> t.List[t.Any]:
        """Declare no metric up front, so registering this doesn't read the database."""
        return []

    def collect(self) -> t.Iterator[GaugeMetricFamily]:
        """Yield each member's state and the age of its last sign of life."""
        up = GaugeMetricFamily(
            "hyperglass_member_up",
            "Whether the portal can send queries to the member.",
            labels=("member",),
        )
        info = GaugeMetricFamily(
            "hyperglass_member_info",
            "The member's state and version. The value is always 1.",
            labels=("member", "state", "version"),
        )
        seen = GaugeMetricFamily(
            "hyperglass_member_last_seen_seconds",
            "Seconds since the member's last sign of life.",
            labels=("member",),
        )
        try:
            members = self.registry.all()
        except Exception as error:  # noqa: BLE001 - the other metrics must stay readable
            log.bind(error=repr(error)).error("Can't read the members for the metrics")
            members = []
        now = time.time()
        for member in members:
            state = self.registry.state(member, now)
            up.add_metric((member.id,), float(state == "up"))
            info.add_metric((member.id, state, member.version), 1)
            seen.add_metric((member.id,), max(0, now - member.last_seen))
        yield from (up, info, seen)
