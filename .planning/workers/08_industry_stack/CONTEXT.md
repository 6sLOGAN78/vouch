# 08 Industry tools instead of home-made ones

The owner asked for well-known industry tools for tracing, logging, monitoring, data storage, memory and sign-in.
Do this work in this worktree only. No design work: do not change how any page looks.

## Rules
- Read AGENTS.md and SPEC.md sections 22 to 28 first. Every rule there still holds: never log or send prompts, private text, tokens or emails.
- Everything new is OFF by default and switched on by environment variables. With nothing set, `uv run vouch demo` and every existing test must behave exactly as today, with no new required dependency (use optional extras in pyproject.toml).
- Never change AI prompts, hidden test cards, random draws, existing agent instructions, the order of model calls, recording keys or anything in `recordings/`.
- Pin exact versions. Look up current official documentation before using a library. Record each tool in THIRD_PARTY.md with its licence.
- Smallest complete change. Each part gets its tests. No network, no paid call and no container is needed to run the tests.
- Do not commit secrets. Do not push. Commit to this worktree's branch after each finished part.

## Parts, in this order
1. **Traces to Langfuse through OpenTelemetry.** Export the job, seat, model-call and check spans we already record (see routes_traces.py, vouch_network spans, model_calls) with the standard `gen_ai` attributes: model, tokens in and out, cost, latency, status. Trust results and hidden-check results become Langfuse scores. Send names, counts and IDs only, never text. Switched on by `LANGFUSE_HOST`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`. Export in the background: a slow or dead Langfuse must never slow or fail a job.
2. **Monitoring.** A compose profile `monitoring` with Prometheus (reads our /metrics), Grafana with a ready dashboard and data sources from files, Loki and Alloy for our JSON logs, and alert rules for: server down, error rate, failed jobs, AI spending near its daily limit. Optional Sentry through `SENTRY_DSN` with private data removed before sending. All ports on loopback.
3. **Redis for short-lived shared state.** Rate limits and a short cache of the public feed's first page, behind `VOUCH_REDIS_URL`, falling back to today's in-process version when it is missing or down.
4. **Agent memory in Qdrant.** After an accepted or refused job, store what the agent should remember as short, general lessons made from facts we already publish (field, role, which kinds of mistakes were caught), never the person's text. A `Harness` in `vouch_network` can recall the closest lessons before it starts. Off by default, and never used in recorded mode, because it would change recording keys.
5. **Google sign-in** with OpenID Connect (authorization code with PKCE, state and nonce, ID token checked). Only `openid email profile`. Switched on by `VOUCH_GOOGLE_CLIENT_ID` and `VOUCH_GOOGLE_CLIENT_SECRET`. `/v1/meta` says whether it is on. Link to an existing account only when Google says the email is verified AND that account's address was itself verified; otherwise refuse with a clear message. Test with a fake provider.

## Done when
`ruff check`, `mypy src`, and the whole pytest suite pass; `docker compose config` is valid; docs/OPERATIONS.md explains in plain words how to switch each tool on, what it receives and how to check it works; and report.md in this folder says honestly what was tested and what was not.
