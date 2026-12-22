"""The Redis password reaches Redis intact and is not displayed."""

# Standard Library
import io

# Third Party
import pytest
from redis import ConnectionPool
from rich.theme import Theme
from rich.console import Console

# Project
from hyperglass.models.system import HyperglassSettings


@pytest.mark.parametrize("password", ("plain", "a#b/c?d@e:f", "100%41", "pâss word"))
def test_password_survives_the_dsn(tmp_path, password):
    settings = HyperglassSettings(app_path=tmp_path, redis_password=password)
    pool = ConnectionPool.from_url(settings.redis_connection_pool["url"])
    assert pool.connection_kwargs["password"] == password
    assert pool.connection_kwargs["host"] == "localhost"


@pytest.mark.parametrize("option", ("redis_password", "redis_dsn"))
def test_password_is_not_displayed(tmp_path, option):
    value = "inventedpw" if option == "redis_password" else "redis://:inventedpw@cache:6379/1"
    settings = HyperglassSettings(app_path=tmp_path, **{option: value})
    output = io.StringIO()
    Console(file=output, width=200, theme=Theme({"subtle": "dim"})).print(settings)
    assert "inventedpw" not in output.getvalue()
    assert "HYPERGLASS_REDIS_DSN" in output.getvalue()
    assert "inventedpw" not in repr(settings)
