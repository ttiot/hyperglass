"""The members a portal knows.

They are stored in SQLite rather than Redis, which Hyperglass treats as disposable: a
member an administrator blocked must stay blocked after Redis is replaced. Each call
opens its own connection, so every worker, thread and CLI command can use the file.
"""

# Standard Library
import hmac
import json
import time
import typing as t
import hashlib
import sqlite3
from pathlib import Path
from contextlib import contextmanager
from dataclasses import dataclass

# Project
from hyperglass.log import log

if t.TYPE_CHECKING:
    # Project
    from hyperglass.models.api.members import Catalogue, Heartbeat
    from hyperglass.models.config.members import Members

__all__ = ("IdentityMismatch", "Member", "MemberBlocked", "Registry", "State")

State = t.Literal["pending", "up", "maintenance", "degraded", "down", "blocked"]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS members (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    key_hash TEXT NOT NULL,
    version TEXT NOT NULL,
    description TEXT NOT NULL,
    maintenance TEXT,
    approved INTEGER NOT NULL,
    blocked INTEGER NOT NULL DEFAULT 0,
    registered_at REAL NOT NULL,
    last_seen REAL NOT NULL,
    down_since REAL,
    reachable INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    etag TEXT,
    catalogue TEXT
);
"""

_COLUMNS = (
    "id, name, url, version, description, maintenance, approved, blocked, registered_at, "
    "last_seen, down_since, reachable, error, etag"
)


class IdentityMismatch(Exception):
    """Another instance already registered this member id, with another key."""


class MemberBlocked(Exception):
    """An administrator blocked this member."""


@dataclass(frozen=True)
class Member:
    """A registered member, without its catalogue."""

    id: str
    name: str
    url: str
    version: str
    description: str
    maintenance: t.Optional[str]
    approved: bool
    blocked: bool
    registered_at: float
    last_seen: float
    down_since: t.Optional[float]
    reachable: bool
    error: t.Optional[str]
    etag: t.Optional[str]

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Member":
        """Create a member from its row."""
        values = {key: row[key] for key in cls.__dataclass_fields__}
        for key in ("approved", "blocked", "reachable"):
            values[key] = bool(values[key])
        return cls(**values)


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


class Registry:
    """The registered members, and the state of each."""

    def __init__(self, config: "Members") -> None:
        """Use the database of a portal's configuration."""
        self.config = config
        self.path: Path = config.database_path
        # A portal that was stopped heard from nobody: give its members the time to send
        # their next sign of life before it calls them down.
        self.started = time.time()

    @contextmanager
    def _connect(self) -> t.Iterator[sqlite3.Connection]:
        """Open the database in a transaction, committed unless an error is raised."""
        connection = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.execute("COMMIT")
        except BaseException:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()

    @contextmanager
    def _read(self) -> t.Iterator[sqlite3.Connection]:
        """Open the database to read, without waiting for a writer to finish."""
        connection = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        try:
            connection.row_factory = sqlite3.Row
            yield connection
        finally:
            connection.close()

    def create(self) -> None:
        """Create the database if it does not exist. Only its owner can read it."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch(mode=0o600, exist_ok=True)
        with self._connect() as db:
            db.execute(_SCHEMA)

    def state(self, member: Member, now: t.Optional[float] = None) -> State:
        """Return the state of a member."""
        now = time.time() if now is None else now
        if member.blocked:
            return "blocked"
        if not member.approved:
            return "pending"
        heard = max(member.last_seen, self.started)
        if member.down_since is not None or now - heard > self.config.down_threshold:
            return "down"
        if member.maintenance is not None:
            return "maintenance"
        return "up" if member.reachable else "degraded"

    def register(self, beat: "Heartbeat", url: str) -> t.Tuple[Member, bool]:
        """Record a member's registration or sign of life.

        Returns the member, and whether the portal should check it at once: it is new, back
        after an outage, or at another address.

        Raises:
            IdentityMismatch: Another key registered this id.
            MemberBlocked: An administrator blocked this member.
        """
        now = time.time()
        key_hash = _hash(beat.key)
        with self._connect() as db:
            blocked = False
            row = db.execute(
                "SELECT key_hash, blocked, url, down_since, reachable FROM members WHERE id = ?",
                (beat.id,),
            ).fetchone()
            if row is not None:
                # The key first: only the member itself is told it is blocked.
                if not hmac.compare_digest(row["key_hash"], key_hash):
                    raise IdentityMismatch(beat.id)
                blocked = bool(row["blocked"])
                if blocked:
                    # Still noted, so the member isn't down when it is unblocked.
                    db.execute("UPDATE members SET last_seen = ? WHERE id = ?", (now, beat.id))
            if blocked:
                pass
            elif row is not None:
                db.execute(
                    "UPDATE members SET name = ?, url = ?, version = ?, description = ?, "
                    "maintenance = ?, last_seen = ?, down_since = NULL WHERE id = ?",
                    (
                        beat.name,
                        url,
                        beat.version,
                        beat.description,
                        beat.maintenance,
                        now,
                        beat.id,
                    ),
                )
            else:
                db.execute(
                    "INSERT INTO members (id, name, url, key_hash, version, description, "
                    "maintenance, approved, registered_at, last_seen) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        beat.id,
                        beat.name,
                        url,
                        key_hash,
                        beat.version,
                        beat.description,
                        beat.maintenance,
                        self.config.approval == "auto",
                        now,
                        now,
                    ),
                )
            member = self._get(db, beat.id)
        if blocked:
            # Outside the transaction, which an exception would undo.
            raise MemberBlocked(beat.id)
        check = row is None or row["down_since"] is not None or row["url"] != url
        if row is None:
            log.bind(member=beat.id, url=url, approved=member.approved).info("Member registered")
        elif row["down_since"] is not None:
            log.bind(member=beat.id, down_since=row["down_since"]).info("Member is back")
        return member, check and member.approved

    @staticmethod
    def _get(db: sqlite3.Connection, member_id: str) -> t.Optional[Member]:
        row = db.execute(
            f"SELECT {_COLUMNS} FROM members WHERE id = ?",  # noqa: S608 - fixed columns
            (member_id,),
        ).fetchone()
        return None if row is None else Member.from_row(row)

    def get(self, member_id: str) -> t.Optional[Member]:
        """Return a member, or `None`."""
        with self._read() as db:
            return self._get(db, member_id)

    def all(self) -> t.List[Member]:
        """Return every member, by name."""
        with self._read() as db:
            rows = db.execute(
                f"SELECT {_COLUMNS} FROM members ORDER BY name COLLATE NOCASE, id"  # noqa: S608
            ).fetchall()
        return [Member.from_row(row) for row in rows]

    def catalogue(self, member_id: str) -> t.Optional[t.Dict[str, t.Any]]:
        """Return what a member offers, as last read from it."""
        with self._read() as db:
            row = db.execute("SELECT catalogue FROM members WHERE id = ?", (member_id,)).fetchone()
        return None if row is None or row["catalogue"] is None else json.loads(row["catalogue"])

    def reached(
        self, member_id: str, *, catalogue: t.Optional["Catalogue"] = None, etag: str = ""
    ) -> None:
        """Record that the portal reached a member, with its catalogue if it changed."""
        with self._connect() as db:
            db.execute("UPDATE members SET reachable = 1, error = NULL WHERE id = ?", (member_id,))
            if catalogue is not None:
                db.execute(
                    "UPDATE members SET catalogue = ?, etag = ? WHERE id = ?",
                    (catalogue.model_dump_json(), etag, member_id),
                )

    def unreachable(self, member_id: str, error: str) -> None:
        """Record that the portal could not reach a member."""
        with self._connect() as db:
            db.execute(
                "UPDATE members SET reachable = 0, error = ? WHERE id = ?",
                (error[:256], member_id),
            )

    def expire(self) -> t.Tuple[t.List[str], t.List[str]]:
        """Mark silent members down, and remove those down for `remove_after`.

        Blocked members are never removed: they could otherwise register again. Returns the
        ids newly down and the ids removed.
        """
        now = time.time()
        down, removed = [], []
        with self._connect() as db:
            rows = db.execute(
                f"SELECT {_COLUMNS} FROM members WHERE blocked = 0"  # noqa: S608
            ).fetchall()
            for member in map(Member.from_row, rows):
                if member.down_since is not None:
                    # Nor can a member come back while the portal is stopped.
                    if now - max(member.down_since, self.started) > self.config.remove_after:
                        db.execute("DELETE FROM members WHERE id = ?", (member.id,))
                        removed.append(member.id)
                elif now - max(member.last_seen, self.started) > self.config.down_threshold:
                    db.execute("UPDATE members SET down_since = ? WHERE id = ?", (now, member.id))
                    down.append(member.id)
        for member_id in down:
            log.bind(member=member_id, keepalive=self.config.keepalive).warning("Member is down")
        for member_id in removed:
            log.bind(member=member_id, remove_after=self.config.remove_after).warning(
                "Member removed after a long outage"
            )
        return down, removed

    def _update(self, member_id: str, statement: str) -> bool:
        with self._connect() as db:
            return db.execute(statement, (member_id,)).rowcount > 0

    def approve(self, member_id: str) -> bool:
        """Let a pending member in. Returns `False` for an unknown member."""
        return self._update(member_id, "UPDATE members SET approved = 1 WHERE id = ?")

    def block(self, member_id: str) -> bool:
        """Refuse a member until it is unblocked. Returns `False` for an unknown member."""
        return self._update(member_id, "UPDATE members SET blocked = 1, reachable = 0 WHERE id = ?")

    def unblock(self, member_id: str) -> bool:
        """Accept a blocked member again. Returns `False` for an unknown member."""
        return self._update(
            member_id, "UPDATE members SET blocked = 0, down_since = NULL WHERE id = ?"
        )

    def remove(self, member_id: str) -> bool:
        """Forget a member, and its key. Returns `False` for an unknown member."""
        return self._update(member_id, "DELETE FROM members WHERE id = ?")
