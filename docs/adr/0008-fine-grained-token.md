# ADR-008: Fine-grained personal access token for cross-repository writes in the MVP

- **Status:** Accepted
- **Date:** 2026-12-08 (seeded from appendix A of the specification)

## Context

It is the simplest setup for pilots.

## Decision

A token limited to the exercise repository with three permissions, stored in the `ukemi` environment.

## Consequences

Tied to one admin and it expires; `ukemi doctor` will warn 14 days before expiry. A GitHub App comes in v0.2.

## Options considered

- GitHub App installed by the client
