"""Food delivery and restaurant table sandboxes (Swiggy and Zomato)."""

from collections.abc import Callable
from datetime import date
from sqlite3 import Connection
from typing import Self

from pydantic import Field, model_validator

from vouch_server.apps.base import Action, Data, Parameters
from vouch_server.apps.sandbox.common import IsoDate, Sandbox, Short, TimeHM, search_action
from vouch_server.apps.sandbox.food_data import MENUS, TABLES
from vouch_server.core.errors import VouchError


class Cart(Parameters):
    item_id: Short
    quantity: int = Field(ge=1, le=12)


class OrderLine(Parameters):
    item_id: Short
    quantity: int = Field(ge=1, le=20)


class PrepareOrder(Parameters):
    items: list[OrderLine] = Field(min_length=1, max_length=12)
    address: Short
    dietary_notes: str = Field(default="", max_length=200)


class PrepareTable(Parameters):
    table_id: Short
    date: IsoDate
    time: TimeHM
    guests: int = Field(ge=1, le=12)
    dietary_notes: str = Field(default="", max_length=200)

    @model_validator(mode="after")
    def valid_date(self) -> Self:
        date.fromisoformat(self.date)
        return self


def _order_line(by_id: dict[str, Data], line: Data) -> tuple[Data, int, int]:
    item = by_id.get(line["item_id"])
    if item is None:
        raise VouchError(422, "UNKNOWN_ITEM", "Choose an item from this menu")
    qty = int(line["quantity"])
    entry: Data = {
        "item_id": item["item_id"],
        "name": item["dish"],
        "restaurant": item["name"],
        "qty": qty,
        "unit_price_inr": int(item["price_inr"]),
        "amount_inr": qty * int(item["price_inr"]),
        "vegetarian": bool(item.get("vegetarian", False)),
        "allergens": list(item.get("allergens", [])),
    }
    return entry, int(item.get("delivery_fee_inr", 40)), int(item.get("packaging_fee_inr", 30))


def _prepare_food_preview(menu: list[Data], app_title: str) -> Callable[[Data], Data]:
    by_id = {item["item_id"]: item for item in menu}

    def preview(p: Data) -> Data:
        lines: list[Data] = []
        restaurants: set[str] = set()
        delivery_fee = 0
        packaging_fee = 0
        for line in p["items"]:
            entry, deliv, pack = _order_line(by_id, line)
            restaurants.add(str(entry["restaurant"]))
            delivery_fee = max(delivery_fee, deliv)
            packaging_fee = max(packaging_fee, pack)
            lines.append(entry)
        if len(restaurants) > 1:
            raise VouchError(422, "MIXED_RESTAURANTS", "Prepare one restaurant per food order")
        subtotal = sum(int(x["amount_inr"]) for x in lines)
        fees = delivery_fee + packaging_fee
        restaurant = next(iter(restaurants))
        shared = ["Sandbox delivery address", "Selected dishes and quantities"]
        if p.get("dietary_notes"):
            shared.append("Dietary and allergy notes")
        return {
            "kind": "food_order",
            "title": f"Food order from {restaurant} via {app_title} (sandbox)",
            "restaurant": restaurant,
            "items": lines,
            "subtotal_inr": subtotal,
            "fees_inr": fees,
            "fee_breakdown": {"delivery_inr": delivery_fee, "packaging_inr": packaging_fee},
            "total_inr": subtotal + fees,
            "address": p["address"],
            "dietary_notes": p.get("dietary_notes", ""),
            "shared_data": shared,
        }

    return preview


def _prepare_table_preview(p: Data) -> Data:
    table = next((t for t in TABLES if t["table_id"] == p["table_id"]), None)
    if table is None:
        raise VouchError(422, "UNKNOWN_ITEM", "Choose a restaurant table from this sandbox")
    guests = int(p["guests"])
    if guests > int(table["max_guests"]):
        raise VouchError(422, "TOO_MANY_GUESTS", f"{table['name']} seats at most {table['max_guests']} guests")
    if p["time"] not in table["slots"]:
        raise VouchError(422, "SLOT_UNAVAILABLE", f"Choose an open slot: {', '.join(table['slots'])}")
    subtotal = guests * int(table["per_guest_deposit_inr"])
    fees = int(table["booking_fee_inr"])
    shared = ["Sandbox reservation name", "Party size, date and time"]
    if p.get("dietary_notes"):
        shared.append("Dietary notes")
    return {
        "kind": "table",
        "title": f"Table for {guests} at {table['name']} on {p['date']} at {p['time']} (sandbox)",
        "items": [
            {
                "item_id": table["table_id"],
                "name": f"Table at {table['name']} ({p['date']} {p['time']})",
                "qty": guests,
                "unit_price_inr": int(table["per_guest_deposit_inr"]),
                "amount_inr": subtotal,
                "vegetarian": bool(table["vegetarian_options"]),
                "allergens": list(table["allergens"]),
                "date": p["date"],
                "time": p["time"],
                "access": table["access"],
            }
        ],
        "subtotal_inr": subtotal,
        "fees_inr": fees,
        "fee_breakdown": {"booking_fee_inr": fees},
        "total_inr": subtotal + fees,
        "address": table["address"],
        "date": p["date"],
        "time": p["time"],
        "guests": guests,
        "shared_data": shared,
    }


def _cart_preview(menu: list[Data]) -> Callable[[Data], Data]:
    def preview(p: Data) -> Data:
        for item in menu:
            if p["item_id"] == item["item_id"]:
                return {
                    **p,
                    "restaurant": item["name"],
                    "dish": item["dish"],
                    "total_inr": p["quantity"] * item["price_inr"],
                }
        raise VouchError(422, "UNKNOWN_ITEM", "Choose an item from this menu")

    return preview


def build_food_app(app: str, name: str) -> Sandbox:
    menu = MENUS[app]
    preview = _cart_preview(menu)

    def cart(c: Connection, user_id: str, p: Data) -> Data:
        return {"cart": preview(p)}

    order_preview = _prepare_food_preview(menu, name)
    actions: dict[str, Action] = {
        "search_restaurants": search_action(menu),
        "fill_cart": Action("Fill a food cart", "change", Cart, cart, preview),
        "prepare_order": Action(
            "Prepare a food delivery order (sandbox)",
            "change",
            PrepareOrder,
            lambda c, u, p: {"prepared": order_preview(p)},
            order_preview,
        ),
    }
    if app == "zomato":
        actions["search_tables"] = search_action(TABLES, "Search Jaipur restaurant tables")
        actions["prepare_table"] = Action(
            "Prepare a restaurant table booking (sandbox)",
            "change",
            PrepareTable,
            lambda c, u, p: {"prepared": _prepare_table_preview(p)},
            _prepare_table_preview,
        )

    return Sandbox(
        name + " (sandbox)",
        "Explore fictional Jaipur menus and prepare a sandbox order or booking.",
        ("Place real orders", "Pay"),
        actions,
        "Food",
    )


SWIGGY_APP = build_food_app("swiggy", "Swiggy")
ZOMATO_APP = build_food_app("zomato", "Zomato")
