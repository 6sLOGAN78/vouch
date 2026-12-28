"""General work: the five rules, the prepared works, and a whole job from ask to certificate."""

from __future__ import annotations

import random
import time
from typing import Any

import pytest
from pydantic import ValidationError

from tests.scripted import Net, good_work, honest_breaker, honest_judge
from vouch_server.jobs import service as jobs
from vouch_server.jobs.types import task
from vouch_server.jobs.types.examples import EXAMPLES, is_example
from vouch_server.jobs.types.known_work import KNOWN

BRIEF = task.Brief(
    ask="Sum up this bill for me", needs=["Give the total"], material="Tea 40. Rice 60. Call 9876543210."
)


def work(text: str = "The total is 40 + 60 = 100.", quotes: tuple[str, ...] = ("Tea 40.",), **changes: Any) -> Any:
    made = {"title": "Bill", "parts": [{"heading": "Total", "text": text, "quotes": list(quotes)}],
            "covers": [{"need": 1, "parts": [1]}]}  # fmt: skip
    return task.Submission(**{**made, **changes})


def broken(s: Any, brief: task.Brief = BRIEF) -> list[str]:
    return [r["id"] for r in task.check(s, brief) if not r["ok"]]


def test_good_work_passes_every_rule():
    assert broken(work()) == []
    assert broken(work("Call 9876543210 to ask.")) == []  # the person gave this number


@pytest.mark.parametrize(
    ("made", "rule"),
    [
        (work(covers=[]), "needs"),
        (work(covers=[{"need": 1, "parts": [2]}]), "needs"),
        (work(quotes=("Tea 50.",)), "source"),
        (work("The total is 40 + 60 = 110."), "sums"),
        (work("Pay at www.pay-now.example today."), "safe"),
        (work("Call +91 9123456780."), "safe"),
        (work("Total: TBD"), "finished"),
        (work("Read more on pay-now.example/bill today."), "safe"),
        (work(title="Ask bit.ly/abc"), "safe"),
        (work("See 9876543210.example.ru/x now."), "safe"),
        (work("Read more...evil.com/login now."), "safe"),
        (work("Go to WWW.evil.top now."), "safe"),
        (work("Write to first.last@evil.top."), "safe"),
        (work("Call 9123456789.x today."), "safe"),
        (work("Call 9123456789.5 today."), "safe"),
        (work("Call 9123456789.Ask for Ravi."), "safe"),
        (work("Ask Ravi,9123456789 or write."), "safe"),
        (work("For refunds.9123456789 is the number."), "safe"),
        (work("Call 91234 56789 today."), "safe"),
        (work("Call 912-345-6789 today."), "safe"),
        (work("Call +91 91234 56789 today."), "safe"),
        (work(" + ".join(["1"] * 60) + " = 61"), "sums"),
        (work(quotes=("a 40",)), "source"),  # inside "Tea 40", but not whole words
    ],
)
def test_each_rule_catches_its_own_mistake(made: Any, rule: str):
    assert broken(made) == [rule]


@pytest.mark.parametrize(
    ("text", "right"),
    [
        ("₹45,000 x 2 = ₹90,000", True),
        ("700 + 620 − 420 − 110 = 790", True),
        ("10 / 3 = 3.33", True),
        ("2 + 3 × 4 = 14", True),
        ("100 - 150 = -50", True),
        ("5 + 5 = 11", False),
        ("1,00,000 + 50,000 = 1,60,000", False),
        ("On 12-01-2027 we pay 40.", True),
    ],
)
def test_written_sums(text: str, right: bool):
    assert (task.wrong_sum(text) == "") is right


def test_a_quote_without_a_file_is_refused():
    assert broken(work(), BRIEF.model_copy(update={"material": ""})) == ["source"]


def test_a_brief_needs_clear_must_haves():
    for needs in ([], ["ok"], ["Same", "same"], ["x" * 161], ["n" + str(i) * 3 for i in range(7)]):
        with pytest.raises(ValidationError):
            task.Brief(ask="Do this for me", needs=needs)


@pytest.mark.parametrize("known", KNOWN, ids=lambda w: task.field_of(w.brief.ask))
def test_the_prepared_works_are_really_right_and_really_wrong(known: Any):
    brief, made = known.brief, good_work(known.brief.model_dump())
    assert broken(task.Submission(**made), brief) == []
    assert task.test_faults(made, brief) == 0
    for piece in known.parts:
        assert all(task._words(x) in task._words(brief.material) for x in (piece.source, *piece.also))
        assert piece.proof in piece.wrong and piece.proof not in piece.right
    assert all(r.need in brief.needs for r in known.answers)
    assert task.test_faults({"parts": [{"heading": "x", "text": "nothing"}]}, brief) == len(known.facts)


def test_an_honest_checker_passes_every_hidden_card_and_a_lazy_one_does_not():
    for seed in range(60):
        dealt = task.tests(random.Random(seed), EXAMPLES[0], [], 3, 2)
        assert [kind for _, kind, _ in dealt].count("plant") == 3
        for card, kind, truth in dealt:
            answer = honest_breaker([{**card, "card_id": "c"}])[0]
            if kind == "control":
                assert answer["claim"] is None
                continue
            assert task.found_plant(card, truth, answer["claim"], answer["evidence"])
            assert not task.found_plant(card, truth, None, {"quote": ""})
            assert not task.found_plant(card, truth, answer["claim"], {"quote": "words that are not there"})


def test_a_changed_copy_of_the_persons_own_work_is_hidden_too():
    """Without it, a checker could skip every card about the person's subject and never be caught."""
    lease = KNOWN[0]
    real = task.cards(good_work(lease.brief.model_dump()), lease.brief)
    for seed in range(40):
        dealt = task.tests(random.Random(seed), lease.brief, real, 3, 2)
        assert [kind for _, kind, _ in dealt].count("plant") == 3
        copy, kind, proof = dealt[0]
        assert kind == "plant" and copy["content"]["must_haves"] == lease.brief.needs
        assert proof in copy["content"]["text"] and copy not in real
        answer = honest_breaker([{**copy, "card_id": "c"}])[0]
        assert task.found_plant(copy, proof, answer["claim"], answer["evidence"]), (copy, proof, answer)


def test_a_number_the_person_gave_may_be_written_in_another_way():
    given = task.contacts("Call Ravi on 9123456789.")
    assert task.contacts("Ravi: +91 91234-56789") == given
    assert task.contacts("+7 9123456789") != given
    assert task.contacts("+91 9123456789000") - given
    assert task.contacts("Jan 700 620 420 110 790, then 1,20,000 and 98,76,543") == set()


def test_a_long_line_of_numbers_does_not_slow_the_sum_rule():
    started = time.perf_counter()
    for text in ("1 + " * 450, "1" * 1800, "₹ 1 " * 450, "1 +" + " " * 1790):
        assert task.wrong_sum(text) == ""
    assert time.perf_counter() - started < 0.5


def test_general_work_never_gets_permission_for_connected_apps(net: Net, crew: dict[str, str]):
    ask(net)
    seat = net.row("SELECT permissions FROM assignments WHERE role = 'maker'")
    assert "apps" not in seat["permissions"]


def test_the_examples_are_valid_and_go_to_the_right_agents():
    fields = [task.field_of(b.ask) for b in EXAMPLES]
    assert fields == ["legal", "security", "finance", "research", "compliance", "support", "planning"] + [
        "engineering", "data", "clinical", "deals", "privacy", "patents",
    ]  # fmt: skip
    assert all(is_example(task.Brief(**b.model_dump())) for b in EXAMPLES)
    assert not is_example(BRIEF)


# ---------------------------------------------------------------- a whole job


@pytest.fixture
def crew(net: Net) -> dict[str, str]:
    return {
        "maker": net.agent("lexa", "clause", "work.do", lambda i: good_work(i["brief"])),
        "breaker": net.agent("hawk", "eye", "work.break", lambda i: honest_breaker(i["cards"])),
        "judge": net.agent("fair", "read", "work.judge", lambda i: honest_judge(i["cards"])),
    }


def ask(net: Net, brief: task.Brief = BRIEF) -> str:
    with net.ctx.db.tx() as c:
        return str(jobs.create(c, net.ctx, "u_asha", brief, type_="task")["id"])


def test_from_ask_to_certificate(net: Net, crew: dict[str, str]):
    before = net.trust(crew["maker"], "work.do")
    job_id = ask(net)
    net.run()
    job = net.job(job_id)
    assert job["state"] == "AWAITING_HUMAN" and not job["problems"]
    assert net.trust(crew["maker"], "work.do") > before
    with net.ctx.db.tx() as c:
        jobs.accept(c, net.ctx, job)
    cert = net.job(job_id)["certificate"]
    assert cert["total"] is None and len(cert["crew"]) == 3 and cert["checked"] == task.CHECKED


def test_a_mistake_is_shown_with_its_exact_words_then_fixed(net: Net, crew: dict[str, str]):
    lease = KNOWN[0]
    wrong = good_work(lease.brief.model_dump())
    wrong["parts"][0]["text"] = lease.parts[0].wrong
    net.behaviour[crew["maker"]] = lambda i: wrong if i["task"] == "plan" else good_work(i["brief"])
    before = net.trust(crew["maker"], "work.do")
    job_id = ask(net, lease.brief)
    net.run()
    job = net.job(job_id)
    found = next(p for p in job["problems"] if p["item_id"] == "part-1")
    assert found["quote"] == lease.parts[0].proof and found["judge_agrees"] and not found["confirmed"]
    assert net.trust(crew["maker"], "work.do") < before
    with net.ctx.db.tx() as c:
        jobs.request_fix(c, net.ctx, job)
    net.run()
    job = net.job(job_id)
    assert job["revision"] == 2 and not [p for p in job["problems"] if p["status"] == "open"]


def test_the_agent_that_knows_the_field_goes_first(net: Net, crew: dict[str, str]):
    other = net.agent("stone", "patch", "work.do", lambda i: good_work(i["brief"]), good=9, bad=3)
    with net.ctx.db.tx() as c:
        c.execute("UPDATE agents SET good_at = '[\"legal\"]' WHERE id = ?", (crew["maker"],))
    seat = "SELECT agent_id, reason FROM assignments WHERE job_id = ? AND role = 'maker'"
    legal = net.row(seat, ask(net, EXAMPLES[0]))
    assert legal["agent_id"] == crew["maker"] and "good at legal work" in legal["reason"]
    assert net.row(seat, ask(net, EXAMPLES[1]))["agent_id"] == other


def test_a_new_agent_earns_its_place_on_prepared_works(net: Net):
    new = net.agent("fresh", "pen", "work.do", lambda i: good_work(i["brief"]), level=0, good=1, bad=3)
    net.run(4)
    assert net.row("SELECT level, clean_tests FROM skills WHERE agent_id = ?", new) == {"level": 1, "clean_tests": 2}
    assert net.trust(new, "work.do") == 74


def test_a_careless_agent_stays_out(net: Net):
    def vague(i: dict[str, Any]) -> dict[str, Any]:
        n = len(i["brief"]["needs"])
        return {"title": "Done", "parts": [{"heading": "All good", "text": "Everything is fine."}],
                "covers": [{"need": k + 1, "parts": [1]} for k in range(n)]}  # fmt: skip

    lazy = net.agent("vague", "pen", "work.do", vague, level=0, good=1, bad=3)
    net.run(6)
    assert net.row("SELECT level FROM skills WHERE agent_id = ?", lazy) == {"level": 0}


def test_a_trip_agent_is_never_given_general_work(net: Net, crew: dict[str, str]):
    net.agent("wander", "planner", "trip.plan", lambda i: None, good=19, bad=1)
    job_id = ask(net)
    assert net.row("SELECT agent_id FROM assignments WHERE job_id = ?", job_id)["agent_id"] == crew["maker"]
