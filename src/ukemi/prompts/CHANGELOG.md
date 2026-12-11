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
- v2 (2026-12-11): the ticket states the need as a colleague or a product manager would, and the
  public interface the hidden tests call (names, parameters, defaults, return values,
  exceptions; the import path of a name the code does not define yet). It never names the file
  or module to change, an internal function or helper, nor the approach (Q-34). Not validated
  on the golden set, which does not exist yet, and not yet compared with v1 on any generation.

## P5 write_debrief

- v1 (2026-12-08): first version.

## P6 review_exercise

- v1 (2026-12-08): first version, the rubric of spec 9.4. Its context pack holds the module only
  (a fresh context).
- v2 (2026-12-11): adds R7 no hint, scored before the verdict: 1 when the ticket names the file,
  module or internal code to change, or describes the approach, which C10 then rejects (Q-34).
  R5 sizes the exercise for a developer who knows the code base, without any AI tool, as the
  drills run (hypothesis A); it said "using AI tools". Output model `ReviewV2`; v1 keeps
  `Review`. Not validated on the golden set either.

## P7 blind_solve

- v1 (2026-12-08): first version. Sees the ticket and the context pack only; returns exact edits.
