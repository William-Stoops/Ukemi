"""What never leaves the product repository when an exercise is published (spec 7.4, step 3)."""

from __future__ import annotations

from typing import Final

from ukemi.domain.paths import is_within, matches_any

_CI_DIRS: Final = (".github", ".circleci", ".gitlab")
_CI_FILES: Final = frozenset(
    {
        ".gitlab-ci.yml",
        "Jenkinsfile",
        "azure-pipelines.yml",
        ".travis.yml",
        "bitbucket-pipelines.yml",
    }
)
_SECRET_SUFFIXES: Final = (".pem", ".key", ".p12", ".pfx")
_TOOL_FILES: Final = frozenset({".ukemi.yml"})


def removed_from_copy(path: str, exclude: tuple[str, ...]) -> bool:
    """Tell whether a product file is left out of the exercise copy.

    Removed: CI configuration (``.github/``, ``.gitlab-ci.yml``, ``.circleci/``,
    ``Jenkinsfile``, ``azure-pipelines.yml`` and similar), ``.env*`` files, private keys and
    certificates (``*.pem``, ``*.key``, ``id_rsa*``...), the Ukemi configuration, and every path
    matching ``exclude``.

    Args:
        path: Repository-relative POSIX path.
        exclude: Configured exclusion globs.
    """
    name = path.rsplit("/", 1)[-1]
    return (
        any(is_within(path, directory) for directory in _CI_DIRS)
        or name in _CI_FILES
        or name in _TOOL_FILES
        or name.startswith((".env", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519"))
        or name.endswith(_SECRET_SUFFIXES)
        or matches_any(path, exclude)
    )
