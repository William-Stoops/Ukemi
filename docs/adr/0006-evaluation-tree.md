# ADR-006: Evaluation tree = exercise tree + allowed source files from the head

- **Status:** Accepted
- **Date:** 2026-12-08 (seeded from appendix A of the specification)

## Context

Participants control everything in their branch, including test configuration.

## Decision

Only added, modified or deleted files under `sources` (and not tests) are taken from the submission; everything else comes from the trusted exercise tree, plus the hidden tests.

## Consequences

Configuration tricks are closed. Changes outside the sources are refused with `not_judged`.

## Options considered

- Run the head tree as is
- Diff-based patching
