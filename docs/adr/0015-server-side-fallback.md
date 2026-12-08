# ADR-015: Server-side fallback on the Claude models that support it

- **Status:** Accepted
- **Date:** 2026-12-08

## Context

On current Claude models, a safety classifier can decline a request (`stop_reason: "refusal"`).
Exercise generation reads client code, and benign code (security libraries, parsers, crypto
helpers) can trigger such a decline: the candidate would be lost and its cost wasted. The
Messages API can re-run a declined request on a fallback model inside the same call.

## Decision

The Anthropic adapter sends `fallbacks: "default"` (beta `server-side-fallback-2026-07-01`) when
the configured model supports it, and reports the model that actually answered in
`Completion.model`. That model, not the configured one, is what the seal records.

## Consequences

Fewer lost candidates. The answering model can differ from `ai.model`, so reproducibility relies
on the recorded model, and costs are computed with the configured prices even when the fallback
model's prices differ (the difference is small and visible in the run report). A request that the
whole chain declines still fails with a non-retryable `ProviderError`.

## Options considered

- No fallback: a declined candidate is discarded and the next one is tried.
- A client-side retry on another model: more code, and the same outcome.
