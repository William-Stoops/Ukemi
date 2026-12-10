"""Docker and gitleaks on this machine, checked through ``run_command``."""

from __future__ import annotations

from typing import Final

from ukemi.adapters._process import run_command
from ukemi.ports.host import ToolStatus

CHECK_TIMEOUT_S: Final = 30.0


class LocalHostTools:
    """The ``HostTools`` port: asks each tool for its version."""

    def __init__(self, gitleaks: str = "gitleaks") -> None:
        """Use ``gitleaks``, a name looked up in ``PATH`` or a path (``UKEMI_GITLEAKS``)."""
        self._gitleaks = gitleaks

    def check(self) -> tuple[ToolStatus, ...]:
        """Docker, whose engine runs every test, then gitleaks, which scans every exercise."""
        return (
            _status(
                "Docker",
                ["docker", "info", "--format", "{{.ServerVersion}}"],
                missing="not installed: see https://docs.docker.com/get-started/get-docker/",
                failing="installed, but its engine does not answer: start Docker",
            ),
            _status(
                "gitleaks",
                [self._gitleaks, "version"],
                missing="not installed: run scripts/install-gitleaks.sh, or set UKEMI_GITLEAKS",
                failing="installed, but `gitleaks version` fails",
            ),
        )


def _status(name: str, argv: list[str], *, missing: str, failing: str) -> ToolStatus:
    try:
        result = run_command(argv, timeout_s=CHECK_TIMEOUT_S)
    except FileNotFoundError:
        return ToolStatus(name, ready=False, detail=missing)
    if result.timed_out or result.returncode != 0:
        return ToolStatus(name, ready=False, detail=failing)
    version = result.stdout.decode("utf-8", errors="replace").strip().splitlines()
    return ToolStatus(name, ready=True, detail=version[0] if version else "ready")
