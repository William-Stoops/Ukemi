"""Golden files pin every format of spec 11: any change to a contract shows up here."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import BaseModel, ValidationError

from ukemi.contracts import AnalysisFile, ExerciseFile, RunReport, SealContents, parse_record
from ukemi.contracts.records import DisputeRecord, ResultRecord, TombstoneRecord

GOLDEN = Path(__file__).parent / "golden"
FILES: list[tuple[str, type[BaseModel]]] = [
    ("analysis.json", AnalysisFile),
    ("exercise.json", ExerciseFile),
    ("seal.json", SealContents),
    ("run-report.json", RunReport),
]


@pytest.mark.parametrize(("name", "model"), FILES)
def test_golden_file_round_trips_byte_for_byte(name, model):
    text = (GOLDEN / name).read_text()
    parsed = model.model_validate_json(text, strict=True)
    assert parsed.to_json() == text


def test_results_jsonl_round_trips():
    lines = (GOLDEN / "results.jsonl").read_text().splitlines()
    records = [parse_record(line) for line in lines]
    assert [type(r) for r in records][:2] == [ResultRecord, DisputeRecord]
    assert isinstance(records[-1], TombstoneRecord)
    assert [record.to_line() for record in records] == lines


@pytest.mark.parametrize(("name", "model"), FILES)
def test_unknown_version_is_rejected(name, model):
    data = json.loads((GOLDEN / name).read_text())
    data["version"] = 2
    with pytest.raises(ValidationError):
        model.model_validate_json(json.dumps(data), strict=True)


@pytest.mark.parametrize(("name", "model"), FILES)
def test_unknown_key_is_rejected(name, model):
    data = json.loads((GOLDEN / name).read_text())
    data["surprise"] = True
    with pytest.raises(ValidationError):
        model.model_validate_json(json.dumps(data), strict=True)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("hidden_passed", 10_001),
        ("duration_min", 10_081),
        ("participant", "ada"),
        ("outcome", "excellent"),
        ("kind", "comment"),
        ("attempt", 0),
    ],
)
def test_result_records_are_bounded(field, value):
    data = json.loads((GOLDEN / "results.jsonl").read_text().splitlines()[0])
    data[field] = value
    with pytest.raises(ValidationError):
        parse_record(json.dumps(data))


def test_dispute_reason_is_an_enum_never_free_text():
    data = json.loads((GOLDEN / "results.jsonl").read_text().splitlines()[1])
    data["reason_code"] = "the tests are wrong because..."
    with pytest.raises(ValidationError):
        parse_record(json.dumps(data))


def test_generated_schemas_are_up_to_date():
    from scripts.generate_schemas import SCHEMAS, render

    root = Path(__file__).parents[2] / "schemas"
    stale = [n for n, m in SCHEMAS.items() if (root / f"{n}.schema.json").read_text() != render(m)]
    assert not stale, f"run `make schemas`: {stale}"
