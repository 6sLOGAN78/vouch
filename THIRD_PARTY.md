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
| tesseract.js, tesseract.js-core | 7.0.0 | Apache-2.0 | Reads the words in a picture inside the browser |
| @tesseract.js-data/eng (4.0.0_best_int) | 1.0.0 | MIT package, Apache-2.0 data | English data for reading pictures, served from `web/public/ocr` |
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

## Optional integrations

| Tool | Version or API | Licence | Use |
|---|---|---|---|
| [OpenTelemetry Python](https://github.com/open-telemetry/opentelemetry-python) | opentelemetry-proto 1.46.2 | Apache-2.0 | Encodes existing measurements as OTLP traces |
| [Langfuse](https://github.com/langfuse/langfuse) | OTLP v1, public scores API | MIT core, separate enterprise licence | External trace viewer and evaluation scores |
| [Prometheus](https://github.com/prometheus/prometheus) | 3.17.0 | Apache-2.0 | Local metrics and alerts |
| [Grafana](https://github.com/grafana/grafana) | 13.4.1 | AGPL-3.0 | Provisioned local dashboard |
| [Loki](https://github.com/grafana/loki) | 3.6.24 | AGPL-3.0 | Local log storage |
| [Alloy](https://github.com/grafana/alloy) | 1.23.0 | Apache-2.0 | Selects fields from JSON logs |
| [Sentry Python SDK](https://github.com/getsentry/sentry-python) | 2.78.0 | MIT | Optional error reporting |
| [Sentry server](https://github.com/getsentry/sentry/blob/master/LICENSE.md) | External service | FSL-1.1-Apache-2.0 for self-hosting or [service terms](https://sentry.io/terms/) | Receives scrubbed error events |
| [redis-py](https://github.com/redis/redis-py) | 8.2.1 | MIT | Shared rate windows and short feed cache on a separately managed Redis service |
| [Redis](https://redis.io/legal/licenses/) | External service | Redis 8 offers AGPLv3, RSALv2 or SSPLv1. Earlier versions vary. | Holds short-lived shared state |
| [Qdrant client](https://github.com/qdrant/qdrant-client) and [Qdrant](https://github.com/qdrant/qdrant) | qdrant-client 1.21.0 | Apache-2.0 | Agent-specific lesson storage and cosine search |
| [PyJWT](https://github.com/jpadilla/pyjwt) | 2.15.1 with crypto | MIT | Verifies Google ID tokens using the existing cryptography dependency |
| [Google OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect) | OAuth 2.0 and OIDC | [Google APIs Terms of Service](https://developers.google.com/terms) | Optional browser sign-in through Google's service |
| [Stripe Checkout & Webhooks API](https://docs.stripe.com/api) | REST API v1 (test mode only, via `httpx` and HMAC-SHA256) | [Stripe Services Agreement](https://stripe.com/legal/ssa) | Optional test-mode checkout and subscription webhooks (`sk_test_` keys only; real keys refused at startup) |
