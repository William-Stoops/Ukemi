"""Pure helpers for repository-relative POSIX paths and glob patterns.

Configuration globs (``exclude``, ``critical_paths``) use the familiar syntax: ``*`` matches
within one path segment, ``**`` matches any number of segments, ``?`` matches one character
and ``[...]`` a character class. Matching is case-sensitive, like git on Linux.
"""

from __future__ import annotations

import posixpath
import re
from functools import lru_cache

_MAX_PATTERN_LENGTH = 512


class UnsafePathError(ValueError):
    """A path is absolute, escapes its root, or is not a clean relative POSIX path."""


def normalize_relative(path: str) -> str:
    """Return ``path`` as a clean relative POSIX path, or raise.

    Args:
        path: A path that should stay inside the repository root.

    Returns:
        The normalized path, without ``./`` prefix or trailing slash.

    Raises:
        UnsafePathError: The path is empty, absolute, contains a backslash or a NUL byte,
            or climbs out of the root with ``..``.
    """
    if not path or "\x00" in path or "\\" in path:
        raise UnsafePathError(f"not a clean relative path: {path!r}")
    if path.startswith("/"):
        raise UnsafePathError(f"absolute path not allowed: {path!r}")
    normalized = posixpath.normpath(path)
    if normalized in {".", ".."} or normalized.startswith("../"):
        raise UnsafePathError(f"path escapes the repository root: {path!r}")
    return normalized


def is_within(path: str, root: str) -> bool:
    """Tell whether ``path`` is ``root`` itself or lies below it (both relative POSIX paths)."""
    root = root.rstrip("/")
    if root in {"", "."}:
        return True
    return path == root or path.startswith(root + "/")


@lru_cache(maxsize=256)
def _compile(pattern: str) -> re.Pattern[str]:
    if len(pattern) > _MAX_PATTERN_LENGTH:
        raise ValueError(f"glob pattern longer than {_MAX_PATTERN_LENGTH} characters")
    return re.compile(glob_to_regex(pattern))


def glob_to_regex(pattern: str) -> str:
    """Translate a path glob into an anchored regular expression.

    Args:
        pattern: Glob such as ``src/**/migrations/*.py``.

    Returns:
        A regular expression matching whole relative paths.

    Raises:
        ValueError: The pattern has an unterminated character class.
    """
    out: list[str] = ["^"]
    i = 0
    n = len(pattern)
    while i < n:
        char = pattern[i]
        if pattern.startswith("**/", i):
            out.append("(?:[^/]+/)*")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif char == "*":
            out.append("[^/]*")
            i += 1
        elif char == "?":
            out.append("[^/]")
            i += 1
        elif char == "[":
            end = pattern.find("]", i + 2 if pattern.startswith("[!", i) else i + 1)
            if end == -1:
                raise ValueError(f"unterminated character class in glob {pattern!r}")
            body = pattern[i + 1 : end]
            if body.startswith("!"):
                body = "^" + body[1:]
            out.append("[" + body.replace("\\", "\\\\") + "]")
            i = end + 1
        else:
            out.append(re.escape(char))
            i += 1
    out.append("$")
    return "".join(out)


def validate_glob(pattern: str) -> str:
    """Return ``pattern`` if it compiles, else raise ``ValueError`` with the reason."""
    try:
        _compile(pattern)
    except re.error as err:
        raise ValueError(f"invalid glob {pattern!r}: {err}") from err
    return pattern


def matches(path: str, pattern: str) -> bool:
    """Tell whether a relative POSIX path matches one glob."""
    return _compile(pattern).match(path) is not None


def matches_any(path: str, patterns: tuple[str, ...]) -> bool:
    """Tell whether a relative POSIX path matches at least one glob."""
    return any(matches(path, pattern) for pattern in patterns)
