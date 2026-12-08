# ADR-003: Ports and adapters with a functional core, constructor injection, no DI framework

- **Status:** Accepted
- **Date:** 2026-12-08 (seeded from appendix A of the specification)

## Context

The rules are the risky part of the product and must be testable in isolation. Every external system must be replaceable by a fake.

## Decision

Pure domain, one use case per command, `typing.Protocol` ports, adapters wired by `cli.py` through constructors. import-linter enforces the layers.

## Consequences

Slightly more files. Fast, exhaustive tests; `ukemi try` and the test suite run without GitHub or an AI key.

## Options considered

- Layered script
- Framework-based dependency injection
