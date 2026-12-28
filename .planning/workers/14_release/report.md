# 14 Release Integration Report

Joined `audit-fixes`, `memory`, and `trusted` onto branch `release` in the required order (one merge commit each, never pushed), resolved every merge conflict while keeping the intent of both sides, fixed cross-branch semantic interactions that git cannot detect, added integration tests for each invariant, verified the full suite, static checks, attacks, and recorded `vouch demo` startup on port 8026, and updated `AGENTS.md`.

---

## 1. Merge Order & Conflict Resolutions

All three branches were merged with `--no-ff` onto `release` (base `97e5b42`), producing one merge commit each:

1. **`audit-fixes` (`4be3f71` -> merge commit `4f9ed53`)**: Clean merge, 0 conflicts.
2. **`memory` (`f009380` -> merge commit `48a59ab`)**: 3 conflicts.
3. **`trusted` (`1131fdb` -> merge commit `02ad3fc`)**: 9 conflicts.

No conflicts occurred in `uv.lock`, `web/package-lock.json`, or `web/out/` (none of the three branches touched them). `web/out/` was left untouched and not rebuilt; no frontend page, component, or style was edited.

### Conflict table

| Merge | File | What conflicted | Resolution chosen |
|---|---|---|---|
| `memory` | `src/vouch_network/harness.py` | `audit-fixes` added `from .agent import is_loopback` (loopback proxy bypass); `memory` added `from .memory import ...` on the same import line. | Kept **both** imports. |
| `memory` | `src/vouch_server/migrations.py` | Both branches appended a migration (`_guest_limits` vs `_memory`) and updated `MIGRATIONS`. | Kept **both** in merge order: `(..., _google, _guest_limits, _memory)`. |
| `memory` | `src/vouch_server/settings.py` | `SERVER_OPTIONS` tail (`VOUCH_MEMORY_MODEL_MANAGER`, `VOUCH_MEMORY_REFLECT_SECONDS`). | Kept all existing options plus both memory options. |
| `trusted` | `src/vouch_server/app.py` | Top-level module imports and `app.include_router(...)` loop (`routes_memory` vs `routes_billing`, `prepared`, `schedules`). | Kept **both** `routes_memory` and `routes_billing`/`prepared`/`schedules`, and included all routers. |
| `trusted` | `src/vouch_server/identity.py` | `audit-fixes` added `_names_clash` + `check_agent_name`; `trusted` added `is_vouch_lookalike` at the same position. | Kept **all** three functions (`_names_clash`, `check_agent_name`, `is_vouch_lookalike`); `check_public_name` uses both `is_vouch_lookalike` and `_names_clash`. |
| `trusted` | `src/vouch_server/jobs.py` | In `jobs.create()`: `audit-fixes` added `trip.minimum_budget()` validation; `trusted` added `billing.lookup_idempotency()`. | Kept **both**: idempotency lookup returns any existing job first, then infeasible trip budgets are rejected (`422 BUDGET_TOO_LOW`) before creating a job or holding credits. |
| `trusted` | `src/vouch_server/migrations.py` | `HEAD` had `(_guest_limits, _memory)`; `trusted` appended `_vouch_trusted`. | Kept **all three** in merge order, each once: `(..., _google, _guest_limits, _memory, _vouch_trusted)`. |
| `trusted` | `src/vouch_server/platform/accounts.py` | In `accounts.guest()`: `audit-fixes` inserted into `guest_sources`; `trusted` called `billing.ensure_guest_trial()`. | Kept **both** in the guest-creation transaction so guests get the automatic Pro trial (100 credits) AND remain tracked by `source_hash` for per-address limits. |
| `trusted` | `src/vouch_server/registry.py` | In `create_owner()`: `audit-fixes` passed `user_id=user_id` into `identity.check_owner_name()`; `trusted` replaced the Vouch name check with `identity.is_vouch_lookalike(name)`. | Kept **both**: `identity.check_owner_name(c, name, user_id=user_id)` and `identity.is_vouch_lookalike(name)`. |
| `trusted` | `src/vouch_server/routes_people.py` | Imports and `_not_too_many` calls in `new_job` / `new_work` (`audit-fixes` passed `(c, user, source)` for per-address guest caps; `trusted` passed `(c, user.id)` and added `idempotency_key`, `tier`, `use_apps`, `VOUCH_EXAMPLES`). | Kept **both**: preserved `_not_too_many(c, user, source)` per-address guest limit alongside `billing.lookup_idempotency()`, `tier`, `use_apps`, and `VOUCH_EXAMPLES`. |
| `trusted` | `src/vouch_server/settings.py` | `SERVER_OPTIONS` tail (`VOUCH_MEMORY_*` vs `STRIPE_*`). | Kept **both** memory and Stripe test-mode option names. |
| `trusted` | `web/lib/types.ts` | Appended TypeScript API contract interfaces for memory vs prepared actions/billing/schedules. | Kept **both** interface blocks. |

---

## 2. Cross-Branch Fixes (What Git Could Not See)

After the merges, six semantic cross-branch issues were found and fixed at their root:

1. **Legacy demo `vouch/*` agents excluded from `tier="network"` (`src/vouch_server/settings.py`, `src/vouch_server/matcher.py`):**
   - *Cause:* `trusted`'s `matcher._excluded` excluded every agent with `owner_user == SYSTEM_USER` when `tier == "network"`. Because `vouch/wayfinder`, `vouch/clausewise`, and `vouch/atlas` are also owned by `SYSTEM_USER`, default guest/user requests in shipped replay mode failed to hire them (`test_single_guest_cannot_demote_agents_via_shipped_replay_examples` hit `MissingRecording` after hiring `clearmark-ip/claimchart` instead of `vouch/clausewise`). Conversely, `tier == "vouch"` could have picked `vouch/atlas` instead of the Pro tool-using agents.
   - *Fix:* Defined `VOUCH_PRO_AGENTS = frozenset({"vouch/assistant", "vouch/concierge", "vouch/scheduler"})` in `settings.py` and gated `tier == "network"` / `tier == "vouch"` on `owner_user == SYSTEM_USER and name in VOUCH_PRO_AGENTS`. Public `vouch_agent` / `by_vouch` flags remain strictly derived from `owner_user == SYSTEM_USER`.
2. **Unverified / guest work mutated agent memory (`src/vouch_server/platform/memory.py`):**
   - *Cause:* `memory.record_episodes()`, `_plan_candidates()`, and `recall_for_seat()` did not check `users.verified = 1`, allowing anonymous guests or unverified sign-ups to write `memory_episodes`, `memory_items` (`agent` and `person`), Qdrant points, and `memory_recalls` (`last_recall`).
   - *Fix:* Joined `users` and required `u.verified = 1` in `record_episodes()` and `_plan_candidates()`, and skipped `memory_recalls` persistence and person-scoped recall for unverified requesters in `recall_for_seat()`.
3. **Guests with Pro trial could bypass `GUEST_OPEN_JOBS` and schedule caps via `/v1/schedules` (`src/vouch_server/seats.py`, `src/vouch_server/schedules.py`, `src/vouch_server/routes_billing.py`, `src/vouch_server/routes_people.py`):**
   - *Cause:* Because guests automatically receive Pro trial access, they can create and run scheduled tasks. `schedules._trigger()` called `jobs.create()` directly without checking the per-address `GUEST_OPEN_JOBS` limit, and `schedules.create()` counted active schedules per user rather than per guest address.
   - *Fix:* Extracted `seats.check_open_job_limit(c, user_id, source_hash="")`, shared it across `routes_people._not_too_many`, `schedules.run_now`, and `schedules._trigger`/`run_due` (without permanently pausing schedules on temporary `TOO_MANY_JOBS`), and enforced per-address `MAX_ACTIVE_SCHEDULES` for guests in `schedules.create`.
4. **`stop-everything` left prepared orders on accepted jobs and scheduled tasks active (`src/vouch_server/seats.py`, `src/vouch_server/prepared.py`, `src/vouch_server/schedules.py`):**
   - *Cause:* `seats.stop_everything()` cancelled only open jobs (and their prepared actions via `end()`), leaving `state='prepared'` actions on already-accepted jobs and `scheduled_tasks` active after Stop/Resume. In addition, `prepared.approve_and_place()` checked `row["state"] != "prepared"` before `refuse_if_stopped()`.
   - *Fix:* Added `prepared.cancel_for_stop()` and `schedules.cancel_for_stop()` and called both from `seats.stop_everything()` (with audit-log events and idempotency preserved). Moved `refuse_if_stopped()` ahead of state checks in `prepared.approve_and_place()` so attempts while stopped return `YOU_STOPPED`/`NETWORK_STOPPED` and post-resume attempts on pre-stop prepared actions return `PREPARED_ACTION_CLOSED`.
5. **Account deletion blocked by `credit_ledger_no_delete` trigger (`src/vouch_server/migrations.py`, `src/vouch_server/platform/accounts.py`, `src/vouch_server/platform/routes.py`):**
   - *Cause:* `_vouch_trusted` defined `credit_ledger.user_id REFERENCES users(id) ON DELETE CASCADE` together with an unconditional `BEFORE DELETE ON credit_ledger` trigger (`credit_ledger_no_delete`), causing SQLite to abort `DELETE FROM users` with `IntegrityError: credit_ledger is append-only` for any user with credits (including every guest). Furthermore, users who had run jobs (required for `prepared_actions`) could not delete their accounts without breaking `jobs.requester_id` (`ON DELETE RESTRICT`) / `events.job_id` hash-chain integrity.
   - *Fix:* Appended one self-contained migration `_account_delete_cascade` to `MIGRATIONS` recreating `credit_ledger_no_delete` with `WHEN EXISTS (SELECT 1 FROM users WHERE id = OLD.user_id)` — direct `DELETE FROM credit_ledger` remains blocked (`IntegrityError: credit_ledger is append-only`), while cascading deletes from `DELETE FROM users` succeed. Added `accounts.delete_user_in_tx()` / `accounts.delete_account()` and `DELETE /v1/auth/me` (cookie + Origin checked; refuses `SYSTEM_USER` and `demo@example.com`), which stops open work, clears person memory/recalls, reassigns historical jobs to an unverified `u_deleted` sentinel to keep `events` hash-chained and foreign keys valid, suspends/detaches owned developers, and deletes the `users` row (cascading `memory_items`, `memory_recalls`, `credit_ledger`, `billing_accounts`, `checkout_sessions`, `billing_idempotency`, `prepared_actions`, `scheduled_tasks`, `sessions`, and `guest_sources`).
6. **Pre-existing `busy_timeout` test mismatch from `main` (`tests/core/test_database.py`):**
   - *Cause:* Commit `86c61a5` on `main` raised `PRAGMA busy_timeout` in `src/vouch_server/db.py` from `3000` to `15000` without updating line 128 of `tests/core/test_database.py`.
   - *Fix:* Updated `test_empty_database_and_settings` to assert `== 15000`.

### New integration tests added (`tests/api/test_release_integration.py`)
1. `test_guest_gets_pro_trial_and_obeys_all_guest_limits`
2. `test_unverified_work_never_changes_trust_rankings_evaluations_or_memory`
3. `test_stop_everything_cancels_prepared_orders_and_schedules`
4. `test_account_deletion_clears_memory_credits_and_prepared_orders`
5. `test_nobody_but_the_person_can_approve_prepared_order` (covers unauthenticated, bad Origin, stranger, admin, agent owner, owner bearer token, signed agent, and forbidden `apps/propose` actions)
6. `test_existing_pre_merge_database_upgrades_cleanly` (upgrades a v6 `_google` database on disk through `_guest_limits`, `_memory`, `_vouch_trusted`, and `_account_delete_cascade`)

### `AGENTS.md` updated
Replaced `"Never add a way for an agent to pay, order, book, send messages or delete."` with `"An agent may only prepare an order or booking. It is placed, in the sandbox, by the person's approval. No agent can pay, send messages or delete."`.

---

## 3. Verification & Real Results

Environment created cleanly in this worktree with `uv sync --all-extras` (own `.venv`, 50 packages installed, Python 3.12.12). Port `8016` was not touched.

| Check | Command | Real Result |
|---|---|---|
| Type check | `.venv/bin/mypy src` | `Success: no issues found in 89 source files` |
| Lint (project Python) | `.venv/bin/ruff check src tests agents attacks examples` | `All checks passed!` |
| Format (project Python) | `.venv/bin/ruff format --check src tests agents attacks examples` | `177 files already formatted` |
| Pytest shard 1 (`audit` + `api`) | `.venv/bin/pytest tests/audit/ tests/api/ -v --tb=short` | `121 passed` (37.30s) |
| Pytest shard 2 (`core`) | `.venv/bin/pytest tests/core/ -v --tb=short` | `186 passed, 1 skipped` (3.93s; skipped = optional Cassandra test) |
| Pytest shard 3 (`attacks`, `demo`, `host`) | `.venv/bin/pytest tests/attacks/ tests/demo/ tests/host/ -v --tb=short` | `61 passed` (31.92s) |
| Pytest shard 4 (`models`, `platform`, `frozen`, `harness`) | `.venv/bin/pytest tests/models/ tests/platform/ tests/test_frozen.py tests/test_harness.py -v --tb=short` | `125 passed` (4.78s) |
| Total pytest coverage | Verified via `pytest --collect-only -q` (`50 files, 494 tests`) | **493 passed, 1 skipped, 0 failed** |
| Attack 1 (CLI) | `.venv/bin/python -m attacks.impersonation` | `PASSED` — `north-loop/nitpick` **82 -> 82** |
| Attack 2 (CLI) | `.venv/bin/python -m attacks.fake_reviews` | `PASSED` — `glow-co/worker` **74 -> 74** |
| Attack 3 (CLI) | `.venv/bin/python -m attacks.bad_work` | `PASSED` — `quick-co/worker` **93 -> 66**, `loud-co/worker` **93 -> 53**, `rush-co/worker` **93 -> 73** (caught 25% / 59% / 78% at 1 / 3 / 5 jobs) |
| Recorded `vouch demo` (no API key, port 8026) | `.venv/bin/vouch demo --fresh --port 8026` (with `OPENROUTER_API_KEY` unset) | Ready in **23.81s**; `13 pieces of work are checked: 11 approved, 2 refused`; `/readyz` 200; `/v1/meta` `mode=replay`, `examples=13`, `vouch_examples=4`; HTTP `/v1/attacks/{impersonation,fake_reviews,bad_work}` all `passed=True` with exact README numbers (`82->82`, `74->74`, `93->66/53/73`) |
| Frozen files check | `git diff --stat 97e5b42 -- recordings/ src/vouch_llm/ src/vouch_host/ src/vouch_server/jobtypes/ web/out/ uv.lock web/package-lock.json` | Zero changes to `recordings/`, `web/out/`, `uv.lock`, `web/package-lock.json`, `planner.py`, `writer.py`, `review.py`, `replay.py`, or the 13 frozen `EXAMPLES`; `tests/test_frozen.py` passed |

> **Note on unscoped `ruff check .`:** Pre-existing launch-video audio script `brag-output/composition/audio.py` (outside the backend package) reports 65 lint errors if `ruff` is invoked without paths. It was left untouched, matching previous worker reports.

---

## 4. What Was Not Verified

- **Live AI mode (`--live` / `--record`)**: No OpenRouter API calls were made (no key required or used; live mode wire payloads were tested via mocked transport in unit tests).
- **Live external services**: No external Qdrant, Redis, Cassandra, Langfuse, Sentry, Google OAuth, or Stripe servers were contacted (`tests/core/test_feed_store.py`'s Cassandra test remained skipped; Qdrant was tested with its local `:memory:` engine and Stripe/Google/Sentry with offline mocks).
- **Frontend build / TypeScript / browser E2E (`web/`)**: Per instructions, `web/out/` was not rebuilt and no UI pages, components, or styles were changed; `tsc`, Vitest, and Playwright browser checks were not run because `web/node_modules` is not installed in this backend worktree.
- **Push**: Nothing was pushed to any remote (`Do not push`).
