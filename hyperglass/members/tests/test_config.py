"""Configuration of a portal and its members."""

# Third Party
import pytest
from pydantic import ValidationError

# Project
from hyperglass.models.config.params import Params
from hyperglass.models.config.members import Portal, Members, member_id

# Local
from .conftest import TOKEN

URL = "https://portal.example"


@pytest.mark.parametrize(
    ("value", "seconds"),
    [("90s", 90), ("15m", 900), ("12h", 43200), ("7d", 604800), ("2w", 1209600), (3600, 3600)],
)
def test_durations(value, seconds):
    assert Members(remove_after=value).remove_after == seconds


@pytest.mark.parametrize("value", ["7 days", "d", "-1d", "1.5h", "10s", 0])
def test_invalid_durations(value):
    with pytest.raises(ValidationError):
        Members(remove_after=value)


def test_off_by_default():
    params = Params()
    assert params.portal is None
    assert params.members.enable is False
    assert params.frontend()["members"] == {
        "enable": False,
        "keepalive": 30,
        "lookup": "BGP Route",
        "latency": "Ping",
    }


def test_the_ui_never_gets_the_token():
    params = Params(members={"enable": True, "token": TOKEN}, portal={"url": URL, "token": TOKEN})
    assert TOKEN not in str(params.frontend())
    assert TOKEN not in str(params)


@pytest.mark.parametrize("token", [None, "short", "é" * 20, "a" * 15 + "\n" + "b" * 5])
def test_a_usable_token_is_required(token):
    with pytest.raises(ValidationError) as error:
        Portal(url=URL, token=token)
    assert "token" in str(error.value)
    with pytest.raises(ValidationError):
        Members(enable=True, token=token)


def test_a_disabled_portal_needs_no_token():
    assert Members().token is None


def test_token_file_is_read_each_time(tmp_path):
    file = tmp_path / "token"
    file.write_text(f"{TOKEN}\n")
    portal = Portal(url=URL, token_file=file)
    assert portal.read_token() == TOKEN
    file.write_text("another-token-0123456789")
    assert portal.read_token() == "another-token-0123456789"
    with pytest.raises(ValidationError, match="not both"):
        Portal(url=URL, token=TOKEN, token_file=file)


def test_one_late_sign_of_life_is_not_an_outage():
    with pytest.raises(ValidationError):
        Members(down_after=1)
    assert Members(keepalive=10, down_after=3).down_threshold == 30


@pytest.mark.parametrize(
    ("name", "expected"), [("RMP", "rmp"), ("Socle  A / B", "socle-a-b"), ("--x--", "x"), ("é", "")]
)
def test_member_id(name, expected):
    assert member_id(name) == expected
