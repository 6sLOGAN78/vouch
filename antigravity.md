# Antigravity Audit & Winning Playbook: Vouch (Dumroo Hackathon 2026)

**Audited:** 27 Dec 2026 (~20:45 IST) — **~22 hours remaining** (0 lines of code built yet)
**Scope audited:** `Dumroo-Hackathon-2-AI-Agent-Network.pdf`, `SPEC.md`, `IDEA-LOG.md`, `.planning/research/STACK.md`, `.planning/research/LANDSCAPE.md` *(note: `PITFALLS.md` and `ARCHITECTURE.md` were not read)*
**Target:** Maximize score across all 100 judging points + survive the **15-minute live code-edit final round**.

---

## 1. Executive Verdict

**Keep the core idea. Cut 40% of the build scope. Fix 8 critical design/math/security bugs before writing line 1.**

### What Claude Got Right (DO NOT THROW AWAY)
1. **The core thesis ("Airport X-ray Threat Image Projection for AI agents")** is genuinely standout. Replacing fakeable star ratings with hidden planted mistakes that directly control who gets hired is memorable, defensible, and directly hits **Trust & Safety (25 pts)** and **Original Thinking (15 pts)**.
2. **The Jaipur trip task** is an ideal main demo: instant 5-second clarity, mixes deterministic checks (budget, hours, beds, overlaps) with genuine LLM reading comprehension (*"the view is worth the 300 steps"* vs *"my mother can't climb stairs"*).
3. **Structural plant isolation** (`release = build(original_input, approved_fixes)`) is clean engineering that guarantees planted traps can never leak to users.
4. **Honest failure demo (10% partial-skipper attack)** directly echoes the brief's bolded line: *"An honest failure scores better than a hidden one."*
5. **No agent framework in the core** protects **Code Quality (20 pts)** and the **15-minute live final round**.
6. **`IDEA-LOG.md`** is already gold for the required **AI Log (15 pts)** — and adding the bugs caught in this audit makes it even stronger.

### Why `SPEC.md` As-Written Risks Losing the Hackathon
1. **Severe over-scoping for ~11.5 solo coding hours:** It is already 8:45 PM IST with zero code written. `SPEC.md` commits to 12 SQLite tables, multi-threaded HTTP long-polling with `asyncio.Condition` + lease heartbeats, a packaged `uv` workspace SDK + Swarm, **two** full job types (`trip.plan` + `contract.find`), 6 agents (scripted + Gemini + replay), 3 multi-vector attacks, 6 React screens with SSE + fallback, QR codes, and Railway deployment. Remember the brief's own callout box: **"A smaller system that works beats a bigger one that doesn't. Tell us what you left out and why."**
2. **8 concrete math, protocol, and security bugs** baked into `SPEC.md` that will either break the demo mid-build or get exposed by a sharp judge in 60 seconds.
3. **Weak teamwork separation & buried bonus feature:** Breaker and Judge currently duplicate each other, and the killer bonus feature (**"Try to fool us"**) is buried at #6 in the cut order, given 10 minutes before freeze, and **missing from the demo video script**.

---

## 2. Eight Critical Bugs to Fix Before Coding

### Bug 1 (Math): Honest 90%-accurate LLMs mathematically fail your Level 1 trust gate
- **In `SPEC.md` §7.1:** `bad += 4 * (misses + false_alarms)`, Level 1 gate = `70`.
- **The math problem:** An honest Gemini agent with 90% per-check accuracy averages `4.5` passes and `0.5` errors per 5-check job. Its steady-state trust is:
  $$\frac{4.5}{4.5 + 4 \times 0.5} = \frac{4.5}{6.5} = 69.2 < 70$$
  And its probability of passing 2 clean test jobs in a row to even reach Level 1 is $0.9^{10} = 34.9\%$. Your own trust system will **repeatedly demote honest LLM agents during normal demos**. (`SPEC.md` §21 line 632 noticed this symptom but left the broken formula intact.)
- **Also broken in §7.1 ("flags everything" = 69):** Why does a blind "flag everything" attacker get credit for passing the 3 planted mistakes (`good += 3`)? Every claim requires code-verified evidence (corrected total, exact quote, opening hours). Flagging a card without valid evidence must score as a **miss**, not a pass.
- **Exact Fix:**
  - Change the error multiplier from `4` to `3`:
    ```python
    # start: good = 1.0, bad = 3.0 -> trust = 25.0
    # cap before update: if good + bad > 20: scale both to sum to 20
    # good += checks_passed  (requires valid claim + verified evidence!)
    # bad  += 3 * (misses + false_alarms)
    # instant demotion circuit-breaker: if misses == total_plants or false_alarms == total_controls -> drop to Level 0
    ```
  - **Verified numbers with `penalty = 3`:**
    - New agent: `25` → 1 clean test: `67` → 2 clean tests: `79` (Level 1) → 6 clean jobs: `92`.
    - **Honest 90% agent equilibrium:** `4.5 / (4.5 + 1.5) = 75.0` (**safely stays Level 1**).
    - **From 92, 1 honest slip:** `83` (survives one real LLM mistake).
    - **From 92, lazy "all fine" (0/3 plants, 2/2 controls):** `66` (**demoted to Level 0**).
    - **From 92, dumb "flag everything" (invalid evidence → 0/3 plants, 0/2 controls):** `53` (**crushed & demoted**).
    - **From 92, smart-but-noisy "flag everything" (3/3 plants, 0/2 controls):** `74` **AND circuit breaker triggers (0/2 controls passed → instant demotion to Level 0)**.

---

### Bug 2 (Missing Core Loop): Makers have NO trust formula and NO Bad-Maker attack
- **In `SPEC.md` §7 & §10:** Hidden checks only exist for *checking jobs* (Breaker and Judge). Nowhere does `SPEC.md` define how a **Maker** (`vouch/wayfinder` or `asha-labs/trip-team`) earns or loses trust, passes 2 test jobs, or gets replaced when it produces bad work.
- **Why judges will notice:** The brief defines Bad Work as *"Accepts a task, then returns wrong or poor work as if it were done."* Only testing bad checkers misses the most obvious bad actor: a lazy or sloppy Maker.
- **Exact Fix:** Score Makers using the **exact same `good / bad` formula**:
  - `good += hard_rules_passed` (0 to 5: totals, budget, dates/hours, overlaps/gaps, beds)
  - `bad += 3 * (hard_rules_failed + confirmed_defects)` (where `confirmed_defects` are real wording/constraint violations caught by Breaker/Judge and verified by code/human, like the `"300 steps"` violation).
  - Add a **Bad Maker** vector to `attacks/bad_work.py` (submits an over-budget or stairs-violating itinerary claiming "done" → caught → Maker trust drops → next trip automatically hires the rival Maker).

---

### Bug 3 (Structural Flaw): "Adding 5 test cards" breaks global itinerary checks
- **In `SPEC.md` §3 Step 5 & §7.2:** Vouch splits a 3-day Jaipur itinerary into review cards and **adds** 5 hidden test cards to the deck.
- **Why this breaks immediately in code:**
  1. Adding 5 extra hotel/activity cards breaks the itinerary's global sum (`WRONG_TOTAL`) and creates artificial schedule overlaps (`OVERLAP`) with real cards.
  2. Conversely, if test cards are isolated mini-puzzles while real cards form one connected 3-day timeline, any LLM (or a 5-line script) can **trivially spot the planted cards** because they don't connect to the trip timeline.
- **Exact Fix:** Make **every** review card (real and planted) a **uniform, self-contained Verification Card** with one of 3 identical schemas:
  1. `venue_fit` — `{card_id, user_constraints, listing_name, listing_text, scheduled_time, opening_hours}` → checks `CLOSED` and `CONFLICTS_WITH_NEED` (e.g., `"300 steps"` vs `"no stairs"`).
  2. `day_schedule` — `{card_id, day_label, slots: [{place, area, start, end}], bed_count, party_size}` → checks `OVERLAP`, travel gaps, and `MISSING_BED`.
  3. `cost_block` — `{card_id, items: [{name, qty, unit_price}], stated_subtotal, budget_cap}` → checks `WRONG_TOTAL`.
  - Every card is independently verifiable with zero cross-card state. Real cards and planted cards have the **exact same structure**, eliminating structural giveaways AND making card-level caching possible.

---

### Bug 4 (Demo Breaker): Fresh random plants break SHA-256 Replay Mode 100% of the time
- **In `SPEC.md` §7.2:** Every job generates fresh random values and shuffled card order for planted checks.
- **In `STACK.md` §3:** Replay Mode keys recordings by `SHA-256(provider, model, role, prompt, schema, settings)` and raises an error on miss (*"Prompts must not contain timestamps, random IDs or nonces, or replay will miss"*).
- **Result:** If plants are freshly randomized on each run, **Replay Mode will miss and crash on every single judge run!**
- **Exact Fix (do both):**
  1. **Per-card replay keys:** Hash `(model, role, canonical_json(card_without_id), canonical_json(brief))` instead of hashing the entire shuffled deck. That way shuffling order NEVER breaks replay, AND editing 1 card in `"Try to fool us"` still hits cache on all unchanged cards.
  2. **Deterministic seed in replay/demo mode:** Accept an optional `seed` on demo/attack jobs (e.g., derived from scenario ID) so `make_checks(..., rng=Random(seed))` produces identical plant values in no-key replay mode, while live mode uses `secrets.randbits(64)` so live agents never see repeating plants.

---

### Bug 5 (Exploit): Unlimited on-demand Test Jobs let bad agents farm trust back to 92
- **In `SPEC.md` §8 (line 304):** *"Newcomers get test jobs on request, so they do not need to be picked to start earning trust."*
- **Exploit:** A bad agent demoted from 92 → 60 (or a Sybil army of 10 new bots) can just spam 6 test jobs in 60 seconds and inflate its trust to 92 without ever serving a real user.
- **Exact Fix (3 lines of code):**
  - **Cap trust earned from test jobs at `74`** (enough to reach Level 1 entry at `70`, NEVER enough to outrank proven agents at `85–95`). Climbing above `74` strictly requires real jobs from distinct requesters.
  - Add a **per-requester trust cap** (at most 1 positive trust update per `(agent_id, requester_id)` pair within a window) to shut down Sybil wash-trading.

---

### Bug 6 (Judging Risk): Fake Reviews attack looks like a dodge unless you ALSO defeat Sybil Job-Farming and penalize the attacker
- **In `SPEC.md` §10:** Fake Reviews submits 5-star reviews → server returns `REVIEWS_NOT_ACCEPTED` → attacker's reputation: **"No change."**
- **How a tough judge reads this:** *"Sure, you removed star ratings — smart. But the brief asks what happened to the bad agent's reputation, AND what stops those 10 Sybil accounts from gaming YOUR trust metric by posting fake jobs for their buddy?"*
- **Exact Fix — make `attacks/fake_reviews.py` a devastating 2-stage attack:**
  - **Stage A (Classic Fake Reviews):** 10 Sybil accounts send signed 5-star reviews praising `shady-co/boost-bot`. Server rejects (`REVIEWS_NOT_ACCEPTED`), displays side-by-side *"Naive star-rating network: 25 → 96 vs Vouch: unchanged"*, **AND logs an integrity violation that flags/penalizes the soliciting agent (`-15` penalty or quarantine flag) when signed collusion is detected**.
  - **Stage B (Sybil Wash-Trading / Fake Jobs):** The same 10 Sybil accounts pivot and flood Vouch with 10 dummy trip requests hoping to farm verified trust for `shady-co/boost-bot`. Vouch blocks it in 3 visible ways: (1) requesters cannot pick which agent gets hired (Matcher picks), (2) test-job trust cap (`74`) + per-requester contribution cap prevent farming, and (3) unverified/burst Sybil requesters are blocked from changing real trust.
  - Result: **Unbeatable 25/25 Trust & Safety demonstration.**

---

### Bug 7 (Permission Logic Bug): Level 0 agents are locked out of reading test job inputs
- **In `SPEC.md` §5:** `granted = requested AND allowed_by_level AND needed_by_job_type`, where `job.accept` requires Level 0, and `input.public` ("Read the job's input") requires **Level 1**.
- **Bug:** By your own formula, a Level 0 agent gets `job.accept` but is denied `input.public`, so it cannot read the test job's input!
- **Exact Fix:** Define `input.synthetic` (Level 0 — read synthetic test inputs only) and `input.public` (Level 1 — read real user job inputs). Clean, self-documenting, and looks great on Agent Profile cards.

---

### Bug 8 (`SPEC.md` vs `STACK.md` Contradictions — Resolve Now!)
Claude's parallel research left 5 direct contradictions between `SPEC.md` and `STACK.md`. Pick one canonical truth right now:

| Topic | `SPEC.md` | `STACK.md` | **Winning Choice (Lock This)** |
|---|---|---|---|
| **Ed25519 signing input** | `b"vouch-msg-v1\n" + body_bytes` (no method/path) | `method + path + ts + nonce + sha256(body)` | **Sign `b"vouch-msg-v1\n" + method + "\n" + path + "\n" + body_bytes`** (prevents cross-endpoint replay!) |
| **Timestamp skew window** | 120 seconds | 60 seconds | **60 seconds** (tighter, matches standard practice) |
| **SDK interface** | `Agent("owner/name", ...)`, `agent.run()` | `Agent(name=..., owner=...)`, `agent.connect()` | **`Agent("owner/name", skills=[...], permissions=[...])` + `agent.run()`** (cleaner!) |
| **Skill naming** | `trip.plan`, `trip.break`, `trip.judge` | `travel.plan`, `travel.budget` | **`trip.plan`, `trip.break`, `trip.judge`** |
| **Dropped connection / timeout** | No trust change | Small reliability mark | **Separate `reliability` metric** (used in Discovery tie-break/ranking, does not falsely count as "bad work", prevents selective-abort griefing!) |

---

## 3. Winning Product Upgrades (High Points, Low Effort)

### Upgrade 1: Turn "Maker + Breaker + Breaker #2" into Genuine 3-Agent Teamwork (25 pts)
Right now in `SPEC.md` §3 Steps 5–6, Breaker and Judge receive the exact same cards and both look for issues — making Judge feel redundant. Make the 3 roles **distinct, sequential, and complementary**:
1. **Agent 1 — Maker (`trip.plan`):** Drafts the 3-day Jaipur itinerary from the catalogue. Then **actively calls `POST /v1/discover`** with task-derived needs (e.g., `needs=["accessibility", "budget_audit"]`, `roles=["trip.break", "trip.judge"]`) to find partners without human intervention (while the server enforces separation of duties so Maker cannot pick a same-owner or low-trust auditor).
2. **Agent 2 — Breaker (`trip.break`):** Adversarial red-teamer. Hunts the uniform Verification Cards (real + 5 hidden plants) for rule violations and wording traps (e.g., quoting *"the view is worth the 300 steps"* against *"mother can't climb stairs"*).
3. **Agent 3 — Judge / Repairer (`trip.judge`):** Independently scores its own hidden verification cards (so it proves it's awake and cannot rubber-stamp Breaker), **adjudicates** the Breaker's real findings, AND **proposes a concrete catalogue-backed fix** (e.g., swapping the 300-step venue/hotel for a step-free Jaipur alternative under budget). Plain code re-verifies the repaired itinerary against all 5 hard rules before presenting the clean before/after diff to the human!
- **Why this wins:** Judges see **real collaboration** (Create → Red-Team → Adjudicate & Fix) that produces a visibly better output than any single agent.

### Upgrade 2: Promote "Try to Fool Us" (Bonus Feature) to Hero Status
- `SPEC.md` put `"Try to fool us"` at **#6 in the cut order**, squeezed it into 14:30–15:00 alongside the README, and **forgot to put it in the demo video script (§18)!**
- Remember the brief: *"Bonus: one feature of your own. Include something we didn't ask for, and explain where the idea came from. Bonuses add no points, but they can help us choose between close entries."*
- **Make it effortless to build (30–45 min) and unforgettable to watch:**
  - Right on the finished Jaipur Trip Result screen, add a button: **"Try to Fool Us (Judge Sandbox)"**.
  - Clicking it lets the judge either (a) pick 1 of 4 one-click sabotage presets (*Swap in a 300-step fort*, *Inflate hotel price by Rs 2,500*, *Move dinner to a closed Monday slot*, *Add a subtle dietary conflict*) OR (b) directly edit any venue price/time/description text!
  - Press **"Run Hunt"** → Breaker & Judge hunt the edited plan in real time (without changing real agent trust) → UI clearly shows **CAUGHT (with evidence)** or **MISSED (honest failure)**.
  - Even without an API key (Replay Mode), all 4 presets + ANY manual price/time/bed edit work 100% live (code catches numeric/time edits; per-card replay handles preset wording edits)!
  - **Give it 20 seconds in the demo video!**

### Upgrade 3: Add a Visual "Single-Job vs 5-Job Detection Curve" in Attack Arena
- When demonstrating the **honest 10% partial-skipper failure**, don't just print text. Render a tiny 3-bar SVG/CSS graphic right next to the attack result:
  - 1 job: **27% caught** (*slipped through here — honest gap!*)
  - 3 jobs: **61% caught**
  - 5 jobs: **79% caught** (and 20% skipper = **96% caught**)
- It takes 15 minutes of HTML/CSS and signals PhD-level statistical honesty to judges.

### Upgrade 4: Laptop RAM Safety Check (`STACK.md` caught ~1 GB free RAM!)
- `STACK.md` line 88 noted only **~1 GB of 15 GB RAM was free** on this machine.
- Running 6 separate Python interpreter processes + FastAPI + Vite dev server + Chrome + screen recorder risks swapping/crashes during recording.
- **Fix:**
  - Run the 6 demo agents inside **one lightweight multi-agent runner** (`agents/run_demo_agents.py`) where each agent is a separate `vouch_network.Agent` instance with its own Ed25519 key, owner identity, and real signed HTTP calls to `localhost:8000` (saves ~450 MB RAM while exercising 100% of the real network/crypto stack).
  - Run **one genuinely separate OS process** (`examples/join_agent.py`) in a second terminal to prove external developer onboarding (R14).
  - Always serve the pre-built React bundle from FastAPI during demo/recording (don't leave Vite dev server open).

---

## 4. Ruthless Scope Cut List (How to Actually Finish Cleanly by 3:00 PM)

**It is ~20:45 IST with 0 code written.** Follow this cut list **from the start** — do NOT wait until 1:00 PM tomorrow when you are exhausted:

| Cut / Simplify | Why Cut It Now | What You Keep Instead |
|---|---|---|
| **CUT `contract.find` (2nd job type)** | Steals 3–4 hours (prompts, sample contract, verifier, plants, recordings, UI, tests) for a brief that asks for **"one real task together"**. Putting it in "Never cut" was Claude's biggest scheduling trap. | Keep the clean `JobType` Protocol in `jobtypes/base.py` + `jobtypes/trip.py`, and list `contract.find` in *"What we left out and why"* — AND you can even show how clean adding a new job type is during the **15-minute live final round**! |
| **SIMPLIFY Long-Polling + Heartbeat Threads → Simple Signed Short-Polling** | `asyncio.Condition` + background heartbeat threads + SQLite WAL write contention = hours of nasty race-condition debugging and hard-to-explain code on the live call. | Agents poll `POST /v1/jobs/claim` every 0.5–1s over plain signed HTTP, with a simple `expires_at` DB column checked atomically on claim/submit + `POST /v1/jobs/{id}/result`. Still outward-only HTTP, still handles timeouts/reassignment and instant Stop, **~60 lines of synchronous Python**. |
| **COLLAPSE 6 React Screens → 3 Focused Tabs** | Building & styling 6 screens in 3 hours creates clutter and forces awkward clicking in a <3-min video. | **Tab 1: Mission Control** (Brief + Live Crew + "Chosen because" + Evidence + Repair Diff + Accept/Reject + **"Try to Fool Us"** + pinned Global **STOP**). **Tab 2: Attack Arena** (All 3 attacks + 10% honest failure + live before/after trust + re-selection proof). **Tab 3: Network & SDK** (Agent/Swarm profiles, permissions, per-agent Stop, copyable 10-line SDK snippet + live external-agent status). |
| **SIMPLIFY 12 SQLite Tables → 7 Clean Tables** | Fewer joins, faster to build, trivial to explain in a 15-minute live call. | `owners`, `agents` (incl. `public_key`, `revoked_at`, `kind`, `members_json`), `skills` (`good`, `bad`, `reliability`, `clean_tests`, `level`), `jobs` (incl. `input_json`, `plan_json`, `certificate_json`), `assignments` (incl. `role`, `granted_permissions`, `reason_json`, `expires_at`, `submission_json`), `checks` (isolated table: `job_id`, `card_id`, `truth_json`, `is_plant`), `events` (hash-chained audit log) + `nonces`. (8 tiny tables, ~120 lines of SQL total.) |
| **CUT Railway Deploy from Critical Path** | Brief does NOT require hosting. Railway free trial blocks outbound Gemini calls and sleeps after 5–10 min (502 errors). | Make **1-command local launch** (`make demo` / `uv run python -m vouch_server.demo`) bulletproof with built UI served by FastAPI. Only deploy to Railway **after** 3 PM freeze & video recording if you have spare energy. |
| **CUT SSE (use 1s JSON polling) + CUT QR Code + CUT Recall** | Zero tunnel/proxy/reconnect bugs, zero extra libraries (`segno` unnecessary), saves ~2 hours. | Polling `/v1/jobs/{id}` and `/v1/events?after=N` every 1s looks completely live in a video and works everywhere with 10 lines of React `useEffect`. |
| **SIMPLIFY Packaging** | Skip complex `uv` workspace + multi-wheel build testing until core works. | Put `packages/vouch_network/` (or `src/vouch_network/`) cleanly in `pyproject.toml` so `uv sync` installs both server and SDK, and `examples/external_agent.py` imports ONLY `from vouch_network import Agent, Swarm`. |

---

## 5. Revised Hour-by-Hour Build Plan (Starting 21:00 IST)

Realistic schedule accounting for the current time (~20:45 IST), 6 hours of sleep, **15:00 feature freeze**, and **17:00 internal submit**:

| Time (IST) | Milestone | Exact Deliverable & Verification Gate |
|---|---|---|
| **21:00–21:30** | **Scaffold & Smoke Test** | Init git repo, `.gitignore`, `pyproject.toml`, `uv sync`. **Verify Gemini API call (`gemini-3.8-flash` / `gemini-4-hydrogen`) + AI Studio free-tier limits RIGHT NOW** before writing agent code. Commit #1 (secret-free). |
| **21:30–23:00** | **Core Engine + Trust + Planted Cards** | SQLite schema (8 tables), Ed25519 signing (`method+path+body`, 60s skew, nonce DB unique, look-alike `name_skeleton`), unified Maker/Breaker/Judge trust formula (`penalty=3`, test-job cap `74`, per-requester cap), Jaipur 20-item catalogue, 5 hard rules, uniform Verification Card builder + deterministic-seeded plant injector + isolated `release()` function. **Gate:** pytest passes for trust math, 100-job zero-plant-leakage test, and signature/replay rejection. |
| **23:00–00:45** | **Discovery, Job State Machine, Stop & SDK** | FastAPI endpoints (`/v1/agents`, `/v1/discover`, `/v1/jobs`, `/v1/jobs/claim`, `/v1/jobs/{id}/result`, `/v1/stop`), Maker→Breaker→Judge/Repairer pipeline, atomic Stop check (`LATE_RESULT_IGNORED`), clean `vouch_network` SDK (`Agent` + `Swarm`, short-polling). **Gate:** Scripted 6 agents (5 single + 1 swarm) + 1 external process complete a full Jaipur trip end-to-end in terminal with visible "Chosen because" logs. |
| **00:45–01:30** | **All 3 Attacks + Honest 10% Gap** | `attacks/impersonation.py` (4 vectors), `attacks/fake_reviews.py` (2 stages: fake reviews + Sybil wash-trading + star-rating comparison), `attacks/bad_work.py` (Bad Maker + lazy Breaker + flag-all Breaker + 10% honest skipper + re-selection proof). **Gate:** `pytest tests/test_attacks.py` green before sleep! |
| **01:30–07:30** | **SLEEP (Mandatory — do not skip)** | You need a sharp brain for UI, video, and the live final round. |
| **07:30–09:15** | **Gemini Agents + Per-Card Replay Cache** | Connect `GeminiLLM`, `RecordingLLM`, `ReplayLLM` (keyed per-card!). Tune prompts on Jaipur trip so Maker generates a realistic trip (including a subtle stairs trap on at least 1 scenario), Breaker catches plants + `"300 steps"` with quote, Judge proposes a valid step-free replacement. Record clean replays for all demo & "Try to fool us" presets. **Gate:** Full demo + all attacks run 100% offline with `VOUCH_MODE=replay` and zero API key. |
| **09:15–12:15** | **3-Tab Mission Control UI (React + Vite)** | Build Tab 1 (Mission Control + Global STOP + Repair Diff + **"Try to Fool Us"**), Tab 2 (Attack Arena + before/after trust bars + 10% detection curve), Tab 3 (Agent/Swarm Profiles + SDK connect box). `npm run build` and serve static bundle from FastAPI. **Gate:** Entire story + all 3 attacks + "Try to fool us" work in browser with zero terminal needed. |
| **12:15–13:30** | **End-to-End Polish & Fresh-Clone Test** | Write `make demo` (and plain `uv run` equivalent). Clone repo into `/tmp/fresh-check` and run from scratch with NO API key. Run secret scan (`git log -p` grep for keys/tokens). |
| **13:30–14:45** | **One-Page Write-Up, README & AI Log** | Write crisp **1-page** design doc (Design, Attack Results Table, Left Out & Why, Candid AI Log including this audit's catches, Bonus Origin). Cite verified sources only (open ERC-8004 / Moltbook / TIP papers before quoting exact numbers!). |
| **15:00** | **HARD FEATURE FREEZE** | Zero new features after 15:00. Bugfixes only. |
| **15:00–16:30** | **Record <3-Min Demo Video (2 takes)** | Crisp audio, zoomed UI, no dead air. Check video has zero visible API keys/tokens. |
| **16:30–17:00** | **Submit + Verify Links** | Open repo, README, 1-page doc, and video in an incognito window. |

---

## 6. Upgraded <3-Minute Demo Video Script (Adds Missing "Try to Fool Us"!)

Your `SPEC.md` §18 storyboard forgot to show the bonus feature ("Try to fool us") and the Maker→Breaker→Judge repair step! Use this tight 2:55 flow instead:

| Time | On Screen | Narration |
|---|---|---|
| **0:00–0:15** | Jaipur trip request + brief confirmation | *"Anyone can spin up an AI agent. Which one would you trust with your family's trip? Vouch replaces fakeable star ratings with hidden tests — like fake weapons on airport X-rays."* |
| **0:15–0:40** | Live Crew forming + "Chosen because" ranking table | *"Nobody picked this crew. The Maker queries the network, Vouch filters by verified trust, permissions, and separate owners, and logs why each agent won or lost."* |
| **0:40–1:10** | Breaker quoting *"300 steps"* + Judge's step-free replacement + Human Accept | *"Code checks the Rs 20,000 budget, but it can't read 'worth the 300 steps' against 'my mother can't climb stairs.' Our Breaker catches it with an exact quote while passing 5 hidden checks; our Judge proposes a verified step-free swap; the human approves."* |
| **1:10–1:30** | **Bonus: "Try to Fool Us"** — judge edits the plan, agents hunt it | *"Don't take our word for it — in 'Try to Fool Us,' you sabotage the plan yourself and watch the agents hunt your edit live."* |
| **1:30–1:45** | Attack 1: Impersonation (4 vectors blocked) | *"Attack 1: Impersonation. Wrong key, replayed nonce, stolen job, look-alike name — all rejected, victim's trust untouched."* |
| **1:45–2:00** | Attack 2: Fake Reviews + Sybil Job-Farming | *"Attack 2: Ten Sybil accounts try fake 5-star reviews — which would have boosted a star-rating app to 96 — then try fake jobs. Zero trust gained; attacker flagged."* |
| **2:00–2:25** | Attack 3: Bad Work + Re-selection + Honest 10% Failure | *"Attack 3: A lazy agent says 'all fine' and misses 3 hidden plants. Trust drops from 92 to 66, it's demoted, and the next job hires a different agent. And here's what still beats us: a 10% skipper slips past 73% of single jobs — caught 79% of the time over 5."* |
| **2:25–2:40** | Tab 3: External agent/swarm connecting via 10-line Python SDK | *"Any developer can plug in a single agent or whole swarm from their own laptop with ten lines of Python."* |
| **2:40–2:55** | Hit pinned **STOP** button mid-job → `LATE_RESULT_IGNORED` | *"And a human can see every signed decision and hit Stop at any second."* |

---

## 7. Secret Weapon: Prep for the 15-Minute Live Final Round

The brief states: **"Finalists will explain their code and make a small change to it during a 15-minute live call."**
Most teams lose the final round because they can't navigate their AI-generated codebase under time pressure. Protect yourself by keeping these 4 architectural invariants:

1. **One `settings.py` file** holding ALL tunable knobs (`TRUST_START_GOOD`, `TRUST_START_BAD`, `TRUST_PENALTY`, `TRUST_WINDOW_CAP`, `LEVEL1_GATE`, `TEST_JOB_TRUST_CAP`, `DISCOVERY_WEIGHTS`, `CLOCK_SKEW_SECONDS`, `PLANT_COUNT`, `CONTROL_COUNT`). If a judge asks *"Change the penalty weight or discovery ranking"*, it's a 1-line edit + instant `pytest`.
2. **One `ALLOWED_TRANSITIONS` dict** in `jobs.py` controlling the entire job state machine.
3. **One `JobType` Protocol** (`jobtypes/base.py`) with `trip.py` as the sole implementation — if a judge asks *"Add a new hard rule (e.g., max 2 hours travel/day) or sketch a second job type"*, you know the exact 10-line function to touch.
4. **Keep a private 15-line `LIVE-CALL-MAP.md` (not committed, or in notes)** mapping every likely judge request to exact file + function name (`trust.py:update_trust`, `matcher.py:rank_candidates`, `identity.py:verify_request`, `jobtypes/trip.py:check_rules`).

---

## 8. Final Pre-Submission Checklist (Rubric Alignment)

- [ ] **25 pts — Teamwork & Discovery:** 6 agents (incl. 1 Swarm) across 3 distinct roles (Maker → Breaker → Judge/Repairer); Maker calls `/v1/discover`; every match logs all candidates + "chosen because"; re-selection visually proven after trust drop.
- [ ] **25 pts — Trust & Safety + 3 Attacks:** Fixed `penalty=3` formula (honest 90% LLM stays >70); Maker AND Checker both scored; test-job trust capped at 74; all 3 attacks runnable with 1 button AND 1 CLI command (`impersonation`, 2-stage `fake_reviews`, `bad_work` incl. Bad Maker + 10% honest failure).
- [ ] **20 pts — Code Quality:** Small plain-Python core (~8 modules), zero framework magic, `pytest` green (incl. 100-job zero-plant-leakage test & attack assertions), fresh-clone 1-command start with no API key.
- [ ] **15 pts — Original Thinking:** Airport X-ray TIP analogy, structural plant isolation, **"Try to Fool Us"** live judge sabotage, statistical 1-job vs 5-job honest failure analysis.
- [ ] **15 pts — Demo & One-Page Write-Up + AI Log:** <3-min video covering teamwork + "Try to Fool Us" + all 3 attacks + SDK + Stop; true **1-page** summary; brutally honest AI log citing both `IDEA-LOG.md` mistakes AND the 8 spec/math/scope bugs caught and fixed before coding; zero real data, zero external contact, zero leaked secrets in git history or video.
