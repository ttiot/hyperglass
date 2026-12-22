"""Validate the configuration files without starting Hyperglass.

Starting stops at the first error it meets and writes the configuration to Redis. This reads
the same files with the same models, but keeps the result in this process, writes nothing,
and goes on after an error so that one run reports every mistake it can find.
"""

# Standard Library
import os
import re
import sys
import typing as t
from copy import deepcopy
from difflib import get_close_matches
from pathlib import Path
from contextlib import contextmanager
from dataclasses import field, dataclass
from importlib.util import module_from_spec, spec_from_file_location

# Third Party
import yaml
from pydantic import FilePath, TypeAdapter, ValidationError

# Project
from hyperglass.log import log
from hyperglass.exceptions import HyperglassError
from hyperglass.state.hooks import scoped_state
from hyperglass.util.validation import ALL_DEVICE_TYPES
from hyperglass.models.directive import Directive, Directives
from hyperglass.exceptions.private import UnsupportedDevice
from hyperglass.defaults.directives import init_builtin_directives
from hyperglass.models.config.params import Params
from hyperglass.models.config.devices import Device, Devices
from hyperglass.models.config.credential import Credential, PasswordFileError

# Local
from .load import find_path, load_config
from .validate import (
    init_params,
    device_items,
    init_ui_params,
    check_directive_ids,
)

__all__ = ("Issue", "CheckResult", "check_config")

Level = t.Literal["error", "warning"]


@dataclass(frozen=True)
class Issue:
    """One mistake in a configuration file. It never holds a secret."""

    level: Level
    file: str
    message: str
    # The device or directive, and the path of the field, when known.
    where: str = ""

    def __str__(self) -> str:
        """Format the issue as one line."""
        message = " ".join(self.message.split())
        return ": ".join(part for part in (self.level, self.file, self.where, message) if part)


@dataclass
class CheckResult:
    """What the check found, and what it read."""

    issues: t.List[Issue] = field(default_factory=list)
    devices: int = 0
    directives: int = 0

    def count(self, level: Level) -> int:
        """Count the issues of one level."""
        return sum(issue.level == level for issue in self.issues)


class CheckState:
    """The parts of the global state that validation reads, kept in this process."""

    def __init__(self) -> None:
        """Start from the defaults, so an invalid file does not hide errors in the others."""
        self.params = Params()
        self.directives: Directives = deepcopy(init_builtin_directives())
        self.devices = Devices()
        self._plugins: t.Dict[str, list] = {}

    def plugins(self, kind: str, *, required: bool = False) -> list:
        """Return the plugins registered by this check."""
        return self._plugins.get(kind, [])

    def add_plugin(self, kind: str, plugin: t.Any) -> None:
        """Register a plugin for this check only."""
        self._plugins[kind] = [*self.plugins(kind), plugin]


def _yaml_message(error: yaml.YAMLError) -> str:
    """Describe a YAML error by its position, without the line it quotes.

    PyYAML's own text includes the line, which can hold a password. An undefined alias or
    an unknown tag is quoted in the problem too: `password: *secret` is an alias.
    """
    problem = getattr(error, "problem", None) or "invalid YAML"
    if isinstance(error, (yaml.composer.ComposerError, yaml.constructor.ConstructorError)):
        problem = re.sub(r"\s*(['\"]).*\1", "", problem)
    mark = getattr(error, "problem_mark", None)
    position = f" (line {mark.line + 1}, column {mark.column + 1})" if mark is not None else ""
    return f"{problem}{position}"


def _describe(error: BaseException) -> str:
    """Describe any error but a `ValidationError`."""
    if isinstance(error, yaml.YAMLError):
        return _yaml_message(error)
    message = str(error)
    if isinstance(error, UnsupportedDevice):
        # The full message lists every platform, which hides the other issues.
        message = message.partition(" Must be one of")[0]
        close = get_close_matches(message.split("'")[1], ALL_DEVICE_TYPES, n=1)
        return f"Platform {message}" + (f" Did you mean '{close[0]}'?" if close else "")
    if isinstance(error, (HyperglassError, ValueError)) and message:
        return message
    # Another type means a value that no model expects, and its text alone says little.
    return f"{type(error).__name__}: {message}"


class ConfigCheck:
    """Validate each file in the order startup does."""

    def __init__(self) -> None:
        """Start with no issues."""
        self.result = CheckResult()
        self.state = CheckState()
        self.file = ""
        self.where = ""
        # Custom directives with an error, which their devices then don't find.
        self.invalid_directives: t.Set[str] = set()

    def add(self, level: Level, message: str, where: t.Optional[str] = None) -> None:
        """Record an issue once: a model can validate the same value more than once."""
        where = self.where if where is None else where
        issue = Issue(level=level, file=self.file, message=message, where=where)
        if issue not in self.result.issues:
            self.result.issues.append(issue)

    def _warning(self, message: t.Any) -> None:
        """Record a warning that validation logs, with the names logged beside it."""
        record = message.record
        extra = {k: v for k, v in record["extra"].items() if v is not None}
        if "device" in extra and extra.get("directive") in self.invalid_directives:
            return
        name = extra.pop("device", None) or extra.pop("directive", None)
        details = ", ".join(f"{key}={value}" for key, value in extra.items())
        where = self.where or (str(name) if name else "")
        self.add("warning", record["message"] + (f" ({details})" if details else ""), where)

    @contextmanager
    def section(self, where: str = "") -> t.Iterator[None]:
        """Record an error raised inside, then go on."""
        previous, self.where = self.where, where
        try:
            yield
        except ValidationError as error:
            for item in error.errors():
                path = ".".join(str(part) for part in item["loc"])
                location = ": ".join(part for part in (where, path) if part)
                self.add("error", item["msg"], location)
        except Exception as error:  # noqa: BLE001 - every mistake must be reported
            self.add("error", _describe(error))
        finally:
            self.where = previous

    def _open(self, name: str) -> None:
        """Name the file that the next issues belong to."""
        path = find_path(name, required=False)
        self.file = path.name if path is not None else name

    def params(self) -> bool:
        """Validate the `config` file, and return whether it is valid."""
        self._open("config")
        before = self.result.count("error")
        with self.section():
            self.state.params = init_params()
        return self.result.count("error") == before

    def directives(self) -> None:
        """Validate each directive of the `directives` file."""
        self._open("directives")
        with self.section():
            items = load_config("directives", required=False)
            if not isinstance(items, dict):
                raise ValueError("The file must map each directive id to its settings")
            self.invalid_directives = {str(name) for name in items}
            for name, item in items.items():
                with self.section(str(name)):
                    if not isinstance(item, dict):
                        raise ValueError("A directive must be a mapping")
                    directive = Directive(id=name, **item)
                    check_directive_ids(
                        builtins=self.state.directives, custom=Directives(directive)
                    )
                    self.state.directives.add(directive, unique_by="id")
                    self.invalid_directives.discard(str(name))
                    self.result.directives += 1

    def devices(self) -> bool:
        """Validate each device of the `devices` file, and return whether all are valid."""
        self._open("devices")
        before = self.result.count("error")
        with self.section():
            # A portal can have no devices of its own.
            required = not self.state.params.members.enable
            items = device_items(load_config("devices", required=required), required=required)
            named = []
            for index, item in enumerate(items, start=1):
                name = item.get("name") if isinstance(item, dict) else None
                where = str(name) if name else f"device {index}"
                with self.section(where):
                    if not isinstance(item, dict):
                        raise ValueError("A device must be a mapping")
                    item = Device._with_id(dict(item))
                    named.append(item)
                    self._device(where, item)
            Devices._validate_ids(named)
        return self.result.count("error") == before

    def _device(self, where: str, item: t.Dict[str, t.Any]) -> None:
        """Validate one device."""
        # The model copies the avatar where the web server reads it: only check it here.
        avatar = item.pop("avatar", None)
        if avatar is not None:
            with self.section(f"{where}: avatar"):
                _check_image(TypeAdapter(FilePath).validate_python(avatar))
        device = Device(**item)
        self.state.devices.add(device, unique_by="id")
        self.result.devices += 1
        self._credential(where, device.credential)
        if device.proxy is not None:
            self._credential(f"{where}: proxy", device.proxy.credential)

    def _credential(self, where: str, credential: Credential) -> None:
        """Warn about a secret file that a query could not use.

        Not an error: Hyperglass starts without reading it, and may run as another user.
        """
        if credential.key is not None and not os.access(credential.key, os.R_OK):
            self.add("warning", "The SSH key file is not readable", f"{where}: credential.key")
        if credential.password_file is not None:
            try:
                credential.read_password()
            except PasswordFileError as error:
                self.add("warning", str(error), f"{where}: credential.password_file")

    def plugins(self) -> None:
        """Import each configured plugin, as starting Hyperglass does."""
        self.file = "plugins"
        plugins = {
            **{
                path: {"directives": ids}
                for path, ids in self.state.devices.directive_plugins().items()
            },
            **{path: {"common": True} for path in self.state.params.common_plugins()},
        }
        for path, options in plugins.items():
            # Not a plugin file, such as the `__pycache__` directory.
            if path.is_file():
                with self.section(path.name):
                    _load_plugin(path, **options)

    def ui(self) -> None:
        """Build the UI parameters, which read the greeting and logo files."""
        self._open("config")
        with self.section():
            init_ui_params(params=self.state.params, devices=self.state.devices)

    def run(self) -> CheckResult:
        """Check everything that the earlier results allow."""
        handler = log.add(
            self._warning, level="WARNING", filter=lambda record: record["level"].name == "WARNING"
        )
        try:
            with scoped_state(self.state):
                params_valid = self.params()
                self.directives()
                devices_valid = self.devices()
                self.plugins()
                if params_valid and devices_valid:
                    self.ui()
        finally:
            log.remove(handler)
        return self.result


def _check_image(path: Path) -> None:
    """Raise when Pillow cannot read an image."""
    # Third Party
    from PIL import Image

    with Image.open(path):
        pass


def _load_plugin(path: Path, **options: t.Any) -> None:
    """Import a plugin and create its classes, from where the file is.

    Startup copies the file into the package first. A running instance imports plugins from
    that copy, so a check must not replace it.
    """
    # Project
    from hyperglass.plugins.main import _register_from_module

    name = f"_hyperglass_check_{path.stem}"
    write_bytecode = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = spec_from_file_location(name, path)
        if spec is None:
            raise ValueError("A plugin must be a Python file")
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
        failures = _register_from_module(module, ref=path.stem, **options)
    finally:
        sys.dont_write_bytecode = write_bytecode
        sys.modules.pop(name, None)
    if failures:
        log.bind(classes=", ".join(failures)).warning("Classes that are not plugins are ignored")


def check_config() -> CheckResult:
    """Validate the configuration files in `HYPERGLASS_APP_PATH`."""
    return ConfigCheck().run()
