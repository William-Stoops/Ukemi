# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/) (0.x during the MVP).

## [Unreleased]

### Added

- The area view's texts (report-design.md, section 5), tested without HTML: its title and
  subtitle, the drill band with passes only from 3 people, the timeline of drills with their
  people only, the next steps, why it must not fail, and its files, the least known first.
  Each attempt keeps its exercise's title for the timeline.
- The file view's texts (report-design.md, section 7): its title by state and source, what agents
  changed since the last hand that knows it, six months of lines changed, its authors, changes
  and drills without a count of passes, what imports it and what it imports. Each estimate now
  counts every author of a module, on the team or not.
- The architecture view's texts (report-design.md, section 6): its title, what the map leaves
  out, each box's lines and accessible label, the outside services with their libraries, the
  hidden list of links, and `What Ukemi found` with the lines that confirm or dismiss a
  suggested area.
- The page's components as numbers (report-design.md, 6.2 and 8.3): Harvey balls, figures,
  bars by state and by AI agents, the monthly chart of a file, the timeline of an area's drills,
  and the map's bands, boxes and edges from its layout. Colours come from one palette.
- `ukemi report` writes version 2 of the page (report-design.md, ADR-016): the overview, the
  architecture map, a view per area and a view per file in one HTML file, each opened by the
  URL's fragment, with the same Content Security Policy and no network request. The command now
  prints `wrote {out}: {a} areas, {c} must not fail, {h} of them hold`, then names the declared
  areas that match no module and the globs an earlier area keeps.
- `scripts/demo_report.py` writes the report of a synthetic trading desk close to the mockups:
  a year of history by fictitious people, agent commits, fixes and a revert, a team that lost
  the two main authors of routing, and made-up drill results (report-design.md, 10).
- The page of a repository of 2 000 modules weighs under 5 MB, held by a test: shapes used many
  times are defined once, phone labels come from the stylesheet, and the views carry no line
  break between their tags.

- What the report knows of each file (knowledge-model.md, 12.11): the share agents wrote in
  a year, its last change by a person and whether that person is on the team, who imports it
  and what it imports, its changes by agents, team and former members, and the lines changed
  each month by people and agents over six months.

- The overview's tables and folds (report-design.md, 3, 4.4 and 4.5): the header, the rows of
  the tables of areas with passes only for a measured area, the other areas the worst first,
  every file with its area, the paragraphs of "How this report is made" and the footer.

- The overview's dashboard (report-design.md, 4.2 and 4.3): its heading and note, a column
  per area with its figures, label and note, the sentence of figures, "Needs you" and "Last
  30 days", tested without HTML.

- The overview's title and subtitle, by the first rule that applies (report-design.md, 4.1),
  tested without HTML; the drills over 90 days and 30 days, and the share of the critical
  code measured well known, today and three months ago. The texts every view shares (counts,
  dates, numbers, lists) move to `report_text.py`.

- The report's area layer: `BuildReport` now assigns the modules to areas and, for each,
  gives its figures, fixes, continuity, entry points, outside services, signals and status,
  the riskiest first, with the architecture map's graph. Entry points include the targets of
  `[project.scripts]` in the repository's `pyproject.toml`.

- The layout of the architecture map (knowledge-model.md, 12.10): entry areas in the first
  column, each other area as far right as its longest chain of imports, at most 3 inner
  columns, a cycle in one column, outside services last; rows by the barycentre of the
  neighbours before; boxes of 180 by 78 units and orthogonal edges, those going back to the
  left under the boxes.

- What the architecture map draws (knowledge-model.md, 12.10): the areas that must not fail
  or are suggested, the entry areas that lead to them and their direct neighbours, 14 at
  most and never a shared library; the outside services they reach, 4 at most with the
  rest as "Other services"; and, from an entry point, the shortest path to each confirmed
  area with its links to the outside.

- Which areas must not fail (knowledge-model.md, 12.8 and 12.9): the categories of outside
  services an area's imports reach, the links between areas and the shared libraries most
  of them import, the four signals, and each area's status: confirmed by `critical_paths`,
  dismissed by `not_critical`, or suggested when two signals point to it, 5 at most.

- Two signals of code that must not fail (knowledge-model.md, 12.6 and 12.7): fixes and
  reverts, read from commit subjects over 90 days, renames followed; and entry points read
  from each module's syntax tree, never run: HTTP routes, workers, and command lines,
  including the targets of `[project.scripts]`.

- Whether an area would hold if one person were missing (knowledge-model.md, 12.3 to
  12.5): its key authors on the team, counted exactly up to 3 and "more than 3" beyond;
  the people tried and proven on it over a sharp 90-day window; the six verdicts and their
  order, measured from 3 people tried; and the share of critical code measured well known.

- The figures of an area (knowledge-model.md, 12.2): its lines and their split by state and
  source, its state (of most lines, the worse on a tie) and whether it is measured, the share
  of lines agents added in a year, its last drill, the modules outside it that import it,
  its churn, its main and former authors and the last change of a former one. Its fixes and
  reverts come with the signals.

- The areas of the report by area (knowledge-model.md, 12.1): each module in the first
  declared area whose glob covers it, else in a folder below its import root, one level
  deeper when every module sits in one package; each area with its key, name, path to show,
  slug and sentence form. Declared areas that match no module, and globs whose modules an
  earlier area keeps, are listed for the command to name.

- The `History` port gives each commit's subject, read by a separate `git log -z` so that
  no character of free text can shift another field; the report will tell fixes and
  reverts by it. `side_effects.json`, shipped with Ukemi, lists the libraries that reach a
  payment service, a database, a queue, another service, e-mail or a trading venue, each
  name in one category only.

- `areas` and `not_critical` in `.ukemi.yml`, for the report by area: named parts of the
  code, each a name and globs, with unique names; and the areas Ukemi suggested as
  must-not-fail that the team dismissed. The specification's table of keys (6.4) lists both.

- `ukemi report REPO [--drills DIR ...] [--team FILE] --out report.html`: one HTML page, in
  English, that says which modules the current team still knows (docs/report-design.md). A
  title that gives the conclusion; a squarified treemap of the modules with an ordinal ink
  ramp, hatched where only git speaks and bordered where the path is critical, with tooltips
  and keyboard navigation; the five modules to look at first with their reasons; the drills
  by module; the share of well-known code month by month; every module in a folded table.
  The file makes no network request: its Content Security Policy pins its only style and
  script by hash, and the font, Atkinson Hyperlegible Next (OFL), is embedded. A test holds
  the page to the design's list of what it must never contain, and checks that no author or
  drill login appears in it. `Co-authored-by` trailers that name no known agent are counted
  on the page and listed by the command, so that `known_agents` can be completed.

- The assembly of `ukemi report`: the modules of a repository (as `ukemi analyze` picks them,
  or without a configuration every Python file but tests, scripts and docs), the model run
  today with importance (critical paths, fan-in, churn) and on the same day of each of the
  eleven months before for the curve of well-known code, and the attempts each drill
  contributes (change requests judged, without an assistant). The `History` port reads a tree
  and its files at any commit in one `cat-file --batch`.

- The squarified treemap of the report's map (Bruls, Huizing and van Wijk, 2000), as a pure
  function: rectangles inside their bounds, without overlap, with areas proportional to the
  modules' lines.

- The knowledge model of `ukemi report` (knowledge-model.md, sections 3 to 8), as pure domain
  code: the degree of authorship on human changes with renames followed, a retention that
  halves every 45 days and more slowly with repeated changes, the bus factor among the current
  team and the estimated state, which forgetting lowers by one step at most and never below
  fragile while an author is on the team; drill pass rates that fade the same way, shown from 3
  participants, counting each person's best attempt in their latest exercise; importance,
  the measured state prevailing over the estimate, the five modules to look at first, the share
  of well-known code and the twelve monthly sample dates.

- The history `ukemi report` reads (knowledge-model.md, section 2): a `History` port and its git
  adapter read every non-merge commit once, with authors after `.mailmap`, renames, line counts
  and the Git AI notes of `refs/notes/ai` (read apart, so that no note can corrupt the log).
  Each change is a person's or an agent's: a Git AI note decides line by line, otherwise an
  agent in a `Co-authored-by` trailer, a known agent as author or a `[bot]` account. The team
  file of `--team` is parsed, and its errors never repeat an e-mail or a name.

- The review rubric gains R7, no hint (P6 v2): a ticket that names the file, module or internal
  code to change, or describes the approach, scores 1 and is rejected (Q-34).
- The design of `ukemi report`, a local HTML page of which modules the current team still
  knows, before any code: `docs/knowledge-model.md` (estimate from git with the degree of
  authorship of Avelino et al. and a forgetting half-life, measurement by drills that prevails,
  importance, states) and `docs/report-design.md` (the exact text of every element, the visual
  rules and what the page never contains). Q-35 lists what the specification must decide.
- `ukemi drill new --difficulty easy|medium|hard` keeps only an exercise of that difficulty.
  Change-request generation tries first the ideas whose estimated size fits (P1's wording is
  unchanged, so no golden-set run is needed), rejects a reference change of another size before
  validating it, and draws again with the next run index up to `--max-draws` (3 by default,
  each within `ai.budget_eur`), printing each draw's AI cost and the total. When no draw fits,
  nothing is kept, so `ukemi drill send` has nothing to send. `ukemi drill send --difficulty`
  refuses to make a file for an exercise of another difficulty.
- Rule 6 of the pre-registered drill test: at the end of each window of H3, the organiser asks
  every participant who has sent nothing back to run `rendre` and choose to give up, so that
  the time they started comes back.
- A drill journey a participant can follow without help (docs/drill-journey.md, with the exact
  text of each step). `ukemi drill new` now writes one file per participant,
  `envoyer/exercice-<login>.sh`, carrying the exercise as a git bundle after its last line, so
  that the ticket cannot be read before the start; it needs sh, git and Python. `sh
  exercice-<login>.sh` states the rule (45 minutes, no assistant), clones into `exercice/`
  without the exercise page, installs the project in `exercice/.venv` with the configuration's
  install command (a failed install starts no clock), asks to switch off AI completion, then
  "Prêt ?": the yes starts the clock, kept in the reflog of `refs/ukemi/start`, and only then
  is the exercise page shown, in French, and the first editor found opened.
  `sh exercice-<login>.sh rendre` asks whether it is the last attempt or whether to give up
  without the code (or says so at the last one allowed), asks the end survey then (spec 15.2,
  step 5, and the question on assistants), offers to give up when nothing changed, and writes
  `<login>-reponse.zip` with the patch, the times and the answers. The drill directory shows
  only `envoyer/` and `recu/`; the forge and the seal key move to `.ukemi/`. `ukemi drill judge`
  reads `recu/`, never judges the same code twice (a survey sent after a pass is recorded
  without a new judgment), and prints for each answer a message to copy to the participant:
  verdict, hidden tests passed, time, what comes next. `ukemi drill send` makes a participant's
  file when it is sent, so that the time of a second exercise generated in advance starts at
  its sending. `ukemi drill status` shows each survey, who has finished and the passes rule 5
  excludes. The former journey keeps working.

- `ukemi drill new REPO --for alice,bob`: generates one exercise (change request by default)
  through the same cycle as `ukemi try --drill`, refuses to make bundles when its reference
  change does not pass, then writes one folder per participant in `OUT/send/` (bundle,
  instructions, hand-in script) and creates `OUT/inbox/`. Logins are checked before anything
  is generated, and a directory that already holds a drill is never overwritten.
- `ukemi drill judge OUT`: judges every answer in `OUT/inbox`, in the order the participants
  handed them in, each timed by their own clock. An answer already judged, known by the
  SHA-256 kept in the drill journal, is never judged twice; one refused is listed and left
  for next time, and the exit code is then 2. `drill submit --answer` now prints the time by
  the participant's clock too.

- Calendar of the pre-registered test of drills without an assistant, fixed before the first
  exercise: drills from 12 to 19 December 2026, each first exercise sent by 15 December and
  finished by 16 December, second exercises started within 7 days of being sent (after 19
  December too), and the five buyer conversations from 5 to 23 January 2027, away from the
  holidays that would fail H3 and M for an unrelated cause. A first exercise is finished when
  its survey comes back; the second, generated in advance, is sent then, and the 7 days of H3
  run from that sending; at the end of 16 December it is sent to anyone whose survey has not
  come back. Answers are judged the day they arrive, and a pass without its survey is excluded
  from H2, since only the survey attests "without assistant". Thresholds unchanged. Also
  recorded: from a bundle the time is declared by the participant, and a new clone of the
  bundle resets it.
- `ukemi init REPO`: checks Docker, gitleaks and the repository's Python, reads the Python
  version (`.python-version` or `requires-python`), the sources, the tests and the install
  command, and writes a minimal `.ukemi.yml` that it loads before writing. It asks one
  question, the AI provider, never picks it, and never replaces a file without `--force`.
- The client names a provider, not a model (Q-32). `ai: openai` and `ai: anthropic` stand for
  their entry in the versioned AI catalog shipped with Ukemi (`ai_catalog.json`: URL, default
  model chosen by the bench, effort, timeout, prices dated with their source, each checked on
  the provider's own page); `ai: {url: ...}` names a self-hosted OpenAI-compatible server,
  whose model is read from `/v1/models` and whose context window is checked when the server
  gives it. Every value can still be set, the long form stays valid, and a model other than
  the catalog's needs its prices. No bench has chosen an Anthropic model yet, so `anthropic`
  asks for one. The key is read from `UKEMI_LLM_API_KEY`, or else the provider's usual
  variable, which goes to that provider's own URL only: a self-hosted server or another
  `base_url` gets `UKEMI_LLM_API_KEY` alone.
  The run report records the provider, the model called and the models that answered.
  `exercise_repository` and `seal` have local defaults.

- A hand-in script for drills from a bundle: `ukemi drill start --bundle` writes
  `<login>-rendu.sh` next to the bundle. With sh and git only, it stages the participant's
  changes, writes the patch of the sources alone against the branch they were given (caches,
  `.egg-info` and changes outside the sources are left out, and they are told), reads the
  clone time from git's reflog, notes the hand-in time and writes one `<login>-reponse.zip`
  with `git archive`. `ukemi drill submit --answer` judges that file as it is: two members,
  bounded sizes, a strict `answer.json`. A hand-in in the same second as the clone is no
  longer refused.
- Drills from a git bundle, for a participant on their own machine: `ukemi drill start
  --bundle F` writes their answer branch alone (`git bundle list-heads` shows one ref; a
  clone gives the same commits and files as a clone from the forge) and, next to it, the
  instructions to send, which ask them to clone it only when they start and hold no part of
  the ticket. Their exercise time is the one they declare: `ukemi drill submit` requires
  `--opened-at` (the reflog line of the clone works) and `--submitted-at`, checks that they
  are plausible, and `ukemi drill status` marks them and keeps those times apart from the
  forge's. The local clone command now fetches the participant's branch alone, and the patch
  is taken against it.
- `ukemi drill status`: when each participant opened the drill's exercise (their start
  commit) and, for each submission, when the judge took it, the time since the opening to
  the second, whether it falls within the 45-minute slot, and the verdict; `--json` for the
  analysis. The forge port gains `branch_names` to find who started.
- An exercise page for local drills: with `ukemi try --drill`, the `EXERCISE.md` of the
  exercise branch explains `ukemi drill` instead of `/start` and pull requests, asks for
  every AI assistant and editor completion to be off, and gives the 45-minute slot of the
  pre-registered test. Without `--drill` the page is unchanged.
- Drills on an exercise generated earlier: `ukemi try --drill` keeps the key of the seal and
  the salt of the pseudonyms in `drill-secrets.json` (created owner-only, refused once
  readable by others, redacted from logs); `ukemi drill start` opens the exercise for a
  participant and `ukemi drill submit` judges their patch in the sandbox as their next
  attempt, without generating the exercise again. Needed by the pre-registered test of
  drills without an assistant.
- Pre-registration of hypothesis A, drills without an assistant
  (`docs/findings/2026-12-10-preregistration-drills-without-assistant.md`): protocol on
  participants' own repositories, three thresholds fixed before the first exercise (H2:
  30% to 80% of medium exercises passed in 45 minutes; H3: 2 of 3 take a second one; 2 of
  5 buyers ask for a concrete next step) and the stop rule. Spec and business plan unchanged.
- Second bench finding (`docs/findings/2026-12-10-planted-pull-requests.md`): an agent
  alone finds the bug planted in an agent's pull request, 10 of 10 for spec 7.3 mutations
  and 8 of 10 for realistic bugs the model plants, because the ticket states the behaviour
  the bug breaks. Both series fail their pre-registered stop rule; what remains is a
  product decision between giving up AI during exercises, generation from the repository
  alone, or automatic judging.
- Series 2 of `bench/review_experiment.py` (`--series model`): the model plants a realistic
  bug itself (forgotten case, wrong field, wrong unit, boundary on the wrong side, wrong
  default) that contradicts the ticket, only in the lines the pull request adds; three
  attempts, each told why the last was refused. The pull request now shows every file the
  reference changes, and each sheet shows the planted bug for the manual check.
- `bench/review_experiment.py`: the kill test of the next exercise type. It plants a
  mutation of spec 7.3 in the lines a validated change request adds, ships the result as
  an agent's pull request with the tests that do not catch it, and asks P7 for a test that
  fails on the pull request and passes on the healthy change, judged in the sandbox. One
  sheet per exercise for the manual check; stop rule fixed in advance: 8 of 10 found fails
  the series. `bench/` is now linted and type-checked by `make check`.
- First bench finding (`docs/findings/2026-12-09-h6-change-requests.md`): on ten boltons
  runs with `gpt-6-luna`, an agent alone solves every change request, because Ukemi
  publishes only what its own model already solved. The H6 stop rule applies to change
  requests; the next prototype is a pull request with a planted bug, measured against a
  real agent baseline.
- `ai.min_output_tokens`: the least output ceiling of any prompt, 25,000 by default when
  `ai.reasoning_effort` asks for reasoning, so that reasoning models are not cut at
  `max_tokens` on P4 to P6 (Q-31). The ceilings of spec 9.3 are never lowered.
- The run report gives the verdict of the blind solve (P7) on its stage, counts only, for
  example "agent alone: passed, hidden tests 4/4, regressions 0", so the bench can follow H6
  without opening the seal.
- OpenAI's reasoning models work through the OpenAI-compatible adapter: an HTTP 400 naming
  `max_tokens` or `temperature` switches to `max_completion_tokens` or to the model's default
  temperature for the rest of the run (Q-30).
- P2's output model requires every hidden test file to parse once a wrapping Markdown fence is
  removed, so a syntax error gets the single repair call of spec 9.2 instead of discarding the
  candidate; the error names the file, line and parser message, never the code (Q-29).
- The run report counts repair calls per stage (`repair_calls`), so the bench can tell
  first-answer yield from yield after repair.
- `ukemi try --keep-ai-io`: every AI prompt and answer (or provider error) of the run is
  written to `OUT/ai-io`, readable by its owner only, to see why a candidate was rejected;
  refused when `CI=true` and with `--type injected_bug`. Logs still carry no content (Q-28).
- `ai.reasoning_effort` (OpenAI-compatible endpoints only, unset by default): sent as is, so
  that `"none"` turns off the reasoning of a thinking model such as Gemma 4 on Ollama, whose
  reasoning tokens otherwise count against `max_tokens` and cut long answers (Q-26).
- A failed AI call is logged too (prompt, duration and reason, never content).
- `ai.timeout_seconds` (default 120, up to 1,800): the timeout of one AI call, for self-hosted
  models on modest hardware (Q-25), and a README section on running with Ollama.
- Milestone M1, first step: the `Llm` port, cost accounting and the per-run AI budget
  (`ai.budget_eur`), and an adapter for the Anthropic Messages API (structured outputs, prompt
  caching of the context pack, one repair call, retries on timeouts, 429 and 5xx, server-side
  fallback on supporting models, logs without content).
- An adapter for OpenAI-compatible Chat Completions endpoints (OpenAI, Mistral, vLLM, Ollama,
  gateways): native JSON-schema output when the endpoint accepts it, plain JSON instructions
  otherwise, keyless local endpoints supported.
- A secret scan with gitleaks before any publication (spec 7.4 step 4): Ukemi's own
  configuration, the repository's `.gitleaks.toml`, `.gitleaksignore` and `gitleaks:allow`
  comments ignored; a finding aborts with exit code 3 and reports paths only (AT-09).
- The context pack (spec 7.2): the target module, its covering tests, signatures and docstrings
  of its neighbours in the import graph, the README head and the path list, within 60,000
  characters, without any excluded path, wrapped with a per-run nonce and scanned for secrets
  before any AI call.
- Prompts P1 (propose changes), P2 (hidden tests) and P3 (reference change) version 1, with
  their output models, and the deterministic rules of spec 7.2: the idea filter and checks C1
  (scope, exact edits), C2 (layout of hidden tests), C6 (size), C7 (public interface only) and
  C9 (no leak in the ticket).
- The change-request candidate loop: P1 ideas (reused until they run out), the idea filter, P2
  and P3 with their static checks, then validation in the sandbox (C2 to C5 and C8: the hidden
  tests fail before, pass three runs in a row after, under 60 seconds, without regression),
  within the run budget; the run report records the AI cost of every stage.
- Prompts P4 (ticket), P5 (debrief), P6 (review against the rubric of spec 9.4, in a fresh
  context) and P7 (blind solve) version 1 in the candidate loop: checks C9 and C10 discard a
  leaking ticket or a rejected exercise; the blind solve is judged in the sandbox and recorded
  as a signal of agent solvability (H6).
- `ukemi try --type change_request`: the AI-generated exercise end to end on the local forge,
  with the adapter chosen by `ai.provider`, the key read once from `UKEMI_LLM_API_KEY` and
  removed from the environment, the `ai.budget_eur` cap, and the generation metadata (provider,
  model, prompt versions, cost, review scores, blind solve) in the seal.
- Milestone M0, the walking skeleton:
  - `ukemi analyze`: module profiles (lines, coverage, covering tests, fan-in, churn, agent
    share, human touch), eligibility, score and seeded draw of the module of the week.
  - Injected-bug exercises generated with six LibCST mutation operators, screened against the
    covering tests and validated in the sandbox (checks C3 to C5).
  - Docker sandbox with no network, a read-only file system, a non-root user, no capabilities
    and resource limits; sandbox images for Python 3.10 to 3.13 pinned by digest.
  - Publication with an age seal, `/start`, judging of submissions read as data (file policy,
    suspicion check, sealed fingerprints, re-run of failed hidden tests), result records.
  - `ukemi try`: the whole cycle on a local forge, without GitHub.
  - Versioned data contracts with golden files and generated JSON Schemas.
  - CI: lint, types, import contracts, tests, zizmor, gitleaks, pip-audit, wheel smoke test.
- Bench configurations for `mahmoud/boltons` and `wireservice/csvkit`.

### Changed

- The design of `ukemi report` version 2 (report-design.md): one file of views, with the
  exact text of each element: the file, the command, the header, the overview, the area and
  file views, the architecture view, the visual system, the checks the page must pass, how it
  is verified and where the code goes. ADR-016 keeps the report one file, now of views. No code
  changes yet.

- The model of `ukemi report` version 2, for a CTO: an area layer above the unchanged model
  per module (knowledge-model.md, section 12), with key authors, proven people over 90 days,
  a continuity verdict, fixes and reverts, entry points, side effects, the four signals of
  what must not fail, and the architecture map's graph and layout. Counts of passes exist only
  per area, over 90 days, so that no two counts can be subtracted; ADR-009 records the limits
  no page rule closes. Q-36 records the product owner's decisions, including the text
  participants must read before any client drill; Q-37 proposes `ukemi drill new --paths`. No
  code changes yet.

- Tickets state the need, not where or how (P4 v2). They read as a colleague or a product
  manager would write them and give the public interface the hidden tests call (names,
  parameters, defaults, return values, exceptions), never the module or internal function to
  change, nor the approach, so that an exercise tests knowledge of the code again (Q-34).
- Everything a drill participant sees is in English, as the rest of Ukemi (ADR-012): the
  script, its questions and the end survey, the exercise page, the invitation and the verdict
  messages. Files and command are renamed: `exercise-<login>.sh`, `sh exercise-<login>.sh
  submit` (was `rendre`), `<login>-answer.zip`, the folders `send/` and `received/`, the
  clone `exercise/`, and `<login>-submit.sh` in the former bundle journey. Questions take `y`
  or `n`, and `g` gives up at the last-attempt question.
- The repair call sends the rejected answer back as the model's own turn, followed by the
  problems, so the model corrects it instead of drawing a new one (Q-29).
- Spec sections 1.5 (market) and 1.6 (business model) revised on 9 December 2026: hiring,
  skills, productivity, code-analysis, review and understanding tools compared on four
  criteria; threats ranked; list price, value metric, rotation of participants, deployment
  target and a 90-day validation plan with stop criteria.

### Removed

- The treemap, "Look here first" and "Drills by module" of the first page, with
  `domain/treemap.py`.

### Fixed

- The report's architecture map gives each edge its own lane between columns and its own
  ports, and carries long edges along channels between rows: no edge crosses a box, and two
  edges toward different targets never share a segment, held by a property test.
- The report's wording, after review: the overview's title never calls a suggested area
  "yours" (`{k} of the {n}`, `all {n}`, `each of the {n}`); the header reads `{repo}, team of
  {k}, {date}.`; an area neither confirmed nor suggested shows `Where it sits` even with two
  signals; a file no one imports has no `These files import` line; the breadcrumb of a file
  that is its own area is `Overview / {file}`; and without a confirmed area the command prints
  `{s} suggested as must not fail`.
- `ukemi report` on a repository without `.ukemi.yml` took `.` as its only source, so in a
  `src/` layout `src/pkg/a.py` was named `src.pkg.a` and no import resolved: on the Ukemi
  repository the import graph had 0 links instead of 322. The report now finds the sources
  as `ukemi init` does, with the same function, prints them
  (`sources: src (the src layout, no .ukemi.yml)`), and keeps `.` when it finds no layout.

- `ukemi report`: the reason of a barely-known module in "Look here first" now uses the
  legend's words, "people on the team changed it but none of them wrote enough of it"; it
  said "none of them wrote it", which the estimate does not claim.

- A sandbox run killed on its timeout could return while its container was still listed: the
  docker client, killed after its grace period (pytest runs as PID 1 and ignores SIGTERM), no
  longer waits for the removal `--rm` asks for, and `docker rm --force` can answer while the
  daemon's own removal is under way. The sandbox now returns once the container is gone, and
  reports an infrastructure error if it is still there a minute later. This is what made
  `test_cleanup_leaves_no_container` fail when it ran right after the timeout test.
- `sh exercise-<login>.sh submit` printed git's warning that `.venv` is ignored, with three
  `hint:` lines, in any project whose `.gitignore` ignores it: a participant would read it as
  an error. The script no longer names `.venv` to `git add`; it ignores it in the clone's own
  `.git/info/exclude`, so it still never leaves, and git's real errors still show.
- `ukemi drill new --difficulty` sent its second draw to the AI without a key, and OpenAI
  answered 401: each draw built a new AI client, and the key had left the environment at the
  first one. The client is now built once per process and reused by every draw. A run that
  finds no key for OpenAI or Anthropic stops before any request, naming the variables to set,
  instead of sending one without a key.
- Two exercises generated from one repository, week and run index got the same id when they
  drew the same module, so an answer to one could be judged against the other, for instance
  in a drill whose second exercise was generated in advance. The id's hash now takes a random
  nonce drawn for each generation (Q-33). A drill also records the commit each participant's
  file carries, the script names it in `answer.json` (version 3), and `ukemi drill judge`
  refuses an answer from a file that drill did not send, even if two ids collide by chance.
- An AI provider refusing the credentials (HTTP 401 or 403) failed each candidate in turn,
  so a missing key cost every candidate of the run, and the error quoted the provider,
  which may echo part of the key. It now stops the run at once as a configuration error
  (exit code 2) that names `UKEMI_LLM_API_KEY` and quotes nothing; the bench experiment
  stops its series the same way.
- `bench/review_experiment.py` applied its stop rule to an absolute count: four bugs found
  out of four judged read as "the series survives". A series now keeps drawing run indexes
  until ten exercises are judged, is inconclusive below ten, and each run index leaves its
  run report so a generation that published nothing can be explained.
- A provider failure in the blind solve (P7) discarded a validated candidate, although P7
  is a signal, not a gate, in M1 (spec 7.2, step 8): the stage is now recorded as failed,
  the seal says `error`, and the candidate goes on to the debrief.
- A hidden test file returned inside a Markdown code fence, as open-weight models often do,
  failed check C2 and wasted the candidate. The fence around a whole file is now removed
  before any check (Q-27), and a file that still does not parse is reported with its error
  class and line, for example "SyntaxError at line 1 of 2", never with its content.
- Analysis found no eligible module on macOS: its temporary directories sit under `/var`, a
  symlink to `/private/var`, so pytest built every test id against a root it did not collect
  from, and no test was ever counted as covering a module. Ukemi now runs pytest from the
  resolved path.
