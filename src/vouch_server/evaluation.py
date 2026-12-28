"""Aggregate only server observations. Agent-reported traces never contribute."""

import json
import sqlite3
from typing import Any

from vouch_network.evaluation import summary
from vouch_server import jobs
from vouch_server.db import rows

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
