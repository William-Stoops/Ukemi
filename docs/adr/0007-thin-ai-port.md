# ADR-007: Thin in-house AI port with two adapters; no LLM framework

- **Status:** Accepted
- **Date:** 2026-12-08 (seeded from appendix A of the specification)

## Context

A small surface keeps full control of logging and cost. An OpenAI-compatible endpoint covers most providers and local servers.

## Decision

One `Llm` port, an Anthropic adapter and an OpenAI-compatible adapter (milestone M1).

## Consequences

A little more code; fewer dependencies in a tool that runs next to client code.

## Options considered

- LiteLLM or another multi-provider framework
