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

## P4 write_ticket

- v1 (2026-12-08): first version. Sees the idea, the hidden tests and a summary of the files the
  reference touches, never its diff.

## P5 write_debrief

- v1 (2026-12-08): first version.

## P6 review_exercise

- v1 (2026-12-08): first version, the rubric of spec 9.4. Its context pack holds the module only
  (a fresh context).

## P7 blind_solve

- v1 (2026-12-08): first version. Sees the ticket and the context pack only; returns exact edits.
