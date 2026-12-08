# Prompt changelog

Every wording change creates a new version file (`<name>/v<N>.md.j2`) and an entry here; old
versions stay so past exercises remain reproducible (spec 9.3). A new version is merged only if
it does not lower the validity rate on the golden set by more than 5 points or raise the median
cost by more than 20% (spec 9.5).

## P1 propose_changes

- v1 (2026-12-08): first version.

## P2 write_hidden_tests

- v1 (2026-12-08): first version.

## P3 write_reference

- v1 (2026-12-08): first version. Returns exact edits rather than a unified diff; Ukemi builds
  the diff (docs/spec-questions.md, Q-23).
