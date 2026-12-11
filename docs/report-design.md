# The design of `ukemi report`, version 2

What the report says and how it looks, view by view, with the exact text of each element. The
numbers come from [knowledge-model.md](knowledge-model.md): the model per module in sections 1
to 9, and the area layer in section 12. Q-36 records this design as the product owner's
decision.

The reader is a CTO or a team lead, often between two meetings, sometimes on a phone. They want
to know one thing first: if one person is missing tomorrow, do the critical areas hold? Then,
where to act, and why Ukemi says so. Three principles follow:

- **The answer first.** Every view opens on a sentence, its `<h1>`, that gives the conclusion
  with the real names and numbers. The rest proves it.
- **Measured before estimated.** A drill result always prevails over an estimate from git, and
  an estimate shows as one: grey, hatched, `probably`.
- **The least effort for the reader.** Ukemi computes and proposes; it asks the CTO only for the
  decisions only they can take.

**Notation.**
- `{date}` is written `11 December 2026`.
- `{d}` is written `9 Dec`, or `9 Dec 2025` when the year is not that of `T`.
- `{area}` and `{Area}` are an area's name within a sentence and at its start (12.1).
- `{glob}` is the lines that confirm or dismiss an area (12.9). Within a sentence, they are
  quoted and separated by commas: `"src/desk/risk/**", "src/desk/limits.py"`.
- Counts agree in number: `1 person`, `2 people`, `1 file`, `2 files`.
- Thousands take a thin space: `12 480`.

**Wording.**
- Texts are in English, exactly as written here.
- No em dash, no `→` in a link, no label in capitals.
- No metadata strung together with `·`.

## 1. The file

- **One HTML file** that makes no network request and writes nothing into the repository it
  reads.
- **Content Security Policy,** in a `<meta http-equiv>` element:
  `default-src 'none'; style-src 'sha256-{style}'; script-src 'sha256-{script}'; font-src data:; img-src data:; base-uri 'none'; form-action 'none'`.
  - The two hashes are those of the page's only `<style>` and `<script>` blocks.
  - No `style` attribute, no inline event handler: the hashes do not cover them. Every size of
    a component is an SVG attribute.
- **Font:** Atkinson Hyperlegible Next 2.001, the Latin subset of the variable font, embedded
  as a data URI, with the SIL Open Font License 1.1 in an HTML comment at the top. Figures are
  tabular everywhere.
- **Views** (ADR-016). Each view is a `<section class="view" id="…">`: `overview`, `map`,
  `area-{slug}` for each area, and `module-{slug}` for each file, the slug of its path by the
  rule of 12.1.
  - Links between views are fragment links, so the back button works.
  - CSS opens the targeted view, or the overview when none is targeted:

    ```css
    .view { display: none; }
    .view:target { display: block; }
    body:not(:has(.view:target)) #overview { display: block; }
    ```

- **JavaScript** is optional. It adds:
  - each view's tab title;
  - the focus on the open view's `<h1>`, to which it gives `tabindex="-1"`: only the script
    focuses it;
  - the `Copy` buttons;
  - the map's tooltips.
- **Title.** `<title>` is `Ukemi report: {repo}`; the script appends `, {Area}` or `, {file}` for
  an area or a file view.
- **Print** shows the open view.
- **Weight.** It is measured on a synthetic repository of 2 000 modules, with a target under
  5 MB: 4.996 MB on 11 December 2026, 2.5 KB per file view at most. Shapes used many times
  (balls, figures, hatching, the months of the file charts) are SVG symbols and patterns defined
  once; the line breaks between the tags of the views are left out.

## 2. The command

- **Output.** After writing the file, the command prints:

  ```
  wrote {out}: {a} areas, {c} must not fail, {h} of them hold
  ```

  - `{c}` counts the confirmed areas, and `{h}` those of them whose verdict is measured
    `holds`.
  - Without a confirmed area, a suggestion is not a decision: `wrote {out}: {a} areas, {s}
    suggested as must not fail`.
- **Trailers.** As before, it then lists the `Co-authored-by` trailers that name no known agent.
- **Declared areas** (Q-36). It names:
  - each declared area that matches no module;
  - each glob of a declared area that also covers modules of an area declared before it, which
    keeps them.

## 3. Header and breadcrumb, common to every view

- **Left: the logo and the word `ukemi`.** The word is 21 px, weight 800, with a letter spacing
  of −0.02 em.
  - Both are a link to `#overview`, with `aria-label="Ukemi, overview"`.
  - The logo is this SVG, as is:

    ```svg
    <svg aria-hidden="true" width="28" height="28" viewBox="0 0 30 30">
      <path d="M7.5 21.5 A10 10 0 1 1 22.5 21.5" fill="none" stroke="#1f5fd1" stroke-width="4" stroke-linecap="round"/>
      <circle cx="7.5" cy="21.5" r="3.6" fill="#14213d"/>
      <path d="M5 26.5 H25" stroke="#f5b301" stroke-width="3" stroke-linecap="round"/>
    </svg>
    ```

- **Tabs:** `Overview` and `Architecture`.
  - The current tab is bold, underlined by 3 px of INK, with `aria-current="page"`. It is
    `Overview` for the area and file views.
  - The other tab is in SUB.
- **Right,** in 13 px SUB: `{repo}, team of {k}, {date}.` (a full stop after `{k}` read as `1.11`).
- **Rule:** a 1 px RULE line runs under the header.
- **Breadcrumb,** in the area and file views only, under the header: `Overview / {Area}`, then
  `Overview / {Area} / {file}`, or `Overview / {file}` when the area is that one file. The
  separator `/` is in LINE, drawn by the stylesheet with an empty alternative text.

## 4. Overview

Mockups 01, and 05 for the first report.

**The areas of the dashboard.**
- **Which areas:** the confirmed areas (12.9). When there is none, the suggested ones, and
  `{noun}` becomes `suggested areas` instead of `critical areas` in every text below. When there
  is none of those either, there is no dashboard, and the first rule of the title applies.
- **Order:** severity (12.5).
- **Beyond 8 columns,** the next areas appear only in the table of areas, and a line under the
  dashboard says `And {k} more in the table below.`

### 4.1 Title and subtitle

**Title** (`<h1>`), the first rule that applies.
- `N0` and `N1` are the areas measured `nobody` and `one`, sorted by lines.
- `{list}` is `{a}`, `{a} or {b}`, or `{k} {noun}` from 3.
- `n` is the number of areas on the dashboard.

| Rule | Title |
|---|---|
| No confirmed or suggested area | `Ukemi found no area that must not fail in {repo}.` |
| `N0` is not empty | `Nobody has proven they can work on {list(N0)}`, then `, and {a} rests on one person.` when `N1` has one area, `, and {k} more rest on one person.` when it has several, otherwise `.` |
| `N1` is not empty | `{A} rests on one proven person.`; from 2: `{k} {noun} rest on one proven person each.` |
| All measured, all hold | `Every critical area has 2 or more proven people.` (`Every suggested area…`) |
| At least one measured, and those hold | `Every critical area measured so far has 2 or more proven people.` |
| None measured, `n = 1` | `Git suggests that the {noun} rests on one person or on no one.`, or `… has 2 or more key authors on the team.` when `k = 0`, `{noun}` in the singular |
| None measured, `k = n` | `Git suggests that all {n} {noun} rest on one person or on no one.` |
| None measured; `k` areas estimated `nobody` or `one`; `k > 0` | `Git suggests that {k} of the {n} {noun} rest on one person or on no one.` |
| None measured, `k = 0` | `Git suggests that each of the {n} {noun} has 2 or more key authors on the team.` |

A suggested area is not yet the CTO's: these titles never say `your`.

**Subtitle** (18 px, SUB):

| Case | Subtitle |
|---|---|
| No area | `Mark one in critical_paths in .ukemi.yml, or open the architecture map to see how your areas depend on each other.` |
| At least one area measured | `Each figure is a person who passed a drill on that area in the last 90 days, without an AI assistant.`, followed by ` Grey figures are key authors still on the team, read from git.` when some areas are estimated |
| No area measured | `Grey figures are key authors still on the team, read from git. Git shows who wrote the code, not who still understands it: the first drills will tell you.` |

### 4.2 The continuity dashboard

It sits under a 2 px INK rule.

**Heading** (22 px, 800):
- `Nothing measured yet` when no area is measured;
- otherwise `{h} of {n} {noun} would hold if one person were missing`, where `h` counts the areas
  measured `holds`;
- with `n = 1`: `Your critical area would hold if one person were missing`, or `Your critical
  area would not hold if one person were missing`.

**Note on the right** (15 px, SUB):
- `Estimated from git history` when nothing is measured;
- otherwise `{u} not measured yet` when `u` areas are estimated;
- otherwise nothing.

**One column per area** (`flex: 1 1 120px`, a 1 px RULE line on its left, a 12 px gutter),
from top to bottom:
1. the area's name, 15 px 700, as a link to its view;
2. figures of 24 px (8.2), aligned at the bottom of a 30 px row;
3. the verdict's label (12.5), 15 px 700;
4. a note in 13 px SUB:
   - measured: `{proven} of {tried} passed`;
   - estimated: `{tf} key authors on the team`, `1 key author on the team`,
     `No key author on the team`, or `More than 3 key authors on the team`;
5. a 6 px belt, in the verdict's colour when measured, grey and hatched when estimated.

For screen readers, each column carries a hidden text: `{Area}: {verdict label}. {note}.`

**The sentence of figures** under the dashboard is in 15 px SUB, with its figures in 700 INK.
Each part appears only when it has data:

- `{p}% of the critical code is measured as well known`.
  - It is followed by `, up {d} points in 3 months` or `, down {d} points in 3 months` when the
    value at `T3` (12.12) exists and differs, then `.`.
  - `p` is the lines of the modules whose state is measured well known in the dashboard's
    areas, divided by the lines of those areas.
- `{k} people took a drill in the last 90 days, {time} in all.`
  - `k` counts the distinct logins with an attempt counted in `W` (12.4).
  - `{time}` sums, per pair of participant and exercise, the minutes of the last attempt. It is
    written `{h} hours`, rounded to the hour, or `{m} minutes` under one hour.
  - Without any known minute, the sentence ends at `in the last 90 days.`
- `No drill in the last 90 days.` when `W` holds no attempt.

### 4.3 Needs you, and Last 30 days

Two columns (`flex: 3 1 460px` and `flex: 2 1 340px`), side by side from 1024 px.

**Left: `Needs you`** (22 px, 800, RED), subtitle `Decisions Ukemi cannot take for you.`

It is a numbered list in RED of at most 3 items, taken in this order:

| Rule | Title (a link to the area) | Why (15 px SUB) | To do (15 px 700) |
|---|---|---|---|
| Each area measured `nobody` | `{Area}` | `{tried} people took a drill here in the last 90 days and none passed.`, plus ` None of its main authors is on the team any more.` when `tf = 0` and `former_authors > 0` | `Plan a walkthrough of {display_path} with the team, then run a drill to check it worked.` |
| Each area measured `one` | `{Area}` | `Only one person has proven they can work on it.` | `Give the next change in {area} to someone else, then run a drill.` |
| Suggested areas | `Confirm what must not fail` | `Ukemi suggests {a}, {a} and {b}`, or `{a}, {b} and {k} more`, followed by `, from your imports and history.` | `Confirm or dismiss on the architecture map.` (a link to `#map`) |
| No area measured | `Run a first drill` | `No area has a drill result yet: the board above is an estimate.` | The code block `ukemi drill new --for <logins>` with a `Copy` button, then `Run it in the repository's folder, with 3 people or more. Areas in critical_paths weigh three times more when Ukemi picks the code.` |

When none applies: `Nothing needs you.` in 15 px.

**Right: `Last 30 days`**, subtitle `The drills taken, with their number of participants.`

It is a dated list, with a 56 px date column (`{d}`, in SUB). It holds at most 5 drills, from the
most recent to the oldest:
- **Each exercise with an attempt counted in the last 30 days,** dated by its first attempt:
  `Drill on {area}: {n} people took it.` (`1 person took it`).
- **Nothing:** `No drill in the last 30 days.`

No count of passes appears here, and no change from one month to the next: counts of passes
exist per area only, in the dashboard and the tables (knowledge-model.md, section 9).

### 4.4 Critical areas

**Heading and links.**
- The heading is `Critical areas` (`Suggested areas` when the dashboard shows suggested areas).
- Its subtitle is `The riskiest first. Open an area to see its drills and its files.`
- On the right, the link `See them on the architecture map` goes to `#map`.

**The table:**

| Column | Content |
|---|---|
| `Area` | The name as a link, with the chevron; `display_path` under it, in 13 px SUB. |
| `State` | The Harvey ball and the state's label; `, estimated` in SUB when `state_measured` is false. |
| `Proven people` | Figures of 13 px, `{proven}` in 700, then `of {tried}`; otherwise `Fewer than 3 drilled` or `No drill yet`, in SUB. |
| `Code by state` | The 10 px bar (8.2). |
| `By AI agents` | `{p}%`, or `–`; right-aligned. |
| `Last drill` | `{d}`, or `No drill yet`; in SUB. |
| `Lines` | Right-aligned, in SUB. |

**Legend,** under the table:
- the four Harvey balls, with `Well known`, `Fragile`, `Barely known` and `Nobody knows`;
- a hatched bar, with `Hatched: estimated from git, not measured yet`.

### 4.5 Folds

They sit under a 2 px INK rule. Each summary is 18 px 700, and all start closed.

- **`Other areas ({k})`:** the same table for the other areas, sorted from the worst state to
  the best, then by lines.
- **`All files ({k})`:**
  - columns `File` (a link to its view), `Area`, `State`, `Source` (`measured` or `estimated`),
    `Lines`, `Authors on the team` and `Exercises`;
  - sorted by path, so a CTO looking for a file finds it with Ctrl+F.
- **`Progress month by month`:** the month-by-month curve, unchanged, with its legend and its
  hidden table.
- **`How this report is made`,** with these paragraphs:
  1. `An area is a top-level package of your code, or the paths you name under areas in
     .ukemi.yml. Its state is the state of most of its lines.`
  2. The current paragraph on estimated and measured states, unchanged.
  3. `A person is proven on an area when their most recent drill there, in the last 90 days and
     without an AI assistant, passed. Pass counts appear once 3 people have taken a drill on the
     area. An area holds when 2 people or more are proven, so that one of them can be away.`
  4. `Without a drill result, the board shows the area's key authors on the team: the fewest
     people whose departure would leave most of its files without an author. This is the truck
     factor as Avelino et al. (2016) define it, computed exactly up to 3 people rather than with
     their greedy estimate.`
  5. `Ukemi suggests that an area must not fail when two of four signals point to it: many files
     depend on it, it changes and breaks often, it touches the outside, it handles requests. You
     confirm it in critical_paths.`
  6. The current paragraph on trailers, when it applies.
  7. The current paragraph `Generated by Ukemi…`.

**Footer** (13 px SUB, 780 px wide at most):
`Counts only: no names, no e-mails, no logins. Drill results appear once 3 people have taken a
drill on an area.`

## 5. Area view

Mockup 03.

### 5.1 Title and subtitle

**Title,** the first rule that applies:

| Case | Title |
|---|---|
| Measured `nobody` | `Nobody has proven they can work on {area}.` |
| Measured `one` | `One person has proven they can work on {area}.` |
| Measured `holds` | `{proven} people have proven they can work on {area}.` |
| Estimated, `tf = 0` | `No drill result on {area} yet, and no key author of it is on the team.` |
| Estimated, `tf` from 1 to 3 | `No drill result on {area} yet. Git counts {tf} key authors on the team.` (`one key author`) |
| Estimated, `tf` more than 3 | `No drill result on {area} yet. Git counts more than 3 key authors on the team.` |

**Subtitle:** the sentences that apply, in this order:

1. Former authors:
   - `None of its main authors is on the team any more; the last one changed it on {date}.` when
     `tf = 0` and `former_authors > 0`;
   - `{f} of its {m} main authors are no longer on the team.` when `tf > 0` and
     `former_authors > 0`.
2. `AI agents wrote {p}% of the lines added in the last 12 months.` when `p ≥ 1`.
3. `{f} fixes or reverts landed in the last 90 days.` when `f > 0` (`1 fix or revert landed…`).
4. Status:
   - `It is marked as must-not-fail in .ukemi.yml.` when confirmed;
   - `Ukemi suggests it must not fail.` when suggested.

### 5.2 The drill band

Two blocks side by side, under a 2 px INK rule.

**Left:**
- **`tried ≥ 3`:**
  - the heading `{proven} of {tried} passed`;
  - then `tried` figures of 34 px: the proven ones filled in the verdict's colour, the others as
    empty slots; 12 at most, then `+{k}`;
  - and the caption `The people who took a drill on {area} in the last 90 days.`
- **`tried` is 1 or 2:** the heading `Fewer than 3 drilled`, and the caption `Results stay hidden
  until 3 people have taken a drill here.`
- **`tried` is 0:** the heading `No drill yet`.

**Right:** the heading `Drills on {area}`.
- **Axis:** the last 6 months, with monthly ticks in 13 px SUB.
- **Dots:** at its date, a numbered dot for each exercise with attempts counted on the area in
  that period, 6 at most, the most recent. Every dot is neutral, a white circle with a 2 px INK
  border: a drill shows no result.
- **List:** under the axis, the matching numbered list: `{d}`, the exercise's title
  (`ExerciseFile.title`), then `{n} people` (`1 person`).

This list replaces the mockup's floating labels, which overlap as soon as two drills are close.
With no drill: `No drill in the last 6 months.`

### 5.3 Next steps, and Why it must not fail

Two columns.

**`Next steps`:** rows of two columns, a 72 px label in 800 and the text in 15 px.

| Label | Case | Text |
|---|---|---|
| `You` | Measured `nobody`, or `tf = 0` | `Plan a walkthrough of {display_path} with the team. Drills measure what people know; they cannot replace authors who left.` |
| `You` | `one` | `Give the next change in {area} to someone else.` |
| `You` | `holds` | `Nothing to do: {proven} people have proven they can work on it.` |
| `You` | Suggested | `Confirm or dismiss it on the architecture map.` |
| `Drill` | Confirmed | `Its files weigh three times more when ukemi drill new picks the code.` |
| `Drill` | Otherwise | `Add {glob} to critical_paths if it must not fail: drills will pick it more often.` |

**`Why it must not fail`:** one block per signal raised, the signal's title (12.9) in 15 px 700
and its text in SUB:

| Signal | Text |
|---|---|
| S1 | `{dependents} files outside {area} import it.` |
| S2 | `{fixes_90} fixes or reverts and {churn_90} changes in the last 90 days.` |
| S3 | `It calls {labels} ({libraries}).`, e.g. `It calls Payment services and Database (stripe, psycopg).` |
| S4 | `An entry point is in it ({kinds}).` or `A file with an entry point imports it.`, `{kinds}` among `HTTP routes`, `workers` and `command line` |

- **No signal, confirmed:** the block is titled `Marked in .ukemi.yml`, with the text `You listed
  it in critical_paths.`
- **Neither confirmed nor suggested,** whatever its signals (an area past the 5 suggestions has
  two): the column is called `Where it sits`, and its one block says `{dependents} files
  outside {area} import it.`

### 5.4 Files

**Heading:** `Files in {area}`, with the subtitle `The least known first.`
- Beyond 12 files, the subtitle is `The 12 least known of {n}.`, and a fold `All {n} files`
  follows.

**Table:**

| Column | Content |
|---|---|
| `File` | A link to its view; the path relative to the area. |
| `State` | The Harvey ball and the label. |
| `Authors on the team` | The file's bus factor, right-aligned. |
| `Written by AI agents` | The 8 px bar and `{p}%`, over 365 days. |
| `Last change by a person` | `{d}`, `{d}, not on the team`, or `No change by a person`. |
| `Imported by` | Right-aligned. |
| `Lines` | Right-aligned, in SUB. |

Rows are sorted by the state's risk (knowledge-model.md, 7), highest first, then by lines. The
legend follows.

## 6. Architecture view

Mockup 02.

### 6.1 Title and subtitle

**Title:**

| Case | Title |
|---|---|
| A confirmed area, one of them measured `nobody` | `{n} areas must not fail. {A} is one of them, and nobody has proven they can work on it.` (the largest in lines); `{A} must not fail, and nobody has proven they can work on it.` when `n = 1` |
| At least one confirmed area | `{n} areas must not fail.` (`1 area must not fail.`), then ` Ukemi suggests {s} more.` when there are any |
| Only suggested areas | `Ukemi suggests that {s} areas must not fail. Confirm them below.` (`1 area`, `Confirm it below.`) |
| None | `Ukemi found no area that must not fail.` |

**Subtitle:** `Ukemi reads your imports, your history and the libraries each area calls. A thick
border marks an area that must not fail.`

### 6.2 The map

It sits under a 2 px INK rule.
- **Heading:** `How your areas depend on each other`.
- **Note on the right,** in 13 px SUB: `Left out: {shared}, used by most areas.` and/or `{k}
  areas that no must-not-fail area touches are left out.` (`1 area that no must-not-fail area
  touches is left out.`); nothing when nothing is left out.

**The drawing.**
- **One `<svg>`,** with the `viewBox` computed as in 12.10.
- **Three bands:** `Entry points` (PANEL background), `Inside your code` (white) and `Outside`
  (PANEL background). Each band's title is 13 px 700 SUB.
- **Area box:**
  - white background;
  - border of 1 px BORDER, or of 3 px INK, solid when confirmed and dashed when suggested;
  - a 6 px bottom edge in the colour of the area's state.
  - Inside: a Harvey ball of 16, the name in 15 px 700 (a link to the view), `display_path` in
    13 px SUB, and one line in 13 px INK: `{State label}, {proven} proven` when the area is
    measured, `{State label}, measured` when only its state is, `{State label}, estimated`
    otherwise.
- **Entry area neither confirmed nor suggested:** the same box with a 1 px border, and
  `{kinds}` as a third line.
- **Category box:** PANEL background, a 1 px dashed LINE border, the label in 15 px 700 INK, and
  the libraries in 13 px SUB.
- **Edges:**
  - 2 px LINE, or 3 px INK on a path from an entry point;
  - a solid arrowhead, from SVG markers with unique identifiers;
  - the boxes' class is `node`: the template check forbids `card`.
- **Accessibility:**
  - each area box is a link with `aria-label="{Area}: {state}, {verdict}"`, plus `, must not
    fail` when it must not;
  - under the map, a hidden list of the links (`Order routing imports Risk checks.`, `Order
    routing calls Database.`).
- **Under 720 px:** the map scrolls sideways in its frame, with the line `Scroll sideways to see
  the whole map.`; the table that follows carries the same information.
- **Without any area to draw:** `No area to draw yet.` in SUB.
- **Legend:**
  - `Must not fail, confirmed`;
  - `Must not fail, suggested by Ukemi`;
  - `Path from an entry point`;
  - `Bottom edge: how well the team knows it`.

### 6.3 What Ukemi found

Subtitle: `Areas whose failure reaches outside your code or stops a request. Confirm what Ukemi
suggests: drills then pick it more often.` A table of the confirmed areas, then the suggested
ones:

| Column | Content |
|---|---|
| `Area` | The name as a link. |
| `Why it must not fail` | The texts of the signals raised (5.3), in one or two sentences; `You listed it in critical_paths.` without a signal. |
| `Files that depend on it` | `dependents`, right-aligned. |
| `Fixes and reverts, 90 days` | `fixes_90`, right-aligned. |
| `Proven people` | As in the overview. |
| `Status` | `In critical_paths` in SUB; for a suggested area, a `<details>` whose summary is `Confirm or dismiss`. |

**The fold of a suggested area** shows its `{glob}` lines in a code block with a `Copy` button,
between the two sentences. The button needs JavaScript; without it, the lines stay selectable.
With one line:

```
To confirm, add this line under critical_paths in .ukemi.yml:
  - "src/desk/risk/**"
To dismiss, add it under not_critical instead.
```

With several, for a declared area: `To confirm, add these lines under critical_paths in
.ukemi.yml:`, one line per glob, then `To dismiss, add them under not_critical instead.`

### 6.4 How Ukemi decides an area must not fail

Four blocks (`flex: 1 1 240px`, a 1 px RULE line above each), then one sentence:

| Title | Text | Source (13 px SUB) |
|---|---|---|
| `Many files depend on it` | `The more code imports an area, the further a crash spreads.` | `Network measures on the dependency graph found critical binaries in Windows Server 2003 better than complexity metrics (Zimmermann and Nagappan, 2008).` |
| `It changes and breaks often` | `Fixes and reverts in the last 90 days, read from commit messages.` | `Relative churn predicted defect density in Windows Server 2003 (Nagappan and Ball, 2005).` |
| `It touches the outside` | `It calls a database, a payment service, a queue or another service.` | `Read from the libraries it imports.` |
| `It handles requests` | `An entry point is in it, or a file with an entry point imports it.` | `Read from routes, workers, command-line entry points and imports.` |

Final sentence: `Ukemi suggests an area when two of these signals point to it, and never one you
listed under not_critical.`

## 7. File view

Mockup 04. `{file}` is the file's name, or its path relative to the area when two files of the
area share a name.

### 7.1 Title and subtitle

**Title:**

| State and source | Title |
|---|---|
| Nobody knows, estimated | `Nobody on the team knows {file}.` |
| Nobody knows, measured | `Drills show nobody on the team knows {file}.` |
| Barely known, estimated | `People on the team changed {file}, but none of them wrote enough of it.` |
| Fragile, estimated, one team author | `Only one person on the team knows {file}.` |
| Fragile, estimated, authors forgetting | `The authors of {file} on the team are forgetting it.` |
| Well known, estimated | `{k} authors on the team remember {file}.` |
| Any other state, measured | `Drills show {file} is {state}.`, the state in lower case (`well known`, `fragile`, `barely known`) |

**Subtitle:** `Since {date}, {a} of its {c} changes were written by AI agents.`
- `{date}` is the last change by a team author, otherwise the last human change.
- `{c}` counts the changes after `{date}`, and `{a}` those of them that agents made.
- With one change: `Since {date}, its only change was written by an AI agent.`, or `by a
  person.`
- Without any human change: `No person has changed it: AI agents made all {c} changes.`, or `No
  person has changed it: an AI agent made its only change.`
- Nothing when `c = 0`.

### 7.2 Two columns

Each sits under a 2 px INK rule.

**`Lines changed each month`:**
- **Bars:** 6 stacked bars, `People` in BLUE at the bottom and `AI agents` in AGENT above,
  2 px apart.
- **Labels:** the total above each bar in 13 px SUB, and the month under the axis; a month
  without a change has no bar, so no total.
- **Legend:** right of the heading.
- **Under the chart:** `Since {date}, people wrote {x} of the {y} changed lines.`, with the same
  `{date}` and the same changes as the subtitle; nothing when `y = 0`. A hidden table gives the
  values.

**`Why Ukemi says so`:** three blocks.
- **`Authors`:**
  - `{m} people wrote most of it; {t} of them are on the team.` (`1 of them is`, `none of them
    is`), or `Nobody wrote most of it: it has no author.`;
  - with one author: `1 person wrote most of it; they are on the team.`, or `they are not on the
    team.`;
  - then ` The last change by one of them on the team was on {date}.` when `t > 0`, or ` Their
    last change was on {date}.` with one author.
- **`Changes, last 12 months`:** `{c} changes: {g} by AI agents, {h} by people on the team, {o}
  by people no longer on it.` Parts that are zero are left out; `No change in the last 12
  months.` when `c = 0`.
- **`Drills`:** `{e} exercises on this file, {n} participants.` (`1 exercise`, `1 participant`),
  or `No drill on this file yet.` The measured state, its Harvey ball, says the rest: the file
  view shows no count of passes.

### 7.3 What depends on it

**Heading:** `What depends on it`, with the subtitle `These files import {file}.` when a file
imports it; no subtitle otherwise, which would contradict `No file imports it.`

**One row, from left to right:**
- the column `Imported by {n} files`: 5 paths at most, then `and {k} more`;
- an arrow;
- the central box:
  - its border is 3 px INK when the area must not fail, 1 px BORDER otherwise;
  - a 6 px bottom edge in the colour of the state;
  - inside, the Harvey ball and the name in 18 px 800, then `{State}.`, followed by ` In a
    must-not-fail area.` when it applies;
- an arrow;
- the column `It imports {n} files`.

**When empty:** `No file imports it.` and `It imports no file of this repository.`

**Last line:** `Next.` in 800, then:
- `Files in must-not-fail areas weigh three times more when ukemi drill new picks the code.`
  when the area is confirmed;
- otherwise `Add {glob} to critical_paths if {area} must not fail.`

## 8. Visual system

### 8.1 Colours

No other colour is in the file; the check of section 9 holds this list.

| Name | Hex | Use | Contrast on white |
|---|---|---|---|
| INK | `#14213d` | text, strong rules, critical borders, focus | 16:1 |
| SUB | `#4b5870` | secondary text | 7.2:1 |
| RULE | `#dfe4ec` | table rules | |
| PANEL | `#f4f6fa` | map bands, categories | |
| LINE | `#9aa4b2` | edges, estimated shapes, separators | 2.5:1 |
| BORDER | `#c2c9d4` | thin borders, chart axes, estimated figures | |
| BLUE | `#1f5fd1` | well known, people | 5.8:1 |
| AMBER | `#f5b301` | fragile, fills only | 1.9:1 |
| AMBER_STROKE | `#b07d00` | fragile outlines (balls, empty slots) | 3.6:1 |
| ORANGE | `#e8590c` | barely known | 3.6:1 |
| RED | `#c81e5a` | nobody knows, `Needs you` | 5.5:1 |
| AGENT | `#7a8699` | lines written by agents | 3.7:1 |
| hatch tints | `#c9dafa`, `#fde7a6`, `#c98f00`, `#fbd3bd`, `#f6cddc`, `#e6e9ef` | hatching grounds and strokes | |
| white | `#ffffff` | background | |

A state never relies on colour alone: the Harvey ball changes shape, and a label always goes
with it. That is what makes AMBER acceptable below 3:1.

### 8.2 Typography and layout

**Typography.**
- **Font:** Atkinson Hyperlegible Next only.
- **`<h1>`:** `clamp(30px, 3.4vw, 40px)`, weight 800, line height 1.15, letter spacing −0.02 em,
  980 px wide at most.
- **Subtitle:** 18 px SUB, line height 1.5, 780 px wide at most.
- **`<h2>`:** 22 px, weight 800, −0.01 em.
- **Text:** 15 px, line height 1.45 to 1.5; small text 13 px.
- **Tables:** headers in 13 px 600 SUB over a 2 px INK bottom rule; cells with 12 px of padding
  and a 1 px RULE line.

**Layout.**
- Content is 1200 px wide at most, with side margins of `clamp(16px, 4vw, 40px)`.
- Vertical space: 36 px at the top of the overview and the map, 24 px under the breadcrumb,
  72 px at the bottom, and 44 to 56 px between sections.

### 8.3 Components

All in SVG, with their sizes in attributes, never in a style.

- **Harvey ball of size `s`** (16, or 14 in legends): a circle of radius `s/2 − 1.5`, white
  inside, with a 2 px outline in the state's colour (AMBER_STROKE for fragile).
  - Well known: a full disc.
  - Fragile: a half disc, the sector from noon to six o'clock, clockwise.
  - Barely known: a quarter disc.
  - Nobody knows: a slash from bottom left to top right, at ±0.6 r from the centre, 2 px, with
    round ends.
  - Estimated: the same shape in LINE, with a dashed outline `2 2`.
- **Figure of width `w`** and height `h = round(1.25 w)`.
  - Shape: the head is `circle cx=w/2 cy=0.2h r=0.19w`; the body is
    `M 0.18w h−1 C 0.18w 0.52h 0.82w 0.52h 0.82w h−1 Z`.
  - Styles:
    - filled, in the verdict's colour;
    - empty slot: no fill and a 1.6 px dashed outline `2.5 2`, RED when 0 are proven and
      AMBER_STROKE when 1 is;
    - estimated: filled with BORDER.
  - Measured: `proven` filled figures, then empty slots up to 2.
  - Estimated: `tf` grey figures, then grey slots up to 2. More than 3: 3 grey figures and
    `+1`.
  - Beyond 5: `+{k}` in 13 px SUB.
- **Bar by state:** 10 px high, segments in the order well known, fragile, barely known, nobody
  knows, 2 px apart.
  - Measured segments are solid.
  - Estimated segments are hatched by an SVG `<pattern>` at 45° with a period of 6: 4 of tint,
    2 of stroke in the state's colour (`#c98f00` for fragile).
- **AI bar:** 8 px, BLUE for people and AGENT for agents, 2 px apart, with the percentage on the
  right over 36 px.
- **Dashboard belt:** 6 px, solid, or hatched in grey.
- **Chevron of table links:** 12 px, with a stroke of 2.4 INK, drawn by the stylesheet so that
  a row does not repeat it.

### 8.4 Responsive layout and accessibility

**Responsive layout.**
- From 1024 px, pairs of sections sit side by side.
- From 720 to 1023 px, they are stacked.
- Under 720 px:
  - every table row becomes a block, with `display: block` on `tr`, each cell a line with the
    column's name before it, given by the stylesheet for each table (`td:nth-of-type(n)::before`)
    rather than by an attribute on every cell;
  - the dashboard shows two columns per row;
  - the map scrolls sideways.

**Accessibility.**
- **Focus:** visible everywhere, 2 px INK, offset by 2 px.
- **Targets:** at least 24 px.
- **Tables:** a hidden `<caption>` and `scope` attributes.
- **Figures and balls:** `aria-hidden`, with their equivalent in text.
- **Motion:** no animation.

## 9. What the page never contains

Checked by a test on the generated HTML:

- **Colour:** any colour outside the list of 8.1; gradients (`linear-gradient`,
  `repeating-linear-gradient`, `radial-gradient`, `conic-gradient`, `<linearGradient>`,
  `<radialGradient>`); drop shadows (`box-shadow`, `text-shadow`, `drop-shadow`,
  `<feDropShadow>`).
- **Markup:** a `style=` attribute or an inline event handler; a `card` class or a grid of
  identical cards (`grid-template-columns: repeat(`).
- **Type and motion:** the fonts Inter or Roboto; `text-transform: uppercase`; entrance
  animations (`@keyframes`, `animation`, a `transition` on `opacity` or `transform`).
- **Displayed text:** an em dash, `→` in a link, `·`, emoji.
- **Resources:** any external resource. No `http://` or `https://` URL other than in the font
  licence comment, no `<link>`, and no `<img src>` that is not a data URI.
- **Identities:** any name, e-mail or login of the repository, of the team file or of the
  drills (knowledge-model.md, section 9).
- **Counts of passes:** any count of passes or failures outside the elements of an area (its
  dashboard column, its rows in the tables, its drill band, "Needs you"), or for fewer than 3
  participants, in the view models or in the HTML.

## 10. Verification

- **Unit tests** for each pure function.
  - Hypothesis properties: assignment (each module in one area), key authors (bounds and
    monotony), the map (knowledge-model.md, 12.10), and privacy (a count of passes or failures
    only in the elements of an area, and never under 3 participants).
  - A table of cases for the rule of fixes (12.6) and for each kind of entry point (12.7), on
    small source files written in the tests.
  - A table of tests for each rule of a title (sections 4 to 7).
- **The page:**
  - the checks of section 9;
  - the privacy test: no name, e-mail or login of the repository, the team file or the drills
    in the HTML;
  - an expected file (golden) for the full page of the demonstration repository.
- **Real repositories:** `ukemi report` on boltons, on the Ukemi repository and on the
  demonstration repository, with screenshots of each view at 1440 and 390 px of width.
  - They are attached to every pull request that changes the interface, beside the matching
    mockup.
  - The hierarchy, spacing, colours and components are compared; the data necessarily differ.

**The demonstration repository.** A development script, `scripts/demo_report.py`, builds in a
temporary folder a synthetic repository `desk`, close to the mockups:
- **Packages:**
  - `api`, with routes decorated by `@router.post`: the analysis is static, so it needs no
    real dependency;
  - `auth`, `routing` (7 files), `risk` and `marketdata`;
  - `payments`, which imports `stripe`, and `ledger`, which imports `psycopg`;
  - `backoffice`, `shared`, `reporting` and `notifications`.
- **History:** 12 months, with fictitious identities (`alice@example.com`…) and dates fixed by
  `GIT_AUTHOR_DATE` and `GIT_COMMITTER_DATE`. It includes agent commits (with the trailer
  `Co-authored-by: Claude <noreply@anthropic.com>`) and `fix:` and `Revert` commits.
- **Team file:** it lacks the two main authors of `routing`.
- **Critical paths:** `critical_paths` covers `routing`, `payments`, `ledger`, `auth` and
  `marketdata`.
- **Drills:** a `ReportRequest` built with made-up `Attempt`s (routing 0 of 4, ledger 1 of 3,
  auth 2 of 6, payments 5 of 6, backoffice 3 of 5), then the page written.

The name of a real person never appears.

## 11. Implementation

- **Domain:**
  - `domain/areas.py`: assignment, the figures of an area, key authors;
  - `domain/continuity.py`: proven people, verdicts, severity;
  - `domain/signals.py`: fixes, entry points (syntax trees), categories, signals, suggestion;
  - `domain/archmap.py`: the graph, the areas drawn, the layout, the edges.
- **Catalogue:** `src/ukemi/side_effects.json` and its loader, on the model of the AI
  catalogue.
- **Report:** `application/report.py` gains the areas and what the views need. It is cut into
  `report_areas.py` if it goes over 300 lines.
- **View models:** one per view (`report_view_overview.py`, `report_view_map.py`,
  `report_view_area.py`, `report_view_file.py`), and `report_text.py` for the shared helpers
  (counts, dates, thousands, the sentence form of areas).
- **SVG:** `report_svg.py` (components, monthly chart, timeline) and `report_map_svg.py` (the
  map).
- **Templates:** `page.html.j2` for the skeleton, one template per view, and
  `_components.html.j2` for the macros (Harvey ball, figures, bar by state, state label).
- **Removed:** the treemap, "Look here first", "Drills by module" and the context line with `·`.
  `domain/treemap.py` and its tests go in the pull request that removes the treemap, if nothing
  imports them any more.

## 12. Pull requests

The same requirement, FR-10, one at a time: the next one opens once the previous one is merged.

1. The documents, without code: (a) knowledge-model.md and Q-36, Q-37; (b) to (d) this page,
   in three parts, and ADR-016.
2. Configuration: `areas`, `not_critical`, the schemas, `ReportSettings`, the specification's
   table of keys (6.4).
3. The `History` port and the catalogue: `subject` in `AuthoredCommit`, the adapter, the fake;
   `side_effects.json` and its loader.
4. Areas: `domain/areas.py`, assignment and figures (12.1, 12.2).
5. Continuity: key authors, proven people, verdicts, past values (12.3 to 12.5, 12.12).
6. Signals: fixes, entry points, categories, the suggestion (12.6 to 12.9).
7. The map: `domain/archmap.py` (12.10), without rendering.
8. Assembly and view models: `BuildReport` version 2 and every text of the views, tested
   without HTML.
9. Rendering, base and overview: the skeleton of views, the header, CSS, components, the checks
   of section 9, the overview; the treemap removed.
10. The area and file views.
11. The architecture view.
12. Demonstration and acceptance: `scripts/demo_report.py`, the screenshots of the three
    repositories, the README.

A pull request over 400 lines is cut, and its description says where.

## 13. Out of scope

- **E-mails** (mockups 06 and 07): they need Ukemi as a running service, with a scheduler and
  mail sending.
- **Buttons that record a choice.**
- **The names of people** who can step in during an incident.
- **Anything Ukemi would do on its own:** inviting, scheduling a drill, filing a PDF.
- **A `ukemi drill new` aimed at an area:** proposed in Q-37, not implemented.
- **Other languages than Python, and dependencies between services:** decided on 11 December,
  nothing before a client needs it.
