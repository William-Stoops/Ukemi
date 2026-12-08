"""Unified diffs that ``git apply`` accepts, built from two versions of a file."""

from __future__ import annotations

import difflib

_NO_NEWLINE = "\\ No newline at end of file\n"


def _lines(text: str) -> list[str]:
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n" + _NO_NEWLINE
    return lines


def unified_diff(path: str, before: str | None, after: str, context: int = 3) -> str:
    """Return a git-style unified diff of one file, or an empty string if nothing changed.

    Args:
        path: Repository-relative POSIX path, used in the ``a/`` and ``b/`` headers.
        before: Original content, or None for a new file.
        after: New content.
        context: Lines of context around each change.
    """
    if before == after:
        return ""
    if before is None:
        body = difflib.unified_diff([], _lines(after), fromfile="/dev/null", tofile=f"b/{path}")
        header = f"diff --git a/{path} b/{path}\nnew file mode 100644\n"
        return header + "".join(body)
    body = difflib.unified_diff(
        _lines(before), _lines(after), fromfile=f"a/{path}", tofile=f"b/{path}", n=context
    )
    return f"diff --git a/{path} b/{path}\n" + "".join(body)
