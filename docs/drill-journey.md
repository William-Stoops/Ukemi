# The drill journey, end to end

The first real trial worked technically, but nobody could follow it: three files per
participant, folders `send/`, `inbox/`, `forge/`, and git commands to type. This page is the
journey that replaces it, written before the code, with the exact text each person sees. The
texts for participants are in French for the pilot; the rest of Ukemi stays in English.

The old journey (`ukemi try --drill`, `ukemi drill start --bundle`, `ukemi drill submit`) keeps
working, unchanged.

## What each person handles

| Who | Files they see | Commands they type |
|---|---|---|
| Participant | `exercice-<login>.sh`, then the folder `exercice/` it makes, then `<login>-reponse.zip` | `sh exercice-<login>.sh`, `sh exercice-<login>.sh rendre` |
| Organiser | `<drill>/envoyer/` (one file per participant) and `<drill>/recu/` | `ukemi init`, `ukemi drill new`, `ukemi drill judge`, and `ukemi drill status` to follow |

Everything else (the forge, the seal key, the reports, the journal) lives in `<drill>/.ukemi/`,
which is hidden.

## Organiser

### Once per repository

```
ukemi init ~/boltons
```

### Make the exercise and the participants' files

```
ukemi drill new ~/boltons --difficulty medium --for alice,bob --out drill-boltons
```

It generates one medium exercise, checks its reference change, then writes `envoyer/exercice-alice.sh`
and `envoyer/exercice-bob.sh`, and an empty `recu/`. For each participant it prints a message
to send with the file, in French; the organiser adds the greeting:

```
──── à envoyer à alice, avec envoyer/exercice-alice.sh ────
Voici ton exercice Ukemi, en pièce jointe.
Quand tu as 45 minutes devant toi, ouvre un terminal dans le dossier du fichier et lance :

    sh exercice-alice.sh

Tout se passe ensuite dans le terminal. Il te faut git et Python.
────
```

With `--difficulty`, a draw whose reference change has another size is not kept, and another
is made, up to `--max-draws` (3 by default, each within `ai.budget_eur`). Each draw prints its
outcome and AI cost, then the total:

```
draw 1 of 3: easy, not medium (EUR 0.0312)
draw 2 of 3: medium exercise 2026-W51-a1b2c3 (EUR 0.0451)
AI cost of the 2 draws: EUR 0.0763
```

When no draw fits, nothing is kept and the command exits with code 1; the last run report is in
`.ukemi/run-report.json`.

A second exercise is generated in advance (protocol rule 2) but its file is made when it is
sent, because the time the bundle is made starts the 7 days of H3:

```
ukemi drill new ~/boltons --difficulty medium --out drill-boltons-2   # in advance: generates only
ukemi drill send drill-boltons-2 --difficulty medium --for alice      # when alice's survey arrives
```

### Judge what comes back

The organiser saves each `<login>-reponse.zip` received in `recu/`, under any name, then:

```
ukemi drill judge drill-boltons
```

Each answer is judged once, in the order the participants handed them in. For each one, a
message ready to copy to the participant, in French. Examples:

```
──── à envoyer à alice (alice-reponse.zip) ────
Ton rendu 1 sur 2 : réussi. 4 tests cachés sur 4 passent, aucune régression.
Durée : 39 min 12 s entre ton début et ton rendu, dans les 45 minutes.
Pour terminer, relance « sh exercice-alice.sh rendre » sans rien changer : tes réponses au
questionnaire partiront, sans nouveau jugement.
────
```

```
──── à envoyer à bob (bob-reponse.zip) ────
Ton rendu 1 sur 2 : échoué. 1 test caché sur 4 passe, aucune régression.
Durée : 44 min 03 s entre ton début et ton rendu, dans les 45 minutes.
Il te reste 1 tentative : corrige, puis relance « sh exercice-bob.sh rendre ».
────
```

The last line depends on the case:

| Case | Last line |
|---|---|
| Not the last attempt, passed | Pour terminer, relance « sh exercice-<login>.sh rendre » sans rien changer : tes réponses au questionnaire partiront, sans nouveau jugement. |
| Not the last attempt, not passed | Il te reste 1 tentative (2 tentatives...) : corrige, puis relance « sh exercice-<login>.sh rendre ». |
| Last attempt, survey received | Merci pour tes réponses : l'exercice est terminé. |
| Same code as the attempt before, survey received | Tes réponses au questionnaire sont bien reçues, ton verdict ne change pas. L'exercice est terminé. |
| Gave up, survey received | Abandon bien reçu, merci pour tes réponses : l'exercice est terminé. |

After the messages, the organiser is told who has finished: "alice has finished: send their
second exercise (rule 2)".

### Follow the drill

```
ukemi drill status drill-boltons
```

For each participant: when their file was made, each verdict with its time by their clock,
whether the survey came back and what it says about assistants, and the passes rule 5 excludes
from H2 (no survey).

## Participant

They receive `exercice-alice.sh` and the message above. Nothing else.

### `sh exercice-alice.sh`

The script states the rule, then makes `exercice/` from the bundle it carries, without the
exercise page, and installs the project in `exercice/.venv` with the configuration's install
command, before the clock starts: the time to install is not the participant's.

```
Exercice Ukemi pour alice : 45 minutes, sans aucun assistant IA (ni chat, ni agent, ni complétion dans l'éditeur).
Le chrono démarre quand tu réponds oui à « Prêt ? » ; rien n'est noté, c'est l'exercice qu'on teste, pas toi.

Installation du projet dans exercice/.venv, une minute ou deux. Le chrono ne tourne pas encore.
Installation terminée.

Avant de commencer, coupe l'autocomplétion IA de ton éditeur.
Prêt ? [o/N]
```

When the Python found is not the project's version, a line says so before the install:
"Attention : le projet est prévu pour Python 3.12, et tu as Python 3.11. On essaie quand même."
When the install fails, the clock does not start, and the script stops:

```
L'installation a échoué ; le détail est dans exercice/.git/ukemi-installation.log.
Le chrono n'a pas démarré. Corrige le problème (Python, réseau), puis relance « sh exercice-alice.sh », ou préviens l'organisateur.
```

On "non":

```
D'accord. Relance « sh exercice-alice.sh » quand tu as 45 minutes devant toi ; l'installation est faite.
```

On "oui", the clock starts: the script writes the start in git (`refs/ukemi/start`, whose
reflog keeps the time, the `opened_at` of the answer), then puts the exercise page in
`exercice/`, prints it, and opens the folder in the first editor it finds (VS Code, VSCodium,
Sublime Text, Zed, PyCharm):

```
C'est parti : chrono démarré à 14:02.

<the exercise page: the ticket, the rules, how to hand in>

Ton code est dans le dossier exercice/, ouvert dans code.
Pour lancer les tests visibles, depuis exercice/ : .venv/bin/python -m pytest -q
Quand tu as fini, ou au bout de 45 minutes, lance depuis ce dossier :

    sh exercice-alice.sh rendre
```

When no editor is found, the line reads "Ton code est dans le dossier exercice/ : ouvre-le dans
ton éditeur."

Run again after starting, it never starts a second time:

```
Tu as déjà commencé cet exercice (chrono démarré à 14:02) : ton code est dans exercice/.
Pour rendre : sh exercice-alice.sh rendre
```

### `sh exercice-alice.sh rendre`

Before the first start:

```
Tu n'as pas encore commencé : lance d'abord « sh exercice-alice.sh ».
```

Changes outside the sources are left out, and said:

```
Ces fichiers ne partent pas, seul src/ est jugé :
  tests/test_cache.py
```

Then the last-attempt question:

```
C'est ta tentative 1 sur 2.
Est-ce ta dernière tentative ? Réponds o si tu t'arrêtes là, réussi ou non ; n si tu veux pouvoir réessayer après le verdict ; a pour abandonner sans rendre ton code. [o/n/a]
```

At the last attempt allowed, the script says so instead of asking:

```
C'est ta tentative 2 sur 2, la dernière.
```

When the code is the same as at the last hand-in (after a pass, as the verdict message asks),
it sends the survey alone:

```
Ton code n'a pas changé depuis ton dernier rendu : seules tes réponses au questionnaire partiront.
```

When nothing changed under the sources, it offers to give up instead:

```
Tu n'as rien modifié dans src/.
Veux-tu abandonner l'exercice ? Seules tes réponses au questionnaire partiront. [o/N]
```

On "non": "D'accord, rien n'est envoyé. Relance cette commande quand tu auras modifié le code."

At the last attempt, or when giving up, the end survey (spec 15.2, step 5, and the question on
assistants of the pre-registration):

```
Quelques questions pour finir :
1. Combien de minutes penses-tu y avoir passé ?
2. Le ticket était-il clair ? De 1 (pas du tout) à 5 (tout à fait) :
3. Ferais-tu un autre exercice comme celui-ci la semaine prochaine ? [o/n]
4. As-tu utilisé un assistant IA, un chat ou une complétion pendant l'exercice ? Un oui écarte seulement cet exercice de la mesure. [o/n]
5. Un commentaire ? (une ligne, Entrée pour passer)
```

Then:

```
C'est prêt : alice-reponse.zip (rendu à 14:41, 39 min après ton début).
Envoie ce fichier à l'organisateur, et rien d'autre.
```

followed, when it was not the last attempt, by "Tu recevras le verdict. S'il n'est pas
« réussi », corrige puis relance « sh exercice-alice.sh rendre ».", and otherwise by "Merci,
l'exercice est terminé pour toi."

The answer file holds `fix.patch` (the sources only), and `answer.json`: the exercise, the
commit of the file received (a drill judges only answers from the files it sent), the
login, when the clock started (read from the reflog of `refs/ukemi/start`), when the answer was written, whether
it is the last attempt or an abandonment, and the survey.

## Check against the pre-registration

The pre-registration of drills without an assistant defines when a first exercise is finished
(added on 11 December 2026). The journey follows it; nothing in it is changed.

| The pre-registration says | The journey |
|---|---|
| Finished when the participant sends back the survey, whether they passed, used all their attempts or gave up | Used all attempts: the survey goes with the last attempt. Gave up: the survey goes alone. Passed before saying "last": the verdict message asks for `rendre` again with the code unchanged, which the script sees, so the survey goes without a new judgment. |
| The survey of spec 15.2, step 5, and the question on assistants | The five questions above: perceived time, clarity from 1 to 5, another one next week, assistants, free comment. |
| The second exercise is sent when the survey arrives; the time its bundle was made is authoritative for H3 | `ukemi drill send` makes the second file when it is sent, not when the exercise is generated in advance, so the bundle's time is the sending's. |
| Rule 3: each answer judged the day it arrives | `ukemi drill judge` judges everything in `recu/` at once. |
| Rule 4: at the end of 16 December, a second exercise for anyone without a survey | `ukemi drill status` lists who has not sent the survey. |
| Rule 5: a pass without its survey is excluded from H2 | `ukemi drill status` reports those passes. |

Two limits remain, both of the measure, not of the definition:

- **The time is declared** (already recorded in the pre-registration): the start (the yes to
  "Prêt ?") and the hand-in are timed by the participant's machine. Deleting `exercice/` and
  starting again resets it; the script refuses to start twice in the same folder, nothing more.
- **H3 counts a start, and a start is known only when something comes back.** The start time
  travels in the answer file. A participant who starts a second exercise and sends nothing back
  cannot be seen to have started. `rendre` therefore offers to give up even with the code
  changed (`a`), so that such a participant, when asked, can send the start time back with the
  survey and no code.
