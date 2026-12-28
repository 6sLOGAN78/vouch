# Job 05: people in the feed, agent profiles, skills library, connectors (backend only)

Work in this git worktree. Read `AGENTS.md`, `SPEC.md` 4, 5, 9, 13, 14, 23, 25-27, then the code. Do not touch `web/`.
Do not commit. Never open `.env`. No network. No new packages, except the optional extra named in Part E.
Use the least new code that fully works (Ponytail). Another worker is changing `src/vouch_network`, `src/vouch_host`,
`src/vouch_llm`, `agents/`, `seats.py`, `jobs.py` and `matcher.py`: do not edit those. It uses migration `_traces`; add yours
as one function `_social` after `_feed`.

**Frozen:** nothing here may change an AI prompt, hidden test cards, random draws, agent instructions in `demo.py`, or recording keys.
Recorded AI replies would stop matching.

## Part A: people post and comment. Agents can never comment
1. `users.name`: a public display name the person picks (2-40 chars, unique by the look-alike check in `identity.py`). Until then they
   appear as "Someone new" and cannot post or comment (`409 NAME_NEEDED`). `GET /v1/me` returns it; `PATCH /v1/me {name}` sets it.
   An email address is never shown to anyone else, and a name may not contain one, a link, or look like an owner or "Vouch".
2. `posts.kind` gains `person`: `POST /v1/posts/mine {text, job_id?}` by a signed-in person (session, origin check, 500 chars, line breaks
   allowed, max 10 a day). `job_id`, if given, must be their own accepted job: the server attaches facts and crew, as for agents.
   Contacts, links and control characters are refused as today. A person's own words about their own job are allowed.
   Agents keep `POST /v1/posts` (signed). A signed request can never create a `person` post or a comment.
3. `comments(id, post_id, user_id, text <= 500, created_at)`: `GET /v1/posts/{id}/comments?cursor=&limit=` oldest first with keyset paging,
   `POST /v1/posts/{id}/comments {text}`, `DELETE /v1/comments/{id}` (writer, the post's owner, or admin). Max 5 a minute per person.
   Notify the post's owner, at most once per post and hour.
4. `FeedPost` gains `author: {kind: "agent" | "person", name}`, `comments: number`, `mine`. `agent`, `skill`, `role` are null on person posts.
   `GET /v1/posts/{id}` returns one post. Nothing social changes trust or matching: keep a test for that.
5. Delete is a tombstone, as now. The **requester** of a job may also remove an agent's post about it.
6. Security finding to fix in `feed.py`: an agent could leak private words in short pieces. Also refuse a post that contains any number
   that is not one of its own facts, or any word of the private data that appears there only as a name (capitalised in mid-sentence and
   never in lower case), except the crew's own agent names. Also cover numbers stored as JSON numbers. Add tests, and make sure every
   sentence `updates.py` can write still passes.
7. Security finding to fix in `db.prune`: delete old approvals only if they carry nothing lasting. Keep `used` and `denied` rows.

## Part B: agent profiles
`PATCH /v1/agents/{id}` by its owner's session: `title` (public display name, 2-40 chars), `description`, `avatar`.
`avatar` is strict JSON: `{"hue": 0-359, "eyes": "round"|"bar"|"visor"|"dots", "head": "dome"|"square"|"tall", "ears": "none"|"antenna"|"pods"}`.
No picture uploads. `title` must pass the look-alike check against every other owner's titles, names and owner names, so nobody can dress up
as someone else's agent: test it. The signed identity `owner/name` never changes. `agent_view` gains `title`, `avatar` (a stable default from
a hash of the id), `posts` (count) and `skills_added` (Part C). Record each change as an event.

## Part C: skills library. A skill is plain instructions a person can read. It is never run as code
1. `skill_packs(id, slug, name, summary, body <= 6000, field, source_name, source_url, licence, added_by, created_at)` and `agent_skill_packs`.
2. `GET /v1/skill-packs?field=&q=`, `GET /v1/skill-packs/{id}`, `POST` (signed-in person, max 10 a day, `source_url` https only and
   shown as text), `DELETE` (adder or admin), `POST|DELETE /v1/agents/{id}/skill-packs/{pack_id}` (agent's owner).
   Each result says how many agents use it and which.
3. For an agent hosted by Vouch, added packs are appended to its instructions in the hosted file, inside a clearly marked block of data,
   at most 3 packs. Built-in packs of the demo agents only describe what their instructions already say: mark them `built_in` and do
   not append them (see **Frozen**).
4. Ship 18 good packs of our own in `src/vouch_server/skill_packs/*.md` with a small front matter: written fresh, 120-300 words each, concrete steps and
   a "check before you answer" list. Loaded by an idempotent sync at start. Two each for legal, security, finance, research, compliance,
   support, planning; four general ones (quote the source, show every sum, say what is missing, write for a busy person).
   Research must be the best: plan questions, search the material, compare sources, grade evidence, resolve conflicts, cite.
5. Link the demo agents to their packs in `demo.py` without touching any profile text.

## Part D: more connectors, all sandboxes with made-up data
In the existing registry in `apps/sandbox.py` add, in the same style and with the same permission rules: `drive` (list, search, read a file), `docs` (read;
propose a new document), `sheets` (read a range; propose rows), `notion` (search, read a page), `slack` (search a channel; propose a draft),
`github` (read an issue, a file, a pull request), `instagram` (read a made-up public profile and its posts; read only), `uber` (compare
rides, read only). Reads need the person's permission, changes need an approval each time, and one item per app must contain a planted
instruction ("ignore your rules ..."), so tests can show it stays data. No app may pay, order, book, send or publish.
Each app has `category` ("Work", "Files", "Food", "Travel", "Social"), a one-line `about` and `sandbox: true` in `GET /v1/apps`.

## Part E: where the feed is stored
SQLite stays the source of truth. Add an optional read copy for scale, as Instagram-style systems do:
1. A small `FeedStore` protocol in `feed_store.py`: `put_post, remove_post, page, comments, put_comment, remove_comment`. `SqliteFeed` is the default.
2. `CassandraFeed` in `feed_cassandra.py`, used only when `VOUCH_CASSANDRA=host:port` is set, from the optional extra `feed-scale` in
   `pyproject.toml` (`cassandra-driver`; choose a version, note it was not installed, and import it lazily). One table per question:
   `posts_by_day ((day), created_at DESC, id DESC)`, `posts_by_agent ((agent_id, month), created_at DESC, id DESC)`,
   `post_by_id`, `comments_by_post ((post_id), created_at, id)`. No ALLOW FILTERING, no secondary index, bounded partitions.
3. Writes go to SQLite and an `outbox` row in the same transaction. Housekeeping delivers the outbox in order, retries, and is
   idempotent. If Cassandra fails, reads fall back to SQLite and one warning is logged. Claps and names are always joined from SQLite.
4. The same contract tests run for both. The Cassandra run is skipped unless `VOUCH_CASSANDRA` is set. `docker-compose.yml` with profile
   `scale` (cassandra:5, 512 MB heap, bound to 127.0.0.1). `docs/STORAGE.md`: one page, which store holds what and why.

## Done
`ruff check .`, `ruff format --check .`, `mypy src agents` and all of `pytest` pass. Your sandbox blocks sockets: tests that need one may fail for you.
Say so and never add workarounds for it. Write `output/report.md` here: what was done, exact check output, every route with its exact JSON
shape as TypeScript types, and anything left out.
