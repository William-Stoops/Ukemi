"""``ukemi init``: a first ``.ukemi.yml`` from what the repository already says.

The Python version comes from ``.python-version`` or ``requires-python``, the sources from a
``src`` layout or the packages at the root, the tests from ``tests`` or ``test``, the install
command from the test extra or requirements file the project already has. Only the AI provider
is asked: it is the client's choice, and Ukemi never makes it for them. Everything written is
printed with where it came from, to be checked before the first run.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from ukemi.ai_catalog import catalog
from ukemi.config import SUPPORTED_PYTHON
from ukemi.domain.errors import ConfigError

if TYPE_CHECKING:
    from pathlib import Path

# Directories at the root that hold no product code.
_NOT_SOURCES: Final = frozenset(
    {"tests", "test", "docs", "doc", "examples", "scripts", "benchmarks", "bench", "build", "dist"}
)
_TEST_EXTRAS: Final = ("test", "tests", "testing", "dev")
_REQUIREMENTS: Final = (
    "requirements-test.txt",
    "requirements-dev.txt",
    "test-requirements.txt",
    "dev-requirements.txt",
)
_PLAIN: Final = re.compile(r"[A-Za-z_/-][A-Za-z0-9_./-]*")
_YAML_WORDS: Final = frozenset({"true", "false", "yes", "no", "on", "off", "null", "y", "n"})
_CLAUSE: Final = re.compile(r"^\s*(~=|==|!=|<=|>=|<|>)\s*(\d+)(?:\.(\d+|\*))?(?:\.(\d+|\*))?\s*$")


@dataclass(frozen=True, slots=True)
class Found:
    """One detected value and where it came from."""

    value: str | tuple[str, ...]
    source: str


@dataclass(frozen=True, slots=True)
class Detected:
    """What the repository says about itself."""

    python: Found
    sources: Found
    tests: Found
    install: Found


def detect(repo: Path, running_python: str) -> Detected:
    """Read the Python version, sources, tests and install command of ``repo``.

    Raises:
        ConfigError: No supported Python fits, or no sources, tests or packaging file are found.
    """
    project = _pyproject(repo)
    return Detected(
        python=_python(repo, project, running_python),
        sources=_sources(repo),
        tests=_tests(repo),
        install=_install(repo, project),
    )


def provider_value(answer: str) -> str | dict[str, str]:
    """The ``ai`` value for the provider the user named: a catalog name or a server URL.

    Raises:
        ConfigError: Neither.
    """
    answer = answer.strip()
    if answer in catalog().providers:
        return answer
    if re.match(r"^https?://[^\s/]+", answer):
        return {"url": answer}
    names = ", ".join(sorted(catalog().providers))
    raise ConfigError(f"the AI provider is one of {names}, or the URL of a server, not {answer!r}")


def render(detected: Detected, ai: str | dict[str, str], today: str) -> str:
    """The ``.ukemi.yml`` text: the detected values, the provider, nothing else."""
    q = _scalar

    def one(found: Found) -> str:
        return q(found.value) if isinstance(found.value, str) else listed(found)

    def listed(found: Found) -> str:
        return "[" + ", ".join(q(item) for item in found.value) + "]"

    if isinstance(ai, str):
        ai_line = f"ai: {q(ai)}  # your provider; its model comes from Ukemi's catalog"
    else:
        ai_line = f"ai: {{url: {q(ai['url'])}}}  # your server; its model is read from /models"
    return (
        f"# Written by `ukemi init` on {today}. Check each value; see docs/spec.md 6.4.\n"
        "version: 1\n"
        f"python: {one(detected.python)}  # {detected.python.source}\n"
        f"install: {one(detected.install)}  # {detected.install.source}\n"
        f"sources: {listed(detected.sources)}  # {detected.sources.source}\n"
        "tests:\n"
        f"  paths: {listed(detected.tests)}  # {detected.tests.source}\n"
        f"{ai_line}\n"
    )


def _scalar(value: str) -> str:
    """``value`` as a YAML scalar: plain when it reads back as the same string, quoted if not."""
    if _PLAIN.fullmatch(value) and value.lower() not in _YAML_WORDS:
        return value
    return "'" + value.replace("'", "''") + "'"


def _pyproject(repo: Path) -> dict[str, object]:
    path = repo / "pyproject.toml"
    if not path.is_file():
        return {}
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as err:
        raise ConfigError(f"pyproject.toml does not parse: {err}") from err


def _python(repo: Path, project: dict[str, object], running: str) -> Found:
    pinned = repo / ".python-version"
    if pinned.is_file():
        lines = pinned.read_text(encoding="utf-8").split()
        version = ".".join(lines[0].split(".")[:2]) if lines else ""
        if version not in SUPPORTED_PYTHON:
            raise ConfigError(
                f".python-version asks for {version or 'nothing'}: Ukemi runs 3.10 to 3.13"
            )
        return Found(version, ".python-version")
    table = project.get("project")
    spec = table.get("requires-python") if isinstance(table, dict) else None
    if isinstance(spec, str):
        fitting = [v for v in SUPPORTED_PYTHON if _satisfies(v, spec)]
        if not fitting:
            raise ConfigError(f"requires-python {spec!r} fits none of 3.10 to 3.13")
        return Found(fitting[-1], f"the newest version requires-python {spec!r} allows")
    if running not in SUPPORTED_PYTHON:
        raise ConfigError("the repository does not say its Python version: set python yourself")
    return Found(running, "nothing in the repository says: the Python running Ukemi")


def _satisfies(version: str, spec: str) -> bool:
    """Whether some release of ``version`` (a minor, like ``3.12``) meets all of ``spec``."""
    major, minor = version.split(".")
    have = (int(major), int(minor))
    for clause in spec.split(","):
        found = _CLAUSE.match(clause)
        if found is None:
            raise ConfigError(f"cannot read requires-python {spec!r}")
        op, major, minor, patch = found.groups()
        if not _clause(op, have, (int(major), minor), patch):
            return False
    return True


def _clause(  # noqa: PLR0911 (one branch per operator)
    op: str, have: tuple[int, int], wanted: tuple[int, str | None], patch: str | None
) -> bool:
    major, minor = wanted
    if minor == "*":  # ==3.* or !=3.*
        return (have[0] == major) == (op == "==")
    target = (major, int(minor or 0))
    if op in {">=", ">"}:  # 3.10 has a release above 3.10.0 and any 3.10.z
        return have >= target
    if op == "<=":
        return have <= target
    if op == "<":  # 3.12.0 is below 3.12.1, not below 3.12
        return have < target or (have == target and patch not in {None, "*", "0"})
    if op == "==":
        return have == target
    if op == "!=":  # only a whole minor, 3.11.*, rules a minor out
        return have != target or patch != "*"
    return have == target if patch is not None else have >= target and have[0] == major  # ~=


def _sources(repo: Path) -> Found:
    src = repo / "src"
    if src.is_dir() and any(src.rglob("*.py")):
        return Found(("src",), "the src layout")
    packages = sorted(
        path.name
        for path in repo.iterdir()
        if path.is_dir()
        and not path.name.startswith(".")
        and path.name not in _NOT_SOURCES
        and (path / "__init__.py").is_file()
    )
    if not packages:
        raise ConfigError("no src/ and no package at the root: set sources yourself")
    return Found(tuple(packages), "the packages at the root")


def _tests(repo: Path) -> Found:
    for name in ("tests", "test"):
        if (repo / name).is_dir():
            return Found((name,), f"the {name}/ folder")
    raise ConfigError("no tests/ or test/ folder: Ukemi needs a pytest suite")


def _install(repo: Path, project: dict[str, object]) -> Found:
    if not any((repo / name).is_file() for name in ("pyproject.toml", "setup.py", "setup.cfg")):
        raise ConfigError(
            "no pyproject.toml, setup.py or setup.cfg: Ukemi needs an editable install"
        )
    table = project.get("project")
    extras = table.get("optional-dependencies") if isinstance(table, dict) else None
    for extra in _TEST_EXTRAS:
        if isinstance(extras, dict) and extra in extras:
            return Found(f'pip install -e ".[{extra}]"', f"the {extra} extra of pyproject.toml")
    for name in _REQUIREMENTS:
        if (repo / name).is_file():
            return Found(f"pip install -e . -r {name}", name)
    return Found("pip install -e . pytest", "no test extra or file: pytest added by hand")
