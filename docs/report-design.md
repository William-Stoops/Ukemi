# The design of `ukemi report`

What the report says and how it looks, element by element, with the exact text of each. The
numbers come from [knowledge-model.md](knowledge-model.md). The report is for a CTO: it answers
"can my team still work on the code that matters?" in one sentence, shows the critical areas
riskiest first, and says what to do this month.

Placeholders are in braces:
- `{repo}` is the name of the repository's directory;
- `{date}` is the report date, written `11 December 2026`;
- `{p}` is a percentage rounded to the nearest integer;
- `{W}` and `{area}` are an area's name, written as `.ukemi.yml` gives it;
- `{Month}` is a month's English name (`September`), followed by its year when that year is not
  the year of the report (`September 2025`).

Counts agree in number: "1 area", "2 areas"; "1 person", "2 people". Lines are written with a
thin space as the thousands separator: `12 480`.

## 1. The file

- **One HTML file**, in English, that makes no network request.
- **Content Security Policy**, in a `<meta http-equiv>` element:
  `default-src 'none'; style-src 'sha256-{style}'; script-src 'sha256-{script}'; font-src data:; img-src data:; base-uri 'none'; form-action 'none'`.
  - The two hashes are those of the page's only inline `<style>` and `<script>` blocks.
  - No inline event handler and no inline `style` attribute: hashes do not cover them. Bar and
    chart geometry are SVG attributes.
- **Font:** embedded as a data URI in `@font-face`.
  - It is Atkinson Hyperlegible Next, version 2.001, the Latin subset of the variable font
    (weights 200 to 800, 34 KB).
  - Its licence is the SIL Open Font License 1.1, whose notice is copied in an HTML comment at
    the top of the file.
- **`<title>`:** `{repo}: can the team still work on its critical code? — Ukemi`
- **Without JavaScript:** with `<html lang="en">`, the page is readable without it. The script
  only adds the map's tooltips and keyboard navigation, and the "Save as PDF" button, which stays
  hidden without it.

## 2. Page structure

From top to bottom:

1. Header
2. Eyebrow, title, subtitle
3. Three numbers (not in the first report)
4. "Critical areas" (left) beside "What to do this month", or "Where to start" in the first
   report (right). From 1024 px of width they sit side by side, two thirds and one third. Below
   that, they are stacked, the table first.
5. "Progress since you started" (not in the first report)
6. "Other areas" (only when some area is not critical)
7. Three folded sections: "Map of the code, file by file", "All {n} files", "How this report is
   made"
8. Footer

The **first report** is the report of a repository with no drill taken yet (knowledge-model.md,
8.6). It gives no verdict: its title says what git suggests, every bar is hatched, and the right
column says where to start.

### 2.1 Header

One line, under which a 1 px `#d5dce6` rule spans the page.

- **On the left:** `Ukemi` (weight 700), then `{repo}`, then `Team of {n}` in secondary text.
- **On the right:** `Report of {date}`, or `First report, {date}` for the first report, and a
  button `Save as PDF`.
  - The button is `<button type="button" hidden>`; the script shows it and calls
    `window.print()` on a click.
  - Before printing, the script opens every folded section, and afterwards closes those it
    opened.
  - In print, the button is hidden.

### 2.2 Eyebrow, title, subtitle

The eyebrow is one line of 14 px secondary text above the title:

- `Your critical code, measured by drills taken without AI`;
- in the first report: `Your critical code, estimated from git history`.

**Title.** One sentence, of 36 px, weight 700. It names the worst critical area `{W}`: the first
critical area in the order of knowledge-model.md, section 7. The first row that applies:

| `{W}` | Title |
|---|---|
| Measured, nobody knows | `Nobody on the team has proven they can work on {W}.` |
| Measured, barely known or fragile | `Only {passed} of the {n} people tested on {W} passed.` |
| Estimated, bus factor 0 | `{W} has not been measured, and git suggests it rests on no one.` |
| Estimated, bus factor 1 | `{W} has not been measured, and git suggests it rests on one person.` |
| Estimated, bus factor 2 or more | `{W} has not been measured, and git suggests its authors are forgetting it.` |
| Well known, some critical area not proven | `Git suggests {W} is well known, but no drill has proven it yet.` |
| Well known, every critical area proven | `All {c} critical areas are proven; the least sure is {W}.` (with `{c} = 1`: `Your critical area, {W}, is proven.`) |

When `{W}` is well known, every critical area is, and `{W}` is named again:
- the first critical area that is not proven, in the same order;
- or, when all are proven, the one with the lowest measured pass rate.

The bus factor is that of knowledge-model.md, 3.4.

**Title of the first report.** `{k}` counts the critical areas whose bus factor is 0 or 1, and
`{c}` the critical areas:

| Case | Title |
|---|---|
| `{k} ≥ 1` | `Git suggests that {k} of your {c} critical areas rest on one person or on no one.` (`{k} = 1`: `…1 of your {c} critical areas rests on…`) |
| `{k} = 0` | `Git suggests that each of your {c} critical areas rests on at least two people.` |
| `{c} = 1` | `Git suggests that your critical area rests on one person or on no one.`, or `…rests on at least two people.` |

**Subtitle.** 18 px, secondary text, at most 760 px wide.

- `{m} of your {c} critical areas are proven.`, followed by ` {u} have not been measured yet.`
  when `{u}`, the critical areas with no measured state, is at least 1 (`1 has not been measured
  yet`). With `{c} = 1`: `Your critical area is proven.` or `Your critical area is not proven
  yet.`
- In the first report: `Git shows who wrote the code and when, not who still understands it.
  Nothing is measured yet: the first drills will tell you.`

### 2.3 Three numbers

A row of three, separated from the subtitle by a 1 px `#d5dce6` rule. Each has a value (34 px,
weight 700), a label (15 px) and a note (13 px, secondary). They are stacked under 720 px.

| Value | Label | Note |
|---|---|---|
| `{p}%`, the proven share (knowledge-model.md, 8.2) | `of the critical code is proven` | `+{d} points since {Month}`, `−{d} points since {Month}` or `No change since {Month}`; `First month of drills` when the first month is the report's month |
| `{d}`, the drills taken in 90 days (8.1) | `drills in the last 90 days` | `{k} of the {n} people took part`; `{k} people took part` when more people took part than the team holds |
| `{m} min`, the median time (8.3) | `median time to solve a drill` | `{m0} min in {Month}`, the first month's median, when it exists and is not the report's month |

Without 3 passing drills in 90 days, the third value is `–` and its note
`Fewer than 3 drills passed in 90 days`.

### 2.4 The tables of areas

"Critical areas" and "Other areas" are the same table, one row per area, in the order of
knowledge-model.md, section 7.

**Headings and captions.**

- `Critical areas`, captioned:
  - `The areas you marked as critical, the riskiest first.`;
  - in the first report: `Every state below is an estimate, so every bar is hatched.`;
  - when no area is critical in `.ukemi.yml`: `No area is marked critical in .ukemi.yml, so every
    area is shown here, the riskiest first.`
- `Other areas`, captioned `Not marked as critical. Drills reach them once the critical areas are
  covered.`

**Columns.**

| Column | Content |
|---|---|
| `Area` | The name (weight 650), and under it, in 13 px secondary text, its path: the folder its modules share, with a trailing `/` (`routing/`), or the module's path for an area of one module. |
| `State` | A 14-unit swatch, then the state's name. The swatch is filled as in the bars, and hatched when the state is estimated. |
| `Code by state` | A bar that spans the column, split in the parts of knowledge-model.md, 5.2, each as wide as its share of the area's lines. A measured part is solid; an estimated part is hatched. |
| `By AI agents` | `{p}%` (6.1), or `unknown`. Right-aligned. |
| `Evidence` | Two lines, the second in 13 px secondary text (below). |
| `Lines` | The area's lines, right-aligned. |

**Evidence.** The first row that applies:

| Case | First line | Second line |
|---|---|---|
| Measured area | `{passed} of {n} passed` | `Last drill {d} {Mon}`, e.g. `Last drill 19 Aug`, with the year when it is not the report's |
| Drills, fewer than 3 people | `Fewer than 3 people so far` | `Last drill {d} {Mon}` |
| No drill, first report | the git line | |
| No drill | `No drill yet` | the git line |

The git line follows the bus factor `{k}` and the forgetting count `{f}` (knowledge-model.md,
3.4):

| `{k}` | Git line |
|---|---|
| 0 | `No author on the team` |
| 1 | `1 author on the team`, or `1 author on the team, forgetting it` |
| 2 or more | `{k} authors on the team`, `{k} authors on the team, {f} forgetting it`, or `{k} authors on the team, all forgetting it` |

**Bar and swatch colours.**

| State | Fill | Outline |
|---|---|---|
| Well known | `#0e3d7e` | none |
| Fragile | `#257de0` | none |
| Barely known | `#84b9f3` | none |
| Nobody knows | `#ffffff` | 1 unit `#0e3d7e`, dotted (dash 2, gap 3) |

- **Hatching** runs at 45°: lines 1.5 units wide every 6 units, in `#ffffff` at 45% opacity on a
  filled part, and in `#84b9f3` on a white one.
- **Parts** of a bar are separated by 1 unit of white.
- **Height:** the bar is 12 px high.
- **Accessibility:** the bar's `aria-label` reads its parts, e.g. `Well known 40%, fragile 35%
  estimated, nobody knows 25% estimated`.

**Legend.** It sits under the table of critical areas, in one row that wraps, each item with its
swatch:

`Well known` · `Fragile` · `Barely known` · `Nobody knows` · `Hatched: estimated from git, not
measured yet`

**Under 720 px.** The table's header is hidden and each row becomes a block, in this order:
- the name and the path;
- the state;
- the bar, at full width;
- one line, `{p}% by AI agents · {lines} lines`;
- the two lines of evidence.

### 2.5 What to do this month, Where to start

A panel with the background `#f2f6fa` and no border. Its heading is `What to do this month`, or
`Where to start` in the first report.

**Which areas.** Up to three items, numbered 1 to 3 in 24-unit square badges, `#0b1f3a` with
white figures. They are the first areas that are not proven, critical areas first, each group in
the order of knowledge-model.md, section 7. When every area is proven, the panel holds
`Nothing to do this month: every area is proven.`

Each item has the area's name (weight 650), its reason (secondary text) and its action (weight
650), then the command, in a `<code>` element with a 1 px `#d5dce6` border:

```
ukemi drill new --area "{area}"
```

**Reason.** The first row that applies:

| Case | Reason |
|---|---|
| Measured, nobody passed | `None of the {n} people who took a drill here passed.` |
| Measured, 1 passed | `Only 1 of {n} people passed. If that person is away, nobody has shown they can fix it.` |
| Measured | `Only {passed} of {n} people passed.` |
| Drills, fewer than 3 people | `Drills have started here, with fewer than 3 people so far.` |
| Bus factor 0 | `No author of this code is on the team today.` |
| Bus factor 1 | `One author on the team. If that person leaves, git credits no one else.` |
| Bus factor 2 or more, forgetting | `{k} authors on the team, {f} of them forgetting it.` |
| Estimated, well known | `Git credits {k} authors on the team, but no drill has proven it yet.` |

When the share written by agents is known and at least 33%, the reasons for a bus factor of 0
or 1 end differently:
- `No author of this code is on the team today, and AI agents wrote {p}% of it.`
- `One author on the team, and AI agents wrote {p}% of it.`

**Action.** The first row that applies. `{when}` is `this week` for item 1, `next week` for
item 2 and `the week after` for item 3:

| Case | Action |
|---|---|
| No drill on the area | `First drill {when}.` |
| Fewer than 3 people | `Next drill {when}, to reach 3 people.` |
| Measured | `Next drill {when}, for 3 people who have not taken one here.` |

No action names a person; "3 people" is the group a drill needs (knowledge-model.md, 4.2).

**Since last month.** Not in the first report. It closes the panel, under a 1 px `#d5dce6` rule
(knowledge-model.md, 8.5): `Since last month.` (weight 650), then one of:

- ` {area} moved from {old} to {new} after {n} drills.`, with the states in lower case
  (`moved from fragile to well known after 2 drills`); `after 1 drill`; without any drill
  between the two dates, the sentence ends at `{new}`;
- ` No area changed state.`

### 2.6 Progress since you started

Not in the first report. Heading `Progress since you started`, then two bar charts, side by side
from 720 px and stacked below, one bar per month of knowledge-model.md, 8.4:

| Chart | Bars | Value above each bar | Caption |
|---|---|---|---|
| `Critical code proven` | `#0e3d7e` | `{p}%` | `Share of the critical code in drilled modules of areas where at least 75% of drill participants pass.` |
| `Drills taken` | `#257de0` | `{d}` | `{Month} runs to the {day}.` (`December runs to the 11th.`) |

- **Axes:** the month is written under each bar (`Sep`), with no vertical axis, on a 1 px
  `#0b1f3a` baseline.
- **Scale:** the proven chart runs from 0 to 100%; the drills chart runs from 0 to its highest
  month.
- **Size:** each chart is computed in Python in a wide layout of 480 × 200 units and a narrow one
  of 360 × 220 units, used under 720 px, so that its text keeps 13 px.

### 2.7 Folded sections

Three `<details>` elements, closed, each with a 1 px `#d5dce6` rule above.

**`Map of the code, file by file`.** A squarified treemap (Bruls, Huizing and van Wijk, 2000) in
two levels.

- **Areas:** they are laid out by their lines, largest first. Each area has a 22-unit band with
  its name in `#0b1f3a`, weight 650, and the word `critical` after it for a critical area.
- **Modules:** they are laid out inside their area, below the band.
- **Spacing and fill:** areas are 6 units apart and modules 2 units apart. Modules are filled
  and hatched as the bars are.
- **Labels:** the file name sits on a solid 24-unit band of the module's own fill, shown only
  when it fits. It is white on well known and fragile, `#0b1f3a` otherwise.
- **Layouts:** a wide one of 1000 × 625 units, and a tall one of 400 × 640 units under 720 px.

Tooltip of a module, shown on hover and on keyboard focus, one line each; the same lines, joined
by `. `, are its `aria-label`:

1. `{path}`
2. `Area: {area}`, followed by `, critical` for a critical area
3. `{State}, measured by drills on its area` or `{State}, estimated from git`
4. `{lines} lines · {k} authors on the team` (`1 author on the team`, `no author on the team`)
5. `{fan_in} modules import it · {churn} changes in the last 90 days` (`1 module imports it`)

Keyboard: the map is one tab stop (`role="group"`, `aria-label="Modules"`).
- Arrow keys move to the nearest module in that direction, and `Home` and `End` to the first and
  the last.
- `Enter` or `Space` pins the tooltip, and `Escape` hides it.
- Focus is drawn as a 2 px `#0b1f3a` outline.

**`All {n} files`.** A table with the columns `File`, `Area`, `State`, `Source` (`measured` or
`estimated`), `Lines` and `Authors on the team`. Its rows are sorted by area, in the order of
section 7 of the model, then by path. It works without JavaScript and when printed.

**`How this report is made`.** These paragraphs, in this order:

> Well known: at least two authors on the team who remember it, or at least 75% of drill
> participants pass. Fragile: one author on the team, or authors who are forgetting it, or 50 to
> 74% pass. Barely known: people on the team changed it but none of them wrote enough of it, or
> fewer than 50% pass. Nobody knows: no one on the team wrote or changed it, or no participant
> passes.
>
> Estimated states come from git history: the current team members who are authors of a module
> (Avelino et al., 2016), and whether they remember it, with a half-life of 45 days since their
> last change that grows with repeated changes. Changes written by AI agents count for nobody.
> Forgetting lowers an estimate by one step at most: only drills can show that nobody knows code
> that someone on the team wrote.
>
> Measured states come from drills taken without AI. Once at least 3 people have taken drills on
> an area, its pass rate, which fades the same way, replaces the estimate on the modules the
> drills covered. An area takes the state of its median line: at least half of its code is in
> that state or a better one. Its bus factor is the number of authors on the team who would have
> to leave for more than half of it to have no author on the team.
>
> Areas come from .ukemi.yml; without it, each first-level folder of the code is an area. "By AI
> agents" is the share of the lines added to an area that agents wrote, as commit trailers, Git
> AI notes and agent authors record it; it is unknown when the repository records no agent at
> all.
>
> Commit trailers name {t} co-authors not on the list of known AI agents; those commits count as
> their authors' own.
>
> The team is the {n} people of the team file.

The trailer paragraph appears only when `{t}` is at least 1 (`1 co-author`). Without a team
file, the last paragraph is `The team is the {n} people who changed this code by hand in the
last 12 months.`

The command lists those trailers in its own output, for the person who runs it, so that an agent
missing from `known_agents` can be added; the page never names them.

### 2.8 Footer

Two lines of 13 px secondary text, always visible:

`Counts only: no names and no individual scores. A drill result appears once at least 3 people
have taken drills on that area.`

`Generated by Ukemi {version} on {date}, on this computer, from the repository and the drills;
this file makes no network request.`

## 3. Typography, colour and layout

- **Font:** one family, Atkinson Hyperlegible Next, with tabular figures everywhere
  (`font-variant-numeric: tabular-nums`; the font has the `tnum` feature, but its default
  figures are proportional). Generic `sans-serif` is the only fallback; `<code>` uses the same
  family.
- **Sizes:**
  - title 36 px, weight 700, line height 1.15 (28 px under 720 px);
  - the three numbers 34 px, weight 700;
  - headings 20 px, weight 650;
  - body 16 px, weight 400, line height 1.5;
  - captions, notes, paths and tooltips 13 px.
- **Colours,** and no other in the file:
  - `#ffffff` (background), `#0b1f3a` (text, badges, focus), `#5b6b80` (secondary text),
    `#d5dce6` (rules), `#f2f6fa` (the panel);
  - the ramp `#0e3d7e`, `#257de0`, `#84b9f3`.

  Body text on white has a contrast ratio above 7:1, and secondary text above 4.5:1.
- **Square corners** everywhere: no radius above 4 px, and the number badges are squares.
- **Layout:**
  - content up to 1200 px wide, with 32 px margins (16 px under 720 px);
  - the table of critical areas and the panel share the width from 1024 px;
  - the page is checked at 1280 px and at 390 px of width.
- **Print:**
  - A4 portrait;
  - the button is hidden;
  - no page break inside a table row, a panel item or a chart;
  - the panel keeps its background.

## 4. What the page never contains

Checked by a test on the generated HTML:

- gradients (`linear-gradient`, `radial-gradient`, `conic-gradient`, `<linearGradient>`,
  `<radialGradient>`);
- drop shadows (`box-shadow`, `text-shadow`, `drop-shadow`, `<feDropShadow>`);
- a corner radius above 4 px (`border-radius`, or `rx`/`ry` on a rectangle), or a circle used as
  a badge;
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

- **A functional core with I/O at its edges.**
  - Reading git goes through the `History` port.
  - Areas, the model and the treemap layout are pure functions in `domain/`, over frozen,
    slotted dataclasses, with no clock and no I/O: the report date is a parameter.
  - The application layer builds the report and a view model, the renderer turns it into text,
    and only `cli.py` wires them.
- **No HTML by string concatenation.**
  - The page and its SVG come from Jinja2 templates with autoescaping on, so every path and
    area name read from the repository or the configuration is escaped.
  - The only unescaped content is the inline style and script, written by Ukemi and pinned by
    their CSP hashes.
- **Deterministic output.** The same inputs give the same bytes: sorted iteration, coordinates
  written with two decimals, the date passed in.
- **Tests at each level.**
  - Hypothesis properties: the treemap; area membership (every module in exactly one area); the
    median state (between the best and the worst part); the bus factor (never above the team's
    authors of the area).
  - Exact texts: every element of section 2, in the normal and the first report.
  - The checks of section 4.
  - An end-to-end report on a fixture repository with scripted drills.
- **Small, cohesive modules** of under 300 lines each, Google-style docstrings on public
  functions, mypy strict and Ruff, as for the rest of the code base.
- **No new runtime dependency.**

## 6. Pull requests

1. This page, the model and Q-36.
2. Areas: `areas` in `.ukemi.yml`, the default areas, and critical areas from `critical` and
   `critical_paths`.
3. The area model in `domain/`: measurement per area, code by state, median state, bus factor,
   share written by agents.
4. The report's assembly: the three numbers, the months, since last month, the areas to work on,
   the first report.
5. `ukemi drill new --area NAME`: the drill's module is chosen inside that area, so that the
   page's command does what it says.
6. The page: template, texts, bars, charts, nested map, "Save as PDF", the checks; screenshots at
   1280 and 390 px of a first report on boltons, and of a report with drills on a fixture
   repository.
