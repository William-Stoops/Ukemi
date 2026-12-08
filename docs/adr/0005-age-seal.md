# ADR-005: Hidden tests sealed with age (X25519) inside the exercise branch

- **Status:** Accepted
- **Date:** 2026-12-08 (seeded from appendix A of the specification)

## Context

Participants have read access to the exercise repository.

## Decision

Hidden tests, the reference change and the debrief are encrypted with age into `.ukemi/seal.age`. The identity is an environment secret of the judge.

## Consequences

One repository, one key. Anyone with the key (admins) can read the hidden tests.

## Options considered

- A third, private vault repository read with another token
