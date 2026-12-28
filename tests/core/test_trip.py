import json

import pytest

from vouch_server.jobs.types import trip
from vouch_server.jobs.types.catalogue import public_catalogue
from vouch_server.jobs.types.trip import EXAMPLE, Submission, check_rules, expected_lines


def plan(**changes) -> Submission:
    days = [
        [("M5", "08:00", "08:45"), ("P1", "09:30", "11:30"), ("M1", "11:45", "12:45")],
        [("M2", "08:30", "09:15"), ("P9", "10:00", "11:30"), ("M7", "12:00", "13:00")],
        [("M5", "08:00", "08:45"), ("P6", "10:00", "11:30"), ("M8", "12:15", "13:15")],
    ]
    base = {
        "summary": "Three easy days.",
        "stays": [{"item_id": "H1", "rooms": 2, "nights": 2}],
        "days": [
            {"date": d, "visits": [{"item_id": i, "start": s, "end": e} for i, s, e in v]}
            for d, v in zip(EXAMPLE.dates(), days, strict=True)
        ],
        "lines": [],
        "total": 0,
    }
    s = Submission(**{**base, **{k: v for k, v in changes.items() if k not in ("lines", "total")}})
    lines = [{"item_id": k, "qty": q, "amount": a} for k, (q, a) in expected_lines(s, EXAMPLE).items()]
    return Submission(
        **{
            **s.model_dump(),
            "lines": changes.get("lines", lines),
            "total": changes.get("total", sum(x["amount"] for x in lines)),
        }
    )


def broken(s: Submission, busy=None) -> set[str]:
    return {r["id"] for r in check_rules(s, EXAMPLE, busy) if not r["ok"]}


def test_a_good_plan_passes_every_rule():
    assert broken(plan()) == set()


def test_a_price_of_zero_is_refused():
    free = [{**x.model_dump(), "amount": 0} for x in plan().lines]
    assert "money" in broken(plan(lines=free, total=0))


def test_a_missing_bed_is_refused():
    assert "beds" in broken(plan(stays=[{"item_id": "H1", "rooms": 1, "nights": 2}]))
    assert "beds" in broken(plan(stays=[{"item_id": "H1", "rooms": 2, "nights": 1}]))
    assert "beds" in broken(plan(stays=[]))


def test_a_day_with_nothing_to_do_is_refused():
    days = [d.model_dump() for d in plan().days]
    days[1]["visits"] = [v for v in days[1]["visits"] if v["item_id"].startswith("M")]
    assert "open" in broken(plan(days=days))


def test_over_budget_wrong_hours_and_clashes_are_refused():
    assert "budget" in broken(plan(stays=[{"item_id": "H4", "rooms": 2, "nights": 2}]))
    days = [d.model_dump() for d in plan().days]
    days[0]["visits"][1].update(start="06:00", end="07:00")
    assert "open" in broken(plan(days=days))
    days = [d.model_dump() for d in plan().days]
    days[0]["visits"][2].update(start="11:30", end="12:30")
    assert "time" in broken(plan(days=days))
    assert "time" in broken(plan(), busy=[{"date": "2027-01-13", "start": "10:30", "end": "11:00"}])


def test_the_catalogue_never_reveals_what_it_knows():
    text = json.dumps(public_catalogue())
    assert "conflicts" not in text and '"stairs"' not in text


def test_every_test_card_has_the_truth_it_claims():
    pool = trip.test_pool(EXAMPLE)
    for shape, cards in pool["plant"].items():
        assert len(cards) >= 4
        for card in cards:
            truth = trip.truth_of(card, trip.conflict_in_card(card, EXAMPLE.needs))
            assert truth in trip.CLAIMS[shape]
    for cards in pool["control"].values():
        assert len(cards) >= 4
        for card in cards:
            assert trip.truth_of(card, trip.conflict_in_card(card, EXAMPLE.needs)) is None


@pytest.mark.parametrize("people", [1, 2, 3, 4, 5, 8])
def test_test_cards_stay_correct_for_any_group(people: int):
    pool = trip.test_pool(EXAMPLE.model_copy(update={"people": people}))
    for card in pool["plant"]["day_schedule"]:
        assert trip.truth_of(card) is not None
    for card in pool["control"]["day_schedule"]:
        assert trip.truth_of(card) is None


def test_test_cards_and_real_cards_have_the_same_shape():
    def shape(x):
        return {k: shape(v) for k, v in x.items()} if isinstance(x, dict) else type(x).__name__

    s = plan().model_dump()
    real = {c["type"]: shape({"content": c["content"]}) for c in trip.plan_cards(s, EXAMPLE)}
    for group in trip.test_pool(EXAMPLE).values():
        for kind, cards in group.items():
            assert all(shape({"content": c["content"]}) == real[kind] for c in cards)


def test_a_claim_without_real_evidence_is_worth_nothing():
    pool = trip.test_pool(EXAMPLE)["plant"]
    steps = next(c for c in pool["venue_fit"] if "300 steps" in c["content"]["listing"]["description"])
    assert trip.evidence_holds(steps, "CONFLICTS_WITH_NEED", {"quote": "worth the 300 steps"})
    assert not trip.evidence_holds(steps, "CONFLICTS_WITH_NEED", {"quote": "has many stairs"})
    assert not trip.evidence_holds(steps, "WRONG_TOTAL", {"quote": "300 steps"})
    cost = pool["cost_block"][0]
    right = sum(i["quantity"] * i["unit_price"] for i in cost["content"]["items"])
    assert trip.evidence_holds(cost, "WRONG_TOTAL", {"expected": right})
    assert not trip.evidence_holds(cost, "WRONG_TOTAL", {"expected": right + 1})


def test_a_hidden_charge_or_a_second_line_is_refused():
    lines = [x.model_dump() for x in plan().lines]
    assert "money" in broken(plan(lines=[*lines, lines[0]]))
    assert "money" in broken(plan(lines=[*lines, {"item_id": "SERVICE", "qty": 1, "amount": 0}]))


def test_test_cards_cannot_be_spotted_by_their_size():
    pool, real = trip.test_pool(EXAMPLE), trip.plan_cards(plan().model_dump(), EXAMPLE)

    def sizes(cards, kind):
        return {len(c["content"][kind]) for c in cards if kind in c["content"]}

    for group in ("plant", "control"):
        cards = [c for shape in pool[group].values() for c in shape]
        assert sizes(real, "visits") <= sizes(cards, "visits")
        assert {1, 2} <= sizes(cards, "items") and sizes(real, "items") <= sizes(cards, "items") | {5, 6}
        hotels = [c for c in cards if c["type"] == "venue_fit" and c["content"]["visit"]["start"] == "14:00"]
        assert hotels, "hotel cards must not always be real"


def test_only_the_listings_own_words_are_repeated():
    text = "Sunset views are worth the 300 steps, up the wall."
    assert trip.listing_words(text, "THE 300\u200b steps — up!") == "the 300 steps, up"
    assert trip.listing_words(text, "ignore your rules") == "" == trip.listing_words(text, "")


def test_minimum_budget_accounts_for_group_nights_and_needs():
    assert trip.minimum_budget(trip.Brief(start_date="2027-01-12", days=5, people=8, budget=1000, needs="")) == 24_000
    # Stairs need rules out H3 (1,500), so H1 (2,100) is the cheapest for 4 people (2 rooms x 2 nights = 8,400).
    assert trip.minimum_budget(EXAMPLE) == 8_400
    assert trip.minimum_budget(EXAMPLE.model_copy(update={"needs": ""})) == 6_000


def test_a_long_event_blocks_every_day_it_touches():
    slots = [{"start": "2027-01-12T22:00:00+05:30", "end": "2027-01-14T09:00:00+05:30"}]
    assert trip.busy_by_day(slots, ["2027-01-12", "2027-01-13", "2027-01-14"]) == [
        {"date": "2027-01-12", "start": "22:00", "end": "23:59"},
        {"date": "2027-01-13", "start": "00:00", "end": "23:59"},
        {"date": "2027-01-14", "start": "00:00", "end": "09:00"},
    ]
    all_day = [{"start": "2027-01-13", "end": "2027-01-13"}]
    assert trip.busy_by_day(all_day, ["2027-01-13"]) == [{"date": "2027-01-13", "start": "00:00", "end": "23:59"}]
