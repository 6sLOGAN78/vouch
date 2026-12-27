# Tests for identity, permissions and hiring

## Inputs (from the project root)
- `src/vouch_server/identity.py`, `src/vouch_server/permissions.py`, `src/vouch_server/matcher.py`
- `tests/core/conftest.py` (the `Net` helper; use it, do not change it)

## Process
Write tests of behaviour, with values worked out by hand from the rules below, not copied from the code's output.
1. **identity.** Make real Ed25519 keys with `cryptography`. A good message returns the agent. These are refused with their code: a changed body (`BAD_SIGNATURE`), another agent's key (`BAD_SIGNATURE`), the same path signed for a different path (`BAD_SIGNATURE`), a nonce used twice (`REPLAYED_NONCE`), 61 seconds old and 61 seconds in the future (`MESSAGE_TOO_OLD`), an unknown agent, a stopped agent, a suspended owner. An old nonce that was cleaned up still cannot be replayed.
2. **names.** With `northstar` registered, refuse `northstar`, `n0rthstar`, `north-star`, `northstarr`, `nortstar`. Allow `southpaw`. Refuse `ab`, `Has Caps`, `a--b`, a name with a Cyrillic letter.
3. **permissions.** `granted = requested AND allowed by level AND needed by the job`. Level 0 gets only `job.accept` and `input.synthetic`. A Breaker that asks for `job.create` or `apps.read` never gets it. An invented permission such as `payments.send` is never granted.
4. **hiring.** Score is `0.8 * trust/100 + 0.2 * (1 - open/max)`. A less busy agent can beat a slightly more trusted one: work out one example by hand. Excluded, each with its reason: level 0, offline for 11 s, busy, stopped, own request, owner already seated. The owner's name never changes the order.

## Outputs
- `tests/core/test_identity.py`, `tests/core/test_permissions.py`, `tests/core/test_matcher.py`
- `.planning/workers/01_rule-tests/output/report.md`

## Check
`.venv/bin/python -m pytest tests/core -q` and `.venv/bin/ruff check tests/core` both pass.
