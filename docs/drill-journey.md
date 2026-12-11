# The drill journey, end to end

The first real trial worked technically, but nobody could follow it: three files per
participant, folders `send/`, `inbox/`, `forge/`, and git commands to type. This page is the
journey that replaces it, written before the code, with the exact text each person sees. Every
text is in English, the participant's as the organiser's (ADR-012); until 11 December 2026 the
participant's texts were in French.

The old journey (`ukemi try --drill`, `ukemi drill start --bundle`, `ukemi drill submit`) keeps
working, unchanged.

## What each person handles

| Who | Files they see | Commands they type |
|---|---|---|
| Participant | `exercise-<login>.sh`, then the folder `exercise/` it makes, then `<login>-answer.zip` | `sh exercise-<login>.sh`, `sh exercise-<login>.sh submit` |
| Organiser | `<drill>/send/` (one file per participant) and `<drill>/received/` | `ukemi init`, `ukemi drill new`, `ukemi drill judge`, and `ukemi drill status` to follow |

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

It generates one medium exercise, checks its reference change, then writes
`send/exercise-alice.sh` and `send/exercise-bob.sh`, and an empty `received/`. For each
participant it prints a message to send with the file; the organiser adds the greeting:

```
──── to send to alice, with send/exercise-alice.sh ────
Here is your Ukemi exercise, attached.
When you have 45 minutes ahead of you, open a terminal in the file's folder and run:

    sh exercise-alice.sh

Everything then happens in the terminal. You need git and Python.
────
```

With `--difficulty`, a draw whose reference change has another size is not kept, and another
is made, up to `--max-draws` (3 by default, each within `ai.budget_eur`). Each draw prints its
outcome and AI cost, then the total:

```
draw 1 of 3: easy, not medium (EUR 0.0312)
draw 2 of 3: medium exercise 2026-W51-a1b2 (EUR 0.0451)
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

Each generation has its own exercise id, and a drill judges only answers written from the
files it sent: an answer to the first exercise saved in `drill-boltons-2/received/` is refused.

### Judge what comes back

The organiser saves each `<login>-answer.zip` received in `received/`, under any name, then:

```
ukemi drill judge drill-boltons
```

Each answer is judged once, in the order the participants handed them in. For each one, a
message ready to copy to the participant. Examples:

```
──── to send to alice (alice-answer.zip) ────
Your attempt 1 of 2: passed. 4 of 4 hidden tests pass, no regression.
Time: 39 min 12 s between your start and your submission, within the 45 minutes.
To finish, run "sh exercise-alice.sh submit" again without changing anything: your answers to
the survey will be sent, with no new verdict.
────
```

```
──── to send to bob (bob-answer.zip) ────
Your attempt 1 of 2: failed. 1 of 4 hidden tests passes, no regression.
Time: 44 min 03 s between your start and your submission, within the 45 minutes.
You have 1 attempt left: fix your code, then run "sh exercise-bob.sh submit" again.
────
```

The last line depends on the case:

| Case | Last line |
|---|---|
| Not the last attempt, passed | To finish, run "sh exercise-<login>.sh submit" again without changing anything: your answers to the survey will be sent, with no new verdict. |
| Not the last attempt, not passed | You have 1 attempt left (2 attempts...): fix your code, then run "sh exercise-<login>.sh submit" again. |
| No attempt left, not passed | You have used all your attempts. To finish, run "sh exercise-<login>.sh submit" again: your answers to the survey will be sent, with no new verdict. |
| Last attempt, survey received | Thank you for your answers: the exercise is over. |
| Same code as the attempt before, survey received | Your answers to the survey are in, and your verdict stays. The exercise is over. |
| Gave up, survey received | You gave up: thank you for your answers, the exercise is over. |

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

They receive `exercise-alice.sh` and the message above. Nothing else.

### `sh exercise-alice.sh`

The script states the rule, then makes `exercise/` from the bundle it carries, without the
exercise page, and installs the project in `exercise/.venv` with the configuration's install
command, before the clock starts: the time to install is not the participant's.

```
Ukemi exercise for alice: 45 minutes, with no AI assistant at all (no chat, no agent, no completion in your editor).
The clock starts when you answer yes to "Ready?". Nothing is graded: we are testing the exercise, not you.

Installing the project in exercise/.venv, a minute or two. The clock is not running yet.
Installation done.

Before you start, switch off AI completion in your editor.
Ready? [y/N]
```

When the Python found is not the project's version, a line says so before the install:
"Note: the project expects Python 3.12, and you have Python 3.11. Trying anyway."
When the install fails, the clock does not start, and the script stops:

```
The installation failed; the details are in exercise/.git/ukemi-install.log.
The clock has not started. Fix the problem (Python, network), then run "sh exercise-alice.sh" again, or tell the organiser.
```

On "no":

```
All right. Run "sh exercise-alice.sh" again when you have 45 minutes ahead of you; the installation is done.
```

On "yes", the clock starts: the script writes the start in git (`refs/ukemi/start`, whose
reflog keeps the time, the `opened_at` of the answer), then puts the exercise page in
`exercise/`, prints it, and opens the folder in the first editor it finds (VS Code, VSCodium,
Sublime Text, Zed, PyCharm):

```
Go: the clock started at 14:02.

<the exercise page: the ticket, the rules, how to submit>

Your code is in the folder exercise/, open in code.
To run the visible tests, from exercise/: .venv/bin/python -m pytest -q
When you are done, or after 45 minutes, run from this folder:

    sh exercise-alice.sh submit
```

When no editor is found, the line reads "Your code is in the folder exercise/: open it in your
editor."

Run again after starting, it never starts a second time:

```
You have already started this exercise (clock started at 14:02): your code is in exercise/.
To submit: sh exercise-alice.sh submit
```

### `sh exercise-alice.sh submit`

Before the first start:

```
You have not started yet: run "sh exercise-alice.sh" first.
```

Changes outside the sources are left out, and said:

```
These files are not sent; only src/ is judged:
  tests/test_cache.py
```

Then the last-attempt question:

```
This is attempt 1 of 2.
Is this your last attempt? Answer y if you stop here, passed or not; n if you want to be able to try again after the verdict; g to give up without sending your code. [y/n/g]
```

At the last attempt allowed, the script says so instead of asking:

```
This is attempt 2 of 2, the last one.
```

When the code is the same as at the last submission (after a pass, as the verdict message
asks), it sends the survey alone:

```
Your code has not changed since your last submission: only your answers to the survey will be sent.
```

When nothing changed under the sources, it offers to give up instead:

```
You have changed nothing in src/.
Do you want to give up the exercise? Only your answers to the survey will be sent. [y/N]
```

On "no": "All right, nothing is sent. Run this command again once you have changed the code."

At the last attempt, or when giving up, the end survey (spec 15.2, step 5, and the question on
assistants of the pre-registration):

```
A few questions to finish:
1. How many minutes do you think you spent on it?
2. Was the ticket clear? From 1 (not at all) to 5 (completely):
3. Would you do another exercise like this one next week? [y/n]
4. Did you use an AI assistant, a chat or AI completion during the exercise? A yes only leaves this exercise out of the measurement. [y/n]
5. Any comment? (one line, Enter to skip)
```

Then:

```
Done: alice-answer.zip (submitted at 14:41, 39 min after your start).
Send this file to the organiser, and nothing else.
```

followed, when it was not the last attempt, by "You will receive the verdict. If it is not
"passed", fix your code, then run "sh exercise-alice.sh submit" again.", and otherwise by
"Thank you, the exercise is over for you."

The answer file holds `fix.patch` (the sources only), and `answer.json`: the exercise, the
commit of the file received (a drill judges only answers from the files it sent), the login,
when the clock started (read from the reflog of `refs/ukemi/start`), when the answer was
written, whether it is the last attempt or an abandonment, and the survey.

## Check against the pre-registration

The pre-registration of drills without an assistant defines when a first exercise is finished
(added on 11 December 2026). The journey follows it; nothing in it is changed.

| The pre-registration says | The journey |
|---|---|
| Finished when the participant sends back the survey, whether they passed, used all their attempts or gave up | Used all attempts: the survey goes with the last attempt. Gave up: the survey goes alone. Passed before saying "last": the verdict message asks for `submit` again with the code unchanged, which the script sees, so the survey goes without a new judgment. |
| The survey of spec 15.2, step 5, and the question on assistants | The five questions above: perceived time, clarity from 1 to 5, another one next week, assistants, free comment. |
| The second exercise is sent when the survey arrives; the time its bundle was made is authoritative for H3 | `ukemi drill send` makes the second file when it is sent, not when the exercise is generated in advance, so the bundle's time is the sending's. |
| Rule 3: each answer judged the day it arrives | `ukemi drill judge` judges everything in `received/` at once. |
| Rule 4: at the end of 16 December, a second exercise for anyone without a survey | `ukemi drill status` lists who has not sent the survey. |
| Rule 5: a pass without its survey is excluded from H2 | `ukemi drill status` reports those passes. |
| Rule 6: participants who sent nothing back are asked to give up | Rule 6 names the command `rendre`; it is now `submit` (`sh exercise-<login>.sh submit`, then `g`). |

Two limits remain, both of the measure, not of the definition:

- **The time is declared** (already recorded in the pre-registration): the start (the yes to
  "Ready?") and the submission are timed by the participant's machine. Deleting `exercise/` and
  starting again resets it; the script refuses to start twice in the same folder, nothing more.
- **H3 counts a start, and a start is known only when something comes back.** The start time
  travels in the answer file. A participant who starts a second exercise and sends nothing back
  cannot be seen to have started. `submit` therefore offers to give up even with the code
  changed (`g`), so that such a participant, when asked, can send the start time back with the
  survey and no code.
