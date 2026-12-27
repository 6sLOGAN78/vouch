# Job 04: logging, monitoring, error handling and running it properly (backend only)

You work in this git worktree. Read `AGENTS.md`, `SPEC.md` sections 13, 14, 25, 26, 27, then the code. No design or web work: do not touch
`web/`. Do not commit. Never open `.env`. No network, no new packages.

Another worker adds the feed and changes `db.py`, `views.py`, `routes_people.py`, `vouch_network/agent.py`, `agents/common.py` and
`vouch_host/runner.py` at the same time. Do not edit those files. In `app.py` leave the router lines alone.

The bar is what a good backend course calls production basics (request lifecycle, validation, error handling, config, logging,
monitoring, graceful shutdown, security, testing). First **audit**, then fix what is really missing. Do not rebuild what works.

1. **Logs**: one JSON line per event, UTC, level, event name, `request_id`, and `job_id`, `agent_id`, `duration_ms` where they exist. One access
   line per request at info with method, **route template** (never the raw path or query), status and duration; slow requests (> 1 s)
   as warnings; 5xx as errors. Health checks only at debug. Uvicorn's own logs must follow the same format and hold no raw paths with
   queries. Rotation by size with a few old files when logging to a file. Keep the secret filter, and test it with tricky values.
2. **Request ID**: accept an incoming `X-Request-ID` only if it is short and safe, otherwise make one. Return it on every response, also errors.
   Carry it into the audit events and `model_calls` only if that needs no schema change; otherwise note it in the report.
3. **Metrics**: `GET /metrics` in the Prometheus text format, admin or localhost only, without any new package: request count and latency
   histogram by route template and status class, jobs by state, model calls, tokens, cost, trust checks, security refusals, online
   agents, build info. Bounded label values only. The present `/v1/monitoring` keeps its exact JSON shape.
4. **Alerts** in SPEC 26.2: check each really fires and clears, with tests that move the clock.
5. **Health**: `/healthz` = alive, no database. `/readyz` = database answers, schema is current, settings valid, not shutting down; 503 otherwise.
6. **Graceful shutdown**: on SIGTERM stop taking claims (503 with `Retry-After`), finish open requests within a limit, flush, close the database.
   Unfinished jobs are recovered at the next start. Test it.
7. **Errors**: one handler, RFC 9457 everywhere (404 for unknown `/v1` paths, 405, validation, unhandled), correct `application/problem+json`,
   `WWW-Authenticate` on 401 and `Retry-After` on 429 where they apply, never a stack trace, database text or file path in a response.
8. **HTTP hygiene**: `ETag` or `Cache-Control` for the static files (hashed `_next/static` files immutable for a year, HTML no-cache), gzip for text over
   1 kB, HSTS only when cookies are secure.
9. **Config**: every setting in one place, checked at start with a clear reason, documented in `.env.example` (names only, no values).
10. Turn on more `ruff` rules only if they find real problems (for example `S`, `B`, `ASYNC`), and fix what they find. No noise.

## Standards
Python 3.12, small functions, types, comments only for why, simple English. Reuse what exists; no new layers or patterns. A solo
developer must be able to explain every line in a live call. A test for every behaviour you add.

## Check (all must pass)
```
PY="/home/logan78/Desktop/dumroo hackathon/.venv/bin"; export PYTHONPATH=src:.
"$PY/python" -m pytest; "$PY/ruff" check .; "$PY/ruff" format --check .; "$PY/mypy" src agents
```
Finish by writing `.planning/workers/04_observability/output/report.md`: the audit as a table (item, found, fixed or fine), exact check output,
anything left out.
