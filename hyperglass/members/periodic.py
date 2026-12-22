"""Run a task at an interval, in one worker at a time."""

# Standard Library
import time
import typing as t
import asyncio

# Project
from hyperglass.log import log
from hyperglass.state import use_state

if t.TYPE_CHECKING:
    # Third Party
    from litestar import Litestar

__all__ = ("Periodic",)


class Periodic:
    """Run a coroutine function every `interval` seconds, in one of the workers.

    Each worker tries at every interval, and the one that takes a short-lived Redis lock
    does the work. When a worker stops, another one takes over at the next interval.
    """

    def __init__(self, name: str, interval: float, run: t.Callable[[], t.Awaitable[None]]) -> None:
        """Prepare the task. It starts with `start`, once the event loop runs."""
        self.name = name
        self.interval = interval
        self.run = run
        self._task: t.Optional["asyncio.Task[None]"] = None

    def _lifetime(self) -> int:
        """Milliseconds the lock lasts: it must be gone at this worker's next try."""
        return max(1, int(self.interval * 900))

    def _take_turn(self) -> bool:
        redis = use_state("redis")
        key = redis.key(f"periodic.{self.name}")
        return bool(redis.instance.set(key, 1, nx=True, px=self._lifetime()))

    def _shorten_turn(self) -> None:
        redis = use_state("redis")
        redis.instance.pexpire(redis.key(f"periodic.{self.name}"), self._lifetime())

    async def tick(self) -> None:
        """Run once, if no other worker did during this interval. Never raises."""
        try:
            if await asyncio.to_thread(self._take_turn):
                interval = self.interval
                await self.run()
                if self.interval < interval:
                    # The run chose a shorter interval: don't hold the lock for the old one.
                    await asyncio.to_thread(self._shorten_turn)
        except Exception as error:  # noqa: BLE001 - the next interval tries again
            log.bind(task=self.name, error=repr(error)).error("Periodic task failed")

    async def _loop(self) -> None:
        # Let the server accept connections: the first run can make the other side call back.
        await asyncio.sleep(min(1, self.interval))
        while True:
            started = time.monotonic()
            await self.tick()
            await asyncio.sleep(max(0.1, self.interval - (time.monotonic() - started)))

    async def start(self, _: "Litestar") -> None:
        """Start with the application."""
        self._task = asyncio.create_task(self._loop())

    async def stop(self, _: "Litestar") -> None:
        """Stop with the application."""
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None
