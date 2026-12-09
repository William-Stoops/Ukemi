# Finding, 9 December 2026: an agent alone solves every change request

**Hypothesis:** H6, exercises measure the team and not the tool (AC-07).
**Status:** the stop rule of spec 16.2 applies to change requests, by mechanism rather than by
count. Do not build GitHub delivery (M2) for this exercise type.

## What was run

| Item | Value |
|---|---|
| Repository | `mahmoud/boltons` at d31d821d56c8f7756af9c30a864077f2e5855321 (`bench/repos.yaml`) |
| Ukemi | `main` at 0610369, `ukemi try --type change_request`, `--run-index` 0 to 9 |
| Model | `gpt-6-luna` through the OpenAI-compatible adapter, `reasoning_effort: low` |
| Agent alone | P7, the blind solve: one call, the ticket and the context pack, no tools, judged in the sandbox like a submission |

## Results

| Run | Difficulty (label) | Published | Cost (EUR) | Agent alone |
|---|---|---|---|---|
| 0 | easy | yes | 0.0110 | passed, 4/4 |
| 1 | medium | yes | 0.0140 | passed, 4/4 |
| 2 | easy | yes | 0.0046 | passed, 4/4 |
| 3 | easy | yes | 0.0061 | passed, 3/3 |
| 4 | easy | yes | 0.0114 | passed, 6/6 |
| 5 | medium | yes | 0.0085 | passed, 5/5 |
| 6 | hard | yes | 0.0114 | passed, 5/5 |
| 7 | medium | yes | 0.0153 | passed, 4/4 |
| 8 | easy | yes | 0.0075 | passed, 4/4 |
| 9 | easy | yes | 0.0094 | passed, 6/6 |

Ten runs, ten exercises published, for EUR 0.099 in all. The median cost per published exercise
is EUR 0.010 (H7 threshold: EUR 1) and the highest is EUR 0.015. The agent alone passes all ten,
every hidden test included, with no regression.

## Why the agent wins: no gap between generator and solver

For a change request, Ukemi knows nothing that the solver does not. It obtains the right answer
by having the model write it (P3), and publishes the exercise only if that answer passes the
hidden tests. Every published exercise has therefore been solved by an AI before it reaches the
team, and the blind solve only confirms that selection. P7 has slightly less to go on than P3,
the ticket instead of the plan, but rubric criterion R1 requires precisely that the ticket be
enough. The result does not depend on the model or the repository: a stronger model or a
repository with business rules changes the difficulty of what gets generated, not the fact that
it was solved by the generator.

Two reservations on the numbers, which do not change this conclusion:

- The difficulty is the generator's own label (spec 7.2, from the size of the reference), not a
  measured one.
- Three medium exercises out of three is compatible with a true pass rate as low as 37% (one-sided
  95% lower bound; 74% for ten out of ten). The counts alone could not apply the 80% stop rule.
  The mechanism does.

A third reservation, that boltons is a library of pure functions and the easiest case for an
agent, can be lifted with the same ten runs on csvkit (about 15 minutes and EUR 0.10).

## What an exercise needs to measure the team

An exercise measures the team only if Ukemi knows the answer by a path the solver cannot take.
Planting a bug creates that gap: planting it costs nothing, finding it takes work, provided the
participant cannot compare with the healthy version.

| Direction (spec 2.4 and 16.2) | Gap | Verdict |
|---|---|---|
| A bug planted in existing code, with or without a production symptom | None: `git diff` against the real repository finds the mutation in seconds (spec 7.3) | Rejected as such |
| Review a pull request written by an agent, with a planted bug | Yes: the healthy version exists only inside Ukemi | **Next prototype** |
| Product rules stated outside the code | Yes, but Ukemi does not know the rules either: a tech lead would have to write them, which breaks automatic generation and R1 | Kept in reserve |
| Changes across several modules | None: it ends like change requests | Rejected |
| Publish only what P7 fails (D6) | Selects ambiguous tickets that humans would fail too | Rejected |

## The next prototype: a pull request with a planted bug

1. Start from a validated change request (ticket, hidden tests, reference change).
2. Plant one mutation with the operators of spec 7.3, only in the lines the reference adds.
3. Keep mutants that 1 to 5 hidden tests detect.
4. Present the exercise as a pull request written by an agent, with the ticket stating what it
   was meant to do; a production-like symptom is an optional difficulty setting.
5. The participant delivers a test that fails on the pull request and passes on the healthy
   version. Judging stays automatic in the sandbox, with a new judging mode.

This absorbs the incident-drill idea without the diff problem, keeps R1 meaningful, fits the
cognitive-debt positioning and costs almost nothing to generate: the change requests already
generated are its raw material.

## How to measure it

P7 was enough to rule change requests out: if a weak one-shot solver passes, a stronger agent
passes too. The reasoning does not run the other way. If P7 fails the planted pull requests,
nothing is learned about Claude Code or Codex. P7 can still kill the new type early, cheaply,
if it passes. Validating the type takes the agent-alone baseline of spec 15.2 step 4:
mini-swe-agent on a frontier model, with its tools and the tests in the sandbox. That baseline
is now on the critical path of Gate A.

## The risk to prepare for

If a real agent also finds the planted bugs, the exercise type is no longer the cause. The cause
is the combination of three choices: AI allowed, generation from the repository alone, automatic
judging. One of them would have to go:

- **No AI during the exercise**, like an evacuation drill. The map never scores anyone, so there
  is little reason to cheat.
- **Knowledge the repository does not hold**, supplied by the team: the product-rules direction.
- **Human judging**, which does not scale.

This is a product decision that touches the pitch to CTOs. The 90-day validation plan already
stops "this form of the product" if the agent solves almost everything; this note says what
would be given up, before having to.
