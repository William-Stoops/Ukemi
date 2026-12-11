# ADR-016: The report is one file of views, by area

- **Status:** Accepted
- **Date:** 2026-12-11

## Context

`ukemi report` (Q-35) writes one HTML page that shows, on a treemap, how well the current team
knows each file. Its reader is a CTO, who asks first whether the critical areas hold if one
person is missing, then where to act, then why. Answering needs four views:
- an overview by area;
- a map of how the areas depend on each other;
- an area, with its drills and files;
- a file.

The report must stay what Q-35 made it: computed on the machine of whoever runs the command,
with nothing sent over the network and nothing written into the repository. It is one file
that can be forwarded, under a Content Security Policy that allows only its own style and
script, pinned by hash.

## Decision

- **Views.** The report stays one HTML file, holding several views. Each is a
  `<section class="view" id="…">`: `overview`, `map`, `area-{slug}` for each area and
  `module-{slug}` for each file. Links between views are fragment links (`href="#area-ledger"`).
- **Navigation.** CSS shows the targeted view, or the overview when none is, without any
  JavaScript:

  ```css
  .view { display: none; }
  .view:target { display: block; }
  body:not(:has(.view:target)) #overview { display: block; }
  ```

- **JavaScript** stays optional. It adds each view's tab title, the focus on the opened view's
  heading, the `Copy` buttons and the map's tooltips.
- **Areas.** The knowledge model per module does not change. An area layer is computed above
  it (knowledge-model.md, section 12), and the views are built on it.

## Consequences

- **Back button.** The browser's back button works, and a link to a view can be shared inside
  the file.
- **Forwarding.** The CTO forwards one file. Printing shows the view that is open.
- **Weight.** The file grows with the repository: every file has its view.
  - It is measured on a synthetic repository of 2,000 modules, with a target under 5 MB.
  - Views share their components, and the SVG of each view is computed once.
- **Browsers.** The default view relies on `:has()`, supported by current browsers (Chrome and
  Edge 105, Safari 15.4, Firefox 121). On an older browser, the overview opens from its link in
  the header.
- **Treemap.** It leaves the page, and `domain/treemap.py` goes with it once nothing imports
  it.

## Options considered

- **One HTML file per view:** the CTO would have to forward a folder, and relative links break
  once the files are attached to an e-mail.
- **A single-page application with a JavaScript router:** it adds code to the pinned script for
  no gain over fragment links, and nothing shows without JavaScript.
- **A local web server:** it runs a process for a document, and opens a port on the machine.
