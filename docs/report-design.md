# The design of `ukemi report`

What the report says and how it looks, element by element, with the exact text of each. The
numbers come from [knowledge-model.md](knowledge-model.md). The report is for engineering
leaders: it answers "which parts of my code does the team still understand?" in one sentence,
then shows where.

Placeholders are in braces: `{repo}` is the name of the repository's directory, `{date}` the
report date as `11 December 2026`, `{p}` a percentage rounded to the nearest integer. Counts
agree in number: "1 module", "2 modules"; "1 person", "2 people".

## 1. The file

- One HTML file, in English, that makes no network request. Its Content Security Policy, in a
  `<meta http-equiv>` element:
  `default-src 'none'; style-src 'sha256-{style}'; script-src 'sha256-{script}'; font-src data:; img-src data:; base-uri 'none'; form-action 'none'`,
  where the two hashes are those of the page's only inline `<style>` and `<script>` blocks. No
  inline event handler, no inline `style` attribute: hashes do not cover them.
- The font is embedded as a data URI in `@font-face`: Atkinson Hyperlegible Next, version
  2.001, the Latin subset of the variable font (weights 200 to 800, 34 KB), under the SIL Open
  Font License 1.1, whose notice is copied in an HTML comment at the top of the file.
- `<title>`: `{repo}: who knows the code — Ukemi`
- `<html lang="en">`; the page is readable without JavaScript, which adds only the tooltips and
  the keyboard navigation of the map.

## 2. Page structure

From top to bottom:

1. Context line
2. Title, then source line
3. The map (left) and "Look here first" (right); stacked below 1024 px of width, map first
4. Legend, under the map
5. "Drills by module"
6. "Well-known code, month by month"
7. "All modules" (folded)
8. "How to read this report"

### 2.1 Context line

`{repo} · {modules} modules · {lines} lines of code · {date}`

`{lines}` is written with a thin space as the thousands separator: `12 480`.

### 2.2 Title

One sentence that gives the conclusion: the first rule that applies.

| Rule | Title |
|---|---|
| At least one critical module is "nobody knows" | `Nobody on the current team knows {k} of the {c} critical modules.` (with `{c} = 1`: `Nobody on the current team knows the critical module.`) |
| No line is well known (`{p}` rounds to 0) | `None of the code is well known by the current team.` |
| Under 50% of the lines are well known | `Only {p}% of the code is well known by the current team.` |
| At least one module is fragile | `{p}% of the code is well known, but {k} modules are fragile.` (with `{k} = 1`: `…, but 1 module is fragile.`) |
| Otherwise | `{p}% of the code is well known by the current team.` |

`{p}` is the share of lines in well-known modules today (knowledge-model.md, section 8).

### 2.3 Source line

Under the title, one of:

| Case | Text |
|---|---|
| No drill given | `Estimated from git history only: no drill has been run on this code yet.` |
| Drills, no module with 3 participants | `Estimated from git history: drills ran on {m} modules, none yet with 3 participants.` |
| Some modules measured | `Measured by drills on {m} modules, estimated from git history on the other {o}.` |

Followed, on the same line, by the team: `Team: {k} people, from the team file.` with `--team`,
otherwise `Team: the {k} people who changed this code in the last 12 months.`

### 2.4 The map

A treemap of the modules, squarified (Bruls, Huizing and van Wijk, 2000), each rectangle's area
proportional to the module's lines of code, ordered from the largest module. Two layouts are
computed in Python: a wide one of 1000 × 625 units for windows of 720 px and more, a tall one
of 400 × 540 units below, so that text keeps a readable size on a phone; CSS shows one of
them. The SVG scales to the column's width.

| State | Fill | Outline |
|---|---|---|
| Well known | `#0e3d7e` | none |
| Fragile | `#257de0` | none |
| Barely known | `#84b9f3` | none |
| Nobody knows | `#ffffff` | 1 px `#0e3d7e`, dotted (dash 2, gap 3) |

- **Estimated** (from git): hatching at 45°, lines 1.5 units wide every 8 units, in `#ffffff`
  at 45% opacity on a filled rectangle and in `#84b9f3` on a white one. Measured rectangles are
  plain.
- **Critical path**: a 3-unit border in `#0b1f3a`, inside the rectangle.
- Rectangles are separated by 2 units of white; corners are square.
- Label: the file name (`iterutils.py`), in 14-unit text of weight 650, on a solid band of the
  rectangle's own fill, 24 units high, so that no hatching runs under the text; shown only when
  that band fits in the rectangle. White on well known and fragile, `#0b1f3a` otherwise. The
  full path is in the tooltip.

Under the map, the caption: `Each rectangle is a module, sized by its lines of code.`

#### Tooltip

Shown on hover and on keyboard focus, one line each:

1. `{path}`
2. `{State}, measured by drills` or `{State}, estimated from git`
3. `{lines} lines · {k} authors on the team`, the bus factor (`1 author on the team`,
   `no author on the team`), followed by `, forgetting it` when none of them remembers the
   module, or by `, {r} remembering it` when only some do (knowledge-model.md, 3.3)
4. One of: `{passed} of {n} participants passed · {e} exercises`;
   `{e} exercises, fewer than 3 participants`; `No drill yet`
5. `Critical path`, only for a critical module
6. `{fan_in} modules import it · {churn} changes in the last 90 days` (`1 module imports it`)

`{State}` is `Well known`, `Fragile`, `Barely known` or `Nobody knows`. The same lines, joined
by `. `, are the rectangle's `aria-label`.

#### Keyboard

The map is one tab stop (`role="group"`, `aria-label="Modules"`). Arrow keys move to the
nearest rectangle in that direction, `Home` and `End` to the first and the last, `Enter` or
`Space` pins the tooltip, `Escape` hides it. Focus is drawn as a 2 px `#0b1f3a` outline, 2 px
outside the rectangle.

### 2.5 Legend

Under the map, in one row that wraps, each with its swatch:

`Well known` · `Fragile` · `Barely known` · `Nobody knows` · `Estimated from git` (hatched
swatch) · `Critical path` (bordered swatch)

and under it, one sentence per state:

- `Well known: at least two of its authors are on the team and remember it, or at least 75% of drill participants pass.`
- `Fragile: only one of its authors is on the team, or its authors are forgetting it, or 50 to 74% pass.`
- `Barely known: people on the team changed it but none of them wrote enough of it, or fewer than 50% pass.`
- `Nobody knows: no one on the team wrote or changed it, or no participant passes.`

### 2.6 Look here first

Heading: `Look here first`. The five modules of highest priority (knowledge-model.md,
section 7), numbered 1 to 5, each with its path and one line of reason, the first rule that
applies:

| Rule | Reason |
|---|---|
| Critical and nobody knows | `Critical, and nobody on the team knows it.` |
| Measured, nobody passes | `None of the {n} drill participants passes it.` |
| Measured | `Only {passed} of {n} drill participants pass it.` |
| Nobody knows, imported by others | `Nobody on the team knows it; {fan_in} modules import it.` (`1 module imports it`) |
| Nobody knows | `Nobody on the team knows it.` |
| Barely known | `People on the team changed it but none of them wrote enough of it.` (the legend's own words) |
| Fragile, one of its authors remembers | `Only one of its {k} authors on the team still remembers it.` |
| Fragile, its authors forget | `None of its {k} authors on the team has changed it in {days} days.` |
| Fragile and critical | `Critical, and only one person on the team knows it.` |
| Fragile | `Only one person on the team knows it.` |

`{k}` is the bus factor, at least 2 in these two rows, and `{days}` the time since the last
human change by one of those authors. With no module of positive priority: `Nothing stands out:
every module is well known.`

### 2.7 Drills by module

Heading: `Drills by module`. A table, one row per module with at least one exercise, sorted by
exercises then path:

| Column | Content |
|---|---|
| `Module` | path |
| `Exercises` | count |
| `Passed` | `{passed} of {n}`, or `fewer than 3 people` |
| `Median time` | `{minutes} min`, or `–` when nobody passed or under 3 participants |

Without drills: `No drill yet: run ukemi drill new to measure what git can only estimate.`

### 2.8 Well-known code, month by month

Heading: `Well-known code, month by month`. One line in `#0e3d7e`, 2 units wide, over twelve
months; a vertical axis at `0%`, `50%` and `100%` with thin `#d5dce6` rules; the month under each
point (`Jan` to `Dec`), in English whatever the computer's language; the last value written next
to its point (`{p}%`). Like the map, the curve has a wide layout (1000 × 220 units) and, under
720 px, a narrow one (400 × 300 units) that names every third month, ending with the last. Caption:
`Share of the lines of code in well-known modules, on the same day of each of the last 12 months.`
A table with the twelve values, visually hidden, gives the same data to screen readers.

### 2.9 All modules

A `<details>` element, closed, whose summary is `All modules ({modules})`, holding a table:
`Module`, `State`, `Source` (`measured` or `estimated`), `Lines`, `Authors on the team` (the bus
factor), `Exercises`, sorted by path. It works without JavaScript and when printed.

### 2.10 How to read this report

Heading: `How to read this report`, then:

> Estimated states come from git history: the current team members who are authors of a module
> (Avelino et al., 2016), and whether they remember it, with a half-life of 45 days since their
> last change that grows with repeated changes. Forgetting lowers an estimate by one step at
> most: only drills can show that nobody knows code that someone on the team wrote. Changes
> written by AI agents count for nobody. Measured states come from drills, fade the same way, and
> replace the estimate once at least 3 people have done an exercise on the module. The report
> shows counts only: no names, no e-mails.
>
> Commit trailers name {t} co-authors not on the list of known AI agents; those commits count as
> their authors' own.
>
> Generated by Ukemi {version} on {date}. Everything was computed on this computer from the
> repository; this file makes no network request.

The paragraph on trailers appears only when `{t}` is at least 1 (`1 co-author`). The command
lists those trailers in its own output, for the person who runs it, so that an agent missing
from `known_agents` can be added; the page never names them.

## 3. Typography and colour

- One family, Atkinson Hyperlegible Next, with tabular figures everywhere
  (`font-variant-numeric: tabular-nums`; the font has the `tnum` feature, its default figures are
  proportional). Generic `sans-serif` as the only fallback.
- Sizes: title 30 px, weight 700, line height 1.2; headings 19 px, weight 650; body 16 px,
  weight 400, line height 1.5; context line, captions and tooltips 13 px.
- Colours, and no other in the file: `#ffffff` (background), `#0b1f3a` (text, critical border,
  focus), `#5b6b80` (secondary text), `#d5dce6` (rules), and the ramp `#0e3d7e`, `#257de0`,
  `#84b9f3`. Body text on white has a contrast ratio above 7:1.
- Layout: content up to 1360 px wide with 40 px margins (16 px under 720 px); the map takes two
  thirds of the width beside "Look here first" from 1024 px.

## 4. What the page never contains

Checked by a test on the generated HTML:

- gradients (`linear-gradient`, `radial-gradient`, `conic-gradient`, `<linearGradient>`,
  `<radialGradient>`);
- drop shadows (`box-shadow`, `text-shadow`, `drop-shadow`, `<feDropShadow>`);
- a corner radius above 4 px (`border-radius`, or `rx`/`ry` on a rectangle);
- emoji;
- the fonts Inter or Roboto;
- `text-transform: uppercase`;
- `→` in a link;
- entrance animations (`@keyframes`, `animation`, a `transition` on `opacity` or `transform`);
- a grid of identical cards (`grid-template-columns: repeat(`, or a `card` class);
- a cream background, and any colour outside the list of section 3;
- any external resource: no `http://` or `https://` URL other than in the font licence comment,
  no `<link>`, no `<img src>` that is not a data URI;
- any name, e-mail or login (knowledge-model.md, section 9).

## 5. Implementation

The code follows the project's architecture (AGENTS.md) and these choices:

- **A functional core with I/O at its edges.** Reading git is an adapter behind a new port,
  `History`, with a fake for tests. The model (authorship, retention, states, importance,
  priority) and the treemap layout are pure functions in `domain/`, over frozen, slotted
  dataclasses, with no clock and no I/O: the report date is a parameter. The application layer
  builds a view model; the renderer turns it into text; only `cli.py` wires them.
- **No HTML by string concatenation.** The page and its SVG come from Jinja2 templates
  (already a dependency) with autoescaping on, so every path read from the repository is
  escaped. The only unescaped content is the inline style and script, written by Ukemi and
  pinned by their CSP hashes.
- **Deterministic output.** The same inputs give the same bytes: sorted iteration, coordinates
  written with two decimals, the date passed in. Tests compare against expected files.
- **Tests at each level.** Hypothesis properties for the treemap (every rectangle inside the
  bounds, no overlap, areas proportional to lines within 1%) and for the model (retention
  decreases with time and grows with repetition; the bus factor never exceeds the number of
  authors; a measured state always prevails); tiny git repositories built in tests for the
  history adapter, including Git AI notes and agent trailers; the checks of section 4; an
  end-to-end report on a fixture repository.
- **Small, cohesive modules** of under 300 lines each, Google-style docstrings on public
  functions, mypy strict and Ruff, as for the rest of the code base.
- **No new runtime dependency.** The font is a data file with its licence beside it.

## 6. Pull requests

1. This page, the model and Q-35.
2. `History` port, git adapter and fake: changes per module, human or agent (Git AI notes,
   trailers, agent authors); the team file.
3. The model in `domain/`: authorship, retention, bus factor, drill measurement, states,
   importance, priority, share over time.
4. The squarified treemap in `domain/`.
5. The renderer and `ukemi report`: templates, font, the checks of section 4, the identity
   test, the acceptance on boltons with screenshots at 1440 and 390 px.
