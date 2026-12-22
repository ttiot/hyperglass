"""Run identical queries that arrive together only once.

The first query takes a lease next to its cached result, `<cache key>.run`, and runs. The
same query sent meanwhile, to any worker, waits and is answered from the cache. If the run
fails, the waiting queries get its error: running them one after the other would keep each
client waiting for all the failures before its own.
"""

# Standard Library
import typing as t
import asyncio
from uuid import uuid4

# Third Party
from redis.exceptions import RedisError

# Project
from hyperglass.log import log
from hyperglass.exceptions import PublicHyperglassError
from hyperglass.exceptions.public import DeviceTimeout

if t.TYPE_CHECKING:
    # Standard Library
    from types import TracebackType

    # Project
    from hyperglass.state.redis import RedisManager
    from hyperglass.models.config.params import Params
    from hyperglass.models.config.devices import Device

T = t.TypeVar("T")

# Seconds between two looks at the run a query waits for.
POLL_INTERVAL = 0.2

# Seconds a lease outlives the request's own deadline. It then only expires when its worker
# died, and a waiting query takes over.
LEASE_MARGIN = 5

# Seconds an error stays readable for the queries that waited for it.
FAILURE_SECONDS = 10

# Delete the lease only if this request still holds it.
_RELEASE = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
    return redis.call('DEL', KEYS[1])
end
return 0
"""


class SharedRun:
    """One request's part in the run of a query: it runs it, or waits for the result."""

    def __init__(self, cache: "RedisManager", cache_key: str, params: "Params") -> None:
        """Start without a lease."""
        self.cache = cache
        self.cache_key = cache_key
        self.lease_key = cache.key(f"{cache_key}.run")
        # The deadline `_execute_query` gives a run, counted from now.
        self.timeout = params.request_timeout - 1
        self.ttl = max(params.request_timeout, 1) + LEASE_MARGIN
        self.token: t.Optional[str] = None
        # Set when this request waited: its own run then has only the time left.
        self.deadline: t.Optional[float] = None

    def _cached(self) -> bool:
        return bool(self.cache.get_map(self.cache_key, "output"))

    def _failure_key(self, token: str) -> str:
        return f"{self.cache_key}.failure.{token}"

    def _leader(self) -> t.Optional[str]:
        value = self.cache.instance.get(self.lease_key)
        return value.decode() if isinstance(value, bytes) else value

    def _raise_failure(self, token: str) -> None:
        """Raise the error of the run this request waited for, if it left one."""
        failure = self.cache.get(self._failure_key(token))
        if failure is None:
            return
        error_type, attributes = failure
        # Not through `__init__`, which formats the message from objects of the other request.
        error = error_type.__new__(error_type)
        error.__dict__.update(attributes)
        raise error

    def _lead(self) -> bool:
        """Take the lease, unless another request holds it."""
        token = uuid4().hex
        if not self.cache.instance.set(self.lease_key, token, nx=True, ex=self.ttl):
            return False
        self.token = token
        return True

    async def follow(self, device: "Device") -> bool:
        """Return `True` once another request cached the result, `False` to run the query.

        On `False` this request holds the lease, to be released by leaving the `with` block.
        """
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.timeout
        leader = None
        while True:
            current = self._leader()
            if leader is not None and current != leader:
                self._raise_failure(leader)
            if current is None and self._lead():
                # The other run may have ended after this request looked in the cache.
                if not self._cached():
                    return False
                self._release()
                return True
            if self._cached():
                return True
            if current is not None and self.deadline is None:
                log.bind(cache_key=self.cache_key).debug("Waiting for an identical query")
                self.deadline = deadline
            leader = current or leader
            if loop.time() >= deadline:
                raise DeviceTimeout(
                    error=TimeoutError("An identical query did not finish"), device=device
                )
            await asyncio.sleep(POLL_INTERVAL)

    async def run(self, query: t.Awaitable[T], device: "Device") -> T:
        """Run the query within what is left of the request timeout after waiting."""
        if self.deadline is None:
            return await query
        limit = asyncio.timeout_at(self.deadline)
        try:
            async with limit:
                return await query
        except TimeoutError as error:
            if not limit.expired():
                raise
            raise DeviceTimeout(error=error, device=device) from error

    def _release(self) -> None:
        if self.token is None:
            return
        try:
            self.cache.instance.eval(_RELEASE, 1, self.lease_key, self.token)
        except RedisError as error:
            # Keep the query's result or error. The lease still expires.
            log.bind(cache_key=self.cache_key, error=str(error)).error(
                "Failed to release the lease of a query"
            )
        self.token = None

    def _share_failure(self, error: PublicHyperglassError) -> None:
        """Leave the error for the queries that wait, before the lease ends."""
        key = self._failure_key(self.token)
        try:
            self.cache.set(key, (type(error), dict(error.__dict__)))
            self.cache.expire(key, expire_in=FAILURE_SECONDS)
        except RedisError as redis_error:
            log.bind(cache_key=self.cache_key, error=str(redis_error)).error(
                "Failed to share a query's error with identical queries"
            )

    def __enter__(self) -> "SharedRun":
        """Enter the part of the request that runs the query and caches its result."""
        return self

    def __exit__(
        self,
        _: t.Optional[t.Type[BaseException]],
        error: t.Optional[BaseException],
        __: t.Optional["TracebackType"],
    ) -> None:
        """Release the lease. An unexpected error is not shared: a waiting query then runs."""
        if self.token is not None and isinstance(error, PublicHyperglassError):
            self._share_failure(error)
        self._release()
