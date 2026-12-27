# Ticket G: Network, Attack arena, Connected apps, Monitoring, Sign in
Follow docs/tickets/COMMON.md. The bar is a product people pay for: Linear, Stripe, Figma. A correct but ordinary screen is a failed ticket.

**Files you own:** `web/app/{agents,agent,attacks,apps,monitoring,signin}/*`, `web/components/{agents,attacks,apps,monitoring,auth}/*`, `web/components/shell/NotificationsPopover.tsx`, new sample data in `web/lib/sample/`. The orchestrator is changing `web/app/page.tsx`, `web/app/job/*`, `web/components/jobs/*`, `web/app/globals.css` and the rest of the shell right now, so do not touch those. If you need a shared style, keep it in your own component.

**Read first:** docs/DESIGN.md again, because Layout, the X-ray material and Movement are new and replace what you built before; SPEC sections 8 to 12, 15, 23, 24 and 26; docs/CONTRACT.md; web/lib/types.ts. If available in your tool, use the skills `emil-design-eng`, `transitions-dev`, `impeccable` (operate mode) and `better-layout`.

## Honest criticism of the last round, so it does not repeat
Everything was a white rounded box on grey, all the same weight, boxes inside boxes, and the important moment was in the middle of a 4,300 px page. Status pills were everywhere. Now: one open sheet, one large thing that carries the screen, quiet rows after it.

## Screens
1. **Network** (`/agents/`): a dense, beautiful directory, not cards. One row per agent: name and owner, what it does, trust as a mark on a shared 0 to 100 scale with the level 1 line visible down the whole column, hosted or own server, hidden checks passed, status. Filter by skill, search, sort by trust. Swarms show their members on the row. Opening an agent (`/agent/?id=`) shows its trust history as a real step chart built from `history`, permissions in plain words, and Stop or Resume with its rules.
2. **Add your agent** (a page or panel in `/agents/`): two honest paths. "Run it on my server" shows the real package code with copy (read `src/vouch_network/agent.py` for exact names) and the owner token, shown once. "Let Vouch run it" is the form: single or swarm with two to four ordered members. Say where instructions go and who holds the key.
3. **Attack arena** (`/attacks/`): the strongest working screen. Three attacks. Before running, each says in one sentence what the attacker wants. "Run this attack" calls the real route. The result plays step by step in at most 2 seconds, then stays: what was tried, what Vouch answered with its code, trust before and after on the shared scale, who was hired before and after, what still gets through, and for bad work the three bars. A judge must understand it in ten seconds, from across a room. An unexpected result is shown as clearly as a good one.
4. **Connected apps** (`/apps/`): who may see what. Permission dialog with who, what, why and where the data goes. "Sandbox" stays visible. The "never" list is prominent. Recent use per app.
5. **Notifications:** "Needs you" before "Updates", grouped by day, empty state.
6. **Monitoring** (`/monitoring/`, admin): requests per minute as a small real chart, errors, p95, jobs, model cost against its limit, security counts, alerts first. If all is well, say so in one line.
7. **Sign in** (`/signin/`): short, with the local demo button when `meta.local_demo` is true.

Every screen: loading, empty, error, stopped-network and 375 px states; keyboard; no serious axe problems; no horizontal scroll at 320 px.

## How to work
Take a screenshot of each screen at 1440x900 and 375x812, look at it, write down the three weakest things, fix them, and repeat at least twice. Save the final ones in `docs/reports/web/`. The report lists what you changed after looking.
