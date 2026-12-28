"""Public billing API for accounts, jobs and test payments."""

from __future__ import annotations

from typing import Any

import httpx as httpx

from vouch_server.core.context import Context

from . import checkout
from .accounts import IST as IST
from .accounts import _month_bounds as _month_bounds
from .accounts import _user_row as _user_row
from .accounts import account_state as account_state
from .accounts import ensure_guest_trial as ensure_guest_trial
from .accounts import has_pro as has_pro
from .accounts import is_demo_or_test_exempt as is_demo_or_test_exempt
from .accounts import is_guest_email as is_guest_email
from .accounts import ledger_view as ledger_view
from .accounts import monthly_free_used as monthly_free_used
from .accounts import my_billing as my_billing
from .accounts import require_pro as require_pro
from .checkout import STRIPE_API as STRIPE_API
from .checkout import _activate_product as _activate_product
from .checkout import _cancel_stripe_subscription as _cancel_stripe_subscription
from .checkout import _create_stripe_session as _create_stripe_session
from .checkout import complete_builtin_checkout as complete_builtin_checkout
from .credits import _append_ledger as _append_ledger
from .credits import balances as balances
from .credits import charge_hold as charge_hold
from .credits import release_hold as release_hold
from .jobs import check_and_hold as check_and_hold
from .jobs import job_billing_summary as job_billing_summary
from .jobs import lookup_idempotency as lookup_idempotency
from .jobs import quote as quote
from .jobs import resolve_job_tier as resolve_job_tier
from .jobs import save_idempotency as save_idempotency
from .plans import EXTRA_PACK_CREDITS as EXTRA_PACK_CREDITS
from .plans import EXTRA_PACK_USD_CENTS as EXTRA_PACK_USD_CENTS
from .plans import FREE_MONTHLY_JOBS as FREE_MONTHLY_JOBS
from .plans import NETWORK_JOB_CREDITS as NETWORK_JOB_CREDITS
from .plans import PRO_MONTHLY_CREDITS as PRO_MONTHLY_CREDITS
from .plans import PRO_MONTHLY_USD_CENTS as PRO_MONTHLY_USD_CENTS
from .plans import PRODUCTS as PRODUCTS
from .plans import TRIAL_CREDITS as TRIAL_CREDITS
from .plans import TRIAL_DAYS as TRIAL_DAYS
from .plans import VOUCH_JOB_CREDITS as VOUCH_JOB_CREDITS
from .plans import Product as Product
from .plans import Tier as Tier
from .plans import credit_cost as credit_cost
from .plans import plans as plans
from .plans import pricing_summary as pricing_summary
from .webhooks import WEBHOOK_TOLERANCE_SECONDS as WEBHOOK_TOLERANCE_SECONDS
from .webhooks import handle_stripe_webhook as handle_stripe_webhook
from .webhooks import verify_stripe_signature as verify_stripe_signature


# Resolve outbound Stripe calls here so replacing either helper on this module still works.
def start_checkout(ctx: Context, user_id: str, product: Product) -> dict[str, Any]:
    return checkout.start_checkout(ctx, user_id, product, create_session=_create_stripe_session)


def cancel_plan(ctx: Context, user_id: str) -> dict[str, Any]:
    return checkout.cancel_plan(ctx, user_id, cancel_subscription=_cancel_stripe_subscription)
