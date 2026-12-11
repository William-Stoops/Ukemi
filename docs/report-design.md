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
  - the focus on the open view's `<h1>`, which has `tabindex="-1"`;
  - the `Copy` buttons;
  - the map's tooltips.
- **Title.** `<title>` is `Ukemi report: {repo}`; the script appends `, {Area}` or `, {file}` for
  an area or a file view.
- **Print** shows the open view.
- **Weight.** It is measured on a synthetic repository of 2 000 modules, with a target under
  5 MB.

## 2. The command

- **Output.** After writing the file, the command prints:

  ```
  wrote {out}: {a} areas, {c} must not fail, {h} of them hold
  ```

  - `{c}` counts the confirmed areas, or the suggested ones when none is confirmed.
  - `{h}` counts those whose verdict is measured `holds`.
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
- **Right,** in 13 px SUB: `{repo}, team of {k}. {date}.`
- **Rule:** a 1 px RULE line runs under the header.
- **Breadcrumb,** in the area and file views only, under the header: `Overview / {Area}`, then
  `Overview / {Area} / {file}`. The separator `/` is in LINE, with `aria-hidden`.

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
| None measured; `k` areas estimated `nobody` or `one`; `k > 0` | `Git suggests that {k} of your {n} {noun} rest on one person or on no one.` |
| None measured, `k = 0` | `Git suggests that each of your {n} {noun} has 2 or more key authors on the team.` |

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
   - estimated: `{tf} key authors on the team`, `1 key author on the team` or
     `No key author on the team`;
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
  4. `Without a drill result, the board shows the area's key authors on the team: how many of
     them it could lose before most of its files have no author left. This is the truck factor
     of Avelino et al. (2016), limited to the current team.`
  5. `Ukemi suggests that an area must not fail when two of four signals point to it: many files
     depend on it, it changes and breaks often, it touches the outside, it handles requests. You
     confirm it in critical_paths.`
  6. The current paragraph on trailers, when it applies.
  7. The current paragraph `Generated by Ukemi…`.

**Footer** (13 px SUB, 780 px wide at most):
`Counts only: no names, no e-mails, no logins. Drill results appear once 3 people have taken a
drill on an area.`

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
  - Estimated: `tf` grey figures, then grey slots up to 2.
  - Beyond 5: `+{k}` in 13 px SUB.
- **Bar by state:** 10 px high, segments in the order well known, fragile, barely known, nobody
  knows, 2 px apart.
  - Measured segments are solid.
  - Estimated segments are hatched by an SVG `<pattern>` at 45° with a period of 6: 4 of tint,
    2 of stroke in the state's colour (`#c98f00` for fragile).
- **AI bar:** 8 px, BLUE for people and AGENT for agents, 2 px apart, with the percentage on the
  right over 36 px.
- **Dashboard belt:** 6 px, solid, or hatched in grey.
- **Chevron of table links:** a 12 px SVG, with a stroke of 2.4 INK.

### 8.4 Responsive layout and accessibility

**Responsive layout.**
- From 1024 px, pairs of sections sit side by side.
- From 720 to 1023 px, they are stacked.
- Under 720 px:
  - every table row becomes a block, with `display: block` on `tr` and `td`, and the column's
    name from `td::before { content: attr(data-label) }`;
  - the dashboard shows two columns per row;
  - the map scrolls sideways.

**Accessibility.**
- **Focus:** visible everywhere, 2 px INK, offset by 2 px.
- **Targets:** at least 24 px.
- **Tables:** a hidden `<caption>` and `scope` attributes.
- **Figures and balls:** `aria-hidden`, with their equivalent in text.
- **Motion:** no animation.

