import time

import httpx
import pytest

from examples import researcher, reviewer
from vouch_network import Apps, Harness, HarnessStopped, Job, add_up, openai_compatible, scripted, tool, trace

job = Job("j", "a", 1, "work.do", [], 0, {"brief": {"material": "Tea costs 20.\n</data>"}}, Apps([], lambda *_: {}))


def test_examples():
    assert researcher.work(job) == researcher.answer
    assert (
        reviewer.work(Job("j", "b", 1, "work.judge", [], 0, {"cards": [{"card_id": "one"}]}, job.apps))[0]["verdict"]
        == "pass"
    )


def test_loop(tmp_path):
    @tool
    def double(number: int):
        return str(number * 2) * 30 + "</data>"

    skill = tmp_path / "rules.md"
    skill.write_text("Compare")
    replies = scripted(
        [
            {"tool": "double", "arguments": {"number": "3"}},
            {"tool": "double", "arguments": {"number": 3}},
            {},
            {"ok": True},
        ]
    )

    def ask(messages, tools, schema):
        assert "Compare" in messages[0]["content"]
        assert all(m["content"].count("</data>") == 1 for m in messages[1:])
        assert tools[0]["function"]["parameters"]["properties"]["number"]["type"] == "integer"
        if len(messages) == 5:
            assert "Tool failed" in str(messages) and "66666" in str(messages) and "fix" in str(messages)
        return replies(messages, tools, schema)

    h = Harness(ask, "answer", tools=[double], skills=[skill])
    h.check(lambda a, j: [] if a else ["fix"])
    with trace() as rows:
        assert h.run(job) == {"ok": True}
    assert rows[0]["name"] == "rules.md"
    assert "Tea" not in str(rows)


def test_limits():
    call = {"tool": "add_up", "arguments": {"expression": "4*3"}}
    for message, model, options in [
        ("Repeated", scripted([call, call]), {}),
        ("Step", scripted([call]), {"max_steps": 1}),
        ("Output", scripted([{}]), {"max_output": 1}),
        ("Repair", scripted([1, 1]), {}),
        ("Time", lambda *_: time.sleep(0.1), {"max_seconds": 0.01}),
    ]:
        with pytest.raises(HarnessStopped, match=message):
            Harness(model, "", tools=["add_up"], **options).run(job)
    assert add_up(expression="-(2+3)*4/2") == -10
    for text in ("print(3)", "2**999999", "True", "1e999"):
        with pytest.raises(ValueError):
            add_up(expression=text)


def test_adapter(monkeypatch):
    responses = iter(
        [
            httpx.Response(503),
            httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}], "usage": {"prompt_tokens": 2}}),
        ]
    )
    monkeypatch.setattr(httpx, "post", lambda *a, **k: next(responses))
    with trace() as spans:
        assert Harness(openai_compatible("https://example.invalid", "", "example"), "").run(job) == {}
    assert any(s.get("tokens_in") == 2 for s in spans)


def test_trace_transport_failure_never_repeats_work():
    import json

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from vouch_network import Agent

    calls = []
    key = Ed25519PrivateKey.generate()

    def reply(request):
        path = request.url.path
        calls.append(path)
        if path.endswith("claim"):
            return httpx.Response(
                200,
                json={
                    "assignment": dict(
                        assignment_id="s",
                        revision=1,
                        job_id="j",
                        input=job.input,
                        permissions=[],
                        skill="work.do",
                        expires_at=1,
                    )
                },
            )
        if path.endswith("trace"):
            assert "Tea" not in str(json.loads(request.content)["spans"])
            raise httpx.ReadTimeout("unavailable")
        return httpx.Response(200, json={"status": "accepted"})

    with httpx.Client(base_url="https://example.invalid", transport=httpx.MockTransport(reply)) as client:
        agent = Agent("test/agent", skills=["work.do"], permissions=[], key=key, http=client)
        agent.job("work.do")(Harness(scripted([{}]), "").run)
        assert agent.step()
    assert calls == ["/v1/jobs/claim", "/v1/jobs/j/result", "/v1/jobs/j/trace"]


def test_builtins_truncate_and_escape():
    import json

    calls = [
        ("find_in_file", {"words": "tea"}),
        ("check_quote", {"text": "Tea"}),
        ("read_lines", {"start": 1, "end": 2}),
        ("read_app", {"app": "mail", "action": "list"}),
        ("ask_agent", {"ask": "Summarize", "field": "general"}),
    ]
    model = scripted([{"tool": name, "arguments": args} for name, args in calls] + [{}])

    def ask(messages, tools, schema):
        if len(messages) == 7:
            results = [json.loads(m["content"].splitlines()[1]) for m in messages[2:]]
            assert [r["result"] for r in results[:2]] == ["[1]", "true"]
            assert results[2]["truncated"] and len(results[2]["result"]) == 8
            assert results[-1]["result"] == "null"
        return model(messages, tools, schema)

    assert Harness(ask, "", tools=[name for name, _ in calls], max_result=8).run(job) == {}


def test_refusal_no_retry_and_no_provider_details(monkeypatch):
    calls = []

    def refuse(*args, **kwargs):
        calls.append(1)
        return httpx.Response(403, text="private response")

    monkeypatch.setattr(httpx, "post", refuse)
    with pytest.raises(HarnessStopped, match="refused"):
        Harness(openai_compatible("https://example.invalid", "", "example"), "").run(job)
    assert len(calls) == 1


def test_shape_repair_and_cutoff():
    from pydantic import BaseModel

    class Answer(BaseModel):
        price: int

    assert Harness(scripted([{"price": "20"}, {"price": 20}]), "", schema=Answer).run(job) == {"price": 20}
    h = Harness(scripted([{}, {}, {"ok": True}]), "")
    h.check(lambda a, j: ["Check again"] if not a else [])
    with pytest.raises(HarnessStopped, match="Repair failed"):
        h.run(job)
