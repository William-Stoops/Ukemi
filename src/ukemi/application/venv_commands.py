"""The project's commands as a drill participant runs them, in the env the exercise script made.

``exercice-<login>.sh`` installs the project in ``exercice/.venv`` before the clock starts, so
that the visible tests run at once; these turn the configuration's commands into the ones
that use that env.
"""

from __future__ import annotations

import shlex


def install_line(install: str) -> str:
    """The project's install command as the exercise script runs it, in its virtual env.

    ``pip ...`` runs as the env's ``python -m pip``; anything else runs with the env's
    ``bin`` first on ``PATH``. Every argument is quoted for sh.
    """
    argv = shlex.split(install)
    if argv[:1] == ["pip"]:
        return '"$VENV_PY" -m pip ' + shlex.join(argv[1:])
    if argv[1:3] == ["-m", "pip"] and argv[0] in {"python", "python3"}:
        return '"$VENV_PY" -m pip ' + shlex.join(argv[3:])
    return 'PATH="$VENV_BIN:$PATH" ' + shlex.join(argv)


def visible_tests_hint(test_command: str) -> str:
    """How a participant runs the visible tests with the env the script installed."""
    argv = shlex.split(test_command)
    if argv[:1] == ["pytest"]:
        return shlex.join([".venv/bin/python", "-m", "pytest", *argv[1:]])
    if argv[:3] == ["python", "-m", "pytest"]:
        return shlex.join([".venv/bin/python", *argv[1:]])
    return test_command
