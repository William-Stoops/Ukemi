"""Where a repository keeps its code, read from its layout.

``ukemi init`` writes what it finds as ``sources``; ``ukemi report`` uses it on a repository
without ``.ukemi.yml``, so that imports resolve as they do for Python: `src/pkg/a.py` is
`pkg.a`, not `src.pkg.a`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from ukemi.domain.errors import ConfigError

if TYPE_CHECKING:
    from pathlib import Path

# Directories at the root that hold no product code.
NOT_SOURCES: Final = frozenset(
    {"tests", "test", "docs", "doc", "examples", "scripts", "benchmarks", "bench", "build", "dist"}
)


@dataclass(frozen=True, slots=True)
class Found:
    """One detected value and where it came from."""

    value: str | tuple[str, ...]
    source: str


def detect_sources(repo: Path) -> Found:
    """The `src` layout, else the packages at the root.

    Raises:
        ConfigError: The repository has neither: the sources must be set by hand.
    """
    src = repo / "src"
    if src.is_dir() and any(src.rglob("*.py")):
        return Found(("src",), "the src layout")
    packages = sorted(
        path.name
        for path in repo.iterdir()
        if path.is_dir()
        and not path.name.startswith(".")
        and path.name not in NOT_SOURCES
        and (path / "__init__.py").is_file()
    )
    if not packages:
        raise ConfigError("no src/ and no package at the root: set sources yourself")
    return Found(tuple(packages), "the packages at the root")
