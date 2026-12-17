# ADR 21: How the web app is built

**Status:** Accepted
**Date:** 2026-12-17

## Context

ADR 18 decided on a React app over the API. It has five pages: the companies, one
company (figures and revisions), a comparison, coverage, and one figure with its
source and every reported version.

## Options

| | Write the API's types by hand | Generate them from OpenAPI |
|---|---|---|
| An API change the app does not expect | Found in the browser | Fails the type check |
| Extra step after an API change | None to forget, all to write | `make web-types`, which a test asks for |

| | A chart library | Own SVG components |
|---|---|---|
| Work | Less | Two components, about 400 lines |
| Nulls with a reason, a click through to the filing | Through the library's extension points | Direct |
| Download | Larger | Small |

## Decision

- React, TypeScript and Vite in `web/`, with React Router and TanStack Query. No
  component library: plain CSS with light and dark colours.
- `web/openapi.json` is written from the API, and `src/api/schema.ts` from it. A
  Python test fails when the first is out of date.
- Own charts: columns for one company, lines for a comparison. Every chart has a
  table with the same values beside it.
- Filters live in the address, so any view can be shared as a link. Nothing is stored
  for a user, so there is no database.
- Every figure links to its source. A missing one shows its reason in its place.
- Amounts in different currencies are never drawn on one chart.
- The browser calls `/api` on the web server, which passes it on to the API. No
  cross-origin setup is needed.

## Consequences

- Two processes run locally; `make app` starts both.
- A hosted version needs the same `/api` route in front of the API. The site's image has
  it (ADR 22).
- Figures since fiscal 2019 show by default, the first year of the universe. Older
  ones, from comparatives, are one click away.
- Packages are pinned exactly, and were chosen at least 7 days after their release,
  as uv does for Python. npm 10 cannot enforce that by itself: pass `--before` when
  adding one.
