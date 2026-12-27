# Report: C-web-foundation

## What works
- **Next.js 16 foundation (`web/`):** `output: "export"`, `trailingSlash: true`, strict TypeScript (`noUncheckedIndexedAccess`), Tailwind 4 scanner tokens in `app/globals.css`, local Inter Variable from `@fontsource-variable/inter`, no remote assets, no custom inline scripts.
- **Typed API & queries (`lib/api.ts`, `lib/queries.ts`):** All browser endpoints from `docs/CONTRACT.md` with `credentials: "same-origin"`, 15 s timeout, RFC 9457 `ApiError`, and visibility-aware 1 s polling on unfinished jobs only.
- **Sample mode (`lib/sample/`):** Interactive data for all contract types and six job states (running, waiting with 300-step conflict, revision 2, accepted with calendar approval, stopped, failed). Enabled only when `NEXT_PUBLIC_SAMPLE=1`, with permanent "Sample data" shell label. Excluded from normal builds via `turbopack.resolveAlias` to `lib/sample-disabled.ts`.
- **UI library (`components/ui/`):** Base UI 1.9 (`@base-ui/react`) components: Button, Field, Select, Switch, Dialog, Popover, Tabs (sliding `Tabs.Indicator`), Status (icon + words + colour), Skeleton, Empty, ErrorPanel, Toast, ScanMark (with plain-text `HighlightQuote`), TrustNumber, Disclosure. 44 px touch targets, 16 px mobile inputs, visible focus rings, plain text only (zero `dangerouslySetInnerHTML`).
- **App Shell & screens (`components/shell/`, `app/jobs/`, `app/job/`):** Navigation, ordered notifications ("Needs you" then "Updates"), account menu, permanent mode label, admin "Stop everything" with confirm dialog (hidden on `/`), `/jobs/` list with filter tabs and New trip brief dialog, and full `/job/?id=...` workspace (progress, brief, before/after diff, itinerary with inline ScanMark, costs/beds, 5 code checks, crew with expandable candidates, findings + dismiss reason, permission approval card, certificate, Try to fool us, activity log, all states).

## Decisions closest to spec
- Left `web/out/` built in normal mode (zero sample data) after capturing sample-mode browser screenshots.
- Added minimal shell routes for `/`, `/signin/`, `/agents/`, `/attacks/`, `/apps/`, `/monitoring/` so static export links never 404 before later web tickets land.
- Placed "Needs your decision" and pending approvals above the itinerary in DOM order so mobile (375 px) and desktop match visual and DOM order without CSS `order` overrides.

## Verification output
- `npm run typecheck`: `tsc --noEmit` exited 0.
- `npm run build`: 10/10 static routes exported (`out/`); grep confirmed `NORMAL_BUILD_CLEAN` (zero `lib/sample/` strings in `out/`) and `COPY_AND_SAFETY_CLEAN`.
- `NEXT_PUBLIC_SAMPLE=1 npm run build`: 10/10 static routes exported with sample data active.
- Playwright + `@axe-core/playwright` on `NEXT_PUBLIC_SAMPLE=1` build across 10 views (`jobs`, `waiting`, `rev2`, `accepted`, `stopped`, `failed`, `running` at 1440 px and 375 px):
  - Overflow: `ok` on all 10 views (`scrollWidth <= clientWidth`).
  - Axe violations: `0` serious, `0` total on all 10 views.
  - Interactive journey: `PASS` (`waiting -> Request a fix -> revision 2 -> Accept -> Certificate`), `Console errors: 0`.
  - Screenshots saved in `docs/reports/web/`: `jobs-1440.png`, `jobs-375.png`, `job-waiting-1440.png`, `job-waiting-375.png`, `job-rev2-1440.png`, `job-accepted-1440.png`, `job-accepted-375.png`.

## What is not done / not tested
- Not tested against a live FastAPI backend yet (only against the sample router).
- Full screens for Agents, Attack arena, Connected apps, Monitoring, and Home effects belong to subsequent tickets.
- `web/package.json` was not modified; `reticle` browser audit against the integrated backend remains for final integration.

## Contract notes
- `docs/CONTRACT.md` and `web/lib/types.ts` were left untouched and matched cleanly.
- Minor note for integration: `Approval.parameters` is `{ label, value }[]` and `TripProblem.item_id` is nullable; `HighlightQuote` matches `problem.quote` inline on the matching `item_id` and also displays the quote in `Findings and evidence` when `item_id` is null or the quote is numeric.
