"""The answer a participant working from a bundle sends back: ``<login>-reponse.zip``.

Two scripts write it with sh and git only: ``<login>-rendu.sh``, sent with a bundle
(``templates/drill_answer.sh.j2``, version 1), and ``exercice-<login>.sh``, which carries the
bundle itself (``templates/drill_exercise.sh.j2``, version 2). Either way it holds
``fix.patch``, the diff of the sources against the branch the participant was given, and
``answer.json``: which exercise and participant it is for, when the bundle was cloned (read
from git's reflog) and when the answer was written. Version 2 adds whether it is the last
attempt or an abandonment, and with either the end survey (spec 15.2, step 5, and the question
on assistants of the pre-registration). Version 3 adds ``base``, the commit the file sent
carried, so that an answer cannot be judged by a drill that did not send it (Q-33). Ukemi
judges that file as it is, so reading it is a boundary: exactly two members, bounded sizes, a
strict model.
"""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

from ukemi.application.start import LOGIN
from ukemi.domain.errors import ConfigError

if TYPE_CHECKING:
    from datetime import datetime

ANSWER_JSON: Final = "answer.json"
PATCH_FILE: Final = "fix.patch"
# Declared sizes are what zipfile lets a member decompress to, so these bound a zip bomb too.
_LIMITS: Final = {ANSWER_JSON: 8 * 1024, PATCH_FILE: 5 * 1024 * 1024}
COMMENT_CHARS: Final = 1_000
_NAMES_ITS_COMMIT: Final = 3  # the first version of answer.json with ``base``


def script_name(login: str) -> str:
    """The script that writes the answer of ``login``."""
    return f"{login}-rendu.sh"


def exercise_name(login: str) -> str:
    """The one file a participant receives: the exercise, its bundle and the hand-in."""
    return f"exercice-{login}.sh"


def answer_name(login: str) -> str:
    """The file the script writes, and the organiser judges."""
    return f"{login}-reponse.zip"


class _SurveyJson(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    minutes: int = Field(ge=0, le=10_000)
    clarity: int = Field(ge=1, le=5)
    again: bool
    assistant: bool
    comment: str  # cut to COMMENT_CHARS on reading: the script cannot cut text safely


class _AnswerJson(BaseModel):
    # The login pattern looks ahead, which pydantic's default regex engine does not support.
    model_config = ConfigDict(extra="forbid", frozen=True, regex_engine="python-re")

    version: Literal[1, 2, 3]
    exercise_id: str = Field(min_length=1, max_length=64)
    base: str | None = Field(default=None, pattern=r"^[0-9a-f]{40}([0-9a-f]{24})?$")
    login: str = Field(pattern=LOGIN.pattern)
    opened_at: AwareDatetime
    submitted_at: AwareDatetime
    last: bool = False
    abandoned: bool = False
    survey: _SurveyJson | None = None


@dataclass(frozen=True, slots=True)
class Survey:
    """The end survey: perceived minutes, clarity from 1 to 5, another one, assistants, comment."""

    minutes: int
    clarity: int
    again: bool
    assistant: bool
    comment: str


@dataclass(frozen=True, slots=True)
class Answer:
    """What a participant handed in: the patch and the times their own clock gave.

    ``last`` and ``abandoned`` come with the survey: the participant stops there, which is when
    the pre-registration counts the exercise as finished. ``base`` is the commit of the file
    they were sent, when their script names it.
    """

    exercise_id: str
    login: str
    patch: str
    opened_at: datetime
    submitted_at: datetime
    last: bool = False
    abandoned: bool = False
    survey: Survey | None = None
    base: str | None = None


def read_answer(data: bytes) -> Answer:
    """Read an answer file written by the bundle's script.

    Raises:
        ConfigError: Not a zip, other members than ``answer.json`` and ``fix.patch``, a
            member too large, an invalid ``answer.json`` or a patch that is not UTF-8.
    """
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as err:
        raise ConfigError("the answer is not a zip file") from err
    with archive:
        infos = archive.infolist()
        names = sorted(info.filename for info in infos)
        if names != sorted(_LIMITS):
            held = ", ".join(names) or "nothing"
            raise ConfigError(f"an answer holds answer.json and fix.patch only, this one {held}")
        for info in infos:
            if info.file_size > _LIMITS[info.filename]:
                raise ConfigError(f"{info.filename} is too large for an answer")
        raw = {name: archive.read(name) for name in _LIMITS}
    try:
        meta = _AnswerJson.model_validate_json(raw[ANSWER_JSON])
        patch = raw[PATCH_FILE].decode("utf-8")
    except ValidationError as err:
        raise ConfigError(f"answer.json is invalid: {err.error_count()} errors") from err
    except UnicodeDecodeError as err:
        raise ConfigError("fix.patch is not UTF-8 text") from err
    _check_consistent(meta, patch)
    survey = None
    if meta.survey is not None:
        fields = meta.survey.model_dump()
        survey = Survey(**(fields | {"comment": fields["comment"][:COMMENT_CHARS]}))
    return Answer(
        meta.exercise_id,
        meta.login,
        patch,
        meta.opened_at,
        meta.submitted_at,
        last=meta.last or meta.abandoned,
        abandoned=meta.abandoned,
        survey=survey,
        base=meta.base,
    )


def _check_consistent(meta: _AnswerJson, patch: str) -> None:
    if (meta.version == _NAMES_ITS_COMMIT) != (meta.base is not None):
        raise ConfigError("answer.json: version 3, and only it, names the commit it was sent")
    if (meta.last or meta.abandoned) != (meta.survey is not None):
        raise ConfigError("answer.json: a survey comes with the last attempt, and only then")
    if meta.abandoned != (not patch.strip()):
        raise ConfigError("answer.json: only an abandonment comes without a patch")
