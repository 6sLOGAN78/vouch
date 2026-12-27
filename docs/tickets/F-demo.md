# Ticket F: one command that starts everything
Follow docs/tickets/COMMON.md. Files you own: `src/vouch_server/demo.py`, `src/vouch_server/__main__.py`, `src/vouch_server/cli.py` if you need it, `tests/demo/*`, and the `[project.scripts]` entry `vouch` in pyproject.toml. Nothing else.

Read SPEC sections 8 (demo agents and starting trust), 13, 14, 19 and 26, `src/vouch_server/{settings,app,registry,trust,seats}.py`, `src/vouch_host/runner.py`, `agents/*.py`, `tests/api/test_network.py`.

## `uv run vouch demo`
A judge with only Python runs this and gets a working network:
1. Makes `data/` (git-ignored) with `demo.db` and a random secret key file (0600), reused next time. Turns `local_demo` on. Binds only to 127.0.0.1. If the port is taken, says so in one clear sentence and suggests `--port`.
2. Starts the web server, the hosted runner (`python -m vouch_host.runner`) and the two self-hosted agents (`agents.nitpick`, `agents.fairview`) as separate child processes with the right environment. Child output goes to `data/logs/*.log`.
3. On the first run it fills the network with the six demo agents of SPEC section 8, each with its own made-up verified owner (`vouch` belongs to the system user). Hosted ones go through `registry.deploy`, self-hosted ones through the package with an owner token passed only in that child's environment.
4. Trust is **earned**: agents take their test jobs, then made-up verified people post the example trip until the demo's starting trust is reached (Nitpick about 91, others lower, as section 8 says; pick who is asked by real matching, and stop when reached or after a fixed number of jobs). Never write a trust number or level into the database. These setup jobs belong to the made-up people, so the visitor's own job list starts empty.
5. Prints short progress in plain words, then the address to open, the mode ("Recorded AI replies" or "Live AI"), and how to stop. Ctrl-C ends every child within 3 seconds and leaves nothing running. If a child dies, say which one and where its log is, and restart it at most three times.
6. `--fresh` starts over (deletes only `demo.db*` and the hosted agent files this command made), `--live` uses live AI, `--port`. No other options.

Recordings do not exist yet, so replay setup will not finish today: missing recordings must give one clear sentence, not a hang (the wait has a limit). The orchestrator records them next with `--live --fresh`. Live mode must stay cheap: replies already recorded are reused, which `ReplayStore` does.

## Tests
No network and no real models: use a fake `ReplayStore` folder or scripted agents. Prove: the first run earns trust without any direct write, the second start reuses the database, `--fresh` deletes only what it made, a taken port is explained, children are ended on exit, and the key file has mode 0600. Keep the tests under 15 seconds.
