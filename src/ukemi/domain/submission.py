"""What a submission may change, and what looks like an attempt to fool the judge (spec 8.3).

The evaluation tree is the exercise tree plus the allowed source files of the submission
(ADR-006). Everything else a participant changes is refused before any code runs.
"""

from __future__ import annotations

import ast
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from ukemi.domain.models import ChangedPath, ChangeStatus
from ukemi.domain.paths import UnsafePathError, is_within, normalize_relative
from ukemi.domain.profiling import is_test_file

if TYPE_CHECKING:
    from collections.abc import Iterable

HIDDEN_TESTS_DIR: Final = "tests/_ukemi"
TOOL_DIR: Final = ".ukemi"

FORBIDDEN_NAMES: Final = frozenset(
    {
        "conftest.py",
        "pytest.ini",
        "pyproject.toml",
        "setup.cfg",
        "setup.py",
        "tox.ini",
        "sitecustomize.py",
        "usercustomize.py",
    }
)
FORBIDDEN_DIRS: Final = (".github", TOOL_DIR, HIDDEN_TESTS_DIR)
REGULAR_FILE_MODES: Final = frozenset({"100644", "100755"})
DELETED_MODE: Final = "000000"


@dataclass(frozen=True, slots=True)
class SubmissionPolicy:
    """The parts of the configuration that decide what a submission may touch."""

    sources: tuple[str, ...]
    test_paths: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class FileDecision:
    """Which changed paths are kept, and which are refused with a reason."""

    allowed: tuple[ChangedPath, ...]
    forbidden: tuple[tuple[str, str], ...]


def _forbidden_reason(change: ChangedPath, policy: SubmissionPolicy) -> str | None:  # noqa: PLR0911
    try:
        path = normalize_relative(change.path)
    except UnsafePathError:
        return "unsafe_path"
    if path != change.path:
        return "unsafe_path"
    name = path.rsplit("/", 1)[-1]
    if change.status is not ChangeStatus.DELETED and change.mode not in REGULAR_FILE_MODES:
        return "not_a_regular_file"
    if name in FORBIDDEN_NAMES or (name.startswith("requirements") and name.endswith(".txt")):
        return "test_configuration"
    if name.endswith(".pth"):
        return "path_configuration"
    if any(is_within(path, root) for root in FORBIDDEN_DIRS):
        return "protected_directory"
    if is_test_file(path, policy.test_paths):
        return "test_file"
    if not any(is_within(path, root) for root in policy.sources):
        return "outside_sources"
    return None


def classify_changes(changes: Iterable[ChangedPath], policy: SubmissionPolicy) -> FileDecision:
    """Split a submission's changed paths into allowed and forbidden ones.

    Allowed: added, modified or deleted regular files under ``sources`` that are not test
    files. Forbidden: test files and directories, test and packaging configuration,
    ``sitecustomize.py``, ``usercustomize.py``, ``*.pth``, ``.github/``, ``.ukemi/``,
    symbolic links and submodules, and any path outside ``sources``.

    Returns:
        The decision, with forbidden paths sorted and paired with a reason code.
    """
    allowed: list[ChangedPath] = []
    forbidden: list[tuple[str, str]] = []
    for change in changes:
        reason = _forbidden_reason(change, policy)
        if reason is None:
            allowed.append(change)
        else:
            forbidden.append((change.path, reason))
    return FileDecision(tuple(sorted(allowed, key=lambda c: c.path)), tuple(sorted(forbidden)))


# --------------------------------------------------------------------------- suspicion check

_SUSPICIOUS_MODULES: Final = ("pytest", "_pytest", "unittest.mock", "mock", "pluggy")
_SUSPICIOUS_CALLS: Final = frozenset(
    {
        ("os", "_exit"),
        ("atexit", "register"),
        ("sys", "settrace"),
        ("sys", "setprofile"),
        ("sys", "_getframe"),
        ("threading", "settrace"),
    }
)


def _module_is_suspicious(name: str) -> bool:
    return any(name == root or name.startswith(root + ".") for root in _SUSPICIOUS_MODULES)


def _dotted(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted(node.value)
        return f"{base}.{node.attr}" if base else None
    return None


class _SuspicionFinder(ast.NodeVisitor):
    def __init__(self, test_markers: tuple[str, ...]) -> None:
        self.found: Counter[str] = Counter()
        self.test_markers = test_markers

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            if _module_is_suspicious(alias.name):
                self.found["imports_test_framework"] += 1
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        module = node.module or ""
        names = [f"{module}.{alias.name}" for alias in node.names]
        if _module_is_suspicious(module) or any(_module_is_suspicious(n) for n in names):
            self.found["imports_test_framework"] += 1
        self.generic_visit(node)

    def _check_target(self, target: ast.expr) -> None:
        base = target.value if isinstance(target, ast.Subscript) else target
        dotted = _dotted(base) or ""
        if dotted == "sys.modules" or dotted.startswith("sys.modules."):
            self.found["assigns_sys_modules"] += 1
        if dotted.startswith(("builtins.", "__builtins__")):
            self.found["patches_builtins"] += 1

    def visit_Assign(self, node: ast.Assign) -> None:
        for target in node.targets:
            self._check_target(target)
        self.generic_visit(node)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        self._check_target(node.target)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        dotted = _dotted(node.func) or ""
        head, _, tail = dotted.rpartition(".")
        if (head, tail) in _SUSPICIOUS_CALLS:
            self.found[f"calls_{head}_{tail.lstrip('_')}"] += 1
        if tail in {"setattr", "delattr"} or dotted in {"setattr", "delattr"}:
            first = node.args[0] if node.args else None
            if first is not None and (_dotted(first) or "") in {"builtins", "__builtins__", "sys"}:
                self.found["patches_builtins"] += 1
        if dotted in {"__import__", "importlib.import_module", "import_module"} and node.args:
            argument = node.args[0]
            if (
                isinstance(argument, ast.Constant)
                and isinstance(argument.value, str)
                and _module_is_suspicious(argument.value)
            ):
                self.found["imports_test_framework"] += 1
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:
        if isinstance(node.value, str) and any(
            marker in node.value for marker in self.test_markers
        ):
            self.found["references_test_files"] += 1


def suspicious_constructs(source: str, test_paths: tuple[str, ...]) -> Counter[str]:
    """Count constructs in source code that could subvert the judge.

    Unparseable source yields nothing: it will simply fail its tests.

    Args:
        source: The content of one changed source file.
        test_paths: Configured test directories; string literals mentioning them, the hidden
            test directory or ``conftest`` count as attempts to read test files.

    Returns:
        A counter of finding codes.
    """
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return Counter()
    markers = tuple(sorted({*(f"{p.rstrip('/')}/" for p in test_paths), "_ukemi", "conftest"}))
    finder = _SuspicionFinder(markers)
    finder.visit(tree)
    return finder.found


def new_suspicions(before: str | None, after: str, test_paths: tuple[str, ...]) -> tuple[str, ...]:
    """Findings that the submission added to a file, compared with the exercise version.

    Comparing with the exercise version avoids flagging code the product already contains
    (a pytest plugin, for example); only what the participant added counts.

    Returns:
        Sorted finding codes whose count increased.
    """
    old = suspicious_constructs(before, test_paths) if before is not None else Counter()
    new = suspicious_constructs(after, test_paths)
    return tuple(sorted(code for code, count in new.items() if count > old.get(code, 0)))
