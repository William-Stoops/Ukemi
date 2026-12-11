# The knowledge model of `ukemi report`

`ukemi report REPO [--drills DIR ...] [--team FILE] --out report.html` shows, per module, how
well the current team knows the code. This page defines the model and every formula before any
code is written; [report-design.md](report-design.md) defines what the page says. The changes
they need in the specification are in `docs/spec-questions.md`, Q-35.

The model has three layers, and **measurement prevails over estimation**:

1. **Estimation from git.** Who among the current team authored each module, and how much of
   it they are likely to remember. Lines written by AI agents never count as anyone's knowledge.
2. **Measurement.** Drill results on the module, which fade with time like memory does.
3. **Importance.** Whether the module is critical, how many modules depend on it, how often it
   changes. Importance never changes a module's state; it decides where to look first.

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

## 4. The measurement from drills

### 4.1 What counts

From each drill directory: the judged attempts of `change_request` exercises, with the module
of the exercise and the participant's login read from the drill's own files. Left out:
attempts `not_judged`, injected bugs, and every attempt on an exercise whose end survey says an
assistant was used (the survey promises that a yes only leaves the exercise out of the
measurement). The login identifies a person across drills, so nobody counts twice; it never
leaves the computation.

For a module `f` and a participant `j`: the most recent exercise on `f` that `j` did, and in it
the best attempt. `s_j` is 1 if that attempt passed, else 0; `t_j` is the time it was judged.

### 4.2 Measured pass rate

A pass is evidence that fades like memory:

```
M(f, T) = (1 / n_f) · Σ_j  s_j · 2 ^ ( −(T − t_j) / H )
```

`n_f` is the number of distinct participants on `f`, and `H` the same 45 days. `M` is computed
and shown only when `n_f` is at least `privacy.min_group_size` (3); the number of exercises on
`f` is always shown.

| Measured state (`n_f ≥ 3`) | Condition |
|---|---|
| well known | `M ≥ 0.75` |
| fragile | `0.5 ≤ M < 0.75` |
| barely known | `0 < M < 0.5` |
| nobody knows | `M = 0` |

The median time of a module is the median of the minutes of the passed attempts, as declared by
the participants' machines (the known limit of the drill protocol).

## 5. The state of a module

A module with at least 3 participants takes its **measured** state, whatever git says. Every
other module takes its **estimated** state, drawn hatched. The four states are ordinal, from
well known to nobody knows; "estimated" is not a fifth state but the source of one.

## 6. Importance

| Term | Definition |
|---|---|
| `critical(f)` | 1 if `f` matches a glob of `critical_paths` in `.ukemi.yml`, else 0. |
| `fan_in(f)` | The number of other modules that import `f` (static imports, as `ukemi analyze` reads them). |
| `churn(f)` | The number of changes to `f`, human or agent, in the 90 days before `T`. |

```
I(f) = 2 · critical(f) + fan_in(f) / max(1, max fan_in) + churn(f) / max(1, max churn)
```

`I` lies between 0 and 4; the maxima are taken over all modules of the report.

## 7. Where to look first

Each state has a risk weight: nobody knows 3, barely known 2, fragile 1, well known 0. The
priority of a module is

```
P(f) = risk(f) · (1 + I(f))
```

The five modules of highest priority are listed, with `P > 0` only; ties go to the module with
more lines, then to the path in alphabetical order.

## 8. The share of well-known code over time

Twelve points: `T` and the same day of each of the eleven previous months. At each point
`T_k`, the model above is recomputed with the history and the drills up to `T_k` and the team as
it is at `T`, and

```
share(T_k) = lines of well-known modules at T_k / lines of all modules at T_k
```

where lines are counted in the tree of the last commit before `T_k`.

## 9. Privacy

- Per-person values (`DOA`, `R`, a participant's outcome) live in memory during the computation
  and are never written anywhere.
- The page shows, per module, counts only: people who know it, exercises, participants and
  passes. It never shows a name, an e-mail, a login or a pseudonym.
- A measured cell needs at least 3 participants (spec 1.4, SEC-14).
- A test generates the report on a repository and checks that no author name or e-mail of the
  repository, and no drill login, appears in the HTML.

## 10. Parameters and their status

| Parameter | Value | Status |
|---|---|---|
| `DOA` coefficients and author thresholds | as in 3.1 | Confirmed in Avelino et al., ICPC 2016 by the product owner: 3.293, 1.098 for `FA`, 0.164 for `DL`, 0.321 on `ln(1 + AC)`; normalised above 0.75 and absolute at least 3.293. Signs: `+DL`, `−ln(1 + AC)`, as the model reads (own deliveries add, others' changes dilute). |
| Half-life `H` | 45 days | Krüger et al., ICSE 2018: memory strength of 65 days, a half-life of 45; measured by self-reported familiarity of 60 developers, and valid when edits are ignored. |
| Repetition `1 + ln n` | | Ukemi's choice, consistent with the paper's finding that repeated edits keep familiarity up. |
| Remembers | `R ≥ 0.5` | Ukemi's threshold: within one half-life. It only separates well known from fragile (3.3). |
| Measured thresholds | 0.75 / 0.5 | Ukemi's thresholds. |
| Minimum group | 3 | `privacy.min_group_size` (spec 6.4). |
| Churn window, default team window | 90 days, 365 days | Ukemi's choices. |

## 11. What the estimate does not claim

The specification's own diagnosis (section 1.1) is that authorship-based metrics break when
agents write the code. The estimate is kept because a first report on a repository without
drills must say something, and it is marked as such: agent changes are removed, the estimate is
hatched, and the first drill on a module replaces it.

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
