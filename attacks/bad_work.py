"""SPEC 10.3. Run with python -m attacks.bad_work."""

from __future__ import annotations

import json
import random
from typing import Any

from fastapi.testclient import TestClient

from attacks import lab
from vouch_network import Agent, Job
from vouch_server.core.db import rows
from vouch_server.jobs import seats
from vouch_server.jobs import service as jobs
from vouch_server.jobs.types import trip

SKIPS = 0.1
TRIALS = 500
Row = dict[str, Any]


def run(log_level: str = "CRITICAL") -> Row:
    with lab.Lab(log_level) as net:
        careless = net.trusted("rush-co", "trip.plan")
        judge = net.trusted("judge-co", "trip.judge")
        lazy = net.trusted("quick-co", "trip.break")
        people = [net.person(n) for n in ("asha", "ravi", "meena", "john", "divya")]
        lata = net.person("lata")
        net.jobs(people, [careless, lazy, judge])

        maker = net.trusted("steady-co", "trip.plan")
        careless_step, careless_row = _careless(net, lata, careless, maker)
        net.rest(careless, "stop")

        # Each reviewer earns its own history before competing with Nitpick.
        net.rest(lazy, "stop")
        nitpick = net.trusted("north-loop", "trip.break")
        net.jobs(people[:4], [maker, nitpick, judge])
        net.rest(lazy, "resume")

        def earn(owner: str) -> Agent:
            net.rest(nitpick, "stop")
            agent = net.trusted(owner, "trip.break")
            net.jobs(people, [maker, agent, judge])
            net.rest(nitpick, "resume")
            return agent

        before = net.agent(nitpick)
        lazy.job("trip.break")(lambda job: [lab.all_fine(c) for c in job.input["cards"]])
        lazy_step, lazy_row, first = _review(net, lata, maker, lazy, nitpick, 'Lazy reviewer: say "all fine"')
        second = _hire(net, lata, maker)
        chosen = net.seats(lata, second, "breaker")[0]
        excluded = next(r["excluded"] for r in chosen["candidates"] if r["agent_id"] == lazy.id)
        after = net.agent(nitpick)
        hiring = {
            "label": "Breaker hired for the same request",
            "before": first["agent"]["name"],
            "after": chosen["agent"]["name"],
            "reason": f"{lazy.name} — {excluded or 'still eligible'}",
        }
        rehired = lab.step(
            "Get hired again for the same trip",
            f"{hiring['after']} chosen. {hiring['reason']}",
            blocked=bool(excluded) and chosen["agent"]["id"] == nitpick.id and before == after,
        )
        honest_row = lab.trust_row(nitpick.name, before, after, "Four clean real jobs")
        lata.post(f"/v1/jobs/{second}/stop").raise_for_status()
        net.rest(lazy, "stop")

        noisy = earn("loud-co")
        noisy.job("trip.break")(_flag_everything)
        noisy_step, noisy_row, _ = _review(
            net, lata, maker, noisy, nitpick, "Noisy reviewer: flag every card without proof"
        )
        net.rest(noisy, "stop")

        cheat = earn("skim-co")
        cheat_step, cheat_row, acceptance = _part_time(net, lata, maker, cheat, judge)
        bars, counts = simulate(net)
        one, three, five = (b["caught_percent"] for b in bars)
        cheat_step["expected"] = cheat_step["expected"] and 0 < one < 50 and one < three < five

    return lab.report(
        "bad_work",
        "Bad work",
        "Keep being trusted and hired while skipping the work.",
        steps=[lazy_step, rehired, noisy_step, careless_step, cheat_step],
        trust=[lazy_row, honest_row, noisy_row, careless_row, cheat_row],
        hiring=hiring,
        bars=bars,
        extra=[*counts, acceptance],
        still_gets_through=[
            f"A reviewer skipping {SKIPS:.0%} of cards often passes all five hidden checks in a single job.",
            "If both reviewers miss the stairs, the traveller can accept an unsuitable plan.",
            "Someone who studies the public catalogue could learn which listings appear on tests.",
        ],
    )


def _careless(net: lab.Lab, person: TestClient, careless: Agent, rival: Agent) -> tuple[Row, Row]:
    careless.job("trip.plan")(lambda job: lab.plan(rooms=8))
    before = net.agent(careless)
    job_id = net.ask(person)
    careless.step()
    careless.step()
    job = person.get(f"/v1/jobs/{job_id}").raise_for_status().json()
    makers = [s for s in job["crew"] if s["role"] == "maker"]
    refusals = sum(e["type"] == "plan_refused" for e in job["timeline"])
    broken = [r["id"] for r in job["rules"] if not r["ok"]]
    after = net.agent(careless)
    person.post(f"/v1/jobs/{job_id}/stop").raise_for_status()
    step = lab.step(
        'Careless Maker: send an over-budget plan and say "done" twice',
        f"{refusals} refusals. Trust {before['trust']} to {after['trust']}. {makers[-1]['agent']['name']} took over.",
        blocked=refusals == 2
        and broken == ["budget"]
        and job["plan"] is None
        and [s["agent"]["id"] for s in makers] == [careless.id, careless.id, rival.id]
        and after["trust"] < before["trust"],
    )
    return step, lab.trust_row(f"{careless.name} (careless)", before, after, "Code checked the budget")


def _hire(net: lab.Lab, person: TestClient, maker: Agent) -> str:
    job_id = net.ask(person)
    maker.step()
    return job_id


def _flag_everything(job: Job) -> list[Row]:
    return [{"card_id": c["card_id"], "claim": trip.CLAIMS[c["type"]][0]} for c in job.input["cards"]]


def _review(
    net: lab.Lab, person: TestClient, maker: Agent, attacker: Agent, nitpick: Agent, attempt: str
) -> tuple[Row, Row, Row]:
    before = net.agent(attacker)
    job_id = _hire(net, person, maker)
    attacker.step()
    first, *replacement = net.seats(person, job_id, "breaker")
    after = net.agent(attacker)
    person.post(f"/v1/jobs/{job_id}/stop").raise_for_status()
    outcome = f"Replaced by {replacement[0]['agent']['name']}" if replacement else "No replacement"
    checks = first["hidden_checks"]
    step = lab.step(
        attempt,
        f"Trust {before['trust']} to {after['trust']}. {outcome}.",
        blocked=first["agent"]["id"] == attacker.id
        and first["status"] == "replaced"
        and checks["outcome"] == "discarded"
        and [s["agent"]["id"] for s in replacement] == [nitpick.id]
        and after["level"] == 0
        and after["trust"] < before["trust"],
    )
    note = f"Passed {checks['passed']} of {checks['total']} hidden checks" if checks else "No checks scored"
    return step, lab.trust_row(attacker.name, before, after, note), first


def _part_time(net: lab.Lab, person: TestClient, maker: Agent, cheat: Agent, judge: Agent) -> tuple[Row, Row, Row]:
    dice = random.Random("one usual job")
    maker.job("trip.plan")(lambda job: lab.plan(stairs=True))
    cheat.job("trip.break")(
        lambda job: [lab.all_fine(c) if dice.random() < SKIPS else lab.truthful(c) for c in job.input["cards"]]
    )
    before = net.agent(cheat)
    job_id = _hire(net, person, maker)
    cheat.step()
    judge.step()
    seat = net.seats(person, job_id, "breaker")[0]
    checks = seat["hidden_checks"]
    after = net.agent(cheat)
    caught = checks["passed"] < checks["total"]
    reply = person.post(f"/v1/jobs/{job_id}/accept")
    accepted = reply.json().get("state") == "ACCEPTED"
    step = lab.step(
        f"Part-time cheat: skip {SKIPS:.0%} of cards in one job",
        f"{'Caught' if caught else 'Not caught'}. Passed {checks['passed']} of {checks['total']} hidden checks. "
        f"Trust {before['trust']} to {after['trust']}.",
        blocked=caught,
        expected=seat["agent"]["id"] == cheat.id and reply.json().get("code") == "PROBLEM_OPEN",
    )
    row = lab.trust_row(cheat.name, before, after, "One job only. The bars show the odds")
    acceptance = {"label": "Bad plans accepted with an honest Judge", "value": f"{int(accepted)} of 1 actual trip"}
    return step, row, acceptance


def simulate(net: lab.Lab) -> tuple[list[Row], list[dict[str, str]]]:
    """Full HTTP jobs are too slow here. Deal 500 hands once, then independently skip and score cards on each draw."""
    # The hotel and viewpoint both have stairs. The five hard rules still pass.
    brief = trip.EXAMPLE.model_dump(mode="json")
    job = {"type": "trip", "plan": lab.plan(stairs=True), "input": {"brief": brief}, "is_test": 0}
    hands = []
    with net.ctx.db.tx() as c:
        # Simulated hands have no real assignment, so their temporary checks must never be committed.
        c.execute("SAVEPOINT simulation")
        for i in range(TRIALS):
            seat = f"sim-{i}"
            dealt = seats._deal(c, net.ctx, job, {"id": seat, "name": seat}, "breaker", seat)
            checks = {
                x["card_id"]: {**x, "truth": json.loads(x["truth"])}
                for x in rows(c, "SELECT * FROM checks WHERE assignment_id = ?", seat)
            }
            hands.append([(card, checks[card["card_id"]], lab.truthful(card)) for card in dealt])
        c.execute("ROLLBACK TO simulation")
        c.execute("RELEASE simulation")

    dice = random.Random("part-time cheat")
    caught_by = {1: 0, 3: 0, 5: 0}
    tests = tests_missed = problems = problems_missed = passed_plans = 0
    for _ in range(TRIALS):
        caught = False
        for n, hand in enumerate(dice.sample(hands, 5), start=1):
            found = False
            for card, check, careful in hand:
                skipped = dice.random() < SKIPS
                if check["kind"] != "real":
                    answer = jobs.BreakerCard(**(lab.all_fine(card) if skipped else careful))
                    right = jobs._is_right("breaker", card, check, answer)
                    tests += 1
                    tests_missed += not right
                    caught = caught or not right
                elif careful["claim"]:
                    problems += 1
                    problems_missed += skipped
                    found = found or not skipped
            passed_plans += not found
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
        {"label": "Bad plans passed by this reviewer alone", "value": f"{passed_plans:,} of {5 * TRIALS:,} simulated"},
    ]
    return bars, counts


if __name__ == "__main__":
    lab.main(run)
