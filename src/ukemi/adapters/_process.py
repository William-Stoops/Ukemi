"""The only way Ukemi starts a subprocess (spec 12.1, 13.2).

Argument lists, never a shell; an explicit timeout; an allow-listed environment, so secrets read
by the tool never reach a child process; the whole process group is killed on timeout.
"""

from __future__ import annotations

import os
import signal
import subprocess
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

# Variables a child process may inherit. Proxy and certificate variables let pip work behind a
# corporate proxy; they are not secrets in the sense of spec 6.3 (see docs/spec-questions.md).
ALLOWED_ENV: Final = frozenset(
    {
        "PATH",
        "HOME",
        "LANG",
        "LC_ALL",
        "TMPDIR",
        "CI",
        "PYTHONDONTWRITEBYTECODE",
        "PYTHONHASHSEED",
        "PYTHONUTF8",
        "PYTHONIOENCODING",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "NO_PROXY",
        "http_proxy",
        "https_proxy",
        "no_proxy",
        "SSL_CERT_FILE",
        "SSL_CERT_DIR",
        "REQUESTS_CA_BUNDLE",
        "PIP_INDEX_URL",
        "PIP_EXTRA_INDEX_URL",
        "PIP_CERT",
        "PIP_FIND_LINKS",
        "PIP_NO_INDEX",
        "DOCKER_HOST",
        "DOCKER_CONFIG",
    }
)
KILL_GRACE_S: Final = 10.0


@dataclass(frozen=True, slots=True)
class CommandResult:
    """What a finished (or killed) subprocess left behind."""

    returncode: int
    stdout: bytes
    stderr: bytes
    timed_out: bool
    duration_s: float

    def stderr_tail(self, limit: int = 2000) -> str:
        """Last characters of standard error, decoded leniently (for infrastructure errors)."""
        return self.stderr[-limit:].decode("utf-8", errors="replace").strip()


def child_environment(extra: Mapping[str, str] | None = None) -> dict[str, str]:
    """The environment of a child process: allow-listed variables plus ``extra``."""
    env = {key: value for key, value in os.environ.items() if key in ALLOWED_ENV}
    env.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
    if extra:
        env.update(extra)
    return env


def run_command(
    argv: Sequence[str],
    *,
    timeout_s: float,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    stdin: bytes | None = None,
    capture: bool = True,
) -> CommandResult:
    """Run one command and wait for it.

    Args:
        argv: Program and arguments; the program is looked up in ``PATH``.
        timeout_s: Hard limit; the process group is killed when it is reached.
        cwd: Working directory.
        env: Extra variables added to the allow-listed environment.
        stdin: Bytes written to standard input.
        capture: Keep standard output and error; when False they are discarded.

    Returns:
        The result. A non-zero exit code is not an error here: callers decide.

    Raises:
        FileNotFoundError: The program does not exist.
    """
    sink = subprocess.PIPE if capture else subprocess.DEVNULL
    started = time.monotonic()
    process = subprocess.Popen(
        list(argv),
        cwd=cwd,
        env=child_environment(env),
        stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
        stdout=sink,
        stderr=sink,
        start_new_session=True,
    )
    timed_out = False
    try:
        out, err = process.communicate(input=stdin, timeout=timeout_s)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_group(process)
        out, err = process.communicate()
    return CommandResult(
        returncode=process.returncode,
        stdout=out or b"",
        stderr=err or b"",
        timed_out=timed_out,
        duration_s=time.monotonic() - started,
    )


def _kill_group(process: subprocess.Popen[bytes]) -> None:
    try:
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=KILL_GRACE_S)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        return
