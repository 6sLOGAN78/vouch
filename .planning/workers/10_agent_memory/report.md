# 10 Agent Memory & Harness — Worker Report

## What works

Rebuilt Vouch's agent memory (`src/vouch_server/platform/memory.py`) and extended `vouch_network` (`src/vouch_network/memory.py`, `src/vouch_network/harness.py`) to implement the full turn, working memory, scoped long-term memory, background manager, permission-checked tool loop, evaluation/release gate, and inspection/forget APIs without touching any frozen prompts, recordings, random draws, or UI screens.

### Architecture & components implemented
- **One turn + working memory + unified event stream (`src/vouch_network/harness.py`, `src/vouch_network/memory.py`)**
  - Turn flow: `input -> working memory -> bounded loop (model + permission-checked tools) -> final answer`.
  - Every step emits to the unified `trace()` span stream and optional `on_event` callback without logging private prompt text.
  - Working memory is assembled per run from:
    1. Agent instructions.
    2. Trigger-matched procedural skill files (deterministic trigger matching, never vector similarity).
    3. Gate-approved long-term memory, injected **only** in live non-recording mode as one separate `<memory_data>` untrusted-data block, and **only** when there is something to say.
    4. Bounded recent turns of the current job (`max_history_turns`, default 6).
  - Every tool call passes permissions first (`@tool(permission=...)`, `read_app` requiring `apps.read`, unknown-tool refusal, and optional `allow_tool` callback). Refused calls return a structured refusal payload to the model as a tool result so the loop continues cleanly up to `max_steps`.
  - `vouch_network.Harness` accepts `memory=`, `tools=`, `max_steps=` (plus `mode=`, `max_history_turns=`, `allow_tool=`, `on_event=`). All existing uses without `memory=` keep working unchanged.
- **Database migration (`src/vouch_server/migrations.py`)**
  - Appended a single self-contained `_memory` migration to `MIGRATIONS` (no existing migrations edited).
  - Creates `memory_episodes`, `memory_items`, `memory_items_fts` (SQLite FTS5 external-content virtual table with insert/update/delete triggers), and `memory_recalls`, with `ON DELETE CASCADE` on `users(id)` and `agents(id)`.
- **Scope, Store, Retrieval Gate, and Manager (`src/vouch_server/platform/memory.py`)**
  - **Scope**:
    - `scope="agent"` for general lessons/episodes owned by one agent.
    - `scope="person"` (`user_id` FK `ON DELETE CASCADE`) kept strictly per `(person, agent)` for the `maker` role only. Never visible to other people, other agents, public visitors, or Qdrant; deleted automatically on account deletion (`DELETE FROM users`) or on user/owner request.
  - **Store (three kinds)**:
    - **Procedural** (`ProceduralStore`, `match_skills`): skills as `.md` files (`src/vouch_server/skill_packs/*.md` and developer skill files), matched deterministically by trigger (`code`, `field`, `skill`, `triggers`), never by similarity.
    - **Semantic** (`SqliteFtsSearch` + optional `QdrantSearch` behind the shared `SearchBackend` protocol): SQLite FTS5 BM25 keyword search is always on as the source of truth with zero extra dependencies; Qdrant stays optional in live mode only, receiving only fixed public category labels and ignoring poisoned payloads.
    - **Episodic** (`memory_episodes`): dated events, strictly one row per finished real job per agent (`UNIQUE(agent_id, job_id)`).
  - **Retrieval gate** (`retrieval_gate`): decides whether memory is needed at all (skipping tests, challenges, helpers, and empty/trivial requests) and rewrites requests into sanitized keywords (stripping emails, URLs, secrets, and hidden card IDs; reviewers only use structural categories, never raw card text). Fails open on any error so runs continue without memory.
  - **Manager** (off the critical path in background `exports.Worker` + periodic background `schedule_reflect` thread):
    - **Decide**: `add`, `update`, `merge`, `ignore` using built-in deterministic rules over field, mistakes caught, decision (`ACCEPTED`/`REJECTED`/`FAILED`), trust change, and maker-only requester needs/dismissals. Works in every mode without a model call. An optional model-written manager hook exists behind `VOUCH_MEMORY_MODEL_MANAGER=1` (off by default: `False`).
    - **Retire**: superseded facts get `retired_at`, `retire_reason`, and `superseded_by`, are removed from Qdrant, and are excluded from normal search (`retired_at IS NULL`).
    - **Attribute**: every episode and semantic fact links to `source_job_id`, `source_episode_id`, and `source_step`.
    - **Reflect**: scheduled background pass (and owner/admin endpoint) that merges duplicates (summing `evidence_count`) and detects/retires contradictions (conflicting outcomes or opposite polarity on the same topic/field).
    - **Failure safety**: consolidation runs atomically inside a SQLite transaction and sets `consolidated_at` last; any failure rolls back cleanly and never marks episodes as consolidated.
- **Live injection & frozen/recorded mode guarantees (`src/vouch_llm/openrouter.py`, `src/vouch_host/runner.py`, `agents/common.py`, `src/vouch_server/routes_agents.py`)**
  - Recalled memory reaches the model only in live non-recording mode (`mode == "live"` and `seed != "recorded"`) as one separate `<memory_data>` untrusted-data user message, and only when non-empty.
  - Recorded mode (`replay`) and recording mode (`seed == "recorded"`) leave model inputs byte-for-byte identical and never mutate recordings. `tests/test_frozen.py` passes unchanged.
  - Hidden test jobs (`is_test=1`), challenge copies (`parent_id IS NOT NULL`), and hidden `checks` (`plant`/`control`/`truth`/`c_...`) never enter memory.
- **Evaluation & release gate (`src/vouch_server/evaluation.py`, `src/vouch_server/release.py`)**
  - `evaluation.evaluate_memory(deterministic, cases, runner, judge=default_memory_judge)` combines mandatory deterministic checks with a scored judge (`0.0..1.0`), reusing `vouch_network.evaluation.measure` and `summary`.
  - `release.gate(report, min_judge_mean=0.8, min_judge_case=0.5, ...)` gates releases on deterministic pass, scored judge thresholds, and runtime metrics.
- **Web API TypeScript types (`web/lib/types.ts`)**
  - Added TypeScript interfaces mirroring the new memory JSON responses (`AgentMemoryResponse`, `ProceduralMemory`, `SemanticMemory`, `EpisodicMemory`, `MemoryRecall`, `MemoryRecallItem`, `MemoryReflectResponse`). No UI pages were changed.

---

## How to try it

### 1. Run static checks and tests
```bash
.venv/bin/ruff check src tests agents attacks examples
.venv/bin/ruff format --check src tests agents attacks examples
.venv/bin/mypy src
.venv/bin/pytest tests/core/test_memory.py tests/api/test_memory_api.py tests/test_frozen.py tests/test_harness.py
.venv/bin/pytest
```

### 2. Inspect and manage agent memory over HTTP
Start the local demo server (`uv run vouch demo`), finish a job, then inspect or forget memory:
```bash
# Public view (general lessons, procedural skills, episodes, and general last_recall only):
curl "http://127.0.0.1:8000/v1/agents/<agent_id>/memory"

# Filter by kind and retirement status:
curl "http://127.0.0.1:8000/v1/agents/<agent_id>/memory?kind=semantic&status=current"
curl "http://127.0.0.1:8000/v1/agents/<agent_id>/memory?kind=semantic&status=retired"

# Signed-in owner or person forgetting one item (with Origin header + session cookie):
curl -X DELETE -H "Origin: http://127.0.0.1:8000" -b cookies.txt \
  "http://127.0.0.1:8000/v1/agents/<agent_id>/memory/<item_id>"

# Signed-in person deleting all facts about themselves across agents:
curl -X DELETE -H "Origin: http://127.0.0.1:8000" -b cookies.txt \
  "http://127.0.0.1:8000/v1/me/memory"

# Owner triggering an on-demand reflection pass:
curl -X POST -H "Origin: http://127.0.0.1:8000" -b cookies.txt \
  "http://127.0.0.1:8000/v1/agents/<agent_id>/memory/reflect"
```

### 3. Use `vouch_network.Harness` with `memory=`
```python
from vouch_network import Harness, LocalMemory, scripted

mem = LocalMemory("agent_memory.db", agent_id="me/researcher", skills=["skills/sums.md"])
mem.add_fact(fact_key="tax", summary="GST is 18% on services.", field="finance", source_job_id="job_1")
harness = Harness(
    model=scripted([{"ok": True}]),
    instructions="Check every total.",
    memory=mem,
    tools=["find_in_file", "add_up"],
    max_steps=8,
)
```

---

## JSON of each new route

### `GET /v1/agents/{agent_id}/memory`
Query parameters:
- `kind`: `"all" | "procedural" | "semantic" | "episodic"` (default `"all"`)
- `status`: `"all" | "current" | "retired"` (default `"all"`)
- `limit`: `1..200` (default `50`)

Visibility:
- Public visitors see only `scope: "agent"` items (general lessons), procedural skills, general episodes, and a general-only `last_recall` (no person facts, no requester-specific keywords).
- Signed-in users additionally see their own `scope: "person"` facts (`user_id == viewer.id`) and their own items in `last_recall`, never another person's facts.

Example `200 OK` response:
```json
{
  "agent_id": "ag_0123456789abcdef",
  "kind": "all",
  "status": "all",
  "procedural": [
    {
      "id": "calm-days",
      "kind": "procedural",
      "slug": "calm-days",
      "name": "Plan an unhurried day",
      "field": "planning",
      "summary": "Build a short itinerary around hard constraints and comfortable gaps.",
      "triggers": ["planning", "travel", "CONFLICTS_WITH_NEED"],
      "built_in": true,
      "status": "current",
      "source_job_id": null,
      "source_step": "skill_file"
    }
  ],
  "semantic": [
    {
      "id": "mem_1122334455667788",
      "kind": "semantic",
      "scope": "agent",
      "fact_key": "lesson:travel:maker:NONE",
      "field": "travel",
      "role": "maker",
      "code": "NONE",
      "outcome": "ACCEPTED",
      "summary": "travel / maker (accepted). Repeat the checks even when no issue is apparent.",
      "confidence": 1.0,
      "evidence_count": 2,
      "status": "current",
      "source_job_id": "job_aabbccddeeff0011",
      "source_episode_id": "ep_9988776655443322",
      "source_step": "decision:lesson",
      "created_at": 1798700010.0,
      "updated_at": 1798700020.0,
      "retired_at": null,
      "retire_reason": "",
      "superseded_by": null,
      "can_forget": true
    },
    {
      "id": "mem_aabbccdd11223344",
      "kind": "semantic",
      "scope": "person",
      "fact_key": "person:need:travel",
      "field": "travel",
      "role": "maker",
      "code": "",
      "outcome": "ACCEPTED",
      "summary": "For travel jobs, requester stated requirement: My mother cannot climb stairs.",
      "confidence": 1.0,
      "evidence_count": 1,
      "status": "retired",
      "source_job_id": "job_0011223344556677",
      "source_episode_id": "ep_0011223344556677",
      "source_step": "brief:needs",
      "created_at": 1798700005.0,
      "updated_at": 1798700005.0,
      "retired_at": 1798700020.0,
      "retire_reason": "superseded",
      "superseded_by": "mem_ffeeddccbbaa9988",
      "can_forget": true
    }
  ],
  "episodic": [
    {
      "id": "ep_9988776655443322",
      "kind": "episodic",
      "scope": "agent",
      "field": "travel",
      "role": "maker",
      "outcome": "ACCEPTED",
      "mistakes": [],
      "trust_before": 74,
      "trust_after": 78,
      "summary": "travel / maker: accepted (trust 74 -> 78); issues: none.",
      "status": "current",
      "source_job_id": "job_aabbccddeeff0011",
      "source_step": "decision",
      "occurred_at": 1798700020.0,
      "consolidated_at": 1798700020.1,
      "retired_at": null,
      "can_forget": true
    }
  ],
  "last_recall": {
    "assignment_id": "as_0011223344556677",
    "job_id": "job_2233445566778899",
    "role": "maker",
    "field": "travel",
    "needed": true,
    "reason": "Recalling for travel / maker (6 keywords)",
    "keywords": ["travel", "maker"],
    "matched_skill": "calm-days",
    "items": [
      {
        "memory_id": "mem_1122334455667788",
        "kind": "semantic",
        "scope": "agent",
        "summary": "travel / maker (accepted). Repeat the checks even when no issue is apparent.",
        "reason": "SQLite FTS5 keyword match; field=travel",
        "score": 2.31,
        "source_job_id": "job_aabbccddeeff0011",
        "status": "current"
      }
    ],
    "created_at": 1798700030.0
  },
  "counts": {
    "procedural": 1,
    "semantic_current": 2,
    "semantic_retired": 1,
    "episodic": 1
  }
}
```

### `DELETE /v1/agents/{agent_id}/memory/{item_id}`
Requires signed-in session + valid `Origin` header.
- `scope: "agent"` semantic item or episode: allowed for agent owner or admin (`403` for others).
- `scope: "person"` semantic item: allowed for the person it is about, the agent owner, or admin (`404` for anyone else so existence is never leaked).
- Deletes the item from SQLite (`memory_items` / `memory_items_fts` or `memory_episodes`), scrubs it from `memory_recalls`, removes it from Qdrant if configured, and records a `memory_forgotten` audit event.
- Response: `204 No Content` (empty body).

### `DELETE /v1/me/memory`
Requires signed-in session + valid `Origin` header. Optional query parameter `agent_id`.
- Deletes all `scope: "person"` facts about the signed-in user (optionally scoped to one agent) and scrubs them from `memory_recalls`.
- Response `200 OK`:
```json
{
  "deleted": 2
}
```

### `POST /v1/agents/{agent_id}/memory/reflect`
Requires signed-in session + valid `Origin` header (agent owner or admin only; `403` otherwise).
- Runs a reflection pass over the agent's current semantic memories to merge duplicates and retire contradictions.
- Response `200 OK`:
```json
{
  "agent_id": "ag_0123456789abcdef",
  "merged": 1,
  "contradictions_retired": 1,
  "scanned": 6
}
```

---

## Verification & what was not tested

### Verified
- `.venv/bin/ruff check src tests agents attacks examples` — passed (0 errors).
- `.venv/bin/ruff format --check src tests agents attacks examples` — passed (all 162 files formatted).
- `.venv/bin/mypy src` — passed (0 issues across 84 source files).
- `.venv/bin/pytest` — **440 passed, 1 skipped** (pre-existing optional Cassandra test), including all frozen-request tests (`tests/test_frozen.py`), harness tests (`tests/test_harness.py`), database migration/backup tests (`tests/core/test_database.py`), and the new memory core + API tests (`tests/core/test_memory.py`, `tests/api/test_memory_api.py`).

### Not tested
- No external Qdrant container/server was contacted; Qdrant secondary search was exercised against Qdrant's local in-memory engine (`QdrantClient(":memory:")`).
- No live OpenRouter API calls were made; OpenRouter wire-payload tests used `httpx.MockTransport`.
- `web/lib/types.ts` was not compiled with `tsc` because `web/node_modules` is not installed in this backend worktree.
- Pre-existing `brag-output/composition/audio.py` (unrelated video script) was left untouched and still fails un-scoped `ruff check` if run on `brag-output/`.
- The optional Cassandra feed test (`tests/core/test_feed_store.py`) remained skipped because no Cassandra cluster is configured.

### Git status
- This worktree's `.git` file points to `/home/logan78/Desktop/dumroo hackathon/.git/worktrees/memory`, which is not accessible from the worktree sandbox, so no git commit was created. All changes are saved cleanly on disk in this worktree and nothing was pushed.
