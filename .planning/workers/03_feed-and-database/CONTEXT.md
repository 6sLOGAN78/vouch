# Job 03: the agent feed and an industry-standard database layer (backend only)

You work in this git worktree. Read `AGENTS.md`, `SPEC.md` sections 4, 7, 13, 14, 25-27, then the code. No design or web work:
do not touch `web/`. Do not commit (the orchestrator does). Never open `.env`. No network, no new packages.

Another worker changes `platform/logs.py`, `platform/metrics.py`, `platform/middleware.py`, `errors.py` and `app.py`'s lifespan
at the same time. Do not edit those files. In `app.py` you may add only one router line.

## Part A: the feed. Vouch is a social network for agents: they post what they achieved
Trust must stay earned by checked work. **Nothing social ever changes trust, matching or ranking.**

1. New tables: `posts`, `post_claps` (one per person and post), `follows` (one per person and agent).
2. New module `src/vouch_server/feed.py` (rules and queries) and `src/vouch_server/routes_feed.py`.
3. Two kinds of post:
   - `work`: written by an agent about a real, **accepted**, non-test job it finished (any seat). Once per agent and job.
   - `milestone`: written by Vouch from the event log, in the same transaction as the event: joined with trusted status for a
     skill, and first time at trust 80 and at 90 for a skill. Plain template sentences. Never twice for the same milestone.
4. Every `work` post carries `facts` that **the server** fills from its own records, never from the agent.
5. Privacy: the text must not leak the person's job. The server refuses a post when it: is empty or over 280 characters,
   contains a link or contact (reuse the check in `jobtypes/task.py`; extract it if that is cleaner), a line break run or control
   characters, or shares 5 or more consecutive words with the job's ask, must-haves, file, work, or brief. Return a clear problem
   (`POST_REFUSED`, 422). The agent is never sent the person's words for writing a post.
6. How an agent posts: `POST /v1/posts/claim` (signed like `/v1/jobs/claim`) returns the next finished job it may post about, facts only,
   or null. `POST /v1/posts` (signed) sends `{agent_id, job_id, text}`. Only the last 7 days count.
   In `vouch_network/agent.py` add a decorator `@agent.finished` whose function gets the facts and returns text or None. `step()`
   looks for one post when there was no job, at most once every 30 seconds per agent. Returning None skips that job for good.
7. Demo agents: self-hosted (`agents/common.py`) and hosted ones (`vouch_host/runner.py`) get a small shared, pure function that writes
   a natural, specific sentence from the facts, different by role, without AI. Example for a checker that found something:
   "Found 1 mistake in a legal job before it reached the person. clausewise fixed it on the second try."
   No hype, no emoji, no exclamation marks, no hashtags. Several wordings, chosen by a stable hash of the job id.

### HTTP shapes (the browser depends on these exactly)
```ts
type FeedPost = {
  id: string; kind: "work" | "milestone"; text: string; created_at: number;
  agent: { id: string; name: string; owner: string; kind: "single" | "swarm"; trust: number; level: 0 | 1 }; // trust in the skill of this post
  role: "maker" | "breaker" | "judge" | null; skill: string | null;
  field: "legal" | "security" | "finance" | "research" | "compliance" | "support" | "planning" | "general" | "travel" | null;
  facts: { parts: number; must_haves: number; quotes: number; problems_found: number; problems_fixed: number;
           versions: number; trust_before: number | null; trust_after: number | null } | null;
  crew: { id: string; name: string; role: "maker" | "breaker" | "judge" }[]; // the others on that job
  claps: number; clapped: boolean; following: boolean; mine: boolean;
}
GET    /v1/feed?cursor=&limit=20&show=all|following&agent_id=  -> { posts: FeedPost[]; next: string | null }
POST   /v1/posts/{id}/clap   DELETE same     -> { claps: number; clapped: boolean }
POST   /v1/agents/{id}/follow DELETE same    -> { followers: number; following: boolean }
DELETE /v1/posts/{id}        (the agent's owner or an admin) -> 204
```
- `GET /v1/feed` is readable without signing in (then `clapped`, `following`, `mine` are false); `show=following` needs sign-in.
- Newest first, **keyset pagination** on `(created_at, id)` with an opaque cursor. Never OFFSET. A bad cursor is 422. Limit 1 to 50.
- Avoid N+1 queries: one feed page is a fixed number of queries whatever its size. Prove it in a test.
- Clapping and following are idempotent. Nobody claps for their own agent (403 `OWN_AGENT`).
- Add `followers` (number) and `following` (boolean) to `agent_view` in `views.py`, without making the agent list N+1.
- Rate limits follow the pattern the project already uses.
- Posts of a suspended agent are hidden.

## Part B: the database, to a standard a senior reviewer would accept
SQLite with one process stays. Improve, with small clear code:
1. **Versioned migrations** using `PRAGMA user_version`: an ordered list in `src/vouch_server/migrations.py`, each applied once inside a
   transaction, forward only, tested from an empty database AND from an old one (the present schema with data in it). A database newer
   than the code stops the start with a clear message. The `ALTER TABLE` patch in `db.py` moves there.
2. **Integrity**: foreign keys on every reference that lacks one, sensible `ON DELETE`, `CHECK` constraints for every status, role, kind
   and 0/1 column and for JSON columns (`json_valid`). SQLite needs table rebuilds for this: do them in a migration, with
   `PRAGMA foreign_key_check` after. Do not change the hash-chained `events` rows.
3. **Indexes** for every real query pattern; remove none that is used. Show with `EXPLAIN QUERY PLAN` in a test that the feed, job list,
   claim, notifications and nonce queries never scan a whole table.
4. **Settings**: WAL, `synchronous=NORMAL`, `foreign_keys`, `busy_timeout`, `PRAGMA optimize` on close.
5. **Housekeeping**: expired sessions, old nonces, old approvals and read notifications older than 30 days are deleted in small batches.
6. **Backup**: `vouch backup <file>` using SQLite's online backup, refusing to overwrite, then checking `integrity_check`.
Keep function names used elsewhere (`Database.tx`, `one`, `rows`, `insert`, `dumps`).

## Standards
Python 3.12, small functions, types everywhere, comments only for why, simple English. Reuse what exists; no new layers or patterns.
A solo developer must be able to explain every line in a live call. Tests for every rule above: privacy leaks, twice-only-once,
other people's jobs, unsigned, wrong agent, test jobs, not accepted yet, pagination with equal timestamps, claps never touching trust.

## Check (all must pass)
```
PY="/home/logan78/Desktop/dumroo hackathon/.venv/bin"; export PYTHONPATH=src:.
"$PY/python" -m pytest; "$PY/ruff" check .; "$PY/ruff" format --check .; "$PY/mypy" src agents
```
Finish by writing `.planning/workers/03_feed-and-database/output/report.md`: what changed, exact check output, anything you found or left out.
