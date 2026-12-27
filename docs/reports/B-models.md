# Ticket B — model client and card review

## Working
- `OpenRouter(client, api_key, ...)` implements `ModelClient.ask` with strict JSON, local validation, safe errors, timeout, jitter, Retry-After and one repair.
- `review_cards` sends one shuffled batch of misses with temporary IDs. It checks every answer before an atomic write. Judge and Breaker use independent prompts and files.
- `ReplayStore(directory)` hashes role, model, version, instructions, needs and typed card content. Missing replay data raises `MissingRecording` without calling a provider.
- T22 passes through the review boundary. A slow model exhausts two retries, raises a clear error and leaves no recording.
- Tests cover private error text, concurrent file updates, failed replacement, eight budget workers and a single recovery probe.

## Integration decisions
- Share a `CircuitBreaker` across job clients. Three failed calls pause a model for 30 seconds by default. A probe gets one HTTP attempt.
- Pass `budget=Budget(path, daily_cost_limit_usd, calls_per_job)`, `job_id`, a conservative USD `worst_case_cost` per attempt and a `stopped` callback for hosted calls. The host selects allowed models and supplies these settings.
- Count every HTTP attempt, including repairs. Charge the upper bound if usage is unknown. Costs reset at UTC midnight. Job counts survive midnight and restart. Files use Linux directory locks.
- Two transient retries are shared across the original and repair. If Retry-After exceeds the timeout, stop instead of retrying early.
- Reject contradictory answers for identical cards because one content key cannot replay both. Duration is in seconds.
- The provider form is an `answers` array of flat rows with `card_id`. Review returns the specified ID-to-answer mapping. No fixed contract changes or conflicts found.

## Verification
Ran from the worktree with `"/home/logan78/Desktop/dumroo hackathon/.venv/bin/python" -m` and the following arguments.

```text
pytest
................................................................         [100%]
64 passed in 0.26s
ruff format --check src/vouch_llm tests/models
13 files already formatted
ruff check src/vouch_llm tests/models
All checks passed!
mypy --strict src/vouch_llm tests/models
Success: no issues found in 13 source files
```

## Outside this run
- All HTTP calls used MockTransport. No live model evaluation, real recordings, host process or server job-state transition was run. The runner must handle the terminal ModelError.
- Only synthetic inputs are supported. The recording filter catches common secret, contact and ID patterns. It cannot identify every personal detail in free text.
