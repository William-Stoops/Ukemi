# ADR-013: Results as JSON Lines on a results branch; only GitHub-verified bot commits count

- **Status:** Accepted
- **Date:** 2026-12-08 (seeded from appendix A of the specification)

## Context

Participants have write access and could push records; there is no server to hold state.

## Decision

`results.jsonl` on a protected `results` branch; the report keeps only records added by verified commits of `github-actions[bot]`.

## Consequences

Tamper-evident rather than tamper-proof; simple to audit.

## Options considered

- Issue comments as storage
- Workflow artifacts
