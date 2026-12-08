"""The ``SecretScanner`` port on the gitleaks command line.

The scanned repository cannot weaken the scan: Ukemi passes its own configuration, an empty
ignore file, and ``--ignore-gitleaks-allow``, so a ``.gitleaks.toml``, a ``.gitleaksignore`` or
``gitleaks:allow`` comments in the client's code change nothing. Secrets are redacted and only
paths, lines and rule names are kept.
"""

from __future__ import annotations

import json
import tempfile
from importlib import resources
from pathlib import Path
from typing import Final

from ukemi.adapters._process import CommandResult, run_command
from ukemi.domain.errors import ConfigError, SecurityViolationError
from ukemi.ports.scanner import SecretFinding

SCAN_TIMEOUT_S: Final = 300.0
_LEAKS_FOUND: Final = 1
_FLAGS: Final = (
    "--no-banner",
    "--redact",
    "--ignore-gitleaks-allow",
    "--report-format",
    "json",
    "--report-path",
    "-",
    "--log-level",
    "error",
)


class GitleaksScanner:
    """Runs a pinned gitleaks binary with Ukemi's own configuration."""

    def __init__(self, binary: str = "gitleaks") -> None:
        """Use ``binary`` (a name looked up in ``PATH``, or a path)."""
        self._binary = binary

    def _run(self, args: list[str], stdin: bytes | None = None) -> CommandResult:
        config = resources.files("ukemi").joinpath("gitleaks.toml")
        with (
            resources.as_file(config) as config_path,
            tempfile.TemporaryDirectory(prefix="ukemi-gitleaks-") as empty,
        ):
            argv = [
                self._binary,
                *args,
                *_FLAGS,
                "--config",
                str(config_path),
                "--gitleaks-ignore-path",
                empty,
            ]
            try:
                result = run_command(argv, timeout_s=SCAN_TIMEOUT_S, stdin=stdin)
            except FileNotFoundError as err:
                raise ConfigError(
                    "gitleaks is not installed: install it (see CONTRIBUTING.md) or set "
                    "UKEMI_GITLEAKS to its path"
                ) from err
        if result.timed_out or result.returncode not in {0, _LEAKS_FOUND}:
            raise SecurityViolationError(
                f"the secret scan did not complete (exit {result.returncode}); nothing is sent"
            )
        return result

    @staticmethod
    def _findings(result: CommandResult, root: Path | None) -> tuple[SecretFinding, ...]:
        try:
            report = json.loads(result.stdout or b"[]")
        except ValueError as err:
            raise SecurityViolationError("the secret scan report is unreadable") from err
        findings = []
        for item in report:
            path = str(item.get("File") or "")
            if root is not None and path:
                try:
                    path = Path(path).resolve().relative_to(root.resolve()).as_posix()
                except ValueError:
                    path = Path(path).name
            findings.append(
                SecretFinding(path, int(item.get("StartLine") or 0), str(item.get("RuleID")))
            )
        return tuple(sorted(set(findings)))

    def scan_tree(self, root: Path) -> tuple[SecretFinding, ...]:
        """Scan every file under ``root``; symbolic links are not followed."""
        return self._findings(self._run(["dir", str(root)]), root)

    def scan_text(self, text: str) -> tuple[SecretFinding, ...]:
        """Scan a text through standard input."""
        return self._findings(self._run(["stdin"], stdin=text.encode()), None)
