"""The project's commands as the exercise script runs them, in exercice/.venv."""

import pytest

from ukemi.application.venv_commands import install_line, visible_tests_hint


@pytest.mark.parametrize(
    ("install", "line"),
    [
        ('pip install -e ".[test]"', "\"$VENV_PY\" -m pip install -e '.[test]'"),
        (
            "python -m pip install -r requirements.txt",
            '"$VENV_PY" -m pip install -r requirements.txt',
        ),
        ("uv pip install .", 'PATH="$VENV_BIN:$PATH" uv pip install .'),
    ],
)
def test_pip_runs_from_the_env_and_anything_else_with_it_first_on_path(install, line):
    assert install_line(install) == line


def test_the_visible_tests_run_with_the_env_s_python():
    assert visible_tests_hint("pytest -q") == ".venv/bin/python -m pytest -q"
    assert visible_tests_hint("python -m pytest -x tests") == ".venv/bin/python -m pytest -x tests"
    assert visible_tests_hint("tox -e py") == "tox -e py"
