"""The product's pytest suite on the runner: virtual environment, runs, per-test coverage.

Used by ``ukemi analyze`` and by mutation screening, which only execute the product's own code
(already run by the client's CI). Generated and participant code never runs here (SEC-07): it
goes through the ``Sandbox`` port.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from ukemi.adapters._process import CommandResult, run_command
from ukemi.adapters.junit import parse_junit
from ukemi.domain.errors import ConfigError, TestRunError
from ukemi.ports.tests import CoverageRun, FileCoverage, PreparedEnvironment, PytestRequest

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from ukemi.domain.models import TestRunResult

INSTALL_TIMEOUT_S: Final = 900.0
TOOL_TIMEOUT_S: Final = 300.0
PYTEST_COV_REQUIREMENT: Final = "pytest-cov>=5"
_FIXED_ENV: Final = {
    "PYTHONDONTWRITEBYTECODE": "1",
    "PIP_DISABLE_PIP_VERSION_CHECK": "1",
    # Projects versioned with setuptools-scm or hatch-vcs build from a copy without .git.
    "SETUPTOOLS_SCM_PRETEND_VERSION": "0.0.0",
}
_PYTEST_FLAGS: Final = ("-p", "no:cacheprovider", "-o", "junit_family=xunit1")
_PYTEST_FATAL_EXIT: Final = frozenset({2, 3, 4})
_CONTEXT_PHASES: Final = ("|run", "|setup", "|teardown")


def find_interpreter(version: str) -> str:
    """Locate a Python interpreter for ``version`` (``3.12``) on the runner.

    Raises:
        ConfigError: None is installed.
    """
    found = shutil.which(f"python{version}")
    if found:
        return found
    if f"{sys.version_info.major}.{sys.version_info.minor}" == version:
        return sys.executable
    raise ConfigError(
        f"Python {version} is not installed on this machine (configured in .ukemi.yml 'python'); "
        "install it or use actions/setup-python"
    )


def _venv_env(venv: Path, extra: Mapping[str, str] | None = None) -> dict[str, str]:
    bin_dir = venv / "bin"
    env = {
        **_FIXED_ENV,
        "VIRTUAL_ENV": str(venv),
        "PATH": f"{bin_dir}:/usr/local/bin:/usr/bin:/bin",
    }
    env.update(extra or {})
    return env


def _check(result: CommandResult, what: str) -> None:
    if result.timed_out:
        raise TestRunError(f"{what} timed out after {result.duration_s:.0f} s")
    if result.returncode != 0:
        raise TestRunError(f"{what} failed (exit {result.returncode}): {result.stderr_tail()}")


class PytestEnvironmentFactory:
    """Creates virtual environments under ``work_root``."""

    def __init__(self, work_root: Path) -> None:
        """Keep environments under ``work_root`` (a private temporary directory)."""
        self._work_root = work_root

    def prepare(self, tree: Path, python: str, install: Sequence[str]) -> PreparedEnvironment:
        """Create a venv, run the install command in ``tree``, add pytest-cov, freeze.

        Raises:
            ConfigError: The interpreter is missing, or pytest is not installed by ``install``.
            TestRunError: The install command fails.
        """
        interpreter = find_interpreter(python)
        venv = Path(tempfile.mkdtemp(prefix="venv-", dir=self._work_root))
        _check(
            run_command([interpreter, "-m", "venv", str(venv)], timeout_s=TOOL_TIMEOUT_S),
            "creating the virtual environment",
        )
        env = _venv_env(venv)
        _check(
            run_command(install, cwd=tree, env=env, timeout_s=INSTALL_TIMEOUT_S),
            "the install command",
        )
        python_bin = str(venv / "bin" / "python")
        probe = run_command([python_bin, "-c", "import pytest"], env=env, timeout_s=TOOL_TIMEOUT_S)
        if probe.returncode != 0:
            raise ConfigError("the install command does not install pytest")
        _check(
            run_command(
                [python_bin, "-m", "pip", "install", "--quiet", PYTEST_COV_REQUIREMENT],
                env=env,
                timeout_s=INSTALL_TIMEOUT_S,
            ),
            "installing pytest-cov",
        )
        version = run_command(
            [python_bin, "-c", "import platform; print(platform.python_version())"],
            env=env,
            timeout_s=TOOL_TIMEOUT_S,
        )
        freeze = run_command(
            [python_bin, "-m", "pip", "freeze", "--all"], env=env, timeout_s=TOOL_TIMEOUT_S
        )
        _check(freeze, "pip freeze")
        packages = tuple(sorted(line for line in freeze.stdout.decode().splitlines() if line))
        return PreparedEnvironment(venv, version.stdout.decode().strip(), packages)


class PytestRunner:
    """Runs pytest in a prepared environment on the runner."""

    def __init__(self, work_root: Path) -> None:
        """Write reports under ``work_root`` (a private temporary directory)."""
        self._work_root = work_root

    def _pytest(
        self,
        tree: Path,
        env: PreparedEnvironment,
        request: PytestRequest,
        extra_args: Sequence[str] = (),
        extra_env: Mapping[str, str] | None = None,
    ) -> tuple[TestRunResult, Path]:
        scratch = Path(tempfile.mkdtemp(prefix="run-", dir=self._work_root))
        junit = scratch / "junit.xml"
        # pytest builds test ids against --rootdir but collects from the working directory, which
        # the system reports with symlinks resolved (macOS: /var is /private/var). A rootdir
        # behind a symlink would turn every id into a path climbing out of it.
        tree = tree.resolve()
        argv = [
            str(env.root / "bin" / "python"),
            "-m",
            "pytest",
            *_PYTEST_FLAGS,
            f"--rootdir={tree}",
            f"--junitxml={junit}",
            *extra_args,
            *request.args,
        ]
        result = run_command(
            argv,
            cwd=tree,
            env=_venv_env(env.root, extra_env),
            timeout_s=request.timeout_s,
            capture=False,
        )
        if not result.timed_out and result.returncode in _PYTEST_FATAL_EXIT and not junit.exists():
            raise TestRunError(
                f"pytest could not run (exit {result.returncode}); reproduce with: "
                f"cd {tree} && {' '.join(argv)}"
            )
        return parse_junit(junit, duration_s=result.duration_s, timed_out=result.timed_out), scratch

    def run(self, tree: Path, env: PreparedEnvironment, request: PytestRequest) -> TestRunResult:
        """Run once and parse the JUnit report."""
        result, scratch = self._pytest(tree, env, request)
        shutil.rmtree(scratch, ignore_errors=True)
        return result

    def run_with_coverage(
        self, tree: Path, env: PreparedEnvironment, request: PytestRequest, sources: Sequence[str]
    ) -> CoverageRun:
        """Run once with ``--cov-context=test`` and read the contexts back.

        Raises:
            TestRunError: Coverage data cannot be produced.
        """
        scratch = Path(tempfile.mkdtemp(prefix="cov-", dir=self._work_root))
        data_file = scratch / ".coverage"
        coverage_env = {"COVERAGE_FILE": str(data_file)}
        cov_args = [
            *(f"--cov={source}" for source in sources),
            "--cov-context=test",
            "--cov-report=",
        ]
        result, run_scratch = self._pytest(tree, env, request, cov_args, coverage_env)
        shutil.rmtree(run_scratch, ignore_errors=True)
        report = scratch / "coverage.json"
        exported = run_command(
            [
                str(env.root / "bin" / "python"),
                "-m",
                "coverage",
                "json",
                "--show-contexts",
                "-o",
                str(report),
            ],
            cwd=tree.resolve(),
            env=_venv_env(env.root, coverage_env),
            timeout_s=TOOL_TIMEOUT_S,
        )
        _check(exported, "coverage json")
        files = _parse_coverage(json.loads(report.read_text(encoding="utf-8")), tree)
        shutil.rmtree(scratch, ignore_errors=True)
        return CoverageRun(result, files)


def _relative(name: str, tree: Path) -> str | None:
    path = Path(name)
    if path.is_absolute():
        try:
            return path.relative_to(tree.resolve()).as_posix()
        except ValueError:
            try:
                return path.relative_to(tree).as_posix()
            except ValueError:
                return None
    return path.as_posix()


def _test_id(context: str) -> str | None:
    for phase in _CONTEXT_PHASES:
        if context.endswith(phase):
            context = context[: -len(phase)]
            break
    return context or None


def _parse_coverage(data: Mapping[str, Any], tree: Path) -> dict[str, FileCoverage]:
    files: dict[str, FileCoverage] = {}
    for name, entry in data.get("files", {}).items():
        relative = _relative(str(name), tree)
        if relative is None:
            continue
        contexts: dict[int, frozenset[str]] = {}
        for line, names in entry.get("contexts", {}).items():
            tests = frozenset(t for t in (_test_id(str(c)) for c in names) if t)
            if tests:
                contexts[int(line)] = tests
        files[relative] = FileCoverage(
            statements=int(entry.get("summary", {}).get("num_statements", 0)),
            executed=frozenset(int(n) for n in entry.get("executed_lines", [])),
            contexts=contexts,
        )
    return files
