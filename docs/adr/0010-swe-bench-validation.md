# ADR-010: SWE-bench-style validation, AI review in a fresh context, human review on the bench

- **Status:** Accepted
- **Date:** 2026-12-08 (seeded from appendix A of the specification)

## Context

Even curated benchmarks contain a large share of broken tasks.

## Decision

FAIL_TO_PASS and PASS_TO_PASS checks in the sandbox, plus an AI review (M1), plus human review on the bench.

## Consequences

Higher cost per exercise; validity is measured before scaling.

## Options considered

- Trust the generator
- Human review of every exercise
