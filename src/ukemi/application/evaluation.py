"""Assembly of evaluation trees: a trusted tree plus allowed files plus hidden tests."""

from __future__ import annotations

import shutil
from typing import TYPE_CHECKING

from ukemi.domain.errors import SecurityViolationError
from ukemi.domain.paths import UnsafePathError, is_within, normalize_relative

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path


def safe_target(root: Path, relative: str, allowed_roots: tuple[str, ...]) -> Path:
    """Resolve ``relative`` under ``root``, refusing escapes and paths outside ``allowed_roots``.

    Raises:
        SecurityViolationError: The path is unsafe, escapes ``root`` (also through a symbolic
            link) or lies outside every allowed root.
    """
    try:
        clean = normalize_relative(relative)
    except UnsafePathError as err:
        raise SecurityViolationError(str(err)) from err
    if not any(is_within(clean, allowed) for allowed in allowed_roots):
        raise SecurityViolationError(f"path outside its allowed roots: {clean}")
    target = root / clean
    resolved_root = root.resolve()
    if not target.resolve().is_relative_to(resolved_root) or any(
        parent.is_symlink() for parent in target.parents if parent.is_relative_to(root)
    ):
        raise SecurityViolationError(f"path escapes the evaluation tree: {clean}")
    return target


def copy_tree(source: Path, dest: Path) -> None:
    """Copy a tree without following symbolic links."""
    shutil.copytree(source, dest, symlinks=True, dirs_exist_ok=True)
    for path in sorted(dest.rglob("*"), reverse=True):
        if path.is_symlink():
            path.unlink()


def write_files(
    root: Path, files: Iterable[tuple[str, str | bytes]], allowed_roots: tuple[str, ...]
) -> None:
    """Write files into a tree, each checked with ``safe_target``."""
    for relative, content in files:
        target = safe_target(root, relative, allowed_roots)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_symlink():
            target.unlink()
        if isinstance(content, bytes):
            target.write_bytes(content)
        else:
            target.write_text(content, encoding="utf-8")


def delete_files(root: Path, paths: Iterable[str], allowed_roots: tuple[str, ...]) -> None:
    """Delete files from a tree, each checked with ``safe_target``."""
    for relative in paths:
        target = safe_target(root, relative, allowed_roots)
        if target.is_file() or target.is_symlink():
            target.unlink()
