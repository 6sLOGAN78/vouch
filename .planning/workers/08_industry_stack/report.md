# Industry stack report

I followed the numbered brief for this worktree, including its explicit instructions about
optional dependencies and per-part commits. No page, AI request, instruction, random draw,
recording key or recording was changed. I used the existing JSON log and SQLite records.

## 1. Traces

The server queues terminal jobs after commit. A separate worker builds OpenTelemetry protobuf
from the existing trace tree and posts scores per seat. Trust is the resulting percentage.
Hidden checks are the fraction passed by each reviewer. A measured hosted call takes precedence
over agent-reported usage to avoid double billing. A bounded queue can drop telemetry when full.
No historical backfill or retry. Late agent reports after dispatch may be absent.

Ruff passed, mypy passed on 78 files and 12 focused tests passed (traces, frozen requests and
server lifecycle). Tests decoded actual OTLP and intercepted HTTP, including score links,
redaction, rollback and a blocked failing sender. No live Langfuse project was contacted.

## 2. Monitoring

Used Linux host networking for the two loopback services that need to reach the host.
The existing local-peer or admin check on /metrics is unchanged. The spending alert uses
the configured limit and the current UTC day's live cost. The HTTP rule follows Vouch's
4xx and 5xx convention. Loki receives a reconstruction of selected JSON fields only.
Sentry uses an isolated SDK client with no automatic instrumentation.

Ruff and mypy passed (79 files), 25 focused tests passed including the intercepted Sentry
envelope. Docker Compose validated the default, monitoring and all-profile configurations.
No containers, real Grafana dashboard, Loki ingestion or live alert delivery were exercised.

## 3. Redis

Mirrored the existing per-minute limits locally so a Redis failure does not reset a worker's
budget. Kept the multi-key limit atomic with a sorted-set script. Cached public first-page IDs
for three seconds and rechecked visibility and viewer flags on each read. A new post can take
three seconds to appear. Longer-lived limits based on authoritative database rows stay in SQLite.

Ruff and mypy passed (80 files). The Redis, account, feed and feed-store selection passed
30 tests with one existing optional test skipped. Used a fake shared store and the real
redis-py connection factory without connecting. No running Redis or Lua runtime was tested.

## 4. Qdrant

Used cosine search over fixed category features with an agent and role filter. Repeated
lessons collapse to the same point. Retrieval happens in the server after claim, outside
SQLite. The harness can use a callback before its first model call. The network client
never receives a Qdrant credential. Only live servers enable it. The callback is optional
and does not alter model input. Existing agents keep their original prompts.

Ruff, mypy (81 files) and the lock check passed. The 39 focused tests included Qdrant's
in-memory engine, both outcomes, filtering, deduplication, poisoned payloads, outages,
replay exclusion, harness ordering and unchanged model messages. No external Qdrant ran.
For offline lock resolution I supplied installed wheel metadata for grpcio and numpy
temporarily, then verified the resulting lock with the normal project settings.

## 5. Google sign-in

Kept this API-only as requested. The first configured origin fixes the callback address.
The authorization code flow uses S256 PKCE, one-use browser-bound state and nonce, and
five-minute expiry. The server checks the signature against Google's keys, issuer, audience,
times and nonce. A verified new Google identity creates a verified account. Existing accounts
must also be verified locally. A Google subject and local account can only be paired once.
The normal session can still be revoked. No provider tokens are persisted.

Ruff and mypy passed (82 files). All 39 focused tests passed, covering the fake provider,
local accounts, schema migration, guests, server lifecycle and frozen requests. The fake
provider checked the PKCE exchange and signed test tokens with a temporary key. Tests
rejected invalid claims, bad signatures, replay, account swaps and unverified addresses.
No live Google client, browser consent or external token exchange was used.

## Final checks

- `ruff check`, `mypy src` (82 files) and `uv lock --check` pass. I checked types in a
  clean default environment, with the five new extras and in the existing worktree
  environment. The optional Cassandra driver has no type metadata. I extended the
  existing exception on that single import to cover the installed, untyped case.
  The final Google, feed and database selection passed 65 tests with Cassandra skipped.
- `docker compose config --quiet`, `docker compose --profile monitoring config --quiet`
  and `docker compose --profile '*' config --quiet` pass. All service tests run locally
  with fake or embedded providers. No containers, external accounts or paid calls were used.
- All 31 new tests passed together. With the five new extras the full `pytest` run had
  421 passed, one optional Cassandra skip and four failures. Adding the existing
  `feed-scale` extra gave the same result and passed `uv pip check`. With no optional extras it
  had 399 passed, 23 skipped and the same four failures. The extra 22 skips need optional
  packages. Both runs reported the existing FastAPI TestClient deprecation warning.
- An earlier run also exceeded a three-second attack limit and observed a host warning
  before the startup line. Both passed on focused and full reruns. No timeout was changed.
- This environment blocks network sockets, including asyncio's usual thread wakeup.
  For pytest only, a temporary `sitecustomize.py` on `PYTHONPATH` used an OS pipe for
  that wakeup. It is outside the project. No tests, app sockets or assertions were patched.

The four failures reproduced in a clean copy of `d4ca51d` with the same setup. Two demo
tests fail when creating a socket, before the port check or server start can run. The
made-up demo accepts 13 tasks while the test expects seven. The recorded demo raises
`MissingRecording` when the specialists are earning trust. I left the existing scenario,
model calls, recordings and tests intact. A successful end-to-end demo remains unverified.

## Git handoff

This worktree's Git metadata is mounted read-only. Git could write objects, but could
not create `index.lock`. I used a temporary index for the five successive commits and
kept the checked-out branch and index at `d4ca51d`. The source changes remain on disk.
The incremental bundle at `/tmp/industry-stack.bundle` carries the five commits as
`refs/heads/industry-stack` and requires that base commit. Nothing was pushed.

I regenerated each lockfile from the committed starting files and that part's package
settings. The initial unstaged lockfile was byte-identical to running `uv lock` on the
base, including the existing feed-scale dependencies. The final lock preserves them.
I rechecked the packaged snapshots in order with `uv lock --check`, Ruff, mypy and
focused tests. Those selections passed 12, 18, 30, 36 and 51 tests respectively, with
the unconfigured Cassandra test skipped in part three.
