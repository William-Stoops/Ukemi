# Pre-registration, 10 December 2026: drills without an assistant (hypothesis A)

**Status:** registered before the first exercise. Thresholds, definitions and the stop rule
below are fixed by this commit and are not changed once a participant has started. Results are
added in a new section; nothing above it is edited.

## Decision

`2026-12-10-planted-pull-requests.md` showed that whatever ground truth the exercise material
states, a model reads: any fair exercise, judged automatically and solved with an assistant,
measures the tool. Of the three choices that lead there (AI allowed, generation from the
repository alone, automatic judging), the founder gives up the first, **as a hypothesis to
test**, not as a product decision:

- **A, drills without an assistant:** tested now. It keeps automatic generation and judging.
- **B, knowledge the repository does not hold:** kept for later. It targets the one truth a
  model cannot read, but Ukemi cannot read it either; it is a research project.
- **C, human judging:** dropped. It does not scale and brings back the individual score.

The specification and the business plan are not changed before the results. H6 and the
agent-alone baseline (mini-swe-agent, MVP item 3) are suspended, not removed: without an
assistant during the exercise, they no longer decide anything for A.

## What A moves, and what the test must therefore cover

1. **The buyer.** A CTO pushing teams towards AI may see a drill without assistant as a step
   back. The argument that turns it around is operational resilience: can the team still
   maintain critical code if the AI provider fails or cuts access? In finance, DORA makes
   digital operational resilience training a compulsory part of staff training (Article 13(6))
   and asks the management body to budget for it (Article 5(2)(g)); European supervisors and
   the ESRB have since addressed frontier-model risk and provider concentration. This is a
   sales argument resting on an existing budget, to be validated with a security or risk
   officer; Ukemi makes nobody compliant, and none of this is legal advice. Sources given by
   the founder, to check: EIOPA Q&A on DORA Articles 13(6) and 5(2)(g)
   (https://www.eiopa.europa.eu/qa-regulation/questions-and-answers-database/dora-250-3380_de),
   the ESAs' joint statement of 31 July 2026 on frontier AI under DORA
   (https://www.goodwinlaw.com/en/insights/publications/2026/08/alerts-technology-fs-frontier-ai-dora-service-providers-to-eu-financial-entities-take-note)
   and the ESRB's warning on frontier-model concentration
   (https://www.osborneclarke.com/insights/esrb-warning-esrb20263-systemic-cyber-risks-frontier-ai-models-what-financial-institutions).
2. **Control.** Nobody is scored, so trust is enough against deliberate cheating, but not
   against autocompletion running in the editor. For a CTO an instruction may do; a risk
   officer who wants evidence needs an environment without assistant and with a clock (a dev
   container or a hosted editor). Which buyer it is decides part of the product.
3. **Our own numbers.** "Your model found 18 planted bugs out of 20: why would my developers do
   it by hand?" The model won because the ticket stated the truth. In production much of the
   intent is written nowhere, and only a developer who understands the code carries it.
4. **The developer.** What is valuable to the buyer, showing what the team can no longer do, is
   uncomfortable for the developer. The framing matters as much as the exercise: a training
   drill, never a score, and a debrief that teaches something.
5. **A map that distinguishes.** With H6 gone, the map needs another criterion: if everyone
   passes everything, or fails everything, it shows nothing. H2 below bounds the pass rate on
   both sides for that reason.

## Protocol

**Participants.** Two or three developers who own a personal Python project with a pytest
suite, recruited from the founder's network (for example Epitech classmates). Exercises are
generated on their own repository, with their written consent: it is their code, not an
employer's, so the rule against employer or client code holds.

**Exercises.** `ukemi try --type change_request` on each participant's repository, with the
model and settings of the bench (`gpt-6-luna`). Each participant receives at least two medium
exercises, one at a time. "Medium" is the generator's own label (spec 7.2), not a measured
difficulty; this is a known weakness of the test.

**No assistant.** For this test the instruction is: no AI assistant, chat or autocompletion
during the exercise; the editor's AI completion is switched off before starting. After each
exercise the participant answers whether any assistant or completion was used; an exercise
with a yes is reported and excluded from H2.

**Measures.** Time from opening the exercise to the submission that passes, taken by the
participant and checked against file timestamps; the verdict of the judge in the sandbox; the
survey of spec 15.2 step 5 (perceived time, clarity from 1 to 5, "would you do another one next
week?", free comment).

**Buyers.** In the same two weeks, five conversations with the resilience pitch above: CTOs,
and at least one security or risk officer in a financial entity.

## Thresholds and stop rule

| Id | Hypothesis | Threshold | Definition |
|---|---|---|---|
| H2 | Exercises fit a short slot and discriminate | Between 30% and 80% of medium exercises passed | Passed: the judge's verdict is `passed` (every hidden test, no regression) on a submission made within 45 minutes of opening the exercise, without assistant. `partial`, a later pass and an exercise abandoned count as not passed. |
| H3 | Developers want more | At least 2 developers out of 3 take a second exercise | Takes: starts a second exercise within 7 days of finishing the first. With two participants, both must. |
| M | A buyer pays attention | At least 2 decision makers out of 5 ask for a concrete next step | Concrete next step: a demo on their own code or a paid pilot proposal, asked for explicitly within 14 days of the conversation. "Send me more information" does not count. |

**Stop rule:** if any one threshold is missed, hypothesis A fails, and the choice left is
between B and stopping. If all three are met, A becomes a product decision: the specification,
an ADR and the business plan are updated then, not before.

## What the test needs from Ukemi before it starts

These are tooling for the test, not changes to the product scope:

- Judging a submission against an exercise already generated, without generating it again:
  today `ukemi try --submission` regenerates the exercise, and AI generation does not repeat.
- An exercise page written for a local drill: today `EXERCISE.md` describes the GitHub flow
  (`/start`, pull requests) of milestone M2.
- A record of when the exercise was opened and when each submission was judged.

## Calendar and a known limit (added 11 December 2026, before the first exercise)

No participant has started. This section fixes the dates and records one limit of the measure;
the thresholds, their definitions and the stop rule above do not change.

**Calendar.**

| What | When |
|---|---|
| Drills | Between 12 and 19 December 2026; each first exercise is sent no later than 15 December and finished no later than 16 December 2026 |
| Second exercises | Started within 7 days of being sent, after 19 December too |
| The five buyer conversations | Between 5 and 23 January 2027; the 14-day window of M is unchanged, counted from each conversation |

This replaces "in the same two weeks" of the protocol for the buyers. The reason: over the
holidays, developers away would not take a second exercise and buyers away would not ask for a
next step, so H3 and M would fail for a cause unrelated to the hypothesis.

The 7 days of H3 prevail over the drill window: a second exercise sent on 15 December and
started on 21 December, 6 days later, counts. The results give the date each exercise started.

**What "finished" means** (made precise on 11 December 2026, before the first participant).
The time of judging is not used: it depends on the organiser.

- A first exercise is finished when the participant sends back the survey that follows it
  (spec 15.2, step 5), whether they passed, used all their attempts or gave up.
- Their second exercise is sent as soon as that survey is received, and the 7-day window of H3
  runs from that sending. The time the second exercise's bundle was made is authoritative.
- At the end of 16 December, a participant who has neither passed nor sent back the survey is
  counted as having given up, not passed for H2. Their second exercise is sent that day (rule 4).

**Six rules added to the protocol.**

1. Each first exercise is finished no later than 16 December 2026, so that every window of H3
   closes by 23 December, before Christmas.
2. Each participant's second exercise is generated in advance and sent as soon as their first
   is finished, so that the time before a second start depends on the participant alone.
3. The organiser judges each answer the day it is received.
4. At the end of 16 December, the second exercise is sent to every participant who has not sent
   back the survey of their first, whatever its verdict.
5. A pass, on a first or a second exercise, whose survey has not come back is reported and
   excluded from H2, as an exercise with a "yes" to the question on assistants is: only the
   survey attests that the exercise was done without one.
6. At the end of each window of H3, the organiser asks every participant who has sent nothing
   back for their second exercise to run `rendre` and choose to give up, so that the time they
   started comes back; a start that sends nothing cannot be seen otherwise (added on 11
   December 2026, before the first participant).

**Known limit: the time of a remote participant is declared.** A participant who works from a
bundle is timed by their own machine: the hand-in script reads when the bundle was cloned from
git's reflog and the hand-in time from the machine's clock. Ukemi checks that these times are
plausible (the hand-in not before the opening, the opening not before the bundle was made, the
hand-in not in the future, ten minutes allowed for clock skew), not that they are true. A new
clone of the bundle resets the time: a participant who clones it, reads the ticket, and clones
it again later is timed from the second clone, shorter than the time actually spent. Trust is
the control here, as for the rule against assistants. `ukemi drill status` shows when each
bundle was made next to the declared times, so a long gap can be seen, though not explained.
Results will say how many participants worked from a bundle.
