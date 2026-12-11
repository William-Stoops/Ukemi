"""The Docker sandbox's command lines, with docker scripted: no daemon needed."""

from __future__ import annotations

import pytest

from ukemi.adapters import docker_sandbox
from ukemi.adapters._process import CommandResult
from ukemi.adapters.docker_sandbox import DockerSandbox
from ukemi.domain.errors import SandboxError

IN_PROGRESS = b"Error response from daemon: removal of container x is already in progress"


def done(code=0, *, timed_out=False, stderr=b""):
    return CommandResult(code, b"", stderr, timed_out, 1.0)


@pytest.fixture
def docker(monkeypatch):
    """Record every docker command; ``inspect`` finds the container ``still`` more times."""
    calls: list[str] = []
    state = {"still": 0}

    def run(argv, **_):
        verb = argv[2] if argv[1] == "container" else argv[1]
        calls.append(verb)
        if verb == "run":
            return done(timed_out=True)  # the client is killed: --rm no longer waits
        if verb == "rm":
            return done(1, stderr=IN_PROGRESS)  # the daemon's own removal has begun
        if verb == "inspect":
            state["still"] -= 1
            return done(0 if state["still"] >= 0 else 1)
        return done()

    monkeypatch.setattr(docker_sandbox, "run_command", run)
    return calls, state


def test_a_timed_out_run_returns_once_its_container_is_gone(docker, tmp_path):
    calls, state = docker
    state["still"] = 2  # still listed twice after docker rm --force, as on a slow host
    naps: list[float] = []
    sandbox = DockerSandbox("python:3.12-slim@sha256:x", tmp_path, sleep=naps.append)
    result = sandbox._docker(["image", "python"], timeout_s=1, name="ukemi-run-x")
    assert result.timed_out
    assert calls == ["run", "kill", "rm", "inspect", "inspect", "inspect"]
    assert len(naps) == 2


def test_a_container_that_never_goes_is_an_infrastructure_error(docker, tmp_path):
    _, state = docker
    state["still"] = 10**6
    sandbox = DockerSandbox("python:3.12-slim@sha256:x", tmp_path, sleep=lambda _: None)
    with pytest.raises(SandboxError, match="ukemi-run-x is still there"):
        sandbox._docker(["image", "python"], timeout_s=1, name="ukemi-run-x")
