# 01_rule-tests report

## Done
- tests/core/test_identity.py: real Ed25519 keys; good message accepted; refused BAD_SIGNATURE (changed body, other key, same signature on another path), REPLAYED_NONCE, MESSAGE_TOO_OLD (61 s old and 61 s future), UNKNOWN_AGENT, AGENT_STOPPED (stopped agent, suspended owner); old nonce removed by forget_old_nonces still refused (MESSAGE_TOO_OLD).
- tests/core/test_permissions.py: level 0 limited to job.accept and input.synthetic; breaker never gets job.create or apps.read; invented payments.send never granted; a permission not requested is not granted; missing() reports job.create.
- tests/core/test_matcher.py: hand-worked example (A trust 90, 3 of 4 open = 0.77; B trust 80, 0 of 4 open = 0.84; B chosen); exclusions with reasons: level 0, offline 11 s, busy, stopped, own request, owner already seated; owner-name swap does not change order.

## Check output
pytest tests/core -q: ........................................................................ [ 94%]
....                                                                     [100%]
76 passed in 0.22s
ruff check tests/core: All checks passed!

## Findings
- No real bug found in identity.py, permissions.py or matcher.py against the brief.
- Note (not a failing test): permissions.grant() adds input.synthetic to the requested set (permissions.py line 29, `asked = requested | {"input.synthetic"}`), so a test job whose agent asked only for job.accept is granted input.synthetic too. This contradicts the literal rule "granted = requested AND ...". It may be intentional; left untested and unchanged. Please decide.
