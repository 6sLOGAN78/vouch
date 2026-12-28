"""A scope is an action ID within a particular app."""

import json
from sqlite3 import Connection

from vouch_server.apps import prepared, vault
from vouch_server.apps.base import App, Data
from vouch_server.apps.sandbox import APPS
from vouch_server.core import events
from vouch_server.core.context import Context, new_id
from vouch_server.core.db import dumps, one, rows
from vouch_server.core.errors import VouchError, not_found
from vouch_server.platform import logs
from vouch_server.platform.notifications import notify


def lookup(app: str) -> App:
    if app not in APPS:
        raise not_found("app")
    return APPS[app]


def active(c: Connection, user_id: str, app: str) -> Data | None:
    return one(c, "SELECT * FROM connections WHERE user_id=? AND app=? AND status='connected'", user_id, app)


def describe(c: Connection, user_id: str, app: str) -> Data:
    service = lookup(app)
    connection = active(c, user_id, app)
    scopes = json.loads(connection["scopes"]) if connection else []
    usage = rows(
        c,
        """SELECT json_extract(data,'$.agent') AS agent,json_extract(data,'$.action') AS action,ts
                 FROM events WHERE type='APP_USED' AND json_extract(data,'$.user_id')=?
                 AND json_extract(data,'$.app')=? ORDER BY seq DESC""",
        user_id,
        app,
    )
    return {
        "app": app,
        "name": service.name,
        "category": service.category,
        "sandbox": True,
        "description": service.description,
        "connected": bool(connection),
        "connected_at": connection["created_at"] if connection else None,
        "scopes": [
            {"id": key, "label": a.label, "kind": a.kind, "granted": key in scopes}
            for key, a in service.actions.items()
        ],
        "never": list(service.never),
        "used_by": usage,
    }


def change(ctx: Context, user_id: str, app: str, scopes: list[str] | None) -> Data:
    service = lookup(app)
    if scopes is not None and (
        not scopes or len(set(scopes)) != len(scopes) or not set(scopes) <= service.actions.keys()
    ):
        raise VouchError(422, "INVALID_SCOPES", "Choose access from this app's list")
    with ctx.db.tx() as c:
        now = float(ctx.now())
        current = active(c, user_id, app)
        if current and scopes is not None and set(json.loads(current["scopes"])) == set(scopes):
            return describe(c, user_id, app)
        if current:
            c.execute(
                """UPDATE approvals SET status='revoked' WHERE user_id=? AND app=?
                         AND (status IN ('pending','allowed') OR (kind='read' AND status='used'))""",
                (user_id, app),
            )
            prepared.cancel_for_app(c, now, user_id, app)
            c.execute("DELETE FROM connections WHERE user_id=? AND app=?", (user_id, app))
        if scopes:
            connection = new_id("conn")
            c.execute(
                """INSERT INTO connections(id,user_id,app,mode,scopes,encrypted_token,status,created_at)
                         VALUES(?,?,?,'sandbox',?,?,'connected',?)""",
                (connection, user_id, app, dumps(scopes), vault.issue(ctx.settings), now),
            )
            notify(c, now, user_id, "connection", f"You connected {service.name}.", "/connections", connection)
        if scopes or current:
            action = "APP_CONNECTED" if scopes else "APP_DISCONNECTED"
            events.record(c, now, action, user_id, app=app, scopes=scopes or [])
            logs.log(action, user_id=user_id, app=app)
        return describe(c, user_id, app)
