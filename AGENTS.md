# AGENTS.md: Vouch

Instructions for every AI agent working in this folder (Claude Code, Codex, Antigravity).

- **Product and rules:** [SPEC.md](docs/product/SPEC.md)
- **For UI packages and effects, this file wins.**

## Current design (this wins over older notes below)

The look changed after the first screens were rejected. [docs/design-system.md](docs/design-system.md) is the current design:

- Dark only, calm Linear colours, Inter, and Instrument Serif for the home headline only. No theme switch, no play or pause button.
- A sidebar on the left and one bar at the top. The home page is always animated.
- Attacks are only on "For the hackathon". The product must not look like a travel planner.
- The footer is the Earth with falling agents, not the hatching picture. The hero is a 3D agent, not a suitcase, and `vanta` is no longer used.
- The film's tunnel uses the same dark colours.

## Skills to use

| Skill | Use it for | When |
|---|---|---|
| `frontend-design` | The look of the whole site, starting with the home page | Before writing any UI code |
| `reticle` | Checking pages and main journeys on desktop and phone | Before calling any UI work done |
| `brag` | The demo video only, never the site | After the feature freeze |

### Design skills, in this order
Do not load them all at once, because their advice overlaps and can conflict.

| Step | Skill | Use it for |
|---|---|---|
| 1. Direction | `frontend-design`, then `ui-ux-pro-max` for reference | One clear visual idea, colours, type and spacing, written down before coding |
| 2. Build | `vercel-react-best-practices` | Fast, clean React and Next.js |
| 3. Refine | `better-layout`, `better-typography`, `better-colors`, `better-writing` | One at a time, on the working screens |
| 4. Polish | `impeccable`, `better-ui` | Final details and small movements |
| 5. Check | `better-accessibility`, `web-design-guidelines`, then `reticle` | Accessibility, rules and real use on desktop and phone |

If two skills disagree, follow this order: SPEC.md, this file, accessibility, then the direction chosen in step 1.

### Added skills

| Use | Skills |
|---|---|
| Look and spacing of working screens | `refactoring-ui`, `craftwork-design`, `emil-design-eng` |
| Small movements that explain something | `cube-motion`, `choreograph`, `improve-animations` |
| Home page only | `gsap-core`, `gsap-react`, `gsap-scrolltrigger`, `build-threejs-scroll-worlds`, `shader-dev` |
| Finding layout faults | `break-ui`, `fix-layout-shift` |
| Launch video, around real product footage | `explainer-default`, `howseen-motion`, `sound-effects`, `hyperframes` |
| Keeping code small | `ponytail` |
| Giving small jobs to small models | `icm-architect` |

- Interface movement: `emil-design-eng`, `transitions-dev`, `transitions-polish`. Tuning values by hand while developing: DialKit.
- Timing recipes for single parts (row enters, panel opens, success tick): `transitions-ds`. Physical feel for drag and sheets: `apple-design`. Research before a hard pattern: `ui-research`.
- Ready-made parts, only when we have none: `coss`, because it uses the same Base UI. Reference only: `affectui`, `beui`, `magic-ui`. Do not use `boardui`'s setup command, because it rewrites this file. The chat libraries (`ai-elements`, `assistant-ui`) do not fit, because Vouch is not a chat.
- `gsd-*` skills (plan, execute, review) are for running the overall project.
- If a skill is not installed in your tool, say so and follow the rules in this file. Do not pretend you used it. `frontend-design` was not found in Codex's skills folder.
- The demo video must show the real product and all three attacks. `brag` can polish it, but not replace real footage.

## UI packages

All of these versions were confirmed on npm on 27 Dec 2026. They have not yet been installed together. Use these exact versions and do not upgrade during the hackathon.

| Package | Version | Use in Vouch |
|---|---|---|
| `next` | 16.4.6 | Runs the web app, as a static export |
| `react`, `react-dom` | 19.3.1 | Builds the interface |
| `tailwindcss` | 4.3.3 | Styling |
| `shadcn` | 4.24.1 | Starting point for buttons, forms, cards and dialogs |
| `@base-ui/react` | 1.9.0 | Accessible selects, popovers and switches |
| `lucide-react` | 1.77.0 | Icons |
| `motion` | 12.43.0 | Small interface animations |
| `gsap` with ScrollTrigger | 3.15.1 | Scroll animations, home page only |
| `three` | 0.188.0 | The 3D globe of agents, home page only |
| `vanta` | 0.5.24 | Waves behind the top of the home page |
| `lenis` | 1.3.32 | Smooth scrolling, home page only |

- **Small helpers:** `tw-animate-css`, `class-variance-authority`, `clsx`, `tailwind-merge`
- **Font:** Inter
- **Data:** TanStack Query and Zod. The browser refreshes every second, so `eventsource-parser` is not needed
- **UI testing:** Playwright, axe, Vitest, Testing Library

### Next.js setup
- Use `output: "export"`. FastAPI serves the built files, so judges do not need Node.
- Do not use features that need a Node server, such as API routes, server actions or middleware. The backend is Python.
- Static export cannot create pages for new job IDs, so use `/job?id=...`, not `/job/[id]`.

### Test early
`vanta` has not been tested with this version of `three`. Try the two together before designing around them. If they clash, replace the waves with a still background.

## Component collections

Collections give us parts and behaviour, never the look: colours, type and spacing always come from `docs/design-system.md`. While agents are really checking a trip, the job page may use a scan sweep like the one on transitions.dev.

Code may be adapted from these:

| Collection | Component | Use in Vouch |
|---|---|---|
| React Bits | Pile of notices | Example jobs on the home page |
| Motion Primitives | Sliding highlight | Tabs and navigation |
| coss ui | Questions section | "How does trust work?" |
| Dice UI | Test numbers | Trust before and after an attack |
| Kokonut UI | Save bookmark | Saving an agent, only if time allows |
| ThreeUI (Meng To) | Globe of dots | The network of agents |

**Layout ideas only, copy no code:** Skiper UI for widening panels, and Tailark for the questions section and footer.

**Licences:**
- Record every borrowed part in `THIRD_PARTY.md`: name, link, licence and what was changed.
- React Bits uses MIT plus the Commons Clause, which restricts selling the component itself.
- GSAP uses its own "no charge" licence, not MIT.
- Never credit a collection that was not used.

## Micro-interactions

Look at [Design Spells](https://designspells.com/) for ideas before polishing a screen. Take the idea, never the code, artwork or a brand's exact effect. One small detail that explains Vouch is worth more than ten that decorate it.

| Idea seen on Design Spells | How Vouch uses it | Where |
|---|---|---|
| "Day highlight morphs into the search bar" (One Year) | The scan mark travels from the listing words to the block it is about, so you see they are the same thing | Job page |
| "Super Like animation when holding down the like button" (Instagram) | Hold to stop: Stop fills while held for 1.2 s and drains in 200 ms if released. Enter or Space opens a normal confirmation instead | Stop everything |
| "Bookmark sheet transitions" (X) | The replaced place leaves and the new one arrives in the same slot, so a fix reads as a swap | Job page |
| "Effort picker animations" (Gentler Streak) | The trust mark slides along its 0 to 100 scale, and only the digits that changed cross-fade | Job page, Network, Attack arena |
| "Easter egg when hovering on the logo" (Vercel, Dub, Mobbin) | The logo's four brackets close around the V on hover | Header |
| "Fully functional iPod on the 404 page" (Apple Music) | The 404 page is an empty scanned suitcase: "Nothing in this one" | 404 |

Rules:
- Say in one word what a movement is for: feedback, place, state, explanation or delight. If you cannot, remove it.
- Delight is only for rare moments: the first finished trip, the logo, the 404 page. Never on warnings, permissions, Stop or errors.
- Every control has rest, hover, focus, pressed, busy, done and disabled states. A busy button keeps its width, shows a spinner only after 300 ms, then a tick.
- 100 to 250 ms, only `transform`, `opacity` and `clip-path`, using the curves in `docs/design-system.md`. It must be interruptible, and hover effects only run on devices that can hover.
- With reduced motion, show the end state. Nothing may be understood only through movement, hover, sound or holding a button.

## Footer

From "8 high craft footers" by charles.unemployed: sky swap, high key, speed lines, golden hour, duotone, oil painting, starfield, hatching. A footer should end the page with a picture that belongs to the product, not only a row of links.

- **Ours is hatching, on a high-key ground.** One ink (Ink and Metal blue) on the Light table colour. It shows the Jaipur hill fort with its 300 steps and one person taking the level path below.
- It is our own drawing, made in code as SVG or canvas. Copy no artwork from the video.
- The large picture is on the Home page only. Working screens have no footer picture.
- Links sit above it in clear space with full contrast: Your jobs, Agents, Attack arena, Add your agent, How trust works. No invented company pages, social links or customer names.
- One small detail: the figure walks a few steps when the footer first comes into view. With reduced motion it stands still.
- The other seven styles are not used. Mixing them would make the page look like a collection of effects.

## Launch video: the hyperspace tunnel

The user asked for a hyperspace tunnel in the launch video. It is used once, with a job to do: **it carries us inside the scanner.**

- **Where:** straight after the problem is stated ("Who checks the AI?"). We fly down the scanner's tunnel and come out on the real job screen as the scan mark closes on "300 steps". It may return for at most one second before the end card.
- **Look:** the X-ray colours on the Light table ground, not black space with white stars. The streaks are see-through blue slabs with a few orange ones, using the same material as the home page suitcase.
- **Length:** 1.5 to 2.5 seconds. It speeds up, then slows sharply so the product lands still and readable. No flashing: brightness never jumps more than three times a second.
- **Made in code** with `three`, rendered frame by frame through HyperFrames, so it is sharp and repeatable.
- Everything after it is real footage of the real product. The product is on screen in the first 3 seconds, before the tunnel.
- The tunnel is for the video only. It is not used on the site.

## Where effects belong

| Screen | Style |
|---|---|
| Home | Globe, waves and scroll effects are allowed |
| Every other screen | Calm and fast. Small `motion` animations only |

- An animation on a working screen must explain something, such as an agent being chosen or trust falling.
- Load `three`, `vanta`, `gsap` and `lenis` only on the home page.
- Turn off movement when the user prefers reduced motion.
- The globe must show real agents from the network, or be clearly decorative. Never show invented numbers.
- Build the working screens first. If time runs out, cut in this order: Lenis, Vanta, GSAP, globe.

## UI is done when

- [ ] The full story works: request, crew chosen, stairs problem found, fix, acceptance
- [ ] All three attacks and Stop work from the screen
- [ ] It works at 375 px wide and on desktop
- [ ] It works by keyboard, and axe reports no serious problems
- [ ] Status is never shown by colour alone
- [ ] Loading, empty, error, success and "waiting for you" states exist
- [ ] Permission screens show who, what, why and where the data goes
- [ ] Sandbox apps are labelled as sandboxes
- [ ] Agent text is shown as plain text, never as HTML
- [ ] Replay mode shows "Recorded AI replies"
- [ ] Every movement has a one-word purpose and works with reduced motion
- [ ] `reticle` has checked the main journeys

## Rules for every agent

- Use made-up data and test accounts only.
- Nothing in the product may contact real people, spend money or post publicly.
- Never write API keys, passwords or private signing keys into files, logs or commits.
- Work only on the files you were given. Do not edit `docs/product/SPEC.md` or `docs/product/IDEA-LOG.md` unless asked.
- Follow SPEC.md sections 22 to 28 for errors, logs and security. Never log private data, prompts or tokens.
- An agent may only prepare an order or booking. It is placed, in the sandbox, by the person's approval. No agent can pay, send messages or delete.
- Report honestly what was tested and what was not.
- Keep code simple enough for the developer to explain and change in a live call.
