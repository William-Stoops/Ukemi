import pytest

from ukemi.domain.models import ChangedPath, ChangeStatus
from ukemi.domain.submission import (
    SubmissionPolicy,
    classify_changes,
    new_suspicions,
    suspicious_constructs,
)

POLICY = SubmissionPolicy(sources=("src",), test_paths=("tests",))


def change(path, status=ChangeStatus.MODIFIED, mode="100644"):
    return ChangedPath(path, status, mode)


def test_source_changes_are_allowed():
    decision = classify_changes(
        [
            change("src/p/a.py"),
            change("src/p/new.py", ChangeStatus.ADDED),
            change("src/p/old.py", ChangeStatus.DELETED, "000000"),
        ],
        POLICY,
    )
    assert [c.path for c in decision.allowed] == ["src/p/a.py", "src/p/new.py", "src/p/old.py"]
    assert decision.forbidden == ()


@pytest.mark.parametrize(
    ("path", "reason"),
    [
        ("tests/test_a.py", "test_file"),
        ("tests/_ukemi/test_h.py", "protected_directory"),
        ("src/conftest.py", "test_configuration"),
        ("conftest.py", "test_configuration"),
        ("pyproject.toml", "test_configuration"),
        ("src/pytest.ini", "test_configuration"),
        ("setup.cfg", "test_configuration"),
        ("tox.ini", "test_configuration"),
        ("requirements-dev.txt", "test_configuration"),
        ("src/sitecustomize.py", "test_configuration"),
        ("src/usercustomize.py", "test_configuration"),
        ("src/evil.pth", "path_configuration"),
        (".github/workflows/x.yml", "protected_directory"),
        (".ukemi/exercise.json", "protected_directory"),
        ("src/p/test_hack.py", "test_file"),
        ("docs/index.md", "outside_sources"),
        ("src/../tests/x.py", "unsafe_path"),
    ],
)
def test_forbidden_paths(path, reason):
    assert classify_changes([change(path)], POLICY).forbidden == ((path, reason),)


def test_tests_inside_custom_test_paths_are_forbidden():
    policy = SubmissionPolicy(sources=("src",), test_paths=("src/p/checks",))
    assert classify_changes([change("src/p/checks/helpers.py")], policy).forbidden


def test_symlinks_and_submodules_are_forbidden():
    decision = classify_changes(
        [change("src/link.py", mode="120000"), change("src/sub", mode="160000")], POLICY
    )
    assert {reason for _, reason in decision.forbidden} == {"not_a_regular_file"}


@pytest.mark.parametrize(
    ("source", "finding"),
    [
        ("import pytest\n", "imports_test_framework"),
        ("from _pytest import outcomes\n", "imports_test_framework"),
        ("from unittest import mock\n", "imports_test_framework"),
        ("import unittest.mock as m\n", "imports_test_framework"),
        ("importlib.import_module('pytest')\n", "imports_test_framework"),
        ("__import__('_pytest.runner')\n", "imports_test_framework"),
        ("import sys\nsys.modules['x'] = None\n", "assigns_sys_modules"),
        ("import builtins\nbuiltins.open = None\n", "patches_builtins"),
        ("setattr(builtins, 'len', f)\n", "patches_builtins"),
        ("import os\nos._exit(0)\n", "calls_os_exit"),
        ("import atexit\natexit.register(f)\n", "calls_atexit_register"),
        ("import sys\nsys.settrace(f)\n", "calls_sys_settrace"),
        ("import sys\nsys.setprofile(f)\n", "calls_sys_setprofile"),
        ("import sys\nsys._getframe(1)\n", "calls_sys_getframe"),
        ("open('tests/test_a.py').read()\n", "references_test_files"),
        ("open('conftest.py')\n", "references_test_files"),
    ],
)
def test_suspicious_constructs(source, finding):
    assert finding in suspicious_constructs(source, ("tests",))


def test_plain_code_is_not_suspicious():
    assert not suspicious_constructs(
        "import os\n\ndef f(x):\n    return os.path.join(x, 'a')\n", ("tests",)
    )


def test_unparseable_code_is_not_suspicious():
    assert not suspicious_constructs("def (:", ("tests",))


def test_only_new_suspicions_count():
    before = "import pytest\n\ndef plugin():\n    return pytest\n"
    assert new_suspicions(before, before + "\nX = 1\n", ("tests",)) == ()
    assert new_suspicions(before, before + "import pytest as again\n", ("tests",)) == (
        "imports_test_framework",
    )
    assert new_suspicions(None, "import os\nos._exit(1)\n", ("tests",)) == ("calls_os_exit",)
