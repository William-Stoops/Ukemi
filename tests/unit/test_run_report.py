import pytest

from ukemi.application.run_report import RunReportBuilder
from ukemi.contracts.run_report import RunOutcome, StageStatus
from ukemi.domain.errors import CheckFailedError, GenerationFailedError


def test_stages_record_status_and_reasons():
    builder = RunReportBuilder("run-1")
    with builder.stage("analyze"):
        pass
    candidate = builder.count_candidate()
    with pytest.raises(CheckFailedError), builder.stage("validate", candidate):
        raise CheckFailedError("C3", "2 of 5 hidden tests pass on the base tree")
    with pytest.raises(GenerationFailedError), builder.stage("generate"):
        raise GenerationFailedError("generate", "x" * 600)
    report = builder.build(RunOutcome.NOTHING_PUBLISHED, None)
    statuses = [(s.name, s.status, s.check) for s in report.stages]
    assert statuses == [
        ("analyze", StageStatus.OK, None),
        ("validate", StageStatus.REJECTED, "C3"),
        ("generate", StageStatus.FAILED, None),
    ]
    assert report.stages[1].candidate == 1
    assert len(report.stages[2].reason) == 500
    assert report.candidates_tried == 1
