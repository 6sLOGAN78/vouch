# Rules for workers 10, 11 and 12
- Work only in this worktree. Read AGENTS.md, SPEC.md sections 22 to 28 and docs/OPERATIONS.md first.
- Backend only. Do not change how any page looks. Give the screens clean, documented JSON to read and add the types to `web/lib` only if a type file already mirrors the API.
- FROZEN: existing AI prompts, hidden test cards, random draws, existing agents' instructions, the number and order of model calls, recording keys, `recordings/`, and the text of the existing examples. In recorded mode every existing example must replay exactly as today.
- No network, paid call or container in tests. Never read `.env`. Never log or send prompts, private text, tokens or email addresses.
- Use well-known tools, not home-made ones. Look up current official documentation, pin exact versions, add licences to THIRD_PARTY.md. Copy no code from other projects.
- Database changes are one new function appended to `MIGRATIONS`. Other workers do the same, so keep yours self-contained and never edit an existing one.
- Smallest complete change with tests. Simple enough for one developer to explain in a live call.
- Finish within 60 minutes. Commit in the worktree if git allows, never push. Write report.md in your folder: what works, how to try it, the JSON of each new route, what was not tested.
- Done when `ruff check`, `ruff format --check`, `mypy src` and the whole pytest suite pass.
