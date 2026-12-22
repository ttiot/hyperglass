"""Worker processes write to the configured log file, and rotate it together."""

# Standard Library
import sys
import json
import signal
import subprocess
from pathlib import Path

# Third Party
import pytest

# Project
from hyperglass import log as log_module
from hyperglass.log import SharedFileSink

# What a spawned worker does: it imports the package without `hyperglass.main`.
WORKER = """
import sys
from pathlib import Path
import os
import signal
from hyperglass.log import log, stop_worker_logging, configure_worker_logging
from hyperglass.models.config.logging import Logging

params = Logging(directory=Path(sys.argv[1]), format="json", max_size=int(sys.argv[3]))
assert configure_worker_logging(params, level=20) is True
assert configure_worker_logging(params, level=20) is False
for number in range(int(sys.argv[4])):
    log.bind(worker=sys.argv[2], number=number).info("Starting query execution")
log.debug("not logged at this level")
stop_worker_logging()
# As uvicorn ends a worker: exit handlers do not run.
os.kill(os.getpid(), signal.SIGTERM)
"""


def _run_workers(directory: Path, *, workers: int, messages: int, max_size: int):
    processes = [
        subprocess.Popen(  # noqa: S603
            [sys.executable, "-c", WORKER, str(directory), str(n), str(max_size), str(messages)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        for n in range(workers)
    ]
    for process in processes:
        _, error = process.communicate(timeout=60)
        assert process.returncode == -signal.SIGTERM, error.decode()
        assert b"leaked" not in error


@pytest.mark.parametrize("max_size", (10_000_000, 20_000), ids=("one-file", "rotated"))
def test_workers_share_the_log_file(tmp_path, max_size):
    """Every message of every worker is in the log, once, and no file exceeds the limit."""
    _run_workers(tmp_path, workers=2, messages=100, max_size=max_size)

    files = list(tmp_path.glob("hyperglass.log*"))
    assert tmp_path / "hyperglass.log.json" in files
    assert (len(files) > 1) is (max_size == 20_000)
    assert all(file.stat().st_size <= max_size for file in files)
    extras = [
        json.loads(line)["record"]["extra"]
        for file in files
        for line in file.read_text().splitlines()
    ]
    logged = [(extra["worker"], extra["number"]) for extra in extras if "worker" in extra]
    assert sorted(logged) == sorted((str(w), n) for w in range(2) for n in range(100))


def test_rotation_keeps_a_message_larger_than_the_limit(tmp_path):
    sink = SharedFileSink(tmp_path / "hyperglass.log", 10)
    sink.write("a message over the limit\n")
    sink.write("second\n")
    assert (tmp_path / "hyperglass.log").read_text() == "second\n"
    assert len(list(tmp_path.iterdir())) == 2


def test_parent_process_is_not_configured_twice(monkeypatch):
    """With one worker, the application runs in the process that `main` configured."""
    monkeypatch.setattr(log_module, "_configured", True)
    assert log_module.configure_worker_logging(None, level=20) is False
