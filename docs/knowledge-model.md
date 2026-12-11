# The knowledge model of `ukemi report`

`ukemi report REPO [--drills DIR ...] [--team FILE] --out report.html` shows how well the
current team knows each **area** of the code: a part of the repository that `.ukemi.yml` names,
such as order routing or the ledger, or by default a first-level folder (section 1.2). This page
defines the model and every formula; [report-design.md](report-design.md) defines what the page
says. The changes they need in the specification are in `docs/spec-questions.md`, Q-35 and Q-36.

The model has three layers, and **measurement prevails over estimation**:

1. **Estimation from git, per module.** Who among the current team authored each module (a
   Python file), and how much of it they are likely to remember. Lines written by AI agents
   never count as anyone's knowledge.
2. **Measurement from drills, per area.** Drill results on the area's modules, which fade with
   time like memory does. They replace the estimate on the modules the drills covered.
3. **Aggregation per area.** An area's state is the state of its lines; its bus factor, the
   share of it written by agents and the evidence for it come from its modules.

Nothing in the report identifies a person: per-person values exist only in memory while the
report is computed, and the page shows counts (section 9).

## 1. Inputs

| Input | Definition |
|---|---|
| Report date `T` | The time the command runs, in UTC. Every age below is `T` minus a date, in days (fractional). |
| Module | A file tracked by git, ending in `.py`, under the `sources` of `.ukemi.yml`, neither a test nor excluded, as `ukemi analyze` picks them. Without a configuration: every tracked `.py` file except tests (under `test/` or `tests/`, or named like a pytest file), files under `doc/`, `docs/`, `examples/`, `misc/`, `scripts/`, `tools/`, `bench/` or `benchmarks/` at the root, `setup.py`, and small `__init__.py` files. |
| Lines of a module | Its lines of code at `HEAD`, as `ukemi analyze` counts them (no blank line, no comment). |
| History | `git log HEAD --no-merges --use-mailmap --find-renames --numstat`, with the notes `refs/notes/ai` when they exist. A rename is not a creation: the file keeps its history and its creator. |
| Identity | The author's e-mail after `.mailmap`, lower-cased. Two e-mails of one person are merged only by `.mailmap` or by the team file. |
| Team | The people listed in `--team` (section 1.1). Without it: every human author with at least one human change in the 365 days before `T`. |
| Drills | The drill directories given with `--drills`, each made by `ukemi drill new` (section 4). |
| Area | A named set of modules, critical or not (section 1.2). Every module belongs to exactly one area. |

### 1.1 The team file

One person per line; a line lists the e-mails and names that person commits under, separated
by commas. Blank lines and lines starting with `#` are ignored. A git identity matches a line
when its lower-cased e-mail or its exact name appears on it.

```
# current team, 11 December 2026
alice@example.com, Alice Martin, 12345+alice@users.noreply.github.com
bob@example.com
```

The file is read, never copied: no part of it reaches the report.

### 1.2 Areas

An area is declared in `.ukemi.yml`:

```yaml
areas:
  - name: Order routing
    paths: ["routing/**"]
    critical: true
  - name: Ledger
    paths: ["ledger/**", "accounting/journal.py"]
    critical: true
  - name: Reporting
    paths: ["reporting/**"]
```

| Key | Definition |
|---|---|
| `name` | 1 to 40 characters, unique in the file regardless of case. Shown as written. |
| `paths` | One glob or more, relative to the repository root, matched as `critical_paths` and `exclude` are. |
| `critical` | `true` or `false`; `false` when left out. |

- **Membership.** A module belongs to the first area of the file, in order, with a glob that
  matches its path.
- **Default areas.** The modules that no declared area covers, which are all of them without
  `areas`, are grouped per entry of `sources` by the first folder of their path below it. While
  every such module sits under one single folder, that folder is entered and the grouping
  starts again below it. A module that sits directly at the grouping level is an area by
  itself. An area is named after its folder (`ledger`) or its file (`iterutils.py`); when two
  areas would share a name, each takes its path from the repository root instead.
  - Ukemi, with the source `.`: every module is under `src/`, then under `src/ukemi/`, so the
    areas are `adapters`, `application`, `contracts`, `domain` and `ports`, and each module
    directly in `src/ukemi/`, such as `cli.py`, is an area of one module.
  - boltons: every module is under `boltons/`, which holds files only, so each of its 29
    modules is an area.
- **Critical.** An area is critical when it says `critical: true`, or when at least one of its
  modules matches a glob of `critical_paths`, which is still read. When no area is critical,
  every area counts as critical, and the page says so.
- **Lines of an area.** The sum of its modules' lines.

## 2. Human changes and agent changes

A **change** is one commit touching one module, with at least one line added or removed. Each
change is human or agent, decided in this order:

1. **Git AI note.** When the commit has a note under `refs/notes/ai` with a schema version
   `authorship/3.x` (Git AI Standard v3.0.0), the module's lines attested by an AI key (prefix
   `s_`, or a bare 16-character hexadecimal legacy key) are agent lines. The change is human when
   agent lines are fewer than half of the lines it adds; a change that only removes lines is
   human. Lines attested by a human key (`h_`) and untracked lines count as human.
2. **Agent trailer.** Otherwise, the whole commit is agent-written when one of its
   `Co-authored-by:` trailers names a known agent (below).
3. **Agent author.** Otherwise, the whole commit is agent-written when its author names a known
   agent, or is any account whose name ends in `[bot]`.
4. Otherwise the change is human.

**Known agents** are the `known_agents` of `.ukemi.yml`, which the analysis already uses
(by default Claude, Copilot, Cursor, Codex and Devin): a trailer or an author names one when
the name appears, case-insensitively, in the trailer's value or in the author's name and
e-mail (`Claude <noreply@anthropic.com>` names Claude). The list stays configurable, and the
command names, in its own output and never in the page, the `Co-authored-by` identities that
match no known agent and therefore count as people, so that a missing agent can be added.

**Agent Trace.** Agent Trace v0.1.0 does not fix where traces are stored: they are read only
where they are found, never searched for. The reader is added once the record's fields are
checked against the specification.

An agent change is nobody's knowledge, not even the knowledge of the person who committed it: it
counts only as a change by someone else (section 3.1, `AC`).

## 3. The estimate from git

### 3.1 Degree of authorship

For a person `d` and a module `f`, the degree of authorship of Avelino et al. (ICPC 2016), who
take it from Fritz et al. (TOSEM 2014), computed on human changes only:

```
DOA(d, f) = 3.293 + 1.098 · FA + 0.164 · DL − 0.321 · ln(1 + AC)
```

| Term | Definition here |
|---|---|
| `FA` | 1 if `d` made the change that created `f`, and that change is human; otherwise 0. |
| `DL` | The number of human changes by `d` to `f`. |
| `AC` | The number of changes to `f` by anyone else, plus every agent change to `f`, including those `d` committed. |

`DOA` is computed for every human who made at least one human change to `f`, team or not. Its
normalised value is `DOA_N(d, f) = DOA(d, f) / max over d' of DOA(d', f)`.

`d` is an **author** of `f` when `DOA_N(d, f) > 0.75` and `DOA(d, f) ≥ 3.293`.

Examples: the creator who never touched it again, with no other change, `DOA = 4.555`; one
change among one other, `3.234`, not an author; three changes among three others, `3.340`.

### 3.2 Retention

How much of `f` a person still holds decays exponentially with the time since their last
human change to it, and repeated changes on different days slow the decay:

```
R(d, f, T) = 2 ^ ( −(T − t_last) / h )        h = H · (1 + ln n)
```

| Symbol | Definition |
|---|---|
| `t_last` | The date of `d`'s last human change to `f`. |
| `n` | The number of distinct days (UTC) on which `d` made a human change to `f`. |
| `H` | The half-life of a single change: 45 days. |

| Days with a change `n` | Half-life `h` | `R` after 30 days | after 90 days | after 180 days |
|---|---|---|---|---|
| 1 | 45 days | 0.63 | 0.25 | 0.06 |
| 2 | 76 days | 0.76 | 0.44 | 0.19 |
| 5 | 117 days | 0.84 | 0.59 | 0.35 |
| 10 | 149 days | 0.87 | 0.66 | 0.43 |

The half-life comes from Krüger et al. (ICSE 2018): their fit of Ebbinghaus' curve,
`R = e^(−t/S)`, has a memory strength `S` of 65 days, that is a half-life `S · ln 2` of 45 days.
The curve holds only when edits are ignored; repeated edits, and the share of a file's code a
developer wrote, keep familiarity up. The logarithm, which gives each further day of changes a
smaller gain, is Ukemi's way of taking repetition into account; ownership is taken into account
by the degree of authorship itself (3.1). Drills are there to calibrate both.

### 3.3 Who knows a module, by estimate

The **bus factor** of `f` is the number of team members who are authors of `f`. For a module of
one file, this is the truck factor of Avelino et al. restricted to the current team: removing
every one of them leaves the file without an author. An author on the team **remembers** `f`
when `R(d, f, T) ≥ 0.5`, within one half-life of their last change for a single change.

The team's authors set the state; forgetting lowers it by one step at most, and never below
fragile while an author is on the team. Git cannot tell that an author has forgotten everything:
only drills can measure that nobody knows a module that someone on the team wrote.

| Estimated state | Condition |
|---|---|
| well known | 2 or more team authors, at least 2 of whom remember |
| fragile | 2 or more team authors, fewer than 2 of whom remember; or 1 team author, however long ago |
| barely known | no team author, but people on the team changed it |
| nobody knows | no team author, and nobody on the team changed it |

A module written by a current team member and unchanged for two years is therefore fragile, not
nobody knows.

### 3.4 Who holds an area, by estimate

The **bus factor** of an area `A` is the truck factor of Avelino et al. (ICPC 2016), computed on
lines instead of files and restricted to the current team. A line of `A` is **covered** while
its module has at least one author on the team (3.1). The team's authors are ranked by the lines
of `A` they author, the lines of the modules of `A` they are an author of, most first, ties in a
fixed order. They are then removed one at a time, in that order, until less than half of the
lines of `A` remain covered; the bus factor is the number of people removed. When less than half
of `A` is covered from the start, the bus factor is 0: the area rests on no one. For an area of
one module, it is the number of that module's authors on the team (3.3).

One of those people **remembers** `A` when they remember (`R ≥ 0.5`, 3.2) the modules that hold
at least half of the lines of `A` they author. The page counts those who do not.

## 4. The measurement from drills

### 4.1 What counts

From each drill directory: the judged attempts of `change_request` exercises, with the module
of the exercise and the participant's login read from the drill's own files. Left out:
attempts `not_judged`, injected bugs, and every attempt on an exercise whose end survey says an
assistant was used (the survey promises that a yes only leaves the exercise out of the
measurement). The login identifies a person across drills, so nobody counts twice; it never
leaves the computation. An attempt belongs to the area that holds its module today.

A **drill taken** is one participant's work on one exercise; it is dated by its first counted
attempt. A module is **drilled** when at least one counted attempt was on it.

### 4.2 Measured pass rate of an area

For an area `A` and a participant `j`: the most recent exercise on a module of `A` that `j` did,
and in it the best attempt. `s_j` is 1 if that attempt passed, else 0; `t_j` is the time it was
judged. A pass is evidence that fades like memory:

```
M(A, T) = (1 / n_A) · Σ_j  s_j · 2 ^ ( −(T − t_j) / H )
```

`n_A` is the number of distinct participants on `A`, and `H` the same 45 days. `M` is computed,
and the area is **measured**, only when `n_A` is at least `privacy.min_group_size` (3). The
passes and participants are shown only then; the date of the last drill is always shown.

| Measured state (`n_A ≥ 3`) | Condition |
|---|---|
| well known | `M ≥ 0.75` |
| fragile | `0.5 ≤ M < 0.75` |
| barely known | `0 < M < 0.5` |
| nobody knows | `M = 0` |

Drill results exist per area, never per module: areas share no attempt, so no published result
can be subtracted from another to isolate one person's.

## 5. The state of the code

### 5.1 The state of a module

A drilled module of a measured area takes the area's **measured** state. Every other module
keeps its **estimated** state (3.3), drawn hatched. The four states are ordinal, from well known
to nobody knows; "estimated" is not a fifth state but the source of one.

### 5.2 Code by state

The lines of an area split into at most eight parts, one per state and source, in this order:
well known measured, well known estimated, fragile measured, fragile estimated, barely known
measured, barely known estimated, nobody knows measured, nobody knows estimated.

### 5.3 The state of an area

An area takes the state of its **median line**: its `L` lines ranked in the order of 5.2, the
line at position `⌈L / 2⌉` gives both the state and the source. At least half of the area is in
that state or a better one, and at least half in that state or a worse one; this is the median
of an ordinal scale, weighted by lines. The area's state is measured when that line is.

An area is **proven** when its state is well known and measured.

## 6. What else an area shows

### 6.1 Share written by AI agents

```
agent_share(A) = agent lines added to the modules of A / all lines added to them
```

over the whole history read (section 1), each module's history following its renames as in
section 2. The agent lines of a change are, with a Git AI note, the lines the note attests to an
AI key, at most the lines the change adds; without a note, all the lines it adds when the change
is an agent's (trailer or author), none otherwise. These are lines written, not lines present
today: a line rewritten counts each time it is written.

The share is **unknown** for every area when the history holds no evidence of agents at all: no
valid Git AI note, no trailer naming a known agent, no author naming a known agent or ending in
`[bot]`. Without such evidence, 0% would only say that the team does not record its agents.

### 6.2 Facts per module

The map's tooltips show, per module, its authors on the team (3.3) and two facts that change no
state and no order:

| Fact | Definition |
|---|---|
| `fan_in(f)` | The number of other modules that import `f` (static imports, as `ukemi analyze` reads them). |
| `churn(f)` | The number of changes to `f`, human or agent, in the 90 days before `T`. |

## 7. The riskiest areas first

Each state has a risk weight: nobody knows 3, barely known 2, fragile 1, well known 0. Areas are
ordered by risk weight, highest first, then by lines, most first, then by name. The tables of
the page and the choice of the areas to work on follow this order.

## 8. Indicators

### 8.1 Drills taken and people

The drills taken in the 90 days before `T` (4.1), and the number of distinct participants among
them.

### 8.2 Proven share of the critical code

```
proven(T) = lines of the drilled modules of critical areas measured well known
            / lines of all critical areas
```

It is the share of the critical code drawn as "well known, measured" in the page's bars.

### 8.3 Median time to solve a drill

The median of the minutes of the passing drills taken in the 90 days before `T`, each counted
once with the minutes of its first passing attempt, as declared by the participant's machine
(the known limit of the drill protocol). It exists only with at least 3 values.

### 8.4 Month by month

From the calendar month (UTC) of the first drill taken to the month of `T`, the last twelve at
most; without any drill taken, there is nothing to show. For each month: the drills taken in it,
and `proven` at its last instant, at `T` for the month of `T`. Every month is computed on
today's areas and today's lines, with the attempts judged up to that instant.

The **first month** is the month of the first drill taken. The proven share's change since then
is `proven(T) − proven(end of the first month)`, in points; the median time of the first month
is computed as in 8.3, on the passing drills taken in it.

### 8.5 Since last month

The model is computed again at `T'`, the same day of the previous month (the last day of that
month when it is shorter), with the history and the attempts up to `T'`, the team as it is at
`T`, the modules and lines of the last commit before `T'`, and today's area definitions. Among
the areas whose state differs between `T'` and `T` (an area without modules at `T'` is not
compared), one is named: critical first, then the largest change of risk weight, then an
improvement before a decline, then more lines, then the name. The drills taken on it between
`T'` and `T` are counted.

### 8.6 The first report

A report is the **first report** when no drill was taken up to `T`. It gives no verdict: every
state is estimated, and the page shows no proven share, no progress and no change since last
month (report-design.md, section 3).

## 9. Privacy

- Per-person values (`DOA`, `R`, a participant's outcome) live in memory during the computation
  and are never written anywhere.
- The page shows counts only: per area, its bus factor and how many of those people forget it,
  its participants, passes and drills taken; per module, its authors on the team. It never
  shows a name, an e-mail, a login or a pseudonym.
- A drill result needs at least 3 participants on the area (spec 1.4, SEC-14); a median time
  needs at least 3 values. Results exist per area only (4.2).
- An action the page suggests names an area and a number of people, never a person.
- Known limit: a value that changes from one month to the next can follow a single drill. The
  values are counts of people and shares of lines, never a person's result.
- A test generates the report on a repository and checks that no author name or e-mail of the
  repository, and no drill login, appears in the HTML.

## 10. Parameters and their status

| Parameter | Value | Status |
|---|---|---|
| `DOA` coefficients and author thresholds | as in 3.1 | Confirmed in Avelino et al., ICPC 2016 by the product owner: 3.293, 1.098 for `FA`, 0.164 for `DL`, 0.321 on `ln(1 + AC)`; normalised above 0.75 and absolute at least 3.293. Signs: `+DL`, `−ln(1 + AC)`, as the model reads (own deliveries add, others' changes dilute). |
| Half-life `H` | 45 days | Krüger et al., ICSE 2018: memory strength of 65 days, a half-life of 45; measured by self-reported familiarity of 60 developers, and valid when edits are ignored. |
| Repetition `1 + ln n` | | Ukemi's choice, consistent with the paper's finding that repeated edits keep familiarity up. |
| Remembers | `R ≥ 0.5` | Ukemi's threshold: within one half-life. It only separates well known from fragile (3.3). |
| Truck factor on lines, half of the area | 3.4 | Avelino et al. count files and stop at half of them; Ukemi weighs files by their lines. |
| Measured thresholds | 0.75 / 0.5 | Ukemi's thresholds. |
| State of an area | the median line (5.3) | Ukemi's choice: the median of an ordinal scale. |
| Minimum group | 3 | `privacy.min_group_size` (spec 6.4), for drill results and median times. |
| Windows | 90 days for drills, times and churn; 365 days for the default team; 12 months of progress | Ukemi's choices. |

## 11. What the estimate does not claim

The specification's own diagnosis (section 1.1) is that authorship-based metrics break when
agents write the code. The estimate is kept because a first report on a repository without
drills must say something, and it is marked as such: agent changes are removed, the estimate is
hatched, and once 3 people have taken drills on an area, their results replace it on the
modules those drills covered. The first report says so in its title: "Git suggests".

## Sources

- G. Avelino, L. Passos, A. Hora, M. T. Valente, "A Novel Approach for Estimating Truck
  Factors", ICPC 2016, arXiv:1604.06766.
- G. Avelino, L. Passos, A. Hora, M. T. Valente, "Assessing Code Authorship: The Case of the
  Linux Kernel", OSS 2017, arXiv:1703.02925.
- T. Fritz, G. C. Murphy, E. Murphy-Hill, J. Ou, E. Hill, "Degree-of-Knowledge: Modeling a
  Developer's Knowledge of Code", ACM TOSEM 23(2), 2014.
- J. Krüger, J. Wiemann, W. Fenske, G. Saake, T. Leich, "Do You Remember This Source Code?",
  ICSE 2018, doi:10.1145/3180155.3180215.
- Git AI Standard v3.0.0, `specs/git_ai_standard_v3.0.0.md` in the git-ai-project/git-ai
  repository (read for this page).
