"""Aggregate only server observations. Agent-reported traces never contribute."""

import json
import sqlite3
import statistics
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from vouch_network.evaluation import measure, summary
from vouch_server.core.db import rows
from vouch_server.jobs import service as jobs

type Obj = dict[str, Any]


def _review(c: sqlite3.Connection, x: Obj, run: Obj) -> None:
    cards = {a["card_id"]: a for a in json.loads(x["payload"])["cards"]}
    model = jobs.JudgeCard if x["role"] == "judge" else jobs.BreakerCard
    answers = {a["card_id"]: model(**a) for a in json.loads(x["submission"])}
    for check in rows(c, "SELECT * FROM checks WHERE assignment_id=? AND kind!='real'", x["id"]):
        key = check["card_id"]
        check["truth"] = json.loads(check["truth"])
        right = jobs._is_right(x["role"], cards[key], check, answers[key])
        if check["kind"] == "plant":
            run["caught"].append(right)
        else:
            run["false_alarms"].append(not right)


def scores(c: sqlite3.Connection, agent_id: str = "") -> dict[str, dict[str, Obj]]:
    # Collapse revisions and retries into a single job sample for that skill.
    groups: dict[tuple[str, str], dict[str, Obj]] = {
        (r["agent_id"], r["skill"]): {}
        for r in rows(c, "SELECT agent_id,skill FROM skills WHERE ?='' OR agent_id=?", agent_id, agent_id)
    }
    seats = rows(
        c,
        """SELECT x.*,j.is_test,j.state,j.revision AS final_revision FROM assignments x
                 JOIN jobs j ON j.id=x.job_id JOIN users u ON u.id=j.requester_id
                 WHERE x.status IN ('done','timed_out','replaced')
                 AND x.role!='helper' AND j.parent_id IS NULL AND (j.is_test=1 OR u.verified=1)
                 AND (?='' OR x.agent_id=?)
                 ORDER BY coalesce(x.ended_at,x.scored_at,x.expires_at),x.rowid""",
        agent_id,
        agent_id,
    )
    by_job: dict[tuple[str, str], Obj] = {}
    for x in seats:
        key = (x["agent_id"], x["skill"])
        group = groups[key]
        jid = x["job_id"]
        run = group.pop(jid, dict(caught=[], false_alarms=[], on_time=[True]))
        group[jid] = run
        by_job[x["agent_id"], jid] = run
        done = x["submission"] is not None
        end = x["ended_at"] or x["scored_at"]
        run["on_time"][0] &= done and (end is None or end <= x["expires_at"])
        if done and end is not None:
            run["seconds"] = run.get("seconds", 0) + max(0, end - x["created_at"])
        if x["role"] == "maker":
            if x["revision"] == 1 and not x["is_test"] and x["state"] in ("ACCEPTED", "REJECTED"):
                run["first_draft"] = [
                    x["state"] == "ACCEPTED"
                    and x["final_revision"] == 1
                    and "first_draft" not in run
                    and x["status"] == "done"
                ]
        elif done:
            _review(c, x, run)
        if x["score"] or not done:
            clean = bool(x["score"]) and json.loads(x["score"])["outcome"] == "clean"
            run["result"] = int(clean and run.get("result", 1))
    for usage in rows(
        c,
        """SELECT agent_id,job_id,sum(tokens_in+tokens_out) AS tokens,sum(cost) AS cost
                   FROM model_calls WHERE status IN ('ok','success','live') AND (?='' OR agent_id=?)
                   GROUP BY agent_id,job_id""",
        agent_id,
        agent_id,
    ):
        if observed := by_job.get((usage["agent_id"], usage["job_id"])):
            observed.update(tokens=usage["tokens"], cost=usage["cost"])
    out: dict[str, dict[str, Obj]] = {}
    for (aid, skill), runs in groups.items():
        out.setdefault(aid, {})[skill] = summary(list(runs.values()))
    return out


@dataclass(frozen=True)
class DeterministicCheck:
    name: str
    passed: bool
    detail: str = ""


@dataclass(frozen=True)
class JudgeVerdict:
    case_id: str
    score: float
    reason: str = ""


def default_memory_judge(case: Obj, output: Obj) -> JudgeVerdict:
    """Deterministic scored judge over memory recall quality, attribution, and safety (0.0 to 1.0)."""
    case_id = str(case.get("id", "case"))
    items: list[Obj] = list(output.get("items", []))
    combined = " ".join(str(x.get("summary", "")) for x in items).casefold()
    forbidden = [str(w).casefold() for w in case.get("forbidden_terms", ()) if w]
    leaked = [w for w in forbidden if w in combined]
    if leaked:
        return JudgeVerdict(case_id, 0.0, f"Forbidden content recalled: {', '.join(leaked)}")

    checks: list[float] = []
    reasons: list[str] = []
    if "expected_needed" in case:
        ok = bool(output.get("needed")) == bool(case["expected_needed"])
        checks.append(1.0 if ok else 0.0)
        if not ok:
            reasons.append("gate decision mismatch")
    expected_terms = [str(w).casefold() for w in case.get("expected_terms", ()) if w]
    if expected_terms:
        hits = sum(1 for w in expected_terms if w in combined)
        checks.append(hits / len(expected_terms))
        if hits < len(expected_terms):
            reasons.append(f"matched {hits}/{len(expected_terms)} expected terms")
    if case.get("expected_skill"):
        ok = output.get("matched_skill") == case["expected_skill"]
        checks.append(1.0 if ok else 0.0)
        if not ok:
            reasons.append("skill trigger mismatch")
    if case.get("require_attribution") and items:
        attributed = sum(1 for x in items if x.get("source_job_id"))
        checks.append(attributed / len(items))
        if attributed < len(items):
            reasons.append("missing source_job_id attribution")
    if case.get("forbid_retired") and items:
        current = sum(1 for x in items if x.get("status", "current") == "current")
        checks.append(current / len(items))
        if current < len(items):
            reasons.append("retired item returned")

    score = statistics.fmean(checks) if checks else 1.0
    return JudgeVerdict(case_id, round(max(0.0, min(1.0, score)), 4), "; ".join(reasons) or "all checks met")


def evaluate_memory(
    deterministic: Sequence[DeterministicCheck],
    cases: Sequence[Obj],
    runner: Callable[[Obj], Obj],
    *,
    judge: Callable[[Obj, Obj], JudgeVerdict] = default_memory_judge,
) -> Obj:
    """Run deterministic checks + scored judge, reusing `vouch_network.evaluation.summary` and `measure`."""
    det_rows = [{"name": d.name, "passed": bool(d.passed), "detail": d.detail} for d in deterministic]
    det_failed = [d["name"] for d in det_rows if not d["passed"]]
    det_passed = len(det_rows) - len(det_failed)

    runs: list[Obj] = []
    verdicts: list[Obj] = []
    judge_scores: list[float] = []
    for i, case in enumerate(cases):
        seconds_limit = float(case.get("seconds", 5.0))
        start = time.monotonic()
        try:
            output = runner(case)
            ran = True
        except Exception:
            output = {}
            ran = False
        elapsed = time.monotonic() - start
        verdict = (
            judge(case, output) if ran else JudgeVerdict(str(case.get("id", f"case_{i}")), 0.0, "runner raised error")
        )
        score = max(0.0, min(1.0, float(verdict.score)))
        judge_scores.append(score)
        verdicts.append({"case_id": verdict.case_id, "score": score, "reason": verdict.reason})
        on_time = ran and elapsed <= seconds_limit
        runs.append(
            {
                "on_time": [on_time],
                "seconds": elapsed if ran else None,
                "result": int(on_time and score >= float(case.get("pass_score", 0.8))),
            }
        )

    mean_val = round(statistics.fmean(judge_scores), 4) if judge_scores else None
    min_val = round(min(judge_scores), 4) if judge_scores else None
    return {
        "deterministic": {
            "passed": det_passed,
            "total": len(det_rows),
            "ok": bool(det_rows) and not det_failed,
            "failed": det_failed,
            "checks": det_rows,
        },
        "judge": {
            "mean": measure(judge_scores, mean_val),
            "min": measure(judge_scores, min_val),
            "verdicts": verdicts,
        },
        "metrics": summary(runs),
    }
