"""Validate `platform: http` devices."""

# Standard Library
import ssl

# Third Party
import pytest
from pydantic import ValidationError

# Project
from hyperglass.models.config.devices import Device

CONFIG = {
    "name": "http-device",
    "address": "192.0.2.10",
    "credential": {"username": "lg", "password": "secret"},
}


@pytest.mark.parametrize("explicit_null", [False, True])
def test_http_platform_defaults_http_block(explicit_null):
    kwargs = {"http": None} if explicit_null else {}
    device = Device(**CONFIG, platform="http", **kwargs)
    client = device.http.create_client(device=device)
    assert str(client.base_url).rstrip("/") == "https://192.0.2.10"


def test_http_platform_without_http_block_uses_documented_defaults():
    """A `platform: http` device without `http` loads with the defaults, not an error (#330)."""
    device = Device(**CONFIG, platform="http")

    assert (device.http.method, device.http.scheme, device.http.path) == ("GET", "https", "/")


@pytest.mark.parametrize(
    ("http", "location"),
    [({"method": "FOO"}, ("http", "method")), (True, ("http",)), ({"bogus": 1}, ("http", "bogus"))],
)
def test_invalid_http_block_reports_its_own_error(http, location):
    """An invalid `http` block reports the failed field, not "no http parameters" (#330)."""
    with pytest.raises(ValidationError) as error:
        Device(**CONFIG, platform="http", http=http)

    assert [e["loc"] for e in error.value.errors()] == [location]
    assert "no http parameters" not in str(error.value)


def test_http_driver_defaults_http_block():
    device = Device(
        **CONFIG,
        platform="cisco_ios",
        driver="hyperglass_http_client",
        attrs={"source4": "192.0.2.1", "source6": "2001:db8::1"},
    )
    assert device.http is not None
    assert device.http.create_client(device=device) is not None


def test_http_platform_with_http_block():
    device = Device(**CONFIG, platform="http", http={"path": "/query"})

    assert device.platform == "http"
    assert device.http.path == "/query"


def test_ssh_platform_has_no_http_block():
    device = Device(
        **CONFIG, platform="frr", attrs={"source4": "192.0.2.1", "source6": "2001:db8::1"}
    )

    assert device.http is None


@pytest.mark.parametrize(
    ("scheme", "port", "expected"),
    [
        ("https", 8080, "https://192.0.2.10:8080"),
        ("http", 8080, "http://192.0.2.10:8080"),
        ("https", 443, "https://192.0.2.10"),
        ("http", 80, "http://192.0.2.10"),
        ("http", 443, "http://192.0.2.10:443"),
        ("https", 80, "https://192.0.2.10:80"),
        ("https", 22, "https://192.0.2.10:22"),
    ],
)
def test_http_client_base_url_port(scheme, port, expected):
    device = Device(**CONFIG, platform="http", port=port, http={"scheme": scheme})
    client = device.http.create_client(device=device)

    assert str(client.base_url).rstrip("/") == expected


@pytest.mark.parametrize("scheme", ["http", "https"])
def test_http_client_base_url_unset_port(scheme):
    device = Device(**CONFIG, platform="http", http={"scheme": scheme})
    client = device.http.create_client(device=device)

    assert str(client.base_url).rstrip("/") == f"{scheme}://192.0.2.10"


@pytest.mark.parametrize(
    ("port", "expected"),
    [(None, "https://[2001:db8::10]"), (8443, "https://[2001:db8::10]:8443")],
)
def test_http_client_base_url_ipv6(port, expected):
    """An IPv6 device address is bracketed in the base URL (#188)."""
    extra = {} if port is None else {"port": port}
    config = {**CONFIG, "address": "2001:db8::10"}
    device = Device(**config, platform="http", http={"scheme": "https"}, **extra)
    client = device.http.create_client(device=device)

    assert str(client.base_url).rstrip("/") == expected


def _tls_context(**http):
    device = Device(**CONFIG, platform="http", http=http)
    return device.http.create_client(device=device)._transport._pool._ssl_context


def test_tls_verification_is_on_by_default():
    context = _tls_context()
    assert (context.verify_mode, context.check_hostname) == (ssl.CERT_REQUIRED, True)


def test_verify_ssl_false_reaches_the_connection():
    context = _tls_context(verify_ssl=False)
    assert (context.verify_mode, context.check_hostname) == (ssl.CERT_NONE, False)


def test_ssl_ca_reaches_the_connection():
    # Third Party
    import certifi

    context = _tls_context(ssl_ca=certifi.where())
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.cert_store_stats()["x509_ca"] > 0


def test_ssl_client_is_loaded(monkeypatch, tmp_path):
    loaded = []
    monkeypatch.setattr(
        ssl.SSLContext, "load_cert_chain", lambda self, path, *_: loaded.append(path)
    )
    certificate = tmp_path / "client.pem"
    certificate.touch()
    _tls_context(ssl_client=str(certificate))
    assert loaded == [str(certificate)]
