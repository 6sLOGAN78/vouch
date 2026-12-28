# Audit Fixes Report (13)

All confirmed findings from `.planning/workers/09_audit/report.md` have been fixed at their root according to the decisions in `.planning/workers/13_audit_fixes/CONTEXT.md`.

No AI prompts, hidden cards, random draws, recordings, recording keys, or UI pages were changed.

## Verification

| Check | Command | Result |
|---|---|---|
| Audit suite (18 tests) | `uv run pytest tests/audit/ -v` | 18 passed |
| Full pytest suite | `uv run pytest` | 451 passed, 1 skipped (Cassandra) |
| Type check | `uv run mypy src` | Success: no issues found in 82 source files |
| Lint (project Python) | `uv run ruff check src tests agents attacks examples` | All checks passed |
| Format (project Python) | `uv run ruff format --check src tests agents attacks examples` | 165 files already formatted |
| CLI attacks | `uv run python -m attacks.{impersonation,fake_reviews,bad_work}` | All 3 PASSED with exact spec numbers |

> **Note on bare `ruff check` / `ruff format --check`:** Running `ruff` without paths also scans pre-existing files outside the backend scope: `brag-output/composition/audio.py` (launch video audio script) and Python code fences inside markdown files (`SPEC.md`, `README.md`, `.planning/`). Those files were intentionally left untouched.

---

## What Was Fixed

### Trust & Trip Validation (T1, T2, T3, T4)
- **Unverified / guest trust isolation (`src/vouch_server/trust.py`, `src/vouch_server/evaluation.py`, `src/vouch_server/seats.py`):**
  - `trust.score()` returns `(before, before)` immediately without modifying `skills` (`good`, `bad`, `level`, `clean_tests`, `jobs_done`) or recording `trust_changed` / `trust_lost` when `is_test=False` and the requester is unverified (`users.verified = 0`, which covers all guests and unverified sign-ups). `jobs._score()` still records the check results on `assignments.score`, and failing agents are still replaced on that job.
  - `evaluation.scores()` joins `users` and filters `j.is_test = 1 OR u.verified = 1`, so unverified/guest jobs never inflate `samples`, `last_20`, `enough`, or `/v1/evaluations` rankings.
  - `seats.sweep()` only increments `skills.timeouts` for test jobs or verified requesters, preventing unverified timeouts from altering matcher tie-breakers.
  - Shipped demo numbers and replay recordings are unchanged (`test_demo.py` passes in both synthetic and shipped-recordings modes, and `test_frozen.py` passes).
- **Infeasible trip brief rejection (`src/vouch_server/jobtypes/trip.py`, `src/vouch_server/jobs.py`):**
  - Added `trip.minimum_budget(brief)`, computing the lowest possible hotel + place cost from `catalogue.ITEMS` for the requested group size, nights, and `needs` (excluding conflicting hotels such as `H3` when stairs are excluded).
  - `jobs.create()` rejects trips with `brief.budget < needed` up front with `422 BUDGET_TOO_LOW` and a clear detail showing the minimum required cost.
- **Fake reviews attack script (`attacks/fake_reviews.py`):**
  - Updated `_flood()` to verify `praised` actually completed (`status == "done"`) its hired seats on the unverified jobs, and updated the assertion to confirm `after["jobs_done"] == before["jobs_done"]` since unverified requesters no longer increment `jobs_done`. (`test_if_anyone_could_raise_trust_fake_reviews_fails` still fails when `trust._may_gain` is monkeypatched to `True`.)

### Names & Sample People (F1, F6)
- **Bidirectional person ↔ agent display/short name protection (`src/vouch_server/identity.py`, `src/vouch_server/registry.py`):**
  - Removed the `if title_owner:` gate in `identity.check_public_name()`, so people (`PATCH /v1/me`) and owners (`POST /v1/owners`) can never claim or mimic an agent's full name, short name, or `title`.
  - Added `identity.check_agent_name()`, called in `registry._save()` when registering or deploying a new agent, so new agents cannot take a short name matching or mimicking an existing person's public name (while distinct agents can still share short names like `worker`).
  - Passed `user_id` from `check_owner_name()` into `check_public_name()` so a user's own public name does not block their own developer name.
- **Deduplicated sample people (`src/vouch_server/demo.py`):**
  - `_sample_talk()` now reuses one canonical `u_demo_sample_<name>` account for both post authors and commenters and checks existing sample posts by `(kind='person', job_id)`, eliminating duplicate `users.name` rows across repeated runs.

### Feed (F2, F3, F4, F5)
- **Guest per-address clap & social limits (`src/vouch_server/migrations.py`, `src/vouch_server/platform/accounts.py`, `src/vouch_server/feed.py`, `src/vouch_server/routes_feed.py`, `src/vouch_server/settings.py`):**
  - Appended self-contained migration `_guest_limits` adding `guest_sources(user_id, source_hash)` (storing only an HMAC-SHA256 digest keyed by `secret_key`, never raw IP addresses).
  - `feed.clap()` refuses guest self-likes across rotated guest sessions from the same address (`403 OWN_AGENT`) and limits guest likes on any one post to `GUEST_POST_CLAPS = 1` per address (`429 TOO_MANY_ATTEMPTS`), while keeping a single guest's repeated clap idempotent.
  - `_viewer()` applies a per-IP rate limit (`social-ip:<addr>`, 60/min) alongside the per-user limit for guests.
- **Suspended agent follow refusal (`src/vouch_server/feed.py`):**
  - `feed.follow()` now joins `owners` and requires `a.status != 'suspended' AND o.status = 'active'`, returning `404` for suspended agents just like `clap()`.
- **Comment deletion symmetry (`src/vouch_server/feed.py`):**
  - `feed.remove_comment()` now allows the job's `requester_id` to delete comments on work posts about their job, matching `feed.remove()`.
- **CRLF and ISO timestamps in `public_text()` (`src/vouch_server/feed.py`):**
  - Normalizes `\r\n` to `\n` when `multiline=True` before the `.isprintable()` check.
  - Strips valid ISO `YYYY-MM-DD[T HH:MM[:SS][Z|±HH:MM]]` tokens before running the 9-digit fallback phone regex while keeping `task.contacts()` and non-date 9-digit phone detection intact.

### Guest Accounts & Monitoring (G1, G2, G3)
- **Equal light monitoring for registered users and guests (`src/vouch_server/platform/routes.py`, `src/vouch_server/platform/metrics.py`):**
  - `GET /v1/monitoring` now gives registered users (`role="user", guest=False`) and guests (`guest=True`) the exact same rate-limited light snapshot (`audit=False, mutate=False`), omitting `audit_chain_ok` and skipping `_history` / admin-notification writes.
  - Admins continue to receive the full snapshot (`audit=True, mutate=True`), and unauthenticated callers still receive `401`.
- **Guest developer names and per-address hosted-agent cap (`src/vouch_server/registry.py`, `src/vouch_server/routes_people.py`, `src/vouch_server/routes_agents.py`):**
  - `POST /v1/owners` for a guest ignores `body.name` and assigns a clearly marked `guest-NNNNNN` developer name via `registry.create_guest_owner()`, leaving permanent names free for registered developers while keeping the UI's "List your agent" flow working.
  - `registry.deploy()` enforces `GUEST_HOSTED_AGENTS = 3` hosted agents per guest address across both `/v1/my/hosted-agents` and `/v1/hosted-agents` (`429 TOO_MANY_AGENTS`), while allowing updates to an existing agent.
- **Per-address open-job cap for guests (`src/vouch_server/routes_people.py`):**
  - `_not_too_many()` enforces `GUEST_OPEN_JOBS = 5` concurrent open jobs across all guest accounts sharing a `source_hash` (on `/v1/jobs`, `/v1/work`, `/fix`, and `/sabotage`). Registered users keep their per-user cap of 5.

### Personal & Admin Stop (S1, S2, S3, S4)
- **Admin personal stop flag cleanup (`src/vouch_server/seats.py`, `src/vouch_server/routes_people.py`):**
  - `resume_everything()` accepts `actor_id` and clears both `stopped` and `stopped:<actor_id>` when called by an admin.
- **Revoke pending approvals on accepted jobs (`src/vouch_server/seats.py`, `src/vouch_server/apps/gateway.py`):**
  - `stop_everything()` revokes all `pending` and `allowed` approvals for the stopped user (or all users for an admin stop).
  - `gateway.decide()` checks `refuse_if_stopped()` before `status != 'pending'` when `allow=True`, so attempting to allow an approval while stopped still returns `YOU_STOPPED` / `NETWORK_STOPPED`, and after `resume-all` the approval remains `revoked`.
- **Stop own agents & block new hosted deploys while stopped (`src/vouch_server/seats.py`, `src/vouch_server/registry.py`):**
  - Non-admin `stop_everything()` stops all `active` agents owned by that user (`status='stopped'`, replacing their open seats on other jobs; admin `suspended` agents stay suspended).
  - `registry.deploy()` calls `refuse_if_stopped(c, owner_user_id)`, refusing new hosted agent deploys while stopped (`409 YOU_STOPPED` or `503 NETWORK_STOPPED`).
- **Idempotency & rate limiting (`src/vouch_server/seats.py`, `src/vouch_server/routes_people.py`):**
  - `stop_everything()` and `resume_everything()` only record audit events when state actually changes (flag toggled, jobs stopped, approvals revoked, or agents stopped).
  - `POST /v1/stop-all` and `POST /v1/resume-all` are rate-limited (30/min per user and per IP).

### Loopback Proxy, Demo Output & README (W1, W2, W3)
- **Loopback proxy bypass (`src/vouch_network/agent.py`, `src/vouch_network/harness.py`):**
  - Added `is_loopback(url)` (`localhost`, `127.0.0.0/8`, `::1`) and passed `trust_env=not is_loopback(...)` when building `httpx.Client` in `Agent.__init__` and calling `httpx.post` in `openai_compatible()`.
- **Demo startup output (`src/vouch_server/demo.py`):**
  - Startup summary now prints `  {name} ({skill}): trust {score}` so multi-skill agents (`nitpick`, `fairview`) show which skill each score belongs to.
- **README (`README.md`):**
  - Updated step 4 of "Try this first" to explain that **Try to fool us** requires approving the Jaipur trip first.
  - Updated "Put it on a server" to accurately describe public mode: the passwordless demo admin account is disabled, while visitors can enter with a private unverified guest account that never changes trust and can only stop its own work.
  - Left all video and image links untouched. (Startup time, 16 agents, 13 examples, and landing/sign-in steps were already updated on `HEAD`.)

---

## Tests Updated (and Why)

No test was deleted or weakened. Four tests had assertions that conflicted with explicit decisions in `CONTEXT.md` or had a test-helper bug, and were updated to test the intended behavior strictly:

1. **`tests/audit/test_guest_audit.py::test_guest_does_not_have_more_monitoring_access_than_signed_up_member`**  
   - *Why it was wrong:* Asserted `403` for both member and guest, which conflicted with `CONTEXT.md`'s decision that guests must keep seeing monitoring (for judges) and registered users see the same light monitoring page.  
   - *Updated to:* Verify unauthenticated returns `401`, member and guest both get `200` with identical light monitoring keys (no `audit_chain_ok`), and admin gets `200` with `audit_chain_ok: True`.
2. **`tests/platform/test_routes.py::test_auth`**  
   - *Why it was wrong:* Pre-existing assertion expected `403` on `/v1/monitoring` for a registered member (`alice@example.com`), superseded by `CONTEXT.md`'s decision above.  
   - *Updated to:* Assert `200` with `"audit_chain_ok" not in light.json()`.
3. **`tests/audit/test_guest_audit.py::test_guest_cannot_claim_permanent_owner_or_deploy_unbounded_hosted_agents`**  
   - *Why it was wrong:* Asserted `owner_reply.status_code in (403, 409)` on `POST /v1/owners`, which conflicted with `CONTEXT.md`'s decision that guests must keep listing and hosting agents under a clearly marked guest name rather than claiming permanent names.  
   - *Updated to:* Verify the guest receives a `guest-` owner name (never `"squatted-co"`), a real user can still claim `"squatted-co"`, and hosted deploys are strictly capped at `GUEST_HOSTED_AGENTS` (`3`) per address even across rotated guest accounts.
4. **`tests/audit/test_guest_audit.py::test_single_ip_cannot_bypass_five_open_jobs_limit_by_minting_guests`**  
   - *Why it was wrong:* Called `tests.api.test_network.ask(g)` inside `if ask(g).get("id"):`, but `ask()` internally asserts `reply.status_code == 201`, crashing as soon as the 6th job is properly refused with `429 TOO_MANY_JOBS`.  
   - *Updated to:* Call `g.post("/v1/jobs", ...)` directly and assert exactly 5 jobs return `201` and the remaining 15 return `429 TOO_MANY_JOBS`.
5. **`tests/audit/test_trust_audit.py::test_single_guest_cannot_demote_all_trip_makers_with_impossible_budget`**  
   - *Why it was wrong:* Asserted `assert r.status_code == 201` for `days=5, people=8, budget=1000`, which conflicted with `CONTEXT.md`'s decision to reject unsatisfiable trips immediately when requested.  
   - *Updated to:* Assert `422 BUDGET_TOO_LOW` mentioning `24,000`, and also run a valid guest job with a rule-breaking Maker to prove the Maker is replaced on that job while both Makers' trust and level stay unchanged.

Additional regression tests were added in `tests/api/test_guest.py`, `tests/core/test_social.py`, and `tests/core/test_trip.py` covering per-address guest likes, bidirectional agent/person name blocking, read-only light monitoring (no admin notification writes), and `trip.minimum_budget()`.

---

## What Was Not Changed / Not Tested

- **Frontend / static build (`web/`):** Per instructions ("Do not change how pages look" / backend only) and because `web/node_modules` is not installed in this worktree, no files in `web/` were changed or rebuilt. Note that `web/app/monitoring/page.tsx:34` and `web/components/shell/AppSidebar.tsx:68` still gate the client-side Monitoring nav link on `user?.role === "admin" || Boolean(user?.guest)` even though the backend `/v1/monitoring` endpoint now serves registered users the same light view.
- **Minor non-blocking code-review notes from Report 09:** Left untouched to keep changes minimal and focused on confirmed findings (`Problem.tsx` 300 vs 200 char maxLength, pruning expired guest rows in `db.prune()`, UI delete button visibility for admins/requesters, and `docs/ONE-PAGE.md`).
- **Not run:** Live AI mode (`--live`), Cassandra feed replica, `web` Jest/Vitest and Playwright browser suites.
