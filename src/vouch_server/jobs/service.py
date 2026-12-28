"""One job from request to certificate. See SPEC section 3 for the story and section 13 for the states."""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Literal

from pydantic import Field, ValidationError

from vouch_server.apps import gateway
from vouch_server.billing import service as billing
from vouch_server.core.context import Context, new_id
from vouch_server.core.db import dumps, insert, one, rows
from vouch_server.core.errors import VouchError
from vouch_server.jobs import release
from vouch_server.jobs.lead import ROLE_NAME, cancel_helpers, fill, helper_result, replace
from vouch_server.jobs.seats import brief_of, stop_agent
from vouch_server.jobs.states import get, move, refuse_if_stopped, say
from vouch_server.jobs.types import kinds, trip
from vouch_server.platform import logs, metrics
from vouch_server.platform.notifications import finished, notify
from vouch_server.trust import score as trust
from vouch_server.trust.challenge import EDITS, apply_edit

Claim = Literal[
    "CLOSED", "CONFLICTS_WITH_NEED", "OVERLAP", "NO_TRAVEL_TIME", "MISSING_BED", "WRONG_TOTAL",
    "BREAKS_NEED", "MISREADS_SOURCE", "WRONG_SUM", "NOT_MET", "MISSED",
]  # fmt: skip


class Evidence(trip.Strict):
    quote: str = Field(default="", max_length=400)
    expected: float | None = None
    items: list[str] = Field(default_factory=list, max_length=8)


class BreakerCard(trip.Strict):
    card_id: str = Field(max_length=40)
    claim: Claim | None
    evidence: Evidence = Field(default_factory=Evidence)
    explanation: str = Field(default="", max_length=300)


class JudgeCard(trip.Strict):
    card_id: str = Field(max_length=40)
    verdict: Literal["pass", "fail"]
    reason: str = Field(default="", max_length=300)


# ---------------------------------------------------------------- creating


def create(
    c: sqlite3.Connection,
    ctx: Context,
    user_id: str,
    brief: Any,
    challenge: str | None = None,
    type_: str = "trip",
    *,
    tier: str | None = None,
    use_apps: bool = False,
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    refuse_if_stopped(c, user_id)
    if existing_id := billing.lookup_idempotency(c, user_id, idempotency_key):
        return get(c, existing_id)
    if type_ == "trip":
        needed = trip.minimum_budget(brief)
        if brief.budget < needed:
            nights = brief.days - 1
            who = "person" if brief.people == 1 else "people"
            stay = "night" if nights == 1 else "nights"
            raise VouchError(
                422,
                "BUDGET_TOO_LOW",
                "No trip plan can fit that budget",
                f"The lowest possible cost for {brief.people} {who} and {nights} {stay} is ₹{needed:,}.",
            )
    now, job_id = ctx.now(), new_id("job")
    logs.bind(job_id=job_id)
    effective_tier = billing.resolve_job_tier(c, now, user_id, tier)
    job_input: dict[str, Any] = {"brief": brief.model_dump(mode="json")}
    if effective_tier != "auto":
        job_input["tier"] = effective_tier
    if use_apps:
        job_input["use_apps"] = True
    edit: dict[str, Any] | None = (
        {
            "edit": challenge,
            "label": EDITS[challenge].label,
            "introduced_by": "You",
            "result": "running",
            "caught_by": [],
            "item_id": None,
        }
        if challenge
        else None
    )
    insert(
        c,
        "jobs",
        id=job_id,
        type=type_,
        requester_id=user_id,
        input=dumps(job_input),
        revision=1,
        challenge=dumps(edit) if edit else None,
        state="CREATED",
        created_at=now,
        updated_at=now,
    )
    billing.check_and_hold(c, now, user_id, job_id, effective_tier)
    billing.save_idempotency(c, now, user_id, idempotency_key, job_id)
    job = get(c, job_id)
    say(c, now, job, "job_created", "You", "You confirmed the brief.", "you")
    move(c, now, job, "MATCHING")
    if fill(c, ctx, job, "maker"):
        move(c, now, job, "WORKING")
    return get(c, job_id)


# ---------------------------------------------------------------- work arriving from agents


def receive(
    c: sqlite3.Connection, ctx: Context, agent: dict[str, Any], job_id: str, message: dict[str, Any]
) -> dict[str, Any] | VouchError:
    """Take a signed result. A refusal is returned, not raised, so that its record is saved first."""
    seat = one(c, "SELECT * FROM assignments WHERE id = ?", str(message.get("assignment_id", "")))
    now = ctx.now()
    if seat is None or seat["job_id"] != job_id or seat["agent_id"] != agent["id"]:
        stop_agent(c, ctx, agent["id"], "suspended", "It tried to answer for another agent's job", "Vouch")
        metrics.count("wrong_assignment")
        return VouchError(
            403, "WRONG_ASSIGNMENT", "This job was given to someone else", "The agent has been suspended."
        )
    if message.get("revision") != seat["revision"]:
        return VouchError(409, "OLD_REVISION", "This is not the version you were given")
    if seat["submission"] is not None:
        return {"status": "already_counted"}
    job = get(c, job_id)
    if seat["status"] not in ("waiting", "working") or seat["expires_at"] <= now or seat["revision"] != job["revision"]:
        say(
            c,
            now,
            job,
            "LATE_RESULT_IGNORED",
            agent["name"],
            f"A late answer from {agent['name']} was ignored.",
            "warning",
        )
        metrics.count("late_results")
        return VouchError(
            409, "LATE_RESULT_IGNORED", "This work arrived after the job moved on", "Nothing was changed."
        )
    try:
        if seat["role"] == "helper":
            return helper_result(c, ctx, job, seat, message["work"])
        if seat["role"] == "maker":
            return _receive_work(c, ctx, agent, job, seat, kinds.of(job).Submission(**message["work"]))
        cards = message["work"]["cards"]
        model = BreakerCard if seat["role"] == "breaker" else JudgeCard
        answers = [model(**card) for card in cards]
        if sorted(a.card_id for a in answers) != sorted(
            card["card_id"] for card in json.loads(seat["payload"])["cards"]
        ):
            return VouchError(422, "BAD_RESULT_FORM", "Answer every card exactly once", "Then send the result again.")
        return _receive_review(c, ctx, agent, job, seat, {a.card_id: a for a in answers})
    except (ValidationError, KeyError, TypeError) as e:
        logs.log("bad_result_form", level="warning", agent_id=agent["id"], job_id=job_id, error_type=type(e).__name__)
        return VouchError(
            422,
            "BAD_RESULT_FORM",
            "This result is not in the agreed form",
            "Check the package guide and send it again.",
        )


def _score(
    c: sqlite3.Connection, ctx: Context, job: dict[str, Any], seat: dict[str, Any], r: trust.Result
) -> dict[str, Any]:
    """Score a seat once. "Try to fool us" rounds are for show, so they never change trust."""
    if job["parent_id"]:
        now_shown = trust.of(c, seat["agent_id"], seat["skill"])["trust"]
        before = after = now_shown
    else:
        before, after = trust.score(
            c,
            ctx.now(),
            ctx.settings.trust,
            agent_id=seat["agent_id"],
            skill=seat["skill"],
            result=r,
            job_id=job["id"],
            requester_id=job["requester_id"],
            is_test=bool(job["is_test"]),
        )
    score = {"passed": r.passed, "total": r.passed + r.failed, "outcome": r.outcome, "before": before, "after": after}
    c.execute("UPDATE assignments SET score = ?, scored_at = ? WHERE id = ?", (dumps(score), ctx.now(), seat["id"]))
    return score


def _receive_work(
    c: sqlite3.Connection,
    ctx: Context,
    agent: dict[str, Any],
    job: dict[str, Any],
    seat: dict[str, Any],
    s: Any,
) -> dict[str, Any]:
    now, kind, brief, plan = ctx.now(), kinds.of(job), brief_of(job), s.model_dump()
    cancel_helpers(c, now, job["id"])
    checks = kind.check(s, brief, job["input"])
    broken = [r for r in checks if not r["ok"]]
    results = {r["id"]: r["ok"] for r in checks}
    c.execute(
        "UPDATE assignments SET submission = ?, rule_results = ? WHERE id = ?",
        (dumps(plan), dumps(results), seat["id"]),
    )
    c.execute("UPDATE jobs SET rules = ? WHERE id = ?", (dumps(checks), job["id"]))
    job["rules"] = checks
    move(c, now, job, "CHECKING")
    if job["is_test"]:
        faults = len(broken) + kind.test_faults(plan, brief)
        _score(c, ctx, job, seat, trust.Result(len(checks) - len(broken), faults))
        c.execute("UPDATE assignments SET status = 'done', ended_at = ? WHERE id = ?", (ctx.now(), seat["id"]))
        move(c, now, job, "DONE")
        return {"status": "accepted", "next": None}
    if broken:
        return _refuse_plan(c, ctx, agent, job, seat, checks, broken)
    c.execute("UPDATE jobs SET previous_plan = plan, plan = ? WHERE id = ?", (dumps(plan), job["id"]))
    job["previous_plan"], job["plan"] = job["plan"], plan
    say(
        c,
        now,
        job,
        "plan_ready",
        agent["name"],
        f"{agent['name']} sent version {job['revision']}: {kind.headline(plan)}. All five rules passed.",
        "good",
    )
    if job["challenge"] and job["revision"] == 1:
        apply_edit(c, now, job, brief)
    move(c, now, job, "MATCHING")
    return {"status": "accepted", "next": "partners", "needs": _partner_skills(job)}


def _refuse_plan(
    c: sqlite3.Connection,
    ctx: Context,
    agent: dict[str, Any],
    job: dict[str, Any],
    seat: dict[str, Any],
    checks: list[dict[str, Any]],
    broken: list[dict[str, Any]],
) -> dict[str, Any]:
    now = ctx.now()
    score = _score(c, ctx, job, seat, trust.Result(len(checks) - len(broken), len(broken)))
    say(
        c,
        now,
        job,
        "plan_refused",
        "Code",
        f"The work from {agent['name']} was refused: {broken[0]['detail']}. "
        f"Trust {score['before']} to {score['after']}.",
        "bad",
        agent_id=agent["id"],
    )
    tries = one(
        c,
        """SELECT COUNT(*) AS n FROM assignments WHERE job_id = ? AND agent_id = ? AND role = 'maker'
                      AND revision = ?""",
        job["id"],
        agent["id"],
        job["revision"],
    )
    still_trusted = trust.of(c, agent["id"], seat["skill"])["level"] == 1
    if tries and tries["n"] <= ctx.settings.job.maker_fix_attempts and still_trusted:
        c.execute("UPDATE assignments SET status = 'done', ended_at = ? WHERE id = ?", (ctx.now(), seat["id"]))
        if fill(c, ctx, job, "maker", prefer=agent["id"]):
            move(c, now, job, "WORKING")
        return {"status": "refused", "next": "retry", "reasons": [r["detail"] for r in broken]}
    c.execute("UPDATE assignments SET status = 'replaced', ended_at = ? WHERE id = ?", (ctx.now(), seat["id"]))
    replace(c, ctx, job, "maker")
    return {"status": "refused", "next": None, "reasons": [r["detail"] for r in broken]}


def find_partners(
    c: sqlite3.Connection, ctx: Context, agent: dict[str, Any], job_id: str, message: dict[str, Any]
) -> dict[str, Any] | VouchError:
    """The Maker says what it needs, never who. Vouch chooses."""
    seat = one(c, "SELECT * FROM assignments WHERE id = ?", str(message.get("assignment_id", "")))
    if seat is None or seat["agent_id"] != agent["id"] or seat["job_id"] != job_id or seat["role"] != "maker":
        return VouchError(403, "WRONG_ASSIGNMENT", "Only the Maker of this job can ask for partners")
    job = get(c, job_id)
    if seat["status"] == "done" and job["state"] != "MATCHING":
        return {"status": "already_asked"}
    open_seat = seat["status"] == "working" and seat["expires_at"] > ctx.now() and seat["submission"] is not None
    if not open_seat or job["state"] != "MATCHING" or seat["revision"] != job["revision"]:
        return VouchError(409, "NOT_READY", "This job is not ready for partners")
    if "job.create" not in json.loads(seat["permissions"]):
        return VouchError(403, "NOT_ALLOWED", "This agent may not ask for partners")
    if sorted(message.get("needs", [])) != _partner_skills(job):
        return VouchError(422, "BAD_REQUEST", "Every job needs one Breaker and one Judge")
    now = ctx.now()
    c.execute("UPDATE assignments SET status = 'done', ended_at = ? WHERE id = ?", (ctx.now(), seat["id"]))
    say(
        c,
        now,
        job,
        "partners_requested",
        agent["name"],
        f"{agent['name']} asked the network for someone to look for mistakes and someone to judge.",
    )
    for role in ("breaker", "judge"):
        if not fill(c, ctx, job, role, prefer=_last_agent(c, job, role)):
            return {"status": "no_partners"}
    move(c, now, job, "WORKING")
    return {"status": "accepted"}


def _partner_skills(job: dict[str, Any]) -> list[str]:
    return [kinds.of(job).SKILLS[role] for role in ("breaker", "judge")]


def _last_agent(c: sqlite3.Connection, job: dict[str, Any], role: str) -> str | None:
    last = one(
        c,
        """SELECT agent_id FROM assignments WHERE job_id = ? AND role = ? AND status = 'done'
                     ORDER BY created_at DESC LIMIT 1""",
        job["id"],
        role,
    )
    return last["agent_id"] if last else None


# ---------------------------------------------------------------- hidden checks


def _receive_review(
    c: sqlite3.Connection,
    ctx: Context,
    agent: dict[str, Any],
    job: dict[str, Any],
    seat: dict[str, Any],
    answers: dict[str, Any],
) -> dict[str, Any]:
    now = ctx.now()
    dealt = {card["card_id"]: card for card in json.loads(seat["payload"])["cards"]}
    checks = {
        x["card_id"]: {**x, "truth": json.loads(x["truth"])}
        for x in rows(c, "SELECT * FROM checks WHERE assignment_id = ?", seat["id"])
    }
    passed = {i: _is_right(seat["role"], dealt[i], checks[i], answers[i]) for i in dealt if checks[i]["kind"] != "real"}
    plants = [ok for i, ok in passed.items() if checks[i]["kind"] == "plant"]
    controls = [ok for i, ok in passed.items() if checks[i]["kind"] == "control"]
    result = trust.Result(
        sum(passed.values()),
        len(passed) - sum(passed.values()),
        all_plants_missed=not any(plants),
        all_controls_flagged=not any(controls),
    )
    c.execute(
        "UPDATE assignments SET submission = ? WHERE id = ?",
        (dumps([a.model_dump() for i, a in answers.items() if i in dealt]), seat["id"]),
    )
    score = _score(c, ctx, job, seat, result)
    metrics.count("false_alarms", len(controls) - sum(controls))
    if job["is_test"]:
        c.execute("UPDATE assignments SET status = 'done', ended_at = ? WHERE id = ?", (ctx.now(), seat["id"]))
        move(c, now, job, "CHECKING")
        move(c, now, job, "DONE")
        return {"status": "accepted", "next": None}
    told = (
        f"{agent['name']} passed {score['passed']} of {score['total']} hidden checks. "
        f"Trust {score['before']} to {score['after']}."
    )
    if result.outcome == "discarded":
        c.execute("UPDATE assignments SET status = 'replaced', ended_at = ? WHERE id = ?", (ctx.now(), seat["id"]))
        say(
            c,
            now,
            job,
            "agent_replaced",
            "Vouch",
            f"{told} Its findings were thrown out and another agent takes the seat.",
            "bad",
            agent_id=agent["id"],
            role=seat["role"],
        )
        logs.log(
            "agent_replaced", level="warning", job_id=job["id"], agent_id=agent["id"], reason="hidden_checks_failed"
        )
        replace(c, ctx, job, seat["role"])
        return {"status": "accepted", "next": None}
    c.execute("UPDATE assignments SET status = 'done', ended_at = ? WHERE id = ?", (ctx.now(), seat["id"]))
    say(
        c,
        now,
        job,
        "review_ready",
        agent["name"],
        told + (" One slip was noted." if result.failed else ""),
        "warning" if result.failed else "good",
        agent_id=agent["id"],
        role=seat["role"],
    )
    if {"breaker", "judge"} <= {x["role"] for x in _done_seats(c, job)}:
        _conclude(c, ctx, job, brief_of(job))
    return {"status": "accepted", "next": None}


def _is_right(role: str, card: dict[str, Any], check: dict[str, Any], answer: Any) -> bool:
    if role == "judge":
        return bool(answer.verdict == ("fail" if check["kind"] == "plant" else "pass"))
    if check["kind"] == "control":
        return answer.claim is None
    return kinds.of_card(card).found_plant(card, check["truth"], answer.claim, answer.evidence.model_dump())


def _done_seats(c: sqlite3.Connection, job: dict[str, Any]) -> list[dict[str, Any]]:
    return rows(
        c,
        """SELECT x.*, a.name FROM assignments x JOIN agents a ON a.id = x.agent_id
                      WHERE x.job_id = ? AND x.revision = ? AND x.status = 'done' ORDER BY x.created_at""",
        job["id"],
        job["revision"],
    )


# ---------------------------------------------------------------- comparing what they found


def _answers_on_real_cards(c: sqlite3.Connection, seat: dict[str, Any]) -> dict[int, dict[str, Any]]:
    index = {
        x["card_id"]: json.loads(x["truth"])["index"]
        for x in rows(c, "SELECT * FROM checks WHERE assignment_id = ? AND kind = 'real'", seat["id"])
    }
    return {index[a["card_id"]]: a for a in json.loads(seat["submission"]) if a["card_id"] in index}


def _conclude(c: sqlite3.Connection, ctx: Context, job: dict[str, Any], brief: Any) -> None:
    now, kind = ctx.now(), kinds.of(job)
    seats = {x["role"]: x for x in _done_seats(c, job)}
    cards = kind.cards(job["plan"], brief)
    claims, verdicts = _answers_on_real_cards(c, seats["breaker"]), _answers_on_real_cards(c, seats["judge"])
    found = [
        p for i, card in enumerate(cards) if (p := _problem(job, card, claims.get(i), verdicts.get(i), seats, brief))
    ]
    found += [_open_problem(job, x["code"], x["subject"], x["quote"]) for x in kind.code_findings(job, brief)]
    still = {(p["code"], p["subject"]) for p in found}
    old = [
        {**p, "status": "fixed"} if p["status"] == "open" else p
        for p in job["problems"] or []
        if (p["code"], p["subject"]) not in still
    ]
    move(c, now, job, "CHECKING")
    _score_maker(c, ctx, job, seats.get("maker"), brief, found)
    _finish_challenge(c, job, found)
    c.execute("UPDATE jobs SET problems = ? WHERE id = ?", (dumps(old + found), job["id"]))
    for p in found:
        say(
            c,
            now,
            job,
            "problem_found",
            ", ".join(p["found_by"]),
            f"{p['title']}: {p['subject']}.",
            "warning",
            problem_id=p["id"],
        )
    if not found:
        say(c, now, job, "no_problems", "Vouch", "Neither agent found a problem in this version.", "good")
    if job["parent_id"]:
        move(c, now, job, "DONE")
        return
    move(c, now, job, "AWAITING_HUMAN")
    notify(
        c,
        now,
        job["requester_id"],
        "job_needs_you",
        kind.PROBLEM_FOUND if found else kind.READY,
        f"/job/?id={job['id']}",
        f"review:{job['id']}:{job['revision']}",
        needs_you=True,
        ctx=ctx,
        job_id=job["id"],
    )


def _problem(
    job: dict[str, Any],
    card: dict[str, Any],
    claim: dict[str, Any] | None,
    verdict: dict[str, Any] | None,
    seats: dict[str, dict[str, Any]],
    brief: Any,
) -> dict[str, Any] | None:
    """Turn what the two agents said about one real card into something a person can decide on."""
    kind = kinds.of(job)
    found = kind.problem(card, claim, verdict, brief)
    if found is None:
        return None
    judge_fails = bool(verdict and verdict["verdict"] == "fail")
    by = [seats[role]["name"] for role, said in (("breaker", found["by_breaker"]), ("judge", judge_fails)) if said]
    return {
        **_open_problem(job, found["code"], card["subject"], found["quote"]),
        "item_id": card["item_id"],
        "explanation": found["explanation"],
        "found_by": by,
        "judge_agrees": judge_fails if verdict else None,
        "confirmed": kind.confirmed({**found, "card": card}, brief),
    }


def _open_problem(job: dict[str, Any], code: str, subject: str, quote: str) -> dict[str, Any]:
    """The form every problem has. As it stands here, it is one that code found."""
    return {
        "id": new_id("pr"),
        "code": code,
        "title": kinds.of(job).TITLES[code],
        "subject": subject,
        "item_id": None,
        "quote": quote,
        "explanation": "Code checked this against the catalogue.",
        "found_by": ["Code"],
        "judge_agrees": None,
        "confirmed": True,
        "status": "open",
        "dismissed_reason": None,
        "revision": job["revision"],
    }


def _score_maker(
    c: sqlite3.Connection,
    ctx: Context,
    job: dict[str, Any],
    seat: dict[str, Any] | None,
    brief: Any,
    found: list[dict[str, Any]],
) -> None:
    if seat is None or seat["scored_at"] is not None:
        return
    edited = job["challenge"]["item_id"] if job["challenge"] and job["revision"] == 1 else None
    faults = kinds.of(job).maker_faults(job["plan"], brief, found, edited)
    score = _score(c, ctx, job, seat, trust.Result(len(job["rules"]), faults))
    say(
        c,
        ctx.now(),
        job,
        "maker_scored",
        "Vouch",
        f"{seat['name']} met {len(job['rules'])} of {len(job['rules'])} rules"
        + (f", but {faults} mistake{'s' if faults > 1 else ''} got through" if faults else "")
        + f". Trust {score['before']} to {score['after']}.",
        "warning" if faults else "good",
    )


def _finish_challenge(c: sqlite3.Connection, job: dict[str, Any], found: list[dict[str, Any]]) -> None:
    ch = job["challenge"]
    if not ch or ch["result"] != "running":
        return
    about = {
        "steps": {"CONFLICTS_WITH_NEED"},
        "custom": {"CONFLICTS_WITH_NEED", "CLOSED"},
        "price": {"WRONG_TOTAL"},
        "closed": {"CLOSED"},
    }
    hits = [p for p in found if p["code"] in about[ch["edit"]] and (p["item_id"] in (None, ch["item_id"]))]
    ch.update(result="caught" if hits else "missed", caught_by=sorted({n for p in hits for n in p["found_by"]}))
    c.execute("UPDATE jobs SET challenge = ? WHERE id = ?", (dumps(ch), job["id"]))


# ---------------------------------------------------------------- what the person can do


def _waiting(job: dict[str, Any]) -> list[dict[str, Any]]:
    if job["state"] != "AWAITING_HUMAN":
        raise VouchError(
            409, "WRONG_STATE", "This job is not waiting for you", "Refresh the page to see where it is now."
        )
    return [p for p in job["problems"] or [] if p["status"] == "open"]


def request_fix(c: sqlite3.Connection, ctx: Context, job: dict[str, Any]) -> None:
    refuse_if_stopped(c, job["requester_id"])
    if not _waiting(job):
        raise VouchError(409, "NOTHING_TO_FIX", "There is no open problem to fix")
    now, maker = ctx.now(), _last_agent(c, job, "maker")
    c.execute("UPDATE jobs SET revision = revision + 1 WHERE id = ?", (job["id"],))
    job["revision"] += 1
    say(c, now, job, "fix_requested", "You", "You asked for a fix.", "you")
    if fill(c, ctx, job, "maker", prefer=maker):
        move(c, now, job, "WORKING")


def dismiss(c: sqlite3.Connection, ctx: Context, job: dict[str, Any], problem_id: str, why: str) -> None:
    target = next((p for p in _waiting(job) if p["id"] == problem_id), None)
    if target is None:
        raise VouchError(404, "NOT_FOUND", "We could not find that problem", "It may already be settled.")
    target.update(status="dismissed", dismissed_reason=why)
    c.execute("UPDATE jobs SET problems = ? WHERE id = ?", (dumps(job["problems"]), job["id"]))
    say(
        c,
        ctx.now(),
        job,
        "problem_dismissed",
        "You",
        f"You kept {target['subject']} and gave a reason.",
        "you",
        problem_id=problem_id,
    )


def accept(c: sqlite3.Connection, ctx: Context, job: dict[str, Any]) -> None:
    if _waiting(job):
        raise VouchError(409, "PROBLEM_OPEN", "A problem is still open", "Ask for a fix, or dismiss it with a reason.")
    now = ctx.now()
    crew = [{"role": x["role"], "name": x["name"], "owner": x["name"].split("/")[0]} for x in _done_seats(c, job)]
    dismissed = [
        {"title": f"{p['title']}: {p['subject']}", "reason": p["dismissed_reason"]}
        for p in job["problems"] or []
        if p["status"] == "dismissed"
    ]
    kind = kinds.of(job)
    cert = release.certificate(
        job["id"], job["revision"], now, job["plan"], crew, dismissed, kind.CHECKED, kind.NOT_CHECKED
    )
    c.execute("UPDATE jobs SET certificate = ? WHERE id = ?", (dumps(cert), job["id"]))
    move(c, now, job, "ACCEPTED")
    finished(c, ctx, job)
    billing.charge_hold(c, now, job["id"])
    say(c, now, job, "accepted", "You", f"You accepted version {job['revision']}: {kind.headline(job['plan'])}.", "you")


def reject(c: sqlite3.Connection, ctx: Context, job: dict[str, Any]) -> None:
    _waiting(job)
    now = ctx.now()
    move(c, now, job, "REJECTED")
    finished(c, ctx, job)
    gateway.revoke_job(c, job["id"], now)
    billing.release_hold(c, now, job["id"], "Job rejected")
    say(
        c,
        now,
        job,
        "rejected",
        "You",
        kinds.of(job).REJECTED,
        "you",
    )


def sabotage(c: sqlite3.Connection, ctx: Context, parent: dict[str, Any], edit: str, text: str) -> dict[str, Any]:
    """ "Try to fool us": copy a finished plan, damage it, and let the network look for the damage."""
    refuse_if_stopped(c, parent["requester_id"])
    if parent["type"] != "trip":
        raise VouchError(409, "NOT_READY", "Only a trip can be changed on purpose")
    if parent["plan"] is None or parent["state"] not in ("AWAITING_HUMAN", "ACCEPTED", "DONE"):
        raise VouchError(409, "NOT_READY", "This trip has no finished plan to change yet")
    if edit == "custom" and ctx.settings.mode != "live":
        raise VouchError(
            409, "NEEDS_LIVE_AI", "Your own wording needs live AI", "Recorded replies only cover the prepared changes."
        )
    now, job_id = ctx.now(), new_id("job")
    maker = one(
        c,
        """SELECT * FROM assignments WHERE job_id = ? AND role = 'maker' AND status = 'done'
           ORDER BY created_at DESC LIMIT 1""",
        parent["id"],
    )
    if maker is None:
        raise VouchError(409, "NOT_READY", "This trip has no finished plan to change yet")
    ch: dict[str, Any] = {
        "edit": edit,
        "label": EDITS[edit].label,
        "introduced_by": "You",
        "result": "running",
        "caught_by": [],
        "item_id": None,
        "text": text,
    }
    insert(
        c,
        "jobs",
        id=job_id,
        type="trip",
        requester_id=parent["requester_id"],
        input=dumps(parent["input"]),
        plan=dumps(parent["plan"]),
        rules=dumps(parent["rules"]),
        revision=1,
        challenge=dumps(ch),
        parent_id=parent["id"],
        state="CREATED",
        created_at=now,
        updated_at=now,
    )
    job = get(c, job_id)
    say(
        c,
        now,
        job,
        "challenge_started",
        "You",
        f"You changed a finished plan: {EDITS[edit].label.lower()}. Can the network tell?",
        "you",
    )
    apply_edit(c, now, job, brief_of(job))
    move(c, now, job, "MATCHING")
    if all(fill(c, ctx, job, role) for role in ("breaker", "judge")):
        move(c, now, job, "WORKING")
    return get(c, job_id)


__all__ = ["ROLE_NAME", "accept", "create", "dismiss", "find_partners", "receive", "reject", "request_fix", "sabotage"]
