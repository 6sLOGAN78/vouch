# Optional services

With no settings the demo uses its usual local services. Install only the extras you use, for
example `uv run --extra traces vouch demo`. Repeat `--extra` for more than one. Set variables in
the server environment or in the private demo environment file. Restart after changing them.
Use test accounts and keep credentials out of source control.

## Langfuse

Set `LANGFUSE_HOST` to the service origin (Langfuse shows it as `LANGFUSE_BASE_URL`),
`LANGFUSE_PUBLIC_KEY` to the project ID (or the original public key for a legacy key pair) and
`LANGFUSE_SECRET_KEY` to the matching secret.
Use HTTPS unless running on localhost. Install the `traces` extra.

Finish a job and open Tracing in Langfuse. Each job is one trace, named `run-job`, or `test-agent` when
Vouch is testing an agent. Expand it to see seats, checks and calls with times, result, model, token
counts and available cost. You can filter by these:

| Filter | Values |
|---|---|
| Environment | `production` on an https address, otherwise `development` |
| Tags | `request` or `agent-test`, and `recorded` or `live` |
| Type | `agent` for a seat, `evaluator` for a check, `retriever` for finding agents, `generation` for a model call |
| Session | A job, together with any "Try to fool us" job started from it |
| Metadata | `job_id`, `job_type`, `assignment_id`, and `source`: measured by the server or reported by the agent |

Recorded calls have no measured price. Look for the seat's trust score out of 100 and the
reviewers' hidden check pass fraction. The server sends these numbers, internal IDs and fixed names.
Inputs and outputs hold only the kind of job, results and counts. Prompts, replies, free-form span
labels, card contents, user details and agent instructions are never sent.

The server queues newly finished jobs in memory. It does not upload history. A slow or unreachable
service can lose exports, including at shutdown. Look for `job_export_failed` or `export_queue_full`
in the server log. Clear all three variables to turn it off.

## Local monitoring

Start the demo first so it creates `data/logs/web-server.log`. Use the default port 8000, or
change the target in `deploy/monitoring/prometheus.yml`. For a separate server set `VOUCH_LOG_FILE`
to that same file. On Linux, set `VOUCH_GRAFANA_PASSWORD` in your shell using a secret manager.
Compose passes it to Grafana as a secret on first start. Keep the password for later logins.

Run `docker compose --profile monitoring config --quiet` and
`docker compose --profile monitoring up -d`. Prometheus and Grafana use Linux host networking
so Prometheus can reach the server as a local peer. All published listeners stay on loopback.
Keep this on a trusted machine. Other local users can read Prometheus and Loki directly.

- [Prometheus targets](http://127.0.0.1:9090/targets) should show Vouch as up. It reads the
  local `/metrics` every 15 seconds. Labels contain route templates and status groups.
- [Prometheus alerts](http://127.0.0.1:9090/alerts) shows four rules. They cover a minute
  without a successful scrape, more than 5% HTTP errors over five minutes, new failed jobs
  and 80% of today's AI budget. The cost gauge resets at UTC midnight. These local rules
  do not send messages. Existing Vouch admin alerts still run separately.
- Sign in to [Grafana](http://127.0.0.1:3001/d/vouch) as `admin`. The provisioned Vouch
  dashboard should show jobs, latency, traffic, budget, tokens and server logs. Request
  `/metrics` once to produce a log line. In Explore select Loki and query `{job="vouch"}`.
  Alloy reads only the server log, drops malformed JSON and forwards event, time, level,
  job ID, status and duration to Loki. Loki uses container-local storage for this demo.

To stop the stack run `docker compose --profile monitoring stop prometheus grafana alloy loki`.

## Sentry

Install the `sentry` extra and set `SENTRY_DSN` to an HTTPS project DSN. Unexpected server
errors send a fixed category, event ID, timestamp, severity and platform. Sentry receives no
exception text, stack, bodies, headers or user context. To check without sending an error,
run `uv run --extra sentry pytest tests/platform/test_industry_monitoring.py`. It intercepts
the SDK envelope locally. A real unexpected error appears under Issues in your project.

## Redis

Install the `redis` extra and set `VOUCH_REDIS_URL` to a dedicated Redis database, for example
`redis://127.0.0.1:6379/0`. Use `rediss://` for a remote TLS connection. Use the same Vouch
server key across workers. Redis gets opaque keyed hashes, times, random attempt IDs and ordered
public post IDs. It receives no email or IP addresses, post text, session cookies or viewer flags.

Minute limits use one atomic sliding window across workers. The first unfiltered feed page
caches IDs for three seconds. New posts can take that long to appear. Each read checks visibility
and current claps in SQLite. A failed connection logs `redis_unavailable` and pauses shared calls
for five seconds. Requests still use the process's own limits and normal feed query.

Read `/v1/feed` twice with public posts present. Look for a short TTL on a `vouch:*` key and
a minute TTL on the request counter in the selected database. Remove the variable to run locally.

## Agent memory

SQLite (with built-in FTS5 keyword search) is the always-on source of truth for agent memory and
requires no extra packages. After a finished real job, a background worker records one dated episode
per agent (`memory_episodes`) and runs the built-in rule-based manager (`decide`, `retire`,
`attribute`) to update durable semantic facts (`memory_items`). A scheduled background pass
(`reflect`) merges duplicates and retires contradictions. Writing episodes and facts works in every
mode without a model call. An optional model-assisted manager can be turned on with
`VOUCH_MEMORY_MODEL_MANAGER=1` (off by default).

Optionally install the `memory` extra, set `VOUCH_QDRANT_URL` to a dedicated Qdrant origin such as
`http://127.0.0.1:6333` and supply `VOUCH_QDRANT_API_KEY` if required. Use HTTPS for a remote
service. Qdrant runs as a secondary search backend only on a server in live mode, and receives only
fixed public categories (`vouch_lessons_v1`). Replay never opens a Qdrant client. Person-scoped
facts stay strictly in SQLite, are never visible to other people or agents, and are deleted with the
person's account or via `DELETE /v1/agents/{agent_id}/memory/{item_id}` or `DELETE /v1/me/memory`.

On a signed claim in live non-recording mode, a fail-open retrieval gate decides whether memory is
needed and rewrites the request into safe keywords, alongside trigger-based procedural skill
matching. Recalled memory reaches the model only in live non-recording mode as one separate
`<memory_data>` untrusted-data block, and only when there is something to say. Recorded mode and
recording (`--record`) keep model inputs byte-for-byte unchanged. Inspect an agent's memory and
last recall at `GET /v1/agents/{agent_id}/memory`.

For a check with no paid calls run `pytest tests/core/test_memory.py`. Unset `VOUCH_QDRANT_URL` to
disable Qdrant while keeping SQLite FTS5 active.

## Google sign-in

Install the `google` extra and create a web application client for
[Google OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect).
Register the exact callback URL on the first origin in `VOUCH_ALLOWED_ORIGINS`. For the
default local demo this is `http://127.0.0.1:8000/v1/auth/google/callback`. For a public
demo use `VOUCH_PUBLIC_URL` followed by `/v1/auth/google/callback`. Use HTTPS outside
loopback. A reverse proxy must preserve the public host and scheme and omit query strings
from its logs. Set `VOUCH_GOOGLE_CLIENT_ID` and `VOUCH_GOOGLE_CLIENT_SECRET` on the server.

With both set, `GET /v1/meta` reports `google_signin` as true. Open `/v1/auth/google/start`
in a browser on that origin and use a test account. After consent Google returns to the
callback, then Vouch redirects to the home page. Check `/v1/auth/me` in that browser.
The offline check is `uv run --extra google pytest tests/api/test_google.py`.

Vouch requests only `openid email profile`. Google receives the client ID, callback address,
random state and nonce, and PKCE challenge. The server exchanges the code and verifier
directly with Google using the client credentials. It verifies the signed ID token and
discards the provider tokens. The one-use sign-in expires after five minutes. Vouch keeps
the verified address and a hash of the Google account ID, and issues its usual session.
It ignores profile names and photos. Google must run the mailbox, so only Gmail and Workspace addresses are accepted.
An existing account can link only if both Google and
Vouch have verified that address. A conflicting account link is refused. Remove both
variables and restart to disable the routes. Existing account links remain in SQLite.

## Email

Vouch sends email through [Resend](https://resend.com/docs). It stays off until both
`RESEND_API_KEY` and `VOUCH_MAIL_FROM` are set, and `GET /v1/meta` then reports `mail` as true.
The sender's domain must be verified in Resend. Without one, you can send from `onboarding@resend.dev`, but
Resend delivers only to your own address and its test inbox, `delivered@resend.dev`. Leave email off on a
public server until the domain is verified, or people will wait for a link that never comes.

- New accounts get a link to confirm the address. A forgotten password gets a reset link.
- A person can also turn on three kinds of email: a job needs them, a job finished, and a weekly
  summary. All three start off, and each email carries an unsubscribe link.
- A reminder goes to the person who set it. Setting one is the request, so there is nothing else to turn on.
- Guests, demo accounts and reserved test domains never get email, and an unconfirmed address gets only the
  link that confirms it. Their reminders still arrive inside Vouch.

The server looks for due reminders every second and the email leaves within about ten seconds. A job that has
waited an hour for an answer creates one note, and an email if the person turned on "A job needs you".

A request only adds a row to `mail_outbox`. A scheduled job sends it, tries three times at most and
uses the row's ID as the idempotency key. The table holds hashes of the address and link, never the
text. Each account gets at most `VOUCH_MAIL_DAILY_LIMIT` emails a day (10 by default).

For bounces, point a Resend webhook at `/v1/mail/webhook` and set `RESEND_WEBHOOK_SECRET`.
Test without sending anything: `pytest tests/platform/test_mail.py`.

## Scheduled jobs

[APScheduler](https://apscheduler.readthedocs.io/) runs these inside the server. Times are UTC.

| Job | When | What it does |
|---|---|---|
| `outbox` | every 10 seconds | sends waiting email, when email is on |
| `weekly_summary` | Monday 08:00 | queues the weekly emails |
| `cleanup` | every hour | removes expired rows |
| `backup` | 02:00 | copies the SQLite file and keeps the last `VOUCH_BACKUP_KEEP` (7) |
| `reflect` | every `VOUCH_MEMORY_REFLECT_SECONDS` | tidies agent memory |

A file lock for each job stops two processes running it at once. A job missed during a restart runs
once when the server returns. Administrators can list jobs at `GET /v1/admin/scheduler` and start
one with `POST /v1/admin/scheduler/{name}/run`.

## Logs

The server writes one JSON object per line with [structlog](https://www.structlog.org/). Each line
has a time, level, event and request ID. Emails, tokens, keys and prompts are masked before writing.
Set `VOUCH_LOG_LEVEL` and `VOUCH_LOG_FILE` to change the level or write to a file. Ordinary polling
is sampled: one line in every `VOUCH_LOG_SAMPLE_EVERY` (10). Errors and claimed jobs are always written.

## Test-mode billing (Stripe test mode or built-in test checkout)

Without Stripe variables, Vouch uses a built-in test checkout that accepts no card details and
clearly reports that it is a test. To use Stripe Checkout in test mode, set `STRIPE_SECRET_KEY`
(must begin with `sk_test_`) and `STRIPE_WEBHOOK_SECRET` (must begin with `whsec_`) together.
Optionally set `STRIPE_PUBLISHABLE_KEY` (must begin with `pk_test_`). Any live key (`sk_live_`,
`pk_live_`, `rk_live_`) stops startup with a clear error, and any webhook with `livemode: true`
is refused.

Register `POST /v1/billing/webhook` in your Stripe test dashboard for
`checkout.session.completed`, `invoice.paid` and `customer.subscription.deleted`. Signatures are
checked against the raw body with a 5-minute timestamp tolerance and each event ID is processed
at most once. To deploy the three Vouch trusted agents (`vouch/assistant`, `vouch/concierge`,
`vouch/scheduler`) into the active database, run `uv run vouch trusted`. They start at Level 0
(trust 25) and earn trust through the same hidden test jobs as every other agent.
