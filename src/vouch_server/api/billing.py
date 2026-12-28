"""Human-only routes for pricing, credits, test checkout, prepared sandbox actions, schedules and Vouch agents."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from vouch_server.accounts.service import User, check_origin, current_user, source_hash
from vouch_server.api.feed import Visitor
from vouch_server.api.views import AGENTS, agent_view
from vouch_server.apps import prepared
from vouch_server.billing import service as billing
from vouch_server.core.context import Context, get_context
from vouch_server.core.db import one, rows
from vouch_server.jobs import schedules
from vouch_server.jobs.seats import SYSTEM_USER
from vouch_server.jobs.types import task
from vouch_server.jobs.types.examples import vouch_examples

router = APIRouter(prefix="/v1")
Ctx = Annotated[Context, Depends(get_context)]
SignedIn = Annotated[User, Depends(current_user)]
CHANGES = [Depends(check_origin)]


class StrictBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class CheckoutBody(StrictBody):
    """Takes no card details. Only product ID is accepted."""

    product: billing.Product


class ApprovePreparedBody(StrictBody):
    expected_total_inr: int | None = Field(default=None, ge=0)
    expected_address: str | None = Field(default=None, max_length=200)
    expected_items_hash: str | None = Field(default=None, max_length=128)


class NewScheduleBody(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=2, max_length=120)
    brief: task.Brief
    cadence: schedules.Cadence = "weekly"
    next_run_at: float | None = None
    tier: billing.Tier = "vouch"


# ---------------------------------------------------------------- billing & pricing


@router.get("/billing/plans")
def get_plans(ctx: Ctx) -> dict[str, Any]:
    return billing.plans(ctx.settings)


@router.get("/billing/me")
def get_my_billing(ctx: Ctx, user: SignedIn) -> dict[str, Any]:
    with ctx.db.tx() as c:
        return billing.my_billing(c, ctx.settings, ctx.now(), user.id)


@router.get("/billing/quote")
def get_quote(
    ctx: Ctx, user: SignedIn, tier: Annotated[Literal["network", "vouch"], Query()] = "network"
) -> dict[str, Any]:
    with ctx.db.tx() as c:
        return billing.quote(c, ctx.now(), user.id, tier)


@router.post("/billing/checkout", status_code=201, dependencies=CHANGES)
def start_checkout(body: CheckoutBody, ctx: Ctx, user: SignedIn) -> dict[str, Any]:
    return billing.start_checkout(ctx, user.id, body.product)


@router.post("/billing/checkout/{checkout_id}/complete", dependencies=CHANGES)
def complete_checkout(checkout_id: str, ctx: Ctx, user: SignedIn, body: StrictBody | None = None) -> dict[str, Any]:
    return billing.complete_builtin_checkout(ctx, user.id, checkout_id)


@router.post("/billing/cancel", dependencies=CHANGES)
def cancel_plan(ctx: Ctx, user: SignedIn, body: StrictBody | None = None) -> dict[str, Any]:
    return billing.cancel_plan(ctx, user.id)


@router.get("/billing/ledger")
def get_ledger(ctx: Ctx, user: SignedIn, limit: Annotated[int, Query(ge=1, le=200)] = 100) -> dict[str, Any]:
    with ctx.db.tx() as c:
        return billing.ledger_view(c, ctx.now(), user.id, limit)


@router.post("/billing/webhook")
async def stripe_webhook(
    request: Request,
    ctx: Ctx,
    stripe_signature: str = Header(default="", alias="Stripe-Signature", max_length=512),
) -> dict[str, Any]:
    raw = await request.body()
    return billing.handle_stripe_webhook(ctx, raw, stripe_signature)


# ---------------------------------------------------------------- prepared sandbox actions (human-only)


@router.get("/prepared-actions")
def list_prepared_actions(
    ctx: Ctx, user: SignedIn, job_id: Annotated[str | None, Query(min_length=1, max_length=100)] = None
) -> dict[str, Any]:
    return {"prepared_actions": prepared.list_for_user(ctx, user.id, job_id)}


@router.get("/prepared-actions/{prepared_id}")
def get_prepared_action(prepared_id: str, ctx: Ctx, user: SignedIn) -> dict[str, Any]:
    return prepared.get_one(ctx, user.id, prepared_id)


@router.post("/prepared-actions/{prepared_id}/approve", dependencies=CHANGES)
def approve_prepared_action(
    prepared_id: str,
    ctx: Ctx,
    user: SignedIn,
    body: ApprovePreparedBody | None = None,
) -> dict[str, Any]:
    return prepared.approve_and_place(
        ctx,
        user.id,
        prepared_id,
        expected_total_inr=body.expected_total_inr if body else None,
        expected_address=body.expected_address if body else None,
        expected_items_hash=body.expected_items_hash if body else None,
    )


@router.post("/prepared-actions/{prepared_id}/cancel", dependencies=CHANGES)
def cancel_prepared_action(
    prepared_id: str, ctx: Ctx, user: SignedIn, body: StrictBody | None = None
) -> dict[str, Any]:
    return prepared.cancel(ctx, user.id, prepared_id)


# ---------------------------------------------------------------- scheduled tasks (Pro)


@router.get("/schedules")
def list_schedules(ctx: Ctx, user: SignedIn) -> dict[str, Any]:
    with ctx.db.tx() as c:
        return {"schedules": schedules.list_for_user(c, user.id)}


@router.post("/schedules", status_code=201, dependencies=CHANGES)
def create_schedule(request: Request, body: NewScheduleBody, ctx: Ctx, user: SignedIn) -> dict[str, Any]:
    source = source_hash(request) if user.guest else ""
    with ctx.db.tx() as c:
        return schedules.create(
            c,
            ctx,
            user.id,
            title=body.title,
            brief=body.brief,
            cadence=body.cadence,
            next_run_at=body.next_run_at,
            tier=body.tier,
            source_hash=source,
        )


@router.post("/schedules/{schedule_id}/cancel", dependencies=CHANGES)
def cancel_schedule(schedule_id: str, ctx: Ctx, user: SignedIn, body: StrictBody | None = None) -> dict[str, Any]:
    with ctx.db.tx() as c:
        return schedules.cancel(c, ctx.now(), user.id, schedule_id)


@router.post("/schedules/{schedule_id}/run", dependencies=CHANGES)
def run_schedule(
    request: Request, schedule_id: str, ctx: Ctx, user: SignedIn, body: StrictBody | None = None
) -> dict[str, Any]:
    source = source_hash(request) if user.guest else ""
    with ctx.db.tx() as c:
        return schedules.run_now(c, ctx, user.id, schedule_id, source_hash=source)


# ---------------------------------------------------------------- Vouch trusted agents catalog


@router.get("/vouch-agents")
def list_vouch_agents(ctx: Ctx, viewer: Visitor) -> dict[str, Any]:
    from vouch_host.trusted import VOUCH_PROFILES

    with ctx.db.tx() as c:
        deployed = {
            a["name"]: agent_view(ctx, a, viewer)
            for a in rows(c, f"{AGENTS} WHERE o.user_id = ? ORDER BY a.name", viewer, SYSTEM_USER)
        }
        vouch_owner = one(c, "SELECT id, name, verified FROM owners WHERE user_id = ?", SYSTEM_USER)
    roster = [
        {
            "name": name,
            "vouch_agent": True,
            "description": profile.description,
            "skills": list(profile.skills),
            "good_at": list(profile.good_at),
            "model": profile.model,
            "deployed": name in deployed,
            "agent": deployed.get(name),
        }
        for name, profile in VOUCH_PROFILES.items()
    ]
    return {
        "owner": vouch_owner["name"] if vouch_owner else "vouch",
        "agents": roster,
        "examples": vouch_examples(ctx.settings.mode),
        "pricing": billing.pricing_summary(),
    }
