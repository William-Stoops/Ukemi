# ADR-002: Python projects tested with pytest only

- **Status:** Accepted
- **Date:** 2026-12-08 (seeded from appendix A of the specification)

## Context

Per-test coverage contexts and LibCST make analysis and mutation reliable. Python is the founder's strongest ecosystem.

## Decision

The MVP supports Python 3.10 to 3.13 projects tested with pytest.

## Consequences

A narrower market for the MVP. The domain layer stays language-agnostic for later adapters.

## Options considered

- TypeScript with Jest
- Multi-language from day one
