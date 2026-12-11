"""``exercice-<login>.sh``: the one file a participant receives, run by real shells and git."""

from __future__ import annotations

import shutil
import subprocess
from datetime import UTC, datetime

import pytest

from tests.integration.test_drill import EXERCISE, SALT, drill  # noqa: F401 (the fixture)
from ukemi.application.drill import embed_payload
from ukemi.application.drill_answer import read_answer
from ukemi.domain.models import VerdictOutcome

pytestmark = pytest.mark.git
SHELLS = [
    pytest.param(shell, marks=pytest.mark.skipif(not shutil.which(shell[0]), reason="no shell"))
    for shell in (["sh"], ["dash"], ["bash", "--posix"])
]
SURVEY = "38\n4\no\nn\n"  # minutes, clarity, another one, assistant; then the comment


@pytest.fixture(params=SHELLS, ids=" ".join)
def shell(request):
    return request.param


@pytest.fixture
def received(drill, tmp_path):  # noqa: F811 (the fixture of test_drill)
    """Make a participant's file as `drill send` does, and copy it to their machine."""
    use_case, _, clock = drill
    clock.value = datetime.now(UTC)  # the script reads real clocks: git's reflog and date

    def make(login):
        made = use_case.exercise_script(EXERCISE, login, tmp_path / "envoyer")
        home = tmp_path / login
        home.mkdir()
        shutil.copy(made, home)
        return home

    return make


def run(shell, home, *args, answers=""):
    name = f"exercice-{home.name}.sh"
    return subprocess.run(
        [*shell, name, *args], cwd=home, input=answers, capture_output=True, text=True, check=False
    )


def answer_of(home):
    return read_answer((home / f"{home.name}-reponse.zip").read_bytes())


def write_code(home, value):
    (home / "exercice/src/pkg/mod.py").write_text(f"def f():\n    return {value}\n")


def test_the_bundle_after_the_script_comes_back_byte_for_byte(tmp_path):
    header = "#!/bin/sh\nPAYLOAD=@@PAYLOAD_OFFSET@@\nexit 0\n"
    payload = bytes(range(256)) * 8
    script = tmp_path / "x.sh"
    script.write_bytes(embed_payload(header, payload))
    offset = script.read_text(errors="replace").splitlines()[1].split("=")[1].strip()
    out = subprocess.run(["tail", "-c", f"+{offset}", str(script)], capture_output=True, check=True)
    assert out.stdout == payload


def test_a_participant_starts_hands_in_then_sends_the_survey(drill, received, shell):  # noqa: F811
    use_case, keys, _ = drill
    home = received("carol")
    later = run(shell, home, answers="n\n")
    assert "D'accord. Relance « sh exercice-carol.sh »" in later.stdout
    assert not (home / "exercice").exists()

    started = run(shell, home, answers="o\n")
    assert started.returncode == 0, started.stderr
    assert "45 minutes, sans aucun assistant IA" in started.stdout
    assert "C'est parti : chrono démarré à" in started.stdout
    assert "f should return 2" in started.stdout  # the exercise page, ticket included
    assert "sh exercice-carol.sh rendre" in started.stdout
    again = run(shell, home, answers="o\n")
    assert "Tu as déjà commencé cet exercice" in again.stdout  # never a second clone

    write_code(home, 2)
    first = run(shell, home, "rendre", answers="n\n")
    assert first.returncode == 0, first.stderr
    assert "C'est ta tentative 1 sur 2." in first.stdout
    assert "Envoie ce fichier à l'organisateur, et rien d'autre." in first.stdout
    sent = answer_of(home)
    assert (sent.last, sent.survey) == (False, None)
    handed = use_case.hand_in(EXERCISE, sent, keys.secret, SALT, "a" * 64)
    assert handed.judged
    assert handed.record is not None
    assert handed.record.outcome is VerdictOutcome.PASSED

    survey = run(shell, home, "rendre", answers=SURVEY + 'dit "ok" \\ fin\n')
    assert "Ton code n'a pas changé depuis ton dernier rendu" in survey.stdout
    assert "Merci ! L'exercice est terminé pour toi." in survey.stdout
    last = answer_of(home)
    assert last.last
    assert last.survey is not None
    assert (last.survey.minutes, last.survey.comment) == (38, 'dit "ok" \\ fin')
    same = use_case.hand_in(EXERCISE, last, keys.secret, SALT, "b" * 64)
    assert not same.judged  # the same code is not judged twice
    assert same.record == handed.record
    (carol,) = use_case.timelines(EXERCISE, SALT)
    assert carol.survey == last.survey
    assert use_case.judged_answers(EXERCISE) == {"a" * 64, "b" * 64}


def test_giving_up_sends_the_survey_alone(drill, received, shell):  # noqa: F811
    use_case, keys, _ = drill
    home = received("dave")
    run(shell, home, answers="o\n")
    kept = run(shell, home, "rendre", answers="n\n")
    assert "Tu n'as rien modifié dans src/." in kept.stdout
    assert not (home / "dave-reponse.zip").exists()
    gave_up = run(shell, home, "rendre", answers="o\n" + SURVEY + "\n")
    assert gave_up.returncode == 0, gave_up.stderr
    answer = answer_of(home)
    assert (answer.abandoned, answer.patch) == (True, "")
    handed = use_case.hand_in(EXERCISE, answer, keys.secret, SALT, "c" * 64)
    assert (handed.judged, handed.record) == (False, None)
    (dave,) = use_case.timelines(EXERCISE, SALT)
    assert dave.abandoned


def test_the_last_attempt_allowed_needs_no_question(drill, received, shell):  # noqa: F811
    use_case, keys, _ = drill
    home = received("erin")
    run(shell, home, answers="o\n")
    write_code(home, 3)
    run(shell, home, "rendre", answers="n\n")
    use_case.hand_in(EXERCISE, answer_of(home), keys.secret, SALT, "d" * 64)
    write_code(home, 2)
    second = run(shell, home, "rendre", answers=SURVEY + "\n")
    assert "C'est ta tentative 2 sur 2, la dernière." in second.stdout
    assert "Est-ce ta dernière tentative" not in second.stdout
    last = answer_of(home)
    handed = use_case.hand_in(EXERCISE, last, keys.secret, SALT, "e" * 64)
    assert handed.record is not None
    assert (handed.record.attempt, handed.record.outcome) == (2, VerdictOutcome.PASSED)
    assert handed.attempts_left == 0


def test_without_an_answer_nothing_is_done(drill, received, shell):  # noqa: F811
    home = received("finn")
    silent = run(shell, home)
    assert silent.returncode == 1
    assert "Pas de réponse : rien n'est fait." in silent.stdout
    assert not (home / "exercice").exists()
    early = run(shell, home, "rendre")
    assert "Tu n'as pas encore commencé" in early.stdout
