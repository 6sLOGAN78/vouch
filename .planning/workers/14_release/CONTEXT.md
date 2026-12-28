# 14 Join the finished branches

Read AGENTS.md and .planning/workers/COMMON.md first. Work only in this worktree, on branch `release`. You have about 40 minutes. Do not push.

1. Merge, in this order, one merge commit each: `audit-fixes`, `memory`, `trusted`. Read each branch's report first
   (`.planning/workers/13_audit_fixes/report.md`, `10_agent_memory/report.md`, `12_vouch_agents/report.md`).
2. Keep the intent of BOTH sides in every conflict. Never drop a safety fix from `audit-fixes`.
   - `src/vouch_server/migrations.py`: each branch appended its own function. Keep all of them, in merge order, each once. An existing database that ran the older list must still upgrade.
   - `uv.lock`, `web/package-lock.json`: take ours, then `uv sync --all-extras` and only relock if a dependency is missing.
   - `web/out/`: always take ours. Do not rebuild it. Do not change any page, component or style.
3. After the merges look for what git cannot see: guests get the Pro trial but must still obey the guest limits; unverified work never changes trust,
   rankings, evaluations OR agent memory; stop-everything also cancels prepared orders and schedules; account deletion clears memory, credits and prepared orders;
   nobody but the person can approve a prepared order. Add one test for each that is missing.
4. Frozen: AI prompts, hidden cards, random draws, recordings, recording keys, the 13 examples and the six specialists.
   `vouch demo` in recorded mode must still start without a key, in about 30 seconds, and give the numbers in README (impersonation 82 to 82, fake reviews 74 to 74, bad work 93 to 66, 53, 73).
5. Run every test, split into parts that run side by side, plus mypy, ruff check, ruff format --check, and the three attacks. Fix real failures at the cause. Never weaken a test.
6. Set up the environment with `uv sync --all-extras` in this worktree (its own .venv). Use port 8026 for any server. Do not touch port 8016.
7. Commit. Write `.planning/workers/14_release/report.md`: what conflicted, what you chose, what you ran with real results, and what is not verified. Update AGENTS.md: replace "Never add a way for an agent to pay, order, book, send messages or delete." with "An agent may only prepare an order or booking. It is placed, in the sandbox, by the person's approval. No agent can pay, send messages or delete."
