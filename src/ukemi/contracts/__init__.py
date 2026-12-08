"""Pydantic models of every file format Ukemi reads or writes (spec 11).

Rules: ``extra="forbid"``, a ``version`` field, a reader rejects a version it does not know,
golden files in ``tests/contracts/`` pin every format, JSON Schemas are generated into
``schemas/``.
"""

from ukemi.contracts.analysis import AnalysisFile
from ukemi.contracts.exercise import ExerciseFile
from ukemi.contracts.records import (
    DisputeRecord,
    ResolutionRecord,
    ResultRecord,
    TombstoneRecord,
    parse_record,
)
from ukemi.contracts.run_report import RunReport
from ukemi.contracts.seal import SealContents

__all__ = [
    "AnalysisFile",
    "DisputeRecord",
    "ExerciseFile",
    "ResolutionRecord",
    "ResultRecord",
    "RunReport",
    "SealContents",
    "TombstoneRecord",
    "parse_record",
]
