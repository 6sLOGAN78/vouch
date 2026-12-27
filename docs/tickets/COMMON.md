# Rules for every ticket
Read SPEC.md, AGENTS.md, docs/CONTRACT.md and web/lib/types.ts first. The contract is fixed: if it seems wrong, write the concern in your report, do not change it.
- This is a product meant to outlive the hackathon. Small modules, clear names, types everywhere, no dead code, no placeholder text, no "TODO", no pretend success.
- The owner must be able to explain and change every line in a live call. Prefer 20 obvious lines over 8 clever ones. Comment only the "why".
- Touch only the files your ticket names. Do not edit SPEC.md, AGENTS.md, IDEA-LOG.md, or another track's files.
- Never read or print any `.env` file. Never put a real key, password or email in code, tests or logs. Use example.com and planted fakes.
- Do not use the network. Do not commit; the orchestrator reviews and commits.
- Python: run tools with `"/home/logan78/Desktop/dumroo hackathon/.venv/bin/python" -m pytest` (or ruff, mypy) from your worktree. If a package is not there yet, wait a minute and retry.
- Tests must be able to fail: check the behaviour in the SPEC, not your own implementation. Keep the whole suite under 30 seconds. Use the injectable clock, never sleep.
- Finish with a report in `docs/reports/<ticket>.md`, at most 40 lines: what works, exact test output, what is not done, any concern about the contract.
