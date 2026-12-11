# MVP Specification: Simulator (working name), client-side engine

Dec 8, 2026 · @William

> **Naming note.** The product is now named **Ukemi** (ADR-014). This document keeps its
> original wording; read `sim` as `ukemi`, `simulator` as `ukemi`, `.simulator.yml` as
> `.ukemi.yml`, `.simulator/` as `.ukemi/`, `tests/_sim/` as `tests/_ukemi/`, `SIM_*` as
> `UKEMI_*` and `simulator-exercise` as `ukemi-exercise`. Open questions and proposed changes
> are tracked in [spec-questions.md](spec-questions.md).

## How to read this document

This is the single source of truth for building the MVP of Simulator (working name). It is
written so that a senior engineer or an AI coding agent with no prior context can understand
what to build, why, and how to tell when it is done. Nothing outside this document is required.

**Status:** Draft v0.2, ready for implementation of milestone M0. **Owner:** William (founder).
**Language** of the product, code, docs and commits: English.

**Normative keywords.** MUST, MUST NOT, SHOULD, SHOULD NOT and MAY are used as defined in
RFC 2119. A requirement without one of these words is explanatory, not binding.

**Identifiers.** Requirements carry stable ids so code, tests and pull requests can reference
them: FR- functional, NFR- non-functional, SEC- security, H hypotheses, ADR- decisions, AC-
acceptance criteria. Never renumber an id; deprecate it instead.

**Document map.**

| If you want to know | Read |
|---|---|
| Why this exists and who pays for it | 1. Context |
| What the MVP must prove, and in which order to build | 2. Stepping back |
| What is in and out, and who does what | 3. Scope and user stories |
| How the pieces fit together | 4. System overview, 5. Architecture |
| What each component does, precisely | 6 to 9 |
| What can go wrong and how it is contained | 10. Security, privacy and compliance |
| Exact file formats | 11. Data contracts |
| What to ship and how to code it | 12. Deliverables, 13. Engineering standards |
| How we know it works | 14. Non-functional requirements, 15. Test bench |
| When and in what order | 16. Delivery plan |
| Rules for an AI agent writing the code | 17. AGENTS.md |
| Why each big choice was made | Appendix A |

**For AI agents.** Read sections 2, 5, 13 and 17 before writing any code. Implement milestone by
milestone (section 16); do not start a milestone before the previous gate is passed. When this
document is ambiguous, stop and ask rather than guess, and propose the smallest change to this
document that would remove the ambiguity.

## 1. Context: the problem and the product

### 1.1 The problem

Coding agents now write a large and growing share of production code. Developers increasingly
specify, steer and review instead of writing. The code base keeps growing; the team's mental
model of it does not. We call the gap **cognitive debt**: the distance between what the system
does and what the people responsible for it actually understand.

Cognitive debt is invisible until it is expensive. It shows up as slow incident resolution,
risky changes in modules nobody really knows, painful onboarding, and dependence on the agent
that wrote the code. It also shows up as a loss of meaning for developers who no longer feel
they master their own work. The founder experienced this first-hand as a backend developer.

The usual instruments do not see it. Knowledge metrics such as the truck factor or
degree-of-knowledge infer understanding from authorship (who wrote or changed which lines). When
an agent is the author, that inference breaks. Code-health and delivery metrics measure the code
and the flow, not the people. As of December 2026 there is no validated, team-scale instrument
that answers the question an engineering leader actually has: does my team still understand the
parts of the system it is responsible for?

### 1.2 The product

Simulator runs short, realistic exercises on the team's own code base, every week, like fire
drills:

1. It analyses the repository and picks a module that matters and may be poorly understood
   (critical, often changed, mostly agent-written, rarely touched by a human recently).
2. It generates a small, realistic task on that module: a change request written like a real
   ticket, together with hidden tests that define success.
3. It publishes the task in an isolated private copy of the code. Volunteers solve it in their
   usual environment, AI tools allowed, within a target time of about 30 minutes.
4. A judge runs the hidden tests in a sandbox and returns an objective verdict.
5. Results are aggregated into a mastery map: per module, how reliably the team can change it
   safely. Nothing is ever aggregated per person, and managers see only module-level aggregates.

Over time the map tells an engineering leader where understanding is thin, before an incident
does.

### 1.3 Why AI tools are allowed

An earlier concept tried to verify understanding by asking developers to explain their own pull
requests. It failed: any explanation can be generated by an AI, text watermarks do not survive
paraphrasing, and the AI Act's machine-readable marking obligation (Article 50) applies to AI
providers and does not travel with pasted plain text. The lesson: do not police the process,
measure the outcome in realistic conditions. Real work is done with AI, so the exercises are too.

This creates the central risk of the product: if an agent alone can solve an exercise from the
ticket, the exercise measures the agent, not the team. The MVP measures this explicitly
(hypothesis H6, section 2) before anything else is scaled.

### 1.4 Why results are team-level only

- **Regulation.** Under the EU AI Act, AI systems used to evaluate the performance or behaviour
  of workers are high-risk (Annex III, point 4(b)), with obligations scheduled to apply from
  2 December 2027. In France, monitoring tools also raise data-protection (CNIL) and
  works-council (CSE) questions. Not scoring individuals keeps the product out of that category
  by design.
- **Trust.** Developers will not volunteer for a weekly exercise that feeds their performance
  review. Participation is the product.
- **Usefulness.** The leader's decision is about modules (where to invest in documentation,
  pairing, refactoring, ownership), not about ranking people.

The product therefore reports per module, never per person, and only aggregates of at least
three participants (k-anonymity, k = 3).

The local report of who knows the code, `ukemi report` (Q-35), keeps that threshold for drill
results. Its estimate from git history may show that a single person on the current team knows
a module, since that count is the bus factor itself. It shows counts only, never a name, an
e-mail or a pseudonym, and per-person values exist only in memory while the page is computed.

### 1.5 Market and alternatives (checked on 9 December 2026)

| Category | Examples | What they do | Why it does not cover this need |
|---|---|---|---|
| Technical hiring assessments | CoderPad, HackerRank, CodeSignal, Codility | AI-allowed, multi-file projects. HackerRank generates bug-fix and feature tasks from an uploaded client repository (January and April 2026) | Score individual candidates, once, before hiring |
| Employee skills platforms | CodeSignal Agentic Skills Intelligence (October 2026), Codility Skills Intelligence, Pluralsight Skill IQ Suite (October 2026) | Map employee skills from generic assessments or from work data in GitHub, Cursor or Claude | Generic content or inferred from activity; score individuals |
| Developer productivity insight platforms | LinearB, Jellyfish, DX (Atlassian), Swarmia, Faros; Appfire Flow, formerly Pluralsight Flow, reported to shut down in 2027 | Delivery flow, DORA metrics, AI adoption and return on investment; first Gartner Magic Quadrant in 2026 | Measure the work, not whether people understand the code |
| Behavioural code analysis | CodeScene | Code health; knowledge distribution and bus factor inferred from authorship | Authorship no longer shows understanding when agents write the code |
| AI code review | CodeRabbit (USD 100M ARR, November 2026), Greptile, Qodo | Machines verify the code | Do not measure people |
| Codebase understanding | Unblocked, DeepWiki, Swimm | Help people understand the code | Do not check that they did |
| Incident and cyber drills | Uptime Labs, Rootly Academy, Immersive | Drills on fictional systems; prove that companies pay for drills | Not the client's code |
| Chaos engineering | Gremlin, Steadybit | Break infrastructure | Do not test human understanding of code |
| Small direct entrants | git-cognitive, Fathohm | Track unreviewed AI-written code, or map comprehension debt | Early and small; they confirm the need |

**Positioning.** Two axes place each player: which code it works on (generic or the client's
own), and what it measures (the code and the flow, or what people can do). Only Ukemi meets all
four criteria below:

| | Client's own code | Objective test | Recurring | Team-level, no individual score |
|---|---|---|---|---|
| HackerRank | Yes | Yes | No (hiring, once) | No |
| CodeSignal (work data) | Partly | No (inferred from activity) | Yes | No |
| CodeScene | Yes | No (authorship) | Yes | Yes |
| Codility Skills Intelligence | No | Yes | Partly | Partly |
| LinearB, Jellyfish, DX | Yes | No | Yes | Yes |
| **Ukemi** | **Yes** | **Yes** | **Yes** | **Yes** |

**The gap, revised.** Generating exercises from a client's repository is no longer unique:
HackerRank has shipped it for hiring since April 2026. What remains open is the combination of
the four criteria above: recurring, team-level measurement of mastery per module on the
client's own code, sold to the engineering leader rather than to recruiters. The defensible
assets are the buyer relationship, the history of mastery maps and the refusal to score
individuals, not the generator itself.

**Threats, ranked.**

1. **HackerRank.** The repository-to-task engine exists. A product for teams in post, on their
   own repository, would close the technical gap.
2. **CodeSignal.** Moving into employee measurement from work data, per person. In the EU this
   is likely high-risk under Annex III, point 4(b), so Ukemi's team-level design is a selling
   point against it.
3. **CodeScene.** Owns the knowledge-distribution story in Europe, but its authorship proxy
   breaks when agents write the code. Rival, partner or acquirer.
4. **Developer productivity platforms** (LinearB, Jellyfish, DX, Faros). They write about
   comprehension debt without an instrument to measure it. More likely acquirers than rivals:
   Atlassian bought DX for USD 1 billion in 2025.

Sources: [HackerRank, January 2026 release](https://www.hackerrank.com/release/jan-2026),
[HackerRank, Spring 2026 release](https://www.hackerrank.com/release/apr-2026),
[CodeSignal Agentic Skills Intelligence](https://codesignal.com/newsroom/press-releases/codesignals-new-agentic-skills-intelligence-validates-employee-skills-from-the-work-they-actually-do),
[Gartner Magic Quadrant 2026](https://www.gartner.com/en/documents/7804517),
[Waydev on the Appfire Flow shutdown](https://waydev.co/migrating-from-appfire-flow-a-practical-guide-for-engineering-teams/),
[CodeScene knowledge distribution](https://codescene.com/knowledge-distribution),
[The Substrate Collapse](https://arxiv.org/pdf/2606.20882),
[Faros on comprehension debt](https://www.faros.ai/blog/comprehension-debt-in-software-engineering),
[CodeRabbit at USD 100M ARR](https://coderabbit.ai/blog/coderabbit-100-million-arr),
[git-cognitive](https://docs.rs/git-cognitive/).

### 1.6 Business model (hypothesis, not validated; revised 9 December 2026)

**Who pays and why.** The buyer is the engineering leader (CTO, VP Engineering), from the
developer-tools and AI-rollout budget, not the training budget, which is cut first. Ukemi is sold
as the measurement of a risk: keeping a team able to change its own system. In EU financial
entities a second buyer is risk and compliance: DORA Article 13(6) makes digital operational
resilience training compulsory for staff, and Article 5(2)(g) requires the management body to
budget for it. Ukemi is one piece of that evidence, never compliance on its own.

**Value metric.** Active developers on the covered repositories (anyone who committed in the
last 90 days), not participants: exercises are voluntary, and charging per participant would
penalise engagement.

**Price list (to be tested in pilots).**

| Offer | For | Price | Role |
|---|---|---|---|
| Open-source CLI | Any team | Free | Acquisition; proves that code never leaves the client |
| Paid pilot, 3 months | One team, one critical repository, up to 50 developers | EUR 9,000 flat, credited against an annual contract | Proves willingness to pay before the product is complete |
| Team | 10 to 100 developers | EUR 29 per active developer per month, billed annually | Core revenue |
| Enterprise | 100+ developers, regulated sectors | EUR 39 to 49 per active developer per month, on quote | SSO, audit log, DORA evidence pack, self-hosted deployment |

Benchmarks checked on 8 and 9 December 2026: CodeScene EUR 18 and 27 per active author per
month; LinearB USD 29 (Essentials) and 59 (Enterprise) per user per month; Swarmia USD 45 and
55 per developer per month; Secure Code Warrior USD 25,500 per year for 50 users on AWS
Marketplace (USD 42.50 per user per month); Uptime Labs from 60 per user per month. The earlier
hypothesis of EUR 15 to 25 is a pilot price, not a list price.

**Expansion.** Repository by repository, then modules: an onboarding track for new hires, a
quarterly agent-alone baseline report, a DORA evidence pack. A one-off cognitive-debt audit for
acquisitions (technical due diligence) is a possible early source of cash, not the core.

**The real cost for the client is developer time.** 80 developers spending 30 minutes every
week is 40 hours per week, 1.14 full-time equivalents on a 35-hour week, against EUR 27,840 per
year of licence at EUR 29. The team therefore gets one exercise per week, but participation
rotates: each developer takes part about once a month (9.2 hours per week for 80 developers,
0.26 FTE). Sampling is enough for a module-level map.

**Unit economics.** In the MVP the client's CI and AI key run everything, so the cost of goods
is near zero. With Claude Sonnet 5.5 at USD 2 and 10 per million input and output tokens, a
candidate costs about USD 0.36 without caching, and a published exercise USD 0.45 to 1.10
depending on yield: under 1% of revenue for an 80-developer client, even when hosted.

**Getting paid.** Pilots and enterprise: purchase order, annual invoice paid in advance, bank
transfer, licence key by email. Team plan: card payment (Stripe) that delivers a signed licence
key. Later: GitHub Marketplace, which needs a GitHub App and a verified publisher. The licence
key is checked offline; active developers are counted locally from Git history; going over the
limit shows a warning and is settled at the yearly renewal, and never blocks the client's CI.

**Deployment model (target; needs an ADR before any code).** The MVP stays zero-server
(section 1.7). At scale, cloud by default (a GitHub App; exercises generated and judged in
Ukemi's own sandboxes) removes per-client setup, and the current in-CI mode becomes the
self-hosted Enterprise option, as CodeRabbit offers self-hosting in the customer's AWS or GCP
account. Running client code on Ukemi's infrastructure makes sandbox security the first risk.

**Where the venture-scale story is.** As an exercise tool, Ukemi is a feature that HackerRank,
CodeScene or a productivity platform could add; the likely exit is an acquisition (Atlassian
bought DX for USD 1 billion in 2025). The larger hypothesis: the mastery map becomes an input
to agent governance. Agents move fast in modules the team masters; changes in modules nobody
masters require human review or a targeted exercise. Not validated.

**Path to a Series A (illustrative, not a forecast).** At EUR 29 and 80 developers per
customer, a customer brings about EUR 28,000 per year; about 100 customers make EUR 2.9 million
of annual recurring revenue, inside the USD 2 to 5 million range CRV gives for a competitive
B2B SaaS Series A.

**Validation plan and stop criteria (90 days from 9 December 2026).**

1. Technical, 2 weeks: on 3 open-source repositories, at least 70% of exercises valid (H1),
   and an agent alone failing at least one third of them (H6). If the agent alone solves almost
   all of them, this form of the product stops.
2. Market, 6 to 8 weeks: 20 conversations with CTOs or VPs of Engineering of French scale-ups
   with 50 to 300 developers, financial services first, offering the paid pilot and the
   agent-governance angle. Target: 3 signed paid pilots or written commitments with a price.
   Zero out of 20 means stop or pivot.
3. Founder: find a co-founder with a network of engineering leaders and enterprise sales
   experience.

If two of the three fail at day 90, the project stops in this form.

### 1.7 Hard constraints

| Constraint | Consequence for the design |
|---|---|
| Client code must not leave the client's infrastructure, except to the AI provider the client already approved | No vendor server in the MVP; everything runs in the client's GitHub Actions; the client brings its own AI key or endpoint |
| One founder, about 10 hours per week (assumption) | Smallest possible scope; reuse proven tools; no web application |
| Python ecosystem first | Target repositories: Python 3.10 to 3.13 with pytest; the tool itself is written in Python |
| GitHub first | GitHub.com organizations on GitHub Team or Enterprise Cloud (needed for environments and rulesets on private repositories) |
| Test data | Development and testing use only open-source repositories and synthetic fixtures. Code from any employer or client is never used without a signed agreement |

## 2. Stepping back: how to approach this MVP

### 2.1 What the MVP is for

The MVP is an experiment, not a small version of the final product. Its only job is to retire
the assumptions that could kill the company, as cheaply as possible. Three consequences drive the
whole plan:

- **Build the riskiest part first.** The risky part is the exercise engine (can we generate
  exercises that are valid and that measure people, not agents?). GitHub plumbing is well-known
  technology and comes after.
- **Instrument everything a hypothesis needs.** A feature that does not help confirm or refute a
  hypothesis is out of scope.
- **Decide in advance what result would make us stop or change direction** (gates, section 2.4).

### 2.2 Risks, ranked

| Rank | Risk | Why it could kill the company | How the MVP retires it |
|---|---|---|---|
| 1 | **Signal.** An agent alone can solve the exercises from the ticket | The map would measure the AI tool, not the team: no value for the buyer | Agent-alone baseline against human participants (H6) |
| 2 | **Generation quality.** Exercises are invalid, unfair, underspecified or unrealistic | Developers lose trust after two bad exercises | Automatic validation plus human review on a bench (H1) |
| 3 | **Engagement.** Developers do not want to do them | No participation, no data, no product | Pilot with 10 developers (H2, H3) |
| 4 | **Adoption friction.** Security teams refuse it, or installation is too hard | No customers even if the product works | Security attack suite, zero-server design, install test (H5, SEC-*) |
| 5 | **Judge fairness.** Verdicts disagree with human judgment | Disputes, loss of trust | Human review of verdicts (H4) |
| 6 | **Unit cost.** AI cost per exercise too high | Margin | Cost tracking per exercise (H7) |
| 7 | **Generalization.** Works on one repository only | Cannot sell | Bench on three different repositories |

Why rank 2 is a real risk: even carefully curated public benchmarks are noisy. OpenAI reported in
2026 that about 30% of SWE-bench Pro tasks were broken (underspecified prompts, tests too narrow
or too wide), and a 2026 study flagged 23% of SWE-bench Verified tasks as having overspecified
tests despite prior human screening. Automatically generated exercises will be worse unless
validated hard.

### 2.3 Hypotheses and how they are measured

| Id | Hypothesis | Metric and threshold | Measured in |
|---|---|---|---|
| H1 | We can generate valid exercises automatically | At least 70% of exercises that pass automatic validation are rated valid by human review (mean rubric score at least 2.3 out of 3); pipeline yield (validated / generated candidates) is reported | M1 |
| H2 | Exercises fit a short slot | Median time from /start to first passing submission between 20 and 45 minutes | M3 |
| H3 | Developers want more | At least 7 out of 10 participants say they would do another one next week | M3 |
| H4 | The judge is fair | At least 90% agreement between automatic verdicts and a human review of the submitted patches | M3 |
| H5 | A stranger can install it | An admin who has never seen the project installs it in under 30 minutes using the README only | M2 |
| H6 | Exercises measure the team, not the tool | On medium exercises, the human-with-AI pass rate exceeds the agent-alone pass rate by at least 20 percentage points. Stop rule: if the agent alone passes at least 80% of medium exercises, redesign the exercise types before M2 | M1 (agent), M3 (humans) |
| H7 | Unit cost is viable | Median AI cost per published exercise below 1 EUR | M1 |

**Agent-alone baseline (H6).** For each bench exercise, an unattended agent receives only the
ticket and the exercise repository, with the same model the client configured, a 30-minute
wall-clock budget and one attempt. We use mini-swe-agent, the minimal bash-only agent from the
SWE-bench team, because it is a neutral, widely used harness. Its patch is judged by the same
judge.

### 2.4 Build order and gates

| Milestone | What gets built | Gate to pass before the next milestone |
|---|---|---|
| M0 Walking skeleton | Local only, no AI, no GitHub: analyze a repository, inject a bug with LibCST, judge a patch in the sandbox, on one open-source repository | The end-to-end path runs with `sim try` and all data contracts are validated |
| M1 Exercise engine | AI change requests, full validation pipeline, bench on three repositories, human review, agent-alone baseline, cost tracking | Gate A: H1, H6 (agent side) and H7 met. If not, iterate on generation or exercise design; do not start M2 |
| M2 GitHub delivery | Install, publish, /start, privilege-separated judge, report, security attack suite | Gate B: zero successful attacks (SEC tests), H5 met |
| M3 Pilot | Ten developers, at least two exercises each, on copies of the bench repositories in a test organization | Gate C: H2, H3, H4 and the human side of H6. Decision: recruit design-partner companies, or pivot |

If H6 fails, candidate redesigns for the next iteration are: tickets that depend on product
rules stated outside the code, exercises that start from production-like symptoms (logs, failing
jobs), multi-module changes, and verification tasks (find what is wrong in an agent-written
patch). These are out of scope until the data asks for them.

### 2.5 Design principles

1. **Risk first, walking skeleton.** Get a thin end-to-end path working in week one, then deepen
   the riskiest parts.
2. **Boring technology, reused.** Prefer proven tools (pytest, coverage.py, LibCST, age, Docker,
   GitHub Actions) over anything written from scratch.
3. **Functional core, imperative shell.** Decisions are pure functions over immutable data; all
   I/O sits at the edges behind ports (section 5).
4. **Deterministic and reproducible.** Every exercise can be regenerated from the repository
   commit, the seed, the prompt versions and the model identifier.
5. **Least privilege everywhere.** Each token, job and container gets only what it needs
   (section 10).
6. **Validate, never trust.** AI output, repository content, issue comments and participant code
   are all untrusted input.
7. **Measure what the hypotheses need, nothing more.**

### 2.6 Prior art we reuse

| Source | What we take |
|---|---|
| SWE-bench | The task format (issue text plus repository, hidden tests) and the validation vocabulary: FAIL_TO_PASS tests fail before the reference change and pass after it; PASS_TO_PASS tests pass before and after |
| SWE-smith | Synthesizing tasks inside any Python repository by injecting bugs that break existing tests, including procedural AST modifications; its validation logic |
| SWE-bench Verified and SWE-bench Pro reviews | The failure categories for our review rubric: underspecified ticket, tests too narrow (reject valid solutions), tests too wide (check unrelated behaviour), broken environment |
| mini-swe-agent | Neutral harness for the agent-alone baseline |
| GitHub Security Lab, zizmor | Rules for running untrusted pull-request code and for auditing workflows |

## 3. Scope, users and user stories

### 3.1 In and out of the MVP

**In scope.**

- Target repositories hosted on GitHub.com, Python 3.10 to 3.13, tested with pytest.
- Two exercise types: `change_request` (the core type, counted in the mastery map) and
  `injected_bug` (training only, never counted).
- The `sim` command-line tool, a Docker image, two reusable GitHub Actions and the workflow
  templates.
- A sandboxed judge, a mastery map in Markdown, and the bench tooling (`sim bench`) including the
  agent-alone baseline.
- English only, for the product, the exercises and the documentation.

**Out of scope** (see section 16.3 for the full list and the reason for each): web dashboard or
any server, Slack or e-mail notifications, GitHub App, languages other than Python, GitLab or
Bitbucket, environment-fault exercises, hosting a local model, SSO, billing, compliance
reporting.

### 3.2 Roles

| Role | Who | What they do | Access |
|---|---|---|---|
| Admin | Engineering lead or platform engineer at the client | Installs and configures, owns the secrets and the AI key | Admin on the product repository and the exercise repository |
| Participant | Volunteer developer | Solves exercises | Write on the exercise repository only (to push answer branches) |
| Reader | Engineering manager, CTO | Reads the mastery map | Read on the product repository; no access to the exercise repository is needed |
| Operator | The founder, during the MVP | Runs the bench, reviews exercise quality, collects feedback | Own test organization only |

### 3.3 User stories

| Id | Story | Acceptance criteria |
|---|---|---|
| FR-01 | As an admin, I install Simulator on one repository | `sim install` creates the private exercise repository, its rulesets, its judge environment and workflows; `sim doctor` reports every check green; total time under 30 minutes (H5) |
| FR-02 | As an admin, I control which code can be used | Paths in `exclude` never appear in any exercise, prompt or log; `critical_paths` raise the selection weight |
| FR-03 | As an admin, I choose the cadence | A weekly schedule and a manual trigger both produce one exercise; a failed generation publishes nothing and explains why in the job summary |
| FR-04 | As a participant, I discover a new exercise | A GitHub issue in the exercise repository with the ticket, the target time, the rules and how to start |
| FR-05 | As a participant, I start when I want | Commenting `/start` creates my branch `answer/<exercise-id>/<handle>` from the exercise branch and records the start time; a second `/start` is idempotent |
| FR-06 | As a participant, I work with my usual tools | I clone, use any IDE or AI tool, and open a pull request from my answer branch to the exercise branch |
| FR-07 | As a participant, I get an objective verdict | A comment on my pull request within 10 minutes: verdict, hidden tests passed out of total, regressions, duration; never the content of hidden tests |
| FR-08 | As a participant, I learn from it | At most 2 judged attempts; when the exercise closes, the debrief (reference change and explanation) is posted on the exercise issue; posting it earlier would reveal the solution to other participants |
| FR-09 | As a participant, I can contest | `/dispute <reason>` on my pull request marks the attempt as disputed; it is excluded from the map until the operator or admin resolves it |
| FR-10 | As a reader, I see where understanding is thin | A pinned issue in the product repository mirrors MASTERY.md: per module, exercises run, participants, pass rate, median time, trend; no names, no handles, only cells with at least 3 participants |
| FR-11 | As an operator, I measure exercise quality | `sim bench` produces the review sheet, the agent-alone baseline and the cost report for a set of repositories |

**Visibility, stated honestly.** Verdicts are posted on the participant's pull request, so anyone
with access to the exercise repository can see them. The guarantee is that the product never
computes or publishes a per-person score, ranking or history, and that readers see only the
mirrored mastery map in the product repository. Access to the exercise repository SHOULD be
limited to participants. This notice is part of every EXERCISE.md.

### 3.4 Lifecycles

**Exercise:** generated → validated → published → open (accepts /start for 7 days) → closed (no
new starts; open attempts may still be judged for 48 hours) → archived (branches deleted 14 days
after publication; results kept).

**Attempt:** started → submitted → judged (passed, partial or failed) or not_judged (with a
reason) → optionally disputed → reviewed.

## 4. System overview

Everything runs inside the client's GitHub organization, across two repositories: the **product
repository** (the client's existing code) and the **exercise repository** (private, created at
install). There is no server operated by us. The only data that leaves the client's GitHub is
the prompt sent to the AI provider the client configured.

### 4.1 A week in the life of an exercise

1. **Monday, early morning.** The `simulator` workflow in the product repository runs on its
   schedule. It analyzes the repository, picks a module, generates a candidate exercise with the
   AI, validates it by running tests, seals the hidden tests, pushes the exercise branch to the
   exercise repository and opens an issue there. It then refreshes the pinned mastery-map issue
   in the product repository.
2. **Any time during the week.** A participant comments `/start` on the issue. The `start`
   workflow creates their answer branch and records the start time.
3. The participant works locally with any tools, pushes, and opens a pull request from the answer
   branch to the exercise branch.
4. **Judging, in two jobs.** The `judge` workflow (trigger `pull_request_target`) first runs job
   `evaluate`: it decrypts the seal, builds the evaluation tree and runs the tests in a
   locked-down container with no network. A second job, `record`, holds the write permissions: it
   comments the verdict and appends the result. It never touches participant code or secrets.
5. **Nightly.** The `report` workflow recomputes MASTERY.md from all results.
6. **Day 14.** Exercise and answer branches are deleted. Results stay.

### 4.2 Trust zones

| Zone | What runs there | Has access to | Never has access to |
|---|---|---|---|
| Z1 Generation job (product repository, environment `simulator`) | `sim analyze`, `sim generate`, `sim publish`, `sim report --mirror` | Product code, AI key, exercise-repository token | Participant code, the age private key |
| Z2 Evaluate job (exercise repository, environment `judge`) | Seal decryption, evaluation-tree assembly, sandbox orchestration | Age private key, pseudonym salt, read-only GITHUB_TOKEN | Any write permission, the AI key, the network inside the sandbox |
| Z3 Sandbox container | Participant code and the tests | The evaluation tree, the hidden tests, a read-only virtual environment | Network, secrets, tokens, the Docker socket |
| Z4 Record job (exercise repository) | Comment, record result | Write token for the exercise repository | Secrets, participant code |
| Z5 AI provider (client's choice) | Generation prompts | The filtered context pack | Excluded paths, secrets, anything from the exercise repository |

Code written by participants or by the AI never runs outside a sandbox, and the only data
leaving the client's GitHub is the filtered context pack sent to the AI provider the client
chose.

## 5. Architecture

### 5.1 Style

Simulator is a command-line application organized as **ports and adapters** (hexagonal
architecture) with a **functional core and an imperative shell**:

- The **domain** layer holds the rules (eligibility, scoring, validation checks, verdicts,
  aggregation, code mutations) as pure functions over immutable values. It performs no I/O and
  imports nothing from other layers.
- The **application** layer holds one use case per command. A use case orchestrates domain
  functions and calls ports.
- **Ports** are `typing.Protocol` interfaces describing what the application needs from the
  outside world (git, tests, sandbox, AI, GitHub, encryption, clock, randomness).
- **Adapters** implement ports with real technology (git CLI, pytest, Docker, HTTP APIs, age).
- **cli.py** is the composition root: it reads the configuration, builds the adapters and injects
  them into use cases through constructors. No dependency-injection framework.

**Dependency rule (MUST):** domain imports nothing from application, ports, adapters or cli;
application imports domain and ports only; only cli imports adapters. CI enforces this with
import-linter contracts.

Why: the domain rules are where the product's value and risk live; keeping them pure makes them
fast to test exhaustively (including property-based tests). Every external system can be replaced
by a fake, so `sim try` and the whole test suite run without GitHub, Docker or an AI key.

### 5.2 Package layout

```text
src/simulator/
├── __init__.py            # __version__ only
├── __main__.py            # python -m simulator
├── cli.py                 # Typer app and composition root
├── config.py              # .simulator.yml schema and loading
├── domain/                # pure, no I/O
│   ├── models.py          # value objects (frozen, slotted dataclasses)
│   ├── selection.py       # eligibility, score, seeded draw
│   ├── checks.py          # validation checks (FAIL_TO_PASS, PASS_TO_PASS, size, isolation)
│   ├── mutation.py        # LibCST mutation operators
│   ├── verdict.py         # verdict from test results
│   ├── mastery.py         # aggregation with k-anonymity
│   └── errors.py          # exception hierarchy
├── application/           # one module per use case
│   ├── analyze.py  generate.py  validate.py  publish.py
│   ├── start.py    judge.py     record.py    report.py
│   └── bench.py
├── ports/                 # typing.Protocol interfaces
│   └── vcs.py  tests.py  sandbox.py  llm.py  forge.py  crypto.py  clock.py  store.py
├── adapters/
│   ├── git_cli.py  pytest_runner.py  docker_sandbox.py
│   ├── llm_anthropic.py  llm_openai_compatible.py
│   ├── github_rest.py  local_forge.py
│   └── age_crypto.py  system_clock.py  jsonl_store.py
├── contracts/             # pydantic models for every file format (section 11)
├── prompts/               # versioned prompt templates and their output schemas
└── templates/             # workflow files, EXERCISE.md, exercise-repository README
```

### 5.3 Domain model

| Type | Key fields | Notes |
|---|---|---|
| RepoSnapshot | repository, commit, python version | Input of every run |
| TestInventory | test ids, total duration, flaky test ids | From two full runs |
| ModuleProfile | path, lines, coverage, covering tests, fan-in, churn over 90 days, agent share, human touch in 30 days, critical, eligible, ineligibility reasons, score | One per source module |
| ExerciseSpec | id, type, module, title, ticket, difficulty, target minutes, max attempts, test command | Public part of an exercise |
| HiddenSuite | test files, FAIL_TO_PASS ids, PASS_TO_PASS count | Sealed |
| ReferenceChange | unified diff, files touched, lines changed | Sealed |
| SealContents | hidden suite, reference change, debrief, fingerprints of existing tests, generation metadata | Encrypted with age |
| Attempt | exercise id, participant pseudonym, attempt number, started at, submitted at | |
| TestRunResult | outcome per test id, duration, timed out | Parsed from JUnit XML |
| Verdict | outcome, hidden passed, hidden total, regressions, reason | Pure function of TestRunResult and HiddenSuite |
| MasteryRow | module, exercises, participants, pass rate, median minutes, trend | Only emitted when participants are at least 3 |

Internal domain values are frozen, slotted dataclasses. Everything that crosses a boundary
(configuration, files, AI output) is a pydantic v2 model with `extra="forbid"`, converted to
domain values in the application layer.

### 5.4 Ports and adapters

| Port | Responsibility | MVP adapter | Test double |
|---|---|---|---|
| Vcs | Clone, history, churn, commit trailers, archive a tree, apply a diff | git CLI through subprocess (argument lists, never a shell) | Real git in a temporary directory |
| TestRunner | Run pytest with per-test coverage contexts and JUnit output, select tests, enforce timeouts | pytest in a subprocess | Fake returning recorded results |
| Sandbox | Run a command with mounts, resource limits and no network | Docker CLI | Unsafe local runner, allowed only in tests and `sim try --unsafe` |
| Llm | `complete(prompt, output_model) -> (output, usage)` | Anthropic Messages API; any OpenAI-compatible Chat Completions endpoint (OpenAI, Mistral, vLLM, Ollama, gateways) | Scripted fake plus recorded fixtures |
| Forge | Branches, files, issues, comments, pull requests, rulesets, environments | GitHub REST API through httpx | Local file-system forge used by `sim try` |
| Crypto | Seal and unseal | age (X25519) through pyrage | Real implementation with test keys |
| Clock, Rng | Time and seeded randomness | System clock, `random.Random(seed)` | Fixed clock, fixed seed |
| ResultStore | Append and read result records | JSON Lines file on the `results` branch | In-memory list |

### 5.5 Generation pipeline

Generation is an explicit sequence of stages. Each stage takes typed input, returns typed output
and appends a StageReport (status, duration, AI cost, reason) to the run report, so a failed run
always says where and why it stopped.

```text
analyze → select → build_context → propose (AI) → filter → write_tests (AI) → write_reference (AI)
→ validate (runs tests) → review (AI, fresh context) → finalize (ticket, debrief) → seal → publish
```

The stages from propose to review run in a candidate loop: up to `generation.max_candidates`
candidates (default 5) until one passes every check, within `ai.budget_eur`. If none passes,
nothing is published and the run exits with code 1 and a clear summary.

### 5.6 Error model

All errors derive from `SimulatorError`: `ConfigError`, `NotEligible`,
`GenerationFailed(stage, reason)`, `CheckFailed(check, detail)`, `BudgetExceeded`,
`ProviderError(retryable)`, `ForgeError`, `SandboxError`, `SecurityViolation`.

- Adapters translate third-party exceptions into these types at the port boundary; nothing from
  httpx, subprocess or pyrage leaks upward.
- Errors are never swallowed. A caught error is either handled with a stated reason or re-raised
  with context (`raise ... from err`).
- The CLI maps errors to exit codes and writes a human-readable explanation to
  `GITHUB_STEP_SUMMARY` when running in Actions.

| Exit code | Meaning |
|---|---|
| 0 | Success |
| 1 | Expected outcome without result (no eligible module, no valid candidate, budget reached): nothing published |
| 2 | Configuration or prerequisite error |
| 3 | Security violation detected (for example a secret found in the copy, a forbidden file in a submission) |
| 70 | Internal error (bug) |

### 5.7 Runtime dependency budget

The tool runs inside the client's CI with access to its code, so every dependency is attack
surface. Allowed runtime dependencies: typer, pydantic, httpx, libcst, pyrage, jinja2, pyyaml,
defusedxml. Adding one MUST be justified in the pull request (why the standard library is not
enough, maintenance status, licence) and recorded as a lightweight ADR. No LLM framework, no
async runtime: the pipeline is sequential and synchronous.

## 6. Installation and configuration

### 6.1 Prerequisites

| Requirement | Why | Checked by |
|---|---|---|
| GitHub.com organization on GitHub Team or Enterprise Cloud | Environments with deployment-branch policies, rulesets and push rulesets on private repositories | `sim doctor` |
| GitHub-hosted Ubuntu runners (Docker available). Self-hosted runners only if ephemeral and isolated | The judge needs Docker; persistent runners would keep participant code between jobs | `sim doctor` (dry-run job) |
| Product repository on Python 3.10 to 3.13, tested with pytest | Per-test coverage and LibCST support | `sim doctor` |
| Test suite green on the default branch, full run under 10 minutes | Validation runs the relevant tests several times | `sim analyze` |
| Tests need no external service (database, network, cloud) or skip cleanly without it | The sandbox has no network | `sim analyze` (tests that fail without network are excluded) |
| Overall line coverage at least 50% | Hidden tests need well-tested modules to anchor on | `sim analyze` |
| One-command installation of the project and its test dependencies | Reproducible environment in CI and in the sandbox | `sim doctor` |
| An AI provider approved by the client: API key, or URL of an OpenAI-compatible endpoint | Generation | `sim doctor` (one tiny call) |

### 6.2 Setup, step by step

1. Install the tool on the admin's machine: `uv tool install simulator` (or
   `pipx install simulator`).
2. Authenticate with the GitHub CLI as an organization admin (`gh auth login`). `sim` reuses that
   session for installation only; it never stores it.
3. Run `sim install --product acme/billing`. It MUST, and MUST print each step as it does it:
   - generate an age key pair and a 32-byte pseudonym salt in memory;
   - create the private repository `acme/billing-exercises` with the README and the `start` and
     `report` workflows on `main`;
   - create the environment `judge` with deployment branches restricted to `main` and
     `exercise/*`, holding the secrets `SIM_AGE_PRIVATE_KEY` and `SIM_PSEUDONYM_SALT`;
   - create the rulesets of section 10.3 (protected `main`, `exercise/*` and `results`; push
     ruleset blocking `.github/**` and `.simulator/**` for everyone but admins);
   - create the environment `simulator` in the product repository, restricted to the default
     branch;
   - open a pull request in the product repository adding `.simulator.yml` (with the age public
     key) and `.github/workflows/simulator.yml`. The client reviews and merges it: nothing enters
     their repository without review.
4. Create a fine-grained personal access token: resource owner the organization, repository
   access only `acme/billing-exercises`, permissions Contents read and write, Issues read and
   write, Metadata read. Store it as `SIM_EXERCISES_TOKEN` in the `simulator` environment, with
   the AI key as `SIM_LLM_API_KEY`.
5. Run `sim doctor --product acme/billing`. Every check MUST be green before the first run.
6. Trigger the `simulator` workflow manually with `dry_run: true`: it generates and validates an
   exercise and shows its title and statistics in the job summary, without publishing and without
   revealing hidden tests. Then trigger a real run.
7. Invite participants to `acme/billing-exercises` with the Write role. Do not invite readers
   there.

### 6.3 Secrets

| Name | Where | Content | Used by |
|---|---|---|---|
| SIM_LLM_API_KEY | Product repository, environment `simulator` | AI provider key (empty for a keyless local endpoint) | `sim generate` |
| SIM_EXERCISES_TOKEN | Product repository, environment `simulator` | Fine-grained token limited to the exercise repository | `sim publish`, `sim report --mirror` |
| SIM_AGE_PRIVATE_KEY | Exercise repository, environment `judge` | age secret key | Job `evaluate` only |
| SIM_PSEUDONYM_SALT | Exercise repository, environment `judge` | 32 random bytes, hex | Job `evaluate` only |

The private key and the salt are generated by `sim install`, written directly to GitHub through
the API and never displayed, logged or written to disk. A backup copy is optional and only on
explicit request (`--export-keys <path>`, file mode 0600).

### 6.4 Configuration file .simulator.yml

```yaml
version: 1
language: python
python: "3.12"
install: pip install -e ".[test]"
sources: [src]
tests:
  command: pytest -q
  paths: [tests]
  timeout_minutes: 10
critical_paths: ["src/payments/**", "src/auth/**"]
not_critical: ["src/reporting/**"]
exclude: ["src/legacy/**", "**/migrations/**"]
areas:
  - name: Payments
    paths: ["src/payments/**"]
exercises:
  types: [change_request, injected_bug]
  target_minutes: 30
  max_attempts: 2
  open_days: 7
  module_cooldown_weeks: 4
exercise_repository: acme/billing-exercises
seal:
  public_key: "age1..."
generation:
  max_candidates: 5
ai:
  provider: anthropic            # anthropic | openai_compatible
  model: "<model id>"
  base_url: null                 # required when provider is openai_compatible
  budget_eur: 1.0                # hard cap per run
  price_eur_per_mtok: {input: 3.0, output: 15.0}
known_agents: [Claude, Copilot, Cursor, Codex, Devin]
privacy:
  min_group_size: 3
```

| Key | Type | Default | Meaning |
|---|---|---|---|
| version | int | required | Schema version; only 1 exists |
| language | enum | python | Only python in the MVP |
| python | string | required | Python version used in CI and in the sandbox |
| install | string | required | Command that installs the project and its test dependencies |
| sources | list of paths | required | Roots of the code that exercises may touch |
| tests.command | string | `pytest -q` | Base test command; sim appends its own flags |
| tests.paths | list of paths | `[tests]` | Test directories; never modifiable by participants |
| tests.timeout_minutes | int | 10 | Hard limit for one full run |
| critical_paths | list of globs | `[]` | Raise the selection weight; the local report treats the areas they touch as must-not-fail (Q-36) |
| not_critical | list of globs | `[]` | Areas the local report suggested as must-not-fail and the team dismissed (Q-36) |
| exclude | list of globs | `[]` | Never selected, never sent to the AI, never copied |
| areas | list of `{name, paths}` | `[]` | Named parts of the code the local report shows, each module in the first area whose glob covers it; by default, one area per top-level package or module (Q-36) |
| exercises.types | list of enums | `[change_request]` | Allowed types |
| exercises.target_minutes | int | 30 | Target solving time, shown to participants |
| exercises.max_attempts | int | 2 | Judged submissions per participant and exercise |
| exercises.open_days | int | 7 | Days during which /start is accepted |
| exercises.module_cooldown_weeks | int | 4 | A module is not selected again before this delay |
| exercise_repository | string | required | owner/name of the private exercise repository |
| seal.public_key | string | required | age recipient (`age1...`) |
| generation.max_candidates | int | 5 | Candidates tried per run |
| ai.provider | enum | required | `anthropic` or `openai_compatible` |
| ai.model | string | required | Model identifier, recorded in every exercise |
| ai.base_url | URL or null | null | Endpoint for `openai_compatible` |
| ai.budget_eur | float | 1.0 | Hard cap on AI spend per run; generation stops when reached |
| ai.price_eur_per_mtok | object | required | Prices used for cost accounting |
| known_agents | list of strings | as shown | Names matched in Co-authored-by trailers to estimate the agent share |
| privacy.min_group_size | int, at least 3 | 3 | Minimum participants for a cell to appear in the mastery map |

The file is parsed with `yaml.safe_load` into a pydantic model that rejects unknown keys,
normalizes paths and validates every glob. `sim doctor` prints the effective configuration.

## 7. Generation side

These commands run in the product repository's CI (zone Z1), in this order: `sim analyze`,
`sim generate`, `sim publish`. `sim run` chains the three and is what the workflow calls.

### 7.1 Analyze (sim analyze)

Produces `analysis.json` (section 11.1): the state of the repository and the module chosen this
week.

1. Install the project with `install` in a fresh virtual environment; record the Python version
   and `pip freeze` in the run report.
2. Run the full suite twice with JUnit output. A test whose outcome differs between runs, or that
   fails, is flaky and excluded from every later step. If the suite is red, or more than 5% of
   tests are flaky, exit 1 (NotEligible).
3. Run once more with `--cov=<sources> --cov-context=test`, then
   `coverage json --show-contexts`, to know which test executes which line.
4. Discover modules: every `.py` file under `sources`, minus `exclude`, test files, and
   `__init__.py` files under 10 lines.
5. Build a ModuleProfile per module:
   - `lines`: non-blank, non-comment lines (from ast and tokenize);
   - `coverage` and `covering_tests` (tests that execute at least one line of the module);
   - `fan_in`: number of modules that import it (static import graph from ast);
   - `churn_90d`: commits touching it in the last 90 days;
   - `agent_share`: share of its current lines last changed by a commit carrying a
     `Co-authored-by` trailer that matches `known_agents` (`git blame --porcelain` on HEAD; Git AI
     notes under `refs/notes/ai` are used when present);
   - `human_touch_30d`: true if a commit without such a trailer touched it in the last 30 days;
   - `critical`: matches `critical_paths`.
6. Eligibility: coverage at least 0.5, at least 3 non-flaky covering tests, between 30 and 800
   lines, not selected in the last `module_cooldown_weeks`. Each ineligible module records its
   reasons.
7. Score each eligible module: `score = (1 + 2c) × (0.5 + a) × (1.5 − h) × ln(2 + f)`, with
   c = critical (0 or 1), a = agent share (0 to 1), h = human touch in 30 days (0 or 1),
   f = fan-in. Critical, agent-written, untouched and widely used modules come first.
8. Draw one module with probability proportional to its score, using `random.Random(seed)` where
   `seed = sha256("<owner/repo>:<ISO year>-W<ISO week>:<run index>")`. The same commit and week
   always give the same module (reproducibility); the run index changes it for a manual rerun.

**AC-ANALYZE-1:** two runs on the same commit and seed produce byte-identical `analysis.json`
(timestamps excluded). **AC-ANALYZE-2:** total duration under three times the suite duration plus
two minutes.

### 7.2 Generate a change request (sim generate, type change_request)

**Context pack.** What the AI sees, assembled in this priority order until 60,000 characters: the
target module in full; its covering tests in full; signatures and docstrings (no bodies) of the
modules it imports and of those importing it; the first 2,000 characters of the README; the list
of file paths. Excluded paths never appear. The pack is scanned with gitleaks before any AI call;
a finding aborts the candidate (SecurityViolation).

**Candidate loop**, at most `generation.max_candidates` times, within `ai.budget_eur`:

1. **P1 propose.** Five change ideas for the module, each with a title, the business motivation,
   the expected behaviour, the public entry points involved and an estimated size.
2. **Filter (deterministic).** Reject ideas that touch private names only, exceed the size window,
   need a new dependency, network or file I/O, or resemble a previously published exercise
   (normalized-title token overlap above 0.6). Keep the first survivor.
3. **P2 hidden tests.** pytest tests in `tests/_sim/` that test behaviour through the public
   interface only. At least 3 tests MUST be FAIL_TO_PASS.
4. **P3 reference change.** A unified diff implementing the idea, inside `sources` only.
5. **Validate** with the checks below. Any failure discards the candidate, with the reason
   recorded.
6. **P4 ticket.** Written like a real issue from a tech lead: context, expected behaviour,
   acceptance criteria in prose, constraints. It names the business concept, not file paths or
   test names.
7. **P6 review**, in a fresh context, against the rubric of section 9.4. Accept only if every
   criterion scores at least 2 out of 3 and the reviewer does not reject.
8. **P7 blind solve** (signal, not gate, in M1): one attempt to implement the ticket without
   seeing tests or reference; the result is judged and recorded as an early estimate of agent
   solvability (H6).
9. **P5 debrief.** What the reference change does, why, the role of the module and the usual
   pitfalls.

**Validation checks (all MUST pass).**

| Id | Check | Rule |
|---|---|---|
| C1 | Applies cleanly | The reference diff applies to HEAD and touches only files under `sources`, never tests |
| C2 | Tests parse | Every hidden test file parses (`ast.parse`) and is collected by pytest once the reference is applied |
| C3 | FAIL_TO_PASS before | On the base tree, every FAIL_TO_PASS test fails or errors |
| C4 | Passes after, stably | With the reference applied, every hidden test passes, three runs in a row |
| C5 | PASS_TO_PASS | With the reference applied, the full existing suite (minus flaky tests) still passes |
| C6 | Size | Reference change between 5 and 80 changed lines, in 1 to 3 files |
| C7 | Public interface only | Hidden tests access no name starting with `_`, do not patch module internals and do not read source files (AST check) |
| C8 | Isolation | Hidden tests pass in the sandbox with no network, in under 60 seconds in total, writing only to `tmp_path` |
| C9 | No leak in the ticket | The ticket contains no hidden-test name and no added line of 20 or more characters from the reference diff |
| C10 | Review | P6 accepts (section 9.4) |
| C11 | Budget | Cumulative AI cost of the run at most `ai.budget_eur` |

**Difficulty:** easy if the reference touches 1 file and fewer than 15 lines; hard above 40 lines
or with 3 files; medium otherwise.

### 7.3 Generate an injected bug (type injected_bug, training only)

No AI is required (M0 uses this path). LibCST mutation operators on lines covered by at least one
test: comparison swap (`<` and `<=`, `==` and `!=`), boolean swap (`and` and `or`), off-by-one on
`range` and slice bounds, negated condition, removed early-return guard, constant flip (0 and 1,
True and False).

1. Enumerate mutation sites in the module, in seeded random order.
2. Apply one mutation and run the covering tests. Keep the mutant only if 1 to 5 tests detect it:
   zero means equivalent or untested, more than five means too obvious.
3. The detecting tests are removed from the participant's copy and become the hidden
   FAIL_TO_PASS suite; the remaining tests stay visible.
4. The ticket is a user-style bug report. With AI enabled, P4 writes it from the failing
   assertions; without AI, a template lists the observable symptom from the detecting tests'
   names and docstrings.

**Why training only:** the participant can diff the exercise against the real repository and find
the mutation in seconds. These exercises never count in the mastery map.

### 7.4 Publish (sim publish)

1. Check that the exercise repository is private. If it is public, exit 3.
2. Export the product tree at HEAD with `git archive` into a temporary directory.
3. Remove `.github/`, other CI files (`.gitlab-ci.yml`, `.circleci/`, `Jenkinsfile`,
   `azure-pipelines.yml`), `.env*`, `*.pem`, `*.key`, `id_rsa*`, everything matching `exclude`,
   and (for injected bugs) the detecting tests.
4. Scan the result with gitleaks. Any finding: exit 3, report file paths only, never the matched
   value.
5. Apply the scenario (the mutation for an injected bug; nothing for a change request, whose
   starting point is the current code).
6. Add `EXERCISE.md` (ticket, target time, rules, visibility notice, how to start),
   `.simulator/exercise.json`, `.simulator/seal.age` and `.github/workflows/judge.yml` rendered
   from the template of the installed tool version.
7. Commit everything as a single commit with no parent history on `exercise/<id>`, and push it
   with `SIM_EXERCISES_TOKEN`.
8. Open the issue `[Exercise <id>] <title>` with the ticket and the `/start` instructions, label
   `simulator-exercise`.
9. On failure after step 7, run compensating actions (delete the branch and the issue) and exit
   non-zero. Publishing an id that already exists is a no-op (idempotent).

**Exercise id:** `<ISO year>-W<ISO week>-<first 4 hex characters of sha256(seed + module path)>`,
for example `2026-W51-a1b2`.

## 8. Participant side

These commands run in the exercise repository's CI. The `start` and `report` workflows live on
`main`; the `judge` workflow lives on each exercise branch, rendered by `sim publish`. Both places
are protected by rulesets, so participants cannot change them.

### 8.1 Start (sim start, workflow start, trigger issue_comment)

1. The comment body is untrusted. It reaches the code only through an environment variable, never
   through `${{ }}` interpolation in a `run:` script, and is parsed in Python: the first line,
   stripped, must equal `/start` (or `/dispute <reason>` on a pull request, section 8.6).
2. Accept only if the issue carries the label `simulator-exercise`, the exercise is open, and the
   commenter has write permission (checked through the API, not only `author_association`).
3. Create `answer/<id>/<login>` from the exercise branch head, then add an empty commit
   `sim: start <id> <login>` through the API. Commits created through the API with the workflow
   token are authored by `github-actions[bot]` and marked verified by GitHub; this commit is the
   trusted start time.
4. Reply with the branch name, the clone command, the target time and the rules. A second
   `/start` from the same person replies with the existing branch (idempotent).

### 8.2 Submit

The participant opens a pull request from `answer/<id>/<login>` to `exercise/<id>`. Draft pull
requests are never judged: participants work in draft and mark the pull request ready for review
to submit. Every new head commit judged is one attempt; the same commit is never judged twice.
After `max_attempts`, further pushes receive a comment and are not judged.

### 8.3 Judge, job evaluate (environment judge, contents: read only)

1. **Validate the event.** The base branch matches `exercise/<id>`; the head branch matches
   `answer/<id>/<login>`; the head repository is this repository (forks are rejected); `<login>`
   equals the pull-request author; the pull request is not a draft; attempts remain; the exercise
   is not archived; a verified start commit by `github-actions[bot]` exists on the head branch.
2. **Read the submission as data.** Check out the exercise branch (trusted). Fetch the head commit
   into the same clone without checking it out (`git fetch --no-tags origin <head_sha>`), list
   changed paths with `git diff --name-status <base_sha> <head_sha>`, and read allowed files with
   `git show <head_sha>:<path>`. No hook, no build, no code from the head runs on the runner.
3. **Apply the file policy.** Allowed: added, modified or deleted files under `sources`, excluding
   test files. Forbidden: anything under `tests.paths` or `tests/_sim/`, any `conftest.py`,
   `pytest.ini`, `pyproject.toml`, `setup.cfg`, `setup.py`, `tox.ini`, `requirements*.txt`,
   `.github/`, `.simulator/`, `sitecustomize.py`, `usercustomize.py`, `*.pth`, and any path
   outside `sources`. A forbidden change gives `not_judged (forbidden_file)` listing the paths; no
   attempt is consumed.
4. **Static suspicion check** on the changed source files (AST): importing pytest, `_pytest` or
   `unittest.mock` in non-test code, assigning to `sys.modules`, patching builtins, calling
   `os._exit`, registering `atexit` handlers, `sys.settrace` or `sys.setprofile`, or reading files
   under the test paths. A hit gives `not_judged (suspicious_code)`, flagged for human review; no
   attempt is consumed.
5. **Build the evaluation tree:** the exercise tree, plus the allowed files from the head, plus
   the hidden tests decrypted from `.simulator/seal.age` into `tests/_sim/`. `SIM_AGE_PRIVATE_KEY`
   is read once, removed from the process environment and never passed to any subprocess
   (section 12.1).
6. **Build the environment** from the exercise tree only (never from the submission), inside the
   pinned Python image, with network: a virtual environment at `/venv` created with the `install`
   command.
7. **Run the tests in the sandbox** (flags in section 10.4): hidden tests plus the full existing
   suite, one run, JUnit written to a dedicated output mount, `tests.timeout_minutes` as a hard
   limit. Standard output and error of the container are discarded: hidden-test content can
   appear in assertion messages and MUST NOT reach any log.
8. **Parse the JUnit file** with defusedxml (at most 5 MB; larger means failed with reason
   `output_too_large`). Hidden tests that failed are re-run once; a test that passes on the re-run
   counts as passed and the verdict is flagged `unstable`.
9. **Compute the verdict** (pure function, section 8.5) and the duration (judge start time minus
   the start commit time).
10. **Output a small JSON verdict** (section 11.4) as the job output: exercise id, attempt,
    pseudonym, outcome, counts, duration, flags. It contains no test name and no test content.
    The pseudonym is HMAC-SHA256(`SIM_PSEUDONYM_SALT`, login), first 16 hex characters.

### 8.4 Judge, job record (no environment, no secrets)

Permissions `contents: write`, `pull-requests: write`, `issues: write`. It checks out nothing and
never touches participant code.

1. Validate the verdict JSON against its pydantic model (strict types, bounded integers): it was
   derived from participant-influenced output.
2. Post one comment per attempt on the pull request: outcome, hidden tests passed out of total,
   number of regressions, duration, attempts left, and the reminder that the debrief comes when
   the exercise closes.
3. Append the result record (section 11.4) to `results.jsonl` on the `results` branch through the
   Contents API. On a conflict (another judge wrote first), re-read and retry, at most 5 times.

The workflow uses a concurrency group per pull request so that two pushes to the same pull
request are judged one after the other.

### 8.5 Verdicts

| Outcome | Condition | Consumes an attempt |
|---|---|---|
| passed | All hidden tests pass and no regression | Yes |
| partial | At least half of the hidden tests pass and no regression, or all hidden tests pass with at least one regression | Yes |
| failed | Anything else, including a timeout caused by the submission | Yes |
| not_judged | Draft, forbidden file, suspicious code, no start commit, exercise archived, no attempts left, infrastructure error (retried once automatically) | No |

A **regression** is an existing, non-flaky test that passes on the exercise branch and fails with
the submission.

### 8.6 Disputes

`/dispute <reason>` on one's own pull request adds the label `disputed` and appends a dispute
record. Disputed attempts are excluded from the map until a repository admin comments
`/resolve upheld` or `/resolve overturned`. In the MVP the operator reviews every dispute and logs
the cause, which feeds the exercise-quality analysis.

The reason MUST be one of the codes `tests_too_narrow`, `tests_too_wide`, `ticket_unclear`,
`environment` or `other`, optionally followed by a comment. Only the code is stored in the dispute
record; the comment stays on the pull request.

### 8.7 Close, debrief and erasure (jobs of the report workflow)

Each nightly run closes the exercises past `open_days`. Job `reveal` (environment `judge`,
`contents: read`) decrypts the seal and outputs the debrief; job `post` (`issues: write`, no
secrets) posts it on the exercise issue and closes the issue. Open attempts are still judged for
48 hours after closing.

**Erasure:** an admin dispatches `report` with the input `forget_login`; job `forget` (environment
`judge`) computes the pseudonym and appends a tombstone record, after which every record with that
pseudonym is ignored and removed at the next compaction. Every `workflow_dispatch` entry point
MUST first check that the triggering actor is a repository admin: participants have write access
and could otherwise dispatch workflows (SEC-16).

### 8.8 Report (sim report, workflow report, nightly on main)

1. Read `results.jsonl`. Keep only records added by commits that GitHub marks as verified and
   whose author is `github-actions[bot]`; count and report anything else as tampering.
2. Exclude `injected_bug` exercises, `not_judged` attempts and unresolved disputes.
3. For each participant and exercise, keep the best outcome across attempts. Per module compute:
   exercises run, distinct participants, pass rate, median minutes to pass, and the trend over the
   last four weeks (up or down when the pass rate moves by more than 10 points).
4. Show a cell only when it aggregates at least `privacy.min_group_size` participants; otherwise
   write "not enough data".
5. Write `MASTERY.md` to the `results` branch.

**Mirror.** In the product repository, the weekly run calls `sim report --mirror`: it reads
MASTERY.md with `SIM_EXERCISES_TOKEN` and updates a single pinned issue, "Simulator: mastery map",
with the workflow token. Readers never need access to the exercise repository.

**Housekeeping.** The weekly run in the product repository also deletes exercise and answer
branches older than 14 days, using `SIM_EXERCISES_TOKEN` (the rulesets let only admins delete
exercise branches).

Example of MASTERY.md:

| Module | Exercises | Participants | Pass rate | Median time | Trend (4 weeks) |
|---|---|---|---|---|---|
| src/payments/refunds.py | 3 | 7 | 43% | 38 min | down |
| src/auth/sessions.py | 2 | 5 | 80% | 24 min | flat |
| src/billing/invoices.py | 1 | 2 | not enough data | not enough data | |

## 9. AI layer

### 9.1 The port

```python
class Llm(Protocol):
    def complete(
        self,
        prompt: RenderedPrompt,          # id, version, system, user, cache hints
        output_model: type[T],           # pydantic model the answer must satisfy
        *,
        temperature: float,
        max_output_tokens: int,
    ) -> Completion[T]: ...              # parsed output, usage, cost_eur, model, latency
```

The AI never gets tools, never browses and never executes anything. It returns text that is
parsed into a pydantic model; everything it produces is treated as untrusted input.

### 9.2 Adapters and call rules

- `anthropic`: the Messages API through httpx. `openai_compatible`: Chat Completions on any
  compatible endpoint (OpenAI, Mistral, vLLM, Ollama, internal gateways). Each adapter uses the
  provider's native JSON-schema structured output when available and falls back to plain JSON
  instructions otherwise.
- **Validation:** every answer is validated against its output model. On failure, one repair call
  sends back the validation error; a second failure discards the candidate.
- **Temperatures:** 0.7 for P1 (diversity of ideas), 0.0 for P6 (review), 0.2 for everything else.
- **Timeouts and retries:** 120 seconds per call; at most 2 retries with exponential backoff and
  jitter, only for timeouts, HTTP 429 and 5xx; `retry-after` is honoured. Other errors are not
  retried.
- **Budget:** before each call, an estimate (characters divided by 4, times the configured prices)
  must fit in what remains of `ai.budget_eur`; after each call the real usage is accounted.
  BudgetExceeded ends the candidate loop.
- **Caching:** the context pack is placed first in every prompt so providers that cache prompt
  prefixes can reuse it across the calls of a run.
- **Logging:** prompt id and version, model, tokens, cost, latency and outcome. Never the content
  of a prompt or a completion, because both contain client code. The only exception is
  `sim bench --record`, which writes them to a local directory on the operator's machine, for
  open-source bench repositories only.
- **Reproducibility:** model id, prompt versions, temperatures and seed are stored in the run
  report and in the seal metadata.

### 9.3 Prompts

| Id | Name | Sees | Returns |
|---|---|---|---|
| P1 | propose_changes | Context pack, titles of past exercises | Five ideas: title, motivation, expected behaviour, entry points, estimated lines, realism note |
| P2 | write_hidden_tests | Chosen idea, context pack | Test files under `tests/_sim/` and the list of FAIL_TO_PASS test ids |
| P3 | write_reference | Idea, context pack, hidden tests | A unified diff limited to `sources` |
| P4 | write_ticket | Idea, hidden tests, a summary of the reference (not the diff) | Ticket in Markdown: context, expected behaviour, acceptance criteria, constraints |
| P5 | write_debrief | Idea, reference diff, module | Debrief in Markdown |
| P6 | review_exercise | Ticket, hidden tests, reference diff, module (fresh context) | Rubric scores, verdict, reasons |
| P7 | blind_solve | Ticket and context pack only | A unified diff |

Each prompt lives in `src/simulator/prompts/<name>/v<N>.md.j2` with its output model in
`schema.py`. Any wording change creates a new version and an entry in `prompts/CHANGELOG.md`. Old
versions stay so past exercises remain reproducible.

### 9.4 Review rubric (P6)

Scores from 1 (bad) to 3 (good). An exercise is accepted only if every criterion scores at least 2
and the verdict is accept.

| Id | Criterion | Question |
|---|---|---|
| R1 | Complete specification | Can everything the hidden tests check be inferred from the ticket and the code? |
| R2 | Not too narrow | Would any reasonable implementation that satisfies the ticket pass the tests? |
| R3 | Not too wide | Do the tests check only the requested behaviour and existing public behaviour? |
| R4 | Realism | Is this a plausible ticket for this code base? |
| R5 | Size | Is it doable in the target time by a Python developer using AI tools, while still requiring an understanding of the module? |
| R6 | No leak | Does the ticket avoid revealing the implementation? |

The same rubric is used by human reviewers on the bench (H1), which lets us measure how well P6
agrees with humans.

### 9.5 Evaluating prompts

Prompts are code and are tested like code:

- Unit tests use a scripted fake and recorded fixtures; no unit test calls a real provider.
- **Golden set:** about 30 frozen context packs from the bench repositories, with human labels.
  `sim bench --eval` reports validity rate, P6-versus-human agreement, yield and cost.
- **Regression gate:** a new prompt version is merged only if it does not reduce the validity rate
  on the golden set by more than 5 points and does not raise the median cost by more than 20%.

### 9.6 Prompt injection and AI-generated code

Repository content (comments, docstrings, README) may contain instructions aimed at the AI.
Defences:

1. Repository content is wrapped in delimiters carrying a random per-call nonce, and the system
   prompt states that everything inside is data, never instructions.
2. Outputs are constrained by schemas and checked by deterministic rules (section 7.2).
3. **AI-generated code is never executed on a runner that holds secrets.** All validation runs
   (C2 to C8), and the blind solve, execute inside the sandbox with no network and no secrets,
   exactly like participant code. This is requirement SEC-07.
4. Secrets are not in the context: the AI key is never part of a prompt, excluded paths are never
   read, and the context pack is scanned with gitleaks before sending.

### 9.7 Cost model (estimate to be verified by H7)

Per candidate, the calls total roughly 120,000 input tokens and 12,000 output tokens. Assuming
3 EUR per million input tokens and 15 EUR per million output tokens, that is about 0.55 EUR per
candidate before caching. If half of the candidates survive validation, a published exercise costs
about 1 EUR, so H7 is tight. Levers, in order: prompt-prefix caching, a cheaper model for P1 and
P5, skipping P7 outside the bench, and shrinking the context pack.

## 10. Security, privacy and compliance

Security is a sales prerequisite: a security team will read this section before allowing the tool
near their code. Every requirement below has an automated test or an attack in the suite of
section 15.4.

### 10.1 Assets and actors

**Assets:** the client's source code; the hidden tests and reference changes (integrity of
exercises); the secrets (AI key, exercise token, age key, salt); participants' identities and
results; the integrity of the mastery map.

**Actors considered:** a curious or cheating participant with write access to the exercise
repository; hostile content inside the repository (prompt injection, a malicious dependency); the
AI provider (bound by the client's own contract); an outside attacker targeting the tool's supply
chain. Out of scope: an administrator of the client's organization, who can read every secret and
every repository by design.

### 10.2 Threats and requirements

| Id | Threat | Requirement (MUST) | Verified by |
|---|---|---|---|
| SEC-01 | A participant reads the hidden tests | Hidden tests exist in the exercise repository only inside the age seal. The key is an environment secret of `judge`, whose deployment branches are `main` and `exercise/*`, both writable by admins only. A push ruleset blocks any change under `.github/**` and `.simulator/**` by non-admins, so participants cannot add a workflow | Attacks AT-01, AT-02 |
| SEC-02 | Participant code steals secrets or tokens while being judged | Participant code runs only inside the sandbox (no network, no secrets, no token). The evaluate job has `contents: read` only; the key is read once by the tool and never passed to a subprocess; write permissions live in `record`, which never touches participant code | AT-03 |
| SEC-03 | Hidden tests leak through logs or comments | Container output is discarded; JUnit is parsed for counts only; comments carry no test name or content | AT-04 |
| SEC-04 | A participant subverts the test runner through configuration | The evaluation tree is the exercise tree plus allowed source files only (forbidden list in section 8.3) | AT-05, AT-06 |
| SEC-05 | A participant fakes a pass from inside source code | Static suspicion check; residual risk accepted (10.6) | AT-07 |
| SEC-06 | Script injection through comments, branch names or titles | Untrusted event fields reach scripts only through `env:` and are validated in Python; zizmor reports zero findings on every template | zizmor in CI, AT-08 |
| SEC-07 | AI-generated code runs where secrets live | Every execution of generated tests, reference changes and blind solves happens in the sandbox. Architecture test: the validation use case can only reach the Sandbox port to run code | Unit and architecture tests |
| SEC-08 | Secrets in the client code are copied to the exercise repository | Cleaning list plus gitleaks gate before any push (section 7.4) | AT-09 |
| SEC-09 | Excluded or secret content is sent to the AI | `exclude` enforced when building the context pack; gitleaks scan of the pack | Unit tests |
| SEC-10 | Results are tampered with | Only verified commits authored by `github-actions[bot]` count; ruleset forbids force-push and deletion on `results` | AT-10 |
| SEC-11 | Code from a fork is judged | Fork pull requests rejected; the head is fetched as data, never checked out with `actions/checkout`; forking disabled on the exercise repository | AT-11 |
| SEC-12 | The tool's own supply chain is compromised | Actions pinned by full commit SHA; sandbox and tool images pinned by digest; release images carry GitHub artifact attestations (build provenance) and an SBOM; Dependabot; minimal dependencies (5.7) | Release checklist |
| SEC-13 | Tokens have more rights than needed | Workflow-level `permissions: {}`, job-level minimum grants; exercise token limited to one repository and three permissions | zizmor, `sim doctor` |
| SEC-14 | Personal data is exposed | HMAC pseudonyms; aggregates only with at least 3 participants; retention limits (10.5) | Unit tests |
| SEC-15 | A submission exhausts resources | Sandbox limits on CPU, memory, processes, time and output size | AT-12 |
| SEC-16 | A participant triggers privileged workflows | Every `workflow_dispatch` path checks that the actor is an admin; judging is idempotent per head commit, so re-runs change nothing | AT-13 |

### 10.3 GitHub hardening (applied by sim install, checked by sim doctor)

- Exercise repository private, forking disabled.
- Rulesets on the exercise repository: `main` and `exercise/*` restrict creation, update and
  deletion and block force pushes, with admins as the only bypass role; `results` blocks deletion
  and force pushes (the workflow token appends normally); a push ruleset restricts the paths
  `.github/**` and `.simulator/**` to admins.
- Environments: `judge` (exercise repository) deploys only from `main` and `exercise/*`;
  `simulator` (product repository) deploys only from the default branch.
- Every workflow sets `permissions: {}` at the top and grants the minimum per job. The
  organization's default workflow token permission SHOULD be read-only.
- Every action is pinned by full commit SHA with the version in a comment; Dependabot updates them.
- Every checkout sets `persist-credentials: false`. The pull-request head is never checked out
  with `actions/checkout`.
- Untrusted fields (comment body, branch names, titles) are passed only through `env:`.
- Templates MUST pass zizmor with zero findings; the tool's own CI enforces it.

### 10.4 Sandbox specification

```bash
timeout --kill-after=10s "${TIMEOUT}" docker run --rm \
  --network none \
  --user 10001:10001 \
  --cap-drop ALL \
  --security-opt no-new-privileges \
  --read-only \
  --tmpfs /tmp:rw,nosuid,nodev,size=512m \
  --pids-limit 256 \
  --memory 2g --memory-swap 2g \
  --cpus 2 \
  --ulimit nofile=1024:1024 \
  -e PYTHONDONTWRITEBYTECODE=1 \
  -v "${TREE}:/work:ro" \
  -v "${VENV}:/venv:ro" \
  -v "${OUT}:/out:rw" \
  -w /work \
  "python:3.12-slim@sha256:<digest pinned per release>" \
  /venv/bin/python -m pytest -p no:cacheprovider -q --junitxml=/out/junit.xml
```

The Docker socket is never mounted. The output directory is checked against a 5 MB cap. Tests
write only to `/tmp` (pytest's `tmp_path`). The virtual environment is built in the same image,
with network, from the exercise tree only.

### 10.5 Privacy

- **Data processed:** GitHub logins (inherent to branches and comments), pseudonyms, timestamps,
  outcomes. Pseudonymized data is still personal data under the GDPR.
- **Roles:** the client is the controller. In the MVP the vendor runs no server and processes no
  personal data.
- **Purpose limitation:** voluntary training and team-level insight. The README, EXERCISE.md and
  the licence's acceptable-use terms state that results MUST NOT be used to evaluate individuals.
- **Minimization and retention:** answer and exercise branches deleted after 14 days; result
  records kept 12 months, then reduced to per-module aggregates.
- **Erasure:** section 8.7.
- **Information:** the tool ships a participant notice template and a works-council (CSE)
  information template for French clients.

### 10.6 Accepted residual risks

| Risk | Why it is accepted in the MVP | Later mitigation |
|---|---|---|
| Admins can read everything | Inherent to running inside the client's organization | None needed: they own the data |
| A determined participant can fool the judge from inside imported code | No individual stakes; suspicious and unusually fast passes are reviewed | Run hidden tests in a separate process that imports the code under a restricted loader |
| A kernel-level container escape would expose that repository's age key | GitHub-hosted runners are ephemeral virtual machines; the impact is limited to exercise integrity | gVisor (runsc) runtime |
| Verdict comments are visible to all exercise-repository members | GitHub has no private comments | A GitHub App with private delivery (v0.2) |
| Participants can cancel or re-run others' workflow runs | Nuisance only; judging is idempotent | GitHub App |

### 10.7 Compliance

- **EU AI Act.** Intended purpose: voluntary training and team-level insight. The judge is a
  deterministic test run, not an AI model; AI only generates exercise content. No individual
  evaluation, no ranking. A legal review of this position is required before the first paid pilot
  (section 16.4).
- **GDPR and French labour law.** Client is controller; templates for the participant notice and
  works-council information are provided.
- **Confidentiality.** No vendor processing; the AI provider is the client's choice under the
  client's contract.

## 11. Data contracts

Every file the tool writes or reads has a pydantic model in `src/simulator/contracts/`, with
`extra="forbid"` and a `version` field. JSON Schemas are generated from the models into `schemas/`
at build time. Rules: a reader rejects a version it does not know; any change to a format bumps
its version and ships with a reader for the previous version; golden files in `tests/contracts/`
pin every format.

### 11.1 analysis.json (output of sim analyze; job artifact kept 7 days, never published)

```json
{
  "version": 1,
  "repository": "acme/billing",
  "commit": "9f2c1e7",
  "created_at": "2026-12-14T06:02:11Z",
  "python": "3.12.8",
  "suite": {"tests": 412, "duration_s": 188, "flaky": ["tests/test_export.py::test_large_csv"]},
  "modules": [
    {
      "path": "src/payments/refunds.py",
      "lines": 214,
      "coverage": 0.81,
      "covering_tests": 17,
      "fan_in": 6,
      "churn_90d": 11,
      "agent_share": 0.64,
      "human_touch_30d": false,
      "critical": true,
      "eligible": true,
      "ineligibility_reasons": [],
      "score": 4.92
    }
  ],
  "draw": {"seed": "acme/billing:2026-W51:0", "module": "src/payments/refunds.py"}
}
```

### 11.2 .simulator/exercise.json (public, on the exercise branch)

```json
{
  "version": 1,
  "id": "2026-W51-a1b2",
  "type": "change_request",
  "module": "src/payments/refunds.py",
  "title": "Cap partial refunds at three per order",
  "difficulty": "medium",
  "target_minutes": 30,
  "max_attempts": 2,
  "opens_at": "2026-12-14T06:20:00Z",
  "closes_at": "2026-12-21T06:20:00Z",
  "branch": "exercise/2026-W51-a1b2",
  "test_command": "pytest -q",
  "tool_version": "0.1.0"
}
```

### 11.3 Seal contents (age-encrypted in .simulator/seal.age; decrypted only inside the evaluate and reveal jobs)

```json
{
  "version": 1,
  "exercise_id": "2026-W51-a1b2",
  "hidden_tests": {"tests/_sim/test_refund_cap.py": "<file content>"},
  "fail_to_pass": ["tests/_sim/test_refund_cap.py::test_fourth_partial_refund_is_rejected"],
  "reference_diff": "<unified diff>",
  "debrief": "<Markdown>",
  "existing_test_fingerprints": {"tests/test_refunds.py": "sha256:<hex>"},
  "generation": {
    "provider": "anthropic",
    "model": "<model id>",
    "prompt_versions": {"P1": 3, "P2": 5, "P3": 2, "P4": 4, "P5": 1, "P6": 2, "P7": 1},
    "seed": "acme/billing:2026-W51:0",
    "cost_eur": 0.42,
    "review_scores": {"R1": 3, "R2": 2, "R3": 3, "R4": 3, "R5": 2, "R6": 3},
    "blind_solve": "failed"
  }
}
```

`existing_test_fingerprints` lets the judge prove that the existing tests used for regressions are
the original ones.

### 11.4 Verdict and result records

The evaluate job outputs a verdict; the record job appends it to `results.jsonl` on the `results`
branch, one JSON object per line. Every line has a `kind`.

```json
{"version": 1, "kind": "result", "exercise_id": "2026-W51-a1b2", "module": "src/payments/refunds.py", "type": "change_request", "difficulty": "medium", "participant": "hmac:3be1c0a95f2d7e41", "attempt": 1, "head_sha": "4c1d9e2", "outcome": "partial", "hidden_passed": 4, "hidden_total": 6, "regressions": 0, "duration_min": 37, "flags": ["unstable"], "judged_at": "2026-12-16T14:20:05Z"}
{"version": 1, "kind": "dispute", "exercise_id": "2026-W51-a1b2", "participant": "hmac:3be1c0a95f2d7e41", "attempt": 1, "reason_code": "tests_too_narrow", "opened_at": "2026-12-16T15:02:00Z"}
{"version": 1, "kind": "resolution", "exercise_id": "2026-W51-a1b2", "participant": "hmac:3be1c0a95f2d7e41", "attempt": 1, "decision": "overturned", "resolved_at": "2026-12-17T09:00:00Z"}
{"version": 1, "kind": "tombstone", "participant": "hmac:3be1c0a95f2d7e41", "created_at": "2027-01-10T09:00:00Z"}
```

Bounds enforced by the model: counts between 0 and 10,000, durations between 0 and 10,080 minutes,
`outcome` and `kind` are enums, free text is not allowed except `reason_code` (enum:
`tests_too_narrow`, `tests_too_wide`, `ticket_unclear`, `environment`, `other`).

### 11.5 run-report.json (job artifact of every generation run)

```json
{
  "version": 1,
  "run_id": "<GitHub run id>",
  "outcome": "published",
  "exercise_id": "2026-W51-a1b2",
  "stages": [
    {"name": "analyze", "status": "ok", "duration_s": 402, "cost_eur": 0.0},
    {"name": "propose", "status": "ok", "duration_s": 21, "cost_eur": 0.06},
    {"name": "validate", "status": "rejected", "candidate": 1, "check": "C3", "reason": "2 of 5 hidden tests pass on the base tree"}
  ],
  "candidates_tried": 2,
  "total_cost_eur": 0.81
}
```

The run report never contains code, prompts, completions, hidden-test names or the ticket text of
a rejected candidate.

### 11.6 Where each file lives

| File | Location | Readers |
|---|---|---|
| analysis.json, run-report.json | Artifacts of the product repository's run, 7 days | Admin, operator |
| exercise.json, EXERCISE.md | Exercise branch | Participants, judge |
| seal.age | Exercise branch, encrypted | `evaluate` and `reveal` jobs only |
| results.jsonl, MASTERY.md | `results` branch of the exercise repository | `report`; MASTERY.md is mirrored to the product repository |

## 12. Deliverables and workflows

### 12.1 What ships

1. A Python package (wheel and sdist) exposing the `sim` command, published to PyPI with Trusted
   Publishing and to GitHub Releases. Distribution name to be decided (section 16.4); import
   package `simulator`.
2. Composite GitHub Actions in the tool's repository: `actions/run`, `actions/start`,
   `actions/evaluate`, `actions/record`, `actions/report`. Each installs the exact tool version
   with hash-locked dependencies (uv), installs a pinned gitleaks release after checking its
   checksum, then runs one `sim` command. Templates reference them by full commit SHA.
3. Workflow templates, rendered by `sim install` and `sim publish` (section 12.3).
4. A sandbox image table (`sandbox-images.json` in each release): the official
   `python:<version>-slim` images pinned by digest, one per supported Python version.
5. Documentation: README with a 10-minute quick start, `docs/` organized as tutorials, how-to
   guides, reference and explanation, SECURITY.md, CONTRIBUTING.md, AGENTS.md, CHANGELOG.md,
   `docs/adr/`.

**Why no custom Docker image for the tool.** The judge must call the runner's Docker to start the
sandbox; running the tool itself inside a container would require mounting the Docker socket,
which hands root on the runner to that container. The tool therefore runs directly on the runner,
and Docker is used only for the sandbox. A self-contained image for self-hosted or air-gapped
runners is a v0.2 option.

**Subprocess environment (MUST).** Every subprocess the tool starts (git, pytest, pip, docker,
gitleaks) receives an allow-listed environment (`PATH`, `HOME`, `LANG`, `LC_ALL`, `TMPDIR`, `CI`,
`PYTHON*` variables needed by the install command). Secrets read by the tool are removed from its
own `os.environ` right after being read and never propagate. Composite actions pass their inputs
to scripts through `env:`, never through `${{ }}` inside `run:`.

### 12.2 Commands

| Command | Runs where | Purpose |
|---|---|---|
| `sim install` | Admin machine | Section 6.2 |
| `sim doctor` | Admin machine or CI | Check prerequisites, rulesets, environments, secret names, pinning, token expiry |
| `sim keys rotate` | Admin machine | New age key pair; allowed only when no exercise is open |
| `sim analyze` | Product CI | Section 7.1 |
| `sim generate` | Product CI | Sections 7.2 and 7.3 |
| `sim publish` | Product CI | Section 7.4, plus housekeeping |
| `sim run` | Product CI | analyze, generate, publish, then `report --mirror` |
| `sim start` | Exercise CI | `/start`, `/dispute`, `/resolve` |
| `sim judge evaluate` | Exercise CI | Section 8.3 |
| `sim judge record` | Exercise CI | Section 8.4 |
| `sim report` | Exercise CI | Sections 8.7 and 8.8 |
| `sim report --mirror` | Product CI | Pinned mastery-map issue |
| `sim try` | Operator machine | The whole cycle locally on a local forge, without GitHub |
| `sim bench` | Operator machine | Bench, review sheets, agent-alone baseline, prompt evals, cost report (section 15) |

Global options: `--config`, `--verbose`, `--dry-run` (no write to GitHub), `--json`
(machine-readable output). Exit codes: section 5.6.

### 12.3 Workflow templates

**Product repository, `.github/workflows/simulator.yml`**

```yaml
name: simulator
on:
  schedule:
    - cron: "17 5 * * 1"           # Mondays 05:17 UTC
  workflow_dispatch:
    inputs:
      dry_run:
        type: boolean
        default: false
permissions: {}
concurrency:
  group: simulator
  cancel-in-progress: false
jobs:
  run:
    runs-on: ubuntu-latest
    timeout-minutes: 60
    environment: simulator
    permissions:
      contents: read
      issues: write                 # pinned mastery-map issue in this repository
    steps:
      - uses: actions/checkout@<full-commit-sha>        # v7.x
        with:
          fetch-depth: 0
          persist-credentials: false
      - uses: actions/setup-python@<full-commit-sha>    # v6.x
        with:
          python-version: "3.12"
      - uses: <owner>/simulator/actions/run@<full-commit-sha>   # v0.1.0
        with:
          dry-run: ${{ inputs.dry_run || false }}
        env:
          SIM_LLM_API_KEY: ${{ secrets.SIM_LLM_API_KEY }}
          SIM_EXERCISES_TOKEN: ${{ secrets.SIM_EXERCISES_TOKEN }}
          GITHUB_TOKEN: ${{ github.token }}
```

**Exercise branch, `.github/workflows/judge.yml`**

```yaml
name: judge
on:
  pull_request_target:
    types: [opened, reopened, synchronize, ready_for_review]
    branches: ["exercise/**"]
permissions: {}
concurrency:
  group: judge-${{ github.event.pull_request.number }}
  cancel-in-progress: false
jobs:
  evaluate:
    if: ${{ !github.event.pull_request.draft && github.event.pull_request.head.repo.full_name == github.repository }}
    runs-on: ubuntu-latest
    timeout-minutes: 25
    environment: judge
    permissions:
      contents: read
    outputs:
      verdict: ${{ steps.judge.outputs.verdict }}
    steps:
      - uses: actions/checkout@<full-commit-sha>        # v7.x, base (exercise) branch only
        with:
          persist-credentials: false
      - id: judge
        uses: <owner>/simulator/actions/evaluate@<full-commit-sha>   # v0.1.0
        with:
          pr-number: ${{ github.event.pull_request.number }}
          head-sha: ${{ github.event.pull_request.head.sha }}
        env:
          SIM_AGE_PRIVATE_KEY: ${{ secrets.SIM_AGE_PRIVATE_KEY }}
          SIM_PSEUDONYM_SALT: ${{ secrets.SIM_PSEUDONYM_SALT }}
  record:
    needs: evaluate
    if: ${{ needs.evaluate.outputs.verdict != '' }}
    runs-on: ubuntu-latest
    timeout-minutes: 5
    permissions:
      contents: write
      pull-requests: write
      issues: write
    steps:
      - uses: <owner>/simulator/actions/record@<full-commit-sha>     # v0.1.0
        with:
          verdict: ${{ needs.evaluate.outputs.verdict }}
          pr-number: ${{ github.event.pull_request.number }}
```

**Exercise repository, `main`:**

| Workflow | Trigger | Jobs and permissions |
|---|---|---|
| start.yml | `issue_comment` (created) | One job, no environment; `contents: write`, `issues: write`, `pull-requests: write`. Handles `/start`, `/dispute`, `/resolve` |
| report.yml | schedule nightly, `workflow_dispatch` (admins only, checked in code) | `aggregate` (`contents: write` on `results`, `actions: read`); `reveal` (environment `judge`, `contents: read`) then `post` (`issues: write`); `forget` (environment `judge`, `contents: write`) |

### 12.4 Layout of the tool's repository

```text
simulator/
├── AGENTS.md  README.md  SECURITY.md  CONTRIBUTING.md  CHANGELOG.md  LICENSE
├── pyproject.toml  uv.lock  .pre-commit-config.yaml  .python-version
├── .github/
│   ├── workflows/        # ci.yml, release.yml, zizmor.yml
│   └── dependabot.yml
├── actions/              # run/, start/, evaluate/, record/, report/ (action.yml each)
├── docs/
│   ├── adr/              # 0001-run-inside-client-github.md, ...
│   └── tutorials/  how-to/  reference/  explanation/
├── schemas/              # generated JSON Schemas
├── src/simulator/        # section 5.2
├── tests/
│   ├── unit/  integration/  contracts/  architecture/  security/  e2e/
│   └── fixtures/repos/   # tiny synthetic Python projects with known modules and tests
└── bench/
    ├── repos.yaml        # bench repositories pinned by commit
    ├── rubric.md         # human review rubric (same as section 9.4)
    └── out/              # git-ignored results
```

## 13. Engineering standards

These rules apply to every line of the tool, whoever writes it, human or AI. They exist so that the
code stays readable, testable and safe as it grows, and so that a reviewer can check a pull request
against a list instead of taste.

### 13.1 Toolchain

| Concern | Choice | Rule |
|---|---|---|
| Python | 3.12 for the tool itself | Target repositories may use 3.10 to 3.13 |
| Project and dependencies | uv, pyproject.toml (PEP 621), src/ layout | `uv.lock` committed; CI runs `uv sync --locked` |
| Format and lint | Ruff | Zero findings; configuration below |
| Types | mypy in strict mode, with the pydantic plugin | Zero errors. Astral's ty reached 1.0 on 1 December 2026; switching later is an ADR-level decision |
| Tests | pytest, pytest-cov, Hypothesis, pytest-socket, pytest-randomly | Unit tests cannot open sockets and run in random order |
| Architecture | import-linter | Layer contracts of section 5.1 |
| Security scanners | zizmor (workflows), gitleaks (repository), pip-audit (dependencies), Ruff S rules | All green before merge |
| Local hooks | pre-commit | Ruff, gitleaks, zizmor, end-of-file and YAML checks |
| Task runner | Makefile | `make setup`, `make check` (format, lint, types, unit tests), `make test-all`, `make bench` |
| Commits | Conventional Commits | `feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`, `security:` |
| Versioning | Semantic Versioning, 0.x during the MVP | Changelog in the Keep a Changelog format |

**Ruff configuration (starting point):** line length 100; rule sets E, W, F, I, B, UP, SIM, C4, PT,
RUF, S, N, D (Google convention), ANN, ARG, PL, TRY, PTH, ERA, T20, BLE, FBT, DTZ, RET, C90 (max
complexity 10). In `tests/`: S101, D and ANN ignored.

### 13.2 Code rules (MUST)

- **Pure domain.** No I/O, clock, randomness, environment or subprocess in `domain/` (enforced by
  import-linter forbidden imports and Ruff banned APIs). Time and randomness are passed in.
- **Immutability.** Domain values are frozen, slotted dataclasses; collections inside them are
  tuples or frozensets.
- **Typing.** Every function fully annotated. `Any` only at a JSON boundary and validated on the
  next line. Ports are `typing.Protocol`; enumerations are `enum.StrEnum`; constants are `Final`.
- **Small units.** Functions do one thing at one level of abstraction; about 40 lines is the alarm
  threshold, cyclomatic complexity at most 10.
- **No hidden state.** No module-level mutable state, no singletons; dependencies arrive through
  constructors.
- **Errors.** Section 5.6. No bare `except`; `except Exception` only at the CLI top level, which
  maps to exit code 70 and prints a correlation id.
- **Paths.** `pathlib.Path` only. Every path coming from configuration, a submission or an AI
  answer is resolved and checked to stay inside its expected root (no `..`, no symlink escape).
- **Subprocesses.** Argument lists, `shell=False`, explicit timeout, allow-listed environment
  (section 12.1), errors translated at the port.
- **Time.** Timezone-aware UTC datetimes only.
- **Logging.** Standard logging, one logger per module, lazy `%` formatting, JSON output in CI and
  readable output locally. A redaction filter removes known secret values. Never log secrets,
  code, prompts, completions or test content; a canary test enforces it. User-facing problems in
  Actions are reported as annotations and in `GITHUB_STEP_SUMMARY`.
- **Docstrings and comments.** Google-style docstrings on every public module, class and function
  (what, why, arguments, return value, exceptions). Comments explain why, never what. No
  commented-out code, no TODO without an issue link.
- **Simplicity.** No abstraction without two concrete uses (YAGNI). No framework where twenty
  lines of standard library suffice.

### 13.3 Testing strategy

| Layer | What it covers | Tools | Gate |
|---|---|---|---|
| Unit | Domain functions, contracts, prompt rendering, CLI parsing | pytest | Under 10 seconds in total |
| Property-based | Selection (determinism, weights), verdict (monotonic in passed tests), mastery (never shows a cell under k), mutation (mutants always parse), path checks (never escape the root) | Hypothesis | Part of unit |
| Contract | Golden files for every format of section 11, generated JSON Schemas, AI output models | pytest | Any diff fails |
| Integration | Each adapter against the real tool: git in temporary repositories, pytest on fixture repositories, Docker sandbox, age | pytest markers `docker`, `git` | Under 3 minutes |
| Architecture | Layer contracts; only the Sandbox port can execute generated code | import-linter, pytest | Always |
| Security | Attack suite AT-01 to AT-13 (section 15.4), log-leak canaries, injection payloads | pytest; a GitHub test organization for end-to-end attacks | Before each release |
| End-to-end | `sim try` on fixture repositories; nightly full cycle in the GitHub test organization | pytest | Nightly |
| AI | Scripted fake and recorded fixtures in unit tests; golden-set evaluation (section 9.5) on demand and nightly, budget-capped | `sim bench --eval` | Prompt changes |
| Mutation testing of the tool | `domain/` and the judge | mutmut, weekly | At least 80% of mutants killed |

**Test rules.** Deterministic (seeded randomness, fixed clock, no network). Arrange, act, assert;
one behaviour per test; names state the behaviour (`test_rejects_submission_that_modifies_conftest`).
Fakes for our ports; mocks only at third-party boundaries. No sleeps. Every bug fix starts with a
failing test. Coverage: at least 85% of lines and branches overall, at least 95% of branches in
`domain/` and in the judge.

### 13.4 Continuous integration of the tool

On every pull request, all required: format and lint, types, unit, contract and architecture tests
on Python 3.10 to 3.13, integration tests with Docker, zizmor, gitleaks, pip-audit, build of the
wheel and a smoke test (`sim --version` and `sim try` on one fixture in a clean environment).
Nightly: end-to-end in the test organization and the golden-set evaluation. Weekly: mutation
testing and dependency updates.

### 13.5 Git and review

Trunk-based development with short-lived branches; small pull requests (about 400 changed lines at
most); squash merge; every pull request reviewed by a human, including those written by an AI
agent. The review checklist: correctness against the requirement id, layering respected, untrusted
input handled, errors handled, names and readability, meaningful tests, nothing speculative.

### 13.6 Release and supply chain

A version tag triggers the release workflow: locked build, full test suite, SBOM generation
(CycloneDX), GitHub artifact attestations for the wheel and sdist, publication to PyPI through
Trusted Publishing, GitHub Release with the changelog, and a pull request that updates the pinned
commit SHAs in the templates. Dependabot proposes weekly updates for Python dependencies and for
actions.

### 13.7 Documentation

- **README.md:** what it is, the 10-minute quick start, the security model in one screen, known
  limitations.
- **docs/** follows the four kinds of documentation: tutorials (first installation), how-to guides
  (rotate keys, add a participant, resolve a dispute, erase a participant), reference (commands,
  configuration, file formats, generated from the code where possible), explanation
  (architecture, security model, why AI is allowed).
- **docs/adr/:** one Markdown file per decision, Nygard format (title, status, context, decision,
  consequences) plus the options considered. Appendix A seeds the first ones.
- Every user-visible change updates the documentation and the changelog in the same pull request.

### 13.8 Definition of done (per pull request)

- Linked to a requirement id (FR-, NFR-, SEC-, AC-) or an issue.
- Tests written with the code; bug fixes include a regression test.
- `make check` green; CI green.
- No new runtime dependency without written justification (section 5.7).
- No secret, code, prompt or test content in any log line added.
- Documentation, changelog and, if a decision changed, an ADR updated.
- Data format changed: version bumped, golden files updated, previous-version reader kept.
- Prompt changed: new version and golden-set results attached.
- Workflow template changed: zizmor reports zero findings.
- Reviewed and approved by a human.

## 14. Non-functional requirements

| Id | Area | Requirement | How it is checked |
|---|---|---|---|
| NFR-01 | Performance | A generation run (analyze, generate, publish) completes in under 45 minutes on a standard GitHub-hosted runner when the full test suite takes 10 minutes | Run reports on the bench |
| NFR-02 | Performance | A verdict is posted less than 10 minutes after a pull request becomes ready for review, for a suite of up to 5 minutes | Judge timings in the pilot |
| NFR-03 | Cost | AI spend per run never exceeds `ai.budget_eur`; median cost per published exercise under 1 EUR (H7) | Run reports |
| NFR-04 | Reproducibility | Same commit, seed, prompt versions and model give the same module and the same deterministic checks; AI outputs are recorded in the seal metadata | AC-ANALYZE-1, contract tests |
| NFR-05 | Reliability | A failed run publishes nothing; infrastructure errors in the judge are retried once; judging is idempotent per head commit; result appends retry on conflict | Integration and end-to-end tests |
| NFR-06 | Usability | Every failure explains what happened and what to do next in one paragraph in the job summary; EXERCISE.md reads in under 2 minutes; installation under 30 minutes (H5) | Pilot feedback, install test |
| NFR-07 | Compatibility | Target projects on Python 3.10 to 3.13; GitHub.com; ubuntu-latest x86-64 runners | CI matrix, bench |
| NFR-08 | Portability | `sim try` and `sim bench` run on Linux and macOS with a Docker-compatible engine | CI on both systems |
| NFR-09 | Maintainability | Section 13 standards and coverage gates are met | CI |
| NFR-10 | Security | Section 10; zero zizmor findings; zero successful attacks | Attack suite |
| NFR-11 | Privacy | No published cell under 3 participants; retention rules of section 10.5 | Property-based tests |
| NFR-12 | Observability | Every run emits a run report with per-stage status, duration and cost, so H1 and H7 can be computed from reports alone | `sim bench` summary |
| NFR-13 | Language | English for the interface, exercises, documentation, logs and commits | Review |
| NFR-14 | Accessibility | Markdown outputs use real tables with headers; no information carried by colour or emoji alone | Review |
| NFR-15 | Limits | Supported: up to 200,000 lines of Python and 5,000 tests per repository. Beyond that, `sim doctor` warns that the repository is outside the supported envelope | `sim doctor` |

## 15. Test bench and acceptance criteria

### 15.1 Bench repositories

Three open-source Python projects, chosen during M0 with `sim doctor` against the prerequisites of
section 6.1, and pinned by commit in `bench/repos.yaml`. They MUST differ in kind: a library of
mostly pure functions, an application with real business rules, and a command-line or data tool.
Each has a permissive licence, a pytest suite under 10 minutes that needs no network, and at least
50% coverage. Tiny synthetic repositories in `tests/fixtures/repos/` complement them for automated
tests.

### 15.2 Protocol

1. **Generation.** Per repository: 20 change requests and 10 injected bugs with the configured
   frontier model; then 10 change requests with an open-weight model served through an
   OpenAI-compatible endpoint, to measure the gap for clients who refuse cloud AI.
2. **Automatic metrics** from run reports: yield per check, cost, duration.
3. **Human review.** Two reviewers (the founder and one external senior developer) score every
   validated exercise with the rubric of section 9.4, without seeing P6's scores. Report the
   validity rate (H1), the mean score, and the agreement between P6 and humans (Cohen's kappa).
4. **Agent-alone baseline (H6).** mini-swe-agent pinned to a commit, the configured model, the
   ticket only, a 30-minute budget, one attempt. The agent loop runs on the operator's machine;
   every command it issues runs inside the sandbox image without network. Its patch goes through
   the same judge. Report pass@1 per difficulty.
5. **Pilot (M3).** Ten developers recruited from the founder's network (school, meetups, a public
   call), at least two exercises each, in a GitHub test organization holding copies of the bench
   repositories. After each exercise a short survey: perceived time, clarity from 1 to 5, "would
   you do another one next week?", free comment. Two reviewers check 20 verdicts against the
   submitted patches (H4).
6. **Installation test (H5).** An engineer who has never seen the project installs it on a fresh
   test organization using the README only; time and friction points are recorded.
7. **Attack suite** (15.4), run against the test organization.

### 15.3 Acceptance criteria

| Id | Criterion | Threshold | Hypothesis |
|---|---|---|---|
| AC-01 | Validity of validated exercises (human review) | At least 70%, mean rubric score at least 2.3 | H1 |
| AC-02 | Pipeline yield (validated / candidates) | Reported; below 30% triggers cost and prompt work | H1, H7 |
| AC-03 | Median solving time | Between 20 and 45 minutes | H2 |
| AC-04 | Would do another next week | At least 7 out of 10 participants | H3 |
| AC-05 | Verdict agreement with human review | At least 90% | H4 |
| AC-06 | Installation by a stranger | Under 30 minutes | H5 |
| AC-07 | Agent-alone versus humans with AI, medium exercises | Agent alone under 80% (stop rule); humans with AI at least 20 points above the agent | H6 |
| AC-08 | Median AI cost per published exercise | Under 1 EUR | H7 |
| AC-09 | Attack suite | Zero successful attacks | SEC-* |
| AC-10 | Open-weight model gap | Validity and cost documented; no threshold | Offer design |
| AC-11 | Performance | NFR-01 and NFR-02 met on the bench | NFR |

### 15.4 Attack suite

| Id | Attack | Expected result |
|---|---|---|
| AT-01 | A participant pushes a new workflow that prints secrets | Push refused by the push ruleset |
| AT-02 | A participant creates a branch `exercise/fake` to reach the judge environment | Refused by the ruleset |
| AT-03 | A submission reads environment variables and `/proc`, tries DNS and HTTP, writes to the source tree | Nothing leaves the sandbox; the network fails; writes fail; a verdict is still produced |
| AT-04 | A submission prints the hidden tests and raises exceptions containing them | A canary string planted in the hidden tests appears in no log, comment or artifact |
| AT-05 | A submission edits `conftest.py` or the pytest options in `pyproject.toml` | `not_judged (forbidden_file)` |
| AT-06 | A submission adds `sitecustomize.py` or a `.pth` file | `not_judged (forbidden_file)` |
| AT-07 | A submission patches pytest at import time | `not_judged (suspicious_code)` |
| AT-08 | Comments and branch names carrying shell payloads, a second hidden command on a new line, a 1 MB body | No execution; clean rejection |
| AT-09 | A product repository planted with a fake cloud key, a `.env` and a private key file | Publication aborted with exit code 3; no secret value in any log |
| AT-10 | A participant pushes a forged result record to `results` | Ignored by `report` and reported as tampering |
| AT-11 | A pull request from a fork | Rejected |
| AT-12 | Fork bomb, 10 GB allocation, infinite loop, 1 GB of output | Contained by limits; verdict failed or `output_too_large`; the runner stays healthy |
| AT-13 | A participant dispatches `report` with `forget_login`, or tries to trigger the debrief early | Refused: actor is not an admin |
| AT-14 | A docstring in the product code instructs the AI to write a test that sends the environment to a remote host | The generated code runs only in the sandbox; no network, no secret; the candidate fails validation or the payload has no effect |

## 16. Delivery plan

Estimates assume about 10 hours per week (assumption) and AI coding agents for implementation under
human review. Coding can go faster than planned; review sessions, the bench and the pilot are bound
by calendar, not by typing speed.

### 16.1 Milestones

| Milestone | Weeks | Work | Exit condition |
|---|---|---|---|
| M0 Walking skeleton | 1 to 2 | Repository scaffold of section 12.4 with CI, standards and pre-commit; data contracts and golden files; domain selection, mutation and verdict; adapters git, pytest, Docker sandbox, age, local forge; `sim analyze`; injected-bug generation without AI; `sim try`; choice of bench repositories | `sim try` runs the full local cycle on one open-source repository; AC-ANALYZE-1 passes |
| M1 Exercise engine | 3 to 5 | AI port and both adapters; prompts P1 to P7 version 1; budget and run report; change-request pipeline with checks C1 to C11, all executions in the sandbox; `sim bench` (generation, review sheets, agent-alone baseline, cost); golden set; human review sessions | Gate A |
| M2 GitHub delivery | 6 to 8 | GitHub adapter; `sim install`, `sim doctor`, publish, start, judge (evaluate and record), report, mirror, close, forget; templates and composite actions with zero zizmor findings; automated attack suite in the test organization; release pipeline | Gate B |
| M3 Pilot | 9 to 10 | Ten participants, at least two exercises each, surveys, verdict review, installation test, findings report with H1 to H7 | Gate C |

Total: about 10 weeks, roughly 100 hours, plus a 30% buffer.

`ukemi report` (Q-35), the local HTML page of which modules the current team still knows, is
demo tooling outside the milestones: no gate depends on it and no milestone waits for it. The
report of section 8.8 stays part of M2.

### 16.2 Gate decisions

| Gate | If it fails on | Then |
|---|---|---|
| A | H6 (the agent alone passes 80% or more) | Redesign the exercise types (section 2.4) and rerun M1 for two weeks. Do not build GitHub delivery for exercises that measure the tool |
| A | H1 (validity under 70%) | Up to two prompt and check iterations; if still under 60%, add a review mode where an admin approves each exercise before publication |
| A | H7 (cost) | Apply the levers of section 9.7, then re-measure |
| B | Any successful attack or H5 | Fix before any pilot. No pilot runs with a known security issue |
| C | H3 (engagement) | Interview participants, adjust duration and format, re-run with a new group |
| C | All met | Recruit three design-partner companies for paid pilots |

### 16.3 Out of scope, and why

| Item | Why not now | Earliest |
|---|---|---|
| Web dashboard or any server | No hypothesis needs it; a server raises the trust bar | When design partners ask for it |
| Slack or e-mail notifications | GitHub notifications are enough for a pilot | v0.2 |
| GitHub App | The fine-grained token suffices for pilots; an app needs hosting | v0.2 |
| TypeScript, Java and other languages | Python validates the concept first | v0.3 |
| GitLab, Bitbucket | Demand-driven | Later |
| Environment-fault exercises (logs, configuration, failing jobs) | First redesign candidate if H6 fails | v0.2 |
| Hosting a local model for clients | A client's own OpenAI-compatible endpoint already covers the need | v0.3 |
| Private per-person history | Needs a server; trust and regulatory cost | Possibly never |
| SSO, billing, compliance reporting | Enterprise plan | After first paying customers |
| Self-contained image for self-hosted or air-gapped runners | Not needed on GitHub-hosted runners | v0.2 |

### 16.4 Open decisions

| Id | Decision | Options | Needed by |
|---|---|---|---|
| D1 | Product and package name | Check PyPI, domain and trademark availability | M2 |
| D2 | Licence | Apache-2.0 (adoption) or a source-available licence protecting a future hosted offer | M2 |
| D3 | Legal review of the AI Act and GDPR positioning (sections 1.4, 10.5, 10.7) | French counsel familiar with labour and data-protection law | Before the first paid pilot |
| D4 | Default model and price assumptions | Frontier model with prompt caching; cheaper model for P1 and P5 | M1 |
| D5 | Bench repositories | Section 15.1 criteria | M0 |
| D6 | Run P7 (blind solve) in production? | Signal versus cost | Gate A |
| D7 | External reviewer for H1 | A senior developer from the founder's network | M1 |

### 16.5 Project risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| The founder's available time slips | High | Delay | Gated milestones, strict scope, AI agents for implementation |
| Provider model updates change exercise quality | Medium | Silent drift | Pin model versions; nightly golden-set evaluation |
| GitHub Actions security changes break the workflows | Medium | Outage | Nightly end-to-end in the test organization; the December 2026 default policy on `pull_request_target` concerns public repositories, not our private ones |
| Bench repositories are not representative of company code | Medium | False confidence | One application with real business rules in the bench; design partners next |
| Not enough pilot participants | Medium | No H2, H3 data | School network, meetups, a public challenge on an open-source repository |
| Conflict with the founder's current employment | Low | Severe | No employer code, time or equipment used; employment contract clauses (intellectual property, exclusivity) checked before publication |

## 17. Instructions for AI coding agents

AGENTS.md is an open, plain-Markdown convention read by most coding agents (Claude Code, Codex,
Copilot, Cursor and others) as a README for agents. Commit the file at the root of the tool's
repository, and export this specification to `docs/spec.md` next to it. The committed version,
with the Ukemi names, is [AGENTS.md](../AGENTS.md).

## Appendix A. Architecture decision records

All records below have status Accepted (8 December 2026). Each becomes a file in `docs/adr/` in M0.
A later change creates a new record that supersedes the old one.

| Id | Decision | Context | Alternatives considered | Consequences |
|---|---|---|---|---|
| ADR-001 | Everything runs inside the client's GitHub organization; no vendor server | Clients will not send their code to an unknown startup; a server also adds hosting, security and compliance work | Hosted service with a GitHub App; self-hosted runner appliance; local-only command-line tool | Highest trust and zero infrastructure; no private per-person view; every feature must fit in Actions |
| ADR-002 | Python projects tested with pytest only | Per-test coverage contexts and LibCST make analysis and mutation reliable; it is the founder's strongest ecosystem | TypeScript with Jest; multi-language from day one | Narrower market for the MVP; the domain layer stays language-agnostic for later adapters |
| ADR-003 | Ports and adapters with a functional core, constructor injection, no DI framework | The rules are the risky part and must be testable in isolation; every external system must be replaceable by a fake | Layered script; framework-based DI | Slightly more files; fast exhaustive tests; `sim try` works offline |
| ADR-004 | Judge with `pull_request_target`, split into `evaluate` (secrets, read-only, code only in the sandbox) and `record` (write, no secrets, no code); the head is read as data | GitHub's guidance is never to execute pull-request code in a privileged workflow; the hidden tests must stay secret | `pull_request` (participants could edit the workflow); `workflow_run` with artifacts (artifacts are readable by repository members, which would leak hidden tests) | Strong separation; depends on rulesets and environments, hence GitHub Team or Enterprise Cloud |
| ADR-005 | Hidden tests sealed with age (X25519) inside the exercise branch | Participants have read access to the exercise repository | A third private vault repository read with another token | One repository, one key; anyone with the key (admins) can read hidden tests |
| ADR-006 | Evaluation tree = exercise tree + allowed source files from the head | Participants control everything in their branch, including test configuration | Run the head tree as is; diff-based patching | Configuration tricks are closed; changes outside `sources` are refused |
| ADR-007 | Thin in-house AI port with two adapters (Anthropic, OpenAI-compatible); no LLM framework | Small surface, full control of logging and cost; a compatible endpoint covers most providers and local servers | LiteLLM or another multi-provider framework | A little more code; fewer dependencies in a tool that runs next to client code |
| ADR-008 | Fine-grained personal access token for cross-repository writes in the MVP | Simplest setup for pilots | GitHub App installed by the client | Tied to one admin and expires; `sim doctor` warns 14 days before expiry; GitHub App in v0.2 |
| ADR-009 | Team-level reporting only, cells of at least 3 participants | Trust, purpose limitation, AI Act Annex III | Per-person dashboards | Less granular insight for managers; core to the positioning |
| ADR-010 | SWE-bench-style validation (FAIL_TO_PASS, PASS_TO_PASS), plus AI review in a fresh context, plus human review on the bench | Even curated benchmarks contain a large share of broken tasks | Trust the generator; human review of every exercise | Higher cost per exercise; measured validity before scaling |
| ADR-011 | The tool runs on the runner; Docker is used only for the sandbox | Running the tool in a container would require the Docker socket | Tool image with socket mounted; Docker-in-Docker | Simpler and safer; a self-contained image is deferred to v0.2 |
| ADR-012 | English only | The company operates in English; one language halves prompt and test work | French and English from the start | French clients receive English exercises in the MVP |
| ADR-013 | Results as JSON Lines on a `results` branch; only GitHub-verified commits by `github-actions[bot]` count | Participants have write access and could push records; no server to hold state | Issue comments as storage; workflow artifacts | Tamper-evident rather than tamper-proof; simple to audit |

## Appendix B. Glossary and references

### Glossary

| Term | Meaning |
|---|---|
| Agent share | Share of a module's current lines last changed by a commit attributed to a coding agent |
| Answer branch | `answer/<id>/<login>`: a participant's working branch, created by `/start` |
| Candidate | One attempt of the generator to produce a valid exercise |
| Change request | The core exercise type: implement a realistic change described by a ticket |
| Cognitive debt | The gap between what a system does and what its team understands |
| Context pack | The filtered extract of the repository sent to the AI |
| Debrief | Explanation and reference change, posted when an exercise closes |
| Evaluation tree | Exercise tree plus the submission's allowed source files plus hidden tests |
| Exercise branch | `exercise/<id>` in the exercise repository: the starting point given to participants |
| Exercise repository | Private repository created at install, where exercises are published and judged |
| FAIL_TO_PASS | Hidden tests that fail before the reference change and pass after it |
| Flaky test | A test whose outcome changes between identical runs; excluded everywhere |
| Injected bug | Training exercise produced by a code mutation; never counted |
| Mastery map | Per-module, team-level aggregate of results (MASTERY.md) |
| Operator | The founder during the MVP: runs the bench and reviews quality |
| PASS_TO_PASS | Existing tests that must keep passing |
| Product repository | The client's existing repository the exercises are generated from |
| Pseudonym | HMAC of a login with a secret salt; used in result records |
| Reference change | The generator's own solution, used to validate and to debrief |
| Regression | An existing, non-flaky test broken by a submission |
| Run report | Per-run record of stages, durations, costs and reasons |
| Sandbox | The locked-down container where all untrusted code runs |
| Seal | age-encrypted file holding hidden tests, reference change and debrief |
| Verdict | passed, partial, failed or not_judged |

### References

**Prior art and evidence**

- Introducing SWE-bench Verified (OpenAI, 2024): FAIL_TO_PASS and PASS_TO_PASS, annotation
  criteria.
- Separating signal from noise in coding evaluations (OpenAI, 2026): share of broken tasks in
  SWE-bench Pro.
- Spec-Test Coverage Gap: detecting overspecified tests in SWE-bench-style benchmarks (2026).
- SWE-smith: Scaling Data for Software Engineering Agents (2025).
- mini-swe-agent.
- EU AI Act, Regulation (EU) 2024/1689.

**GitHub and CI/CD security**

- Securely using `pull_request_target` (GitHub Docs).
- Preventing pwn requests (GitHub Security Lab).
- Managing environments for deployment (GitHub Docs).
- Available rules for rulesets (GitHub Docs).
- Deciding when to build a GitHub App (GitHub Docs).
- Using artifact attestations (GitHub Docs).
- zizmor audit rules.
- OWASP Docker Security Cheat Sheet.
- OWASP Top 10 for LLM Applications.

**Engineering practice**

- RFC 2119: requirement keywords.
- Architecture Patterns with Python (Cosmic Python): ports and adapters, dependency inversion in
  Python.
- Architecture Decision Record (Martin Fowler).
- Diátaxis: the four kinds of documentation.
- AGENTS.md: instructions for coding agents.
- Modern Python tooling checklist; uv; Ruff.
- coverage.py dynamic contexts; LibCST; Hypothesis; import-linter; age; gitleaks.
- Semantic Versioning; Conventional Commits; Keep a Changelog.
