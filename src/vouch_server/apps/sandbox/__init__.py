"""Fictional Jaipur sandbox fixtures. Completed changes live in the approval and prepared-action ledgers."""

from vouch_server.apps.base import App
from vouch_server.apps.sandbox.calendar import CALENDAR_APP
from vouch_server.apps.sandbox.calendar import busy_times as _busy
from vouch_server.apps.sandbox.food import SWIGGY_APP, ZOMATO_APP
from vouch_server.apps.sandbox.messaging import GMAIL_APP, SLACK_APP
from vouch_server.apps.sandbox.social import INSTAGRAM_APP
from vouch_server.apps.sandbox.travel import MAKEMYTRIP_APP, UBER_APP
from vouch_server.apps.sandbox.workspace import DOCS_APP, DRIVE_APP, GITHUB_APP, NOTION_APP, SHEETS_APP

PREPARED_ACTION_KINDS: dict[tuple[str, str], str] = {
    ("swiggy", "prepare_order"): "food_order",
    ("zomato", "prepare_order"): "food_order",
    ("zomato", "prepare_table"): "table",
    ("makemytrip", "prepare_stay"): "stay",
    ("uber", "prepare_ride"): "cab",
    ("calendar", "prepare_event"): "calendar",
}

APPS: dict[str, App] = {
    "drive": DRIVE_APP,
    "docs": DOCS_APP,
    "sheets": SHEETS_APP,
    "notion": NOTION_APP,
    "slack": SLACK_APP,
    "github": GITHUB_APP,
    "instagram": INSTAGRAM_APP,
    "uber": UBER_APP,
    "calendar": CALENDAR_APP,
    "gmail": GMAIL_APP,
    "swiggy": SWIGGY_APP,
    "zomato": ZOMATO_APP,
    "makemytrip": MAKEMYTRIP_APP,
}

__all__ = ["APPS", "PREPARED_ACTION_KINDS", "_busy"]
