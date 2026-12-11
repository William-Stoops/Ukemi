# Ukemi

**Fire drills for your code base.** Ukemi runs short, realistic exercises on your team's own
Python repository and tells you, module by module, how reliably the team can still change the
code safely, before an incident does.

Coding agents now write a large share of production code. The code keeps growing; the team's
mental model of it does not. Ukemi measures that gap, which we call *cognitive debt*, with
exercises judged by hidden tests, the way real work is done: with AI tools allowed.

> **Status: milestone M1 in progress, pre-alpha.** The local cycle works end to end on
> injected-bug exercises: `ukemi analyze` and `ukemi try`. AI-generated change requests (M1)
> are being built; GitHub delivery (M2) is not built yet. See [What works today](#what-works-today).

## How it works

1. **Analyze.** Ukemi profiles every module of the repository: lines, coverage, tests that
   cover it, fan-in, churn, share of lines written by coding agents (from `Co-authored-by`
   trailers), recent human touch. It draws the module of the week with a seeded, score-weighted
   draw: critical, agent-written, untouched and widely used modules come first.
2. **Generate.** It creates an exercise on that module. In M0: an *injected bug*, a single
   deterministic code mutation that 1 to 5 existing tests detect. Those tests are removed from
   the participant's copy and become the hidden tests.
3. **Validate.** The candidate runs in the sandbox: hidden tests must fail before the fix and
   pass after it, with no regression.
4. **Publish.** The exercise branch gets the ticket (`EXERCISE.md`), the public description
   (`.ukemi/exercise.json`) and the hidden tests sealed with [age](https://age-encryption.org).
5. **Solve.** A participant starts, works with any tools, and submits a patch.
6. **Judge.** Only allowed source files enter the evaluation tree. The tests run in a
   locked-down container with no network. The verdict is `passed`, `partial`, `failed` or
   `not_judged`, with counts only.
7. **Report** *(M2)*. Results feed a per-module mastery map, never per person.

## Quick start (about 10 minutes)

### Prerequisites

- Linux or macOS with **git** and a running **Docker** engine
- **Python 3.12** or newer for the tool, plus the Python version your project uses
- [**uv**](https://docs.astral.sh/uv/)
- [**gitleaks**](https://github.com/gitleaks/gitleaks) 8.30 or newer, which scans every exercise
  copy before publication (`scripts/install-gitleaks.sh` installs the pinned release on Linux;
  `UKEMI_GITLEAKS` can point to another binary)

Ukemi is not on PyPI yet: install it from this repository.

```bash
git clone https://github.com/William-Stoops/Ukemi.git
```

```bash
uv tool install ./Ukemi
```

```bash
ukemi --version
```

### Try the whole cycle on the bundled fixture

The repository ships a small synthetic shop project. Turn it into a git repository, then run
the cycle:

```bash
cp -r Ukemi/tests/fixtures/repos/shop /tmp/shop && git -C /tmp/shop init -q && git -C /tmp/shop add -A && git -C /tmp/shop -c user.name=me -c user.email=me@example.com commit -qm init
```

```bash
ukemi try /tmp/shop --out /tmp/shop-try
```

By default the reference fix is submitted, so the verdict should be `passed`. For example:

```text
exercise 2026-W51-2253 (injected_bug, easy): Broken behaviour in pricing: large cart ships free
module: src/shop/pricing.py
verdict: passed, hidden tests 4/4, regressions 0
```

`/tmp/shop-try` then holds `analysis.json`, `run-report.json`, `verdict.json` and a local forge.

### Solve it yourself

```bash
git clone --branch exercise/<id> /tmp/shop-try/forge/exercises.git /tmp/solve
```

Read `/tmp/solve/EXERCISE.md`, fix the bug in the sources, then:

```bash
git -C /tmp/solve diff > /tmp/fix.patch
```

```bash
ukemi try /tmp/shop --out /tmp/shop-try --submission /tmp/fix.patch
```

The same week and seed rebuild the same exercise, so your patch applies and is judged.

### Run it on your own repository

`ukemi init` checks Docker, gitleaks and the repository's Python, reads the Python version, the
sources, the tests and the install command from the repository, and writes a first
`.ukemi.yml`. It asks one question, the AI provider, and never picks it for you:

```bash
ukemi init .
```

```yaml
# Written by `ukemi init` on 2026-12-10. Check each value; see docs/spec.md 6.4.
version: 1
python: '3.13'  # the newest version requires-python '>=3.10' allows
install: 'pip install -e ".[test]"'  # the test extra of pyproject.toml
sources: [src]  # the src layout
tests:
  paths: [tests]  # the tests/ folder
ai: openai  # your provider; its model comes from Ukemi's catalog
```

Every key of the specification can still be added (`critical_paths`, `exclude`,
`exercises`...). `exercise_repository` and `seal`, which only the GitHub flow reads, have local
defaults.

For `ukemi report`, `areas` names the parts of the code a CTO reads by, and `not_critical` lists
the areas Ukemi suggested as must-not-fail that you dismissed. Without `areas`, each top-level
package or module is an area (docs/knowledge-model.md, 12.1):

```yaml
areas:
  - {name: Order routing, paths: ["src/desk/routing/**"]}
  - {name: Risk checks, paths: ["src/desk/risk/**", "src/desk/limits.py"]}
not_critical: ["src/desk/reporting/**"]
```

To see every state of the page without a repository of your own, write the report of a
synthetic trading desk, with fictitious people and made-up drills:

```bash
uv run python scripts/demo_report.py demo.html
```

```bash
ukemi analyze . --out analysis.json
```

```bash
ukemi try . --out ukemi-try
```

### Generate a change request with AI

Injected bugs need no AI. Change requests, the core exercise type, are written by the AI
provider `ai` names, and `ai.budget_eur` caps the spend of the run. The file names a provider,
not a model:

| `ai:` | What it stands for |
|---|---|
| `openai` | OpenAI's API, `gpt-6-luna` at reasoning effort `low`, the model the bench chose; key in `OPENAI_API_KEY` |
| `anthropic` | Anthropic's API; no bench has chosen a model yet, so give `model` and `price_eur_per_mtok`; key in `ANTHROPIC_API_KEY` |
| `{url: "http://localhost:11434/v1"}` | A self-hosted OpenAI-compatible server (Ollama, vLLM, a gateway): its model is read from `/v1/models` |

These values come from Ukemi's AI catalog (`src/ukemi/ai_catalog.json`), versioned by date: each
default model cites the bench that chose it, and each price is dated with its source. Any of
them can be set in the file (`ai: {provider: openai, reasoning_effort: medium}`); a model other
than the catalog's needs its prices. The full form of the specification still works. The key is
read once, from `UKEMI_LLM_API_KEY` or else the provider's usual variable, and removed from the
environment. The usual variable is read only for that provider and its own URL: with another
`base_url`, or a server named by `url`, only `UKEMI_LLM_API_KEY` is sent.

```bash
OPENAI_API_KEY=... ukemi try . --type change_request --out ukemi-try
```

The run report (`ukemi-try/run-report.json`) gives the duration and AI cost of every stage, the
check that rejected each discarded candidate, and the models that actually answered.

To see what the AI was sent and what it answered, add `--keep-ai-io`: the prompts and answers
land in `ukemi-try/ai-io/`, numbered in call order (`02-P2-v1-answer.json` holds the hidden
tests of the first candidate). The folder holds your code and the hidden tests, so it is
readable by you only and the option is refused when `CI=true`. Do not commit it.

A self-hosted server needs no key, unless it asks for one in `UKEMI_LLM_API_KEY`. When it
serves several models, name one with `ai: {url: ..., model: ...}`. Give it a context window of
at least 65,536 tokens (for Ollama, `OLLAMA_CONTEXT_LENGTH=65536`, checked with `ollama ps`):
the context pack alone holds up to 60,000 characters, and a server whose window is too small
cuts the prompt without an error. Ukemi checks the window when the server's `/v1/models` gives
it (vLLM does, Ollama does not). A thinking model may need `reasoning_effort: none`.

Your project must meet the prerequisites of the specification: Python 3.10 to 3.13, a green
pytest suite under 10 minutes that needs no network, an editable install command, and at most
about 5,000 tests (the judge caps its report at 5 MB).

Behind an HTTP proxy, let the sandbox build reach your package index:

```bash
export UKEMI_SANDBOX_BUILD_NETWORK=host UKEMI_SANDBOX_CA_BUNDLE=/path/to/ca-bundle.pem
```

### Run a drill: several participants, judged later

A drill takes two commands, and each participant gets one file. The whole journey, with the
exact text participants see, is in
[docs/drill-journey.md](docs/drill-journey.md).

```bash
ukemi drill new . --for alice,bob --out drill-1
```

This generates one exercise, checks it against its own reference change, and writes
`drill-1/send/exercise-alice.sh` and `exercise-bob.sh`, each with a message to send with it.
The file carries the exercise as a git bundle and needs sh, git and Python: the participant
runs `sh exercise-alice.sh` when ready, which states the rule (45 minutes, no assistant), clones
the exercise into `exercise/` and installs the project there before the clock starts, then
asks "Ready?"; the yes starts the clock, shows the ticket and opens their editor; then
`sh exercise-alice.sh submit`, which asks whether it is the last attempt, asks the end survey
when it is, and writes `alice-answer.zip`, the one file they send back.

Save each answer received in `drill-1/received/`, under any name, then:

```bash
ukemi drill judge drill-1
```

Each answer is judged once, in the order it was handed in, and comes with a message to copy to
the participant: the verdict, the hidden tests passed, the time, and what to do next. The forge,
the seal key and the reports stay in `drill-1/.ukemi/`. `ukemi drill status drill-1` shows who
has finished, their times and their surveys. A second exercise is generated in advance with
`ukemi drill new . --out drill-2` and its file made when it is sent, with
`ukemi drill send drill-2 --for alice`.

`--difficulty medium` keeps only an exercise of that difficulty, measured on the reference
change (spec 7.2). Generation tries first the ideas whose estimated size fits, rejects a
reference of another size before validating it, and draws again with the next run index, up
to `--max-draws` (3 by default, each within `ai.budget_eur`); each draw's AI cost and the total
are printed, and when no draw fits nothing is kept. Pass the same option to `ukemi drill send`
to refuse sending an exercise of another difficulty. An injected bug is a one-line fix, always
easy.

The rest of this section is the former journey, which still works: a bundle, its instructions
and a hand-in script per participant, or a participant working on the forge itself.

AI generation does not repeat, so `--submission` cannot judge a participant on an AI exercise
generated earlier. `--drill` keeps what judging it later needs: the key that opens the sealed
hidden tests and the salt of the pseudonyms, in `ukemi-try/drill-secrets.json`, readable by you
only. Use one output directory per exercise: `ukemi try` empties it.

```bash
UKEMI_LLM_API_KEY=... ukemi try . --type change_request --out drill-1 --drill
```

Each participant then opens the exercise. The start is the commit that begins their answer
branch, and the time of each attempt is counted from it:

```bash
ukemi drill start drill-1 --login alice
```

The command prints the clone command, which fetches the participant's branch alone. With
`--drill`, the `EXERCISE.md` in the clone is written for this local drill rather than for the
GitHub flow: the ticket, a 45-minute slot, no AI assistant or completion, and these commands.
The participant changes the code, runs `git add` on any new file, and writes the patch against
their branch as it was given:

```bash
git -C solve diff origin/answer/<id>/alice > fix.patch
```

```bash
ukemi drill submit drill-1 --login alice --patch fix.patch
```

The patch is judged in the sandbox by the hidden tests, like a pull request, and the result
lands in `drill-1/forge/results.jsonl` under the participant's pseudonym. Each submission is the
next attempt, up to the exercise's `max_attempts`; one that is not judged counts for none.

`ukemi drill status drill-1` lists when each participant opened the exercise and, for each
submission, when it was judged, how long after the opening (to the second), whether that falls
within the 45-minute slot, and the verdict. Both times come from the forge and the judge, not
from the participant's clock; `--json` gives the same as JSON.

A participant who works on their own machine gets a git bundle instead of a clone command:

```bash
ukemi drill start drill-1 --login carol --bundle carol.bundle
```

`carol.bundle` holds carol's branch and nothing else: no other participant's answer, the same
commits and files as a clone from the forge. Next to it, `carol.md` tells her to clone it only
when she is ready to start, since the clone starts her slot, and holds no part of the ticket;
`carol-submit.sh` hands in her answer. Send her the three files.

When she is done she runs the script, which needs nothing but sh and git:

```bash
sh carol-submit.sh solve
```

It stages her changes, writes the patch of the sources alone against the branch she was given
(caches, build metadata and test edits are left out, and she is told), reads when she cloned
the bundle from git's reflog, notes the time, and writes all of it to `carol-answer.zip`. She
sends that one file, and it is judged as it is:

```bash
ukemi drill submit drill-1 --answer carol-answer.zip
```

The forge's times are not hers: `drill start` ran before she cloned, and `drill submit` runs
when her answer arrives. `drill status` marks her as working from a bundle and times her
attempts by the times in her answer, kept apart from the forge's. A patch sent by hand still
works, with the times she gives: `--login carol --patch carol.patch --opened-at <time>
--submitted-at <time>`.

## Commands

| Command | What it does |
|---|---|
| `ukemi init [REPO]` | Checks Docker, gitleaks and Python, writes a first `.ukemi.yml`; asks only the AI provider |
| `ukemi analyze [REPO]` | Profiles the modules, draws the module of the week, writes `analysis.json` |
| `ukemi try [REPO]` | Runs the whole cycle locally, without GitHub: an injected bug, or with `--type change_request` an AI-generated change request |
| `ukemi report REPO --out report.html` | One HTML page, by area of the code: whether it would hold if one person were missing, which areas must not fail, and how well the current team knows each file; estimated from git (`--team FILE` for the team), measured by drills (`--drills DIR`, repeatable); counts only, no names |
| `ukemi drill new REPO --for A,B` | Generates one exercise and the file to send each participant (`send/exercise-<login>.sh`); `--difficulty` draws again until that difficulty, up to `--max-draws` |
| `ukemi drill send OUT --for A` | Makes a participant's file now, for an exercise generated in advance; `--difficulty` refuses another difficulty |
| `ukemi drill judge OUT` | Judges every answer in `OUT/received` not judged yet, in hand-in order, with a message for each participant |
| `ukemi drill start OUT --login L [--bundle F]` | Opens the exercise kept by `ukemi try --drill` for a participant, on the forge or as a git bundle |
| `ukemi drill submit OUT --answer F` or `--login L --patch P` | Judges a participant's answer as their next attempt |
| `ukemi drill status OUT` | When each participant opened the exercise and each submission was judged |
| `ukemi --version` | Prints the version |

Useful options: `--config`, `--week 2026-W51` and `--run-index` (reproduce a draw),
`--repository owner/name` (seed), `--submission PATCH`, `--drill`, `--keep-work`,
`--keep-ai-io`, `--json`, `--verbose`.

`--unsafe` runs generated and submitted code **without** the sandbox. It exists for Ukemi's
own tests: never use it on code you do not trust.

Exit codes: `0` success, `1` nothing to publish (no eligible module, no valid candidate),
`2` configuration or prerequisite error, `3` security violation, `70` internal error.

## Security model in one screen

- **No vendor server.** Everything runs in your machine or your CI. The only data that will
  ever leave it is the prompt sent to the AI provider *you* configure (from M1), after excluded
  paths are removed.
- **Untrusted code runs only in the sandbox.** Participant code and generated code run in a
  container with no network, a read-only file system, a non-root user, no capabilities, and
  limits on CPU, memory, processes, open files and time. The Docker socket is never mounted.
- **Submissions are read as data.** Changed paths come from `git diff`, contents from the
  object database; nothing is checked out or built from a submission. Only source files under
  `sources` are accepted. Tests, test configuration, packaging files, `sitecustomize.py`,
  `*.pth`, `.github/` and `.ukemi/` are refused before any code runs.
- **No secret leaves.** CI files, `.env*`, private keys and excluded paths are removed from the
  exercise copy, then gitleaks scans it with Ukemi's own configuration (a repository cannot
  allow-list its way past it). A finding aborts publication with exit code 3 and names paths
  only.
- **Hidden tests stay hidden.** They are sealed with age; container output is discarded; the
  JUnit report is parsed for outcomes only. Verdicts carry counts, never test names or content.
  A canary test checks that hidden-test content reaches no output.
- **Least privilege for every process.** Child processes get an allow-listed environment, so
  secrets never reach them. git runs with hooks and fsmonitor disabled.
- **Pinned supply chain.** Actions are pinned by commit SHA, sandbox images by digest, Python
  dependencies by `uv.lock`; zizmor, gitleaks and pip-audit run in CI.

Report vulnerabilities privately, as described in [SECURITY.md](SECURITY.md).

## Privacy: team level only

Ukemi never computes or publishes a per-person score, ranking or history. Result records use
HMAC pseudonyms, and the mastery map (M2) shows a module only when at least three participants
contributed. Results must not be used to evaluate individuals: this keeps the product out of
the EU AI Act's high-risk category for worker evaluation, and it is what makes volunteers trust
the drill.

## What works today

| Area | Status |
|---|---|
| Analysis, selection and seeded draw (spec 7.1) | Done; two runs on the same commit and seed give the same `analysis.json` |
| Injected-bug generation with LibCST (spec 7.3) | Done |
| Validation in the Docker sandbox (C3, C4, C5) | Done |
| Sealing, publication, `/start`, judging, recording on a local forge | Done |
| Secret scan of every exercise copy before publication (gitleaks) | Done |
| AI port, per-run budget, Anthropic and OpenAI-compatible adapters (M1) | Done |
| AI change requests, review, agent-alone baseline, `ukemi bench` (M1) | In progress |
| GitHub delivery: `install`, `doctor`, workflows, mastery map (M2) | Not started |

### Known limitations

- Injected bugs are training exercises only: a participant can find the mutation by diffing
  against the upstream repository. They never count in the mastery map.
- The ticket of an injected bug is a template built from the detecting tests' names and
  docstrings.
- Agent share reads `Co-authored-by` trailers only; Git AI notes are not read yet.
- The module cooldown needs the publication history of M2; in M0 every week starts fresh.
- A participant determined to fool the judge from inside imported code can still do it; the
  static suspicion check raises the bar (accepted residual risk, spec 10.6).

## Development

```bash
make setup
```

```bash
make check
```

`make check` runs format, lint (Ruff), types (mypy strict), architecture contracts
(import-linter) and the fast tests. `make test-all` adds the slow tests (they install packages)
and the Docker sandbox tests. `make security` runs zizmor and pip-audit.

The code follows ports and adapters with a functional core: `domain/` is pure, `application/`
holds one use case per command, `ports/` declares protocols, `adapters/` talks to git, pytest,
Docker and age, and `cli.py` wires everything. Read [AGENTS.md](AGENTS.md) before contributing,
whether you are a person or a coding agent.

## Documentation

- [Specification](docs/spec.md): the single source of truth for the MVP
- [Open questions on the specification](docs/spec-questions.md)
- [Architecture decision records](docs/adr/)
- [Bench findings](docs/findings/): what the measurements showed, and what changed because of it
- [Changelog](CHANGELOG.md)

## Licence

Not decided yet (open decision D2 of the specification, due with milestone M2). Until then, all
rights are reserved by the author.
