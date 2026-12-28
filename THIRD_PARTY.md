# Third-party software

Vouch uses the open-source packages below. Licences were read from each package's own files in the project environment, and versions are the ones installed there.

## Python packages (from `pyproject.toml`)

| Package | Version installed | Licence | What Vouch uses it for |
|---|---|---|---|
| fastapi | 0.168.5 | MIT | Backend web API |
| uvicorn | 0.58.0 | BSD-3-Clause | Runs the FastAPI server |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause | Signing and key handling |
| argon2-cffi | 25.1.0 | MIT | Password hashing |
| httpx | 0.29.0 | BSD-3-Clause | HTTP client |
| pydantic | 2.14.4 | MIT | Data validation |
| pytest (dev only) | 9.2.0 | MIT | Tests, not shipped |
| ruff (dev only) | 0.17.8 | MIT | Linting, not shipped |
| mypy (dev only) | 2.5.0 | MIT | Type checking, not shipped |

## Web packages (from `web/package.json`)

| Package | Version installed | Licence | What Vouch uses it for |
|---|---|---|---|
| next | 16.4.6 | MIT | Builds the web app as a static export |
| react | 19.3.1 | MIT | Builds the interface |
| react-dom | 19.3.1 | MIT | Renders the interface in the browser |
| @base-ui/react | 1.9.0 | MIT | Accessible selects, popovers and switches |
| @fontsource-variable/inter | 6.0.1 | OFL-1.1 | Inter font, bundled locally |
| @tanstack/react-query | 5.108.11 | MIT | Refreshes data in the browser |
| class-variance-authority | 0.7.1 | Apache-2.0 | Component style variants |
| clsx | 2.1.1 | MIT | Joins CSS class names |
| gsap | 3.15.1 | Standard "no charge" licence (not MIT; see note below) | Scroll animations, home page only |
| lenis | 1.3.32 | MIT | Smooth scrolling, home page only |
| lucide-react | 1.77.0 | ISC | Icons |
| motion | 12.43.0 | MIT | Small interface animations |
| tailwind-merge | 3.7.3 | MIT | Merges conflicting Tailwind classes |
| three | 0.188.0 | MIT | The 3D agent, the globe and the Earth, home page only |
| @fontsource-variable/geist-mono | see `web/package.json` | OFL-1.1 | Font for code, bundled locally |
| @fontsource/instrument-serif | see `web/package.json` | OFL-1.1 | Font of the home headline, bundled locally |
| tw-animate-css | 1.5.0 | MIT | Animation utilities for Tailwind |
| zod | 4.6.7 | MIT | Checks data shapes |
| tailwindcss (dev) | 4.3.3 | MIT | Styling, build time only |
| @tailwindcss/postcss (dev) | 4.3.3 | MIT | Styling build step |
| @playwright/test (dev) | 1.66.1 | Apache-2.0 | Browser tests, not shipped |
| @axe-core/playwright (dev) | 4.14.1 | MPL-2.0 | Accessibility checks in tests, not shipped |
| typescript (dev) | 7.1.2 | Apache-2.0 | Type checking, not shipped |
| @types/node (dev) | 26.6.12 | MIT | Type definitions, not shipped |
| @types/react (dev) | 19.3.4 | MIT | Type definitions, not shipped |
| @types/react-dom (dev) | 19.3.0 | MIT | Type definitions, not shipped |
| @types/three (dev) | 0.188.0 | MIT | Type definitions, not shipped |

## Pictures and sounds

| Item | Source | Licence | Used for |
|---|---|---|---|
| Earth by day, by night and its water (`web/public/earth`) | NASA pictures, taken from the `three-globe` npm package | Public domain (NASA), MIT (package) | Earth in the footer |
| Click, whoosh, impact, riser and tick sounds | Freesound and Kenney | CC0 | The film only |

The film's music is made in code. The film was put together with HyperFrames.

**Notes on unusual licences**
- **gsap** is not MIT. It uses GSAP's own "Standard 'no charge' licence", which is stated in the package. Check it before any commercial use.
- **@fontsource-variable/inter** is under the SIL Open Font Licence 1.1 (OFL-1.1).
- **@axe-core/playwright** is under the Mozilla Public Licence 2.0 (MPL-2.0). It is used in tests only.

## Tools used while building, not shipped

These Claude Code skills helped build Vouch. None of their code ships in Vouch.

| Skill | Used for |
|---|---|
| `refactoring-ui` | Look and spacing of working screens |
| `craftwork-design` | Look and spacing of working screens |
| `emil-design-eng` | Look and spacing of working screens |
| `cube-motion` | Small movements that explain something |
| `choreograph` | Small movements that explain something |
| `improve-animations` | Small movements that explain something |
| `gsap-core` | Home page only |
| `gsap-react` | Home page only |
| `gsap-scrolltrigger` | Home page only |
| `build-threejs-scroll-worlds` | Home page only |
| `shader-dev` | Home page only |
| `break-ui` | Finding layout faults |
| `fix-layout-shift` | Finding layout faults |
| `explainer-default` | Launch video, around real product footage |
| `howseen-motion` | Launch video, around real product footage |
| `sound-effects` | Launch video, around real product footage |
| `hyperframes` | Launch video, around real product footage |
| `ponytail` | Keeping code small |
| `icm-architect` | Giving small jobs to small models |
