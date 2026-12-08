import ast

import pytest

from ukemi.domain.nodeids import (
    TestIdError,
    TestLocation,
    docstrings_of_tests,
    group_by_file,
    humanize,
    ids_of_functions,
    junit_to_test_id,
    parse_test_id,
    remove_test_functions,
)


def test_parse_test_id():
    assert parse_test_id("tests/t.py::TestA::TestB::test_x[p-1]") == TestLocation(
        "tests/t.py", ("TestA", "TestB"), "test_x"
    )
    assert parse_test_id("tests/t.py::test_y") == TestLocation("tests/t.py", (), "test_y")


@pytest.mark.parametrize("bad", ["tests/t.py", "::test_x", "tests/t.py::", "t.py::::x"])
def test_parse_rejects_bad_ids(bad):
    with pytest.raises(TestIdError):
        parse_test_id(bad)


def test_ids_of_functions_include_every_parameter_set():
    ids = ["t.py::test_a[1]", "t.py::test_a[2]", "t.py::test_b", "garbage"]
    assert ids_of_functions(ids, frozenset({TestLocation("t.py", (), "test_a")})) == (
        "t.py::test_a[1]",
        "t.py::test_a[2]",
    )


def test_humanize():
    assert humanize("tests/t.py::test_refund_is_capped[eur]") == "refund is capped"
    assert humanize("tests/t.py::test_") == "behaviour"


SOURCE = '''import pytest


def helper():
    return 1


@pytest.mark.parametrize("x", [1, 2])
def test_a(x):
    """A is fine."""
    assert x


def test_b():
    assert helper()


class TestC:
    def test_c(self):
        assert True


class TestD:
    def test_d1(self):
        assert True

    def test_d2(self):
        assert True
'''


def test_remove_test_functions():
    out = remove_test_functions(
        SOURCE,
        [
            TestLocation("t.py", (), "test_a"),
            TestLocation("t.py", ("TestC",), "test_c"),
            TestLocation("t.py", ("TestD",), "test_d1"),
        ],
    )
    tree = ast.parse(out)
    names = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    assert names == {"helper", "test_b", "test_d2"}
    assert "parametrize" not in out
    assert "class TestC:\n    pass" in out


def test_remove_rejects_broken_source():
    with pytest.raises(TestIdError):
        remove_test_functions("def (:", [])


def test_docstrings_of_tests():
    assert docstrings_of_tests(SOURCE) == {((), "test_a"): "A is fine."}


def test_group_by_file():
    a = TestLocation("a.py", (), "t1")
    b = TestLocation("b.py", (), "t2")
    assert group_by_file([b, a, a]) == {"a.py": (a,), "b.py": (b,)}


@pytest.mark.parametrize(
    ("file", "classname", "name", "expected"),
    [
        ("tests/test_x.py", "tests.test_x", "test_a", "tests/test_x.py::test_a"),
        (
            "tests/test_x.py",
            "tests.test_x.TestA",
            "test_b[1.5]",
            "tests/test_x.py::TestA::test_b[1.5]",
        ),
        ("tests/v1.2/test_x.py", "tests.v1.2.test_x.TestA", "t", "tests/v1.2/test_x.py::TestA::t"),
        ("tests/test_x.py", "", "tests.test_x", "tests/test_x.py::tests.test_x"),
    ],
)
def test_junit_to_test_id(file, classname, name, expected):
    assert junit_to_test_id(file, classname, name) == expected
