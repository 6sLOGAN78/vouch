import json

import pytest

from vouch_server.platform import logs


def test_t21_redaction(capsys: pytest.CaptureFixture[str]) -> None:
    secrets = ["sk-or-v1-fake", "Bearer fake", "a@example.com", "Cookie: sid=fake", "aB7_" * 10]
    token = logs.start_request("req_1")
    try:
        logs.bind(job_id="job_1", agent_id="ag_1")
        logs.configure("WARNING")
        logs.log("quiet")
        logs.log(
            "refused",
            "warning",
            password="planted",
            reason="bad\nline",
            nested=[{"app_token": "planted", "prompt": "planted", "model_reply": "planted"}, *secrets],
        )
        logs.log("recursive", other=object(), level="debug")
    finally:
        logs.reset(token)
        logs.configure("info")
    (line,) = capsys.readouterr().out.splitlines()
    assert all(s not in line for s in [*secrets, "planted"])
    row = json.loads(line)
    assert row["level"] == "warning" and row["reason"] == "bad\nline"
    assert [row[k] for k in ("request_id", "job_id", "agent_id")] == ["req_1", "job_1", "ag_1"]
    logs.log("next", exception=Exception("private"))
    assert "job_id" not in json.loads(capsys.readouterr().out)
    cycle: list[object] = []
    cycle.append(cycle)
    logs.log("broken", reason=cycle)
