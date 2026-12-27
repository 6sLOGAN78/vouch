"""One job from request to certificate. See SPEC section 3 for the story and section 13 for the states."""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Literal

from pydantic import Field, ValidationError

from vouch_server import release, trust
from vouch_server.apps import gateway
from vouch_server.challenge import EDITS, apply_edit
from vouch_server.context import Context, new_id
from vouch_server.db import dumps, insert, one, rows
from vouch_server.errors import VouchError
from vouch_server.jobtypes import trip
from vouch_server.jobtypes.catalogue import BY_ID, conflict_for
from vouch_server.platform import logs, metrics
from vouch_server.platform.notifications import notify
from vouch_server.seats import ROLE_NAME, brief_of, fill, replace, stop_agent
from vouch_server.states import get, move, refuse_if_stopped, say

TITLES = {
    "CLOSED": "Closed at that time",
    "CONFLICTS_WITH_NEED": "Does not fit your needs",
    "OVERLAP": "Two visits overlap",
    "NO_TRAVEL_TIME": "Not enough time to travel",
    "MISSING_BED": "Not enough beds",
    "WRONG_TOTAL": "A cost does not add up",
}


class Evidence(trip.Strict):
    quote: str = Field(default="", max_length=400)
    expected: float | None = None
    items: list[str] = Field(default_factory=list, max_length=8)


class BreakerCard(trip.Strict):
    card_id: str = Field(max_length=40)
    claim: Literal["CLOSED", "CONFLICTS_WITH_NEED", "OVERLAP", "NO_TRAVEL_TIME", "MISSING_BED", "WRONG_TOTAL"] | None
    evidence: Evidence = Field(default_factory=Evidence)
    explanation: str = Field(default="", max_length=300)


class JudgeCard(trip.Strict):
    card_id: str = Field(max_length=40)
    verdict: Literal["pass", "fail"]
    reason: str = Field(default="", max_length=300)


# ---------------------------------------------------------------- creating


def create(
    c: sqlite3.Connection, ctx: Context, user_id: str, brief: trip.Brief, challenge: str | None = None
) -> dict[str, Any]:
    refuse_if_stopped(c)
    now, job_id = ctx.now(), new_id("job")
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
        type="trip",
        requester_id=user_id,
        input=dumps({"brief": brief.model_dump(mode="json")}),
        revision=1,
        challenge=dumps(edit) if edit else None,
        state="CREATED",
        created_at=now,
        updated_at=now,
    )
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
        if seat["role"] == "maker":
            return _receive_plan(c, ctx, agent, job, seat, trip.Submission(**message["work"]))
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


def _wording_conflicts(plan: dict[str, Any], brief: trip.Brief, not_makers_fault: str | None) -> list[str]:
    chosen = {s["item_id"] for s in plan["stays"]} | {v["item_id"] for d in plan["days"] for v in d["visits"]}
    return sorted(i for i in chosen if i in BY_ID and i != not_makers_fault and conflict_for(BY_ID[i], brief.needs))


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


def _receive_plan(
    c: sqlite3.Connection,
    ctx: Context,
    agent: dict[str, Any],
    job: dict[str, Any],
    seat: dict[str, Any],
    s: trip.Submission,
) -> dict[str, Any]:
    now, brief, plan = ctx.now(), brief_of(job), s.model_dump()
    checks = trip.check_rules(s, brief, job["input"].get("busy"))
    broken = [r for r in checks if not r["ok"]]
    c.execute("UPDATE assignments SET submission = ? WHERE id = ?", (dumps(plan), seat["id"]))
    c.execute("UPDATE jobs SET rules = ? WHERE id = ?", (dumps(checks), job["id"]))
    job["rules"] = checks
    move(c, now, job, "CHECKING")
    if job["is_test"]:
        wording = len(_wording_conflicts(plan, brief, None))
        _score(c, ctx, job, seat, trust.Result(len(checks) - len(broken), len(broken) + wording))
        c.execute("UPDATE assignments SET status = 'done' WHERE id = ?", (seat["id"],))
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
        f"{agent['name']} sent version {job['revision']}: ₹{plan['total']:,}. All five rules passed.",
        "good",
    )
    if job["challenge"] and job["revision"] == 1:
        apply_edit(c, now, job, brief)
    move(c, now, job, "MATCHING")
    return {"status": "accepted", "next": "partners", "needs": ["trip.break", "trip.judge"]}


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
        f"The plan from {agent['name']} was refused: {broken[0]['detail']}. "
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
    still_trusted = trust.of(c, agent["id"], "trip.plan")["level"] == 1
    if tries and tries["n"] <= ctx.settings.job.maker_fix_attempts and still_trusted:
        c.execute("UPDATE assignments SET status = 'done' WHERE id = ?", (seat["id"],))
        if fill(c, ctx, job, "maker", prefer=agent["id"]):
            move(c, now, job, "WORKING")
        return {"status": "refused", "next": "retry", "reasons": [r["detail"] for r in broken]}
    c.execute("UPDATE assignments SET status = 'replaced' WHERE id = ?", (seat["id"],))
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
    if sorted(message.get("needs", [])) != ["trip.break", "trip.judge"]:
        return VouchError(422, "BAD_REQUEST", "A trip needs one Breaker and one Judge")
    now = ctx.now()
    c.execute("UPDATE assignments SET status = 'done' WHERE id = ?", (seat["id"],))
    say(
        c,
        now,
        job,
        "partners_requested",
        agent["name"],
        f"{agent['name']} asked the network for someone to attack the plan and someone to judge it.",
    )
    for role in ("breaker", "judge"):
        if not fill(c, ctx, job, role, prefer=_last_agent(c, job, role)):
            return {"status": "no_partners"}
    move(c, now, job, "WORKING")
    return {"status": "accepted"}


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
        c.execute("UPDATE assignments SET status = 'done' WHERE id = ?", (seat["id"],))
        move(c, now, job, "CHECKING")
        move(c, now, job, "DONE")
        return {"status": "accepted", "next": None}
    told = (
        f"{agent['name']} passed {score['passed']} of {score['total']} hidden checks. "
        f"Trust {score['before']} to {score['after']}."
    )
    if result.outcome == "discarded":
        c.execute("UPDATE assignments SET status = 'replaced' WHERE id = ?", (seat["id"],))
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
    c.execute("UPDATE assignments SET status = 'done' WHERE id = ?", (seat["id"],))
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
    if answer.claim != check["truth"] or not trip.evidence_holds(card, answer.claim, answer.evidence.model_dump()):
        return False
    proof = trip.conflict_in_card(card, card["content"].get("needs", ""))
    return answer.claim != "CONFLICTS_WITH_NEED" or trip.quote_covers(answer.evidence.quote, proof or "")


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


def _conclude(c: sqlite3.Connection, ctx: Context, job: dict[str, Any], brief: trip.Brief) -> None:
    now = ctx.now()
    seats = {x["role"]: x for x in _done_seats(c, job)}
    cards = trip.plan_cards(job["plan"], brief)
    claims, verdicts = _answers_on_real_cards(c, seats["breaker"]), _answers_on_real_cards(c, seats["judge"])
    found = [
        p for i, card in enumerate(cards) if (p := _problem(job, card, claims.get(i), verdicts.get(i), seats, brief))
    ]
    found += _code_findings(job, brief)
    still = {(p["code"], p["subject"]) for p in found}
    old = [
        {**p, "status": "fixed"} if p["status"] == "open" else p
        for p in job["problems"] or []
        if (p["code"], p["subject"]) not in still
    ]
    move(c, now, job, "CHECKING")
    _score_maker(c, ctx, job, seats.get("maker"), brief)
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
    message = (
        "A problem was found in your trip. Choose what to do." if found else "Your trip is checked and ready for you."
    )
    notify(
        c,
        now,
        job["requester_id"],
        "job_needs_you",
        message,
        f"/job/?id={job['id']}",
        f"review:{job['id']}:{job['revision']}",
        needs_you=True,
    )


def _problem(
    job: dict[str, Any],
    card: dict[str, Any],
    claim: dict[str, Any] | None,
    verdict: dict[str, Any] | None,
    seats: dict[str, dict[str, Any]],
    brief: trip.Brief,
) -> dict[str, Any] | None:
    """Turn what the two agents said about one real card into something a person can decide on."""
    judge_fails = bool(verdict and verdict["verdict"] == "fail")
    if claim and claim["claim"] and trip.evidence_holds(card, claim["claim"], claim["evidence"]):
        code, quote, why = claim["claim"], claim["evidence"]["quote"], claim["explanation"]
        by = [seats["breaker"]["name"]] + ([seats["judge"]["name"]] if judge_fails else [])
    elif judge_fails and card["type"] == "venue_fit":
        code, quote, why = trip.truth_of(card) or "CONFLICTS_WITH_NEED", "", (verdict or {})["reason"]
        by = [seats["judge"]["name"]]
    else:
        return None  # code can settle sums and times by itself, so an unsupported complaint stops here
    text = card["content"].get("listing", {}).get("description", "")
    proved = trip.confirms_wording(card["item_id"], brief.needs, quote, text) if code == "CONFLICTS_WITH_NEED" else True
    return {
        "id": new_id("pr"),
        "code": code,
        "title": TITLES[code],
        "subject": card["subject"],
        "item_id": card["item_id"],
        # Only words proved to be in the listing are repeated. For sums and times we show our own numbers.
        "quote": (trip.listing_words(text, quote) if code == "CONFLICTS_WITH_NEED" else "") or _plain_evidence(card),
        "explanation": why,
        "found_by": by,
        "judge_agrees": judge_fails if verdict else None,
        "confirmed": proved,
        "status": "open",
        "dismissed_reason": None,
        "revision": job["revision"],
    }


def _plain_evidence(card: dict[str, Any]) -> str:
    """When an agent proves something with numbers, show the numbers."""
    c = card["content"]
    if card["type"] == "day_schedule":
        ordered = sorted(c["visits"], key=lambda v: v["start"])
        clash = next((p for a, b in zip(ordered, ordered[1:], strict=False) if (p := trip.gap_problem(a, b))), None)
        return clash[1] if clash else f"{c['beds_tonight']} beds for {c['people']} people"
    if card["type"] == "cost_block":
        right = sum(i["quantity"] * i["unit_price"] for i in c["items"])
        return f"Stated ₹{c['stated_subtotal']:,}, but the lines add up to ₹{right:,}"
    return f"Open {c['listing']['hours']}, visit {c['visit']['start']} to {c['visit']['end']}"


def _code_findings(job: dict[str, Any], brief: trip.Brief) -> list[dict[str, Any]]:
    """After someone tampers with a finished plan, the five rules run again on what is now there."""
    if not job["challenge"]:
        return []
    core = {k: v for k, v in job["plan"].items() if k in trip.Submission.model_fields}
    broken = [r for r in trip.check_rules(trip.Submission(**core), brief) if not r["ok"]]
    codes = {
        "money": "WRONG_TOTAL",
        "budget": "WRONG_TOTAL",
        "open": "CLOSED",
        "time": "OVERLAP",
        "beds": "MISSING_BED",
    }
    return [
        {
            "id": new_id("pr"),
            "code": codes[r["id"]],
            "title": TITLES[codes[r["id"]]],
            "subject": r["label"],
            "item_id": None,
            "quote": r["detail"],
            "explanation": "Code checked this against the catalogue.",
            "found_by": ["Code"],
            "judge_agrees": None,
            "confirmed": True,
            "status": "open",
            "dismissed_reason": None,
            "revision": job["revision"],
        }
        for r in broken
    ]


def _score_maker(
    c: sqlite3.Connection, ctx: Context, job: dict[str, Any], seat: dict[str, Any] | None, brief: trip.Brief
) -> None:
    if seat is None or seat["scored_at"] is not None:
        return
    edited = job["challenge"]["item_id"] if job["challenge"] and job["revision"] == 1 else None
    wording = _wording_conflicts(job["plan"], brief, edited)
    score = _score(c, ctx, job, seat, trust.Result(len(job["rules"]), len(wording)))
    say(
        c,
        ctx.now(),
        job,
        "maker_scored",
        "Vouch",
        f"{seat['name']} met {len(job['rules'])} of {len(job['rules'])} rules"
        + (f" but chose {len(wording)} place that does not fit" if wording else "")
        + f". Trust {score['before']} to {score['after']}.",
        "warning" if wording else "good",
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
    refuse_if_stopped(c)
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
    cert = release.certificate(job["id"], job["revision"], now, job["plan"], crew, dismissed)
    c.execute("UPDATE jobs SET certificate = ? WHERE id = ?", (dumps(cert), job["id"]))
    move(c, now, job, "ACCEPTED")
    say(c, now, job, "accepted", "You", f"You accepted version {job['revision']}: ₹{job['plan']['total']:,}.", "you")


def reject(c: sqlite3.Connection, ctx: Context, job: dict[str, Any]) -> None:
    _waiting(job)
    move(c, ctx.now(), job, "REJECTED")
    gateway.revoke_job(c, job["id"])
    say(
        c,
        ctx.now(),
        job,
        "rejected",
        "You",
        "You rejected this trip. Trust does not change because of an opinion.",
        "you",
    )


def sabotage(c: sqlite3.Connection, ctx: Context, parent: dict[str, Any], edit: str, text: str) -> dict[str, Any]:
    """ "Try to fool us": copy a finished plan, damage it, and let the network look for the damage."""
    refuse_if_stopped(c)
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
