# Report: 02_credits

## What was done
- Wrote `THIRD_PARTY.md` (project root): two-line intro, Python table (6 runtime + 3 dev-only), web table (16 runtime + 9 dev-only), notes on unusual licences, and a "Tools used while building, not shipped" table (19 skills, stated as not shipped).
- Added one section `### Added skills` to `AGENTS.md`, directly after the "If two skills disagree..." line, with the 7-row table, wording kept.

## Licence facts (read from package files)
- Python: fastapi MIT, uvicorn BSD-3-Clause, cryptography Apache-2.0 OR BSD-3-Clause, argon2-cffi MIT, httpx BSD-3-Clause, pydantic MIT, pytest/ruff/mypy MIT.
- Web: all MIT, ISC or Apache-2.0 except the unusual ones below.

## Unusual licences (not MIT, Apache-2.0, BSD or ISC)
- gsap 3.15.1: "Standard 'no charge' licence" (stated in package.json). Not MIT.
- @fontsource-variable/inter 6.0.1: OFL-1.1.
- @axe-core/playwright 4.14.1: MPL-2.0 (dev/test only).

## Check output
- `git diff --stat -- AGENTS.md`: `AGENTS.md | 12 ++++++++++++`, "1 file changed, 12 insertions(+)". Removed-line count: 0.
- Every Python direct dependency (incl. dev group) has a row: fastapi, uvicorn, cryptography, argon2-cffi, httpx, pydantic, pytest, ruff, mypy: all ok.
- Every web direct dependency (dependencies + devDependencies) has a row: all 25 checked ok, 0 missing.

## Found / caveats
- The skill `hyperframes` is not in the local skill list under that exact name; the list has `hyperframes:hyperframes` (plugin namespace). Wording kept as the job specified.
- `THIRD_PARTY.md` did not exist before; created new.
- Dev-only packages are included and marked "dev only" / "not shipped".
- No commits, no network, no new packages. `.env` not opened.
