import pytest

from ukemi.domain.diffs import unified_diff
from ukemi.domain.privacy import pseudonym
from ukemi.domain.publication import removed_from_copy

SALT = bytes(range(32))


def test_pseudonym_is_stable_case_insensitive_and_salted():
    value = pseudonym(SALT, "Octocat")
    assert value == pseudonym(SALT, "octocat")
    assert value.startswith("hmac:")
    assert len(value) == len("hmac:") + 16
    assert value != pseudonym(bytes(32), "octocat")


@pytest.mark.parametrize(("salt", "login"), [(b"short", "a"), (SALT, "")])
def test_pseudonym_rejects_weak_input(salt, login):
    with pytest.raises(ValueError):
        pseudonym(salt, login)


@pytest.mark.parametrize(
    "path",
    [
        ".github/workflows/ci.yml",
        ".gitlab-ci.yml",
        ".circleci/config.yml",
        "Jenkinsfile",
        "azure-pipelines.yml",
        ".env",
        ".env.production",
        "certs/server.pem",
        "keys/deploy.key",
        "id_rsa",
        "id_rsa.pub",
        ".ukemi.yml",
        "src/legacy/old.py",
    ],
)
def test_removed_from_copy(path):
    assert removed_from_copy(path, ("src/legacy/**",))


@pytest.mark.parametrize("path", ["src/app.py", "tests/test_app.py", "README.md", "docs/env.md"])
def test_kept_in_copy(path):
    assert not removed_from_copy(path, ("src/legacy/**",))


def test_unified_diff_headers_and_no_newline_marker():
    diff = unified_diff("a.py", "x = 1\n", "x = 2")
    assert diff.startswith("diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n")
    assert "\\ No newline at end of file" in diff
    assert unified_diff("a.py", "same", "same") == ""
