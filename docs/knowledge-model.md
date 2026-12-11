# The knowledge model of `ukemi report`

`ukemi report REPO [--drills DIR ...] [--team FILE] --out report.html` shows, per module, how
well the current team knows the code. This page defines the model and every formula before any
code is written; [report-design.md](report-design.md) defines what the page says. The changes
they need in the specification are in `docs/spec-questions.md`, Q-35.

Sections 1 to 9 define the model per module; section 12 adds a layer per **area**, a group of
modules, which the report's views are built on (ADR-016).
The area layer changes nothing in the module model: it is computed from it and from the same
history.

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
more lines, then to the path in alphabetical order. Version 2 of the page lists areas instead,
by the severity of 12.5; the risk weights still order the modules of an area's view.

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
- The page shows counts only. It never shows a name, an e-mail, a login, a pseudonym, nor who
  a former team member is.
  - Per area (section 12): key authors, main and former authors, people tried and proven.
  - Per module: authors on the team, exercises and participants.
  - Per drill: participants.
- **Counts of passes exist at one level only:** the area, over 90 days (12.4), when at least
  `privacy.min_group_size` (3) people took a drill on it (spec 1.4, SEC-14).
  - No count of passes is published per module, per drill or from one month to the next, so
    that no two counts overlap and none can be subtracted from another (Q-36).
  - A module's measured state is shown as a state, never as a count.
- **Known limits**, which no rule of the page closes:
  - **A unanimous result** speaks for each person: `0 of 4 passed` tells whoever knows the four
    that all of them failed.
  - **Two reports,** generated before and after one person's drill, differ by that person's
    result.
  - The organiser of a drill already sees each participant's verdict in `ukemi drill status`.

  The hosted version will close the first two with monthly snapshots, generated by Ukemi alone,
  and raw results that never leave Ukemi (ADR-009).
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

## 12. The area layer

A CTO reads the code by its parts, not by its files. An **area** groups modules; every value
below is built from the module model or from the history it reads. The page and its exact texts
are in [report-design.md](report-design.md).

### 12.1 Areas

A module belongs to one area, assigned in this order:

1. When `.ukemi.yml` has the key `areas`, to the first area with a glob of `paths` that covers
   it.
2. Otherwise, by the default rule:
   - take the module's import root (`import_roots` in `application/analyze.py`) and split its
     path below that root into parts;
   - when every module of the report shares the same first part (one top-level package, as in
     `src/desk/…` or `boltons/…`), the depth `d` is 1, otherwise 0;
   - a module with more than `d + 1` parts belongs to the folder made of its first `d + 1`
     parts; any other module is an area by itself.

A declared area that matches no module is left out of the page. A glob of a declared area that
also covers modules of an area declared before it loses them to that area, since the first area
that matches wins. The command names both in its output (Q-36).

Examples:
- `src/desk/routing/matcher.py` belongs to `src/desk/routing/`;
- `src/desk/cli.py` is the area `src/desk/cli.py`;
- in boltons, each `boltons/x.py` is an area of its own;
- in Ukemi, `src/ukemi/domain/` is an area.

For each area:

| Value | Definition |
|---|---|
| `key` | The folder's path with a trailing `/`, or the file's path. For a declared area, the folder its modules share with a trailing `/`, or its module's path when it has only one (Q-36). |
| `name` | The name given under `areas`. Otherwise, for a folder, its last part with `_` and `-` replaced by spaces and its first letter in upper case (`order_routing` gives `Order routing`); for a file, its name (`cli.py`). |
| `display_path` | The key without the import root and without the single top-level package (`routing/`, `cli.py`). |
| `slug` | The name in lower case, each run of characters outside `[a-z0-9]` replaced by `-`, without `-` at either end; on a clash, `-2`, `-3`… in the order of the keys. |
| `{area}` | The name within a sentence. When it is one capital letter followed only by lower-case letters, digits and spaces, its first letter goes to lower case (`order routing`); otherwise it is the name as written (`API gateway`, `cli.py`). |
| `{Area}` | The name as written, at the start of a sentence. |

### 12.2 The figures of an area

| Value | Definition |
|---|---|
| `lines` | The sum of its modules' lines. |
| `code_by_state` | The share of its lines in each pair of state and source: well known, fragile, barely known and nobody knows, each measured or estimated. |
| `state` | The state that covers the most lines; on a tie, the worse one. |
| `state_measured` | True when the modules with a measured state hold at least half of the area's lines. |
| `ai_share` | Over the 365 days before `T`: the lines added by agent changes, divided by all lines added, on its modules. For a change with a Git AI note, the lines attested to an AI key (at most `added`) go to the agent and the rest to people; an agent change by trailer or author goes entirely to the agent. `None` when no line was added. |
| `last_drill` | The date of the last judged and counted attempt (4.1) on one of its modules, whatever its date. |
| `dependents` | The number of modules outside the area that import at least one of its modules. |
| `fixes_90` | The number of commits in the 90 days before `T`, by people or agents, that touch one of its modules and whose subject is a fix (12.6). |
| `churn_90` | The number of changes to its modules in those 90 days, the sum of their `churn` (6). |
| `main_authors` | The number of people, on the team or not, who are an author (3.1) of at least one of its modules. |
| `former_authors` | Among them, those not on the team. |
| `former_last_change` | The date of the last human change to the area by one of those people. |

### 12.3 Key authors, from git

The truck factor as Avelino et al. (ICPC 2016) define it, applied to the area and limited to
the current team. It is computed exactly up to 3 people, rather than with their greedy estimate
(Q-36, point 5).

1. For each module `f` of the area, `A(f)` is the set of its authors (3.1) who are on the team.
2. `tf` is the size of the smallest set of 0, 1, 2 or 3 team members whose departure leaves more
   than half of the area's modules with no team author.
3. Only people who are an author of a module with at most 3 team authors are tried: the
   departure of 3 people cannot empty a module that has 4.
4. When no set of 3 is enough, `tf` is **more than 3**.

`tf = 0` when more than half of the modules already have no team author.

**Why not the greedy estimate.** The greedy estimate removes the author of the most modules
first, and it can count too many people, which errs towards `Holds`. Take an area of 10 files:
- 4 files have no team author;
- P alone wrote 2;
- Q and R together wrote the other 4.

The greedy estimate removes Q, then R, and gives 2. Yet P's departure alone leaves 6 files of
10 without an author: `tf = 1`.

Properties, with "more than 3" above 3:
- `tf` is between 0 and the number of team members who are authors in the area;
- adding a team author never lowers `tf`.

Retention plays no part in `tf`: forgetting shows in the states, not here.

### 12.4 Proven people

The window `W` is the 90 days before `T`. Only the attempts the measurement already counts (4.1:
change requests, judged, with no assistant declared) are kept, on a module of the area, judged
within `W`.

For each participant `j`: their most recent exercise on the area within `W`, and in it their
best attempt (the first that passed, otherwise the last).

- `tried`: the number of participants.
- `proven`: the number of those whose best attempt passed.

`proven` is shown only when `tried ≥ min_group`. The window is sharp, without decay: someone
passed recently or did not, which is what a CTO reads. Decay stays in the module states (4.2).

This is the only count of passes the report publishes (section 9).

### 12.5 The continuity verdict

| Source | Condition | Verdict | Label |
|---|---|---|---|
| measured (`tried ≥ 3`) | `proven ≥ 2` | holds | `Holds` |
| measured | `proven = 1` | one | `One person` |
| measured | `proven = 0` | nobody | `Nobody` |
| estimated (`tried < 3`) | `tf ≥ 2` | holds | `Holds, probably` |
| estimated | `tf = 1` | one | `One person, probably` |
| estimated | `tf = 0` | nobody | `Nobody, probably` |

Severity, for every "riskiest first" order:
1. nobody measured;
2. one measured;
3. nobody estimated;
4. one estimated;
5. holds estimated;
6. holds measured.

Within a level, more lines first, then the key.

### 12.6 Fixes and reverts

A commit is a fix when its subject (the first line of its message), in lower case, matches
`^(fix|hotfix|bugfix|revert)\b` or contains `hotfix`. That covers `fix: …`, `fix(api): …`,
`Fix rounding`, `Revert "…"` and `hotfix: …`. The `History` port gives each commit's subject.

### 12.7 Entry points

Read from each module's syntax tree, by a pure function in `domain/`. A module holds an entry
point of a kind:

| Kind | Read from |
|---|---|
| `http` | A function decorated by a call whose last attribute is `get`, `post`, `put`, `patch`, `delete`, `route`, `api_route` or `websocket` (`@app.get(…)`, `@router.post(…)`, `@bp.route(…)`), or by `api_view`; or a file named `urls.py` that defines `urlpatterns`. |
| `worker` | A function decorated by `task`, `shared_task`, or a call whose last attribute is `task` (`@app.task`, `@celery.task(…)`). |
| `cli` | An `if __name__ == "__main__":` block; a function decorated by `command` or `group` (`@click.command()`, `@app.command()`); or a target of `[project.scripts]` in the `pyproject.toml` at the repository's root, which the application reads with `tomllib` and passes to the domain. |

An **entry area** is an area one of whose modules holds an entry point.

### 12.8 What touches the outside

A catalogue shipped with the package, `src/ukemi/side_effects.json`, loaded and tested as
`ai_catalog.json` is. It lists categories, each with a label and import names:

| Category | Label | Imports |
|---|---|---|
| `payments` | Payment services | `stripe`, `adyen`, `braintree`, `paypalrestsdk`, `mollie`, `gocardless_pro`, `checkout_sdk` |
| `database` | Database | `psycopg`, `psycopg2`, `asyncpg`, `sqlalchemy`, `pymongo`, `motor`, `redis`, `pymysql`, `MySQLdb`, `sqlite3`, `django.db`, `peewee`, `tortoise`, `elasticsearch`, `cassandra` |
| `queue` | Message queue | `kafka`, `confluent_kafka`, `aiokafka`, `pika`, `aio_pika`, `kombu`, `nats` |
| `http` | HTTP services | `requests`, `httpx`, `aiohttp`, `urllib3`, `urllib.request`, `http.client`, `grpc` |
| `cloud` | Cloud services | `boto3`, `botocore`, `google.cloud`, `azure` |
| `messages` | E-mail and messages | `smtplib`, `sendgrid`, `twilio`, `slack_sdk` |
| `fix` | Trading venues (FIX) | `quickfix`, `simplefix` |

A module touches a category when a name it imports (`profiling.imported_names`, without the
repository's own modules) equals an entry, or starts with it followed by a dot. An area touches
its modules' categories, and keeps the libraries seen (`stripe`, `psycopg`) for the texts.

### 12.9 The four signals, and the suggestion

| Signal | Title shown | Raised when |
|---|---|---|
| S1 | `Many files depend on it` | `dependents ≥ max(5, p75)`, where `p75` is the 75th percentile (nearest rank) of the `dependents` of all areas. |
| S2 | `It changes and breaks often` | `fixes_90 ≥ 2`. |
| S3 | `It touches the outside` | The area touches at least one category (12.8). |
| S4 | `It handles requests` | The area is an entry area, or one of its modules is imported directly by a module that holds an entry point. Never for a shared library (12.10). |

The **status** of an area:
- **confirmed**: at least one of its modules matches a glob of `critical_paths`;
- **dismissed**: every one of its modules matches a glob of `not_critical`;
- **suggested**: neither, with at least 2 signals.

Suggested areas are ranked by number of signals, then `dependents`, then lines, all
descending. Only the first 5 are suggested.

The lines that confirm or dismiss an area, `{glob}`:
- for an area of the default rule, `"{key}**"` for a folder (`"src/desk/risk/**"`) and the path
  for a file;
- for a declared area, every glob of its `paths`, one per line. With
  `["src/desk/risk/**", "src/desk/limits.py"]`, the folder they share would give `src/desk/**`
  and confirm the whole package.

### 12.10 The graph of the architecture map

- **Edges between areas:** `a → b` when a module of `a` imports a module of `b` (the existing
  import graph, `a ≠ b`). The direction is the call's: from the importer to the imported.
- **Edges to categories:** `a → category` when `a` touches it.
- **Shared library:** an area imported by at least 75% of the other areas, when there are at
  least 4 areas. It is not drawn; the map's note names it.
- **Drawn areas:**
  - the confirmed areas, the suggested ones, the entry areas that lead to one of them, and the
    areas directly linked to a confirmed or suggested one, shared libraries left out;
  - 14 at most, keeping the confirmed and suggested ones first, then by `dependents`
    descending;
  - the others are counted in the note.
- **Drawn categories:** those a drawn area touches, 4 at most. Beyond that, the last ones in the
  catalogue's order are grouped as `Other services`.
- **Path from an entry point:** for each confirmed area, the shortest path, in the graph of drawn
  areas, from an entry area to it, plus its edges to categories. These edges are drawn dark;
  without an entry area, none is.

The layout is a pure, deterministic function in `domain/archmap.py`:

- **Columns.**
  - Column 0 holds the drawn entry areas; without any, the drawn areas no other drawn area
    imports.
  - Cycles (strongly connected components) are then condensed. Each area goes to column
    1 + its longest distance from column 0, with 3 inner columns at most: a deeper area stays
    in the last one.
  - The areas of one component share a column.
  - Categories go to a final column.
- **Rows.** Within each column, the order is the barycentre of the neighbours in the previous
  column (one pass from left to right); ties go by name.
- **Geometry**, in units of the `viewBox`:
  - each box is 180 × 78, with 50 between columns, 52 between rows and 40 at the top for the
    band titles;
  - an entry area linked to several neighbours may stretch in height over its neighbours'
    span.
- **Edges** are orthogonal, and each runs on its own.
  - An edge leaves its source's right side and enters its target's left side, each at a port
    of its own: outgoing ports spread over the upper half of a box, incoming ones over the
    lower half, in the order of the other end's row.
  - To the next column, it runs horizontally into the gap, down or up a lane of its own, then
    horizontally into the target. A gap widens, 8 units a lane, to hold all its lanes.
  - Any other edge (further right, within a column, or back to the left) goes down a lane of
    the gap after its source to a channel between two rows, along a track of its own, then up
    or down a lane of the gap before its target. A channel between rows holds 5 tracks; the
    channel under the last row holds any number.
  - It ends with an arrowhead.

Properties, checked with Hypothesis:
- no box overlaps another, and all fit in the `viewBox`;
- every edge leaves a box's side and ends on a box's side;
- no edge crosses a box, and two edges toward different targets never share a segment;
- every drawn edge stands for a real import;
- the same input gives the same output.

### 12.11 What the file view needs

- **Lines changed per month,** over the 6 calendar months (UTC) that end with the month of `T`:
  for each month, the lines added and removed by human changes, and those of agent changes,
  shared as in 12.2 for Git AI notes.
- **`importers` and `imports`:** the repository's modules that import the file, and those it
  imports.
- **The last human change** to the file, and whether its author is on the team.

### 12.12 The past, for trends

- At `T3`, the sample of three months ago (`monthly_samples(T)[-4]`), the month-by-month
  machinery computes again, with today's areas and statuses, the share of the critical code
  measured well known. It is a share of lines, from module states.
- No count of passes is computed for a past date: a change from one month to the next would
  isolate the people who took a drill in between (section 9).

### 12.13 Parameters

| Parameter | Value | Status |
|---|---|---|
| Key authors | exact up to 3, then "more than 3" | Product owner's decision (Q-36, point 5) |
| Window of proven people | 90 days | Ukemi's choice |
| Window of the AI share | 365 days | Ukemi's choice, as the team's window |
| Window of fixes | 90 days | As the churn window |
| Threshold of S1 | `max(5, p75)` | Ukemi's choice, after Zimmermann and Nagappan (ICSE 2008) |
| Threshold of S2 | 2 fixes | Ukemi's choice, after Nagappan and Ball (ICSE 2005) |
| Signals to suggest | 2 of 4 | Ukemi's choice |
| Suggestions at most | 5 | Ukemi's choice |
| Shared library | imported by 75% of the areas, from 4 areas | Ukemi's choice |
| Map | 14 areas and 4 categories at most | Readability |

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
- N. Nagappan, T. Ball, "Use of Relative Code Churn Measures to Predict System Defect Density",
  ICSE 2005.
- T. Zimmermann, N. Nagappan, "Predicting Defects using Network Analysis on Dependency Graphs",
  ICSE 2008.
