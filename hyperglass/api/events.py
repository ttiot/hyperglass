"""API Events."""

# Standard Library
import typing as t
import logging

# Third Party
from litestar import Litestar

# Project
from hyperglass.log import stop_worker_logging, configure_worker_logging
from hyperglass.state import use_state

if t.TYPE_CHECKING:
    # Project
    from hyperglass.models.config.logging import Logging

__all__ = ("check_redis", "start_worker_logging", "end_worker_logging")


async def check_redis(_: Litestar) -> t.NoReturn:
    """Ensure Redis is running before starting server."""
    cache = use_state("cache")
    cache.check()


def start_worker_logging(params: "Logging", *, debug: bool) -> t.Callable[[], None]:
    """Create a startup hook that sets up this worker's log file and syslog target.

    Takes the parameters the application was built from, because Redis can lose its state
    before the hook runs, and the first request then rebuilds it.
    """

    def hook() -> None:
        configure_worker_logging(params, level=logging.DEBUG if debug else logging.INFO)

    return hook


async def end_worker_logging(_: Litestar) -> None:
    """Flush this worker's logs before it exits."""
    stop_worker_logging()
