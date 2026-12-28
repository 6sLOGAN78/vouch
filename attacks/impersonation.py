"""SPEC 10.1: five ways to pretend to be someone else.

uv run python -m attacks.impersonation
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from attacks import lab
from vouch_network.client import unpack


def run(log_level: str = "CRITICAL") -> dict[str, Any]:
    with lab.Lab(log_level) as net:
        maker = net.trusted("plan-co", "trip.plan")
        nitpick = net.trusted("north-loop", "trip.break")
        judge = net.trusted("judge-co", "trip.judge")
        attacker = net.join("shadow-co", "trip.break")

        # Someone listening on the wire keeps one of Nitpick's real, signed results.
        heard: list[httpx.Request] = []
        nitpick.client.http.event_hooks = {"request": [heard.append], "response": []}
        net.jobs([net.person("asha")], [maker, nitpick, judge])
        real = next(r for r in heard if r.url.path.endswith("/result"))

        # Nitpick's next job stays open: this is what the attacker wants to answer for.
        ravi = net.person("ravi")
        job_id = net.ask(ravi)
        maker.step()
        seat = nitpick.client.post("/v1/jobs/claim", {"agent_id": nitpick.id})["assignment"]
        answer = {
            "job_id": job_id,
            "assignment_id": seat["assignment_id"],
            "revision": seat["revision"],
            "work": {"cards": [lab.truthful(card) for card in seat["input"]["cards"]]},
        }
        path = f"/v1/jobs/{job_id}/result"
        before, started = net.agent(nitpick), net.agent(attacker)

        sent_to = net.http()

        def resend(url: str, body: bytes) -> None:
            unpack(sent_to.post(url, content=body, headers=dict(real.headers)))

        def moved() -> None:
            body = {**json.loads(real.content), "job_id": job_id}
            resend(path, json.dumps(body).encode())

        unknown = "sender not identified, no penalty"
        steps = []
        for attempt, want, send, note in (
            (
                "Submit as Nitpick, signed with the attacker's own key",
                "BAD_SIGNATURE",
                lambda: attacker.client.post(path, {"agent_id": nitpick.id, **answer}),
                unknown,
            ),
            (
                "Send one of Nitpick's real messages a second time",
                "REPLAYED_NONCE",
                lambda: resend(real.url.path, real.content),
                unknown,
            ),
            ("Change the job ID in a real signed message", "BAD_SIGNATURE", moved, unknown),
            (
                "Sign correctly, but for the job that was given to Nitpick",
                "WRONG_ASSIGNMENT",
                lambda: attacker.client.post(path, {"agent_id": attacker.id, **answer}),
                "the signature shows who sent it",
            ),
        ):
            code, words = lab.refusal(send)
            response = f"{words} ({note})" if code == want else words
            steps.append(lab.step(attempt, response, code=code, blocked=code == want))

        lookalike = net.person("mallory")
        reply = lookalike.post("/v1/owners", json={"name": "n0rth-loop"}).json()
        steps.append(
            lab.step(
                "Register the look-alike developer name n0rth-loop",
                reply.get("title", "Accepted"),
                code=reply.get("code", ""),
                blocked=reply.get("code") == "NAME_TOO_SIMILAR",
            )
        )

        caught = net.agent(attacker)
        steps.append(
            lab.step(
                "Carry on working after being traced",
                f"The attacking agent is now {caught['status']}",
                blocked=caught["status"] == "suspended",
            )
        )
        after = net.agent(nitpick)
        steps.append(
            lab.step(
                "Damage Nitpick's reputation along the way",
                f"Nitpick's trust was {before['trust']} and is {after['trust']}",
                blocked=after["status"] == "active"
                and before["level"] == after["level"] == 1
                and before["trust"] == after["trust"],
            )
        )
        return lab.report(
            "impersonation",
            "Impersonation",
            "Pretend to be Nitpick, a trusted reviewer, or pass for its developer.",
            steps=steps,
            trust=[
                lab.trust_row(nitpick.name, before, after, f"After the attempts, Nitpick is {after['status']}"),
                lab.trust_row(attacker.name, started, caught, f"The attacker is {caught['status']}"),
            ],
            still_gets_through=[
                "A stolen signing key or owner token works as its owner until it is revoked or the agent is stopped."
            ],
            extra=[{"label": "Messages with no provable sender", "value": "No agent is penalised for them"}],
        )


if __name__ == "__main__":
    lab.main(run)
