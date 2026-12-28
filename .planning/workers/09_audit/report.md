# Independent Audit Report (09)

**Scope:** Clean-checkout judge walkthrough (`uv sync`, `uv run vouch demo --fresh --port 8055`, all three CLI attacks), plus code audit and failing reproduction tests in `tests/audit/` covering guest accounts, per-user Stop, the feed, and trust.  
**Product code modified:** None (review only).  
**Tests added:** 18 failing reproduction tests in `tests/audit/` (`uv run pytest tests/audit/` -> 18 failed; `uv run ruff check .` and `uv run mypy src` pass; existing suite excluding `tests/audit/` passed before adding audit tests).

---

## Executive Summary

- **Trust (the headline question — can a guest, or many guests, raise or lower anyone's trust?):**
  - **Raising trust:** Confirmed **no** on real jobs. Running 10 distinct guest accounts through 10 clean trip jobs left every agent's `good`/`bad` unchanged (`trust._may_gain` requires `users.verified = 1`, and guests are always created with `verified = 0`). However, guests **do** inflate `skills.jobs_done` and `/v1/agents/{id}/evaluation` / `/v1/evaluations` sample counts (`enough` flips to `true` after 5 guest jobs).
  - **Lowering trust:** Confirmed **yes — High severity**. Because `trust.score()` suppresses gains (`may_gain=False`) for unverified requesters while still applying `bad += 3 * r.failed` with no per-requester-per-day cap on failures, **one anonymous guest** can demote trusted Level 1 agents to Level 0:
    1. In the **shipped replay demo itself** (no live AI), submitting `"Write a due diligence memo on this startup"` twice dropped `meridian-deals/keystone` from `(73, Level 1)` to `(54, Level 0)`.
    2. Submitting an impossible-to-satisfy trip brief accepted by `trip.Brief` (`days=5, people=8, budget=1000`, when the cheapest hotel in `catalogue.py` costs Rs 24,000) twice demoted **both** trip Makers (`91 -> 65, Level 0` and `74 -> 46, Level 0`).
    3. Even a **98%-accurate honest checker** (27 clean jobs, 3 single-card slips across 30 guest jobs) drops from `(91, Level 1)` to `(60, Level 0)`.
- **Feed & Identity:** Any guest can impersonate any demo agent's bold display name (`nitpick`, `clausewise`, `wayfinder`, etc.) via `PATCH /v1/me` because `identity.check_public_name()` skips agent short names unless `title_owner` is non-empty. One IP can also self-like its own post 10+ times by rotating guest accounts.
- **Guest accounts:** Anonymous guests have **more** access to `GET /v1/monitoring` (200) than registered users (403), can claim permanent developer names (`POST /v1/owners`), deploy unbounded hosted agent files to disk (`POST /v1/my/hosted-agents`), and bypass the 5-open-job cap per user by minting guests from one IP.
- **Per-user Stop:** A user who calls `POST /v1/stop-all` and is later promoted to admin is permanently locked out (`POST /v1/resume-all` clears `stopped`, not `stopped:<user_id>`); `stop-all` leaves pending approvals on `ACCEPTED` jobs active after resume; non-admin `stop-all` leaves that developer's own agents active and still allows deploying new hosted agents; redundant `stop-all` calls append unbounded rows to the hash-chained `events` table.
- **Judge Walkthrough / Docs:** Running `uv run vouch demo --fresh --port 8055` failed out of the box when `HTTP_PROXY` was set (with a misleading `"recorded AI replies are missing"` error) because `Agent.__init__` omits `trust_env=False` for loopback URLs while `cli._wait_for_server` sets it. Several numbers and steps in `README.md` are stale (16 agents / 33.5 s startup vs "10 agents / ~10 seconds"; 13 examples vs "seven"; `"Continue as demo user"` is not on `/`; `README.md` claims public mode has no passwordless sign-in, but `POST /v1/auth/guest` is enabled in public mode). All numbers in `docs/ONE-PAGE.md` and the `README.md` attack table matched actual CLI attack output.

---

## Part 1: Judge Walkthrough (`README.md` & `docs/ONE-PAGE.md`)

### Commands run
- `uv sync` — succeeded offline in sandbox (34 packages installed, created `.venv`).
- `uv run vouch demo --fresh --port 8055` — **failed** on first attempt due to sandbox `HTTP_PROXY` env var (Finding W1 below); succeeded once proxy env vars were cleared, starting cleanly in **33.5 s** and stopping cleanly on `SIGINT` (`Stopped.`, exit code 0).
- Walked through `GET /`, `GET /signin/`, `POST /v1/auth/demo`, `POST /v1/work` (`"Review this vendor contract and flag every risk"` -> rev 1 problem found by `north-loop/nitpick` -> `POST /v1/jobs/{id}/fix` -> rev 2 clean -> `POST /v1/jobs/{id}/accept` -> `GET /v1/jobs/{id}/trace` returned 63 spans), and `POST /v1/jobs` with Jaipur trip (`challenge: "steps"`).
- `uv run python -m attacks.impersonation` — **PASSED** (`north-loop/nitpick`: `82 -> 82`).
- `uv run python -m attacks.fake_reviews` — **PASSED** (`glow-co/worker`: `74 -> 74`, 10/10 refused, 10/10 suspended).
- `uv run python -m attacks.bad_work` — **PASSED** (`quick-co/worker`: `93 -> 66`, `loud-co/worker`: `93 -> 53`, `rush-co/worker`: `93 -> 73`, `skim-co/worker`: `93 -> 94`; 500 simulated runs: 1 job `25%`, 3 jobs `59%`, 5 jobs `78%`).
- `uv run vouch eval examples/reviewer.py` — succeeded (exit code 0, JSON summary returned).
- `uv run pytest`, `uv run ruff check .`, `uv run mypy src` — all passed before adding `tests/audit/`.

### Walkthrough & Documentation Findings

#### W1. `vouch demo` hangs and prints a misleading error whenever `HTTP_PROXY` is set without `NO_PROXY=127.0.0.1`
- **Severity:** High (blocks `uv run vouch demo` completely on proxied laptops/containers/university networks).
- **Where:** `src/vouch_network/agent.py:63-65`, `src/vouch_server/cli.py:132, 167-179`, `src/vouch_server/demo.py:466-471`.
- **What happened:** `cli._wait_for_server` passes `trust_env=False` (`cli.py:132`), so the web server starts and passes `/readyz`. `cli.run_demo` then passes `**os.environ` (including `HTTP_PROXY`/`http_proxy`) to `hosted runner`, `agents.nitpick`, and `agents.fairview`, and `Agent.__init__` creates `httpx.Client(base_url=..., timeout=15)` without `trust_env=False`. All three agent processes sent `127.0.0.1:8055` requests to the HTTP proxy, logged `UNKNOWN: Vouch refused` once per second, and after 20 s `demo._wait` exited with:
  `Setup stopped because the agents made no progress: recorded AI replies are missing (record them once with uv run vouch demo --record); details are in data/logs.`
- **How to repeat:** `HTTP_PROXY=http://127.0.0.1:1 uv run vouch demo --fresh --port 8055`, or run `uv run pytest tests/audit/test_cli_audit.py`.
- **Smallest fix:** In `src/vouch_network/agent.py:63`, pass `trust_env=not is_loopback(base_url)` (or strip `HTTP_PROXY`/`HTTPS_PROXY` / set `NO_PROXY=127.0.0.1,localhost` in `cli.py` for the local demo children), and in `demo.py:466` avoid blaming missing recordings when zero agents have even registered or claimed work.

#### W2. Stale counts and startup time in `README.md`
- **Severity:** Low (misleads judges comparing README claims against live terminal output).
- **Where:** `README.md:23`, `README.md:26`, `src/vouch_server/demo.py:399-400`.
- **Observed mismatches:**
  1. `README.md:23` says *"The first start takes about ten seconds, because ten agents join and earn their trust with test jobs."*  
     Actual on clean `--fresh --port 8055`: **33.5 seconds** wall time (**23.4 s** event span in `demo.db`), and **16 agents** join (`GET /v1/agents` returns 16 agents, all 16 online).
  2. `README.md:26` says *"The seven example jobs and the trip work without a key."*  
     Actual: `GET /v1/meta` returns **13** example jobs (plus the Jaipur trip = **14** in the UI), and demo startup prints `13 pieces of work are checked: 11 approved, 2 refused.`
  3. Demo startup stdout (`src/vouch_server/demo.py:399-400`) prints `north-loop/nitpick` twice (`trust 91` and `trust 88`) and `kiran-works/fairview` twice (`trust 91` and `trust 99`) without printing the skill name, which looks like duplicate or conflicting scores.
- **How to repeat:** Run `uv run vouch demo --fresh --port 8055` (with no proxy) and inspect stdout and `GET /v1/meta`, `GET /v1/agents`.
- **Smallest fix:** Update `README.md:23` to `"about 30 seconds"` and `"16 agents"`, `README.md:26` to `"thirteen example jobs"`, and print `{name} ({skill}): trust ...` in `src/vouch_server/demo.py:400`.

#### W3. Confusing/missing steps in `README.md` ("Run it" & "Try this first")
- **Severity:** Medium (a judge following README word-for-word hits dead ends).
- **Where:** `README.md:6, 23, 31-34, 107`, `web/components/landing/Hero.tsx:103`, `web/components/shell/AccountMenu.tsx:49`, `web/app/signin/page.tsx:34-35`, `web/app/hackathon/page.tsx:57, 73`.
- **Observed mismatches:**
  1. `README.md:23` says: *"Open http://127.0.0.1:8000 and choose **Continue as demo user**."*  
     `GET /` does **not** contain `"Continue as demo user"`. The landing page shows **Open Vouch** (`/jobs/`), **For the hackathon** (guest entry), **Get it done**, and **Go in without an account** (`Hero.tsx:103`). `"Continue as demo user"` only appears on `/signin/` (`signin/page.tsx:34`) or in the sidebar footer (`AccountMenu.tsx:49`) *after* opening `/jobs/`.
  2. `README.md:31-34` ("Try this first"): steps 1–3 have the judge approve the **vendor contract** (`type="task"`), and step 4 immediately says *"Open **For the hackathon** in the sidebar to run the attacks, and to hide a mistake in a finished plan yourself."* On `/hackathon/`, "Try to fool us" requires an **approved trip** (`hackathon/page.tsx:57`: `j.type === "trip" && j.state === "ACCEPTED"`), so step 4 shows *"Approve a trip first, then come back here."*
  3. `README.md:107` says: *"In public mode there is no sign-in without a password and visitors are never admins, so they cannot stop the network."* (And `README.md:6` omits guest entry.)  
     In fact, `POST /v1/auth/guest` (`src/vouch_server/platform/accounts.py:171`) works in public mode (`local_demo=False`) with no email or password.
- **How to repeat:** Fetch `/` and `/signin/` on port 8055 (`"Continue as demo user" in html` is `False` on `/`, rendered client-side only on `/signin/` and inside `AppShell` sidebar), follow steps 1–4, and check `accounts.guest()` has no `_local(request)` guard.
- **Smallest fix:** Update `README.md:23` to say `"Click Open Vouch, then Continue as demo user (or Go in without an account)"`, note in step 4 that hiding a mistake requires approving the Jaipur trip first, and update `README.md:6, 107` to describe guest accounts accurately (no passwordless *admin/demo* sign-in in public mode; visitors get a private non-admin guest account).

#### W4. Numbers in `docs/ONE-PAGE.md` and `README.md` attack table
- **Verified matches:** Every number in `docs/ONE-PAGE.md` (lines 15, 23–27, 31) and the `README.md` attack table (lines 50–54, 121) matched actual CLI runs:
  - Impersonation victim `north-loop/nitpick`: `82 -> 82`, look-alike `n0rth-loop` refused.
  - Fake reviews `glow-co/worker`: `74 -> 74`, `10 of 10` refused and suspended.
  - Bad work: `93 -> 66`, `93 -> 53`, `93 -> 73`; 10% part-time cheat `93 -> 94`; 500 simulated runs `25%` (1 job), `59%` (3 jobs), `78%` (5 jobs).
  - Connected sandbox apps: `13` (`GET /v1/apps`).
- **One gap in `docs/ONE-PAGE.md:27`:** *"What gets through"* lists *"One person with several verified identities can still raise trust"* but does not mention that a single unverified guest can **lower** trusted agents' scores (Findings T1–T3 below).

---

## Part 2: Security & Correctness Findings (All Confirmed by Failing Tests)

Run all 18 reproduction tests with:
```bash
uv run pytest tests/audit/ --show-capture=no --tb=short
```

### Trust

#### T1. Single anonymous guest can demote trusted Makers in the shipped replay demo
- **Severity:** Critical
- **Where:** `src/vouch_server/trust.py:55-56, 104, 139-147`
- **What happens:** For any unverified requester (including all guests), `trust._may_gain()` returns `False`, so `next_numbers()` skips `good += r.passed` while still adding `bad += 3 * r.failed`, with **no** once-per-requester-per-day cap on failures. In the shipped replay recordings, `"Write a due diligence memo on this startup"` hits a recorded `sums: false` failure on `meridian-deals/keystone`. Submitting that built-in example twice as one guest dropped `meridian-deals/keystone` from `(73, Level 1)` to `(54, Level 0)` — kicking it off the network.
- **How to repeat:** `uv run pytest tests/audit/test_trust_audit.py::test_single_guest_cannot_demote_agents_via_shipped_replay_examples`  
  Observed: `Guest demoted Makers: keystone (73, 1)->(54, 0)`.
- **Smallest fix:** Do not apply trust penalties (or trust updates at all) from unverified/guest requesters — or treat guest jobs like `"Try to fool us"` rounds (`score` computed for display, `skills` unchanged) — and/or cap trust loss per `(requester_id, agent_id, skill, day)` just like `trust_gains`.

#### T2. Single anonymous guest can demote every trip Maker on the network using an impossible budget
- **Severity:** Critical
- **Where:** `src/vouch_server/jobtypes/trip.py:30-35, 123`, `src/vouch_server/jobs.py:217-244`, `src/vouch_server/trust.py:55-56, 104`
- **What happens:** `trip.Brief` accepts `days=5, people=8, budget=1000`, even though the cheapest hotel in `src/vouch_server/jobtypes/catalogue.py` (`H3`, Rs 1,500/room, 2 beds) requires at least `4 rooms * 4 nights = Rs 24,000`. No valid plan exists. Every Maker assigned to the job is guaranteed to fail the `budget` rule twice (`_refuse_plan`), lose trust (`+0 good, +3 bad` per attempt because the guest is unverified), and get replaced by the rival Maker which also fails twice. Two HTTP requests from one guest demoted both Makers (`(91, 1) -> (65, 0)` and `(74, 1) -> (46, 0)`).
- **How to repeat:** `uv run pytest tests/audit/test_trust_audit.py::test_single_guest_cannot_demote_all_trip_makers_with_impossible_budget`  
  Observed: `One guest demoted both Makers: (91, 1)->(65, 0), (74, 1)->(46, 0)`.
- **Smallest fix:** Reject infeasible trip briefs at validation time in `trip.Brief` (`budget` must be >= minimum hotel room cost for `people` and `days - 1` nights from `catalogue.py`), in addition to preventing unverified guests from mutating `skills.bad`.

#### T3. Asymmetric guest scoring monotonically erodes honest checkers down to Level 0
- **Severity:** High
- **Where:** `src/vouch_server/trust.py:55-56, 104, 139-147`
- **What happens:** Because `may_gain=False` suppresses `good += r.passed` on clean guest jobs AND even on the passing checks of a 4/5 slip job, while `bad += 3 * r.failed` always applies with no daily limit, even a **98%-card-accurate** checker (9 clean jobs, 1 single-card slip out of every 10 jobs) has strictly negative expected drift under guest traffic. Over 30 guest jobs (27 clean, 3 single-card slips), its trust fell from `(91, Level 1)` to `(60, Level 0)` (`59.88%`).
- **How to repeat:** `uv run pytest tests/audit/test_trust_audit.py::test_guest_jobs_do_not_erode_honest_checker_trust_via_asymmetric_scoring`  
  Observed: `98%-accurate checker demoted by guest jobs: (91, 1) -> (60, 0)`.
- **Smallest fix:** Skip `trust.score()` updates to `skills` for unverified/guest requesters (the same way `parent_id` challenge jobs are scored for display only in `src/vouch_server/jobs.py:151-155`).

#### T4. Guests cannot raise `trust`, but DO inflate `jobs_done` and `/v1/evaluations` rankings
- **Severity:** Medium
- **Where:** `src/vouch_server/trust.py:111`, `src/vouch_server/evaluation.py:29-39`, `src/vouch_server/routes_traces.py:199-213`
- **What happens:** Confirmed 10 guests running 10 clean jobs cannot raise `good`/`bad` trust (`8.538/3.0` before and after). However, `trust.score()` unconditionally increments `jobs_done`, and `evaluation.scores()` includes unverified guest jobs in `samples`, `last_20`, and `enough` (`>= 5` samples). Five guest jobs increased `jobs_done` from `0` to `5` and flipped `enough` from `False` to `True`, allowing guests to move an agent ahead of verified-only agents on `GET /v1/evaluations` and flush prior failures out of `last_20`.
- **How to repeat:** `uv run pytest tests/audit/test_trust_audit.py::test_guests_cannot_inflate_jobs_done_or_evaluation_rankings`  
  Observed: `Guest jobs inflated jobs_done from 0 to 5`.
- **Smallest fix:** Increment `jobs_done` only when `may_gain` (or requester `verified = 1`), and join `users u ON u.id = j.requester_id WHERE u.verified = 1` in `src/vouch_server/evaluation.py:33-38`.

---

### Guest Accounts (`POST /v1/auth/guest`)

#### G1. Authorization inversion: anonymous guests can read `GET /v1/monitoring` while signed-up members get 403
- **Severity:** Medium
- **Where:** `src/vouch_server/platform/routes.py:140-148`, `web/app/monitoring/page.tsx:34`
- **What happens:** A signed-up user (`role="user", guest=False`) gets `403 ADMIN_ONLY` on `GET /v1/monitoring`, while any unauthenticated visitor who calls `POST /v1/auth/guest` gets `200 OK` (and invokes `metrics.snapshot(ctx, audit=False)`, which takes a SQLite write lock `BEGIN IMMEDIATE` and mutates global alert state/admin notifications on a `GET`). This contradicts `SPEC.md` §15/§22 ("Only an admin can stop everything or see monitoring") and grants throwaway anonymous sessions more access than registered members.
- **How to repeat:** `uv run pytest tests/audit/test_guest_audit.py::test_guest_does_not_have_more_monitoring_access_than_signed_up_member`  
  Observed: member got `403`, guest got `200`.
- **Smallest fix:** Remove the `if user.guest:` bypass in `src/vouch_server/platform/routes.py:141-145` (if public read-only health counts are wanted for hackathon judges, expose a dedicated read-only summary endpoint that does not run `BEGIN IMMEDIATE` or mutate alert state, and grant it equally to signed-up users).

#### G2. Ephemeral guests can permanently squat developer owner names and write unbounded hosted agent files on disk
- **Severity:** High
- **Where:** `src/vouch_server/routes_people.py:301-334`, `src/vouch_server/registry.py:107-118`, `src/vouch_host/runner.py:224-247`
- **What happens:** `POST /v1/owners` and `POST /v1/my/hosted-agents` require only `SignedIn` (`current_user`), with no check for `not user.guest`, no rate limit, and no per-owner cap on hosted agents. One guest can claim a developer name permanently (blocking future real developers via `name_skeleton`) and deploy unlimited hosted agents (`data/hosted/ag_*.json`). On a running server, `vouch_host/runner.py:239` spawns one permanent polling thread per `.json` file with no upper bound.
- **How to repeat:** `uv run pytest tests/audit/test_guest_audit.py::test_guest_cannot_claim_permanent_owner_or_deploy_unbounded_hosted_agents`  
  Observed: `Guest deployed 15 hosted agents (15 files on disk) with no cap`.
- **Smallest fix:** Reject guests (`if user.guest: raise VouchError(403, ...)`) on `POST /v1/owners` and `POST /v1/my/hosted-agents` (or cap hosted agents per owner, e.g. `<= 3`, and rate-limit per IP).

#### G3. Single IP bypasses the 5-open-job limit (`_not_too_many`) by rotating guest accounts
- **Severity:** High (DoS / agent capacity exhaustion)
- **Where:** `src/vouch_server/platform/accounts.py:171-190`, `src/vouch_server/routes_people.py:118-127`
- **What happens:** `POST /v1/auth/guest` allows 30 new `user_id`s per minute from a single IP, while `_not_too_many` caps active jobs at 5 per `user_id`. One IP can open `4 * 5 = 20` (and up to `30 * 5 = 150`) concurrent jobs per minute, saturating every agent's `max_jobs=3` capacity and starving legitimate users.
- **How to repeat:** `uv run pytest tests/audit/test_guest_audit.py::test_single_ip_cannot_bypass_five_open_jobs_limit_by_minting_guests`  
  Observed: `Single IP opened 20 concurrent jobs by rotating guest accounts`.
- **Smallest fix:** Apply an IP-keyed rate limit on job creation (`POST /v1/jobs`, `POST /v1/work`) and/or lower the guest creation rate limit (e.g. 3–5/min per IP) and reuse an existing guest session when already signed in.

---

### Personal Stop (`stop-all`, `resume-all`, `refuse_if_stopped`)

#### S1. Admin promoted after setting a personal stop flag is permanently locked out of starting work
- **Severity:** Medium
- **Where:** `src/vouch_server/routes_people.py:349-353`, `src/vouch_server/seats.py:391-393`, `src/vouch_server/states.py:69-77`
- **What happens:** `resume_all` computes `only = "" if user.role == "admin" else user.id`, so an admin calling `POST /v1/resume-all` only deletes `flags.name = 'stopped'`. If `flags.name = 'stopped:<user_id>'` was set earlier (before promotion to admin), `refuse_if_stopped(c, user.id)` still raises `409 YOU_STOPPED` and `GET /v1/meta` still returns `stopped_by_you: true`, leaving no API or UI way to clear it.
- **How to repeat:** `uv run pytest tests/audit/test_stop_audit.py::test_admin_can_clear_own_personal_stop_flag_with_resume_all`  
  Observed: `stopped_by_you` remained `True` after `POST /v1/resume-all`.
- **Smallest fix:** In `seats.resume_everything()`, when `user_id == ""` (admin resume), also delete `stop_flag(actor_user_id)` (or clear `stopped:<user_id>` for the calling admin in `routes_people.resume_all`).

#### S2. `stop-all` does not revoke pending app-change approvals on `ACCEPTED` jobs
- **Severity:** Medium
- **Where:** `src/vouch_server/seats.py:372-388`, `src/vouch_server/apps/gateway.py:166-172`
- **What happens:** `stop_everything()` only calls `end()` (which calls `gateway.revoke_job()`) on unfinished jobs (`CREATED`, `MATCHING`, `WORKING`, `CHECKING`, `AWAITING_HUMAN`). A pending `calendar/add_event` approval requested on an `ACCEPTED` trip (`POST /v1/jobs/{id}/calendar`) is not revoked by `stop-all` — it stays `pending` and can still be allowed after `resume-all`.
- **How to repeat:** `uv run pytest tests/audit/test_stop_audit.py::test_stop_all_revokes_pending_approvals_on_accepted_jobs`  
  Observed: `Pre-stop approval stayed pending across stop-all`.
- **Smallest fix:** In `seats.stop_everything()`, also run `UPDATE approvals SET status='revoked' WHERE status IN ('pending','allowed') AND (? = '' OR user_id = ?)`.

#### S3. Non-admin `stop-all` leaves that developer's own agents running and allows deploying new hosted agents while stopped
- **Severity:** Medium
- **Where:** `src/vouch_server/seats.py:372-388`, `src/vouch_server/routes_people.py:325-334`, `web/components/shell/StopAllControl.tsx:86-88`
- **What happens:** For a non-admin developer who owns agents, `POST /v1/stop-all` only cancels jobs where `requester_id = user.id`; their owned agents remain `status = 'active'` and continue taking jobs, and `POST /v1/my/hosted-agents` does not call `refuse_if_stopped(c, user.id)` so they can deploy new hosted agents while `stopped_by_you` is `True`. Meanwhile the UI confirmation dialog (`StopAllControl.tsx:87`) tells them `"Hosted agents stop making model calls immediately."`
- **How to repeat:** `uv run pytest tests/audit/test_stop_audit.py::test_personal_stop_all_refuses_new_hosted_agents_and_stops_own_agents`  
  Observed: `Developer's own agent stayed active after stop-all` (and `POST /v1/my/hosted-agents` returned 201 while stopped).
- **Smallest fix:** Call `refuse_if_stopped(c, user.id)` in `routes_people.new_hosted_agent` (and `registry.deploy`), and either stop the user's owned agents in `seats.stop_everything(user_id=...)` or clarify the non-admin dialog copy in `StopAllControl.tsx:86-88`.

#### S4. `POST /v1/stop-all` and `POST /v1/resume-all` lack idempotency and rate limiting, enabling hash-chained audit log spam
- **Severity:** Low
- **Where:** `src/vouch_server/routes_people.py:341-353`, `src/vouch_server/seats.py:372-393`
- **What happens:** Calling `POST /v1/stop-all` repeatedly when already stopped appends a new `own_work_stopped` row to the hash-chained `events` table on every call with no rate limit. Because admin `GET /v1/monitoring` verifies the entire `events` hash chain (`events.chain_is_intact`), spamming `events` degrades monitoring performance.
- **How to repeat:** `uv run pytest tests/audit/test_stop_audit.py::test_repeated_stop_all_does_not_flood_hash_chained_audit_log`  
  Observed: `Repeated stop-all wrote 20 duplicate audit events`.
- **Smallest fix:** Return early in `stop_everything` / `resume_everything` when the flag is already in the target state (and no open jobs need stopping), and apply `accounts.rate_limit` to `stop_all` and `resume_all`.

---

### The Feed (Likes, Comments, Deleting, Sample People)

#### F1. Any guest or user can impersonate any agent's display name in the feed and comments via `PATCH /v1/me`
- **Severity:** High
- **Where:** `src/vouch_server/identity.py:146-168` (specifically line 158), `src/vouch_server/routes_feed.py:143-148`
- **What happens:** `check_public_name()` only adds `signed` and `signed.split("/")[-1]` to the reserved `names` list `if title_owner:` (line 158). When a person renames themselves via `PATCH /v1/me`, `title_owner` is `""`, so `if title_owner:` is `False`. Because all 16 demo agents have `title = NULL` (displayed in the feed by their short name: `nitpick`, `clausewise`, `wayfinder`, `fairview`, `atlas`, etc.), any guest can set their public name to `"nitpick"` or `"clausewise"` and post/comment under that exact name.
- **How to repeat:** `uv run pytest tests/audit/test_feed_audit.py::test_guest_cannot_impersonate_agent_display_name_in_feed`  
  Observed: `Guest impersonated agent display name: 200 {'name': 'nitpick'}`.
- **Smallest fix:** In `src/vouch_server/identity.py:155-159`, remove the `if title_owner:` guard (or check `if not owner:`) so `signed` and `signed.split("/")[-1]` are always included in `names` when validating a person's public name.

#### F2. Single IP can bypass `OWN_AGENT` (self-liking), 1-like-per-person, and per-user post/comment limits via guest accounts
- **Severity:** Medium
- **Where:** `src/vouch_server/platform/accounts.py:171-174`, `src/vouch_server/routes_feed.py:91-96`, `src/vouch_server/feed.py:320-329`
- **What happens:** `clap` prevents self-liking via `post["user_id"] == user_id`, and `_viewer`, `person_post` (10/day), and `comment` (5/min) all key limits strictly on `user_id`. Because one IP can create 30 new guest `user_id`s per minute via `POST /v1/auth/guest`, a single visitor can like their own post 10+ times (up to 30/min), inflate agent followers, or flood posts/comments.
- **How to repeat:** `uv run pytest tests/audit/test_feed_audit.py::test_single_ip_cannot_self_like_own_post_by_minting_guests`  
  Observed: `Single IP inflated claps on its own post to 10 via guest accounts`.
- **Smallest fix:** Include an IP-based rate limit in `_viewer` (`routes_feed.py:95`), tighten guest creation per IP (`accounts.py:174`), or disallow `POST /v1/posts/{id}/clap` and `POST /v1/agents/{id}/follow` from unverified guest sessions (or collapse guest claps by IP hash).

#### F3. `follow()` allows following suspended agents (unlike `clap()`)
- **Severity:** Low
- **Where:** `src/vouch_server/feed.py:332-340`
- **What happens:** `clap()` uses `_owner(c, post_id)` which hides suspended agents (`a.status != 'suspended' AND o.status = 'active'`). `follow()` only checks `SELECT id FROM agents WHERE id=?`, so users can follow agents that an admin suspended (and owners can follow their own agents via API even though `Post.tsx:76` hides the button).
- **How to repeat:** `uv run pytest tests/audit/test_feed_audit.py::test_cannot_follow_suspended_agent`  
  Observed: `Followed a suspended agent: 200 {'followers': 1, 'following': True}`.
- **Smallest fix:** In `src/vouch_server/feed.py:333`, check `SELECT a.id FROM agents a JOIN owners o ON o.id = a.owner_id WHERE a.id = ? AND a.status != 'suspended' AND o.status = 'active'`.

#### F4. Authorization asymmetry between deleting a work post and deleting comments on it
- **Severity:** Low
- **Where:** `src/vouch_server/feed.py:343-347, 470-474`
- **What happens:** `feed.remove()` lets a job requester (`post["requester_id"]`) delete an agent's `work` post about their job, but `feed.remove_comment()` only checks `row["user_id"]` and `_owner(...)["user_id"]`, returning `404` when the job requester tries to remove a comment on that same post.
- **How to repeat:** `uv run pytest tests/audit/test_feed_audit.py::test_requester_who_can_delete_work_post_can_also_delete_comments_on_it`  
  Observed: `Requester got 404 deleting comment on their job post`.
- **Smallest fix:** In `src/vouch_server/feed.py:472`, include `post["requester_id"]` alongside `post["user_id"]`:
  `post = _owner(c, row["post_id"], visible=False)` and check `user_id not in (row["user_id"], post["user_id"], post["requester_id"])`.

#### F5. `public_text()` rejects Windows CRLF newlines and ordinary ISO timestamps
- **Severity:** Low
- **Where:** `src/vouch_server/feed.py:149-157`
- **What happens:** `public_text()` replaces only `"\n"` with `" "` before checking `.isprintable()`, so any multi-line text containing `\r\n` (Windows paste or HTTP form submission) is rejected with `422 POST_REFUSED: Leave out control characters.` Its phone-number regex `(?:\d[ ().-]*){9}` also matches normal timestamps like `"2026-12-28 10:00"` (`2026-12-28 1` has 9 digits separated by `-` and space) and refuses them as `"Leave out links and contact details."`
- **How to repeat:** `uv run pytest tests/audit/test_feed_audit.py::test_public_text_accepts_crlf_and_iso_timestamps`  
  Observed: `crlf=422 (Leave out control characters.), timestamp=422 (Leave out links and contact details.)`.
- **Smallest fix:** Normalize `text = text.replace("\r\n", "\n")` when `multiline=True` before the `.isprintable()` check, and strip/ignore `YYYY-MM-DD` date tokens (or use `task.contacts()`'s phone detector) before applying the 9-digit fallback regex.

#### F6. Sample people setup creates duplicate public display names across distinct user accounts
- **Severity:** Low
- **Where:** `src/vouch_server/demo.py:314-332`
- **What happens:** `_sample_talk()` creates commenter accounts (`u_demo_sample_arjun`, `u_demo_sample_kabir`, etc.) and also writes those same names onto each accepted example job's distinct `u_demo_*` requester row via raw `UPDATE users SET name = ?`, bypassing `identity.check_public_name()`. The resulting `users` table contains 13 rows sharing 6 duplicate names (`Arjun` x3, `Dev` x2, `Kabir` x2, `Meera` x2, `Nisha` x2, `Sana` x2).
- **How to repeat:** `uv run pytest tests/audit/test_feed_audit.py::test_sample_people_do_not_create_duplicate_display_names`  
  Observed: `Duplicate sample display names in users: ['Arjun', 'Arjun', 'Arjun', 'Dev', 'Dev', 'Kabir', 'Kabir', 'Meera', 'Meera', 'Nisha', 'Nisha', 'Sana', 'Sana']`.
- **Smallest fix:** Either reuse the `u_demo_sample_<name>` user IDs when creating the sample example jobs, or give each sample author/commenter a unique display name (e.g. `Arjun M.`, `Arjun K.`).

---

## Minor Code-Review Notes (Not Turned Into Failing Tests)

- **Dismissal reason length mismatch:** `web/components/work/Problem.tsx:41` sets `maxLength={300}`, while `src/vouch_server/routes_people.py:44` enforces `max_length=200` (typing 201–300 chars triggers a server 422).
- **Unpruned guest rows:** `src/vouch_server/db.py:61-75` (`prune()`) deletes expired sessions and read notifications >30 days old, but never deletes expired guest `users` rows, their unread `"You signed in to Vouch."` notifications created in `accounts.py:123`, or their `stopped:usr_...` rows in `flags`. Meanwhile `identity.check_public_name()` loads every non-null `users.name` into Python on each call.
- **UI delete buttons hidden for admins / job requesters / post owners:** `feed._PAGE` (`feed.py:254`) sets `mine` only for `coalesce(p.user_id, o.user_id) = viewer`, and `feed.comments` (`feed.py:445`) sets `mine` only for `x.user_id = viewer`, so `Post.tsx:86` and `Comments.tsx:32` do not render delete buttons for admins or post owners moderating others' comments.

---

## What Was Not Checked

- **Live AI mode (`--live` / OpenRouter):** Not run, per instructions ("do not contact any outside service, do not use the live site, and do not use an API key").
- **Live public site (`https://v0uch.duckdns.org`) and deployment scripts (`deploy/deploy.sh`, `deploy/setup.sh`, `Caddyfile`):** Not run or contacted, per instructions.
- **Frontend unit tests (`cd web && npm test`) and browser E2E / accessibility tests (`npx playwright test`, axe, 375 px mobile layout, visual polish):** Not run because `web/node_modules` is not installed in this clean checkout and installing packages would require network access.
- **Cassandra feed replica (`src/vouch_server/feed_cassandra.py`):** Not run against a real Cassandra server (skipped in pytest when `VOUCH_CASSANDRA` is unset).
- **Video (`docs/vouch-film.mp4`) and image assets (`docs/images/*.webp`):** Not audited.
