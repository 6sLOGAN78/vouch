"""Plan options, test products and job prices."""

from __future__ import annotations

from typing import Any, Literal

from vouch_server.core.settings import Settings

FREE_MONTHLY_JOBS = 3
PRO_MONTHLY_USD_CENTS = 1000
PRO_MONTHLY_CREDITS = 100
EXTRA_PACK_USD_CENTS = 500
EXTRA_PACK_CREDITS = 50
NETWORK_JOB_CREDITS = 1
VOUCH_JOB_CREDITS = 3
TRIAL_CREDITS = 100
TRIAL_DAYS = 30

Product = Literal["pro_monthly", "credits_50"]
Tier = Literal["network", "vouch"]

PRODUCTS: dict[str, dict[str, Any]] = {
    "pro_monthly": {
        "id": "pro_monthly",
        "name": "Vouch Pro (monthly)",
        "mode": "subscription",
        "price_usd": 10,
        "amount_usd_cents": PRO_MONTHLY_USD_CENTS,
        "credits": PRO_MONTHLY_CREDITS,
        "interval": "month",
        "description": "Vouch agents, scheduled tasks, and 100 credits every month.",
    },
    "credits_50": {
        "id": "credits_50",
        "name": "Extra 50 credits",
        "mode": "payment",
        "price_usd": 5,
        "amount_usd_cents": EXTRA_PACK_USD_CENTS,
        "credits": EXTRA_PACK_CREDITS,
        "interval": None,
        "description": "50 extra credits added to your ledger immediately.",
    },
}


def pricing_summary() -> dict[str, int]:
    return {
        "free_monthly_jobs": FREE_MONTHLY_JOBS,
        "pro_monthly_usd": PRO_MONTHLY_USD_CENTS // 100,
        "pro_monthly_credits": PRO_MONTHLY_CREDITS,
        "extra_pack_usd": EXTRA_PACK_USD_CENTS // 100,
        "extra_pack_credits": EXTRA_PACK_CREDITS,
        "network_job_credits": NETWORK_JOB_CREDITS,
        "vouch_job_credits": VOUCH_JOB_CREDITS,
    }


def credit_cost(tier: str) -> int:
    return VOUCH_JOB_CREDITS if tier == "vouch" else NETWORK_JOB_CREDITS


def _plan_options() -> list[dict[str, Any]]:
    return [
        {
            "id": "free",
            "name": "Free",
            "price_usd": 0,
            "interval": "month",
            "monthly_jobs": FREE_MONTHLY_JOBS,
            "monthly_credits": 0,
            "includes_vouch_agents": False,
            "includes_scheduled_tasks": False,
            "features": [
                f"{FREE_MONTHLY_JOBS} jobs a month with network agents",
                "Hidden test checks and full audit log",
            ],
        },
        {
            "id": "pro",
            "product": "pro_monthly",
            "name": "Vouch Pro",
            "price_usd": PRO_MONTHLY_USD_CENTS // 100,
            "interval": "month",
            "monthly_jobs": None,
            "monthly_credits": PRO_MONTHLY_CREDITS,
            "includes_vouch_agents": True,
            "includes_scheduled_tasks": True,
            "features": [
                "Vouch agents (assistant, concierge, scheduler)",
                "Scheduled and repeating tasks",
                f"{PRO_MONTHLY_CREDITS} credits every month (1 per network job, 3 per Vouch agent job)",
            ],
        },
    ]


def plans(settings: Settings) -> dict[str, Any]:
    mode = "stripe_test" if settings.stripe_enabled else "builtin_test"
    notice = (
        "Stripe test mode only. No real money is charged."
        if settings.stripe_enabled
        else "Built-in test checkout. No card details are accepted and no real money is charged."
    )
    return {
        "test_mode": True,
        "checkout_mode": mode,
        "notice": notice,
        "credit_costs": {"network": NETWORK_JOB_CREDITS, "vouch": VOUCH_JOB_CREDITS},
        "plans": _plan_options(),
        "credit_packs": [
            {
                "id": "credits_50",
                "name": "Extra 50 credits",
                "price_usd": EXTRA_PACK_USD_CENTS // 100,
                "credits": EXTRA_PACK_CREDITS,
            }
        ],
    }
