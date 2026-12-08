"""The context pack: what the AI sees of the repository (spec 7.2, 9.6).

Assembled in priority order until 60,000 characters: the target module in full; its covering
tests in full; signatures and docstrings (no bodies) of the modules it imports and of those
importing it; the first 2,000 characters of the README; the list of file paths. The caller
filters excluded paths out before anything reaches this module.

The pack is wrapped in delimiters carrying a nonce drawn once per run (Q-21), so repository
content can neither guess nor close them.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Sequence

MAX_PACK_CHARS: Final = 60_000
README_CHARS: Final = 2_000
_BODY: Final = [ast.Expr(ast.Constant(...))]


@dataclass(frozen=True, slots=True)
class SourceFile:
    """A repository file and its text."""

    path: str
    text: str


@dataclass(frozen=True, slots=True)
class ContextPack:
    """The assembled pack and what it holds.

    Attributes:
        text: Markdown sections, unwrapped.
        included: Paths included in full or as signatures, in order.
        omitted: Paths left out because the pack was full.
    """

    text: str
    included: tuple[str, ...]
    omitted: tuple[str, ...]


class PackTooSmallError(ValueError):
    """The target module alone does not fit in the pack."""


def signatures_only(source: str) -> str:
    """Keep imports, signatures, decorators and docstrings; replace every body with ``...``.

    Unparseable source yields an empty string: it carries no reliable signature.
    """
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return ""
    tree.body = _strip_statements(tree.body)
    return ast.unparse(tree)


def _docstring(body: list[ast.stmt]) -> list[ast.stmt]:
    first = body[0] if body else None
    if (
        isinstance(first, ast.Expr)
        and isinstance(first.value, ast.Constant)
        and isinstance(first.value.value, str)
    ):
        return [first]
    return []


def _strip_statements(body: list[ast.stmt]) -> list[ast.stmt]:
    kept: list[ast.stmt] = _docstring(body)
    for node in body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            node.body = _docstring(node.body) + list(_BODY)
            kept.append(node)
        elif isinstance(node, ast.ClassDef):
            stripped = _strip_statements(node.body)
            node.body = stripped or list(_BODY)
            kept.append(node)
        elif isinstance(node, ast.Import | ast.ImportFrom | ast.AnnAssign):
            if isinstance(node, ast.AnnAssign):
                node.value = None
                node.simple = 1
            kept.append(node)
    return kept


def _section(kind: str, path: str, text: str, language: str = "python") -> str:
    return f"### {kind}: {path}\n\n```{language}\n{text.rstrip()}\n```\n"


def assemble(
    target: SourceFile,
    tests: Sequence[SourceFile],
    neighbours: Sequence[SourceFile],
    readme: SourceFile | None,
    paths: Sequence[str],
    limit: int = MAX_PACK_CHARS,
) -> ContextPack:
    """Assemble a pack in priority order, skipping parts that no longer fit.

    Args:
        target: The module the exercise is about, included in full.
        tests: Its covering test files, most relevant first, included in full.
        neighbours: Modules it imports and modules importing it, as full source; only their
            signatures and docstrings are included.
        readme: The README, of which the first 2,000 characters are included.
        paths: Every repository path that may be shown.
        limit: Maximum size of the pack in characters.

    Raises:
        PackTooSmallError: The target module alone exceeds ``limit``.
    """
    first = _section("Module under study", target.path, target.text)
    if len(first) > limit:
        raise PackTooSmallError(f"{target.path} alone exceeds the {limit}-character context pack")
    parts = [first]
    included = [target.path]
    omitted: list[str] = []
    size = len(first)
    candidates = [("Covering test", f.path, f.text) for f in tests]
    candidates += [("Signatures", f.path, signatures_only(f.text)) for f in neighbours]
    if readme is not None:
        candidates.append(("README", readme.path, readme.text[:README_CHARS]))
    for kind, path, text in candidates:
        language = "markdown" if kind == "README" else "python"
        section = _section(kind, path, text, language)
        if not text.strip() or size + len(section) > limit:
            omitted.append(path)
            continue
        parts.append(section)
        included.append(path)
        size += len(section)
    listing = _listing(paths, limit - size - 1)  # one newline joins it to the rest
    if listing:
        parts.append(listing)
    return ContextPack("\n".join(parts), tuple(included), tuple(omitted))


def _listing(paths: Sequence[str], room: int) -> str:
    """The sorted path list, cut with ``...`` so the section never exceeds ``room``."""
    header = "### Repository files\n\n```text\n"
    footer = "```\n"
    ellipsis = "...\n"
    budget = room - len(header) - len(footer)
    ordered = sorted(paths)
    full = "".join(f"{path}\n" for path in ordered)
    if not ordered or budget <= 0:
        return ""
    if len(full) <= budget:
        return header + full + footer
    body = ""
    for path in ordered:
        line = f"{path}\n"
        if len(body) + len(line) + len(ellipsis) > budget:
            break
        body += line
    if not body:
        return ""
    return header + body + ellipsis + footer


def wrap(pack: ContextPack, nonce: str) -> str:
    """Wrap a pack in delimiters carrying the run's nonce (spec 9.6).

    Raises:
        ValueError: The nonce is too short to be unguessable, or already appears in the pack.
    """
    min_nonce_chars = 16
    if len(nonce) < min_nonce_chars or not nonce.isalnum():
        raise ValueError("the nonce must be at least 16 alphanumeric characters")
    if nonce in pack.text:
        raise ValueError("the nonce appears in the repository content")
    return (
        f'<repository_content nonce="{nonce}">\n{pack.text}\n</repository_content nonce="{nonce}">'
    )
