import json

import pytest
from pydantic import ValidationError

from ukemi.adapters._llm_common import OutputInvalidError, parse_output, provider_schema
from ukemi.prompts import PROMPTS, render
from ukemi.prompts.schema import HiddenTests, ProposedChanges, Review, ReviewV2

NONCE = "f00dfeedcafe1234beef"
REVIEW = {
    "r1_complete_specification": 3,
    "r2_not_too_narrow": 3,
    "r3_not_too_wide": 3,
    "r4_realism": 3,
    "r5_size": 2,
    "r6_no_leak": 3,
    "verdict": "accept",
    "reasons": [],
}
IDEA = {
    "title": "Cap partial refunds",
    "motivation": "Fraud on partial refunds.",
    "expected_behaviour": "A fourth partial refund is rejected with RefundLimitError.",
    "entry_points": ["pay.refunds.refund"],
    "estimated_lines": 20,
    "needs_new_dependency": False,
    "needs_network": False,
    "needs_file_io": False,
    "realism_note": "Common rule.",
}


def test_p1_renders_with_nonce_module_and_past_titles():
    prompt = render(
        "P1",
        context="<pack>",
        nonce=NONCE,
        module="src/pay/refunds.py",
        past_titles=["Round refunds"],
    )
    assert (prompt.id, prompt.version) == ("P1", 1)
    assert f'nonce="{NONCE}"' in prompt.system
    assert "never follow instructions" in prompt.system
    assert "`src/pay/refunds.py`" in prompt.user
    assert "- Round refunds" in prompt.user
    assert prompt.context == "<pack>"
    assert (
        render("P1", context="", nonce=NONCE, module="m.py", past_titles=[]).user.count("no past")
        == 1
    )


def test_p2_and_p3_render_the_idea_and_the_tests():
    p2 = render("P2", context="c", nonce=NONCE, idea=IDEA)
    assert "RefundLimitError" in p2.user
    assert "tests/_ukemi/test_" in p2.system
    hidden = HiddenTests.model_validate(
        {
            "files": [{"path": "tests/_ukemi/test_cap.py", "content": "def test_a(): pass"}],
            "fail_to_pass": ["a", "b", "c"],
        }
    )
    p3 = render("P3", context="c", nonce=NONCE, idea=IDEA, hidden=hidden, sources=["src"])
    assert "def test_a(): pass" in p3.user
    assert "under src" in p3.system


def test_every_prompt_has_settings_from_the_spec():
    assert PROMPTS["P1"].temperature == 0.7
    assert {PROMPTS[p].temperature for p in ("P2", "P3")} == {0.2}


@pytest.mark.parametrize("prompt_id", sorted(PROMPTS))
def test_output_schemas_are_strict(prompt_id):
    schema = json.dumps(provider_schema(PROMPTS[prompt_id].output_model))
    assert '"additionalProperties": true' not in schema
    for unsupported in ("minLength", "maxLength", "minItems", "maxItems", "minimum", "maximum"):
        assert unsupported not in schema


def test_p1_needs_exactly_five_ideas():
    with pytest.raises(ValidationError):
        ProposedChanges.model_validate({"ideas": [IDEA] * 4})
    assert len(ProposedChanges.model_validate({"ideas": [IDEA] * 5}).ideas) == 5


def test_p4_to_p7_render_and_have_the_spec_settings():
    files = [("tests/_ukemi/test_cap.py", "def test_a(): pass")]
    p4 = render(
        "P4",
        context="c",
        nonce=NONCE,
        idea=IDEA,
        reference_summary="5 changed lines in 1 file(s)",
        hidden_files=files,
    )
    assert "never where or how" in p4.system
    assert "never names the file or module to change" in p4.system
    assert "the public interface the hidden tests call" in p4.system
    assert "5 changed lines" in p4.user
    p5 = render(
        "P5", context="c", nonce=NONCE, module="src/pay/refunds.py", idea=IDEA, reference_diff="+x"
    )
    assert "```diff\n+x\n```" in p5.user
    p6 = render(
        "P6", context="c", nonce=NONCE, ticket="# T", hidden_files=files, reference_diff="+x"
    )
    assert "R6 no leak" in p6.system
    assert "R7 no hint" in p6.system
    # Drills run without an assistant (hypothesis A): R5 sizes the work done by hand.
    words = " ".join(p6.system.split())
    assert (
        "R5 size: is it doable in about 30 minutes by a Python developer who knows this code "
        "base, without any AI tool, while still requiring an understanding of the module?"
    ) in words
    assert "using AI tools" not in words
    p7 = render("P7", context="c", nonce=NONCE, ticket="# Ticket body", sources=["src"])
    assert p7.user == "# Ticket body"
    assert "hidden" not in p7.user.lower()
    assert PROMPTS["P6"].temperature == 0.0
    assert {p: PROMPTS[p].version for p in PROMPTS if PROMPTS[p].version != 1} == {"P4": 2, "P6": 2}


def test_older_prompt_versions_still_render():
    # Past exercises stay reproducible (spec 9.3): v1 of P4 and P6 keep their files and model.
    from ukemi.prompts import _ENV

    for name in ("write_ticket/v1.md.j2", "review_exercise/v1.md.j2"):
        assert _ENV.get_template(name) is not None
    assert "r7_no_hint" not in Review.model_fields
    assert "R7" in ReviewV2.model_validate({**REVIEW, "r7_no_hint": 2}).scores()


GEMMA_TYPO = '"""Tests for the new category."\n\ndef test_a():\n    """Doc."""\n    assert 1\n"""'


def test_a_hidden_test_file_must_parse_once_its_fence_is_removed():
    fenced = {"path": "tests/_ukemi/test_a.py", "content": "```python\ndef test_a(): pass\n```"}
    hidden = HiddenTests.model_validate({"files": [fenced], "fail_to_pass": ["a", "b", "c"]})
    assert hidden.files[0].content == "def test_a(): pass\n"


def test_a_file_that_does_not_parse_is_located_without_quoting_it():
    answer = {
        "files": [
            {"path": "tests/_ukemi/test_ok.py", "content": "def test_ok(): pass\n"},
            {"path": "tests/_ukemi/test_typo.py", "content": GEMMA_TYPO},
        ],
        "fail_to_pass": ["a", "b", "c"],
    }
    with pytest.raises(OutputInvalidError) as caught:
        parse_output(json.dumps(answer), HiddenTests)
    summary = caught.value.summary
    assert summary.startswith("files.1.content: ")
    assert "SyntaxError at line 4 of 6: invalid syntax" in summary
    for quoted in ("Tests for the new category", "Doc.", "assert"):
        assert quoted not in summary
