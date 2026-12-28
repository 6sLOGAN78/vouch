"""Digests of the serialized requests captured on the unmodified models branch."""

import hashlib
import json
from dataclasses import asdict, replace

import httpx

from tests.host.test_planner import Model, draft, work
from tests.models.test_review import STAIRS, Reviewer
from vouch_host.planner import make_plan
from vouch_host.writer import write
from vouch_llm.openrouter import _payload


def test_request_bytes(tmp_path, monkeypatch):
    team = [dict(name=n, instructions=n) for n in ("one", "two")]
    planner = Model(draft("missing"), draft("missing"), draft())
    make_plan(planner, work(), "", team, [])
    bad = dict(title="Draft", parts=[], covers=[])
    writer = Model(bad, bad, bad)
    brief = dict(ask="Compare these", needs=["Prices"], material="A costs 2.")
    write(writer, work(brief=brief), "", team)
    reviewer = Reviewer(tmp_path)
    monkeypatch.setattr("vouch_llm.review.secrets.token_hex", lambda n: "ab" * n)
    raw = []
    respond = reviewer.respond

    def capture(request):
        raw.append(request.content)
        return respond(request)

    monkeypatch.setattr(reviewer, "respond", capture)
    reviewer.live([STAIRS])
    wire = [
        httpx.Request("POST", "https://example.invalid", json=_payload(replace(r, model="example/model"))).content
        for m in (writer, planner)
        for r in m.requests
    ] + raw
    assert (
        hashlib.sha256(b"\n".join(wire)).hexdigest()
        == "e9bcd43779d8fcc94223286d663834687046cdc8890cdcffe12483e648242513"
    )
    captured = [[m.keys, [asdict(r) for r in m.requests]] for m in (writer, planner)] + [reviewer.requests]
    hashes = [hashlib.sha256(json.dumps(x, ensure_ascii=False).encode()).hexdigest() for x in captured]
    assert hashes == [
        "2a544f60df13a4e77ab56840499b7a5e00918d5c9404b6f21f6b1dce255ecc16",
        "da54833d8916f8ad8ae00fcdd0755036e0b2c1530159616d0456af09704325ae",
        "58fe8de5aa822976be248aeee6c2831045a6eda6fd41a0fb0697f10448e58370",
    ]
