"""What the overview says (report-design.md, section 4): title, subtitle and dashboard texts.

Pure functions from the area layer to the exact texts of the design, tested without HTML.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from ukemi.application.report_text import count, either
from ukemi.domain.continuity import Verdict
from ukemi.domain.suggestion import Status

if TYPE_CHECKING:
    from ukemi.application.report_areas import AreaLayer, AreaReport

ALL_MEASURED: Final = (
    "Each figure is a person who passed a drill on that area in the last 90 days, "
    "without an AI assistant."
)
GREY: Final = "Grey figures are key authors still on the team, read from git."
NONE_MEASURED: Final = (
    f"{GREY} Git shows who wrote the code, not who still understands it: "
    "the first drills will tell you."
)
NO_AREA: Final = (
    "Mark one in critical_paths in .ukemi.yml, or open the architecture map to see how your areas "
    "depend on each other."
)


def noun(layer: AreaLayer, *, plural: bool = True) -> str:
    """``critical areas``, or ``suggested areas`` when no area is confirmed."""
    confirmed = any(r.status is Status.CONFIRMED for r in layer.areas)
    word = "critical area" if confirmed else "suggested area"
    return word + "s" if plural else word


def title(layer: AreaLayer, repo: str) -> str:
    """The overview's `<h1>`, the first rule that applies (4.1)."""
    board = layer.dashboard
    if not board:
        return f"Ukemi found no area that must not fail in {repo}."
    nobody = _measured(board, Verdict.NOBODY)
    one = _measured(board, Verdict.ONE)
    if nobody:
        return _nobody(layer, nobody, one)
    if one:
        if len(one) == 1:
            return f"{one[0].area.name} rests on one proven person."
        return f"{len(one)} {noun(layer)} rest on one proven person each."
    return _holding(layer, board)


def _nobody(layer: AreaLayer, nobody: list[AreaReport], one: list[AreaReport]) -> str:
    names = either([r.area.in_sentence for r in nobody], noun(layer))
    if len(one) == 1:
        tail = f", and {one[0].area.in_sentence} rests on one person."
    elif one:
        tail = f", and {len(one)} more rest on one person."
    else:
        tail = "."
    return f"Nobody has proven they can work on {names}{tail}"


def _holding(layer: AreaLayer, board: tuple[AreaReport, ...]) -> str:
    """No measured area is short of people: say so, or what git suggests."""
    measured = [r for r in board if r.continuity.measured]
    every = f"Every {noun(layer, plural=False)}"
    if measured and len(measured) == len(board):
        return f"{every} has 2 or more proven people."
    if measured:
        return f"{every} measured so far has 2 or more proven people."
    return _git_suggests(layer, board)


def _git_suggests(layer: AreaLayer, board: tuple[AreaReport, ...]) -> str:
    """Nothing is measured: what git says of the areas on the board, none of them called yours."""
    weak = sum(1 for r in board if r.continuity.verdict is not Verdict.HOLDS)
    n, areas = len(board), noun(layer)
    rest = "rest on one person or on no one."
    if n == 1:
        verb = (
            "rests on one person or on no one."
            if weak
            else "has 2 or more key authors on the team."
        )
        return f"Git suggests that the {noun(layer, plural=False)} {verb}"
    if weak == n:
        return f"Git suggests that all {n} {areas} {rest}"
    if weak:
        return f"Git suggests that {weak} of the {n} {areas} {rest}"
    return f"Git suggests that each of the {n} {areas} has 2 or more key authors on the team."


def subtitle(layer: AreaLayer) -> str:
    """The sentence under the title (4.1)."""
    board = layer.dashboard
    if not board:
        return NO_AREA
    if any(r.continuity.measured for r in board):
        estimated = any(not r.continuity.measured for r in board)
        return f"{ALL_MEASURED} {GREY}" if estimated else ALL_MEASURED
    return NONE_MEASURED


def _measured(board: tuple[AreaReport, ...], verdict: Verdict) -> list[AreaReport]:
    """The areas measured with that verdict, the largest first."""
    found = [r for r in board if r.continuity.measured and r.continuity.verdict is verdict]
    return sorted(found, key=lambda r: (-r.figures.lines, r.area.key))


def summary(layer: AreaLayer) -> str:
    """What the command prints after the file's path (report-design.md, 2)."""
    areas = count(len(layer.areas), "area")
    if not any(r.status is Status.CONFIRMED for r in layer.areas):
        suggested = sum(1 for r in layer.areas if r.status is Status.SUGGESTED)
        return f"{areas}, {suggested} suggested as must not fail"
    board = layer.dashboard
    holding = sum(
        1 for r in board if r.continuity.measured and r.continuity.verdict is Verdict.HOLDS
    )
    return f"{areas}, {len(board)} must not fail, {holding} of them hold"


def declaration_warnings(layer: AreaLayer) -> tuple[str, ...]:
    """The declared areas that match no module, and the globs an earlier area shadows (Q-36)."""
    unmatched = tuple(
        f'area "{name}" in .ukemi.yml matches no module: it is left off the page'
        for name in layer.unmatched
    )
    shadowed = tuple(
        f'area "{s.area}": "{s.glob}" also covers modules of "{s.kept_by}", declared before it, '
        "which keeps them"
        for s in layer.shadowed
    )
    return unmatched + shadowed
