# Architecture decision records

One file per decision, in the format of Michael Nygard (title, status, context, decision,
consequences) plus the options considered. A later change creates a new record that supersedes
the old one; records are never renumbered.

- [ADR-001](0001-run-inside-client-github.md): Everything runs inside the client's GitHub organization; no vendor server
- [ADR-002](0002-python-and-pytest-only.md): Python projects tested with pytest only
- [ADR-003](0003-ports-and-adapters.md): Ports and adapters with a functional core, constructor injection, no DI framework
- [ADR-004](0004-split-judge.md): Judge with pull_request_target, split into evaluate and record
- [ADR-005](0005-age-seal.md): Hidden tests sealed with age (X25519) inside the exercise branch
- [ADR-006](0006-evaluation-tree.md): Evaluation tree = exercise tree + allowed source files from the head
- [ADR-007](0007-thin-ai-port.md): Thin in-house AI port with two adapters; no LLM framework
- [ADR-008](0008-fine-grained-token.md): Fine-grained personal access token for cross-repository writes in the MVP
- [ADR-009](0009-team-level-only.md): Team-level reporting only, cells of at least 3 participants
- [ADR-010](0010-swe-bench-validation.md): SWE-bench-style validation, AI review in a fresh context, human review on the bench
- [ADR-011](0011-tool-on-runner.md): The tool runs on the runner; Docker is used only for the sandbox
- [ADR-012](0012-english-only.md): English only
- [ADR-013](0013-results-branch.md): Results as JSON Lines on a results branch; only GitHub-verified bot commits count
- [ADR-014](0014-product-name-ukemi.md): The product is named Ukemi
- [ADR-015](0015-server-side-fallback.md): Server-side fallback on the Claude models that support it
- [ADR-016](0016-report-views-by-area.md): The report is one file of views, by area
