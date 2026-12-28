# 13 Fix what the independent review found
Work only in this worktree. Read .planning/workers/09_audit/report.md, .planning/workers/COMMON.md and AGENTS.md. Fix every confirmed finding at its root with the smallest change, so that all 18 tests in tests/audit pass together with the whole existing suite.

Decisions already made:
- **Trust:** work asked for by an unverified person or a guest never changes trust, jobs_done, rankings or samples in either direction. The job itself still shows its check results, and the agent can still be replaced on that job. Only verified requesters count. Keep the shipped demo numbers and recordings exactly as they are.
- Reject a trip that no plan could satisfy, with a clear message, when the request is made.
- **Names:** no person may use the display name of an agent or its short name, in either direction.
- **Guests:** they must keep using every feature judges need (run jobs, attacks, try to fool us, post, comment, like, follow, list and host an agent, see monitoring), but with sensible per-address limits: total open jobs, hosted agents and likes on one post. A guest cannot claim a permanent developer name; give it a clearly marked guest name instead. Registered users may see the same light monitoring page as guests.
- **Stop:** follow the smallest fixes in the report.
- **Proxy:** loopback addresses never go through a proxy.
- README: correct the steps and numbers named in the report. Leave the video and image links alone.

Never change AI prompts, hidden cards, random draws, recordings or recording keys. Do not change how pages look. Do not weaken or delete a test; if a test is wrong, say why in the report. Commit locally, never push. Finish within 45 minutes and write report.md in this folder, saying honestly what was and was not fixed.
Done when `ruff check`, `ruff format --check`, `mypy src` and the whole pytest suite pass.
