"""`hyperglass config check` reports every mistake and changes nothing."""

# Standard Library
import os
import json

# Third Party
import yaml
import pytest
from typer.testing import CliRunner

# Project
from hyperglass.cli import cli
from hyperglass.state import manager
from hyperglass.settings import Settings
from hyperglass.configuration.check import check_config

SECRET = "hunter2"  # noqa: S105
PLUGIN = """
from hyperglass.plugins import OutputPlugin

class Mine(OutputPlugin):
    def process(self, *, output, query):
        return output
"""


def device(name="R1", **extra):
    return {
        "name": name,
        "address": "192.0.2.1",
        "platform": "cisco_ios",
        "credential": {"username": "lg", "password": SECRET},
        **extra,
    }


def directive(**extra):
    rule = {"condition": "0.0.0.0/0", "command": "ping {target}"}
    return {"name": "Mine", "field": {"description": "IP"}, "rules": [rule], **extra}


@pytest.fixture
def write(tmp_path, monkeypatch):
    """Write configuration files into an empty application directory."""
    monkeypatch.setattr(Settings, "app_path", tmp_path)

    def no_redis(**kwargs):
        raise AssertionError("The check must not connect to Redis")

    monkeypatch.setattr(manager, "Redis", no_redis)

    def _write(**files):
        for name, content in files.items():
            text = content if isinstance(content, str) else yaml.safe_dump(content)
            (tmp_path / f"{name}.yaml").write_text(text)
        return tmp_path

    return _write


def lines(level=None):
    return [str(i) for i in check_config().issues if level is None or i.level == level]


def snapshot(path):
    return {str(p): p.stat().st_mtime_ns for p in path.rglob("*")}


def test_valid_configuration_writes_nothing(write):
    path = write(
        config={"org_name": "Test", "plugins": ["common"]},
        directives={"mine": directive(plugins=["mine.py"])},
        devices={"devices": [device(directives=["mine"])]},
    )
    (path / "plugins").mkdir()
    for name in ("mine", "common"):
        (path / "plugins" / f"{name}.py").write_text(PLUGIN)
    before = snapshot(path)

    result = check_config()

    assert result.issues == []
    assert (result.devices, result.directives) == (1, 1)
    assert snapshot(path) == before


def test_every_file_and_item_is_reported(write):
    write(
        config={"request_timeout": "soon", "cache": {"tiemout": 3}},
        directives={"broken": {"name": "Broken"}, "bad": directive(rules=3), "ok": directive()},
        devices={
            "devices": [
                device("R1", platform="ciscoo"),
                device("R2", directives=["broken", "okk"]),
                {"address": "192.0.2.1"},
                "text",
                device("R4", credential={"username": "lg"}),
            ]
        },
    )

    errors = "\n".join(lines("error"))
    warnings = lines("warning")

    assert "config.yaml: request_timeout: " in errors
    assert "config.yaml: cache.tiemout: " in errors
    assert "directives.yaml: broken: " in errors
    assert "directives.yaml: bad: " in errors
    assert "directives.yaml: ok" not in errors
    assert "R1: Platform 'ciscoo' is not supported. Did you mean 'cisco" in errors
    assert "device 3: name is required" in errors
    assert "device 4: A device must be a mapping" in errors
    assert "R4: credential: " in errors
    # Not for `broken`, which exists: its own error is the one to fix.
    assert len(warnings) == 1
    assert "R2" in warnings[0]
    assert "Did you mean 'ok'?" in warnings[0]


def test_same_id_and_builtin_id(write):
    write(
        directives={"__hyperglass_cisco_ios_ping__": directive()},
        devices={"devices": [device("R 1"), device("R_1")]},
    )

    errors = "\n".join(lines("error"))

    assert "belong to built-in directives" in errors
    assert "Devices 'R 1' and 'R_1' have the same id" in errors


@pytest.mark.parametrize(
    "text",
    (
        f"devices:\n  - credential: {{password: *{SECRET}}}\n",
        f"devices:\n  - credential: {{password: !{SECRET} x}}\n",
        f"devices:\n  - credential: {{password: {SECRET}\n",
        f"devices:\n  - password: {SECRET}: x\n",
        f'devices:\n  - password: "{SECRET}\\q"\n',
    ),
)
def test_yaml_error_has_a_position_and_no_secret(write, text):
    write(devices=text)

    (error,) = lines("error")

    assert error.startswith("error: devices.yaml: ")
    assert "(line " in error
    assert SECRET not in error


def test_no_secret_in_model_errors(write):
    write(
        devices={
            "devices": [
                device(credential={"username": "lg", "password": [SECRET]}),
                device("R2", credential={"username": "lg", "password": SECRET, "key": "/none"}),
            ]
        }
    )

    issues = lines()

    assert len(issues) >= 2
    assert SECRET not in "\n".join(issues)


@pytest.mark.parametrize("content", ({}, {"devices": []}, {"devices": None}, {"devices": {"a": 1}}))
def test_devices_file_without_a_list(write, content):
    write(devices=content)

    assert len(lines("error")) == 1


def test_missing_devices_file(write):
    write()

    (error,) = lines("error")

    assert "Devices file is missing" in error


@pytest.mark.parametrize("files", ({}, {"devices": {"devices": []}}, {"devices": ""}))
def test_portal_needs_no_devices(write, files):
    write(config={"members": {"enable": True, "token": "t" * 40}}, **files)

    assert lines() == []


def test_plugins(write):
    path = write(config={"plugins": ["absent", "broken", "odd"]}, devices={"devices": [device()]})
    (path / "plugins").mkdir()
    (path / "plugins" / "broken.py").write_text("import not_installed_here\n")
    (path / "plugins" / "odd.py").write_text("class Odd:\n    pass\n")

    issues = "\n".join(lines())

    assert "error: plugins: broken.py: ModuleNotFoundError: " in issues
    assert "warning: plugins: odd.py: Classes that are not plugins are ignored" in issues
    assert "warning: config.yaml: The configuration names a plugin that does not exist" in issues


def test_avatar_is_checked_but_not_copied(write, tmp_path):
    (tmp_path / "text.png").write_text("not an image")
    path = write(
        devices={
            "devices": [
                device("R1", avatar=str(tmp_path / "none.png")),
                device("R2", avatar=str(tmp_path / "text.png")),
            ]
        }
    )

    errors = lines("error")

    assert [": avatar: " in error for error in errors] == [True, True]
    assert not (path / "static").exists()


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read every file")
def test_unreadable_secret_files_are_warnings(write, tmp_path):
    secret = tmp_path / "secret"
    secret.write_text(SECRET)
    secret.chmod(0)
    credential = {"username": "lg", "password_file": str(secret)}
    write(
        devices={
            "devices": [
                device(
                    credential=credential,
                    proxy={
                        "address": "192.0.2.2",
                        "platform": "linux_ssh",
                        "credential": {"username": "lg", "key": str(secret)},
                    },
                )
            ]
        }
    )

    issues = lines()

    assert [i.split(": ")[0] for i in issues] == ["warning", "warning"], issues
    assert "R1: credential.password_file" in issues[0]
    assert "R1: proxy: credential.key" in issues[1]


def test_json_file(write, tmp_path):
    write()
    (tmp_path / "devices.json").write_text(json.dumps({"devices": [device()]}))

    assert check_config().devices == 1


@pytest.mark.parametrize(
    "directives,args,code",
    ((["mine"], ["--strict"], 0), (["other"], [], 0), (["other"], ["--strict"], 1)),
)
def test_command_exit_code(write, directives, args, code):
    write(directives={"mine": directive()}, devices={"devices": [device(directives=directives)]})

    result = CliRunner().invoke(cli, ["config", "check", *args])

    assert result.exit_code == code, result.output
    assert ("not valid" in result.output) is bool(code)
    assert "1 devices, 1 custom directives" in result.output


def test_command_fails_on_an_error(write):
    write(devices={"devices": [device(platform="none")]})

    result = CliRunner().invoke(cli, ["config", "check"])

    assert result.exit_code == 1
    assert "error: devices.yaml: R1: Platform 'none' is not supported." in result.output
