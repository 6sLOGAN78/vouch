"""Turn checked jobs into dated episodes and candidate lessons, in decision order."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Iterator

from vouch_network.memory import is_unsafe_memory_text, sanitize_keywords, strip_private_markers
from vouch_server.core.db import dumps
from vouch_server.core.settings import Settings

from . import privacy, store
from .categories import ADVICE, job_field, lesson_text
from .types import CandidateOp, ModelManagerFn, Row


def _episode(job_id: str, job: Row, seat: Row, field: str, problems: list[Row]) -> Row:
    role = seat["role"]
    codes = sorted(
        {
            p["code"]
            for p in problems
            if p.get("code") in ADVICE and (role == "maker" or seat["name"] in p.get("found_by", []))
        }
    )
    score = json.loads(seat["score"]) if seat["score"] else {}
    t_before = score.get("before")
    t_after = score.get("after")
    trust_text = f" (trust {t_before} -> {t_after})" if isinstance(t_before, int) and isinstance(t_after, int) else ""
    issues_text = ", ".join(codes) if codes else "none"
    summary = f"{field} / {role}: {job['state'].lower()}{trust_text}; issues: {issues_text}."
    return {
        "agent_id": seat["agent_id"],
        "job_id": job_id,
        "assignment_id": seat["id"],
        "role": role,
        "field": field,
        "outcome": job["state"],
        "mistakes": dumps(codes),
        "trust_before": t_before if isinstance(t_before, int) else None,
        "trust_after": t_after if isinstance(t_after, int) else None,
        "summary": summary,
        "source_step": "timeout" if seat["status"] == "timed_out" else "decision",
    }


def record_episodes(c: sqlite3.Connection, job_id: str, clock: Callable[[], float]) -> list[str]:
    job = store.finished_job(c, job_id)
    if not job:
        return []
    seats = store.finished_seats(c, job_id)
    field = job_field(job)
    problems = json.loads(job["problems"] or "[]")
    seen_agents: set[str] = set()
    episode_ids: list[str] = []
    for seat in seats:
        if job["state"] in ("ACCEPTED", "REJECTED") and seat["status"] != "done":
            continue
        agent_id = seat["agent_id"]
        if agent_id in seen_agents:
            continue
        seen_agents.add(agent_id)
        episode = _episode(job_id, job, seat, field, problems)
        ep_id = store.record_episode(c, episode, job["updated_at"], clock)
        if ep_id is not None:
            episode_ids.append(ep_id)
    return episode_ids


def _lessons(field: str, role: str, outcome: str, mistakes: list[str]) -> Iterator[CandidateOp]:
    codes = [code for code in mistakes if code in ADVICE] or ["NONE"]
    if outcome not in ("ACCEPTED", "REJECTED"):
        return
    for code in sorted(set(codes)):
        yield CandidateOp(
            op="add",
            scope="agent",
            user_id=None,
            fact_key=f"lesson:{field}:{role}:{code}",
            field=field,
            role=role,
            code=code,
            outcome=outcome,
            summary=lesson_text(field, role, code, outcome),
            keywords=sanitize_keywords([field, role, code, outcome, ADVICE[code]]),
            source_step="decision:lesson",
        )


def _trust_change(episode: Row, mistakes: list[str]) -> CandidateOp | None:
    field = episode["field"]
    role = episode["role"]
    outcome = episode["outcome"]
    t_before = episode["trust_before"]
    t_after = episode["trust_after"]
    if not isinstance(t_before, int) or not isinstance(t_after, int) or t_after == t_before:
        return None
    issue = mistakes[0] if mistakes else "NONE"
    if t_after < t_before:
        summary = (
            f"{field} / {role}: trust fell from {t_before} to {t_after}; "
            f"verify carefully ({ADVICE.get(issue, ADVICE['NONE'])})"
        )
    else:
        summary = f"{field} / {role}: trust rose from {t_before} to {t_after} with clean verified work."
    return CandidateOp(
        op="update",
        scope="agent",
        user_id=None,
        fact_key=f"trust:{field}:{role}",
        field=field,
        role=role,
        code=issue,
        outcome=outcome,
        summary=summary,
        keywords=sanitize_keywords([field, role, "trust", outcome, *mistakes]),
        source_step="decision:trust",
    )


def _person_facts(job: Row, field: str, outcome: str) -> Iterator[CandidateOp]:
    user_id = job["requester_id"]
    brief = json.loads(job["input"]).get("brief", {})
    clipped = privacy.clean_brief_needs(brief.get("needs", ""))
    if clipped:
        yield CandidateOp(
            op="update",
            scope="person",
            user_id=user_id,
            fact_key=f"person:need:{field}",
            field=field,
            role="maker",
            code="",
            outcome=outcome,
            summary=f"For {field} jobs, requester stated requirement: {clipped}",
            keywords=sanitize_keywords([field, "requester", clipped]),
            source_step="brief:needs",
        )
    for problem in json.loads(job["problems"] or "[]"):
        if problem.get("status") != "dismissed" or not problem.get("dismissed_reason"):
            continue
        code = str(problem.get("code", ""))
        reason = privacy.clean_dismissed_reason(problem["dismissed_reason"])
        if code in ADVICE and reason:
            yield CandidateOp(
                op="update",
                scope="person",
                user_id=user_id,
                fact_key=f"person:dismissed:{field}:{code}",
                field=field,
                role="maker",
                code=code,
                outcome=outcome,
                summary=f"For {field}, requester accepted {code} exception: {reason}",
                keywords=sanitize_keywords([field, code, "dismissed", reason]),
                source_step="decision:dismiss",
            )


def _model_candidates(episode: Row, mistakes: list[str], model_manager: ModelManagerFn) -> list[CandidateOp]:
    field = episode["field"]
    role = episode["role"]
    outcome = episode["outcome"]
    t_before = episode["trust_before"]
    t_after = episode["trust_after"]
    candidates: list[CandidateOp] = []
    safe_episode = {
        "field": field,
        "role": role,
        "outcome": outcome,
        "mistakes": mistakes,
        "trust_before": t_before,
        "trust_after": t_after,
        "summary": episode["summary"],
    }
    for proposed in model_manager(safe_episode):
        op = str(proposed.get("op", "ignore"))
        summary = strip_private_markers(str(proposed.get("summary", "")))[:500]
        fact_key = str(proposed.get("fact_key", "")).strip()[:80]
        if op not in ("add", "update", "merge") or not fact_key or not summary or is_unsafe_memory_text(summary):
            continue
        candidates.append(
            CandidateOp(
                op=op,
                scope="agent",
                user_id=None,
                fact_key=f"model:{fact_key}",
                field=field,
                role=role,
                code=mistakes[0] if mistakes else "NONE",
                outcome=outcome,
                summary=summary,
                keywords=sanitize_keywords([field, role, summary]),
                source_step="model_manager",
            )
        )
    return candidates


def plan_candidates(
    c: sqlite3.Connection, episode: Row, settings: Settings, model_manager: ModelManagerFn | None
) -> list[CandidateOp]:
    job = store.episode_job(c, episode["job_id"])
    if not job or not job["requester_verified"] or job["is_test"] or job["parent_id"] is not None:
        return []
    field = episode["field"]
    role = episode["role"]
    outcome = episode["outcome"]
    mistakes: list[str] = json.loads(episode["mistakes"] or "[]")
    candidates = list(_lessons(field, role, outcome, mistakes))
    trust = _trust_change(episode, mistakes)
    if trust is not None:
        candidates.append(trust)
    if privacy.can_store_person_facts(job, role, outcome):
        candidates.extend(_person_facts(job, field, outcome))
    if (
        settings.memory_model_manager
        and settings.mode == "live"
        and settings.seed != "recorded"
        and model_manager is not None
    ):
        candidates.extend(_model_candidates(episode, mistakes, model_manager))
    return candidates
