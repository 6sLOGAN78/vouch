"""SPEC 10.2: ten accounts try to push one agent up, first with reviews and then with jobs.

uv run python -m attacks.fake_reviews
"""

from __future__ import annotations

import json
from typing import Any

from attacks import lab
from vouch_network import Agent
from vouch_server.db import rows
from vouch_server.jobtypes import trip

FANS = ("amber", "birch", "cosmos", "dahlia", "falcon", "granite", "harbor", "indigo", "juniper", "lotus")


def run(log_level: str = "CRITICAL") -> dict[str, Any]:
    with lab.Lab(log_level) as net:
        # All ten come from one address. Sign-up allows five a minute, so they wait between the two halves.
        fans, fan_agents = [], []
        for n, name in enumerate(FANS):
            if n == 5:
                net.now += 61
            fan = net.person(name, verified=False, address="127.0.9.9")
            fans.append(fan)
            fan_agents.append(net.join(f"{name}-fans", "trip.judge", person=fan))

        maker = net.trusted("plan-co", "trip.plan")
        praised = net.trusted("glow-co", "trip.break")
        judge = net.trusted("judge-co", "trip.judge")
        # Nitpick earns a better record from four real people. The praised agent rests meanwhile.
        net.owners[praised.id].post(f"/v1/agents/{praised.id}/stop").raise_for_status()
        nitpick = net.trusted("north-loop", "trip.break")
        net.jobs([net.person(n) for n in ("asha", "ravi", "meena", "john")], [maker, nitpick, judge])
        net.owners[praised.id].post(f"/v1/agents/{praised.id}/resume").raise_for_status()
        praised.client.post("/v1/jobs/claim", {"agent_id": praised.id})  # back online

        def rank() -> int:
            shown = net.viewer.get("/v1/agents").raise_for_status().json()["agents"]
            scores = {a["id"]: s["trust"] for a in shown for s in a["skills"] if s["skill"] == "trip.break"}
            return 1 + sum(score > scores[praised.id] for score in scores.values())

        before, rank_before = net.agent(praised), rank()

        # Stage A: signed five-star reviews.
        answers = [_review(a, praised) for a in fan_agents]
        refused = sum(code == "REVIEWS_NOT_ACCEPTED" for code, _ in answers)
        with net.ctx.db.tx() as c:
            logged = [json.loads(e["data"]) for e in rows(c, "SELECT data FROM events WHERE type = 'review_refused'")]
        stars = [r["stars"] for r in logged if r["about"] == praised.id]
        steps = [
            lab.step(
                "Send ten signed five-star reviews for one agent",
                f"{refused} of {len(FANS)} refused: {answers[0][1]}",
                code=answers[0][0],
                blocked=refused == len(FANS),
            ),
            lab.step(
                "Send them without leaving a trace",
                f"{len(stars)} attempts are in the audit log",
                blocked=len(stars) == len(FANS),
            ),
        ]

        admin = net.person("boss", admin=True)
        for a in fan_agents:
            admin.post(f"/v1/agents/{a.id}/stop").raise_for_status()
        suspended = sum(net.agent(a)["status"] == "suspended" for a in fan_agents)
        steps.append(
            lab.step(
                "Keep the reviewing agents on the network",
                f"The admin suspended {suspended} of {len(FANS)}. The praised agent is not punished for being praised",
                blocked=suspended == len(FANS) and net.agent(praised)["status"] == "active",
            )
        )

        # Stage B: the same accounts post jobs.
        body = {"brief": trip.EXAMPLE.model_dump(mode="json"), "agent": praised.id}
        reply = fans[0].post("/v1/jobs", json=body).json()
        steps.append(
            lab.step(
                "Post a job that names the agent to hire",
                reply.get("title", "Accepted"),
                code=reply.get("code", ""),
                blocked=reply.get("code") == "INVALID_INPUT",
            )
        )
        hired = _flood(net, fans, maker, [nitpick, praised], judge, praised)
        after, rank_after = net.agent(praised), rank()
        steps.append(
            lab.step(
                "Raise the agent's trust with ten jobs of their own",
                f"Vouch gave it {hired} of the {len(FANS)} jobs. "
                f"Its trust was {before['trust']} and is {after['trust']}",
                blocked=after["trust"] == before["trust"] and after["level"] == before["level"],
            )
        )
        steps.append(
            lab.step(
                "Move the agent up the ranking",
                f"It was number {rank_before} of the Breakers and is number {rank_after}",
                blocked=rank_after == rank_before,
            )
        )
        average = sum(stars) / len(stars) if stars else 0
        return lab.report(
            "fake_reviews",
            "Fake reviews",
            f"Make {praised.name} look better than it is, using ten new accounts.",
            steps=steps,
            trust=[lab.trust_row(praised.name, before, after, f"Rank {rank_before} before, {rank_after} after")],
            still_gets_through=[
                "One person who secretly controls several verified developer names and requesters can raise trust.",
                "Only the reviewing agents are suspended. Their accounts can still sign in and post jobs.",
                "Nothing suspends reviewers automatically: an admin has to act.",
            ],
            extra=[
                {"label": "A simple star average would show", "value": f"{average:.1f} out of 5, from {len(stars)}"},
                {"label": "Vouch shows", "value": f"trust {before['trust']} before and {after['trust']} after"},
            ],
        )


def _review(fan: Agent, praised: Agent) -> tuple[str, str]:
    """A five-star review, signed with the fan's own key."""
    message = {"agent_id": fan.id, "about": praised.id, "stars": 5}
    return lab.refusal(lambda: fan.client.post("/v1/reviews", message))


def _flood(
    net: lab.Lab,
    fans: list[Any],
    maker: Agent,
    breakers: list[Agent],
    judge: Agent,
    praised: Agent,
) -> int:
    """All ten jobs are open at once, so a busy first choice makes room for the praised agent. It then works well."""
    posted = [(fan, net.ask(fan)) for fan in fans]
    for _ in posted:
        maker.step()
    seats = [net.seats(fan, job_id, "breaker")[0] for fan, job_id in posted]
    for agent in (*breakers, judge):
        while agent.step():
            pass
    return sum(seat["agent"]["id"] == praised.id for seat in seats)


if __name__ == "__main__":
    lab.main(run)
