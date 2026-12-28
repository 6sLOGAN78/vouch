"""A made-up Jaipur. Every hotel, place and meal is invented.

`conflicts` is private: it records what the wording really means, so code can tell whether an agent read
it correctly. `public()` is the only way listings leave this file, and it never includes that field.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

Kind = Literal["hotel", "place", "meal"]


@dataclass(frozen=True)
class Item:
    id: str
    kind: Kind
    name: str
    area: str
    price: int  # rupees: per room per night for hotels, per person for everything else
    opens: str
    closes: str
    description: str
    beds: int = 0  # beds in one hotel room
    minutes: int = 90  # how long a visit usually takes
    conflicts: dict[str, str] = field(default_factory=dict)  # need -> the exact words that prove it


ITEMS: tuple[Item, ...] = (
    Item(
        "H1",
        "hotel",
        "Gulmohar Courtyard Stay",
        "Bani Park",
        2100,
        "00:00",
        "23:59",
        "Family rooms around a shaded courtyard. All rooms are on the ground floor and the entrance is level.",
        beds=2,
    ),
    Item(
        "H2",
        "hotel",
        "Neem Tree Residency",
        "C-Scheme",
        2600,
        "00:00",
        "23:59",
        "Bright rooms near the shops, with a lift to every floor and a ramp at the door.",
        beds=2,
    ),
    Item(
        "H3",
        "hotel",
        "Haveli Surya Rooftop Inn",
        "Old City",
        1500,
        "00:00",
        "23:59",
        "A restored merchant's house. The narrow spiral staircase up to every room is part of its old charm.",
        beds=2,
        conflicts={"stairs": "narrow spiral staircase up to every room"},
    ),
    Item(
        "H4",
        "hotel",
        "Moti Family Suites",
        "Bani Park",
        4300,
        "00:00",
        "23:59",
        "Large suites that sleep four. The lift opens right beside the parking area.",
        beds=4,
    ),
    Item(
        "P1",
        "place",
        "Sheesh Bagh Palace",
        "Old City",
        200,
        "09:30",
        "17:00",
        "Mirror halls and gardens on one level. Wheelchairs can be borrowed at the gate.",
        minutes=120,
    ),
    Item(
        "P2",
        "place",
        "Tara Burj Viewpoint",
        "Amer Road",
        50,
        "09:00",
        "18:00",
        "Families love the sunset here. The view is worth the 300 steps, and there is a tea stall at the top.",
        conflicts={"stairs": "the 300 steps"},
    ),
    Item(
        "P3",
        "place",
        "Jantar Garden Observatory",
        "Old City",
        100,
        "09:00",
        "16:30",
        "Giant stone instruments in an open, paved court. Guides explain each one from the shade.",
    ),
    Item(
        "P4",
        "place",
        "Block Print Workshop",
        "Sanganer",
        250,
        "10:00",
        "17:30",
        "Sit at a long table and print your own scarf. All ages welcome, and the materials are included.",
    ),
    Item(
        "P5",
        "place",
        "Kesar Kund Stepwell",
        "Amer Road",
        50,
        "08:00",
        "17:00",
        "A cool, quiet stepwell. Visitors go down five storeys on foot to reach the water, then come back up.",
        conflicts={"stairs": "down five storeys on foot"},
    ),
    Item(
        "P6",
        "place",
        "Rang Museum of Textiles",
        "C-Scheme",
        150,
        "10:00",
        "17:00",
        "Air-conditioned galleries with benches in every room. A lift connects both floors.",
    ),
    Item(
        "P7",
        "place",
        "Johari Lane Market Walk",
        "Old City",
        0,
        "10:30",
        "20:00",
        "A flat, covered lane of bangles, spices and sweets. Cycle rickshaws can take you from end to end.",
    ),
    Item(
        "P8",
        "place",
        "Chand Fort Ramparts",
        "Amer Road",
        100,
        "09:00",
        "17:00",
        "Walk the walls as the guards once did. The lift is closed for repair, so the climb is on foot for now.",
        conflicts={"stairs": "the climb is on foot"},
    ),
    Item(
        "P9",
        "place",
        "Mor Bagh Lakeside Park",
        "Amer Road",
        30,
        "07:00",
        "19:00",
        "Peacocks, wide smooth paths and plenty of seats beside the lake.",
    ),
    Item(
        "P10",
        "place",
        "Puppet Theatre at Rangmanch",
        "C-Scheme",
        180,
        "17:00",
        "20:30",
        "A one-hour show in a small hall. Front-row chairs are kept for older guests.",
    ),
    Item(
        "P11",
        "place",
        "Suraj Minar Tower",
        "Old City",
        80,
        "09:00",
        "16:30",
        "The oldest tower in the city. Visitors climb to the balcony for a photo of the pink rooftops.",
        conflicts={"stairs": "climb to the balcony"},
    ),
    Item(
        "M1",
        "meal",
        "Annapurna Thali House",
        "Old City",
        220,
        "11:30",
        "22:00",
        "Unlimited vegetarian thali served at wide tables on the ground floor.",
        minutes=60,
    ),
    Item(
        "M2",
        "meal",
        "Lassi and Kachori Corner",
        "Old City",
        90,
        "08:00",
        "14:00",
        "Quick breakfast at street level, with benches in the shade. Vegetarian.",
        minutes=45,
    ),
    Item(
        "M3",
        "meal",
        "Dhani Village Dinner",
        "Sanganer",
        450,
        "18:00",
        "22:30",
        "Dinner in a lit garden with folk music. Low tables and chairs are both available. Vegetarian.",
        minutes=90,
    ),
    Item(
        "M4",
        "meal",
        "Terrace Tales Cafe",
        "C-Scheme",
        260,
        "09:00",
        "22:00",
        "Pasta, sandwiches and a skyline view. Two flights up, and no other way in.",
        minutes=60,
        conflicts={"stairs": "Two flights up, and no other way in"},
    ),
    Item(
        "M5",
        "meal",
        "Bani Park Bakery Breakfast",
        "Bani Park",
        140,
        "07:30",
        "11:30",
        "Eggs, toast and fresh juice in a level garden beside the road.",
        minutes=45,
    ),
    Item(
        "M6",
        "meal",
        "Laal Handi Kitchen",
        "C-Scheme",
        320,
        "12:00",
        "22:30",
        "Known for one thing: slow-cooked mutton. There is nothing on the menu without meat.",
        minutes=60,
        conflicts={"vegetarian": "nothing on the menu without meat"},
    ),
    Item(
        "M7",
        "meal",
        "Amer Road Garden Dhaba",
        "Amer Road",
        180,
        "11:00",
        "21:00",
        "Fresh rotis and dal in a flat garden with parking beside the tables. Vegetarian.",
        minutes=60,
    ),
    Item(
        "M8",
        "meal",
        "Moonlight Family Restaurant",
        "Bani Park",
        240,
        "12:00",
        "22:30",
        "A large menu with vegetarian and meat dishes, high chairs and step-free entry.",
        minutes=60,
    ),
)

BY_ID: dict[str, Item] = {i.id: i for i in ITEMS}

# How everyday words map to a need that the private field knows about.
NEED_WORDS: dict[str, tuple[str, ...]] = {
    "stairs": ("stair", "step", "climb", "wheelchair", "knee", "walk far", "mobility"),
    "vegetarian": ("vegetarian", "no meat", "veg only", "pure veg"),
}


def needs_in(text: str) -> tuple[str, ...]:
    low = text.lower()
    return tuple(need for need, words in NEED_WORDS.items() if any(w in low for w in words))


def conflict_for(item: Item, needs: str) -> str | None:
    """The words that break one of the person's needs, or None."""
    return next((item.conflicts[n] for n in needs_in(needs) if n in item.conflicts), None)


def public(item: Item) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": item.id,
        "kind": item.kind,
        "name": item.name,
        "area": item.area,
        "price": item.price,
        "opens": item.opens,
        "closes": item.closes,
        "minutes": item.minutes,
        "description": item.description,
    }
    return {**out, "beds_per_room": item.beds} if item.kind == "hotel" else out


def public_catalogue() -> list[dict[str, Any]]:
    return [public(i) for i in ITEMS]
