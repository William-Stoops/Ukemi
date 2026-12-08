"""Pure measurements of source modules and history (spec 7.1, steps 4 and 5).

Everything here works on text and plain data handed in by the application layer: source code
as strings, commit records, coverage contexts. Nothing reads a file or runs git.
"""

from __future__ import annotations

import ast
import io
import tokenize
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Final

from ukemi.domain.paths import is_within

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from ukemi.domain.models import CommitRecord

SMALL_INIT_LINES: Final = 10
CHURN_WINDOW: Final = timedelta(days=90)
HUMAN_TOUCH_WINDOW: Final = timedelta(days=30)

_NON_CODE_TOKENS: Final = frozenset(
    {
        tokenize.COMMENT,
        tokenize.NL,
        tokenize.NEWLINE,
        tokenize.INDENT,
        tokenize.DEDENT,
        tokenize.ENCODING,
        tokenize.ENDMARKER,
    }
)


def count_code_lines(source: str) -> int:
    """Count non-blank, non-comment lines.

    A line counts when at least one code token (name, operator, literal, docstring) starts or
    continues on it. Unparseable source falls back to counting non-blank lines that do not
    start with ``#``.

    Args:
        source: Python source code.

    Returns:
        Number of lines of code.
    """
    lines: set[int] = set()
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type in _NON_CODE_TOKENS:
                continue
            lines.update(range(token.start[0], token.end[0] + 1))
    except (tokenize.TokenError, SyntaxError):
        return sum(
            1 for line in source.splitlines() if line.strip() and not line.lstrip().startswith("#")
        )
    return len(lines)


def is_test_file(path: str, test_paths: tuple[str, ...]) -> bool:
    """Tell whether ``path`` is test code: under a test path, or named like a pytest file."""
    name = path.rsplit("/", 1)[-1]
    if name == "conftest.py" or name.startswith("test_") or name.endswith("_test.py"):
        return True
    return any(is_within(path, root) for root in test_paths)


def candidate_modules(
    python_files: Iterable[tuple[str, int]],
    test_paths: tuple[str, ...],
    excluded: Iterable[str],
) -> tuple[str, ...]:
    """Select the modules worth profiling (spec 7.1, step 4).

    Args:
        python_files: Pairs of (path, lines of code) for every ``.py`` file under the sources.
        test_paths: Configured test directories.
        excluded: Paths matched by ``exclude``; never selected.

    Returns:
        Sorted module paths: not excluded, not tests, and not a small ``__init__.py``.
    """
    excluded_set = frozenset(excluded)
    selected = [
        path
        for path, lines in python_files
        if path not in excluded_set
        and not is_test_file(path, test_paths)
        and not (path.endswith("/__init__.py") and lines < SMALL_INIT_LINES)
    ]
    return tuple(sorted(selected))


@dataclass(frozen=True, slots=True)
class ModuleName:
    """Dotted import name of a module file."""

    dotted: str
    is_package: bool


def module_name(path: str, import_roots: tuple[str, ...]) -> ModuleName | None:
    """Return the dotted import name of ``path`` under the first matching import root.

    Args:
        path: Repository-relative path of a ``.py`` file.
        import_roots: Directories that are on ``sys.path`` (``src``, or ``.`` for flat layouts).

    Returns:
        The import name, or None when the file is under no import root.
    """
    for root in import_roots:
        if not is_within(path, root):
            continue
        relative = path if root in {"", "."} else path[len(root.rstrip("/")) + 1 :]
        parts = relative.removesuffix(".py").split("/")
        is_package = parts[-1] == "__init__"
        if is_package:
            parts = parts[:-1]
        if parts and all(part.isidentifier() for part in parts):
            return ModuleName(".".join(parts), is_package)
    return None


def imported_names(source: str, name: ModuleName) -> frozenset[str]:
    """Return every dotted name a module imports, relative imports resolved.

    ``from a import b`` yields both ``a`` and ``a.b``: the caller keeps the ones that are
    real modules. Unparseable source imports nothing.
    """
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return frozenset()
    package = name.dotted if name.is_package else name.dotted.rpartition(".")[0]
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = _resolve_from(node, package)
            if base is None:
                continue
            found.add(base)
            found.update(f"{base}.{alias.name}" for alias in node.names if alias.name != "*")
    return frozenset(found)


def _resolve_from(node: ast.ImportFrom, package: str) -> str | None:
    if node.level == 0:
        return node.module
    parts = package.split(".") if package else []
    if node.level - 1 > len(parts):
        return None
    base_parts = parts[: len(parts) - (node.level - 1)]
    if node.module:
        base_parts.append(node.module)
    return ".".join(base_parts) or None


def import_edges(imports: Mapping[str, frozenset[str]]) -> dict[str, frozenset[str]]:
    """Resolve imported names to the known modules each module depends on.

    Args:
        imports: Dotted module name to the dotted names it imports.

    Returns:
        Dotted module name to the known modules it imports, itself excluded.
    """
    known = frozenset(imports)
    edges: dict[str, frozenset[str]] = {}
    for importer, names in imports.items():
        targets = {_longest_known(name, known) for name in names}
        edges[importer] = frozenset(t for t in targets if t and t != importer)
    return edges


def fan_in(imports: Mapping[str, frozenset[str]]) -> dict[str, int]:
    """Count, for each known module, how many other known modules import it.

    Args:
        imports: Dotted module name to the dotted names it imports.

    Returns:
        Dotted module name to fan-in. A module importing itself does not count.
    """
    counts: Counter[str] = Counter()
    for targets in import_edges(imports).values():
        counts.update(targets)
    return {name: counts.get(name, 0) for name in imports}


def _longest_known(name: str, known: frozenset[str]) -> str | None:
    parts = name.split(".")
    for end in range(len(parts), 0, -1):
        candidate = ".".join(parts[:end])
        if candidate in known:
            return candidate
    return None


def is_agent_commit(co_authors: tuple[str, ...], known_agents: tuple[str, ...]) -> bool:
    """Tell whether a commit carries a ``Co-authored-by`` trailer naming a known agent.

    Matching is a case-insensitive search of each agent name in each trailer value, so
    ``Claude <noreply@anthropic.com>`` matches ``Claude``.
    """
    lowered = [value.lower() for value in co_authors]
    return any(agent.lower() in value for agent in known_agents for value in lowered)


def churn(history: Iterable[CommitRecord], paths: Iterable[str], now: datetime) -> dict[str, int]:
    """Count commits touching each path in the 90 days before ``now``."""
    wanted = frozenset(paths)
    since = now - CHURN_WINDOW
    counts: Counter[str] = Counter()
    for commit in history:
        if since <= commit.committed_at <= now:
            counts.update(wanted.intersection(commit.paths))
    return {path: counts.get(path, 0) for path in wanted}


def human_touched(
    history: Iterable[CommitRecord],
    paths: Iterable[str],
    now: datetime,
    known_agents: tuple[str, ...],
) -> dict[str, bool]:
    """Tell, for each path, whether a commit without agent trailer touched it in 30 days."""
    wanted = frozenset(paths)
    since = now - HUMAN_TOUCH_WINDOW
    touched: set[str] = set()
    for commit in history:
        if since <= commit.committed_at <= now and not is_agent_commit(
            commit.co_authors, known_agents
        ):
            touched.update(wanted.intersection(commit.paths))
    return {path: path in touched for path in wanted}


def agent_share(line_commits: tuple[str, ...], agent_commits: frozenset[str]) -> float:
    """Share of a module's lines whose last change came from an agent-attributed commit.

    Args:
        line_commits: For each current line of the module, the sha that last changed it.
        agent_commits: Shas whose trailers name a known agent.

    Returns:
        A share between 0 and 1; 0 for an empty module.
    """
    if not line_commits:
        return 0.0
    agent_lines = sum(1 for sha in line_commits if sha in agent_commits)
    return agent_lines / len(line_commits)


def covering_tests(
    line_contexts: Mapping[int, frozenset[str]], usable_tests: frozenset[str]
) -> frozenset[str]:
    """Tests that execute at least one line of a module, restricted to usable tests."""
    found: set[str] = set()
    for tests in line_contexts.values():
        found.update(tests)
    return frozenset(found) & usable_tests


def covered_lines(
    line_contexts: Mapping[int, frozenset[str]], usable_tests: frozenset[str]
) -> frozenset[int]:
    """Lines executed by at least one usable test."""
    return frozenset(line for line, tests in line_contexts.items() if tests & usable_tests)
