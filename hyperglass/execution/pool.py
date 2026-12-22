"""Threads for blocking device sessions."""

# Standard Library
import typing as t
import asyncio
from contextlib import asynccontextmanager
from concurrent.futures import ThreadPoolExecutor

# Local
from .sessions import current_slot

T = t.TypeVar("T")

# Sessions one worker process runs at once. Others wait, within their request timeout.
MAX_SESSIONS = 32

# Not asyncio's default pool: Redis, the health check and the output parsers run there, and a
# device that stops answering holds its thread until its own timeout.
_executor = ThreadPoolExecutor(max_workers=MAX_SESSIONS, thread_name_prefix="device-session")


async def run_session(function: t.Callable[..., T], *args: t.Any) -> T:
    """Run a blocking device or proxy operation without blocking the event loop."""
    future = _executor.submit(function, *args)
    slot = current_slot.get()
    if slot is not None:
        # The thread can outlive this request, so it keeps the device's session slot itself.
        slot.track(future)
    return await asyncio.wrap_future(future)


@asynccontextmanager
async def session_context(manager: t.ContextManager[T]) -> t.AsyncIterator[T]:
    """Enter and exit a blocking context manager, such as a proxy tunnel, in a session thread.

    If the caller stops waiting while the manager is still entering, it is exited as soon as it
    has entered. A thread can't be interrupted, and an open tunnel would otherwise stay open.
    """

    def leave(*_: t.Any) -> None:
        _executor.submit(manager.__exit__, None, None, None)

    entering = asyncio.get_running_loop().run_in_executor(_executor, manager.__enter__)
    try:
        value = await asyncio.shield(entering)
    except asyncio.CancelledError:
        entering.add_done_callback(lambda done: None if done.exception() else leave())
        raise
    try:
        yield value
    except BaseException:
        # Not awaited: the caller already has its error or its timeout.
        leave()
        raise
    await run_session(manager.__exit__, None, None, None)
