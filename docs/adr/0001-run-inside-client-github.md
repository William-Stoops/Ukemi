# ADR-001: Everything runs inside the client's GitHub organization; no vendor server

- **Status:** Accepted
- **Date:** 2026-12-08 (seeded from appendix A of the specification)

## Context

Clients will not send their code to an unknown startup. A server would also add hosting, security and compliance work for a single founder.

## Decision

Ukemi runs in the client's GitHub Actions (and locally for `ukemi try`). The only data that leaves the client's infrastructure is the prompt sent to the AI provider the client approved.

## Consequences

Highest trust and zero infrastructure to operate. No private per-person view is possible. Every feature must fit in GitHub Actions.

## Options considered

- Hosted service with a GitHub App
- Self-hosted runner appliance
- Local-only command-line tool
