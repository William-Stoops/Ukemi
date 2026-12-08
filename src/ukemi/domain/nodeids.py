"""Pytest test ids, and removal of test functions from a participant's copy (spec 7.3, step 3).

A test id is a pytest node id relative to the repository root:
``tests/test_cart.py::TestTotals::test_empty_cart[eur]``.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

import libcst as cst

if TYPE_CHECKING:
    from collections.abc import Iterable


@dataclass(frozen=True, slots=True, order=True)
class TestLocation:
    """Where a test function lives: its file, enclosing classes and function name."""

    __test__ = False  # not a pytest test class, despite the name

    file: str
    classes: tuple[str, ...]
    function: str


class TestIdError(ValueError):
    """A test id cannot be parsed."""

    __test__ = False  # not a pytest test class, despite the name


def parse_test_id(test_id: str) -> TestLocation:
    """Split a node id into file, classes and function (parameters dropped).

    Raises:
        TestIdError: The id has no ``::`` separator or an empty part.
    """
    file, sep, rest = test_id.partition("::")
    if not sep or not file or not rest:
        raise TestIdError(f"not a pytest node id: {test_id!r}")
    parts = rest.split("::")
    function = parts[-1].split("[", 1)[0]
    if not function or not all(parts[:-1]):
        raise TestIdError(f"not a pytest node id: {test_id!r}")
    return TestLocation(file, tuple(parts[:-1]), function)


def ids_of_functions(
    test_ids: Iterable[str], functions: frozenset[TestLocation]
) -> tuple[str, ...]:
    """Every test id (all parameter sets included) that belongs to one of ``functions``."""
    found = []
    for test_id in test_ids:
        try:
            if parse_test_id(test_id) in functions:
                found.append(test_id)
        except TestIdError:
            continue
    return tuple(sorted(found))


def humanize(test_id: str) -> str:
    """Turn ``tests/test_x.py::test_refund_is_capped[a]`` into ``refund is capped``."""
    try:
        name = parse_test_id(test_id).function
    except TestIdError:
        name = test_id
    name = re.sub(r"^test_?", "", name)
    words = [word for word in re.split(r"[_\W]+", name) if word]
    return " ".join(words) or "behaviour"


def remove_test_functions(source: str, targets: Iterable[TestLocation]) -> str:
    """Return the source of a test file without the given test functions.

    Classes left without any statement receive a ``pass`` so the file still parses. Decorators
    (``pytest.mark.parametrize`` for example) go with their function.

    Raises:
        TestIdError: The source does not parse.
    """
    wanted = frozenset((target.classes, target.function) for target in targets)
    try:
        module = cst.parse_module(source)
    except cst.ParserSyntaxError as err:
        raise TestIdError(f"test file does not parse: {err.message}") from err
    return module.visit(_TestRemover(wanted)).code


class _TestRemover(cst.CSTTransformer):
    def __init__(self, wanted: frozenset[tuple[tuple[str, ...], str]]) -> None:
        super().__init__()
        self.wanted = wanted
        self.classes: list[str] = []

    def visit_ClassDef(self, node: cst.ClassDef) -> bool:
        self.classes.append(node.name.value)
        return True

    def leave_ClassDef(
        self,
        original_node: cst.ClassDef,  # noqa: ARG002 (LibCST signature)
        updated_node: cst.ClassDef,
    ) -> cst.ClassDef:
        self.classes.pop()
        body = updated_node.body
        if isinstance(body, cst.IndentedBlock) and not body.body:
            pass_line = cst.SimpleStatementLine(body=[cst.Pass()])
            return updated_node.with_changes(body=body.with_changes(body=[pass_line]))
        return updated_node

    def visit_FunctionDef(self, node: cst.FunctionDef) -> bool:  # noqa: ARG002 (LibCST signature)
        return False  # nested functions are never tests

    def leave_FunctionDef(
        self, original_node: cst.FunctionDef, updated_node: cst.FunctionDef
    ) -> cst.FunctionDef | cst.RemovalSentinel:
        if (tuple(self.classes), original_node.name.value) in self.wanted:
            return cst.RemovalSentinel.REMOVE
        return updated_node


def group_by_file(locations: Iterable[TestLocation]) -> dict[str, tuple[TestLocation, ...]]:
    """Group test locations by file, each group sorted."""
    groups: dict[str, list[TestLocation]] = {}
    for location in sorted(set(locations)):
        groups.setdefault(location.file, []).append(location)
    return {file: tuple(items) for file, items in groups.items()}


def junit_to_test_id(file: str, classname: str, name: str) -> str:
    """Rebuild a pytest node id from a JUnit test case written with ``junit_family=xunit1``.

    pytest writes ``classname`` as the dotted module path followed by the enclosing classes,
    and ``file`` as the path of the test file relative to the root directory.

    Args:
        file: The ``file`` attribute (POSIX path relative to the root directory).
        classname: The ``classname`` attribute.
        name: The ``name`` attribute (function name with parameters).
    """
    module = file.removesuffix(".py").replace("/", ".")
    suffix = classname[len(module) + 1 :] if classname.startswith(module + ".") else ""
    parts: Sequence[str] = [file, *(p for p in suffix.split(".") if p), name]
    return "::".join(parts)


def docstrings_of_tests(source: str) -> dict[tuple[tuple[str, ...], str], str]:
    """First docstring line of each test function, keyed by (classes, function name)."""
    try:
        module = cst.parse_module(source)
    except cst.ParserSyntaxError:
        return {}
    collector = _DocstringCollector()
    module.visit(collector)
    return collector.found


class _DocstringCollector(cst.CSTVisitor):
    def __init__(self) -> None:
        super().__init__()
        self.classes: list[str] = []
        self.found: dict[tuple[tuple[str, ...], str], str] = {}

    def visit_ClassDef(self, node: cst.ClassDef) -> bool:
        self.classes.append(node.name.value)
        return True

    def leave_ClassDef(self, original_node: cst.ClassDef) -> None:  # noqa: ARG002 (LibCST)
        self.classes.pop()

    def visit_FunctionDef(self, node: cst.FunctionDef) -> bool:
        docstring = node.get_docstring()
        if docstring:
            first = docstring.strip().splitlines()[0].strip()
            if first:
                self.found[(tuple(self.classes), node.name.value)] = first
        return False
