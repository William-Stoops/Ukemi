# ADR-014: The product is named Ukemi

- **Status:** Accepted
- **Date:** 2026-12-08

## Context

The specification was written under the working name "Simulator" (package `simulator`,
command `sim`), with the final name left to open decision D1. The owner named the project
**Ukemi**: in martial arts, ukemi is the art of falling safely, learnt by repeating it before it
matters, which is what a weekly drill does for a code base.

## Decision

Every name derived from the working name uses Ukemi:

| Specification | Implementation |
|---|---|
| package `simulator`, command `sim` | package `ukemi`, command `ukemi` |
| `.simulator.yml`, `.simulator/` | `.ukemi.yml`, `.ukemi/` |
| hidden tests in `tests/_sim/` | `tests/_ukemi/` |
| secrets `SIM_*` | `UKEMI_*` |
| label `simulator-exercise`, environment `simulator` | `ukemi-exercise`, `ukemi` |

## Consequences

The specification keeps its original text; `AGENTS.md` and `docs/spec-questions.md` (Q-18) carry
the mapping. The PyPI, domain and trademark checks of D1 remain to be done before M2.

## Options considered

- Keep `simulator` and `sim` until M2
