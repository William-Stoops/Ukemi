"""Validation of a candidate exercise in the sandbox (checks C3 to C5, C8; SEC-07).

Every execution of candidate code (the mutated module, hidden tests, the reference change)
happens through the ``Sandbox`` port, with no network and no secret.
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from ukemi.application.evaluation import copy_tree, write_files
from ukemi.domain import checks
from ukemi.domain.errors import CheckFailedError, VcsError
from ukemi.domain.models import HiddenSuite

if TYPE_CHECKING:
    from ukemi.config import UkemiConfig
    from ukemi.domain.models import ReferenceChange
    from ukemi.ports.sandbox import Sandbox, SandboxEnvironment
    from ukemi.ports.vcs import Vcs


class ValidateCandidate:
    """Runs a candidate's base and reference trees in the sandbox."""

    def __init__(self, sandbox: Sandbox, vcs: Vcs, work_root: Path) -> None:
        """Inject the ports; ``work_root`` is a private scratch directory."""
        self._sandbox = sandbox
        self._vcs = vcs
        self._work_root = work_root
        self._env: SandboxEnvironment | None = None

    def environment(self, exercise_tree: Path, config: UkemiConfig) -> SandboxEnvironment:
        """Build the sandbox environment once per run, from an exercise tree."""
        if self._env is None:
            self._env = self._sandbox.prepare(exercise_tree, config.install_argv)
        return self._env

    def execute(
        self,
        exercise_tree: Path,
        hidden: HiddenSuite,
        reference: ReferenceChange,
        config: UkemiConfig,
        flaky: frozenset[str],
    ) -> HiddenSuite:
        """Run checks C3, C4 and C5 and complete the suite with its regression baseline.

        C3: hidden tests fail on the base tree. C4: they pass with the reference change.
        C5: no existing test breaks with the reference change.

        Raises:
            CheckFailedError: A check fails.
        """
        env = self.environment(exercise_tree, config)
        args = (*config.pytest_args, *config.tests.paths)
        timeout = config.tests.timeout_minutes * 60.0
        scratch = Path(tempfile.mkdtemp(prefix="validate-", dir=self._work_root))
        try:
            base_tree = scratch / "base"
            copy_tree(exercise_tree, base_tree)
            write_files(base_tree, hidden.files, config.tests.paths)
            base = self._sandbox.run_pytest(base_tree, env, args, timeout)
            checks.check_fail_before(base, hidden.fail_to_pass)
            pass_to_pass = checks.pass_to_pass_ids(base, hidden.test_ids, flaky)
            reference_tree = scratch / "reference"
            copy_tree(base_tree, reference_tree)
            try:
                self._vcs.apply_patch(reference_tree, reference.diff)
            except VcsError as err:
                raise CheckFailedError("C1", "the reference change does not apply") from err
            after = self._sandbox.run_pytest(reference_tree, env, args, timeout)
            checks.check_pass_after(after, hidden.test_ids)
            checks.check_no_regression(after, pass_to_pass)
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        return HiddenSuite(hidden.files, hidden.test_ids, hidden.fail_to_pass, pass_to_pass)
