# Contributing

Thank you for helping. Ukemi is built milestone by milestone from the
[specification](docs/spec.md); read [AGENTS.md](AGENTS.md) first, whether you are a person or a
coding agent.

## Set up

```bash
make setup
```

This installs the locked environment with [uv](https://docs.astral.sh/uv/) and the pre-commit
hooks. The Docker tests need a running Docker engine, and the publication tests need gitleaks:

```bash
sudo scripts/install-gitleaks.sh /usr/local/bin
```

## Before every commit

```bash
make check
```

Format, lint, types, import contracts and the fast tests must pass. `make test-all` adds the
slow and Docker tests; CI runs everything on every pull request.

## Pull requests

- One requirement id (FR-, NFR-, SEC-, AC-) per pull request, in the title.
- About 400 changed lines at most; tests written with the code; a bug fix starts with a
  failing test.
- Conventional Commits (`feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`,
  `security:`...), squash merge, a human review for every pull request.
- Update `CHANGELOG.md` and the documentation in the same pull request, and add an ADR in
  `docs/adr/` when a decision changes.
- The definition of done is section 13.8 of the specification.

## Ambiguities

When the specification is ambiguous or contradicts itself, do not guess: describe the problem
and propose the smallest change in [docs/spec-questions.md](docs/spec-questions.md).

## Test data

Never use code from an employer or a client. Use open-source repositories and the synthetic
fixtures in `tests/fixtures/repos/`.
