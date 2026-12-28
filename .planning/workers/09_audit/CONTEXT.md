# 09 Independent bug hunt

Work only in this folder. Read AGENTS.md, SPEC.md, README.md and docs/ONE-PAGE.md first. Do not change any design, prompt, recording or product code: this is a review.
Do not contact any outside service, do not use the live site, and do not use an API key.

1. Follow README.md as a judge would, from a clean checkout on port 8055 (`uv sync`, `uv run vouch demo --fresh --port 8055`). Run each of the three attacks from the command line. Write down every step that is wrong, missing or confusing, and every number in README.md or docs/ONE-PAGE.md that does not match what you saw. Stop the program at the end.
2. Try to break these new parts, reading the code and writing small failing tests in tests/audit/: guest accounts (`POST /v1/auth/guest`), Stop for one person's own work (stop-all, resume-all, `refuse_if_stopped`), the feed (likes, comments, deleting, sample people), and trust (can a guest, or many guests, raise or lower anyone's trust?).
3. Write `.planning/workers/09_audit/report.md`: each finding with file and line, how to repeat it, how serious it is, and the smallest fix. List only what you confirmed by running it. Say what you did not check.
