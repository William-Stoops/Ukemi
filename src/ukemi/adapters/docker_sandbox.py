"""The ``Sandbox`` port on Docker (spec 10.4).

Two phases:

* ``prepare`` builds a virtual environment at ``/venv`` inside the pinned image, **with**
  network, from a copy of a trusted tree (the exercise tree, never a submission).
* ``run_pytest`` runs pytest on an evaluation tree with no network, a read-only root file
  system, a non-root user, no capabilities and hard limits on CPU, memory, processes, files and
  time. Container output is discarded; only the JUnit file in ``/out`` is read back.

The Docker socket is never mounted. The container is named, so a timeout kills it, not only
the client process.
"""

from __future__ import annotations

import os
import secrets
import shutil
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING, Final

from ukemi.adapters._process import CommandResult, run_command
from ukemi.adapters.junit import parse_junit
from ukemi.domain.errors import SandboxError
from ukemi.ports.sandbox import SandboxEnvironment

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from ukemi.domain.models import TestRunResult

SANDBOX_USER: Final = "10001:10001"
BUILD_TIMEOUT_S: Final = 900.0
DOCKER_TIMEOUT_S: Final = 60.0
KILL_GRACE_S: Final = 10.0
REMOVAL_POLL_S: Final = 0.2
REMOVAL_POLLS: Final = int(DOCKER_TIMEOUT_S / REMOVAL_POLL_S)
CONTAINER_PATH: Final = "/venv/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
_DOCKER_FAILURES: Final = frozenset({125, 126, 127})
_HARDENING: Final = (
    "--cap-drop",
    "ALL",
    "--security-opt",
    "no-new-privileges",
    "--read-only",
    "--pids-limit",
    "256",
    "--ulimit",
    "nofile=1024:1024",
)
_RUN_LIMITS: Final = (
    "--network",
    "none",
    "--user",
    SANDBOX_USER,
    "--tmpfs",
    "/tmp:rw,nosuid,nodev,size=512m",  # noqa: S108 (a tmpfs inside the container)
    "--memory",
    "2g",
    "--memory-swap",
    "2g",
    "--cpus",
    "2",
)
_PYTEST_FLAGS: Final = (
    "-p",
    "no:cacheprovider",
    "-o",
    "junit_family=xunit1",
    "--rootdir=/work",
    "--junitxml=/out/junit.xml",
)
_BUILD_ENV: Final = {
    "HOME": "/tmp",  # noqa: S108
    "PATH": CONTAINER_PATH,
    "PIP_NO_CACHE_DIR": "1",
    "PIP_DISABLE_PIP_VERSION_CHECK": "1",
    "PYTHONDONTWRITEBYTECODE": "1",
    "SETUPTOOLS_SCM_PRETEND_VERSION": "0.0.0",
}
_CA_MOUNT: Final = "/etc/ukemi/ca.pem"


def make_readable(root: Path) -> None:
    """Give the sandbox user read access: directories 0755, files keep exec bits plus 0644."""
    root.chmod(0o755)
    for path in root.rglob("*"):
        if path.is_symlink():
            continue
        if path.is_dir():
            path.chmod(0o755)
        else:
            path.chmod(path.stat().st_mode & 0o111 | 0o644)


class DockerSandbox:
    """``Sandbox`` implementation running ``docker`` through its command line."""

    def __init__(
        self,
        image: str,
        work_root: Path,
        *,
        build_network: str = "bridge",
        build_env: Mapping[str, str] | None = None,
        ca_bundle: Path | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Configure the sandbox.

        Args:
            image: Image reference pinned by digest (``python:3.12-slim@sha256:...``).
            work_root: Private directory for virtual environments, copies and reports.
            build_network: Docker network of the build phase (``host`` behind a local proxy).
            build_env: Extra variables for the build phase only (proxy settings, index URL).
            ca_bundle: Certificate bundle mounted read-only for pip during the build phase.
            sleep: Waiting function while a killed container is removed, for tests.
        """
        self._image = image
        self._work_root = work_root
        self._build_network = build_network
        self._build_env = dict(build_env or {})
        self._ca_bundle = ca_bundle
        self._sleep = sleep

    def _docker(self, args: Sequence[str], *, timeout_s: float, name: str) -> CommandResult:
        try:
            result = run_command(
                ["docker", "run", "--rm", "--name", name, *args],
                timeout_s=timeout_s,
                capture=False,
            )
        except FileNotFoundError as err:
            raise SandboxError("docker is not installed or not in PATH") from err
        if result.timed_out:
            self._kill(name)
        return result

    def _kill(self, name: str) -> None:
        """Kill the container of a run that timed out, and return once it is gone.

        ``docker run --rm`` waits for the removal, but its client has just been killed: the
        daemon removes the container on its own, and ``docker rm --force`` may answer at once
        that this removal is in progress. Returning then left the container listed for a
        moment on a slow host, where the next run or a check could see it.

        Raises:
            SandboxError: The container is still there after ``DOCKER_TIMEOUT_S``.
        """
        run_command(["docker", "kill", name], timeout_s=DOCKER_TIMEOUT_S)
        run_command(["docker", "rm", "--force", name], timeout_s=DOCKER_TIMEOUT_S)
        for _ in range(REMOVAL_POLLS):
            found = run_command(
                ["docker", "container", "inspect", name], timeout_s=DOCKER_TIMEOUT_S
            )
            if found.returncode != 0:  # "No such container"
                return
            self._sleep(REMOVAL_POLL_S)
        raise SandboxError(
            f"container {name} is still there {DOCKER_TIMEOUT_S:.0f} s after its kill"
        )

    def _build_args(self, build_tree: Path, venv: Path) -> list[str]:
        env = {**_BUILD_ENV, **self._build_env}
        args = [
            *_HARDENING,
            "--network",
            self._build_network,
            "--user",
            f"{os.getuid()}:{os.getgid()}",
            "--tmpfs",
            "/tmp:rw,nosuid,nodev,size=1g",  # noqa: S108 (a tmpfs inside the container)
        ]
        if self._ca_bundle is not None:
            args += ["-v", f"{self._ca_bundle.resolve()}:{_CA_MOUNT}:ro"]
            env.update(
                {"PIP_CERT": _CA_MOUNT, "SSL_CERT_FILE": _CA_MOUNT, "REQUESTS_CA_BUNDLE": _CA_MOUNT}
            )
        for key, value in sorted(env.items()):
            args += ["-e", f"{key}={value}"]
        args += [
            "-v",
            f"{build_tree}:/work:rw",
            "-v",
            f"{venv}:/venv:rw",
            "-w",
            "/work",
            self._image,
        ]
        return args

    def prepare(self, tree: Path, install: Sequence[str]) -> SandboxEnvironment:
        """Build ``/venv`` from a copy of ``tree`` with the install command.

        Raises:
            SandboxError: Docker fails, or the install command fails inside the image.
        """
        venv = Path(tempfile.mkdtemp(prefix="sandbox-venv-", dir=self._work_root))
        build_tree = Path(tempfile.mkdtemp(prefix="sandbox-build-", dir=self._work_root))
        shutil.copytree(tree, build_tree, dirs_exist_ok=True, symlinks=False)
        make_readable(build_tree)
        venv.chmod(0o755)
        base = self._build_args(build_tree, venv)
        for step, command in (("venv", ["python", "-m", "venv", "/venv"]), ("install", install)):
            name = f"ukemi-build-{secrets.token_hex(6)}"
            result = self._docker([*base, *command], timeout_s=BUILD_TIMEOUT_S, name=name)
            if result.timed_out or result.returncode != 0:
                raise SandboxError(
                    f"sandbox environment {step} step failed (exit {result.returncode}"
                    f"{', timed out' if result.timed_out else ''}); image {self._image}"
                )
        shutil.rmtree(build_tree, ignore_errors=True)
        make_readable(venv)
        return SandboxEnvironment(root=venv, image=self._image)

    def run_pytest(
        self,
        tree: Path,
        env: SandboxEnvironment,
        args: Sequence[str],
        timeout_s: float,
    ) -> TestRunResult:
        """Run pytest on ``tree`` in a locked-down container and parse the JUnit file.

        Raises:
            SandboxError: Docker itself failed (an infrastructure error, retried by callers).
        """
        out = Path(tempfile.mkdtemp(prefix="sandbox-out-", dir=self._work_root))
        out.chmod(0o777)  # the sandbox user (10001) writes the report here
        make_readable(tree)
        name = f"ukemi-run-{secrets.token_hex(6)}"
        docker_args = [
            *_HARDENING,
            *_RUN_LIMITS,
            "-e", "PYTHONDONTWRITEBYTECODE=1",
            "-e", "HOME=/tmp",
            "-e", f"PATH={CONTAINER_PATH}",
            "-v", f"{tree.resolve()}:/work:ro",
            "-v", f"{env.root.resolve()}:/venv:ro",
            "-v", f"{out}:/out:rw",
            "-w", "/work",
            env.image,
            "/venv/bin/python", "-m", "pytest", *_PYTEST_FLAGS, *args,
        ]  # fmt: skip
        result = self._docker(docker_args, timeout_s=timeout_s, name=name)
        junit = out / "junit.xml"
        if not result.timed_out and result.returncode in _DOCKER_FAILURES and not junit.exists():
            shutil.rmtree(out, ignore_errors=True)
            raise SandboxError(f"docker could not start the sandbox (exit {result.returncode})")
        parsed = parse_junit(junit, duration_s=result.duration_s, timed_out=result.timed_out)
        shutil.rmtree(out, ignore_errors=True)
        return parsed
