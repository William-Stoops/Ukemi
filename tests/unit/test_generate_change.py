"""The change-request loop with a scripted AI and a scripted sandbox (no network, no Docker)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from tests.fakes import ScriptedLlm, ScriptedScanner
from ukemi.adapters.git_cli import GitCli
from ukemi.application.ai import BudgetedLlm
from ukemi.application.analyze import Analysis
from ukemi.application.context import BuildContextPack
from ukemi.application.generate_change import ChangeRequestRun, GenerateChangeRequest
from ukemi.application.run_report import RunReportBuilder
from ukemi.application.validate import ValidateCandidate
from ukemi.config import parse_config
from ukemi.contracts.run_report import RunOutcome, StageStatus
from ukemi.domain.costs import Prices
from ukemi.domain.errors import BudgetExceededError, GenerationFailedError, ProviderError
from ukemi.domain.models import (
    ModuleFacts,
    ModuleProfile,
    RepoSnapshot,
    TestInventory,
    TestOutcome,
    TestRunResult,
)
from ukemi.ports.sandbox import SandboxEnvironment
from ukemi.ports.tests import FileCoverage, PreparedEnvironment

pytestmark = pytest.mark.git

RECIPIENT = "age1jczdyyerzrcnwqrht3lwprgu9nj2h2q5ce27w7wy3yj75vwhmstq54v365"
CONFIG = parse_config(f"""
version: 1
python: "3.12"
install: pip install -e .
sources: [src]
generation: {{max_candidates: 3}}
exercise_repository: local/x
seal: {{public_key: "{RECIPIENT}"}}
ai: {{provider: anthropic, model: m, price_eur_per_mtok: {{input: 3, output: 15}}}}
""")
MODULE = "src/pkg/mod.py"
SOURCE = "LIMIT = 2\n\n\ndef cap(n):\n    return min(n, LIMIT)\n"
EXISTING = "tests/test_mod.py::test_cap"
HIDDEN_PATH = "tests/_ukemi/test_cap.py"
HIDDEN = "from pkg.mod import cap\n\n\ndef test_a():\n    assert cap(5) == 3\n\n\ndef test_b():\n    assert cap(3) == 3\n\n\ndef test_c():\n    assert cap(0) == 0\n"
F2P = [f"{HIDDEN_PATH}::test_a", f"{HIDDEN_PATH}::test_b", f"{HIDDEN_PATH}::test_c"]


def idea(title, **flags):
    return {
        "title": title,
        "motivation": "Partners need a higher cap.",
        "expected_behaviour": "cap() allows up to three and rejects negatives.",
        "entry_points": ["pkg.mod.cap"],
        "estimated_lines": 8,
        "needs_new_dependency": False,
        "needs_network": flags.get("network", False),
        "needs_file_io": False,
        "realism_note": "Plausible.",
    }


IDEAS = {
    "ideas": [
        idea("Fetch the cap from a partner API", network=True),
        idea("Raise the cap to three"),
        idea("Reject negative amounts in cap"),
        idea("Log every capped amount"),
        idea("Make the cap configurable"),
    ]
}
TESTS = {"files": [{"path": HIDDEN_PATH, "content": HIDDEN}], "fail_to_pass": F2P}
PRIVATE_TESTS = {
    "files": [
        {"path": HIDDEN_PATH, "content": HIDDEN.replace("assert cap(5) == 3", "assert mod._x")}
    ],
    "fail_to_pass": F2P,
}
EDITS = {
    "edits": [
        {
            "path": MODULE,
            "old_text": "def cap(n):\n    return min(n, LIMIT)\n",
            "new_text": 'def cap(n):\n    """Cap at the limit."""\n    if n < 0:\n        raise ValueError(n)\n    return min(n, LIMIT + 1)\n',
        }
    ]
}


class ScriptedSandbox:
    """Hidden tests pass once the reference is applied; the existing test always passes."""

    def __init__(self):
        self.runs: list[tuple[str, ...]] = []

    def prepare(self, tree, install):
        return SandboxEnvironment(tree, "scripted")

    def run_pytest(self, tree, env, args, timeout_s):
        self.runs.append(tuple(args))
        fixed = "LIMIT + 1" in (tree / MODULE).read_text()
        outcomes = {}
        if "tests" in args:
            outcomes[EXISTING] = TestOutcome.PASSED
        if (tree / HIDDEN_PATH).exists():
            for test_id in F2P:
                outcomes[test_id] = TestOutcome.PASSED if fixed else TestOutcome.FAILED
        return TestRunResult(tuple(sorted(outcomes.items())), 1.0)


def make_analysis(tmp_path):
    files = {
        MODULE: SOURCE,
        "src/pkg/__init__.py": "",
        "tests/test_mod.py": "def test_cap():\n    pass\n",
        "README.md": "# pkg\n",
    }
    for path, text in files.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text)
    facts = ModuleFacts(MODULE, 40, 1.0, frozenset({EXISTING}), 0, 1, 1.0, False, True)
    chosen = ModuleProfile(facts, True, (), 3.0)
    return Analysis(
        snapshot=RepoSnapshot("a/b", "c" * 40, datetime(2026, 12, 1, tzinfo=UTC), "3.12.8"),
        inventory=TestInventory((EXISTING,), 1.0, frozenset(), frozenset()),
        profiles=(chosen,),
        seed="a/b:2026-W51:0",
        chosen=chosen,
        coverage={MODULE: FileCoverage(2, frozenset({4, 5}), {5: frozenset({EXISTING})})},
        tree=tmp_path,
        tracked_files=tuple(sorted(files)),
        environment=PreparedEnvironment(tmp_path, "3.12.8", ()),
        created_at=datetime(2026, 12, 1, tzinfo=UTC),
        imports={MODULE: frozenset()},
    )


def generate(tmp_path, answers, budget=1.0):
    work = tmp_path / "work"
    work.mkdir()
    scripted = ScriptedLlm(answers, cost_eur=0.01)
    llm = BudgetedLlm(scripted, budget, Prices(3.0, 15.0), "m")
    sandbox = ScriptedSandbox()
    use_case = GenerateChangeRequest(
        llm, BuildContextPack(ScriptedScanner()), ValidateCandidate(sandbox, GitCli(), work), work
    )
    report = RunReportBuilder("run")
    run = ChangeRequestRun(
        make_analysis(tmp_path / "repo"),
        CONFIG,
        2026,
        51,
        ("Old exercise",),
        "f00dfeedcafe1234beef",
    )
    return use_case.execute(run, report), report, scripted, sandbox


def test_first_valid_candidate_wins(tmp_path):
    change, report, scripted, sandbox = generate(tmp_path, [IDEAS, TESTS, EDITS])
    assert change.idea.title == "Raise the cap to three"  # the network idea was filtered out
    assert change.hidden.fail_to_pass == tuple(F2P)
    assert change.hidden.test_ids == tuple(F2P)
    assert change.hidden.pass_to_pass == (EXISTING,)
    assert "+    return min(n, LIMIT + 1)" in change.reference.diff
    assert change.reference.lines_changed == 5  # one line removed, four added
    assert change.exercise_id.startswith("2026-W51-")
    assert change.prompt_versions == {"P1": 1, "P2": 1, "P3": 1}
    assert [p.id for p in scripted.prompts] == ["P1", "P2", "P3"]
    assert scripted.temperatures == [0.7, 0.2, 0.2]
    assert all("f00dfeedcafe1234beef" in p.context for p in scripted.prompts)
    assert len(sandbox.runs) == 4  # base, reference, then the hidden tests twice more
    stages = report.build(RunOutcome.VALIDATED, None).stages
    assert [s.name for s in stages] == [
        "build_context",
        "propose",
        "write_tests",
        "write_reference",
        "validate",
    ]
    assert stages[1].cost_eur == pytest.approx(0.01)
    assert all(s.status is StageStatus.OK for s in stages)


def test_a_rejected_candidate_moves_to_the_next_idea_without_asking_p1_again(tmp_path):
    change, report, scripted, _ = generate(tmp_path, [IDEAS, PRIVATE_TESTS, TESTS, EDITS])
    assert change.idea.title == "Reject negative amounts in cap"
    assert [p.id for p in scripted.prompts] == ["P1", "P2", "P2", "P3"]
    rejected = [
        s
        for s in report.build(RunOutcome.VALIDATED, None).stages
        if s.status is StageStatus.REJECTED
    ]
    assert [(s.name, s.check) for s in rejected] == [("write_tests", "C7")]


def test_provider_errors_discard_the_candidate(tmp_path):
    declined = ProviderError("declined", retryable=False, cost_eur=0.02)
    change, _, _, _ = generate(tmp_path, [IDEAS, declined, TESTS, EDITS])
    assert change.idea.title == "Reject negative amounts in cap"


def test_no_survivor_publishes_nothing(tmp_path):
    with pytest.raises(GenerationFailedError, match="after 3 candidates"):
        generate(tmp_path, [IDEAS, PRIVATE_TESTS, PRIVATE_TESTS, PRIVATE_TESTS])


def test_the_budget_ends_the_loop(tmp_path):
    with pytest.raises(BudgetExceededError):
        generate(tmp_path, [IDEAS, TESTS, EDITS], budget=0.001)
