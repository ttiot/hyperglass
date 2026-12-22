"""Manage the members of a portal from the command line."""

# Standard Library
import time
import typing as t

# Third Party
import typer

# Local
from .echo import echo

if t.TYPE_CHECKING:
    # Project
    from hyperglass.members.registry import Registry

members = typer.Typer(help="List and manage the members of this portal", no_args_is_help=True)

MemberID = typer.Argument(..., help="Member ID, as shown by `members list`")


def _registry() -> "Registry":
    """Open the registry named in the configuration file. Redis is not needed."""
    # Project
    from hyperglass.members.registry import Registry
    from hyperglass.configuration.validate import init_params

    config = init_params().members
    if not config.enable:
        echo.error("This instance is not a portal: set 'members.enable'")
        raise typer.Exit(1)
    registry = Registry(config)
    if not registry.path.exists():
        echo.error("No members database at {!s}: start Hyperglass first", registry.path)
        raise typer.Exit(1)
    # This command just started, but the portal didn't: don't give members extra time.
    registry.started = 0
    # A database of an earlier version has no table for the events.
    registry.create()
    return registry


def _apply(done: bool, member_id: str, message: str) -> None:
    if not done:
        echo.error("Member {!s} not found", member_id)
        raise typer.Exit(1)
    echo.success(message, member_id)


def _ago(seconds: float) -> str:
    seconds = max(0, int(seconds))
    for unit, size in (("d", 86400), ("h", 3600), ("m", 60)):
        if seconds >= size:
            return f"{seconds // size}{unit}"
    return f"{seconds}s"


@members.command(name="list")
def _list() -> None:
    """List the members and their state."""
    registry = _registry()
    known = registry.all()
    if not known:
        echo.info("No members")
        return
    now = time.time()
    # Tab-separated, so nothing is cut and lines can be filtered.
    typer.echo("\t".join(("ID", "Name", "State", "Last seen", "Version", "Address", "Error")))
    for member in known:
        row = (
            member.id,
            member.name,
            registry.state(member, now),
            _ago(now - member.last_seen),
            member.version,
            member.url,
            member.error or "",
        )
        typer.echo("\t".join(" ".join(value.split()) for value in row))


@members.command(name="events")
def _events(limit: int = typer.Option(50, min=1, help="Number of events")) -> None:
    """List what happened to the members, the latest first."""
    typer.echo("\t".join(("Date", "ID", "Name", "Event", "Detail")))
    for event in _registry().events(limit):
        date = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(event.at))
        row = (date, event.member, event.name, event.kind, event.detail)
        typer.echo("\t".join(" ".join(value.split()) for value in row))


@members.command(name="approve")
def _approve(member_id: str = MemberID) -> None:
    """Let in a member that waits for approval."""
    _apply(_registry().approve(member_id), member_id, "Approved member {!s}")


@members.command(name="block")
def _block(member_id: str = MemberID) -> None:
    """Refuse a member, even if it registers again."""
    _apply(_registry().block(member_id), member_id, "Blocked member {!s}")


@members.command(name="unblock")
def _unblock(member_id: str = MemberID) -> None:
    """Accept a blocked member again."""
    _apply(_registry().unblock(member_id), member_id, "Unblocked member {!s}")


@members.command(name="remove")
def _remove(member_id: str = MemberID) -> None:
    """Forget a member. One that still runs registers again: use `block` to refuse it."""
    registry = _registry()
    member = registry.get(member_id)
    alive = member is not None and registry.state(member) not in ("down", "blocked")
    _apply(registry.remove(member_id), member_id, "Removed member {!s}")
    if alive:
        echo.warning(
            "{!s} still runs and will register again. To keep it out, use `members block`",
            member_id,
        )
