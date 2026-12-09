import pytest

from ukemi.domain.change_request import (
    Edit,
    IdeaFacts,
    apply_edits,
    check_hidden_layout,
    check_public_interface,
    check_reference_scope,
    check_reference_size,
    check_ticket_leak,
    first_acceptable,
    idea_rejection,
    strip_code_fence,
    title_overlap,
)
from ukemi.domain.errors import CheckFailedError


def idea(**overrides):
    values = {
        "title": "Cap partial refunds at three per order",
        "entry_points": ("payments.refunds.refund",),
        "estimated_lines": 20,
        "needs_new_dependency": False,
        "needs_network": False,
        "needs_file_io": False,
    }
    values.update(overrides)
    return IdeaFacts(**values)


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"entry_points": ("refunds._cap", "_helpers.x")}, "private_names_only"),
        ({"estimated_lines": 3}, "outside_size_window"),
        ({"estimated_lines": 120}, "outside_size_window"),
        ({"needs_new_dependency": True}, "new_dependency"),
        ({"needs_network": True}, "network"),
        ({"needs_file_io": True}, "file_io"),
    ],
)
def test_idea_filter_reasons(overrides, reason):
    assert idea_rejection(idea(**overrides), ()) == reason


def test_ideas_resembling_past_exercises_are_rejected():
    assert title_overlap("Cap partial refunds at three", "cap PARTIAL refunds at three!") == 1.0
    assert (
        idea_rejection(idea(), ["Cap partial refunds at three per order line"])
        == "resembles_past_exercise"
    )
    assert idea_rejection(idea(), ["Export invoices as CSV"]) is None
    assert (
        first_acceptable([idea(needs_network=True), idea(title="Round refunds to cents")], []) == 1
    )
    assert first_acceptable([idea(needs_network=True)], []) is None


DIFF = (
    "diff --git a/src/pay/refunds.py b/src/pay/refunds.py\n--- a/src/pay/refunds.py\n"
    "+++ b/src/pay/refunds.py\n@@ -1,2 +1,7 @@\n x = 1\n+a = 1\n+b = 2\n+c = 3\n+d = 4\n+e = 5\n y = 2\n"
)


def test_reference_scope_and_size():
    check_reference_scope(DIFF, ("src",), ("tests",))
    check_reference_size(DIFF)
    with pytest.raises(CheckFailedError, match="outside sources"):
        check_reference_scope(
            DIFF.replace("src/pay/refunds.py", "tests/test_x.py"), ("src",), ("tests",)
        )
    with pytest.raises(CheckFailedError) as raised:
        check_reference_size(DIFF.replace("+e = 5\n", ""))
    assert raised.value.check == "C6"


HIDDEN = """from pay.refunds import refund


def test_fourth_refund_is_rejected():
    assert refund(1)


def test_third_refund_is_accepted():
    assert refund(2)


class TestCap:
    def test_cap_is_three(self):
        assert refund(3)
"""
F2P = [
    "tests/_ukemi/test_cap.py::test_fourth_refund_is_rejected",
    "tests/_ukemi/test_cap.py::test_third_refund_is_accepted",
    "tests/_ukemi/test_cap.py::TestCap::test_cap_is_three",
]


def test_hidden_layout_accepts_well_formed_tests():
    check_hidden_layout([("tests/_ukemi/test_cap.py", HIDDEN)], F2P)


@pytest.mark.parametrize(
    ("files", "f2p", "message"),
    [
        ([("tests/test_cap.py", HIDDEN)], F2P, "tests/_ukemi"),
        ([("tests/_ukemi/cap.py", HIDDEN)], F2P, "tests/_ukemi"),
        ([("tests/_ukemi/../../src/x.py", HIDDEN)], F2P, "unsafe"),
        ([("tests/_ukemi/test_cap.py", "def (")], F2P, "parse"),
        ([("tests/_ukemi/test_cap.py", HIDDEN)], F2P[:2], "fewer than three"),
        (
            [("tests/_ukemi/test_cap.py", HIDDEN)],
            [*F2P[:2], "tests/_ukemi/test_cap.py::test_nope"],
            "name no hidden test",
        ),
    ],
)
def test_hidden_layout_rejections(files, f2p, message):
    with pytest.raises(CheckFailedError, match=message):
        check_hidden_layout(files, f2p)


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        ("def test_a(:\n    pass\n", r"SyntaxError at line 1 of 2: invalid syntax\)"),
        ("def test_a():\npass\n", r"IndentationError at line 2 of 2: expected an indented"),
        ("def test_a():\\n    assert 1\\n", r"line 1 of 1, line breaks look escaped: "),
    ],
)
def test_parse_failures_say_where_without_quoting_the_file(content, reason):
    with pytest.raises(CheckFailedError, match=reason) as caught:
        check_hidden_layout([("tests/_ukemi/test_cap.py", content)], F2P)
    assert "test_a" not in caught.value.detail
    assert "assert" not in caught.value.detail


@pytest.mark.parametrize(
    "fence",
    [
        "```python\n{body}```\n",
        "```\n{body}```",
        "\n```py\n{body}```  \n\n",
        "```python3\n{body}\n```",
    ],
)
def test_a_fence_around_the_whole_file_is_removed(fence):
    cleaned = strip_code_fence(fence.format(body=HIDDEN))
    assert cleaned.strip() == HIDDEN.strip()
    check_hidden_layout([("tests/_ukemi/test_cap.py", cleaned)], F2P)


@pytest.mark.parametrize(
    "content",
    [
        HIDDEN,
        "Here are the tests:\n```python\n" + HIDDEN + "```\n",
        "```python\n" + HIDDEN,
        "```python is great```\n" + HIDDEN + "```\n",
        HIDDEN + "\n# ```\n",
    ],
)
def test_anything_else_is_left_untouched(content):
    assert strip_code_fence(content) == content


@pytest.mark.parametrize(
    ("source", "finding"),
    [
        (
            "from pay import refunds\n\ndef test_a():\n    assert refunds._cap == 3\n",
            "private_attribute",
        ),
        ("from pay.refunds import _cap\n", "private_import"),
        ("from pay._internal import x\n", "private_import"),
        (
            "def test_a(monkeypatch):\n    monkeypatch.setattr('pay.refunds.LIMIT', 1)\n",
            "patches_internals",
        ),
        (
            "from unittest import mock\n\n@mock.patch('pay.refunds.now')\ndef test_a(m):\n    pass\n",
            "patches_internals",
        ),
        (
            "import inspect\nfrom pay import refunds\n\ndef test_a():\n    inspect.getsource(refunds)\n",
            "reads_source",
        ),
        ("def test_a():\n    open('src/pay/refunds.py').read()\n", "reads_source"),
    ],
)
def test_public_interface_only(source, finding):
    with pytest.raises(CheckFailedError, match=finding):
        check_public_interface([("tests/_ukemi/test_x.py", source)])


def test_dunders_and_public_names_are_fine():
    check_public_interface(
        [("tests/_ukemi/test_x.py", HIDDEN + "\n\ndef test_n():\n    assert refund.__name__\n")]
    )


def test_ticket_leaks():
    ticket = "Customers may request at most three partial refunds per order."
    check_ticket_leak(ticket, [("tests/_ukemi/test_cap.py", HIDDEN)], DIFF)
    with pytest.raises(CheckFailedError, match="names a hidden test"):
        check_ticket_leak(
            ticket + " See test_cap_is_three.", [("tests/_ukemi/test_cap.py", HIDDEN)], DIFF
        )
    leaky = DIFF.replace("+a = 1", "+if count >= MAX_PARTIAL_REFUNDS: raise")
    with pytest.raises(CheckFailedError, match="quotes the reference"):
        check_ticket_leak(ticket + " if count >= MAX_PARTIAL_REFUNDS: raise", [], leaky)


def test_edits_become_a_unified_diff():
    originals = {
        "src/pay/refunds.py": "LIMIT = 2\n\ndef refund(n):\n    return n\n",
        "src/pay/cap.py": None,
    }
    diff = apply_edits(
        originals,
        [
            Edit("src/pay/refunds.py", "LIMIT = 2", "LIMIT = 3"),
            Edit("src/pay/cap.py", "", "def cap():\n    return 3\n"),
        ],
    )
    assert "-LIMIT = 2\n+LIMIT = 3" in diff
    assert "--- /dev/null\n+++ b/src/pay/cap.py" in diff
    assert "new file mode 100644" in diff


@pytest.mark.parametrize(
    ("edits", "message"),
    [
        ([Edit("src/a.py", "missing", "x")], "occurs 0 times"),
        ([Edit("src/a.py", "x", "y")], "occurs 2 times"),
        ([Edit("src/a.py", "", "x")], "exists"),
        ([Edit("src/b.py", "x", "y")], "does not exist"),
        ([Edit("../etc/passwd", "x", "y")], "unsafe"),
        ([Edit("src/a.py", "x = 1", "x = 1")], "change nothing"),
    ],
)
def test_bad_edits_fail_check_c1(edits, message):
    with pytest.raises(CheckFailedError, match=message):
        apply_edits({"src/a.py": "x = 1\nx = 2\n", "src/b.py": None}, edits)


def test_review_needs_accept_and_every_score_at_least_two():
    from ukemi.domain.change_request import check_review

    scores = {"R1": 3, "R2": 2, "R3": 3, "R4": 2, "R5": 3, "R6": 3}
    check_review(scores, "accept")
    with pytest.raises(CheckFailedError, match="low scores: R2"):
        check_review({**scores, "R2": 1}, "accept")
    with pytest.raises(CheckFailedError, match="rejected"):
        check_review(scores, "reject")
