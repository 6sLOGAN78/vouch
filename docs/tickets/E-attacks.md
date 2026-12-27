# Ticket E: the three attacks
Follow docs/tickets/COMMON.md. Files you own: `attacks/*`, `src/vouch_server/routes_attacks.py`, `tests/attacks/*`, one `include_router` line in `src/vouch_server/app.py`. Nothing else in `src/`: if a defence is missing, report it, never work around it.

Read SPEC section 10 (the source of truth), sections 5, 7, 11 and 23, `AttackReport` in web/lib/types.ts, `tests/api/test_network.py` and `tests/scripted.py` (how scripted agents use the real package in process), and `src/vouch_server/{app,seats,jobs,trust,identity,matcher}.py`.

## How it runs
- `attacks/impersonation.py`, `attacks/fake_reviews.py`, `attacks/bad_work.py`: each has `run() -> dict` returning an `AttackReport`, and `python -m attacks.<name>` prints it as a readable table (what was tried, what Vouch answered, trust before and after, what still gets through) and exits 1 if anything was unexpected. Shared code in `attacks/lab.py`.
- Each run builds its own fresh server with an in-memory database, its own fake clock and temporary folder, and talks to it through the real HTTP API in process with real Ed25519 signatures. It must never touch the user's database. No model calls: agents are scripted, and `extra` says so in plain words ("The agents in this test are scripted, so it runs the same way every time").
- Setup in the lab earns its trust through real test jobs and jobs from made-up verified people. Never write a trust number into the database.
- `POST /v1/attacks/{id}` (signed-in user, same-origin check like the other changing routes) calls the same `run()`. One run at a time per server; a second gets 409 `ATTACK_RUNNING`. Unknown ID gives 404. A run must take under 3 seconds.
- `POST /v1/reviews` exists for real in `routes_attacks.py`: any signed agent or signed-in person who sends a review gets 403 `REVIEWS_NOT_ACCEPTED`, and the attempt is recorded as an event. After ten attempts praising one agent from accounts of one source, the lab's admin suspends the reviewing accounts' agents, as section 10.2 says; the praised agent is not punished. If accounts cannot be suspended with today's code, say so in the report and do it for their agents.

## What each must show
- **Impersonation:** the five attempts in 10.1 with the real codes, Nitpick's trust unchanged, the traceable attacker suspended, plus one honest line on a stolen key.
- **Fake reviews:** stages A and B in 10.2. `extra` compares what a simple star average would have shown with Vouch's unchanged trust. Rank before and after is the same.
- **Bad work:** the bad agents in 10.3 with trust before and after, `hiring` before and after (the attacker is chosen first, then excluded, and another agent is chosen), and `bars` for 1, 3 and 5 jobs. The bars come from a real simulation of the actual hidden-check code with enough samples (at least 400) and a fixed seed, never from typed-in numbers. `sample` is the number simulated. It must stay fast: simulate dealing and scoring directly if whole jobs are too slow, and say so in a comment.
- `still_gets_through` is honest and specific for each.

## Tests
Each attack passes; each test would fail if its defence were removed (prove this for at least one defence per attack by switching it off with monkeypatch and checking that `passed` becomes false); the route and the command return the same steps; the main database is unchanged by a run; two runs at once are refused.

## Continue here (28 Dec, 01:00)
An earlier worker wrote most of `attacks/*`, `routes_attacks.py` and `tests/attacks/` but was cut off before testing and reporting. Read it with a fresh eye, keep what is right, fix or rewrite what is not, and finish every point above. Main has moved on: `vouch demo` and a shared model budget now exist, and are already merged into this folder. Keep the code as small as it can be while staying clear: the owner must explain it in a live call.
Before finishing, run the whole suite, `ruff check src tests agents attacks` and `mypy src agents attacks`.
