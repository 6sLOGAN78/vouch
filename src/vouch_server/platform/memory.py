"""Agent-scoped lessons. Only fixed categories cross the Qdrant boundary."""

from __future__ import annotations

import hashlib
import json
from importlib import import_module
from typing import Any, get_args
from uuid import UUID

from vouch_server.db import Database, dumps, one, rows
from vouch_server.jobtypes import task
from vouch_server.platform import logs
from vouch_server.settings import BadSetup, Settings

_COLLECTION = "vouch_lessons_v1"
_FIELDS = (*get_args(task.Field_), "travel")
_ROLES = ("maker", "breaker", "judge")
_ADVICE = {
    "CLOSED": "Check opening times against each visit.",
    "CONFLICTS_WITH_NEED": "Compare every listing with the stated needs.",
    "OVERLAP": "Check for overlapping times.",
    "NO_TRAVEL_TIME": "Leave enough time between visits.",
    "MISSING_BED": "Count beds for each night.",
    "WRONG_TOTAL": "Recalculate the total from quantities and prices.",
    "BREAKS_NEED": "Check for conflicts with each requirement.",
    "MISREADS_SOURCE": "Compare each claim with its source.",
    "WRONG_SUM": "Recalculate every sum.",
    "NOT_MET": "Check that each answer addresses the requirement.",
    "MISSED": "Check for omissions in the source coverage.",
    "DOUBTED": "Recheck disputed claims against the evidence.",
    "NONE": "Repeat the checks even when no issue is apparent.",
}
_SIZE = len(_FIELDS) + len(_ROLES) + len(_ADVICE)
type Row = dict[str, Any]


def _vector(field: str, role: str, codes: set[str]) -> list[float]:
    # Cosine similarity on public categories. Prefer the same field, then matching issues.
    return (
        [2.0 * (field == f) for f in _FIELDS]
        + [float(role == r) for r in _ROLES]
        + [float(code in codes) for code in _ADVICE]
    )


def _field(job: Row) -> str:
    return "travel" if job["type"] == "trip" else task.field_of(json.loads(job["input"])["brief"]["ask"])


def _lesson(field: str, role: str, code: str, outcome: str) -> str:
    return f"{field} / {role} ({outcome.lower()}). {_ADVICE[code]}"


class Memory:
    def __init__(self, db: Database, client: Any, models: Any):
        self.db, self.client, self.models = db, client, models

    def remember(self, job_id: str) -> None:
        with self.db.tx() as c:
            job = one(
                c,
                """SELECT type,input,problems,state FROM jobs WHERE id=? AND is_test=0
                            AND parent_id IS NULL AND state IN ('ACCEPTED','REJECTED')""",
                job_id,
            )
            if not job:
                return
            crew = rows(
                c,
                """SELECT DISTINCT x.agent_id, x.role, a.name FROM assignments x
                              JOIN agents a ON a.id=x.agent_id WHERE job_id=? AND x.status='done'""",
                job_id,
            )
        field = _field(job)
        problems = json.loads(job["problems"])
        points = []
        for seat in crew:
            role = seat["role"]
            codes = {
                p["code"]
                for p in problems
                if p.get("code") in _ADVICE and (role == "maker" or seat["name"] in p.get("found_by", []))
            }
            for code in sorted(codes or {"NONE"}):
                facts = dict(agent=seat["agent_id"], field=field, role=role, code=code, outcome=job["state"])
                # Equivalent lessons collapse into one point, even across jobs.
                uid = UUID(bytes=hashlib.sha256(dumps(facts).encode()).digest()[:16])
                points.append(
                    self.models.PointStruct(
                        id=str(uid),
                        vector=_vector(field, role, {code}),
                        payload={**facts, "lesson": _lesson(field, role, code, job["state"])},
                    )
                )
        if not points:
            return
        if not self.client.collection_exists(_COLLECTION):
            self.client.create_collection(
                collection_name=_COLLECTION,
                vectors_config=self.models.VectorParams(size=_SIZE, distance=self.models.Distance.COSINE),
            )
        self.client.upsert(collection_name=_COLLECTION, points=points, wait=True)

    def recall(self, agent_id: str, assignment_id: str) -> list[str]:
        try:
            with self.db.tx() as c:
                job = one(
                    c,
                    """SELECT j.type,j.input,j.problems,x.role FROM jobs j JOIN assignments x ON x.job_id=j.id
                                WHERE x.id=? AND x.agent_id=? AND x.status='working' AND j.is_test=0
                                  AND j.parent_id IS NULL AND x.role!='helper'""",
                    assignment_id,
                    agent_id,
                )
            if not job or not self.client.collection_exists(_COLLECTION):
                return []
            role = job["role"]
            codes = (
                {p["code"] for p in json.loads(job["problems"]) if p.get("status") == "open"}
                if role == "maker"
                else set()
            )
            m = self.models
            result = self.client.query_points(
                collection_name=_COLLECTION,
                query=_vector(_field(job), role, codes),
                limit=3,
                query_filter=m.Filter(
                    must=[
                        m.FieldCondition(key=k, match=m.MatchValue(value=v))
                        for k, v in (("agent", agent_id), ("role", role))
                    ]
                ),
            )
            lessons = []
            for point in result.points:
                # The store is untrusted. Rebuild the sentence from known labels only.
                data = point.payload or {}
                if (
                    data.get("agent") == agent_id
                    and data.get("role") == role
                    and data.get("field") in _FIELDS
                    and data.get("code") in _ADVICE
                    and data.get("outcome") in ("ACCEPTED", "REJECTED")
                ):
                    lessons.append(_lesson(data["field"], role, data["code"], data["outcome"]))
            return lessons
        except Exception:
            logs.log("memory_unavailable", "warning")
            return []


def connect(settings: Settings, db: Database) -> Memory | None:
    if settings.mode != "live" or not settings.qdrant_url:
        return None
    try:
        qdrant = import_module("qdrant_client")
    except ImportError:
        raise BadSetup("VOUCH_QDRANT_URL needs the memory extra") from None
    client = qdrant.QdrantClient(
        url=settings.qdrant_url,
        api_key=settings.qdrant_api_key or None,
        timeout=1,
        check_compatibility=False,
        trust_env=False,
    )
    return Memory(db, client, qdrant.models)
