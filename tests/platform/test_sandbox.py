from dataclasses import replace

import pytest

from vouch_server.apps import vault
from vouch_server.apps.sandbox import APPS
from vouch_server.core.context import Context
from vouch_server.core.errors import VouchError


def test_sandboxes(ctx: Context) -> None:
    sealed = vault.issue(ctx.settings)
    token = vault.unlock(ctx.settings, sealed)
    assert token and token not in sealed
    with pytest.raises(VouchError):
        vault.unlock(replace(ctx.settings, secret_key="different"), sealed)
    with ctx.db.tx() as c:
        for name, app in APPS.items():
            assert "sandbox" in app.name.lower()
            assert not {"pay", "order", "book", "send", "delete"}.intersection(app.actions)
            if name in ("swiggy", "zomato", "makemytrip"):
                action = "search_hotels" if name == "makemytrip" else "search_restaurants"
                items = app.run(c, "u", token, action, {"query": "Jaipur"})["results"]
                assert len(items) >= 2
                if name != "makemytrip":
                    p = {"item_id": items[0]["item_id"], "quantity": 4}
                    cart = app.run(c, "u", token, "fill_cart", p)["cart"]
                    assert cart["total_inr"] == 4 * items[0]["price_inr"]
    with pytest.raises(VouchError):
        APPS["calendar"].actions["busy_times"].validate({"start": "2027-02-29", "end": "2027-03-01"})
