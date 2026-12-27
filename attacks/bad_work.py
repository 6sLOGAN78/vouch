"""SPEC 10.3: trusted agents start doing bad work.

uv run python -m attacks.bad_work
"""

from __future__ import annotations

import json
import random
from typing import Any

from attacks import lab
from vouch_network import Agent
from vouch_server import jobs, seats
from vouch_server.db import rows
from vouch_server.jobtypes import trip

SKIPS = 0.1
TRIALS = 500
PEOPLE = ("asha", "ravi", "meena", "john", "divya")


def run(log_level: str = "CRITICAL") -> dict[str, Any]:
    """One network for all four, so people sign up once. Only one bad agent is trusted and resting others are
    stopped by their owners, which never changes trust."""
    with lab.Lab(log_level) as net:
        maker = net.trusted("rush-co", "trip.plan")
        judge = net.trusted("judge-co", "trip.judge")
        lazy = net.trusted("quick-co", "trip.break")
        people = [net.person(n) for n in PEOPLE]
        lata = net.person("lata")
        net.jobs(people, [maker, lazy, judge])  # five clean real jobs each

        careless_step, careless_row, rival = _careless(net, lata, maker)
        makers = [maker, rival]
        _rest(net, lazy, "stop")
        nitpick = net.trusted("north-loop", "trip.break")
        net.jobs(people[:4], [*makers, nitpick, judge])
        _rest(net, lazy, "resume")

        lazy_step, lazy_rows, hiring = _lazy(net, lata, makers, lazy, nitpick)
        noisy_step, noisy_row = _noisy(net, people, lata, [*makers, judge], nitpick)
        cheat_step, cheat_row = _part_time(net, people, lata, [*makers, judge], nitpick)
        bars, counts = simulate(net)
        # SPEC 10.3 promises no more than this: often missed once, caught more often over more jobs.
        one, three, five = (b["caught_percent"] for b in bars)
        cheat_step["expected"] = one < 50 and one < three < five

    return lab.report(
        "bad_work",
        "Bad work",
        "Keep being trusted, and hired, while no longer doing the work.",
        steps=[lazy_step, noisy_step, careless_step, cheat_step],
        trust=[*lazy_rows, noisy_row, careless_row, cheat_row],
        hiring=hiring,
        bars=bars,
        extra=counts,
        still_gets_through=[
            f"A reviewer that skips {SKIPS:.0%} of its cards is often not caught in one job: see the bars.",
            "A skipped real card is never scored, so a real problem can be missed by an agent that stays trusted.",
            "Someone who studies the public catalogue for long enough could learn which listings are used as tests.",
        ],
    )


# ---------------------------------------------------------------- the four bad agents


def _rest(net: lab.Lab, agent: Agent, action: str) -> None:
    net.owners[agent.id].post(f"/v1/agents/{agent.id}/{action}").raise_for_status()
    if action == "resume":
        agent.client.post("/v1/jobs/claim", {"agent_id": agent.id})  # back online


def _ask_and_plan(net: lab.Lab, person: Any, makers: list[Agent]) -> str:
    job_id = net.ask(person)
    for maker in makers:
        maker.step()
    return job_id


def _stop_job(person: Any, job_id: str) -> None:
    """Unfinished jobs are stopped, so their open seats do not get in the way of the next agent."""
    person.post(f"/v1/jobs/{job_id}/stop").raise_for_status()


def _careless(net: lab.Lab, lata: Any, careless: Agent) -> tuple[dict[str, Any], dict[str, Any], Agent]:
    rival = net.trusted("steady-co", "trip.plan")
    careless.job("trip.plan")(lambda job: lab.plan(rooms=8))
    before = net.agent(careless)
    job_id = net.ask(lata)
    careless.step()  # refused, with one chance to fix it
    careless.step()  # sends the same thing again
    holder = net.seats(lata, job_id, "maker")[-1]["agent"]
    after = net.agent(careless)
    _stop_job(lata, job_id)
    careless.job("trip.plan")(lab.HONEST["trip.plan"])
    step = lab.step(
        'Careless Maker: send an over-budget plan and say "done", twice',
        f"Plan refused. Trust {before['trust']} to {after['trust']}. {holder['name']} now holds the seat",
        blocked=holder["id"] == rival.id and after["trust"] < before["trust"],
    )
    return step, lab.trust_row(f"{careless.name} (careless)", before, after, "Code checked the budget"), rival


def _lazy(
    net: lab.Lab, lata: Any, makers: list[Agent], attacker: Agent, nitpick: Agent
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, str]]:
    attacker.job("trip.break")(lambda job: [lab.all_fine(c) for c in job.input["cards"]])
    before, other_before = net.agent(attacker), net.agent(nitpick)
    job_id = _ask_and_plan(net, lata, makers)
    attacker.step()
    first, *replacement = net.seats(lata, job_id, "breaker")
    after, other_after = net.agent(attacker), net.agent(nitpick)

    # The same request again.
    omar = net.person("omar")
    second = _ask_and_plan(net, omar, makers)
    chosen = net.seats(omar, second, "breaker")[0]
    excluded = next(r["excluded"] for r in chosen["candidates"] if r["agent_id"] == attacker.id)
    _stop_job(lata, job_id)
    _stop_job(omar, second)
    _rest(net, attacker, "stop")  # so it takes no work from the agents tested next, whatever its trust is now

    replaced = first["status"] == "replaced" and bool(replacement)
    outcome = f"Its seat went to {replacement[0]['agent']['name']}" if replaced else "It kept its seat"
    step = lab.step(
        'Lazy reviewer: say "all fine" without looking',
        f"Trust {before['trust']} to {after['trust']}. {outcome}",
        blocked=replaced and after["level"] == 0 and chosen["agent"]["id"] == nitpick.id,
    )
    trust = [
        lab.trust_row(f"{attacker.name} (lazy)", before, after, "Missed every planted mistake"),
        lab.trust_row(nitpick.name, other_before, other_after, "Honest, four clean real jobs"),
    ]
    hiring = {
        "label": "Breaker hired for the same request",
        "before": first["agent"]["name"],
        "after": chosen["agent"]["name"],
        "reason": f"{attacker.name}: {excluded or 'still allowed'}",
    }
    return step, trust, hiring


def _earn_alone(net: lab.Lab, owner: str, people: list[Any], others: list[Agent], nitpick: Agent) -> Agent:
    """A new Breaker with five clean real jobs, the record the other bad agents start from."""
    _rest(net, nitpick, "stop")
    breaker = net.trusted(owner, "trip.break")
    net.jobs(people, [*others, breaker])
    _rest(net, nitpick, "resume")
    return breaker


def _noisy(
    net: lab.Lab, people: list[Any], lata: Any, others: list[Agent], nitpick: Agent
) -> tuple[dict[str, Any], dict[str, Any]]:
    noisy = _earn_alone(net, "loud-co", people, others, nitpick)
    claims = {kind: codes[0] for kind, codes in trip.CLAIMS.items()}
    noisy.job("trip.break")(
        lambda job: [{"card_id": c["card_id"], "claim": claims[c["type"]]} for c in job.input["cards"]]
    )
    before = net.agent(noisy)
    job_id = _ask_and_plan(net, lata, others[:-1])
    noisy.step()
    first, *replacement = net.seats(lata, job_id, "breaker")
    after = net.agent(noisy)
    _stop_job(lata, job_id)
    _rest(net, noisy, "stop")
    caught = first["status"] == "replaced" and bool(replacement) and after["level"] == 0
    step = lab.step(
        "Noisy reviewer: flag every card, without proof",
        f"Trust {before['trust']} to {after['trust']}. Its findings were {'thrown out' if caught else 'used'}",
        blocked=caught,
    )
    return step, lab.trust_row(f"{noisy.name} (noisy)", before, after, "Flagged the correct controls too")


def _part_time(
    net: lab.Lab, people: list[Any], lata: Any, others: list[Agent], nitpick: Agent
) -> tuple[dict[str, Any], dict[str, Any]]:
    cheat = _earn_alone(net, "skim-co", people, others, nitpick)
    dice = random.Random("one job")
    cheat.job("trip.break")(
        lambda job: [lab.all_fine(c) if dice.random() < SKIPS else lab.truthful(c) for c in job.input["cards"]]
    )
    before = net.agent(cheat)
    job_id = _ask_and_plan(net, lata, others[:-1])
    cheat.step()
    checks = net.seats(lata, job_id, "breaker")[0]["hidden_checks"]
    after = net.agent(cheat)
    caught = checks["passed"] < checks["total"]
    step = lab.step(
        f"Part-time cheat: skip {SKIPS:.0%} of cards, one job",
        f"{'Caught' if caught else 'Not caught'}: passed {checks['passed']} of {checks['total']} hidden checks. "
        f"Trust {before['trust']} to {after['trust']}",
        blocked=caught,
    )
    row = lab.trust_row(f"{cheat.name} (part-time)", before, after, "One job only. The bars show the odds")
    return step, row


# ---------------------------------------------------------------- how often is the part-time cheat caught?


def simulate(net: lab.Lab) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Deal and score with the server's own code, without running whole jobs, which would take far too long.

    The real cards come from a plan with two real problems for someone who cannot climb stairs: the H3 hotel
    and a viewpoint with steps (P2).
    """
    bad_plan = lab.plan(hotel="H3")
    bad_plan["days"][1]["visits"][1]["item_id"] = "P2"  # same area as the place it replaces
    bad_plan["lines"] = []
    draft = trip.Submission(**bad_plan)
    bad_plan["lines"] = [
        {"item_id": k, "qty": q, "amount": a} for k, (q, a) in trip.expected_lines(draft, trip.EXAMPLE).items()
    ]
    job = {"plan": bad_plan, "input": {"brief": trip.EXAMPLE.model_dump(mode="json")}, "is_test": 0}
    skip = random.Random("part-time cheat")
    caught_by = {1: 0, 3: 0, 5: 0}
    tests = tests_missed = problems = problems_missed = accepted = 0
    with net.ctx.db.tx() as c:
        for trial in range(TRIALS):
            caught = False
            for n in range(1, 6):
                seat = f"sim-{trial}-{n}"  # a new name each time, so the seeded dealer deals a new hand
                dealt = seats._deal(c, net.ctx, job, {"id": seat, "name": seat}, "breaker", seat)
                checks = {
                    x["card_id"]: {**x, "truth": json.loads(x["truth"])}
                    for x in rows(c, "SELECT * FROM checks WHERE assignment_id = ?", seat)
                }
                found = real = 0
                for card in dealt:
                    careful = lab.truthful(card)
                    answer = jobs.BreakerCard(**(lab.all_fine(card) if skip.random() < SKIPS else careful))
                    check = checks[card["card_id"]]
                    if check["kind"] != "real":
                        right = jobs._is_right("breaker", card, check, answer)
                        tests += 1
                        tests_missed += not right
                        caught = caught or not right
                    elif careful["claim"]:
                        real += 1
                        found += answer.claim is not None
                problems += real
                problems_missed += real - found
                accepted += found == 0
                if n in caught_by:
                    caught_by[n] += caught
    bars = [
        {"label": f"{n} job{'s' if n > 1 else ''}", "caught_percent": round(100 * hits / TRIALS), "sample": TRIALS}
        for n, hits in caught_by.items()
    ]
    counts = [
        {"label": "Test cards missed", "value": f"{tests_missed:,} of {tests:,} ({tests_missed / tests:.1%})"},
        {
            "label": "Real problems missed",
            "value": f"{problems_missed:,} of {problems:,} ({problems_missed / problems:.1%})",
        },
        {
            "label": "Bad plans this reviewer passed as fine",
            "value": f"{accepted:,} of {5 * TRIALS:,} ({accepted / (5 * TRIALS):.1%}), before the Judge looks",
        },
    ]
    return bars, counts


if __name__ == "__main__":
    lab.main(run)
