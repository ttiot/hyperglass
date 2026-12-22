"""A credential can read its password from a file, at each connection."""

# Standard Library
import pickle

# Third Party
import pytest
from pydantic import ValidationError

# Project
from hyperglass.models.config.devices import Device
from hyperglass.models.config.credential import Credential, PasswordFileError

SECRET = "s3cr3t-from-file"  # noqa: S105 - test value


@pytest.fixture
def password_file(tmp_path):
    path = tmp_path / "device-password"
    path.write_text(SECRET + "\n")
    return path


def test_password_file_is_password_authentication(password_file):
    credential = Credential(username="lg", password_file=password_file)
    assert credential._method == "password"
    assert credential.read_password() == SECRET


def test_password_file_is_the_passphrase_of_a_key(tmp_path, password_file):
    key = tmp_path / "id_ed25519"
    key.write_text("not read by the model")
    credential = Credential(username="lg", password_file=password_file, key=key)
    assert credential._method == "encrypted_key"
    assert credential.read_password() == SECRET


def test_inline_password_is_unchanged():
    credential = Credential(username="lg", password=SECRET)
    assert credential._method == "password"
    assert credential.read_password() == SECRET


def test_key_without_a_password_has_no_password(tmp_path):
    key = tmp_path / "id_ed25519"
    key.write_text("not read by the model")
    credential = Credential(username="lg", key=key)
    assert credential._method == "unencrypted_key"
    assert credential.read_password() is None


def test_password_and_password_file_are_exclusive(password_file):
    with pytest.raises(ValidationError, match="either 'password' or 'password_file'"):
        Credential(username="lg", password=SECRET, password_file=password_file)


def test_password_file_must_exist_at_startup(tmp_path):
    with pytest.raises(ValidationError, match="password_file"):
        Credential(username="lg", password_file=tmp_path / "missing")


def test_camel_case_alias_is_accepted(password_file):
    credential = Credential(username="lg", passwordFile=password_file)
    assert credential.read_password() == SECRET


@pytest.mark.parametrize(
    "contents,expected",
    [
        ("secret", "secret"),
        ("secret\n", "secret"),
        ("secret\r\n", "secret"),
        # Only one line ending is removed: the rest is part of the password.
        ("secret\n\n", "secret\n"),
        (" padded \n", " padded "),
        # A carriage return is part of the password unless it ends the line.
        ("sec\rret\n", "sec\rret"),
        ("sec\r\nret", "sec\r\nret"),
        ("secret\r", "secret\r"),
    ],
)
def test_one_trailing_line_ending_is_removed(tmp_path, contents, expected):
    path = tmp_path / "password"
    path.write_bytes(contents.encode())
    assert Credential(username="lg", password_file=path).read_password() == expected


def test_rotated_password_is_read_without_a_restart(password_file):
    credential = Credential(username="lg", password_file=password_file)
    assert credential.read_password() == SECRET
    password_file.write_text("rotated\n")
    assert credential.read_password() == "rotated"


@pytest.mark.parametrize("contents", [b"", b"\n", b"\r\n"])
def test_empty_password_file_is_an_error(tmp_path, contents):
    path = tmp_path / "password"
    path.write_bytes(contents)
    with pytest.raises(PasswordFileError, match="is empty"):
        Credential(username="lg", password_file=path).read_password()


def test_unreadable_password_file_does_not_name_its_path(password_file):
    """The message can reach a visitor, so it names neither the path nor the user."""
    credential = Credential(username="lg", password_file=password_file)
    password_file.unlink()
    with pytest.raises(PasswordFileError) as exc:
        credential.read_password()
    assert str(exc.value) == "The device password could not be read"


def test_binary_password_file_is_an_error(tmp_path):
    path = tmp_path / "password"
    path.write_bytes(b"\xff\xfe\x00binary")
    with pytest.raises(PasswordFileError, match="could not be read"):
        Credential(username="lg", password_file=path).read_password()


def test_state_holds_the_path_not_the_password(password_file):
    """Devices are pickled into Redis: with a password file, the password is not in it."""
    device = Device(
        name="JHB-1",
        address="192.0.2.10",
        platform="linux_ssh",
        attrs={"source4": "192.0.2.10", "source6": "2001:db8::10"},
        credential={"username": "lg", "password_file": password_file},
    )
    stored = pickle.dumps(device)
    assert SECRET.encode() not in stored
    # A path is stored as its parts.
    assert password_file.name.encode() in stored
    # The stored device still reads the password when it connects.
    assert pickle.loads(stored).credential.read_password() == SECRET  # noqa: S301 - own data

    inline = Device(
        name="JHB-2",
        address="192.0.2.11",
        platform="linux_ssh",
        attrs={"source4": "192.0.2.11", "source6": "2001:db8::11"},
        credential={"username": "lg", "password": SECRET},
    )
    assert SECRET.encode() in pickle.dumps(inline)
