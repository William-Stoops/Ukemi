import pytest
from hypothesis import given
from hypothesis import strategies as st

from ukemi.domain.paths import (
    UnsafePathError,
    glob_to_regex,
    is_within,
    matches,
    matches_any,
    normalize_relative,
    validate_glob,
)


@pytest.mark.parametrize(
    ("pattern", "path", "expected"),
    [
        ("src/legacy/**", "src/legacy/a.py", True),
        ("src/legacy/**", "src/legacy/deep/b.py", True),
        ("src/legacy/**", "src/legacy_x/a.py", False),
        ("**/migrations/**", "src/app/migrations/0001.py", True),
        ("**/migrations/**", "migrations/0001.py", True),
        ("src/*.py", "src/a.py", True),
        ("src/*.py", "src/sub/a.py", False),
        ("src/?.py", "src/a.py", True),
        ("src/[ab].py", "src/b.py", True),
        ("src/[!ab].py", "src/b.py", False),
        ("src/payments/**", "src/payments", False),
    ],
)
def test_glob_matching(pattern, path, expected):
    assert matches(path, pattern) is expected


def test_matches_any():
    assert matches_any("a/b.py", ("x/**", "a/*.py"))
    assert not matches_any("a/b.py", ())


def test_unterminated_class_is_rejected():
    with pytest.raises(ValueError, match="unterminated"):
        glob_to_regex("src/[ab")


def test_validate_glob_returns_pattern():
    assert validate_glob("src/**") == "src/**"


@pytest.mark.parametrize(
    "bad", ["", "/etc/passwd", "../x", "a/../../x", "a\\b", "a\x00b", ".", ".."]
)
def test_normalize_rejects_unsafe_paths(bad):
    with pytest.raises(UnsafePathError):
        normalize_relative(bad)


def test_normalize_cleans_safe_paths():
    assert normalize_relative("./src//a/./b.py") == "src/a/b.py"


def test_is_within():
    assert is_within("src/a.py", "src")
    assert is_within("src", "src")
    assert not is_within("srcx/a.py", "src")
    assert is_within("anything", ".")


segment = st.text(alphabet=st.sampled_from(list("ab.-_/")), min_size=1, max_size=12)


@given(st.lists(st.sampled_from(["a", "b", "..", ".", "c.py", ""]), min_size=1, max_size=8))
def test_normalized_paths_never_escape_the_root(parts):
    path = "/".join(parts)
    try:
        clean = normalize_relative(path)
    except UnsafePathError:
        return
    assert not clean.startswith(("/", "../"))
    assert clean not in {".", ".."}
    assert ".." not in clean.split("/")
