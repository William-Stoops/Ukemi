# AGENTS.md

## Project
Ukemi generates weekly coding exercises from a client's own Python repository,
judges submissions with hidden tests in a sandbox, and reports team-level mastery
per module. The source of truth is docs/spec.md. Read its sections 2, 5, 10 and 13
before writing code.

The specification was written under the working name "Simulator". The product is
named Ukemi (ADR-014): the package is `ukemi`, the command `ukemi` (spec: `sim`),
the configuration `.ukemi.yml`, the tool directory `.ukemi/`, hidden tests live in
`tests/_ukemi/`, secrets are named `UKEMI_*` and the issue label is
`ukemi-exercise`.

## Setup
- uv sync --locked
- make check      # format, lint, types, import contracts, fast tests; must pass before every commit
- make test-all   # adds slow tests (pip installs) and Docker sandbox tests

## Architecture rules (non-negotiable)
- Layers: domain (pure) <- application <- ports/adapters; only cli.py wires adapters.
  import-linter enforces this, and tests/architecture checks it again.
- domain/ never does I/O, never reads the clock, randomness or environment variables.
- A new external interaction means a new port (typing.Protocol), an adapter and a fake.
- AI-generated code and participant code run ONLY through the Sandbox port.
- Every subprocess goes through ukemi.adapters._process.run_command.
- Never log secrets, code, prompts, completions or test content.

## How to work
- Take the next task of the current milestone (spec section 16). Never start the next
  milestone before its gate is passed. Current milestone: M1 (exercise engine); M0 merged.
- One requirement id per pull request (FR-, NFR-, SEC-, AC-), written in the title.
- Write or update the test first. Keep pull requests under about 400 changed lines.
- Follow the definition of done (spec 13.8).
- If the spec is ambiguous or contradicts itself: stop, explain the problem, and
  propose the smallest change to the spec in docs/spec-questions.md. Do not guess.
- No new runtime dependency without a written justification.
- Never weaken a security requirement, a test or a lint rule to make CI pass.

## Code style
- Python 3.12, complete type hints, mypy strict, Ruff clean.
- Frozen slotted dataclasses in domain; pydantic v2 models with extra="forbid" at
  every boundary.
- Google-style docstrings on public API; comments explain why, not what.
- pathlib only; subprocess with argument lists, shell=False, a timeout and an
  allow-listed environment.

## Testing
- Unit tests: no network (pytest-socket), deterministic, fakes for ports.
- Hypothesis property tests for selection, verdict, mutation and path checks.
- A bug fix starts with a failing regression test.
- Never call a real AI provider in unit tests; use the scripted fake or recorded
  fixtures.
- Markers: `git`, `slow` (installs packages), `docker` (needs a Docker engine).

## Commits and pull requests
- Conventional Commits, squash merge, a human reviews every pull request.
- Update CHANGELOG.md and docs in the same pull request; add an ADR in docs/adr/
  when a decision changes.

## Forbidden
- Using code from any employer or client as test data.
- Checking out pull-request code with actions/checkout in any workflow.
- Putting expressions built from untrusted event fields inside run: scripts.
- Disabling a security check without an accepted ADR.
