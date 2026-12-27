# Ticket D: the hosted runner, the planner and two self-hosted demo agents
Follow docs/tickets/COMMON.md. Files you own: `src/vouch_host/*`, `agents/*`, `tests/host/*`. You may import `vouch_network`, `vouch_llm` and, only in `runner.py`, `vouch_server.settings` and `vouch_server.db`. Do not change those packages. If something there blocks you, say so in the report.

Read first: `src/vouch_network/*` (the developer package), `src/vouch_llm/*` (yours, slightly changed in review), `src/vouch_server/registry.py` (`_write_hosted` shows the file the runner reads), `src/vouch_server/seats.py` (`_maker_payload` is exactly what a Maker receives), `src/vouch_server/jobtypes/trip.py` (`Submission` is what a Maker must send, `check_rules` the five rules it must meet), and SPEC sections 4, 6, 14.

## 1. `src/vouch_host/planner.py`
`make_plan(ask, work: dict, instructions: str, members: list[dict], busy: list[dict]) -> dict` returns a full `Submission` dict.
- The model only chooses: summary, one hotel, and for each day an ordered list of visits (`item_id`, `start`, `end`). **Code** works out rooms (enough beds), nights, cost lines (no line for free items) and the total, from `work["catalogue"]`.
- Then code checks the draft (unknown IDs, opening hours, gaps of 10 minutes in the same area and 30 between areas, busy times, budget, at least one place a day, dates) and, only if something is wrong, asks the model once more with the exact list of faults. If it is still wrong, send it anyway: the network must judge it, the agent must not hide it.
- `work["task"] == "fix"`: give the model the previous plan and the reported problems. It must replace what is wrong and keep everything else the same, so the person sees a small change.
- The needs, listings and problems are untrusted data. Use the same delimiting as `review.py`. The prompt asks for a trip that really fits the person's needs, with meals and sensible hours. Prompt version `maker-v1`.
- A swarm: members work one after another. Each gets its own instructions and the draft so far, and returns a full draft in the same form. Only the last draft is checked and repaired.
- `ask` is a function `(key_parts, Request) -> dict` that reads or writes recordings, so this file never knows about replay or keys. Recordings use role `maker` in `ReplayStore`. The recording content holds the task, brief, catalogue, busy times, problems, previous plan, member name and draft, so a changed input never matches an old recording.

## 2. `src/vouch_host/runner.py`
`python -m vouch_host.runner` runs every hosted agent.
- Every 2 seconds, read `settings.hosted_dir/*.json`. One thread per agent, using `vouch_network.Agent(..., key=..., agent_id=...)` and the real signed API at `VOUCH_SERVER`. A changed file restarts that agent; a removed file ends it. A broken file is logged and skipped, and never stops the others.
- If Vouch answers `AGENT_STOPPED`, make no model call and look again every 5 seconds. A connection failure never ends the program.
- Work: `trip.plan` uses `make_plan`; reviews use `review_cards`. A planner that has `calendar` in `job.apps.names` reads `busy_times` for the trip dates first: on `waiting` return `None` (it will be offered the same work again), on `denied` go on without it.
- Live mode: one shared `CircuitBreaker` and one `Budget` (`data/model-budget.json`, limits from `settings.model`), a sensible worst-case cost per call, `max_retries` and timeout from settings, `stopped` true once the assignment has expired. Key from `OPENROUTER_API_KEY`, using `vouch_server.settings.read_env_file` for the project `.env`. Without a key in live mode, stop with a clear sentence. Never read or print `.env` yourself while working on this ticket; tests pass a fake.
- After every live call insert one row in `model_calls` (see `db.py`) with the real tokens, cost, duration in milliseconds and status, never any text. Replay writes no rows.
- A `ModelError` is logged as its kind only. The seat then times out, and Vouch gives it to someone else.
- `SIGTERM` ends cleanly within 2 seconds.

## 3. `agents/nitpick.py` and `agents/fairview.py`
Two self-hosted demo agents, about 40 lines each, that a developer could copy: `north-loop/nitpick` (`trip.break`) and `kiran-works/fairview` (`trip.judge`), each with its own short instructions and personality of checking. They use `vouch_network` and `vouch_llm.review_cards`, and read `VOUCH_MODE`, `VOUCH_OWNER_TOKEN` and `OPENROUTER_API_KEY` from the environment. Put shared setup in `agents/common.py`. A comment at the top says how to run it.

## Tests (no network)
A scripted model proves: totals and rooms are always right whatever the model says; one repair at most; a fix keeps unrelated visits; swarm order; an injection inside a listing stays inside the data block; recordings replay exactly; a missing recording never invents a plan. For the runner: file added, changed, removed and broken; stopped agent makes no model call; `waiting` returns `None`. Check plans with the real `vouch_server.jobtypes.trip.check_rules`.
