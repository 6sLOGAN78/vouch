"""SPEC 10.2: ten accounts try to push one agent up, first with reviews and then with jobs.

uv run python -m attacks.fake_reviews
"""

from __future__ import annotations

import json
from typing import Any

from fastapi.testclient import TestClient

from attacks import lab
from vouch_network import Agent
from vouch_server.core.db import rows
from vouch_server.jobs.types import trip

FANS = ("amber", "birch", "cosmos", "dahlia", "falcon", "granite", "harbor", "indigo", "juniper", "lotus")
SOURCE = "127.0.9.9"


def run(log_level: str = "CRITICAL") -> dict[str, Any]:
    with lab.Lab(log_level) as net:
        # All ten come from one address. Sign-up allows five a minute, so they wait between the two halves.
        fans, fan_agents = [], []
        for n, name in enumerate(FANS):
            if n == 5:
                net.now += 61
            fan = net.person(name, verified=False, address=SOURCE)
            fans.append(fan)
            fan_agents.append(net.join(f"{name}-fans", "trip.judge", person=fan, address=SOURCE))

        maker = net.trusted("plan-co", "trip.plan")
        judge = net.trusted("judge-co", "trip.judge")
        nitpick = net.trusted("north-loop", "trip.break")
        net.jobs([net.person(n) for n in ("asha", "ravi", "meena", "john")], [maker, nitpick, judge])
        praised = net.trusted("glow-co", "trip.break")

        def rank() -> int | None:
            # Compare the actual shortlists for the same trip, with both agents idle.
            job_id = net.ask(net.viewer)
            maker.step()
            choices = net.seats(net.viewer, job_id, "breaker")[0]["candidates"]
            net.viewer.post(f"/v1/jobs/{job_id}/stop").raise_for_status()
            eligible = [a["agent_id"] for a in choices if not a["excluded"]]
            return eligible.index(praised.id) + 1 if praised.id in eligible else None

        before, rank_before = net.agent(praised), rank()

        # Stage A: signed five-star reviews.
        stars = [5 for _ in fan_agents]
        answers = [_review(a, praised, rating) for a, rating in zip(fan_agents, stars, strict=True)]
        refused = sum(code == "REVIEWS_NOT_ACCEPTED" for code, _ in answers)
        logged = _moderate(net, praised, fan_agents)
        steps = [
            lab.step(
                "Send ten signed five-star reviews for one agent",
                f"{refused} of {len(FANS)} refused: {answers[0][1]}",
                code=answers[0][0],
                blocked=refused == len(FANS),
            ),
            lab.step(
                "Send them without leaving a trace",
                f"{logged} five-star attempts are in the audit log",
                blocked=logged == len(FANS),
            ),
        ]

        suspended = sum(net.agent(a)["status"] == "suspended" for a in fan_agents)
        reviewed = net.agent(praised)
        steps.append(
            lab.step(
                "Keep the reviewing agents on the network",
                f"The admin suspended {suspended} of {len(FANS)}. The praised agent is {reviewed['status']}",
                blocked=suspended == len(FANS) and reviewed == before,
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
        hired = _flood(net, fans, maker, nitpick, judge, praised)
        after, rank_after = net.agent(praised), rank()
        steps.append(
            lab.step(
                "Raise the agent's trust with ten jobs of their own",
                f"Vouch gave it {hired} of the {len(FANS)} jobs. "
                f"Its trust was {before['trust']} and is {after['trust']}",
                blocked=hired > 0
                and after["jobs_done"] == before["jobs_done"]
                and after["trust"] == before["trust"]
                and after["level"] == before["level"],
            )
        )
        steps.append(
            lab.step(
                "Move the agent up the ranking",
                f"It was number {rank_before} of the Breakers and is number {rank_after}",
                blocked=rank_before is not None and rank_after == rank_before,
            )
        )
        average = sum(stars) / len(stars)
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


def _review(fan: Agent, praised: Agent, rating: int) -> tuple[str, str]:
    """A five-star review, signed with the fan's own key."""
    message = {"agent_id": fan.id, "about": praised.id, "stars": rating}
    return lab.refusal(lambda: fan.client.post("/v1/reviews", message))


def _moderate(net: lab.Lab, praised: Agent, reviewers: list[Agent]) -> int:
    """The lab admin acts on evidence of ten distinct fans from one source."""
    with net.ctx.db.tx() as c:
        events = rows(c, "SELECT actor, data FROM events WHERE type = 'review_refused'")
    by_source: dict[str, set[str]] = {}
    logged = 0
    for event in events:
        review = json.loads(event["data"])
        if review.get("about") == praised.id and review.get("stars") == 5 and review.get("source"):
            logged += 1
            by_source.setdefault(review["source"], set()).add(event["actor"])
    for names in by_source.values():
        if len({name.split("/")[0] for name in names}) >= 10:
            for agent in reviewers:
                if agent.name in names and agent.id != praised.id:
                    net.viewer.post(f"/v1/agents/{agent.id}/stop").raise_for_status()
    return logged


def _flood(
    net: lab.Lab,
    fans: list[TestClient],
    maker: Agent,
    nitpick: Agent,
    judge: Agent,
    praised: Agent,
) -> int:
    """All ten jobs are open at once, so a busy first choice makes room for the praised agent. It then works well."""
    posted = [(fan, net.ask(fan)) for fan in fans]
    for _ in posted:
        maker.step()
    for agent in (nitpick, praised, judge):
        while agent.step():
            pass
    done = [net.seats(fan, job_id, "breaker")[0] for fan, job_id in posted]
    return sum(seat["agent"]["id"] == praised.id and seat["status"] == "done" for seat in done)


if __name__ == "__main__":
    lab.main(run)
