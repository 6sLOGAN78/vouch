"""Batch only cache misses. Neither persistent nor model-facing answers use caller IDs."""

import json
import secrets
from collections.abc import Sequence

from vouch_network.trace import span

from . import prompts
from .client import ModelClient, ModelError, Object, Request
from .replay import MissingRecording, ReplayStore
from .schema import matches

_ROLES = {
    "breaker": (prompts.BREAKER_VERSION, prompts.BREAKER_SYSTEM, prompts.BREAKER_SCHEMA),
    "judge": (prompts.JUDGE_VERSION, prompts.JUDGE_SYSTEM, prompts.JUDGE_SCHEMA),
    "work_breaker": (prompts.WORK_BREAKER_VERSION, prompts.WORK_BREAKER_SYSTEM, prompts.WORK_BREAKER_SCHEMA),
    "work_judge": (prompts.WORK_JUDGE_VERSION, prompts.WORK_JUDGE_SYSTEM, prompts.JUDGE_SCHEMA),
}
_CARD_TYPES = ("venue_fit", "day_schedule", "cost_block", "work_part", "need_check", "coverage")
ROLE_OF_SKILL = {
    "trip.break": "breaker",
    "trip.judge": "judge",
    "work.break": "work_breaker",
    "work.judge": "work_judge",
}


def _check_answer(answer: Object, schema: Object) -> None:
    """Checks only the form. A wrong claim is sent as it is, and Vouch counts it as a miss."""
    if "card_id" in answer or not matches({"answers": [dict(answer, card_id="")]}, schema):
        raise ModelError("invalid_reply")


def _batch(
    client: ModelClient, parts: Object, missing: dict[str, Object], system: str, schema: Object
) -> dict[str, Object]:
    aliases: dict[str, str] = {}
    cards = []
    for original, card in missing.items():
        alias = secrets.token_hex(4)
        while alias in aliases or alias in missing:
            alias = secrets.token_hex(4)
        aliases[alias] = original
        cards.append({"card_id": alias, **card})
    secrets.SystemRandom().shuffle(cards)
    data = {"instructions": parts["instructions"], "needs": parts["needs"], "cards": cards}
    # Escape angle brackets so card text cannot close the data boundary.
    text = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", r"\u003c").replace(">", r"\u003e")
    request = Request(
        parts["role"],
        parts["model"],
        parts["prompt_version"],
        system,
        f"<review_data>\n{text}\n</review_data>",
        schema,
        max_tokens=6000 if parts["role"].startswith("work") else 4096,
    )
    with span("model", "review") as row_span:
        reply = client.ask(request)
        row_span.update(model=parts["model"], tokens_in=reply.tokens_in, tokens_out=reply.tokens_out, cost=reply.cost)
        result = reply.data
    with span("check", "form"):
        return _validated(result, schema, aliases)


def _validated(result: Object, schema: Object, aliases: dict[str, str]) -> dict[str, Object]:
    if not matches(result, schema):
        raise ModelError("invalid_reply")
    answers = {}
    batch_ids = set(aliases)
    for row in result["answers"]:
        answer = row.copy()
        alias = answer.pop("card_id")
        if alias not in aliases:
            raise ModelError("invalid_reply")
        # A model may repeat a temporary ID in its prose. Never cache it.
        text = json.dumps(answer, ensure_ascii=False)
        if any(identifier in text for identifier in batch_ids):
            raise ModelError("unsafe_recording")
        original = aliases.pop(alias)
        _check_answer(answer, schema)
        answers[original] = answer
    if aliases:
        raise ModelError("invalid_reply")
    return answers


def review_cards(
    client: ModelClient | None,
    store: ReplayStore,
    mode: str,
    role: str,
    model: str,
    instructions: str,
    needs: str,
    cards: Sequence[Object],
) -> dict[str, Object]:
    if mode not in ("live", "replay") or role not in _ROLES or len(instructions) > 4000 or len(needs) > 300:
        raise ModelError("invalid_request")
    version, system, schema = _ROLES[role]
    parts = dict(role=role, model=model, prompt_version=version, instructions=instructions, needs=needs)
    answers: dict[str, Object] = {}
    missing: dict[str, Object] = {}
    for card in cards:
        identifier = card.get("card_id")
        if (
            not isinstance(identifier, str)
            or not identifier
            or identifier in answers
            or identifier in missing
            or card.get("type") not in _CARD_TYPES
            or not isinstance(card.get("content"), dict)
        ):
            raise ModelError("invalid_request")
        public = {"type": card["type"], "content": card["content"]}
        saved = store.get(dict(parts, card=public))
        if saved is not None:
            _check_answer(saved, schema)
            answers[identifier] = saved
        elif mode == "replay":
            raise MissingRecording
        else:
            missing[identifier] = public

    if answers:
        with span("model", "review") as s:
            s.update(model=model, status="recorded")
    if missing:
        if client is None:
            raise ModelError("invalid_request")
        try:
            fresh = _batch(client, parts, missing, system, schema)
        except ModelError as e:
            if e.kind not in ("invalid_reply", "unsafe_recording"):
                raise
            fresh = _batch(client, parts, missing, system, schema)  # a model slips now and then: ask once more
        store.put_many((dict(parts, card=missing[key]), answer) for key, answer in fresh.items())
        answers.update(fresh)
    return answers
