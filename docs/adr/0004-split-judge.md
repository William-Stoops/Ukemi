# ADR-004: Judge with pull_request_target, split into evaluate and record

- **Status:** Accepted
- **Date:** 2026-12-08 (seeded from appendix A of the specification)

## Context

GitHub's guidance is never to execute pull-request code in a privileged workflow, and the hidden tests must stay secret.

## Decision

Job `evaluate` holds the secrets with read-only permissions and runs participant code only in the sandbox; it reads the head as data. Job `record` holds the write permissions, no secret, and never touches participant code.

## Consequences

Strong separation. Depends on rulesets and environments, hence GitHub Team or Enterprise Cloud.

## Options considered

- `pull_request` (participants could edit the workflow)
- `workflow_run` with artifacts (artifacts are readable by repository members, which would leak hidden tests)
