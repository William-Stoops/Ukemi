"""Procedural code mutations with LibCST, for injected-bug exercises (spec 7.3).

Operators: comparison swap, boolean swap, off-by-one on ``range`` and slice bounds, negated
condition, removed early-return guard, constant flip. A site is identified by its operator,
the exact source range of the mutated node and a variant, so applying it is unambiguous.
LibCST keeps every byte it does not touch, so the diff of a mutant is one small hunk.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any, ClassVar, Final

import libcst as cst
from libcst.metadata import CodeRange, MetadataWrapper, PositionProvider

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence


class MutationOperator(StrEnum):
    """The mutation operators of spec 7.3."""

    COMPARISON_SWAP = "comparison_swap"
    BOOLEAN_SWAP = "boolean_swap"
    OFF_BY_ONE = "off_by_one"
    NEGATED_CONDITION = "negated_condition"
    REMOVED_GUARD = "removed_guard"
    CONSTANT_FLIP = "constant_flip"


@dataclass(frozen=True, slots=True, order=True)
class MutationSite:
    """One place where one operator can change the code.

    Attributes:
        line: First line of the mutated node (1-based); used for the coverage filter.
        column: First column of the mutated node (0-based).
        end_line: Last line of the mutated node.
        end_column: Column after the mutated node.
        operator: The operator to apply.
        variant: Which part of the node changes (``0`` for the first comparison, ``stop``...).
        description: Human-readable summary of the change, used by the debrief.
    """

    line: int
    column: int
    end_line: int
    end_column: int
    operator: MutationOperator
    variant: str
    description: str


class MutationError(ValueError):
    """The source cannot be parsed, or the site does not exist in it."""


_COMPARISON_SWAPS: dict[type[cst.BaseCompOp], tuple[type[cst.BaseCompOp], str, str]] = {
    cst.LessThan: (cst.LessThanEqual, "<", "<="),
    cst.LessThanEqual: (cst.LessThan, "<=", "<"),
    cst.GreaterThan: (cst.GreaterThanEqual, ">", ">="),
    cst.GreaterThanEqual: (cst.GreaterThan, ">=", ">"),
    cst.Equal: (cst.NotEqual, "==", "!="),
    cst.NotEqual: (cst.Equal, "!=", "=="),
}

_ATOMIC = (cst.Name, cst.Attribute, cst.Call, cst.Subscript, cst.Integer, cst.Float)


def _parse(source: str) -> cst.Module:
    try:
        return cst.parse_module(source)
    except cst.ParserSyntaxError as err:
        raise MutationError(f"source does not parse: {err.message}") from err


def find_sites(
    source: str, covered_lines: frozenset[int] | None = None
) -> tuple[MutationSite, ...]:
    """Enumerate mutation sites, optionally only on covered lines.

    Args:
        source: Python source of the module.
        covered_lines: Lines executed by at least one test; None keeps every site.

    Returns:
        Sites sorted by position, then operator and variant.

    Raises:
        MutationError: The source does not parse.
    """
    finder = _SiteFinder()
    MetadataWrapper(_parse(source)).visit(finder)
    sites = finder.sites
    if covered_lines is not None:
        sites = [site for site in sites if site.line in covered_lines]
    return tuple(sorted(sites))


def apply_mutation(source: str, site: MutationSite) -> str:
    """Return ``source`` with exactly one mutation applied.

    Raises:
        MutationError: The source does not parse or the site is not found in it.
    """
    mutator = _Mutator(site)
    mutated = MetadataWrapper(_parse(source)).visit(mutator)
    if not mutator.applied:
        raise MutationError(f"mutation site not found: {site.operator} at line {site.line}")
    return mutated.code


def _key(position: CodeRange) -> tuple[int, int, int, int]:
    return (position.start.line, position.start.column, position.end.line, position.end.column)


def _parenthesize(expression: cst.BaseExpression) -> cst.BaseExpression:
    if isinstance(expression, _ATOMIC) or expression.lpar:
        return expression
    return expression.with_changes(lpar=[cst.LeftParen()], rpar=[cst.RightParen()])


def _shift(expression: cst.BaseExpression, delta: int) -> cst.BaseExpression:
    """Return ``expression + delta`` as code, folding integer literals."""
    literal = _int_literal(expression)
    if literal is not None:
        value = literal + delta
        if value < 0:
            return cst.UnaryOperation(operator=cst.Minus(), expression=cst.Integer(str(-value)))
        return cst.Integer(str(value))
    operator: cst.BaseBinaryOp = cst.Add() if delta > 0 else cst.Subtract()
    return cst.BinaryOperation(
        left=_parenthesize(expression), operator=operator, right=cst.Integer(str(abs(delta)))
    )


def _int_literal(expression: cst.BaseExpression) -> int | None:
    if isinstance(expression, cst.Integer) and expression.value.isdigit():
        return int(expression.value)
    if (
        isinstance(expression, cst.UnaryOperation)
        and isinstance(expression.operator, cst.Minus)
        and isinstance(expression.expression, cst.Integer)
        and expression.expression.value.isdigit()
    ):
        return -int(expression.expression.value)
    return None


_RANGE_MAX_ARGS: Final = 3


def _range_stop_index(call: cst.Call) -> int | None:
    if not (isinstance(call.func, cst.Name) and call.func.value == "range"):
        return None
    if not 1 <= len(call.args) <= _RANGE_MAX_ARGS or any(
        arg.keyword or arg.star for arg in call.args
    ):
        return None
    return 0 if len(call.args) == 1 else 1


def _is_early_return_guard(statement: cst.BaseStatement) -> bool:
    if not isinstance(statement, cst.If) or statement.orelse is not None:
        return False
    body = statement.body
    if not isinstance(body, cst.IndentedBlock) or len(body.body) != 1:
        return False
    only = body.body[0]
    return (
        isinstance(only, cst.SimpleStatementLine)
        and len(only.body) == 1
        and isinstance(only.body[0], cst.Return)
    )


def _flipped_constant(node: cst.Integer | cst.Name) -> str | None:
    flips = (
        {"0": "1", "1": "0"}
        if isinstance(node, cst.Integer)
        else {"True": "False", "False": "True"}
    )
    return flips.get(node.value)


class _SiteFinder(cst.CSTVisitor):
    METADATA_DEPENDENCIES: ClassVar[Sequence[type]] = (PositionProvider,)

    def __init__(self) -> None:
        super().__init__()
        self.sites: list[MutationSite] = []

    def _add(self, node: cst.CSTNode, operator: MutationOperator, variant: str, text: str) -> None:
        position = self.get_metadata(PositionProvider, node)
        self.sites.append(MutationSite(*_key(position), operator, variant, text))

    def visit_Comparison(self, node: cst.Comparison) -> None:
        for index, target in enumerate(node.comparisons):
            swap = _COMPARISON_SWAPS.get(type(target.operator))
            if swap is not None:
                _, before, after = swap
                text = f"comparison '{before}' became '{after}'"
                self._add(node, MutationOperator.COMPARISON_SWAP, str(index), text)

    def visit_BooleanOperation(self, node: cst.BooleanOperation) -> None:
        before, after = ("and", "or") if isinstance(node.operator, cst.And) else ("or", "and")
        text = f"boolean '{before}' became '{after}'"
        self._add(node, MutationOperator.BOOLEAN_SWAP, "0", text)

    def visit_Call(self, node: cst.Call) -> None:
        if _range_stop_index(node) is not None:
            self._add(node, MutationOperator.OFF_BY_ONE, "stop", "range stops one step earlier")

    def visit_Slice(self, node: cst.Slice) -> None:
        if node.lower is not None:
            self._add(node, MutationOperator.OFF_BY_ONE, "lower", "slice starts one item later")
        if node.upper is not None:
            self._add(node, MutationOperator.OFF_BY_ONE, "upper", "slice ends one item earlier")

    def visit_If(self, node: cst.If) -> None:
        self._add(node, MutationOperator.NEGATED_CONDITION, "0", "if condition negated")

    def visit_IfExp(self, node: cst.IfExp) -> None:
        self._add(node, MutationOperator.NEGATED_CONDITION, "0", "conditional expression negated")

    def visit_IndentedBlock(self, node: cst.IndentedBlock) -> None:
        for statement in node.body[:-1]:
            if _is_early_return_guard(statement):
                self._add(
                    statement, MutationOperator.REMOVED_GUARD, "0", "early-return guard removed"
                )

    def visit_Integer(self, node: cst.Integer) -> None:
        flipped = _flipped_constant(node)
        if flipped is not None:
            text = f"constant {node.value} became {flipped}"
            self._add(node, MutationOperator.CONSTANT_FLIP, "0", text)

    def visit_Name(self, node: cst.Name) -> None:
        flipped = _flipped_constant(node)
        if flipped is not None:
            text = f"constant {node.value} became {flipped}"
            self._add(node, MutationOperator.CONSTANT_FLIP, "0", text)


class _Mutator(cst.CSTTransformer):
    METADATA_DEPENDENCIES: ClassVar[Sequence[type]] = (PositionProvider,)

    def __init__(self, site: MutationSite) -> None:
        super().__init__()
        self.site = site
        self.applied = False
        self._handlers: Mapping[MutationOperator, Callable[[cst.CSTNode], cst.CSTNode | None]] = {
            MutationOperator.COMPARISON_SWAP: self._swap_comparison,
            MutationOperator.BOOLEAN_SWAP: self._swap_boolean,
            MutationOperator.OFF_BY_ONE: self._off_by_one,
            MutationOperator.NEGATED_CONDITION: self._negate,
            MutationOperator.CONSTANT_FLIP: self._flip,
        }

    def _targets(self, original: cst.CSTNode) -> bool:
        if self.applied:
            return False
        position = self.get_metadata(PositionProvider, original)
        target = (self.site.line, self.site.column, self.site.end_line, self.site.end_column)
        return _key(position) == target

    def on_leave(  # type: ignore[override]
        self, original_node: cst.CSTNode, updated_node: cst.CSTNode
    ) -> cst.CSTNode | cst.RemovalSentinel | cst.FlattenSentinel[cst.CSTNode]:
        result = super().on_leave(original_node, updated_node)
        if result is not updated_node or not self._targets(original_node):
            return result
        if self.site.operator is MutationOperator.REMOVED_GUARD:
            if isinstance(updated_node, cst.If) and _is_early_return_guard(updated_node):
                self.applied = True
                return cst.RemovalSentinel.REMOVE
            return updated_node
        mutated = self._handlers[self.site.operator](updated_node)
        if mutated is None:
            return updated_node
        self.applied = True
        return mutated

    def _swap_comparison(self, node: cst.CSTNode) -> cst.CSTNode | None:
        if not isinstance(node, cst.Comparison):
            return None
        index = int(self.site.variant)
        if index >= len(node.comparisons):
            return None
        target = node.comparisons[index]
        swap = _COMPARISON_SWAPS.get(type(target.operator))
        if swap is None:
            return None
        old = target.operator
        operator_class: Any = swap[0]
        new_operator = operator_class(
            whitespace_before=old.whitespace_before,  # type: ignore[attr-defined]
            whitespace_after=old.whitespace_after,  # type: ignore[attr-defined]
        )
        comparisons = list(node.comparisons)
        comparisons[index] = target.with_changes(operator=new_operator)
        return node.with_changes(comparisons=comparisons)

    def _swap_boolean(self, node: cst.CSTNode) -> cst.CSTNode | None:
        if not isinstance(node, cst.BooleanOperation):
            return None
        old = node.operator
        new_class = cst.Or if isinstance(old, cst.And) else cst.And
        new_operator = new_class(
            whitespace_before=old.whitespace_before, whitespace_after=old.whitespace_after
        )
        return node.with_changes(operator=new_operator)

    def _off_by_one(self, node: cst.CSTNode) -> cst.CSTNode | None:
        if isinstance(node, cst.Call) and self.site.variant == "stop":
            index = _range_stop_index(node)
            if index is None:
                return None
            args = list(node.args)
            args[index] = args[index].with_changes(value=_shift(args[index].value, -1))
            return node.with_changes(args=args)
        if isinstance(node, cst.Slice) and self.site.variant == "lower" and node.lower is not None:
            return node.with_changes(lower=_shift(node.lower, +1))
        if isinstance(node, cst.Slice) and self.site.variant == "upper" and node.upper is not None:
            return node.with_changes(upper=_shift(node.upper, -1))
        return None

    def _negate(self, node: cst.CSTNode) -> cst.CSTNode | None:
        if not isinstance(node, cst.If | cst.IfExp):
            return None
        test = node.test
        if isinstance(test, cst.UnaryOperation) and isinstance(test.operator, cst.Not):
            negated = test.expression
        else:
            negated = cst.UnaryOperation(operator=cst.Not(), expression=_parenthesize(test))
        # ``if(x):`` has no space before its test; ``ifnot (x):`` would not parse.
        if isinstance(node, cst.If):
            space = node.whitespace_before_test
            if not space.value:
                space = cst.SimpleWhitespace(" ")
            return node.with_changes(test=negated, whitespace_before_test=space)
        after_if = node.whitespace_after_if
        if isinstance(after_if, cst.SimpleWhitespace) and not after_if.value:
            after_if = cst.SimpleWhitespace(" ")
        return node.with_changes(test=negated, whitespace_after_if=after_if)

    def _flip(self, node: cst.CSTNode) -> cst.CSTNode | None:
        if not isinstance(node, cst.Integer | cst.Name):
            return None
        flipped = _flipped_constant(node)
        if flipped is None:
            return None
        return node.with_changes(value=flipped)
