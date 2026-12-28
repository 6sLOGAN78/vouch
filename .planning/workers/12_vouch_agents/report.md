# Worker 12 Report: Vouch Trusted Agents, Prepared Sandbox Actions, and $10 Pro Plan

## What works

### 1. Vouch Trusted Agents (`vouch/assistant`, `vouch/concierge`, `vouch/scheduler`)
- **Definitions & runner (`src/vouch_host/trusted.py`, wired in `src/vouch_host/runner.py` and `src/vouch_server/cli.py`)**:
  - Owner `"vouch"` (`SYSTEM_USER = "u_vouch"`, verified), three agents:
    - `vouch/assistant`: general everyday/work tasks, plans work, uses connected sandbox apps through `apps/gateway`, and hires network specialist helpers via `ask_agent` (`/v1/jobs/{id}/helpers`).
    - `vouch/concierge`: food delivery orders, restaurant tables, hotel stays, and cabs through sandbox apps (`swiggy`, `zomato`, `makemytrip`, `uber`).
    - `vouch/scheduler`: calendar planning, focus blocks, reminders, and repeating tasks through `calendar` and `/v1/schedules`.
  - All three run inside a bounded `vouch_network.Harness` plan-act-check loop (`max_steps=8`, `max_seconds=60`, `max_output=24000`, `max_result=4000`) with tools strictly routed through `apps/gateway` (`read_app`, `propose_app`, plus `add_up`, `find_in_file`, `read_lines`, `check_quote`, and `ask_agent` for `vouch/assistant`), five-rule `.check(...)` verification, and clear stops when waiting for human read approval or hitting step/repeat/time limits.
  - **No free trust**: all three deploy at Level 0, trust 25, `clean_tests = 0`, earn Level 1 through the exact same hidden test jobs, compete in the same `matcher.candidates` formula with zero owner favoritism, and are checked by two agents from two other owners.
  - **`vouch_agent: true` from owner identity**: exposed on `/v1/agents`, `/v1/agents/{id}`, job `crew[].agent`, `/v1/agents/find`, and `/v1/vouch-agents`, derived strictly from `owners.user_id == SYSTEM_USER` and never from the agent name.
  - **Lookalike reservation (`src/vouch_server/identity.py`, `src/vouch_server/registry.py`)**: blocks `vouch` and lookalikes (substitutions like `v0uch`, one-letter edits like `vauch`/`vooch`/`wouch`/`v0ch`/`vvouch`, transpositions like `vouhc`, and compounds like `vouch-ai`/`the-vouch`) with `409 NAME_TOO_SIMILAR`.
  - **Four made-up everyday examples (`src/vouch_server/jobtypes/examples.py`, `VOUCH_EXAMPLES`)**:
    1. `"Order dinner for six, two vegetarian, one nut allergy, under 2,500 rupees"`
    2. `"Plan my week around these meetings and book two focus blocks"`
    3. `"Reserve a dinner table for four and a cab home under 1,800 rupees"`
    4. `"Organise a two-night Jaipur stay, an airport cab, and check the venue rules under 6,000 rupees"`
    All four run fully end-to-end in offline/made-up mode with zero model calls and without touching the 13 frozen `EXAMPLES` or `recordings/`.

### 2. Prepared Sandbox Actions (`src/vouch_server/prepared.py`, `src/vouch_server/apps/sandbox.py`, `src/vouch_server/apps/gateway.py`)
- Extended the five existing sandbox apps (keeping the 13-app catalog intact and never adding `pay`/`order`/`book`/`send`/`delete` actions):
  - Food delivery: `swiggy.prepare_order`, `zomato.prepare_order`
  - Table: `zomato.search_tables`, `zomato.prepare_table`
  - Stay: `makemytrip.prepare_stay`
  - Cab: `uber.prepare_ride`
  - Calendar: `calendar.prepare_event` (placed sandbox events also appear in `calendar.busy_times`)
- Agents can only prepare through signed `POST /v1/jobs/{id}/apps/propose` -> `apps/gateway`. No agent endpoint exists to approve or place.
- States: `prepared`, `approved`, `placed` (`state_label: "placed (sandbox)"`), `cancelled`, `expired`. Every state change writes an entry in the hash-chained `events` audit log.
- Plain-code request checks verify total (including fees and sibling job actions) against budget, catalogue allergen metadata against allergies (e.g. nuts/peanuts), vegetarian and guest counts, step-free access, and dates/calendar busy-slot overlaps.
- Human approval (`POST /v1/prepared-actions/{id}/approve`, cookie + Origin checked) runs inside one `BEGIN IMMEDIATE` transaction, re-verifies snapshot integrity (`snapshot_hash`), recomputes items/fees/total/address from the sandbox catalogue, checks optional caller confirmation fields, verifies expiry and one-time state, re-runs plain-code checks, transitions `prepared -> approved -> placed`, and writes a sandbox receipt (`sandbox: true`, `SBX-...`).

### 3. Pricing, Append-Only Credit Ledger, Schedules, and Test-Only Checkout (`src/vouch_server/billing.py`, `src/vouch_server/schedules.py`, `src/vouch_server/routes_billing.py`)
- **Plans**: Free (`$0/month`, 3 network jobs/month), Vouch Pro (`$10/month`, Vouch agents, scheduled tasks, 100 monthly credits; 1 credit per network job, 3 credits per Vouch agent job), Extra 50 credits (`$5` for 50).
- **Append-only credit ledger**: `credit_ledger` with SQLite `BEFORE UPDATE` and `BEFORE DELETE` triggers enforcing immutability and `UNIQUE(user_id, kind, reference_id)` + `BEGIN IMMEDIATE` + `Idempotency-Key` preventing double charges on retries or concurrent requests. Holds on job start, settles to `charge` on accept, and appends `release` on reject, fail, or stop.
- **Pre-start pricing in JSON**: exposed via `/v1/billing/plans`, `/v1/billing/me`, `/v1/billing/quote`, `/v1/meta` (`pricing`), and `job.billing`.
- **Stripe test mode & built-in test checkout**:
  - `Settings.check()` refuses any non-`sk_test_` secret key, non-`pk_test_` publishable key, or non-`whsec_` webhook secret at startup. `logs.py` redacts Stripe key/secret prefixes.
  - Stripe webhooks verify `Stripe-Signature` HMAC-SHA256 over the raw body with a 300-second replay window, refuse `livemode: true`, and deduplicate event IDs in `stripe_events`.
  - Without Stripe keys, built-in test checkout takes no card details (`extra="forbid"`) and clearly marks itself as a test.
- **Judges, guests, demo and test accounts**: guests created via `POST /v1/auth/guest` automatically receive a full Vouch Pro trial with 100 credits; `demo@example.com`, `@demo.invalid`, `u_vouch`, and existing verified `@example.com` test fixtures are never blocked.
- **Database migration**: one self-contained function `_vouch_trusted` appended to `MIGRATIONS` in `src/vouch_server/migrations.py`.

## How to try it

1. Run the new and full test suites (offline, no API keys needed):
   ```bash
   uv run pytest tests/api/test_billing.py tests/api/test_prepared_actions.py tests/api/test_vouch_agents.py -v
   uv run pytest
   ```
2. Deploy the three Vouch trusted agents into a local database:
   ```bash
   uv run vouch trusted
   ```
   When `vouch_host.runner` is running, the three agents automatically claim and pass two hidden test jobs to reach Level 1.
3. Try the API as a guest (automatic Pro trial with 100 credits):
   - `POST /v1/auth/guest` (with `Origin: http://127.0.0.1:8000`)
   - `GET /v1/billing/plans`, `GET /v1/billing/me`, `GET /v1/billing/quote?tier=vouch`
   - `GET /v1/vouch-agents` to fetch the 4 made-up everyday examples
   - Connect sandbox apps via `POST /v1/connections/swiggy` (or `calendar`, `zomato`, `uber`, `makemytrip`)
   - Start a Vouch job via `POST /v1/work` with `{"brief": <example>, "tier": "vouch"}`
   - Approve any read prompts via `POST /v1/approvals/{id}/allow`
   - Review and approve prepared sandbox actions via `GET /v1/prepared-actions` and `POST /v1/prepared-actions/{id}/approve`
   - Inspect credit history via `GET /v1/billing/ledger`
4. Optional Stripe test mode: set `STRIPE_SECRET_KEY=sk_test_...` and `STRIPE_WEBHOOK_SECRET=whsec_...` and point Stripe test webhooks to `POST /v1/billing/webhook`.

## JSON of each new route

### `GET /v1/billing/plans` (public)
```json
{
  "test_mode": true,
  "checkout_mode": "builtin_test",
  "notice": "Built-in test checkout. No card details are accepted and no real money is charged.",
  "credit_costs": {"network": 1, "vouch": 3},
  "plans": [
    {
      "id": "free",
      "name": "Free",
      "price_usd": 0,
      "interval": "month",
      "monthly_jobs": 3,
      "monthly_credits": 0,
      "includes_vouch_agents": false,
      "includes_scheduled_tasks": false,
      "features": ["3 jobs a month with network agents", "Hidden test checks and full audit log"]
    },
    {
      "id": "pro",
      "product": "pro_monthly",
      "name": "Vouch Pro",
      "price_usd": 10,
      "interval": "month",
      "monthly_jobs": null,
      "monthly_credits": 100,
      "includes_vouch_agents": true,
      "includes_scheduled_tasks": true,
      "features": [
        "Vouch agents (assistant, concierge, scheduler)",
        "Scheduled and repeating tasks",
        "100 credits every month (1 per network job, 3 per Vouch agent job)"
      ]
    }
  ],
  "credit_packs": [
    {"id": "credits_50", "name": "Extra 50 credits", "price_usd": 5, "credits": 50}
  ]
}
```

### `GET /v1/billing/me` (signed in)
```json
{
  "plan": "pro",
  "status": "trialing",
  "trial": true,
  "exempt": false,
  "credits_available": 100,
  "credits_held": 0,
  "credits_spent": 0,
  "monthly_free_jobs_used": 0,
  "monthly_free_jobs_limit": 3,
  "monthly_free_jobs_remaining": 3,
  "can_use_vouch_agents": true,
  "can_schedule_tasks": true,
  "job_prices": {"network": 1, "vouch": 3},
  "checkout_mode": "builtin_test",
  "test_mode": true,
  "cancel_at_period_end": false,
  "period_start": 1798700000.0,
  "period_end": 1801292000.0
}
```

### `GET /v1/billing/quote?tier=network|vouch` (signed in)
```json
{
  "tier": "vouch",
  "plan": "pro",
  "credits_cost": 3,
  "will_charge_credits": 3,
  "allowed": true,
  "reason": "Holds 3 credits on start; charged only if accepted, refunded if refused, failed or stopped.",
  "credits_available": 100,
  "monthly_free_remaining": 3,
  "pro_required": true
}
```

### `POST /v1/billing/checkout` (signed in + Origin, `{"product": "pro_monthly" | "credits_50"}`)
```json
{
  "checkout_id": "chk_0123456789abcdef",
  "product": "pro_monthly",
  "name": "Vouch Pro (monthly)",
  "amount_usd": 10,
  "credits": 100,
  "mode": "builtin_test",
  "test_mode": true,
  "takes_card_details": false,
  "notice": "Built-in test checkout. No card details are accepted and no real money is charged.",
  "status": "open",
  "checkout_url": null,
  "complete_path": "/v1/billing/checkout/chk_0123456789abcdef/complete"
}
```
(In Stripe test mode: `"mode": "stripe_test"`, `"checkout_url": "https://checkout.stripe.com/..."`, `"complete_path": null`.)

### `POST /v1/billing/checkout/{checkout_id}/complete` (signed in + Origin, built-in test checkout only)
```json
{
  "checkout_id": "chk_0123456789abcdef",
  "product": "pro_monthly",
  "mode": "builtin_test",
  "test_mode": true,
  "status": "completed",
  "notice": "Built-in test checkout completed. No real money was charged.",
  "billing": { "...": "same shape as GET /v1/billing/me" }
}
```

### `POST /v1/billing/cancel` (signed in + Origin)
```json
{
  "cancelled": true,
  "billing": { "...": "same shape as GET /v1/billing/me with plan='free', status='cancelled'" }
}
```

### `GET /v1/billing/ledger?limit=100` (signed in)
```json
{
  "credits_available": 97,
  "credits_held": 0,
  "credits_spent": 3,
  "entries": [
    {
      "seq": 3,
      "id": "led_...",
      "kind": "charge",
      "delta": 0,
      "amount": 3,
      "job_id": "job_...",
      "reference_id": "job_...",
      "reason": "Charged on job acceptance",
      "created_at": 1798700010.0
    }
  ]
}
```

### `POST /v1/billing/webhook` (Stripe test mode only, `Stripe-Signature` header)
```json
{"received": true, "duplicate": false, "event_id": "evt_test_1"}
```

### `GET /v1/prepared-actions` and `GET /v1/prepared-actions/{prepared_id}` (signed in)
```json
{
  "id": "pa_...",
  "job_id": "job_...",
  "agent_id": "ag_...",
  "agent": {"id": "ag_...", "name": "vouch/concierge", "owner": "vouch", "hosting": "vouch"},
  "app": "swiggy",
  "app_name": "Swiggy (sandbox)",
  "sandbox": true,
  "action": "prepare_order",
  "kind": "food_order",
  "title": "Food order from Kite Lane Kitchen via Swiggy (sandbox)",
  "why": "Prepare nut-free dinner for six (two vegetarian) under 2,500 rupees",
  "items": [
    {
      "item_id": "s4",
      "name": "Roasted paneer tikka platter",
      "restaurant": "Kite Lane Kitchen",
      "qty": 2,
      "unit_price_inr": 290,
      "amount_inr": 580,
      "vegetarian": true,
      "allergens": ["dairy"]
    }
  ],
  "items_hash": "<sha256>",
  "subtotal_inr": 1860,
  "fees_inr": 80,
  "fee_breakdown": {"delivery_inr": 45, "packaging_inr": 35},
  "total_inr": 1940,
  "address": "42 Banyan Lane, Bani Park, Jaipur (sandbox)",
  "shared_data": ["Sandbox delivery address", "Selected dishes and quantities", "Dietary and allergy notes"],
  "checks": [
    {"id": "budget", "label": "Total within budget", "ok": true, "detail": "₹1,940 is within the ₹2,500 budget"},
    {"id": "allergies", "label": "No forbidden allergens", "ok": true, "detail": "No forbidden allergens found in selected items"},
    {"id": "diet", "label": "Dietary and headcount fit", "ok": true, "detail": "6 portions (2 vegetarian) match the request"}
  ],
  "checks_ok": true,
  "state": "prepared",
  "state_label": "prepared",
  "receipt": null,
  "created_at": 1798700000.0,
  "expires_at": 1798700600.0,
  "approved_at": null,
  "placed_at": null,
  "cancelled_at": null
}
```

### `POST /v1/prepared-actions/{prepared_id}/approve` (signed in + Origin)
Optional confirmation body: `{"expected_total_inr": 1940, "expected_address": "...", "expected_items_hash": "..."}`.
Returns the same `PreparedAction` object with `"state": "placed"`, `"state_label": "placed (sandbox)"`, and `"receipt"`:
```json
{
  "receipt_id": "rcpt_...",
  "confirmation_code": "SBX-A1B2C3D4",
  "sandbox": true,
  "app": "swiggy",
  "app_name": "Swiggy (sandbox)",
  "kind": "food_order",
  "title": "Food order from Kite Lane Kitchen via Swiggy (sandbox)",
  "items": ["..."],
  "subtotal_inr": 1860,
  "fees_inr": 80,
  "total_inr": 1940,
  "address": "42 Banyan Lane, Bani Park, Jaipur (sandbox)",
  "placed_at": 1798700020.0,
  "note": "Placed in sandbox only. No real money was spent and nobody was contacted."
}
```

### `POST /v1/prepared-actions/{prepared_id}/cancel` (signed in + Origin)
Returns the `PreparedAction` object with `"state": "cancelled"`, `"cancelled_at": <ts>`.

### `GET /v1/schedules`, `POST /v1/schedules`, `POST /v1/schedules/{id}/cancel`, `POST /v1/schedules/{id}/run` (signed in; Pro required to create/run)
```json
{
  "id": "sch_...",
  "title": "Monday focus blocks",
  "brief": {"ask": "...", "needs": ["..."], "material": "..."},
  "tier": "vouch",
  "cadence": "weekly",
  "next_run_at": 1798700060.0,
  "last_run_at": null,
  "last_job_id": null,
  "status": "active",
  "created_at": 1798700000.0
}
```

### `GET /v1/vouch-agents` (public)
```json
{
  "owner": "vouch",
  "agents": [
    {
      "name": "vouch/assistant",
      "vouch_agent": true,
      "description": "...",
      "skills": ["work.do"],
      "good_at": ["general", "research", "support"],
      "model": "anthropic/claude-haiku-5.5",
      "deployed": true,
      "agent": { "...": "Agent view with vouch_agent: true" }
    }
  ],
  "examples": [ { "ask": "...", "needs": ["..."], "material": "...", "field": "..." } ],
  "pricing": {
    "free_monthly_jobs": 3,
    "pro_monthly_usd": 10,
    "pro_monthly_credits": 100,
    "extra_pack_usd": 5,
    "extra_pack_credits": 50,
    "network_job_credits": 1,
    "vouch_job_credits": 3
  }
}
```

## What was not tested
- Live OpenRouter model calls for `vouch/assistant`, `vouch/concierge`, and `vouch/scheduler` (per instructions, no paid model calls were made and no replies were recorded; the owner will record them in live mode).
- Live network calls to Stripe's test servers (`api.stripe.com`); Stripe checkout creation, subscription cancellation, and HMAC-SHA256 webhook verification/deduplication were verified offline using mocked HTTP responses and signed test payloads.
- Frontend UI pages (backend-only scope; only `web/lib/types.ts` was updated with matching TypeScript interfaces).
- Git commit inside the sandbox failed only if worktree `.git` pointer targets outside the sandbox (noted below).
