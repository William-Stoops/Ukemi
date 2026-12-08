# Security policy

Ukemi runs next to its users' source code and judges code written by other people: security
is a prerequisite, not a feature. The threat model and its requirements (SEC-01 to SEC-16) are
in section 10 of the [specification](docs/spec.md).

## Supported versions

Ukemi is pre-alpha (milestone M0). Only the latest commit of `main` receives fixes.

## Reporting a vulnerability

Please do not open a public issue. Report it privately through GitHub's
[private vulnerability reporting](https://github.com/William-Stoops/Ukemi/security/advisories/new)
with the affected version or commit, the steps to reproduce, and the impact you observed.
You will get an answer within five working days.

## Scope

In scope: escaping the sandbox, reading hidden tests before an exercise closes, faking a
verdict, leaking a secret or hidden-test content into logs, comments or records, running code
outside the sandbox, and supply-chain weaknesses in the workflows or the release.

Out of scope: attacks that require admin rights on the client's GitHub organization (admins
can read every secret by design), and the accepted residual risks of section 10.6.
