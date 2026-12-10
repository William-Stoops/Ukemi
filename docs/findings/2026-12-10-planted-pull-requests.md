# Finding, 10 December 2026: an agent alone finds the bugs planted in a pull request

**Hypothesis:** H6, exercises measure the team and not the tool (AC-07).
**Status:** both pre-registered series fail. A pull request with a planted bug, judged
automatically, measures the tool as well. The next step is a product decision, not another
exercise type of the same family.

Follows `2026-12-09-h6-change-requests.md`, which ruled out change requests and named this type
as the next prototype.

## What was run

| Item | Value |
|---|---|
| Script | `bench/review_experiment.py` (`main` at f91ccfe) |
| Repository | `mahmoud/boltons` at d31d821d56c8f7756af9c30a864077f2e5855321 |
| Model | `gpt-6-luna`, `reasoning_effort: low`, for generation, planting and P7 |
| Exercise | A validated change request whose reference carries one planted bug, in the lines it adds, caught by 1 to 5 hidden tests while at least one passes. The pull request ships the reference with the bug and the hidden tests that do not catch it. |
| Agent alone | P7: one call with the ticket, the module and the pull request, no tools; it writes one pytest file, judged in the Docker sandbox |
| Found | P7's file fails on the pull request and passes on the healthy change |
| Stop rule, fixed before the runs | 8 found out of 10 judged or more fails the series; fewer than 10 judged is inconclusive |

## Results

| Series | Bug | Indexes drawn | Judged | Found by P7 | Verdict | Cost (EUR) |
|---|---|---|---|---|---|---|
| 1 | A mutation of spec 7.3 (swapped comparison, bound off by one, negated condition...) | 15 | 10 | **10** | fails | 0.147 |
| 2 | A realistic bug the model plants: forgotten case, wrong field or unit, boundary on the wrong side, wrong default, contradicting the ticket | 13 | 10 | **8** | fails | 0.134 |

Indexes not judged: in series 1, four had no usable mutation site in the added lines and one
change request published nothing; in series 2, three change requests published nothing. Each
index now leaves its run report for that diagnosis.

The two misses of series 2 (indexes 7 and 12) are not bugs P7 overlooked. In both, P7's file
fails on the pull request (2 of 2) but one of its tests also fails on the healthy change: P7
saw something wrong and wrote one wrong expectation beside it. The judge counts that as a miss,
on purpose, since a review test that fails on correct code is a false alarm. Removing both from
the count would leave 8 found out of 8: the verdict does not depend on them.

An earlier run of series 1 judged only 4 indexes and its summary read "survives"; that was a
bug of the script (the stop rule compared an absolute count), fixed before these series. P7 had
found the four bugs.

## Why the agent wins again: the ticket carries the truth

Planting a bug does create the gap the first finding asked for: the healthy code exists only
inside Ukemi. But the gap is in the code, not in the specification. Rubric criterion R1, and the
manual check of these series, require the ticket to make the bug detectable; the ticket must
therefore state the behaviour the planted bug breaks. A model then needs no healthy code: it
reads the ticket, turns each stated behaviour into a test, and runs them against the few dozen
lines of the pull request. What makes the exercise fair for a careful reviewer makes it solvable
for a model reading the same text.

The general form: an automatic judge needs a ground truth, and whatever ground truth the
exercise material states, a model reads. A weaker solver than the spec's baseline succeeded (one
call, no tools, no test runs), so a real agent such as mini-swe-agent would do at least as well;
building that baseline would not change this verdict.

## What is left

The first finding named the three choices whose combination lets the tool solve the exercise:
AI allowed, generation from the repository alone, automatic judging. Both exercise types built
on them have now failed for the same reason, so one of the three has to go:

| Give up | Exercise becomes | Keeps | Costs |
|---|---|---|---|
| AI during the exercise | A timed drill without assistants, like an evacuation drill: today's change requests and injected bugs, solved by hand | Automatic generation (EUR 0.01 per exercise) and automatic judging, both already working | The pitch moves from "the team with its tools" to "what the team still understands without them"; enforcement is social, which the team-level map supports since nobody is scored |
| Generation from the repository alone | Exercises on product rules the team knows but the repository does not state | The use of AI during the exercise | A tech lead writes the rules, generation is no longer automatic, R1 depends on that text, and any rule written where the participant's assistant can read it becomes solvable again |
| Automatic judging | Explanations, designs or reviews judged by people | AI allowed, generation automatic | Does not scale; reintroduces the individual assessment the product refuses |

This is a product decision for the founder; it changes the pitch to CTOs and the 90-day
validation plan, which already stops "this form of the product" if the agent solves almost
everything. Until it is taken, Gate A cannot pass and M2 does not start.
