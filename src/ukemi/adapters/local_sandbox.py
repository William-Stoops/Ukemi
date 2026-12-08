"""An UNSAFE stand-in for the sandbox: runs code directly on this machine.

Allowed only in Ukemi's own tests and in ``ukemi try --unsafe`` on open-source repositories
(spec 5.4). It offers no isolation at all: no network cut, no limits, full access to files.
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from ukemi.ports.sandbox import SandboxEnvironment
from ukemi.ports.tests import PytestRequest

if TYPE_CHECKING:
    from collections.abc import Sequence

    from ukemi.adapters.pytest_runner import PytestEnvironmentFactory, PytestRunner
    from ukemi.domain.models import TestRunResult
    from ukemi.ports.tests import PreparedEnvironment


class UnsafeLocalSandbox:
    """Builds one virtual environment against a fixed working directory and syncs trees in.

    An editable install points at the directory it was built from, so every evaluation tree
    is copied into that same directory before pytest runs, like ``/work`` in the container.
    """

    def __init__(
        self,
        python: str,
        factory: PytestEnvironmentFactory,
        runner: PytestRunner,
        work_root: Path,
    ) -> None:
        """Wire the host runner; ``work_root`` must be private to this run."""
        self._python = python
        self._factory = factory
        self._runner = runner
        self._work = Path(tempfile.mkdtemp(prefix="unsafe-work-", dir=work_root))
        self._prepared: dict[Path, PreparedEnvironment] = {}

    def _sync(self, tree: Path) -> None:
        shutil.rmtree(self._work)
        shutil.copytree(tree, self._work, symlinks=False)

    def prepare(self, tree: Path, install: Sequence[str]) -> SandboxEnvironment:
        """Build the environment from a copy of ``tree`` at the fixed working directory."""
        self._sync(tree)
        prepared = self._factory.prepare(self._work, self._python, install)
        self._prepared[prepared.root] = prepared
        return SandboxEnvironment(root=prepared.root, image="unsafe-local")

    def run_pytest(
        self, tree: Path, env: SandboxEnvironment, args: Sequence[str], timeout_s: float
    ) -> TestRunResult:
        """Copy ``tree`` to the working directory and run pytest there, unconfined."""
        self._sync(tree)
        prepared = self._prepared[env.root]
        return self._runner.run(self._work, prepared, PytestRequest(tuple(args), timeout_s))
