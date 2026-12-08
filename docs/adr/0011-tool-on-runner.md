# ADR-011: The tool runs on the runner; Docker is used only for the sandbox

- **Status:** Accepted
- **Date:** 2026-12-08 (seeded from appendix A of the specification)

## Context

Running the tool in a container would require mounting the Docker socket, which hands root on the runner to that container.

## Decision

The tool is installed on the runner with hash-locked dependencies and starts the sandbox through the Docker command line.

## Consequences

Simpler and safer. A self-contained image for self-hosted runners is deferred to v0.2.

## Options considered

- Tool image with the socket mounted
- Docker-in-Docker
