"""The change-request loop with a scripted AI and a scripted sandbox (no network, no Docker)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from tests.fakes import Repaired, ScriptedLlm, ScriptedScanner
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
from ukemi.domain.errors import (
    BudgetExceededError,
    ConfigError,
    GenerationFailedError,
    ProviderError,
)
from ukemi.domain.models import (
    Difficulty,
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
        "estimated_lines": flags.get("lines", 8),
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


TICKET = {
    "title": "Let partners refund up to three units",
    "body": "Partners asked for a higher cap. Amounts up to three must go through unchanged; "
    "negative amounts are rejected with ValueError. Keep the public interface.",
}
LEAKY_TICKET = {
    "title": "Let partners refund up to three units",
    "body": "Make test_a pass by raising the cap; negative amounts raise ValueError now.",
}
REVIEW_OK = {
    "r1_complete_specification": 3,
    "r2_not_too_narrow": 3,
    "r3_not_too_wide": 3,
    "r4_realism": 3,
    "r5_size": 2,
    "r6_no_leak": 3,
    "r7_no_hint": 3,
    "verdict": "accept",
    "reasons": [],
}
REVIEW_KO = {
    **REVIEW_OK,
    "r1_complete_specification": 1,
    "verdict": "reject",
    "reasons": ["the ticket does not say what happens below zero"],
}
# Accepted, yet R7 at 1: the ticket says where to change the code (Q-34).
REVIEW_HINT = {**REVIEW_OK, "r7_no_hint": 1, "reasons": ["it names the module and the steps"]}
# P1's order, the third estimated medium: a target of medium tries it first.
SIZED = {
    "ideas": [*IDEAS["ideas"][:2], idea("Reject negative amounts", lines=25), *IDEAS["ideas"][3:]]
}
# 17 changed lines in one file: a medium reference (spec 7.2), where EDITS is easy.
NOTES = "".join(f"    # Partners settle in batches of three (rule {i}).\n" for i in range(12))
MEDIUM_EDITS = {"edits": [{**EDITS["edits"][0], "new_text": EDITS["edits"][0]["new_text"] + NOTES}]}
DEBRIEF = {
    "body": "The reference raises the cap by one and rejects negative amounts before capping, "
    "because partners settle in batches of three."
}
FULL = [IDEAS, TESTS, EDITS, TICKET, REVIEW_OK, EDITS, DEBRIEF]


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


def generate(tmp_path, answers, budget=1.0, blind_solve=True, config=CONFIG, difficulty=None):
    work = tmp_path / "work"
    work.mkdir(parents=True)
    scripted = ScriptedLlm(answers, cost_eur=0.01)
    llm = BudgetedLlm(scripted, budget, Prices(3.0, 15.0), "m")
    sandbox = ScriptedSandbox()
    use_case = GenerateChangeRequest(
        llm, BuildContextPack(ScriptedScanner()), ValidateCandidate(sandbox, GitCli(), work), work
    )
    report = RunReportBuilder("run")
    run = ChangeRequestRun(
        make_analysis(tmp_path / "repo"),
        config,
        2026,
        51,
        ("Old exercise",),
        "f00dfeedcafe1234beef",
        blind_solve=blind_solve,
        difficulty=difficulty,
    )
    return use_case.execute(run, report), report, scripted, sandbox


def test_first_valid_candidate_wins(tmp_path):
    change, report, scripted, sandbox = generate(tmp_path, list(FULL))
    assert change.idea.title == "Raise the cap to three"  # the network idea was filtered out
    assert change.hidden.fail_to_pass == tuple(F2P)
    assert change.hidden.test_ids == tuple(F2P)
    assert change.hidden.pass_to_pass == (EXISTING,)
    assert "+    return min(n, LIMIT + 1)" in change.reference.diff
    assert change.reference.lines_changed == 5  # one line removed, four added
    assert change.exercise_id.startswith("2026-W51-")
    assert change.prompt_versions == {f"P{i}": 1 for i in range(1, 8)} | {"P4": 2, "P6": 2}
    assert change.ticket.title == TICKET["title"]
    assert change.review_scores == {"R1": 3, "R2": 3, "R3": 3, "R4": 3, "R5": 2, "R6": 3, "R7": 3}
    assert change.blind_solve == "passed"
    assert change.debrief.startswith("The reference raises")
    assert [p.id for p in scripted.prompts] == ["P1", "P2", "P3", "P4", "P6", "P7", "P5"]
    assert scripted.temperatures == [0.7, 0.2, 0.2, 0.2, 0.0, 0.2, 0.2]
    assert all("f00dfeedcafe1234beef" in p.context for p in scripted.prompts)
    review_prompt = scripted.prompts[4]
    assert "README" not in review_prompt.context  # P6 sees the module alone
    assert len(sandbox.runs) == 5  # base, reference, hidden tests twice more, blind solve
    stages = report.build(RunOutcome.VALIDATED, None).stages
    assert [s.name for s in stages] == [
        "build_context",
        "propose",
        "write_tests",
        "write_reference",
        "validate",
        "write_ticket",
        "review",
        "blind_solve",
        "write_debrief",
    ]
    assert stages[1].cost_eur == pytest.approx(0.01)
    assert all(s.status is StageStatus.OK for s in stages)
    assert stages[7].reason == "agent alone: passed, hidden tests 3/3, regressions 0"


def test_output_ceilings_rise_to_the_configured_floor_never_below_the_spec(tmp_path):
    ai = CONFIG.ai.model_copy(update={"min_output_tokens": 10_000})
    config = CONFIG.model_copy(update={"ai": ai})
    _, _, scripted, _ = generate(tmp_path, list(FULL), config=config)
    # P1, P2, P3, P4, P6, P7, P5: 8,000, 16,000 and 4,000 in spec 9.3, floored at 10,000.
    assert scripted.max_output_tokens == [10_000, 16_000, 16_000, 10_000, 10_000, 16_000, 10_000]
    _, _, default, _ = generate(tmp_path / "default", list(FULL))
    assert default.max_output_tokens == [8_000, 16_000, 16_000, 4_000, 4_000, 16_000, 4_000]


def test_a_rejected_candidate_moves_to_the_next_idea_without_asking_p1_again(tmp_path):
    answers = [IDEAS, PRIVATE_TESTS, TESTS, EDITS, TICKET, REVIEW_OK, EDITS, DEBRIEF]
    change, report, scripted, _ = generate(tmp_path, answers)
    assert change.idea.title == "Reject negative amounts in cap"
    assert [p.id for p in scripted.prompts][:4] == ["P1", "P2", "P2", "P3"]
    rejected = [
        s
        for s in report.build(RunOutcome.VALIDATED, None).stages
        if s.status is StageStatus.REJECTED
    ]
    assert [(s.name, s.check) for s in rejected] == [("write_tests", "C7")]


def test_a_difficulty_tries_the_ideas_that_fit_first_and_rejects_another_size(tmp_path):
    answers = [SIZED, TESTS, EDITS, TESTS, MEDIUM_EDITS, TICKET, REVIEW_OK, EDITS, DEBRIEF]
    change, report, scripted, sandbox = generate(tmp_path, answers, difficulty=Difficulty.MEDIUM)
    assert "Reject negative amounts" in scripted.prompts[1].user  # its estimate is medium
    assert change.idea.title == "Raise the cap to three"
    assert change.difficulty is Difficulty.MEDIUM
    rejected = [
        (s.name, s.check, s.reason)
        for s in report.build(RunOutcome.VALIDATED, None).stages
        if s.status is StageStatus.REJECTED
    ]
    assert rejected == [("write_reference", "difficulty", "the reference is easy, not medium")]
    assert len(sandbox.runs) == 5  # the easy reference was rejected before any validation


def test_without_a_difficulty_any_size_is_kept_in_p1_order(tmp_path):
    change, _, _, _ = generate(tmp_path, [SIZED, *FULL[1:]])
    assert (change.idea.title, change.difficulty) == ("Raise the cap to three", Difficulty.EASY)


def test_a_fence_around_the_hidden_tests_is_removed_before_the_checks(tmp_path):
    fenced = {
        "files": [{"path": HIDDEN_PATH, "content": f"```python\n{HIDDEN}```\n"}],
        "fail_to_pass": F2P,
    }
    change, report, scripted, _ = generate(tmp_path, [IDEAS, fenced, *FULL[2:]])
    assert change.idea.title == "Raise the cap to three"
    assert change.hidden.files == ((HIDDEN_PATH, HIDDEN),)
    assert scripted.prompts[2].user.count("```") == 2  # P3 sees the template's fence only
    assert all(s.status is StageStatus.OK for s in report.build(RunOutcome.VALIDATED, None).stages)


def test_a_test_file_still_broken_after_its_repair_is_located_in_the_run_report(tmp_path):
    # P2's output model requires files that parse (Q-29): the adapter spends its repair call,
    # then fails the stage with the problem, never with the file.
    broken = {
        "files": [{"path": HIDDEN_PATH, "content": "def test_a(:\n    pass\n"}],
        "fail_to_pass": F2P,
    }
    answers = [IDEAS, broken, TESTS, EDITS, TICKET, REVIEW_OK, EDITS, DEBRIEF]
    change, report, _, _ = generate(tmp_path, answers)
    assert change.idea.title == "Reject negative amounts in cap"
    failed = [
        s for s in report.build(RunOutcome.VALIDATED, None).stages if s.status is StageStatus.FAILED
    ]
    assert [(s.name, s.repair_calls) for s in failed] == [("write_tests", 1)]
    assert "files.0.content" in failed[0].reason
    assert "SyntaxError at line 1 of 2: invalid syntax" in failed[0].reason
    assert "def test_a" not in failed[0].reason


def test_the_run_report_counts_repair_calls_per_stage(tmp_path):
    change, report, _, _ = generate(tmp_path, [IDEAS, Repaired(TESTS), *FULL[2:]])
    assert change.idea.title == "Raise the cap to three"
    stages = report.build(RunOutcome.VALIDATED, None).stages
    assert [(s.name, s.repair_calls) for s in stages if s.repair_calls] == [("write_tests", 1)]


@pytest.mark.parametrize(
    ("bad_answers", "stage", "check"),
    [
        ([LEAKY_TICKET], "write_ticket", "C9"),
        ([TICKET, REVIEW_KO], "review", "C10"),
        ([TICKET, REVIEW_HINT], "review", "C10"),
    ],
)
def test_ticket_leaks_and_review_rejections_discard_the_candidate(
    tmp_path, bad_answers, stage, check
):
    answers = [IDEAS, TESTS, EDITS, *bad_answers, TESTS, EDITS, TICKET, REVIEW_OK, EDITS, DEBRIEF]
    change, report, _, _ = generate(tmp_path, answers)
    assert change.idea.title == "Reject negative amounts in cap"
    rejected = [
        s
        for s in report.build(RunOutcome.VALIDATED, None).stages
        if s.status is StageStatus.REJECTED
    ]
    assert [(s.name, s.check) for s in rejected] == [(stage, check)]


def test_the_blind_solve_can_be_skipped_and_its_failure_is_only_a_signal(tmp_path):
    change, _, scripted, _ = generate(
        tmp_path, [IDEAS, TESTS, EDITS, TICKET, REVIEW_OK, DEBRIEF], blind_solve=False
    )
    assert change.blind_solve == "skipped"
    assert "P7" not in [p.id for p in scripted.prompts]
    wrong = {"edits": [{"path": MODULE, "old_text": "LIMIT = 2", "new_text": "LIMIT = 2  # todo"}]}
    change, _, _, _ = generate(
        tmp_path / "again", [IDEAS, TESTS, EDITS, TICKET, REVIEW_OK, wrong, DEBRIEF]
    )
    assert change.blind_solve == "failed"


def test_blind_solve_edits_that_do_not_apply_are_reported_as_such(tmp_path):
    lost = {"edits": [{"path": MODULE, "old_text": "no such text", "new_text": "x"}]}
    change, report, _, _ = generate(
        tmp_path, [IDEAS, TESTS, EDITS, TICKET, REVIEW_OK, lost, DEBRIEF]
    )
    assert change.blind_solve == "failed"
    blind = [s for s in report.build(RunOutcome.VALIDATED, None).stages if s.name == "blind_solve"]
    assert blind[0].reason == "agent alone: failed, its edits do not apply"


def test_a_provider_failure_in_the_blind_solve_keeps_the_candidate(tmp_path):
    # P7 is a signal, not a gate, in M1 (spec 7.2, step 8).
    cut = ProviderError("the answer was cut at max_tokens", retryable=False, cost_eur=0.01)
    change, report, _, _ = generate(
        tmp_path, [IDEAS, TESTS, EDITS, TICKET, REVIEW_OK, cut, DEBRIEF]
    )
    assert change.idea.title == "Raise the cap to three"
    assert change.blind_solve == "error"
    stages = report.build(RunOutcome.VALIDATED, None).stages
    blind = [s for s in stages if s.name == "blind_solve"]
    assert (blind[0].status, blind[0].reason) == (
        StageStatus.FAILED,
        "the answer was cut at max_tokens",
    )
    assert stages[-1].name == "write_debrief"


def test_refused_credentials_stop_generation_at_the_first_call(tmp_path):
    refused = ConfigError("the AI provider refused the credentials (HTTP 401)")
    with pytest.raises(ConfigError, match="credentials"):
        generate(tmp_path, [refused, *FULL])


def test_provider_errors_discard_the_candidate(tmp_path):
    declined = ProviderError("declined", retryable=False, cost_eur=0.02)
    change, _, _, _ = generate(tmp_path, [IDEAS, declined, *FULL[1:]])
    assert change.idea.title == "Reject negative amounts in cap"


def test_no_survivor_publishes_nothing(tmp_path):
    with pytest.raises(GenerationFailedError, match="after 3 candidates"):
        generate(tmp_path, [IDEAS, PRIVATE_TESTS, PRIVATE_TESTS, PRIVATE_TESTS])


def test_the_budget_ends_the_loop(tmp_path):
    with pytest.raises(BudgetExceededError):
        generate(tmp_path, list(FULL), budget=0.001)


def test_a_validated_change_publishes_with_its_generation_metadata(tmp_path):
    import json

    from ukemi.adapters.age_crypto import AgeCrypto
    from ukemi.adapters.local_forge import LocalForge
    from ukemi.adapters.system_clock import SystemClock
    from ukemi.application.generate_change import to_bundle
    from ukemi.application.publish import SEAL_FILE, PublishExercise
    from ukemi.domain.models import ExerciseType

    work = tmp_path / "work"
    work.mkdir()
    scripted = ScriptedLlm(list(FULL), cost_eur=0.01)
    llm = BudgetedLlm(scripted, 1.0, Prices(3.0, 15.0), "m")
    use_case = GenerateChangeRequest(
        llm,
        BuildContextPack(ScriptedScanner()),
        ValidateCandidate(ScriptedSandbox(), GitCli(), work),
        work,
    )
    run = ChangeRequestRun(
        make_analysis(tmp_path / "repo"), CONFIG, 2026, 51, (), "f00dfeedcafe1234beef"
    )
    bundle = to_bundle(use_case.execute(run, RunReportBuilder("r")), run, llm)
    assert bundle.spec.type is ExerciseType.CHANGE_REQUEST
    assert bundle.spec.title == TICKET["title"]
    assert not (bundle.tree / HIDDEN_PATH).exists()  # hidden tests stay out of the copy
    crypto, clock = AgeCrypto(), SystemClock()
    keys = crypto.generate()
    forge = LocalForge(tmp_path / "forge", clock)
    publication = PublishExercise(forge, crypto, clock, ScriptedScanner()).execute(
        bundle, CONFIG, keys.public
    )
    sealed = GitCli().read_file(
        forge.repository_path, forge.branch(publication.branch).sha, SEAL_FILE
    )
    seal = json.loads(crypto.unseal(sealed, keys.secret))
    assert seal["generation"]["provider"] == "anthropic"
    assert seal["generation"]["model"] == "scripted-model"
    assert seal["generation"]["prompt_versions"] == {f"P{i}": 1 for i in range(1, 8)} | {
        "P4": 2,
        "P6": 2,
    }
    assert seal["generation"]["blind_solve"] == "passed"
    assert seal["generation"]["cost_eur"] == pytest.approx(0.07)
    assert seal["hidden_tests"] == {HIDDEN_PATH: HIDDEN}
