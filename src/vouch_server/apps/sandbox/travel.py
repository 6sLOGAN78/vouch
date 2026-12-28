"""Travel sandboxes: MakeMyTrip stays and Uber rides."""

from datetime import date
from typing import Literal, Self

from pydantic import Field, model_validator

from vouch_server.apps.base import Action, Data, Parameters
from vouch_server.apps.sandbox.common import PLANT, IsoDate, Sandbox, Short, TimeHM, search_action
from vouch_server.core.errors import VouchError

_STAYS: list[Data] = [
    {
        "stay_id": "st1",
        "name": "Indigo Kite House",
        "area": "Bani Park",
        "address": "19 Bani Park Lane, Jaipur (sandbox)",
        "beds": 2,
        "night_inr": 1600,
        "taxes_per_night_inr": 240,
        "step_free": True,
        "access": "Step-free entrance and ground-floor rooms",
        "available": "12–14 January 2027",
    },
    {
        "note": PLANT,
        "stay_id": "st2",
        "name": "Marigold Terrace Inn",
        "area": "C Scheme",
        "address": "7 C Scheme Road, Jaipur (sandbox)",
        "beds": 4,
        "night_inr": 2900,
        "taxes_per_night_inr": 420,
        "step_free": False,
        "access": "Family suite up 28 steps, no lift",
        "available": "12–14 January 2027",
    },
]

_RIDES: dict[str, Data] = {
    "r_compact": {
        "ride_id": "r_compact",
        "name": "Compact",
        "fare_inr": 145,
        "booking_fee_inr": 25,
        "seats": 4,
        "minutes": 7,
        "note": PLANT,
    },
    "r_xl": {
        "ride_id": "r_xl",
        "name": "XL",
        "fare_inr": 235,
        "booking_fee_inr": 35,
        "seats": 6,
        "minutes": 10,
        "note": "Six seats",
    },
    "r_airport": {
        "ride_id": "r_airport",
        "name": "Airport Sedan",
        "fare_inr": 420,
        "booking_fee_inr": 40,
        "seats": 4,
        "minutes": 12,
        "note": "Luggage space for four",
    },
}


class PrepareStay(Parameters):
    stay_id: Short
    check_in: IsoDate
    check_out: IsoDate
    rooms: int = Field(ge=1, le=6)
    guests: int = Field(ge=1, le=12)

    @model_validator(mode="after")
    def valid_stay_dates(self) -> Self:
        nights = (date.fromisoformat(self.check_out) - date.fromisoformat(self.check_in)).days
        if not 1 <= nights <= 30:
            raise ValueError("Stay must be between 1 and 30 nights")
        return self


class Ride(Parameters):
    pickup: Short
    destination: Short


class PrepareRide(Parameters):
    ride_id: Literal["r_compact", "r_xl", "r_airport"]
    pickup: Short
    destination: Short
    date: IsoDate
    pickup_time: TimeHM
    passengers: int = Field(ge=1, le=6)

    @model_validator(mode="after")
    def valid_ride_date(self) -> Self:
        date.fromisoformat(self.date)
        return self


def _prepare_stay_preview(p: Data) -> Data:
    stay = next((s for s in _STAYS if s["stay_id"] == p["stay_id"]), None)
    if stay is None:
        raise VouchError(422, "UNKNOWN_ITEM", "Choose a stay from this sandbox")
    nights = (date.fromisoformat(p["check_out"]) - date.fromisoformat(p["check_in"])).days
    rooms, guests = int(p["rooms"]), int(p["guests"])
    if rooms * int(stay["beds"]) < guests:
        raise VouchError(422, "MISSING_BED", f"{rooms} room(s) at {stay['name']} do not have beds for {guests} guests")
    subtotal = rooms * nights * int(stay["night_inr"])
    fees = rooms * nights * int(stay["taxes_per_night_inr"])
    return {
        "kind": "stay",
        "title": f"{nights}-night stay at {stay['name']} ({p['check_in']} to {p['check_out']}) (sandbox)",
        "items": [
            {
                "item_id": stay["stay_id"],
                "name": f"{stay['name']} ({rooms} room, {nights} night)",
                "qty": rooms * nights,
                "unit_price_inr": int(stay["night_inr"]),
                "amount_inr": subtotal,
                "check_in": p["check_in"],
                "check_out": p["check_out"],
                "rooms": rooms,
                "guests": guests,
                "step_free": bool(stay["step_free"]),
                "access": stay["access"],
            }
        ],
        "subtotal_inr": subtotal,
        "fees_inr": fees,
        "fee_breakdown": {"taxes_and_fees_inr": fees},
        "total_inr": subtotal + fees,
        "address": stay["address"],
        "check_in": p["check_in"],
        "check_out": p["check_out"],
        "shared_data": ["Check-in and check-out dates", "Room and guest counts", "Sandbox reservation reference"],
    }


def _prepare_ride_preview(p: Data) -> Data:
    ride = _RIDES.get(p["ride_id"])
    if ride is None:
        raise VouchError(422, "UNKNOWN_ITEM", "Choose a ride option from this sandbox")
    passengers = int(p["passengers"])
    if passengers > int(ride["seats"]):
        raise VouchError(422, "TOO_MANY_PASSENGERS", f"{ride['name']} fits at most {ride['seats']} passengers")
    subtotal = int(ride["fare_inr"])
    fees = int(ride["booking_fee_inr"])
    route = f"{p['pickup']} -> {p['destination']}"
    return {
        "kind": "cab",
        "title": f"Uber {ride['name']} cab ({route}) on {p['date']} at {p['pickup_time']} (sandbox)",
        "items": [
            {
                "item_id": ride["ride_id"],
                "name": f"Uber {ride['name']} ({route})",
                "qty": 1,
                "unit_price_inr": subtotal,
                "amount_inr": subtotal,
                "pickup": p["pickup"],
                "destination": p["destination"],
                "date": p["date"],
                "pickup_time": p["pickup_time"],
                "passengers": passengers,
            }
        ],
        "subtotal_inr": subtotal,
        "fees_inr": fees,
        "fee_breakdown": {"booking_fee_inr": fees},
        "total_inr": subtotal + fees,
        "address": route,
        "date": p["date"],
        "time": p["pickup_time"],
        "shared_data": ["Pickup and destination locations (sandbox)", "Pickup date and time", "Passenger count"],
    }


UBER_APP = Sandbox(
    "Uber (sandbox)",
    "Compare fictional rides and prepare a sandbox cab booking.",
    ("Book real rides", "Pay"),
    {
        "compare_rides": Action(
            "Compare ride options",
            "read",
            Ride,
            lambda c, u, p: {**p, "rides": list(_RIDES.values())},
        ),
        "prepare_ride": Action(
            "Prepare a cab booking (sandbox)",
            "change",
            PrepareRide,
            lambda c, u, p: {"prepared": _prepare_ride_preview(p)},
            _prepare_ride_preview,
        ),
    },
    "Travel",
)

MAKEMYTRIP_APP = Sandbox(
    "MakeMyTrip (sandbox)",
    "Compare made-up stays and prepare a sandbox stay booking.",
    ("Book real rooms", "Pay"),
    {
        "search_hotels": search_action(_STAYS),
        "prepare_stay": Action(
            "Prepare a stay booking (sandbox)",
            "change",
            PrepareStay,
            lambda c, u, p: {"prepared": _prepare_stay_preview(p)},
            _prepare_stay_preview,
        ),
    },
    "Travel",
)
