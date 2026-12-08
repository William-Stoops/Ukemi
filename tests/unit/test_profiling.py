from datetime import UTC, datetime, timedelta

from ukemi.domain import profiling
from ukemi.domain.models import CommitRecord


def test_count_code_lines_skips_blanks_and_comments():
    source = (
        '"""Doc."""\n\n# comment\nx = 1  # trailing\n\ndef f():\n    return (1 +\n            2)\n'
    )
    assert profiling.count_code_lines(source) == 5


def test_count_code_lines_survives_broken_source():
    assert profiling.count_code_lines("def f(:\n  x = '\n# c\n") == 2


def test_is_test_file():
    assert profiling.is_test_file("tests/helpers.py", ("tests",))
    assert profiling.is_test_file("src/pkg/test_x.py", ("tests",))
    assert profiling.is_test_file("src/pkg/x_test.py", ("tests",))
    assert profiling.is_test_file("src/conftest.py", ("tests",))
    assert not profiling.is_test_file("src/pkg/testing.py", ("tests",))


def test_candidate_modules_filters():
    files = [
        ("src/p/__init__.py", 3),
        ("src/p/big_init/__init__.py", 40),
        ("src/p/a.py", 50),
        ("src/p/test_a.py", 50),
        ("src/p/legacy.py", 50),
    ]
    assert profiling.candidate_modules(files, ("tests",), ["src/p/legacy.py"]) == (
        "src/p/a.py",
        "src/p/big_init/__init__.py",
    )


def test_module_name_src_layout_and_package():
    assert profiling.module_name("src/p/a.py", ("src",)) == profiling.ModuleName("p.a", False)
    assert profiling.module_name("src/p/__init__.py", ("src",)) == profiling.ModuleName("p", True)
    assert profiling.module_name("other/a.py", ("src",)) is None
    assert profiling.module_name("p/a.py", (".",)) == profiling.ModuleName("p.a", False)
    assert profiling.module_name("src/p/bad-name.py", ("src",)) is None


def test_imported_names_resolves_relative_imports():
    source = "import os\nfrom . import b\nfrom .c import d\nfrom ..e import f\nfrom x import *\n"
    names = profiling.imported_names(source, profiling.ModuleName("p.sub.a", False))
    assert {"os", "p.sub", "p.sub.b", "p.sub.c", "p.sub.c.d", "p.e", "p.e.f", "x"} <= names


def test_imported_names_of_broken_source_is_empty():
    assert profiling.imported_names("def (", profiling.ModuleName("a", False)) == frozenset()


def test_fan_in_counts_distinct_importers():
    imports = {
        "p.a": frozenset({"p.b", "p.b.func", "os"}),
        "p.b": frozenset({"p.b"}),
        "p.c": frozenset({"p", "p.b"}),
        "p": frozenset(),
    }
    assert profiling.fan_in(imports) == {"p.a": 0, "p.b": 2, "p.c": 0, "p": 1}


NOW = datetime(2026, 12, 14, tzinfo=UTC)


def _commit(days_ago, co_authors=(), paths=("a.py",)):
    return CommitRecord("x" * 40, NOW - timedelta(days=days_ago), tuple(co_authors), tuple(paths))


def test_churn_counts_commits_in_90_days():
    history = [_commit(1), _commit(89), _commit(91), _commit(2, paths=("b.py",))]
    assert profiling.churn(history, ["a.py", "b.py", "c.py"], NOW) == {
        "a.py": 2,
        "b.py": 1,
        "c.py": 0,
    }


def test_human_touch_ignores_agent_commits_and_old_commits():
    history = [
        _commit(1, co_authors=("Claude <noreply@anthropic.com>",), paths=("a.py",)),
        _commit(40, paths=("a.py",)),
        _commit(5, paths=("b.py",)),
    ]
    touched = profiling.human_touched(history, ["a.py", "b.py"], NOW, ("Claude",))
    assert touched == {"a.py": False, "b.py": True}


def test_is_agent_commit_is_case_insensitive():
    assert profiling.is_agent_commit(("copilot <x@y>",), ("Copilot",))
    assert not profiling.is_agent_commit(("Ada <ada@example.com>",), ("Copilot",))


def test_agent_share():
    assert profiling.agent_share(("a", "b", "a", "c"), frozenset({"a"})) == 0.5
    assert profiling.agent_share((), frozenset({"a"})) == 0.0


def test_covering_tests_and_lines_use_only_usable_tests():
    contexts = {3: frozenset({"t1", "flaky"}), 4: frozenset({"flaky"}), 9: frozenset({"t2"})}
    usable = frozenset({"t1", "t2"})
    assert profiling.covering_tests(contexts, usable) == {"t1", "t2"}
    assert profiling.covered_lines(contexts, usable) == {3, 9}
