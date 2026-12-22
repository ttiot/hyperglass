"""The members a portal knows, and their states."""

# Standard Library
import stat

# Third Party
import pytest

# Project
from hyperglass.members.registry import Registry, MemberBlocked, IdentityMismatch
from hyperglass.models.api.members import Heartbeat

# Local
from .conftest import beat

URL = "http://192.0.2.1:8001"


def register(registry, **values):
    return registry.register(Heartbeat(**beat(**values)), URL)


def test_only_the_owner_reads_the_database(registry):
    assert stat.S_IMODE(registry.path.stat().st_mode) == 0o600


def test_registration_then_sign_of_life(registry, clock):
    member, check = register(registry)
    assert check is True
    assert registry.state(member) == "degraded"
    registry.reached("rmp")
    clock.now += 30
    member, check = register(registry, name="RMP 2")
    assert check is False
    assert (member.name, member.last_seen) == ("RMP 2", clock.now)
    assert registry.state(member) == "up"


def test_a_new_address_is_checked_at_once(registry):
    register(registry)
    _, check = registry.register(Heartbeat(**beat()), "http://192.0.2.2:8001")
    assert check is True


def test_down_then_removed(registry, clock):
    register(registry)
    clock.now += 90
    assert registry.expire() == ([], [])
    clock.now += 1
    # Down as soon as the time has passed, before the sweep records it.
    assert registry.state(registry.get("rmp")) == "down"
    assert registry.expire() == (["rmp"], [])
    assert registry.get("rmp").down_since == clock.now
    clock.now += registry.config.remove_after
    assert registry.expire() == ([], [])
    clock.now += 1
    assert registry.expire() == ([], ["rmp"])
    assert registry.all() == []


def test_back_after_an_outage(registry, clock):
    register(registry)
    registry.reached("rmp")
    clock.now += 100
    registry.expire()
    member, check = register(registry)
    assert check is True
    assert member.down_since is None
    assert registry.state(member) == "up"


def test_a_stopped_portal_does_not_call_its_members_down(registry, clock):
    register(registry)
    registry.reached("rmp")
    clock.now += 30 * 86400
    restarted = Registry(registry.config)
    assert restarted.expire() == ([], [])
    assert restarted.state(restarted.get("rmp")) == "up"


def test_maintenance(registry):
    member, _ = register(registry, maintenance="Router upgrade")
    registry.reached("rmp")
    assert registry.state(registry.get("rmp")) == "maintenance"
    assert member.maintenance == "Router upgrade"


def test_another_instance_cannot_take_a_registered_id(registry):
    register(registry)
    with pytest.raises(IdentityMismatch):
        register(registry, key="z" * 43, name="Other")
    assert registry.get("rmp").name == "RMP"


def test_manual_approval(registry):
    registry.config.approval = "manual"
    member, check = register(registry)
    assert (registry.state(member), check) == ("pending", False)
    assert registry.approve("rmp") is True
    assert registry.state(registry.get("rmp")) == "degraded"
    # A later sign of life doesn't undo the approval.
    assert register(registry)[0].approved is True


def test_block_and_unblock(registry, clock):
    register(registry)
    registry.reached("rmp")
    assert registry.block("rmp") is True
    with pytest.raises(MemberBlocked):
        register(registry)
    clock.now += 60 * 86400
    # Removing it would let it register again.
    assert registry.expire() == ([], [])
    assert registry.state(registry.get("rmp")) == "blocked"
    with pytest.raises(MemberBlocked):
        register(registry)
    registry.unblock("rmp")
    # Its signs of life were noted, so it isn't down first.
    assert registry.state(registry.get("rmp")) == "degraded"


def test_a_stranger_is_not_told_an_id_is_blocked(registry):
    register(registry)
    registry.block("rmp")
    with pytest.raises(IdentityMismatch):
        register(registry, key="z" * 43)


def test_a_removed_member_registers_again_even_with_a_new_key(registry):
    register(registry)
    assert registry.remove("rmp") is True
    member, check = register(registry, key="z" * 43)
    assert (member.id, check) == ("rmp", True)


@pytest.mark.parametrize("action", ["approve", "block", "unblock", "remove"])
def test_unknown_member(registry, action):
    assert getattr(registry, action)("nope") is False


def test_catalogue_is_kept_when_unchanged(joined, registry):
    joined()
    registry.unreachable("rmp", "timeout")
    assert registry.get("rmp").error == "timeout"
    registry.reached("rmp")
    member = registry.get("rmp")
    assert (member.error, member.etag) == (None, '"1"')
    assert registry.catalogue("rmp")["organization"] == "Socle RMP"


def test_a_stopped_portal_removes_no_member_when_it_starts(joined, registry, clock):
    joined()
    clock.now += 1000
    assert registry.expire() == (["rmp"], [])
    clock.now += registry.config.remove_after + 1
    registry.started = clock.now
    assert registry.expire() == ([], [])
    clock.now += registry.config.remove_after + 1
    assert registry.expire() == ([], ["rmp"])
