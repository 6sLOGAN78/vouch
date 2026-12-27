# Credits and the skill list

## Inputs (from the project root)
- `AGENTS.md`, `pyproject.toml`, `web/package.json`
- Licence facts: the `license` field in `web/node_modules/<package>/package.json`, and `.venv/lib/python3.12/site-packages/<package>-*.dist-info/METADATA`

## Process
1. Write `THIRD_PARTY.md`: a two-line introduction, then one table for Python packages and one for web packages (name, version installed, licence, what Vouch uses it for). Direct dependencies only. Read every licence from the files above. If a licence is not stated there, write "not stated in the package". Never guess.
2. Add a short third table, "Tools used while building, not shipped": the Claude Code skills below. Say plainly that none of their code ships in Vouch.
3. In `AGENTS.md`, add one section, `### Added skills`, directly after the paragraph that ends "accessibility, then the direction chosen in step 1." Put this in it as one table, wording kept:

| Use | Skills |
|---|---|
| Look and spacing of working screens | `refactoring-ui`, `craftwork-design`, `emil-design-eng` |
| Small movements that explain something | `cube-motion`, `choreograph`, `improve-animations` |
| Home page only | `gsap-core`, `gsap-react`, `gsap-scrolltrigger`, `build-threejs-scroll-worlds`, `shader-dev` |
| Finding layout faults | `break-ui`, `fix-layout-shift` |
| Launch video, around real product footage | `explainer-default`, `howseen-motion`, `sound-effects`, `hyperframes` |
| Keeping code small | `ponytail` |
| Giving small jobs to small models | `icm-architect`, see `.planning/workers/CONTEXT.md` |

## Outputs
- `THIRD_PARTY.md`, the one new section in `AGENTS.md`
- `.planning/workers/02_credits/output/report.md`

## Check
Every direct dependency in `pyproject.toml` and `web/package.json` has a row, and `git diff AGENTS.md` shows only added lines.
