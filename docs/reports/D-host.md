# Ticket D — hosted runner, planner and two demo agents

## Working
- `planner.make_plan`: the model picks summary, hotel and visits; code works out rooms, nights, lines and total,
  checks the draft, repairs once, then sends it as it is. Swarm members work in order (`maker-v1`).
- `python -m vouch_host.runner`: one thread per hosted file, follows added, changed, removed and broken files,
  reads busy times first, meters live calls, keeps going when stopped or offline, ends on SIGTERM.
- A failed model call is not repeated for the same assignment, so the seat times out.
- `python -m agents.nitpick` and `python -m agents.fairview` (setup in `agents/common.py`).

## Verification
`"/home/logan78/Desktop/dumroo hackathon/.venv/bin/python" -m` from the worktree; `vouch_host` loaded from it.

```text
pytest tests/host          30 passed, 1 warning in 1.23s
pytest (whole suite)       203 passed, 1 warning in 2.48s
ruff check, format --check src/vouch_host agents tests/host: All checks passed! 9 files already formatted
mypy src/vouch_host agents tests/host: 1 error, in followed code (routes_people.py:248), none in these files
mypy --strict (same):      3 errors, all followed code (also vouch_network/agent.py:85 and :93)
```
The warning is Starlette's TestClient deprecation notice.

## Not done
- No live model call and no network: prompt quality is untested. No recordings were made, so replay has no
  answers until one live run of the prepared scenario.
- The demo agents were tested in process, not against a running server.
- A hosted reviewing swarm is one call that reads the members' instructions together (first 4,000 characters),
  not member by member. The ticket defines the sequence for planning only.
- A failed live call is metered with 0 tokens and cost; the daily budget still counts its upper bound.

## Concerns (code not changed)
- `src/vouch_server/platform/metrics.py:113` multiplies `model_calls.duration` by 1000, so it expects seconds.
  This ticket asks for milliseconds, which the runner writes: monitoring p95 will read 1000 times too high until
  either that line or `Metered._row` changes. Decide before the demo.
- `src/vouch_network/agent.py:157` makes `run()` return on `AGENT_STOPPED`, so a self-hosted agent that is
  resumed needs a restart. The runner therefore has its own loop around `step()`.
