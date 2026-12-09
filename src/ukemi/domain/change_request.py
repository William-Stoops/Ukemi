"""Deterministic rules for change-request exercises (spec 7.2).

The idea filter, and the checks that need no test run: C1 scope, C2 parse, C6 size, C7 public
interface only, C9 no leak; and the removal of a Markdown fence wrapped around a hidden test file
(Q-27).

Everything here reads AI output, which is untrusted: values are parsed, never executed.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from ukemi.domain.checks import diff_stats
from ukemi.domain.diffs import unified_diff
from ukemi.domain.errors import CheckFailedError
from ukemi.domain.paths import UnsafePathError, is_within, normalize_relative
from ukemi.domain.profiling import is_test_file

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

HIDDEN_DIR: Final = "tests/_ukemi"
MIN_REFERENCE_LINES: Final = 5
MAX_REFERENCE_LINES: Final = 80
MAX_REFERENCE_FILES: Final = 3
MIN_FAIL_TO_PASS: Final = 3
MAX_TITLE_OVERLAP: Final = 0.6
MIN_LEAK_CHARS: Final = 20
_WORD: Final = re.compile(r"[a-z0-9]+")
_FENCE_OPEN: Final = re.compile(r"```[A-Za-z0-9_+-]*")
_FENCE_CLOSE: Final = "```"
_FENCED_MIN_LINES: Final = 2  # the opening and closing fences
_PATCHERS: Final = frozenset({"patch", "setattr", "object", "delattr", "setitem"})
_SOURCE_READERS: Final = frozenset({"getsource", "getsourcelines", "getfile", "read_text"})


@dataclass(frozen=True, slots=True)
class IdeaFacts:
    """What the deterministic filter needs to know about a proposed change."""

    title: str
    entry_points: tuple[str, ...]
    estimated_lines: int
    needs_new_dependency: bool
    needs_network: bool
    needs_file_io: bool


def title_tokens(title: str) -> frozenset[str]:
    """Lower-cased word tokens of a title."""
    return frozenset(_WORD.findall(title.lower()))


def title_overlap(a: str, b: str) -> float:
    """Jaccard overlap of two normalized titles, between 0 and 1."""
    ta, tb = title_tokens(a), title_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def idea_rejection(idea: IdeaFacts, past_titles: Iterable[str]) -> str | None:  # noqa: PLR0911
    """Why the filter rejects an idea (spec 7.2 step 2), or None to keep it."""
    public = [e for e in idea.entry_points if not any(p.startswith("_") for p in e.split("."))]
    if not public:
        return "private_names_only"
    if not MIN_REFERENCE_LINES <= idea.estimated_lines <= MAX_REFERENCE_LINES:
        return "outside_size_window"
    if idea.needs_new_dependency:
        return "new_dependency"
    if idea.needs_network:
        return "network"
    if idea.needs_file_io:
        return "file_io"
    if any(title_overlap(idea.title, past) > MAX_TITLE_OVERLAP for past in past_titles):
        return "resembles_past_exercise"
    return None


def first_acceptable(ideas: Sequence[IdeaFacts], past_titles: Iterable[str]) -> int | None:
    """Index of the first idea the filter keeps, or None."""
    past = tuple(past_titles)
    for index, idea in enumerate(ideas):
        if idea_rejection(idea, past) is None:
            return index
    return None


# --------------------------------------------------------------------------- C1, C6


def check_reference_scope(diff: str, sources: tuple[str, ...], test_paths: tuple[str, ...]) -> None:
    """C1 (static part): the reference diff touches only files under sources, never tests."""
    files, _ = diff_stats(diff)
    if not files:
        raise CheckFailedError("C1", "the reference change touches no file")
    for file in files:
        try:
            clean = normalize_relative(file)
        except UnsafePathError as err:
            raise CheckFailedError("C1", "the reference change has an unsafe path") from err
        if is_test_file(clean, test_paths) or not any(is_within(clean, s) for s in sources):
            raise CheckFailedError("C1", "the reference change touches a file outside sources")


def check_reference_size(diff: str) -> None:
    """C6: between 5 and 80 changed lines, in 1 to 3 files."""
    files, lines = diff_stats(diff)
    if not 1 <= len(files) <= MAX_REFERENCE_FILES:
        raise CheckFailedError("C6", f"the reference change touches {len(files)} files")
    if not MIN_REFERENCE_LINES <= lines <= MAX_REFERENCE_LINES:
        raise CheckFailedError("C6", f"the reference change has {lines} changed lines")


# --------------------------------------------------------------------------- C2, C7


def strip_code_fence(content: str) -> str:
    """Remove a Markdown code fence wrapped around a whole file, if there is one (Q-27).

    Small models often answer a file as a fenced block inside the JSON string. A Python file
    cannot start with a backtick, so removing such a wrapper never changes a file that parses.
    Anything else, such as prose around the fence or a fence that is never closed, is returned
    unchanged and fails C2.

    Args:
        content: A file as the AI returned it.

    Returns:
        The lines between the fences, or ``content`` itself when it is not wrapped in one.
    """
    lines = content.strip().splitlines()
    if (
        len(lines) < _FENCED_MIN_LINES
        or _FENCE_OPEN.fullmatch(lines[0].strip()) is None
        or lines[-1].strip() != _FENCE_CLOSE
    ):
        return content
    return "\n".join(lines[1:-1]) + "\n"


def parse_problem(content: str) -> str | None:
    """Why a Python file does not parse, without quoting any of it; ``None`` when it parses.

    The text reaches the repair call, logs and the run report, which never carry test content
    (Q-27, Q-29): it names the error class, the line and the parser's message, never the
    offending line itself (``SyntaxError.text``). It also says when line breaks look escaped
    (a single line holding backslash-n sequences), the usual sign of a file encoded twice in
    JSON.

    Args:
        content: The file, once any Markdown fence around it is removed.

    Returns:
        For example ``"SyntaxError at line 9 of 27: invalid syntax"``, or ``None``.
    """
    try:
        ast.parse(content)
    except SyntaxError as err:
        total = max(1, len(content.splitlines()))
        line = "an unknown line" if err.lineno is None else f"line {err.lineno}"
        escaped = ", line breaks look escaped" if total == 1 and "\\n" in content else ""
        return f"{type(err).__name__} at {line} of {total}{escaped}: {err.msg}"
    except ValueError as err:
        return type(err).__name__
    return None


def check_hidden_layout(files: Sequence[tuple[str, str]], fail_to_pass: Sequence[str]) -> None:
    """C2 (static part): hidden test files are well placed, parse, and are named by F2P ids.

    Files live in tests/_ukemi/, parse, and at least three FAIL_TO_PASS ids point at test
    functions they define.
    """
    defined: set[str] = set()
    for path, content in files:
        try:
            clean = normalize_relative(path)
        except UnsafePathError as err:
            raise CheckFailedError("C2", "a hidden test file has an unsafe path") from err
        if clean != path:
            raise CheckFailedError("C2", "a hidden test file has an unsafe path")
        name = clean.rsplit("/", 1)[-1]
        if not is_within(clean, HIDDEN_DIR) or not (
            name.startswith("test_") and name.endswith(".py")
        ):
            raise CheckFailedError("C2", "hidden test files must be tests/_ukemi/test_*.py")
        problem = parse_problem(content)
        if problem is not None:
            raise CheckFailedError("C2", f"a hidden test file does not parse ({problem})")
        defined.update(f"{clean}::{test}" for test in _test_names(ast.parse(content)))
    if len(set(fail_to_pass)) < MIN_FAIL_TO_PASS:
        raise CheckFailedError("C2", "fewer than three FAIL_TO_PASS tests")
    unknown = [t for t in fail_to_pass if t.split("[", 1)[0] not in defined]
    if unknown:
        raise CheckFailedError("C2", f"{len(unknown)} FAIL_TO_PASS ids name no hidden test")


def _test_names(tree: ast.Module) -> list[str]:
    names: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name.startswith(
            "test"
        ):
            names.append(node.name)
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            names.extend(
                f"{node.name}::{item.name}"
                for item in node.body
                if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef)
                and item.name.startswith("test")
            )
    return names


def _private(name: str) -> bool:
    return name.startswith("_") and not (name.startswith("__") and name.endswith("__"))


class _InternalsFinder(ast.NodeVisitor):
    def __init__(self) -> None:
        self.found: set[str] = set()

    def visit_Attribute(self, node: ast.Attribute) -> None:
        if _private(node.attr):
            self.found.add("private_attribute")
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if any(_private(alias.name) for alias in node.names) or any(
            _private(part) for part in (node.module or "").split(".")
        ):
            self.found.add("private_import")
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        if name in _PATCHERS and any(
            isinstance(arg, ast.Constant) and isinstance(arg.value, str) and "." in arg.value
            for arg in node.args
        ):
            self.found.add("patches_internals")
        if name in _SOURCE_READERS:
            self.found.add("reads_source")
        if name == "open" and any(
            isinstance(arg, ast.Constant)
            and isinstance(arg.value, str)
            and arg.value.endswith(".py")
            for arg in node.args
        ):
            self.found.add("reads_source")
        self.generic_visit(node)


def check_public_interface(files: Sequence[tuple[str, str]]) -> None:
    """C7: hidden tests use no private name, patch no internals and read no source file."""
    found: set[str] = set()
    for _, content in files:
        finder = _InternalsFinder()
        finder.visit(ast.parse(content))
        found |= finder.found
    if found:
        raise CheckFailedError("C7", f"hidden tests reach internals: {', '.join(sorted(found))}")


# --------------------------------------------------------------------------- C10

MIN_REVIEW_SCORE: Final = 2


def check_review(scores: Mapping[str, int], verdict: str) -> None:
    """C10: the reviewer accepts and every rubric criterion scores at least 2 (spec 9.4)."""
    low = sorted(criterion for criterion, score in scores.items() if score < MIN_REVIEW_SCORE)
    if verdict != "accept" or low:
        detail = f"low scores: {', '.join(low)}" if low else "the reviewer rejected it"
        raise CheckFailedError("C10", detail)


# --------------------------------------------------------------------------- C9


def check_ticket_leak(ticket: str, files: Sequence[tuple[str, str]], reference_diff: str) -> None:
    """C9: the ticket names no hidden test and quotes no line the reference change adds.

    Added lines shorter than 20 characters are too common to count as a leak.
    """
    for _, content in files:
        for test in _test_names(ast.parse(content)):
            if test.rsplit("::", 1)[-1] in ticket:
                raise CheckFailedError("C9", "the ticket names a hidden test")
    for line in reference_diff.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            added = line[1:].strip()
            if len(added) >= MIN_LEAK_CHARS and added in ticket:
                raise CheckFailedError("C9", "the ticket quotes the reference change")


# --------------------------------------------------------------------------- edits to diff


@dataclass(frozen=True, slots=True)
class Edit:
    """Replace ``old`` by ``new`` in ``path``; an empty ``old`` creates the file."""

    path: str
    old: str
    new: str


def apply_edits(originals: Mapping[str, str | None], edits: Sequence[Edit]) -> str:
    """Apply exact edits to source files and return the unified diff of the result (C1).

    Args:
        originals: Current content of every path the edits name; None for a missing file.
        edits: The edits, applied in order.

    Raises:
        CheckFailedError: A path is unsafe, a snippet is missing or ambiguous, a file to create
            exists already, or the edits change nothing.
    """
    current: dict[str, str | None] = dict(originals)
    for edit in edits:
        try:
            path = normalize_relative(edit.path)
        except UnsafePathError as err:
            raise CheckFailedError("C1", "an edit has an unsafe path") from err
        text = current.get(path)
        if not edit.old:
            if text is not None:
                raise CheckFailedError("C1", "an edit creates a file that exists")
            current[path] = edit.new
            continue
        if text is None:
            raise CheckFailedError("C1", "an edit changes a file that does not exist")
        occurrences = text.count(edit.old)
        if occurrences != 1:
            raise CheckFailedError("C1", f"an edit snippet occurs {occurrences} times")
        current[path] = text.replace(edit.old, edit.new, 1)
    diff = "".join(
        unified_diff(path, originals.get(path), after)
        for path, after in sorted(current.items())
        if after is not None and after != originals.get(path)
    )
    if not diff:
        raise CheckFailedError("C1", "the edits change nothing")
    return diff
