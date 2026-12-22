"""Validate credential configuration variables."""

# Standard Library
import typing as t

# Third Party
from pydantic import FilePath, SecretStr, model_validator

# Project
from hyperglass.log import log

# Local
from ..main import HyperglassModel

AuthMethod = t.Literal["password", "unencrypted_key", "encrypted_key"]


class PasswordFileError(Exception):
    """Raised when a credential's password file cannot be used.

    The message never contains the file's path, its contents or the username, because it
    can reach a visitor in an authentication error. The path and username are logged.
    """


class Credential(HyperglassModel, extra="allow"):
    """Model for per-credential config in devices.yaml."""

    username: str
    password: t.Optional[SecretStr] = None
    # A file that holds the password, read at each connection. Only the path is kept in
    # the configuration and in the Redis state, as for `key`.
    password_file: t.Optional[FilePath] = None
    key: t.Optional[FilePath] = None
    _method: t.Optional[AuthMethod] = None

    @model_validator(mode="after")
    def validate_credential(cls, data: "Credential"):
        """Ensure either a password or an SSH key is set, and only one password source."""
        if data.password is not None and data.password_file is not None:
            raise ValueError(
                "Set either 'password' or 'password_file' for user '{}', not both".format(
                    data.username
                )
            )
        if data.key is None and not data.has_password:
            raise ValueError(
                "Either a password or an SSH key must be specified for user '{}'".format(
                    data.username
                )
            )
        return data

    def __init__(self, **kwargs):
        """Set private attribute _method based on validated model."""
        super().__init__(**kwargs)
        self._method = None
        if self.has_password and self.key is not None:
            self._method = "encrypted_key"
        elif not self.has_password:
            self._method = "unencrypted_key"
        elif self.key is None:
            self._method = "password"

    @property
    def has_password(self) -> bool:
        """Return whether a password is set, directly or through a file."""
        return self.password is not None or self.password_file is not None

    def read_password(self) -> t.Optional[str]:
        """Return the password, or the passphrase of the key, or `None` when there is none.

        A password file is read at each call, so a rotated secret is used at the next
        connection without a restart. One trailing line ending is removed, as tools that
        write secret files usually add one.

        Raises:
            PasswordFileError: The password file cannot be read, is not text, or is empty.
        """
        if self.password_file is None:
            return None if self.password is None else self.password.get_secret_value()
        try:
            # Not `read_text`: it turns every carriage return into a line feed.
            password = self.password_file.read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError) as error:
            log.bind(
                username=self.username, path=str(self.password_file), reason=type(error).__name__
            ).error("Password file could not be read")
            raise PasswordFileError("The device password could not be read") from error
        if password.endswith("\r\n"):
            password = password[:-2]
        elif password.endswith("\n"):
            password = password[:-1]
        if not password:
            log.bind(username=self.username, path=str(self.password_file)).error(
                "Password file is empty"
            )
            raise PasswordFileError("The device password is empty")
        return password
