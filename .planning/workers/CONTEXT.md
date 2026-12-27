# Small-model workers

Small, well-defined jobs go to a small model (Haiku). Claude Opus keeps the core engine, security and every review.
Each folder here is one job. A worker reads its own `CONTEXT.md` and the files named there, nothing else.

| Folder | Job |
|---|---|
| `01_rule-tests/` | Tests for identity, permissions and hiring |
| `02_credits/` | `THIRD_PARTY.md` and the skill list in `AGENTS.md` |

## Rules for every worker
- Create or edit only the files listed under **Outputs**. Never open `.env`. No network, no commits, no new packages.
- Keep it small and obvious. No helpers "for later".
- If a test shows a real bug in the product, do not change the product or bend the test. Report it.
- Finish by writing `output/report.md`: what was done, the exact check output, and anything found.

## Check
The orchestrator reads the diff, reruns the check, then writes `check.md`: `pass`, or `fail: <why>`.
