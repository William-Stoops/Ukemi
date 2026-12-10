"""The answer a participant working from a bundle sends back: ``<login>-reponse.zip``.

The script sent with the bundle (``templates/drill_answer.sh.j2``) writes it with sh and git
only: ``fix.patch``, the diff of the sources against the branch the participant was given, and
``answer.json``, which exercise and participant it is for, when the bundle was cloned (read
from git's reflog) and when the answer was written. Ukemi judges that file as it is, so reading
it is a boundary: exactly two members, bounded sizes, a strict model.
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
_LIMITS: Final = {ANSWER_JSON: 4 * 1024, PATCH_FILE: 5 * 1024 * 1024}


def script_name(login: str) -> str:
    """The script that writes the answer of ``login``."""
    return f"{login}-rendu.sh"


def answer_name(login: str) -> str:
    """The file the script writes, and the organiser judges."""
    return f"{login}-reponse.zip"


class _AnswerJson(BaseModel):
    # The login pattern looks ahead, which pydantic's default regex engine does not support.
    model_config = ConfigDict(extra="forbid", frozen=True, regex_engine="python-re")

    version: Literal[1]
    exercise_id: str = Field(min_length=1, max_length=64)
    login: str = Field(pattern=LOGIN.pattern)
    opened_at: AwareDatetime
    submitted_at: AwareDatetime


@dataclass(frozen=True, slots=True)
class Answer:
    """What a participant handed in: the patch and the times their own clock gave."""

    exercise_id: str
    login: str
    patch: str
    opened_at: datetime
    submitted_at: datetime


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
    return Answer(meta.exercise_id, meta.login, patch, meta.opened_at, meta.submitted_at)
