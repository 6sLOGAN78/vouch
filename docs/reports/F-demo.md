# F: one command that starts everything

## What works
- `uv run vouch demo [--fresh] [--live] [--port N]` (also `python -m vouch_server demo`).
- `cli.py`: port check, key file (0600), four child processes, logs in `data/logs/`, restart up to three times,
  Ctrl-C/SIGTERM/SIGHUP end them. `demo.py`: the six SPEC agents and the trips that earn their trust.
- No trust number is written: test jobs, then trips by new made-up verified people, chosen by real matching.
- Rivals join after Nitpick has earned its record, so a random ID tie cannot hand them the lead.

## Real runs (fake replies through a test-only `sitecustomize`, port 8765)
- First run: ready in 10.0s. Nitpick 82, 86, 89, 91 after four trips. Wayfinder 91, Fairview 91,
  trip-team 74, second-look 74, plainspeak 74. All level 1 and online. Visitor's job list empty.
- Second run: ready in 1.5s, same numbers. A killed runner was named and restarted.
- Ctrl-C: exit 0 in 0.2-0.3s, no child left.
- `--fresh` with no recordings: one sentence and exit 1 after 21.6s.

## Tests
- `pytest tests/demo`: 10 passed, about 4s. Whole suite: 231 passed.
- `ruff check src/vouch_server tests/demo`: All checks passed. `ruff format --check`: 6 files formatted.
- `mypy` on cli, demo, __main__ and tests/demo: Success, no issues in 6 files.

## Not done
- `--live` not run (no network). Recordings still have to be made: `uv run vouch demo --live --fresh`.
- The `vouch` script entry was not run: the shared `.venv` points at the main folder. Run `uv sync` after merging.
- After the last real success run, only `logs.configure("error")` was added, to keep JSON lines off the screen.

## Concerns
- "Others lower": Wayfinder and Fairview also reach 91, because they sit on every trip with Nitpick.
- Live cost: `agents/common.py:35` calls OpenRouter with no daily budget or breaker, unlike the runner.
- `src/vouch_host/runner.py` runs every file in `data/hosted`, also ones from another database.
- Linux and macOS only (`src/vouch_llm/storage.py:3` imports `fcntl`).
