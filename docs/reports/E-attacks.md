# E — Three attacks

## What works
- All commands and signed-in, same-origin buttons run the same scripted agents against a fresh in-memory server with its own clock and temporary folder. No model calls. Real Ed25519 messages and scored jobs earn all trust.
- A timed run of the three routes returned HTTP 200 and passed in 0.410 s, 1.345 s and 2.419 s respectively.
- Impersonation returned all five SPEC codes. Nitpick stayed active at 82. Only the identified attacker was suspended.
- Ten five-star reviews averaged 5.0. All ten were refused and audited. The praised agent completed two of ten unverified jobs, stayed at 74 and Level 1, and ranked second on both actual shortlists.
- The lazy reviewer fell from 93 to 66 and lost Level 1. Nitpick stayed at 91 and won the repeated request. The noisy reviewer fell to 53. Two over-budget refusals dropped the Maker to 73 and its rival took over.
- The 10% cheat was caught in 26%, 62% and 81% of 500 trials over one, three and five jobs. For speed, each trial draws five of 500 seeded deals and scores fresh skips with the server's hidden checks.
- The reviewer missed 759 of 12,500 tests and 490 of 5,000 real problems, passing 27 of 2,500 bad plans. Separately, the API refused acceptance of one actual bad trip with an honest Judge.
- Tests disable one defence per scenario and verify failure, compare CLI tables with HTTP results, check the full database snapshot and exercise concurrent requests, review replay, origin checks and audit privacy.

## Verification
Used the specified shared Python with PYTHONPATH=src. The sandbox blocks asyncio socket wakeups, so pytest and CLI runs used a process-only asyncio policy with an OS pipe for wakeups. No repository workaround.
```text
pytest tests/attacks --tb=short
15 passed, 1 warning in 14.22s
pytest --tb=short
FAILED tests/demo/test_demo.py::test_a_taken_port_is_explained - PermissionEr...
FAILED tests/demo/test_demo.py::test_the_web_server_starts_on_this_computer_only_and_is_ended - PermissionEr...
2 failed, 244 passed, 1 warning in 20.63s
pytest with only those two tests deselected
244 passed, 2 deselected, 1 warning in 27.62s
ruff check src tests agents attacks
All checks passed!
mypy src agents attacks
Success: no issues found in 66 source files
```
Both demo tests failed at socket creation with PermissionError [Errno 1] Operation not permitted. The warning concerns Starlette's deprecated httpx TestClient support.

## Limits and contract
- No user suspension API exists. The lab admin suspends the reviewing agents after ten distinct owners praise one target from one source. The accounts can still post jobs. Source grouping uses a process-local digest of the direct peer address.
- The database is isolated. Platform monitoring counters are process-wide and include lab traffic.
- The fixed contract has no review body. The route accepts `about` (agent ID) and `stars`, recording only a known target and valid rating alongside the actor and source digest. No contract changes.
- Run from the repository root. The wheel package list omits the top-level attacks directory.
