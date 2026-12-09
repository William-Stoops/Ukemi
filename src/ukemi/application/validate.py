"""Validation of a candidate exercise in the sandbox (checks C2 to C5, C8; SEC-07).

Every execution of candidate code (the mutated module, hidden tests, the reference change)
happens through the ``Sandbox`` port, with no network and no secret.
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Final

from ukemi.application.evaluation import copy_tree, write_files
from ukemi.domain import checks
from ukemi.domain.errors import CheckFailedError, VcsError
from ukemi.domain.models import HiddenSuite, TestRunResult, Verdict, VerdictOutcome
from ukemi.domain.verdict import judge_run

if TYPE_CHECKING:
    from collections.abc import Sequence

    from ukemi.config import UkemiConfig
    from ukemi.domain.models import ReferenceChange
    from ukemi.ports.sandbox import Sandbox, SandboxEnvironment
    from ukemi.ports.vcs import Vcs


HIDDEN_TIME_LIMIT_S: Final = 60.0
STABLE_RUNS: Final = 3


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

    def execute_change(
        self,
        exercise_tree: Path,
        hidden_files: Sequence[tuple[str, str]],
        fail_to_pass: Sequence[str],
        reference_diff: str,
        config: UkemiConfig,
        flaky: frozenset[str],
    ) -> HiddenSuite:
        """Validate a change request (spec 7.2, checks C2 to C5 and C8).

        C3: FAIL_TO_PASS tests fail on the base tree. C2: once the reference is applied, every
        FAIL_TO_PASS test is collected. C4: every hidden test passes, three runs in a row (one
        full run, two runs of the hidden tests). C5: no existing test breaks. C8: the hidden
        tests pass in the sandbox, without network, in under 60 seconds.

        Raises:
            CheckFailedError: A check fails.
        """
        env = self.environment(exercise_tree, config)
        full = (*config.pytest_args, *config.tests.paths)
        hidden_paths = tuple(path for path, _ in hidden_files)
        only_hidden = (*config.pytest_args, *hidden_paths)
        timeout = config.tests.timeout_minutes * 60.0
        scratch = Path(tempfile.mkdtemp(prefix="validate-", dir=self._work_root))
        try:
            base_tree = scratch / "base"
            copy_tree(exercise_tree, base_tree)
            write_files(base_tree, hidden_files, config.tests.paths)
            base = self._sandbox.run_pytest(base_tree, env, full, timeout)
            checks.check_fail_before(base, fail_to_pass)
            reference_tree = scratch / "reference"
            copy_tree(base_tree, reference_tree)
            try:
                self._vcs.apply_patch(reference_tree, reference_diff)
            except VcsError as err:
                raise CheckFailedError("C1", "the reference change does not apply") from err
            after = self._sandbox.run_pytest(reference_tree, env, full, timeout)
            hidden_ids = _ids_in(after, hidden_paths)
            missing = set(fail_to_pass) - set(hidden_ids)
            if missing:
                raise CheckFailedError("C2", f"{len(missing)} FAIL_TO_PASS tests are not collected")
            checks.check_pass_after(after, hidden_ids)
            existing = TestRunResult(
                tuple((t, o) for t, o in base.outcomes if t.split("::", 1)[0] not in hidden_paths),
                base.duration_s,
            )
            pass_to_pass = checks.pass_to_pass_ids(existing, hidden_ids, flaky)
            checks.check_no_regression(after, pass_to_pass)
            for _ in range(STABLE_RUNS - 1):
                again = self._sandbox.run_pytest(reference_tree, env, only_hidden, timeout)
                checks.check_pass_after(again, hidden_ids)
                if again.duration_s > HIDDEN_TIME_LIMIT_S:
                    raise CheckFailedError(
                        "C8", f"the hidden tests take {again.duration_s:.0f} s (limit 60 s)"
                    )
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        return HiddenSuite(
            tuple(hidden_files), hidden_ids, tuple(sorted(set(fail_to_pass))), pass_to_pass
        )

    def judge_patch(
        self, exercise_tree: Path, hidden: HiddenSuite, diff: str, config: UkemiConfig
    ) -> Verdict:
        """Judge a patch the way a participant's submission is judged (the blind solve, P7).

        A patch that does not apply fails with no hidden test passed.
        """
        env = self.environment(exercise_tree, config)
        scratch = Path(tempfile.mkdtemp(prefix="blind-", dir=self._work_root))
        try:
            tree = scratch / "solve"
            copy_tree(exercise_tree, tree)
            try:
                self._vcs.apply_patch(tree, diff)
            except VcsError:
                return Verdict(VerdictOutcome.FAILED, 0, len(hidden.test_ids), 0)
            write_files(tree, hidden.files, config.tests.paths)
            run = self._sandbox.run_pytest(
                tree,
                env,
                (*config.pytest_args, *config.tests.paths),
                config.tests.timeout_minutes * 60.0,
            )
            return judge_run(run, hidden.test_ids, hidden.pass_to_pass)
        finally:
            shutil.rmtree(scratch, ignore_errors=True)


def _ids_in(run: TestRunResult, paths: tuple[str, ...]) -> tuple[str, ...]:
    """Test ids of ``run`` that belong to the given files."""
    return tuple(sorted(t for t, _ in run.outcomes if t.split("::", 1)[0] in paths))
