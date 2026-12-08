"""Build the context pack of a run and check it for secrets before any AI call (spec 7.2).

Excluded paths never appear: not as files, not as signatures, not in the path list (FR-02,
SEC-09). The pack is scanned for secrets; a finding aborts the candidate.
"""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

from ukemi.domain import nodeids
from ukemi.domain.context_pack import (
    ContextPack,
    PackTooSmallError,
    SourceFile,
    assemble,
    wrap,
)
from ukemi.domain.errors import GenerationFailedError, SecurityViolationError
from ukemi.domain.paths import matches_any
from ukemi.domain.publication import removed_from_copy

if TYPE_CHECKING:
    from pathlib import Path

    from ukemi.application.analyze import Analysis
    from ukemi.config import UkemiConfig
    from ukemi.ports.scanner import SecretScanner

_READMES = ("README.md", "README.rst", "README.txt", "README")


class BuildContextPack:
    """Use case assembling, wrapping and scanning the pack for one module."""

    def __init__(self, scanner: SecretScanner) -> None:
        """Inject the secret scanner."""
        self._scanner = scanner

    def execute(
        self, analysis: Analysis, config: UkemiConfig, module: str, nonce: str
    ) -> tuple[ContextPack, str]:
        """Return the pack and its wrapped text, ready to lead every prompt of the run.

        Raises:
            GenerationFailedError: The module alone does not fit in the pack.
            SecurityViolationError: The pack holds a secret (only the rule is reported).
        """
        tree = analysis.tree
        allowed = [p for p in analysis.tracked_files if not removed_from_copy(p, config.exclude)]
        visible = frozenset(allowed)
        target = SourceFile(module, _read(tree, module))
        tests = [SourceFile(p, _read(tree, p)) for p in _covering_files(analysis, module, visible)]
        neighbours = [
            SourceFile(p, _read(tree, p))
            for p in _neighbours(analysis, module)
            if p in visible and not matches_any(p, config.exclude)
        ]
        readme = next(
            (SourceFile(name, _read(tree, name)) for name in _READMES if name in visible), None
        )
        try:
            pack = assemble(target, tests, neighbours, readme, allowed)
        except PackTooSmallError as err:
            raise GenerationFailedError("build_context", str(err)) from err
        findings = self._scanner.scan_text(pack.text)
        if findings:
            rules = ", ".join(sorted({finding.rule for finding in findings}))
            raise SecurityViolationError(
                f"the context pack holds {len(findings)} secrets ({rules}); nothing was sent "
                "to the AI: add the paths to exclude"
            )
        return pack, wrap(pack, nonce)


def _read(tree: Path, relative: str) -> str:
    return (tree / relative).read_text(encoding="utf-8", errors="replace")


def _covering_files(analysis: Analysis, module: str, visible: frozenset[str]) -> list[str]:
    """Test files covering the module, the ones with most covering tests first."""
    coverage = analysis.coverage.get(module)
    if coverage is None:
        return []
    usable = analysis.inventory.stable_ids
    counts: Counter[str] = Counter()
    for tests in coverage.contexts.values():
        for test_id in tests & usable:
            try:
                counts[nodeids.parse_test_id(test_id).file] += 1
            except nodeids.TestIdError:
                continue
    return [p for p, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])) if p in visible]


def _neighbours(analysis: Analysis, module: str) -> list[str]:
    """Modules the target imports, then modules importing it, each sorted."""
    imported = sorted(analysis.imports.get(module, frozenset()))
    importers = sorted(p for p, targets in analysis.imports.items() if module in targets)
    return list(dict.fromkeys([*imported, *importers]))
