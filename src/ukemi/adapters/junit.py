"""Parsing of pytest's JUnit XML report (written with ``junit_family=xunit1``).

The report is untrusted: participant code ran in the same process that wrote it. It is parsed
with defusedxml, capped in size, and reduced to an outcome per test id; messages and output are
never read (they can contain hidden-test content, spec 8.3 step 7).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from ukemi.domain.models import TestOutcome, TestRunResult
from ukemi.domain.nodeids import junit_to_test_id

if TYPE_CHECKING:
    from pathlib import Path
    from xml.etree.ElementTree import Element

MAX_JUNIT_BYTES: Final = 5 * 1024 * 1024
_RANK: Final = {
    TestOutcome.PASSED: 0,
    TestOutcome.SKIPPED: 1,
    TestOutcome.FAILED: 2,
    TestOutcome.ERROR: 3,
}


def _outcome(case: Element) -> TestOutcome:
    tags = {child.tag for child in case}
    if "error" in tags:
        return TestOutcome.ERROR
    if "failure" in tags:
        return TestOutcome.FAILED
    if "skipped" in tags:
        return TestOutcome.SKIPPED
    return TestOutcome.PASSED


def _test_id(case: Element) -> str:
    classname = case.get("classname", "")
    name = case.get("name", "")
    file = case.get("file")
    if file:
        return junit_to_test_id(file.replace("\\", "/"), classname, name)
    return f"{classname}::{name}" if classname else name


def parse_junit(path: Path, *, duration_s: float, timed_out: bool = False) -> TestRunResult:
    """Turn a JUnit file into a ``TestRunResult``.

    A missing file gives an empty result (the run crashed or timed out before writing it). A
    file over 5 MB, or one that is not well-formed XML, is flagged ``output_too_large`` and
    yields no outcome: the verdict is then ``failed``.

    Args:
        path: The JUnit file.
        duration_s: Wall-clock duration of the run.
        timed_out: Whether the run hit its time limit.
    """
    if not path.is_file():
        return TestRunResult((), duration_s, timed_out=timed_out)
    if path.stat().st_size > MAX_JUNIT_BYTES:
        return TestRunResult((), duration_s, timed_out=timed_out, output_too_large=True)
    try:
        root = ElementTree.parse(path).getroot()
    except (ElementTree.ParseError, DefusedXmlException):
        return TestRunResult((), duration_s, timed_out=timed_out, output_too_large=True)
    if root is None:
        return TestRunResult((), duration_s, timed_out=timed_out, output_too_large=True)
    outcomes: dict[str, TestOutcome] = {}
    for case in root.iter("testcase"):
        test_id = _test_id(case)
        outcome = _outcome(case)
        previous = outcomes.get(test_id)
        if previous is None or _RANK[outcome] > _RANK[previous]:
            outcomes[test_id] = outcome
    return TestRunResult(tuple(sorted(outcomes.items())), duration_s, timed_out=timed_out)
