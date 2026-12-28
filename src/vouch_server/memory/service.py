"""Agent memory: scope, procedural/semantic/episodic store, retrieval gate, and background manager.

SQLite (with FTS5) is the source of truth and works with nothing else installed. Qdrant is an optional
second search backend behind the same small `SearchBackend` interface and receives only fixed public categories.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import threading
import time
from collections.abc import Callable, Iterable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Any, Protocol, get_args
from uuid import UUID

from vouch_network.memory import (
    GateDecision,
    RecallItem,
    RecallResult,
    detect_contradiction,
    fts5_query,
    is_unsafe_memory_text,
    jaccard_similarity,
    parse_skill_file,
    retrieval_gate,
    sanitize_keywords,
    strip_private_markers,
)
from vouch_server.core.db import Database, dumps, insert, one, rows
from vouch_server.core.settings import BadSetup, Settings
from vouch_server.jobs.types import task
from vouch_server.platform import logs

type Row = dict[str, Any]

_SYSTEM_USER = "u_vouch"


def _new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(8)}"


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
_CODE_SKILL_TRIGGERS = {
    "WRONG_TOTAL": "every-sum",
    "WRONG_SUM": "every-sum",
    "MISREADS_SOURCE": "quote-source",
    "MISSED": "missing-facts",
    "CONFLICTS_WITH_NEED": "calm-days",
    "OVERLAP": "check-schedule",
    "NO_TRAVEL_TIME": "check-schedule",
    "BREAKS_NEED": "rule-map",
    "NOT_MET": "rule-map",
}
_SIZE = len(_FIELDS) + len(_ROLES) + len(_ADVICE)
_SKILL_DIR = Path(__file__).resolve().parents[1] / "agents" / "skill_packs"


def _vector(field: str, role: str, codes: set[str]) -> list[float]:
    # Cosine similarity on public categories. Prefer the same field, then matching issues.
    return (
        [2.0 * (field == f) for f in _FIELDS]
        + [float(role == r) for r in _ROLES]
        + [float(code in codes) for code in _ADVICE]
    )


def _field(job: Row) -> str:
    if job["type"] == "trip":
        return "travel"
    brief = json.loads(job["input"])["brief"]
    return task.field_of(brief["ask"])


def _lesson(field: str, role: str, code: str, outcome: str) -> str:
    return f"{field} / {role} ({outcome.lower()}). {_ADVICE[code]}"


def _point_uuid(agent_id: str, field: str, role: str, code: str, outcome: str) -> str:
    facts = dict(agent=agent_id, field=field, role=role, code=code, outcome=outcome)
    return str(UUID(bytes=hashlib.sha256(dumps(facts).encode()).digest()[:16]))


# ---------------------------------------------------------------- search interface


@dataclass(frozen=True)
class SearchQuery:
    agent_id: str
    role: str
    field: str
    keywords: tuple[str, ...]
    codes: frozenset[str] = frozenset()
    user_id: str | None = None
    limit: int = 5


@dataclass(frozen=True)
class SearchHit:
    memory_id: str
    score: float
    backend: str
    reason: str
    scope: str = "agent"
    summary: str = ""
    source_job_id: str | None = None


class SearchBackend(Protocol):
    name: str

    def index(self, item: Row) -> None: ...

    def remove(self, memory_id: str, item: Row | None = None) -> None: ...

    def search(self, query: SearchQuery) -> list[SearchHit]: ...

    def close(self) -> None: ...


class SqliteFtsSearch:
    """Source-of-truth semantic search backed by SQLite FTS5. Requires no extra packages."""

    name = "sqlite_fts5"

    def __init__(self, db: Database) -> None:
        self.db = db

    def index(self, item: Row) -> None:
        # Maintained atomically by SQLite triggers on memory_items.
        return

    def remove(self, memory_id: str, item: Row | None = None) -> None:
        # Maintained atomically by SQLite triggers on memory_items.
        return

    def search(self, query: SearchQuery) -> list[SearchHit]:
        match_expr = fts5_query(query.keywords)
        hits: list[SearchHit] = []
        seen: set[str] = set()
        if query.user_id is not None:
            scope_sql = "(m.scope='agent' OR (m.scope='person' AND m.user_id=?))"
            scope_params: tuple[Any, ...] = (query.user_id,)
        else:
            scope_sql = "m.scope='agent'"
            scope_params = ()

        with self.db.tx() as c:
            if match_expr:
                found = rows(
                    c,
                    f"""SELECT m.id, m.scope, m.field, m.role, m.code, m.summary, m.source_job_id,
                               m.evidence_count, m.updated_at, -bm25(memory_items_fts) AS bm25_score
                        FROM memory_items m
                        JOIN memory_items_fts ON memory_items_fts.rowid = m.rowid
                        WHERE memory_items_fts MATCH ?
                          AND m.agent_id = ?
                          AND m.retired_at IS NULL
                          AND (m.role = '' OR m.role = ?)
                          AND {scope_sql}
                        ORDER BY bm25_score DESC, m.updated_at DESC
                        LIMIT ?""",  # noqa: S608
                    match_expr,
                    query.agent_id,
                    query.role,
                    *scope_params,
                    query.limit * 2,
                )
                for row in found:
                    score = max(0.05, float(row["bm25_score"]))
                    reasons = ["SQLite FTS5 keyword match"]
                    if row["field"] == query.field:
                        score += 1.5
                        reasons.append(f"field={query.field}")
                    if row["code"] and row["code"] in query.codes:
                        score += 2.0
                        reasons.append(f"issue={row['code']}")
                    if row["scope"] == "person":
                        score += 0.5
                        reasons.append("person preference")
                    hits.append(
                        SearchHit(
                            memory_id=row["id"],
                            score=score,
                            backend=self.name,
                            reason="; ".join(reasons),
                            scope=row["scope"],
                            summary=row["summary"],
                            source_job_id=row["source_job_id"],
                        )
                    )
                    seen.add(row["id"])

            if len(hits) < query.limit:
                fallback = rows(
                    c,
                    f"""SELECT m.id, m.scope, m.field, m.role, m.code, m.summary, m.source_job_id, m.updated_at
                        FROM memory_items m
                        WHERE m.agent_id = ?
                          AND m.retired_at IS NULL
                          AND (m.role = '' OR m.role = ?)
                          AND (m.field = ? OR m.scope = 'person')
                          AND {scope_sql}
                        ORDER BY (m.field = ?) DESC, m.updated_at DESC
                        LIMIT ?""",  # noqa: S608
                    query.agent_id,
                    query.role,
                    query.field,
                    *scope_params,
                    query.field,
                    query.limit * 2,
                )
                for row in fallback:
                    if row["id"] in seen:
                        continue
                    score = 0.8 if row["field"] == query.field else 0.4
                    if row["code"] and row["code"] in query.codes:
                        score += 1.5
                    hits.append(
                        SearchHit(
                            memory_id=row["id"],
                            score=score,
                            backend=self.name,
                            reason=f"Matched agent memory for {row['field']} / {query.role}",
                            scope=row["scope"],
                            summary=row["summary"],
                            source_job_id=row["source_job_id"],
                        )
                    )
                    seen.add(row["id"])
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[: query.limit]

    def close(self) -> None:
        return


class QdrantSearch:
    """Optional secondary search over fixed public lesson categories. Never receives person facts or private text."""

    name = "qdrant"

    def __init__(self, client: Any, models: Any) -> None:
        self.client = client
        self.models = models

    def _ensure_collection(self) -> None:
        if not self.client.collection_exists(_COLLECTION):
            self.client.create_collection(
                collection_name=_COLLECTION,
                vectors_config=self.models.VectorParams(size=_SIZE, distance=self.models.Distance.COSINE),
            )

    def index(self, item: Row) -> None:
        if item.get("scope") != "agent":
            return
        field = item.get("field", "")
        role = item.get("role", "")
        code = item.get("code", "")
        outcome = item.get("outcome", "")
        agent_id = item.get("agent_id", "")
        if field not in _FIELDS or role not in _ROLES or code not in _ADVICE or outcome not in ("ACCEPTED", "REJECTED"):
            return
        facts = dict(agent=agent_id, field=field, role=role, code=code, outcome=outcome)
        uid = _point_uuid(agent_id, field, role, code, outcome)
        point = self.models.PointStruct(
            id=uid,
            vector=_vector(field, role, {code}),
            payload={**facts, "memory_id": item["id"], "lesson": _lesson(field, role, code, outcome)},
        )
        try:
            self._ensure_collection()
            self.client.upsert(collection_name=_COLLECTION, points=[point], wait=True)
        except Exception:
            logs.log("memory_unavailable", "warning")

    def remove(self, memory_id: str, item: Row | None = None) -> None:
        try:
            if not self.client.collection_exists(_COLLECTION):
                return
            if item and all(
                (
                    item.get("scope") == "agent",
                    item.get("field") in _FIELDS,
                    item.get("role") in _ROLES,
                    item.get("code") in _ADVICE,
                    item.get("outcome") in ("ACCEPTED", "REJECTED"),
                )
            ):
                uid = _point_uuid(item["agent_id"], item["field"], item["role"], item["code"], item["outcome"])
                self.client.delete(
                    collection_name=_COLLECTION,
                    points_selector=self.models.PointIdsList(points=[uid]),
                    wait=True,
                )
                return
            m = self.models
            self.client.delete(
                collection_name=_COLLECTION,
                points_selector=m.FilterSelector(
                    filter=m.Filter(must=[m.FieldCondition(key="memory_id", match=m.MatchValue(value=memory_id))])
                ),
                wait=True,
            )
        except Exception:
            logs.log("memory_unavailable", "warning")

    def search(self, query: SearchQuery) -> list[SearchHit]:
        try:
            if query.field not in _FIELDS or query.role not in _ROLES:
                return []
            if not self.client.collection_exists(_COLLECTION):
                return []
            m = self.models
            result = self.client.query_points(
                collection_name=_COLLECTION,
                query=_vector(query.field, query.role, set(query.codes)),
                limit=query.limit,
                query_filter=m.Filter(
                    must=[
                        m.FieldCondition(key=k, match=m.MatchValue(value=v))
                        for k, v in (("agent", query.agent_id), ("role", query.role))
                    ]
                ),
            )
            hits: list[SearchHit] = []
            for point in result.points:
                # Untrusted payload: rebuild strictly from known category labels.
                data = point.payload or {}
                if (
                    data.get("agent") == query.agent_id
                    and data.get("role") == query.role
                    and data.get("field") in _FIELDS
                    and data.get("code") in _ADVICE
                    and data.get("outcome") in ("ACCEPTED", "REJECTED")
                ):
                    hits.append(
                        SearchHit(
                            memory_id=str(data.get("memory_id") or point.id),
                            score=float(getattr(point, "score", 0.0) or 0.0),
                            backend=self.name,
                            reason=f"Qdrant category match ({data['field']} / {data['code']})",
                            scope="agent",
                            summary=_lesson(data["field"], query.role, data["code"], data["outcome"]),
                        )
                    )
            return hits
        except Exception:
            logs.log("memory_unavailable", "warning")
            return []

    def close(self) -> None:
        with suppress(Exception):
            self.client.close()


# ---------------------------------------------------------------- procedural store (skills as files)


class ProceduralStore:
    """Skills as files, matched deterministically by trigger, never by similarity."""

    def __init__(self, skill_dir: Path = _SKILL_DIR) -> None:
        self.skill_dir = skill_dir

    def _triggers_for(self, slug: str, field: str) -> list[str]:
        triggers = [field]
        if field == "planning":
            triggers.append("travel")
        for code, target_slug in _CODE_SKILL_TRIGGERS.items():
            if target_slug == slug:
                triggers.append(code)
        path = self.skill_dir / f"{slug}.md"
        if path.is_file():
            doc = parse_skill_file(path)
            for t in doc.triggers:
                if t not in triggers:
                    triggers.append(t)
        return triggers

    def list_for_agent(self, c: sqlite3.Connection, agent_id: str) -> list[Row]:
        linked = rows(
            c,
            """SELECT p.id, p.slug, p.name, p.field, p.summary, l.built_in
               FROM agent_skill_packs l
               JOIN skill_packs p ON p.id = l.pack_id
               WHERE l.agent_id = ?
               ORDER BY p.slug""",
            agent_id,
        )
        return [
            {
                "id": r["id"],
                "kind": "procedural",
                "slug": r["slug"],
                "name": r["name"],
                "field": r["field"],
                "summary": r["summary"],
                "triggers": self._triggers_for(r["slug"], r["field"]),
                "built_in": bool(r["built_in"]),
                "status": "current",
                "source_job_id": None,
                "source_step": "skill_file",
            }
            for r in linked
        ]

    def match(
        self,
        c: sqlite3.Connection,
        agent_id: str,
        *,
        field: str,
        role: str,
        open_codes: Iterable[str] = (),
    ) -> tuple[Row | None, str]:
        """Match an attached skill pack deterministically by trigger (code -> field -> general)."""
        packs = self.list_for_agent(c, agent_id)
        if not packs:
            return None, ""
        by_slug = {p["slug"]: p for p in packs}
        for code in sorted(set(open_codes)):
            target = _CODE_SKILL_TRIGGERS.get(code)
            if target and target in by_slug:
                return by_slug[target], f"Triggered by issue code {code}"
        for pack in packs:
            if pack["field"] == field:
                return pack, f"Triggered by field {field}"
            if field == "travel" and pack["field"] == "planning":
                return pack, "Triggered by field travel -> planning"
        for pack in packs:
            if pack["field"] == "general":
                return pack, f"Triggered by general skill for {role}"
        return None, ""


# ---------------------------------------------------------------- manager operations


@dataclass(frozen=True)
class CandidateOp:
    op: str  # "add", "update", "merge", "ignore"
    scope: str  # "agent" | "person"
    user_id: str | None
    fact_key: str
    field: str
    role: str
    code: str
    outcome: str
    summary: str
    keywords: tuple[str, ...]
    source_step: str


ModelManagerFn = Callable[[Row], Sequence[Row]]


class Memory:
    """Agent memory service combining scope, three stores, retrieval gate, and background manager."""

    def __init__(
        self,
        db: Database,
        client: Any = None,
        models: Any = None,
        *,
        qdrant: SearchBackend | None = None,
        clock: Callable[[], float] = time.time,
        settings: Settings | None = None,
        gate: Callable[[Row], GateDecision] | None = None,
        model_manager: ModelManagerFn | None = None,
        skill_dir: Path = _SKILL_DIR,
    ) -> None:
        self.db = db
        self.clock = clock
        self.settings = settings or Settings(db_path=":memory:")
        self.sqlite_search = SqliteFtsSearch(db)
        if qdrant is not None:
            self.qdrant: SearchBackend | None = qdrant
        elif client is not None and models is not None:
            self.qdrant = QdrantSearch(client, models)
        else:
            self.qdrant = None
        # Keep backward-compatible attribute for shutdown/tests that inspect `memory.client`.
        self.client = client
        self.models = models
        self.procedural = ProceduralStore(skill_dir)
        self._gate = gate
        self._model_manager = model_manager
        self._last_reflect = self.clock()
        self._reflect_lock = threading.Lock()
        self._reflecting = False

    # ------------------------------------------------------------ episodic + manager consolidation

    def record_episodes(self, job_id: str) -> list[str]:
        """Record one dated episode per finished non-helper seat on a real job. Never reads hidden checks."""
        with self.db.tx() as c:
            job = one(
                c,
                """SELECT j.id, j.type, j.input, j.problems, j.state, j.updated_at
                   FROM jobs j
                   JOIN users u ON u.id = j.requester_id
                   WHERE j.id = ? AND j.is_test = 0 AND j.parent_id IS NULL
                     AND u.verified = 1
                     AND j.state IN ('ACCEPTED','REJECTED','FAILED')""",
                job_id,
            )
            if not job:
                return []
            seats = rows(
                c,
                """SELECT x.id, x.agent_id, x.role, x.status, x.score, x.rule_results, a.name
                   FROM assignments x
                   JOIN agents a ON a.id = x.agent_id
                   WHERE x.job_id = ? AND x.role != 'helper'
                     AND x.status IN ('done','timed_out','replaced')
                   ORDER BY x.rowid DESC""",
                job_id,
            )
            field = _field(job)
            problems = json.loads(job["problems"] or "[]")
            seen_agents: set[str] = set()
            episode_ids: list[str] = []
            for seat in seats:
                if job["state"] in ("ACCEPTED", "REJECTED") and seat["status"] != "done":
                    continue
                aid = seat["agent_id"]
                if aid in seen_agents:
                    continue
                seen_agents.add(aid)
                role = seat["role"]
                codes = sorted(
                    {
                        p["code"]
                        for p in problems
                        if p.get("code") in _ADVICE and (role == "maker" or seat["name"] in p.get("found_by", []))
                    }
                )
                score = json.loads(seat["score"]) if seat["score"] else {}
                t_before = score.get("before")
                t_after = score.get("after")
                trust_text = (
                    f" (trust {t_before} -> {t_after})"
                    if isinstance(t_before, int) and isinstance(t_after, int)
                    else ""
                )
                issues_text = ", ".join(codes) if codes else "none"
                summary = f"{field} / {role}: {job['state'].lower()}{trust_text}; issues: {issues_text}."
                existing = one(
                    c, "SELECT id, consolidated_at FROM memory_episodes WHERE agent_id=? AND job_id=?", aid, job_id
                )
                if existing:
                    if existing["consolidated_at"] is None:
                        episode_ids.append(existing["id"])
                    continue
                ep_id = _new_id("ep")
                insert(
                    c,
                    "memory_episodes",
                    id=ep_id,
                    agent_id=aid,
                    job_id=job_id,
                    assignment_id=seat["id"],
                    role=role,
                    field=field,
                    outcome=job["state"],
                    mistakes=dumps(codes),
                    trust_before=t_before if isinstance(t_before, int) else None,
                    trust_after=t_after if isinstance(t_after, int) else None,
                    summary=summary,
                    source_step="timeout" if seat["status"] == "timed_out" else "decision",
                    occurred_at=float(job["updated_at"] or self.clock()),
                )
                episode_ids.append(ep_id)
        return episode_ids

    def _plan_candidates(self, c: sqlite3.Connection, episode: Row) -> list[CandidateOp]:
        """Built-in rule-based manager over facts Vouch already has (field, mistakes, decision, trust change)."""
        job = one(
            c,
            """SELECT j.requester_id, j.type, j.input, j.problems, j.is_test, j.parent_id,
                      u.verified AS requester_verified
               FROM jobs j JOIN users u ON u.id = j.requester_id
               WHERE j.id=?""",
            episode["job_id"],
        )
        if not job or not job["requester_verified"] or job["is_test"] or job["parent_id"] is not None:
            return []
        field = episode["field"]
        role = episode["role"]
        outcome = episode["outcome"]
        mistakes: list[str] = json.loads(episode["mistakes"] or "[]")
        t_before = episode["trust_before"]
        t_after = episode["trust_after"]
        candidates: list[CandidateOp] = []

        # 1. Durable agent-scoped lesson facts from field + role + mistakes + decision.
        codes = [code for code in mistakes if code in _ADVICE] or ["NONE"]
        if outcome in ("ACCEPTED", "REJECTED"):
            for code in sorted(set(codes)):
                summary = _lesson(field, role, code, outcome)
                candidates.append(
                    CandidateOp(
                        op="add",
                        scope="agent",
                        user_id=None,
                        fact_key=f"lesson:{field}:{role}:{code}",
                        field=field,
                        role=role,
                        code=code,
                        outcome=outcome,
                        summary=summary,
                        keywords=sanitize_keywords([field, role, code, outcome, _ADVICE[code]]),
                        source_step="decision:lesson",
                    )
                )

        # 2. Trust-change standing fact (supersedes previous standing for same field + role).
        if isinstance(t_before, int) and isinstance(t_after, int) and t_after != t_before:
            if t_after < t_before:
                issue = mistakes[0] if mistakes else "NONE"
                summary = (
                    f"{field} / {role}: trust fell from {t_before} to {t_after}; "
                    f"verify carefully ({_ADVICE.get(issue, _ADVICE['NONE'])})"
                )
            else:
                summary = f"{field} / {role}: trust rose from {t_before} to {t_after} with clean verified work."
            candidates.append(
                CandidateOp(
                    op="update",
                    scope="agent",
                    user_id=None,
                    fact_key=f"trust:{field}:{role}",
                    field=field,
                    role=role,
                    code=mistakes[0] if mistakes else "NONE",
                    outcome=outcome,
                    summary=summary,
                    keywords=sanitize_keywords([field, role, "trust", outcome, *mistakes]),
                    source_step="decision:trust",
                )
            )

        # 3. Person-scoped facts for the maker only (never breaker/judge, never system test user, never Qdrant).
        if role == "maker" and job["requester_id"] != _SYSTEM_USER and outcome in ("ACCEPTED", "REJECTED"):
            user_id = job["requester_id"]
            brief = json.loads(job["input"]).get("brief", {})
            raw_needs = brief.get("needs", "")
            need_text = (
                strip_private_markers(raw_needs)
                if isinstance(raw_needs, str)
                else strip_private_markers("; ".join(str(x) for x in raw_needs if isinstance(x, str)))
            )
            if need_text and len(need_text) >= 4 and not is_unsafe_memory_text(need_text):
                clipped = need_text[:280]
                candidates.append(
                    CandidateOp(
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
                )
            for p in json.loads(job["problems"] or "[]"):
                if p.get("status") == "dismissed" and p.get("dismissed_reason"):
                    code = str(p.get("code", ""))
                    reason = strip_private_markers(str(p["dismissed_reason"]))[:200]
                    if code in _ADVICE and reason and not is_unsafe_memory_text(reason):
                        candidates.append(
                            CandidateOp(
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
                        )

        # 4. Optional model-written manager behind setting that is OFF by default.
        if (
            self.settings.memory_model_manager
            and self.settings.mode == "live"
            and self.settings.seed != "recorded"
            and self._model_manager is not None
        ):
            safe_episode = {
                "field": field,
                "role": role,
                "outcome": outcome,
                "mistakes": mistakes,
                "trust_before": t_before,
                "trust_after": t_after,
                "summary": episode["summary"],
            }
            for proposed in self._model_manager(safe_episode):
                op = str(proposed.get("op", "ignore"))
                summary = strip_private_markers(str(proposed.get("summary", "")))[:500]
                fact_key = str(proposed.get("fact_key", "")).strip()[:80]
                if (
                    op not in ("add", "update", "merge")
                    or not fact_key
                    or not summary
                    or is_unsafe_memory_text(summary)
                ):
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

    def _apply_candidate(
        self,
        c: sqlite3.Connection,
        agent_id: str,
        episode_id: str | None,
        job_id: str | None,
        cand: CandidateOp,
        now: float,
    ) -> tuple[str, Row | None, Row | None]:
        """Apply decide (add / update / merge / ignore), retire, and attribute inside the active transaction.

        Returns `(decision, active_row_to_index, retired_row_to_remove)`.
        """
        if is_unsafe_memory_text(cand.summary):
            return "ignore", None, None
        existing = one(
            c,
            """SELECT * FROM memory_items
               WHERE agent_id = ? AND scope = ? AND coalesce(user_id, '') = coalesce(?, '')
                 AND fact_key = ? AND retired_at IS NULL
               ORDER BY updated_at DESC, rowid DESC LIMIT 1""",
            agent_id,
            cand.scope,
            cand.user_id,
            cand.fact_key,
        )
        kw_text = " ".join(cand.keywords)
        if existing is not None:
            same_content = existing["summary"] == cand.summary and existing["outcome"] == cand.outcome
            if same_content:
                if job_id and existing["source_job_id"] == job_id:
                    return "ignore", None, None
                new_count = int(existing["evidence_count"]) + 1
                new_conf = min(1.0, float(existing["confidence"]) + 0.05)
                merged_kw = " ".join(sanitize_keywords([existing["keywords"], kw_text]))
                c.execute(
                    """UPDATE memory_items
                       SET evidence_count=?, confidence=?, keywords=?, updated_at=?,
                           source_job_id=coalesce(?, source_job_id),
                           source_episode_id=coalesce(?, source_episode_id)
                       WHERE id=?""",
                    (new_count, new_conf, merged_kw, now, job_id, episode_id, existing["id"]),
                )
                updated = one(c, "SELECT * FROM memory_items WHERE id=?", existing["id"])
                return "merge", updated, None

            # Superseded fact: insert new current row and retire the previous one with an end date.
            new_row_id = _new_id("mem")
            insert(
                c,
                "memory_items",
                id=new_row_id,
                agent_id=agent_id,
                scope=cand.scope,
                user_id=cand.user_id,
                fact_key=cand.fact_key,
                field=cand.field,
                role=cand.role,
                code=cand.code,
                outcome=cand.outcome,
                summary=cand.summary,
                keywords=kw_text,
                confidence=1.0,
                evidence_count=int(existing["evidence_count"]) + 1,
                source_job_id=job_id,
                source_episode_id=episode_id,
                source_step=cand.source_step,
                created_at=now,
                updated_at=now,
            )
            c.execute(
                "UPDATE memory_items SET retired_at=?, retire_reason='superseded', superseded_by=? WHERE id=?",
                (now, new_row_id, existing["id"]),
            )
            created = one(c, "SELECT * FROM memory_items WHERE id=?", new_row_id)
            return "update", created, existing

        if cand.op == "ignore":
            return "ignore", None, None
        new_row_id = _new_id("mem")
        insert(
            c,
            "memory_items",
            id=new_row_id,
            agent_id=agent_id,
            scope=cand.scope,
            user_id=cand.user_id,
            fact_key=cand.fact_key,
            field=cand.field,
            role=cand.role,
            code=cand.code,
            outcome=cand.outcome,
            summary=cand.summary,
            keywords=kw_text,
            confidence=1.0,
            evidence_count=1,
            source_job_id=job_id,
            source_episode_id=episode_id,
            source_step=cand.source_step,
            created_at=now,
            updated_at=now,
        )
        created = one(c, "SELECT * FROM memory_items WHERE id=?", new_row_id)
        return "add", created, None

    def consolidate(self, episode_ids: Sequence[str] | None = None, *, agent_id: str | None = None) -> dict[str, int]:
        """Consolidate pending episodes into semantic facts. Failed consolidation never marks episodes consolidated."""
        with self.db.tx() as c:
            if episode_ids is not None:
                if not episode_ids:
                    return {"episodes": 0, "added": 0, "updated": 0, "merged": 0, "ignored": 0}
                marks = ",".join("?" * len(episode_ids))
                pending = rows(
                    c,
                    f"""SELECT * FROM memory_episodes
                        WHERE id IN ({marks}) AND consolidated_at IS NULL AND retired_at IS NULL
                        ORDER BY occurred_at ASC, rowid ASC""",  # noqa: S608
                    *episode_ids,
                )
            elif agent_id is not None:
                pending = rows(
                    c,
                    """SELECT * FROM memory_episodes
                       WHERE agent_id = ? AND consolidated_at IS NULL AND retired_at IS NULL
                       ORDER BY occurred_at ASC, rowid ASC""",
                    agent_id,
                )
            else:
                pending = rows(
                    c,
                    """SELECT * FROM memory_episodes
                       WHERE consolidated_at IS NULL AND retired_at IS NULL
                       ORDER BY occurred_at ASC, rowid ASC""",
                )

        stats = {"episodes": 0, "added": 0, "updated": 0, "merged": 0, "ignored": 0}
        to_index: list[Row] = []
        to_remove: list[Row] = []

        for episode in pending:
            now = self.clock()
            ep_index: list[Row] = []
            ep_remove: list[Row] = []
            with self.db.tx() as c:
                # Re-check inside tx to avoid double consolidation.
                fresh = one(c, "SELECT * FROM memory_episodes WHERE id=? AND consolidated_at IS NULL", episode["id"])
                if not fresh:
                    continue
                candidates = self._plan_candidates(c, fresh)
                for cand in candidates:
                    decision, created, retired = self._apply_candidate(
                        c, fresh["agent_id"], fresh["id"], fresh["job_id"], cand, now
                    )
                    if decision == "add":
                        stats["added"] += 1
                    elif decision == "update":
                        stats["updated"] += 1
                    elif decision == "merge":
                        stats["merged"] += 1
                    else:
                        stats["ignored"] += 1
                    if created is not None:
                        ep_index.append(created)
                    if retired is not None:
                        ep_remove.append(retired)
                # Mark episode consolidated ONLY after all fact mutations succeed in this transaction.
                c.execute("UPDATE memory_episodes SET consolidated_at = ? WHERE id = ?", (now, fresh["id"]))
            stats["episodes"] += 1
            to_index.extend(ep_index)
            to_remove.extend(ep_remove)

        if self.qdrant is not None:
            for item in to_remove:
                self.qdrant.remove(item["id"], item)
            for item in to_index:
                self.qdrant.index(item)
        return stats

    def remember(self, job_id: str) -> None:
        """Background entry point for a finished job: record episodes, then consolidate."""
        episode_ids = self.record_episodes(job_id)
        if episode_ids:
            self.consolidate(episode_ids)

    def add_fact(
        self,
        *,
        agent_id: str,
        fact_key: str,
        summary: str,
        field: str = "general",
        role: str = "",
        code: str = "",
        outcome: str = "",
        scope: str = "agent",
        user_id: str | None = None,
        source_job_id: str | None = None,
        source_step: str = "direct",
        keywords: Sequence[str] = (),
    ) -> str:
        """Write one semantic fact through the manager's decide/retire/attribute pipeline."""
        if scope not in ("agent", "person") or (scope == "person") != (user_id is not None):
            raise ValueError("person scope requires user_id; agent scope forbids user_id")
        if is_unsafe_memory_text(summary):
            raise ValueError("Unsafe or hidden test content cannot enter memory")
        cand = CandidateOp(
            op="update",
            scope=scope,
            user_id=user_id,
            fact_key=fact_key,
            field=field,
            role=role,
            code=code,
            outcome=outcome,
            summary=summary,
            keywords=sanitize_keywords([field, role, code, summary, *keywords]),
            source_step=source_step,
        )
        now = self.clock()
        with self.db.tx() as c:
            _decision, active, retired = self._apply_candidate(c, agent_id, None, source_job_id, cand, now)
        if self.qdrant is not None:
            if retired is not None:
                self.qdrant.remove(retired["id"], retired)
            if active is not None:
                self.qdrant.index(active)
        if active is not None:
            return str(active["id"])
        with self.db.tx() as c:
            found = one(
                c,
                """SELECT id FROM memory_items
                   WHERE agent_id=? AND scope=? AND coalesce(user_id,'')=coalesce(?,'')
                     AND fact_key=? AND retired_at IS NULL
                   ORDER BY updated_at DESC LIMIT 1""",
                agent_id,
                scope,
                user_id,
                fact_key,
            )
            return str(found["id"]) if found else ""

    # ------------------------------------------------------------ reflection pass

    def reflect(self, agent_id: str | None = None) -> dict[str, int]:
        """Scheduled pass over current memories: merge duplicates and retire contradictions."""
        now = self.clock()
        merged = 0
        contradictions = 0
        scanned = 0
        retired_rows: list[Row] = []
        with self.db.tx() as c:
            items = rows(
                c,
                """SELECT * FROM memory_items
                   WHERE retired_at IS NULL AND (? IS NULL OR agent_id = ?)
                   ORDER BY agent_id, updated_at DESC, rowid DESC""",
                agent_id,
                agent_id,
            )
            scanned = len(items)
            by_agent: dict[str, list[Row]] = {}
            for item in items:
                by_agent.setdefault(item["agent_id"], []).append(item)

            for _aid, group in by_agent.items():
                survivors: list[Row] = []
                for item in group:
                    dup = next(
                        (
                            s
                            for s in survivors
                            if s["scope"] == item["scope"]
                            and s["user_id"] == item["user_id"]
                            and s["field"] == item["field"]
                            and s["role"] == item["role"]
                            and (
                                (s["fact_key"] == item["fact_key"] and s["outcome"] == item["outcome"])
                                or s["summary"].casefold() == item["summary"].casefold()
                                or (
                                    s["outcome"] == item["outcome"]
                                    and jaccard_similarity(s["summary"], item["summary"]) >= 0.85
                                )
                            )
                        ),
                        None,
                    )
                    if dup is not None:
                        merged_kw = " ".join(sanitize_keywords([dup["keywords"], item["keywords"]]))
                        c.execute(
                            """UPDATE memory_items
                               SET evidence_count = evidence_count + ?, keywords = ?, updated_at = ?
                               WHERE id = ?""",
                            (int(item["evidence_count"]), merged_kw, now, dup["id"]),
                        )
                        c.execute(
                            """UPDATE memory_items
                               SET retired_at = ?, retire_reason = 'merged_duplicate', superseded_by = ?
                               WHERE id = ?""",
                            (now, dup["id"], item["id"]),
                        )
                        retired_rows.append(item)
                        merged += 1
                        continue

                    clash = next(
                        (
                            s
                            for s in survivors
                            if s["scope"] == item["scope"]
                            and s["user_id"] == item["user_id"]
                            and s["field"] == item["field"]
                            and (
                                (s["fact_key"] == item["fact_key"] and s["summary"] != item["summary"])
                                or (
                                    s["role"] == item["role"]
                                    and s["code"]
                                    and s["code"] == item["code"]
                                    and s["outcome"]
                                    and item["outcome"]
                                    and s["outcome"] != item["outcome"]
                                )
                                or detect_contradiction(item["summary"], s["summary"])
                            )
                        ),
                        None,
                    )
                    if clash is not None:
                        c.execute(
                            """UPDATE memory_items
                               SET retired_at = ?, retire_reason = 'contradiction', superseded_by = ?
                               WHERE id = ?""",
                            (now, clash["id"], item["id"]),
                        )
                        retired_rows.append(item)
                        contradictions += 1
                        continue

                    survivors.append(item)

        if self.qdrant is not None:
            for item in retired_rows:
                self.qdrant.remove(item["id"], item)
        self._last_reflect = now
        if scanned > 0:
            logs.log(
                "memory_reflected",
                agent_id=agent_id or "",
                scanned=scanned,
                merged=merged,
                contradictions=contradictions,
            )
        return {"merged": merged, "contradictions_retired": contradictions, "scanned": scanned}

    def schedule_reflect(self, now: float) -> bool:
        """Trigger a non-blocking background reflection pass when the interval has elapsed."""
        with self._reflect_lock:
            if self._reflecting or (now - self._last_reflect) < self.settings.memory_reflect_seconds:
                return False
            self._reflecting = True
            self._last_reflect = now

        def _run() -> None:
            try:
                self.reflect()
            except Exception:
                logs.log("memory_reflect_failed", "warning")
            finally:
                with self._reflect_lock:
                    self._reflecting = False

        threading.Thread(target=_run, daemon=True, name="vouch-memory-reflect").start()
        return True

    # ------------------------------------------------------------ recall (gate + search + log)

    def recall_for_seat(self, agent_id: str, assignment_id: str, *, limit: int = 5) -> RecallResult:
        """Run procedural trigger matching + fail-open retrieval gate + FTS5/optional Qdrant search."""
        try:
            with self.db.tx() as c:
                job = one(
                    c,
                    """SELECT j.id AS job_id, j.type, j.input, j.problems, j.requester_id,
                              u.verified AS requester_verified,
                              x.role, x.skill, x.payload
                       FROM jobs j
                       JOIN users u ON u.id = j.requester_id
                       JOIN assignments x ON x.job_id = j.id
                       WHERE x.id = ? AND x.agent_id = ? AND x.status = 'working'
                         AND j.is_test = 0 AND j.parent_id IS NULL AND x.role != 'helper'""",
                    assignment_id,
                    agent_id,
                )
                if not job:
                    return RecallResult(False, "Skipped: ineligible seat", ())
                field = _field(job)
                role = job["role"]
                open_codes = (
                    {p["code"] for p in json.loads(job["problems"] or "[]") if p.get("status") == "open"}
                    if role == "maker"
                    else set()
                )
                matched_pack, _trigger_why = self.procedural.match(
                    c, agent_id, field=field, role=role, open_codes=open_codes
                )
            matched_slug = matched_pack["slug"] if matched_pack else None
            brief = json.loads(job["input"]).get("brief", {})
            # Never inspect raw card text for reviewers so hidden test cards can never enter query keywords.
            card_types: list[str] = []
            if role in ("breaker", "judge"):
                cards = json.loads(job["payload"] or "{}").get("cards", [])
                card_types = sorted({str(card.get("type", "")) for card in cards if isinstance(card, dict)})

            gate_fn = self._gate
            custom = (
                (lambda: gate_fn({"agent_id": agent_id, "field": field, "role": role, "codes": sorted(open_codes)}))
                if gate_fn
                else None
            )
            decision = retrieval_gate(
                field=field,
                role=role,
                skill=job["skill"],
                ask=str(brief.get("ask", "")) if role == "maker" else "",
                needs=brief.get("needs", "") if role == "maker" else "",
                open_codes=open_codes,
                card_types=card_types,
                custom_gate=custom,
            )

            # Person-scoped facts may only be recalled for the maker working for that same verified person.
            verified_requester = bool(job["requester_verified"])
            person_id = (
                job["requester_id"]
                if verified_requester and role == "maker" and job["requester_id"] != _SYSTEM_USER
                else None
            )
            recalled_items: list[RecallItem] = []
            if decision.needed:
                query = SearchQuery(
                    agent_id=agent_id,
                    role=role,
                    field=field,
                    keywords=decision.keywords,
                    codes=frozenset(open_codes),
                    user_id=person_id,
                    limit=limit,
                )
                combined: dict[str, RecallItem] = {}
                for hit in self.sqlite_search.search(query):
                    combined[hit.memory_id] = RecallItem(
                        memory_id=hit.memory_id,
                        kind="semantic",
                        scope=hit.scope,
                        summary=hit.summary,
                        reason=hit.reason,
                        score=hit.score,
                        source_job_id=hit.source_job_id,
                        status="current",
                    )
                if self.qdrant is not None:
                    q_hits = self.qdrant.search(query)
                    if q_hits:
                        with self.db.tx() as c:
                            for hit in q_hits:
                                # Authoritative verification against SQLite: retired/deleted rows never return.
                                db_row = one(
                                    c,
                                    """SELECT id, scope, summary, source_job_id, retired_at
                                       FROM memory_items
                                       WHERE id = ? AND agent_id = ? AND scope = 'agent'""",
                                    hit.memory_id,
                                    agent_id,
                                )
                                if db_row is not None:
                                    if db_row["retired_at"] is not None:
                                        continue
                                    summary = db_row["summary"]
                                    source_job_id = db_row["source_job_id"]
                                    mid = db_row["id"]
                                else:
                                    # Supports legacy/standalone Qdrant points while still enforcing safe labels only.
                                    summary = hit.summary
                                    source_job_id = None
                                    mid = hit.memory_id
                                prev = combined.get(mid)
                                if prev is None or hit.score > prev.score:
                                    combined[mid] = RecallItem(
                                        memory_id=mid,
                                        kind="semantic",
                                        scope="agent",
                                        summary=summary,
                                        reason=hit.reason,
                                        score=hit.score,
                                        source_job_id=source_job_id,
                                        status="current",
                                    )
                recalled_items = sorted(combined.values(), key=lambda x: x.score, reverse=True)[:limit]

            result = RecallResult(
                needed=decision.needed,
                reason=decision.reason,
                keywords=decision.keywords,
                matched_skill=matched_slug,
                items=tuple(recalled_items),
            )
            if verified_requester:
                self._save_recall_log(agent_id, assignment_id, job["job_id"], person_id, role, field, result)
            return result
        except Exception:
            logs.log("memory_unavailable", "warning")
            return RecallResult(False, "Recall failed open", ())

    def _save_recall_log(
        self,
        agent_id: str,
        assignment_id: str,
        job_id: str,
        user_id: str | None,
        role: str,
        field: str,
        result: RecallResult,
    ) -> None:
        with suppress(Exception), self.db.tx() as c:
            insert(
                c,
                "memory_recalls",
                id=_new_id("rec"),
                agent_id=agent_id,
                assignment_id=assignment_id,
                job_id=job_id,
                user_id=user_id,
                role=role,
                field=field,
                needed=int(result.needed),
                gate_reason=result.reason[:300],
                keywords=dumps(list(result.keywords)),
                matched_skill=result.matched_skill,
                recalled=dumps([item.to_dict() for item in result.items]),
                created_at=self.clock(),
            )

    def recall(self, agent_id: str, assignment_id: str) -> list[str]:
        return list(self.recall_for_seat(agent_id, assignment_id).lessons)

    # ------------------------------------------------------------ reading & forgetting

    def read_agent_memory(
        self,
        c: sqlite3.Connection,
        agent_id: str,
        viewer_id: str,
        *,
        is_owner: bool,
        is_admin: bool,
        kind: str = "all",
        status: str = "all",
        limit: int = 50,
    ) -> Row:
        """Read an agent's memory by kind, strictly enforcing scope visibility."""
        procedural: list[Row] = []
        if kind in ("all", "procedural") and status != "retired":
            procedural = self.procedural.list_for_agent(c, agent_id)[:limit]

        # Public visitors and other people see ONLY general (`scope='agent'`) lessons, never another person's facts.
        if viewer_id:
            scope_clause = "(scope = 'agent' OR (scope = 'person' AND user_id = ?))"
            scope_params: tuple[Any, ...] = (viewer_id,)
        else:
            scope_clause = "scope = 'agent'"
            scope_params = ()

        status_clause = (
            "AND retired_at IS NULL"
            if status == "current"
            else "AND retired_at IS NOT NULL"
            if status == "retired"
            else ""
        )

        semantic: list[Row] = []
        if kind in ("all", "semantic"):
            found = rows(
                c,
                f"""SELECT id, scope, user_id, fact_key, field, role, code, outcome, summary,
                           confidence, evidence_count, source_job_id, source_episode_id, source_step,
                           created_at, updated_at, retired_at, retire_reason, superseded_by
                    FROM memory_items
                    WHERE agent_id = ? AND {scope_clause} {status_clause}
                    ORDER BY (retired_at IS NOT NULL) ASC, updated_at DESC, rowid DESC
                    LIMIT ?""",  # noqa: S608
                agent_id,
                *scope_params,
                limit,
            )
            for row in found:
                can_forget = is_owner or is_admin or (row["scope"] == "person" and row["user_id"] == viewer_id)
                semantic.append(
                    {
                        "id": row["id"],
                        "kind": "semantic",
                        "scope": row["scope"],
                        "fact_key": row["fact_key"],
                        "field": row["field"],
                        "role": row["role"],
                        "code": row["code"],
                        "outcome": row["outcome"],
                        "summary": row["summary"],
                        "confidence": row["confidence"],
                        "evidence_count": row["evidence_count"],
                        "status": "retired" if row["retired_at"] is not None else "current",
                        "source_job_id": row["source_job_id"],
                        "source_episode_id": row["source_episode_id"],
                        "source_step": row["source_step"],
                        "created_at": row["created_at"],
                        "updated_at": row["updated_at"],
                        "retired_at": row["retired_at"],
                        "retire_reason": row["retire_reason"],
                        "superseded_by": row["superseded_by"],
                        "can_forget": bool(can_forget),
                    }
                )

        episodic: list[Row] = []
        if kind in ("all", "episodic"):
            ep_rows = rows(
                c,
                f"""SELECT id, job_id, role, field, outcome, mistakes, trust_before, trust_after,
                           summary, source_step, occurred_at, consolidated_at, retired_at
                    FROM memory_episodes
                    WHERE agent_id = ? {status_clause}
                    ORDER BY occurred_at DESC, rowid DESC
                    LIMIT ?""",  # noqa: S608
                agent_id,
                limit,
            )
            for ep in ep_rows:
                episodic.append(
                    {
                        "id": ep["id"],
                        "kind": "episodic",
                        "scope": "agent",
                        "field": ep["field"],
                        "role": ep["role"],
                        "outcome": ep["outcome"],
                        "mistakes": json.loads(ep["mistakes"] or "[]"),
                        "trust_before": ep["trust_before"],
                        "trust_after": ep["trust_after"],
                        "summary": ep["summary"],
                        "status": "retired" if ep["retired_at"] is not None else "current",
                        "source_job_id": ep["job_id"],
                        "source_step": ep["source_step"],
                        "occurred_at": ep["occurred_at"],
                        "consolidated_at": ep["consolidated_at"],
                        "retired_at": ep["retired_at"],
                        "can_forget": bool(is_owner or is_admin),
                    }
                )

        last_recall = self._read_last_recall(c, agent_id, viewer_id)
        counts = {
            "procedural": len(self.procedural.list_for_agent(c, agent_id)),
            "semantic_current": c.execute(
                f"SELECT count(*) FROM memory_items WHERE agent_id=? AND {scope_clause} AND retired_at IS NULL",  # noqa: S608
                (agent_id, *scope_params),
            ).fetchone()[0],
            "semantic_retired": c.execute(
                f"SELECT count(*) FROM memory_items WHERE agent_id=? AND {scope_clause} AND retired_at IS NOT NULL",  # noqa: S608
                (agent_id, *scope_params),
            ).fetchone()[0],
            "episodic": c.execute("SELECT count(*) FROM memory_episodes WHERE agent_id=?", (agent_id,)).fetchone()[0],
        }
        return {
            "agent_id": agent_id,
            "kind": kind,
            "status": status,
            "procedural": procedural,
            "semantic": semantic,
            "episodic": episodic,
            "last_recall": last_recall,
            "counts": counts,
        }

    def _read_last_recall(self, c: sqlite3.Connection, agent_id: str, viewer_id: str) -> Row | None:
        rec = one(
            c,
            """SELECT assignment_id, job_id, user_id, role, field, needed, gate_reason,
                      keywords, matched_skill, recalled, created_at
               FROM memory_recalls
               WHERE agent_id = ?
               ORDER BY created_at DESC, rowid DESC LIMIT 1""",
            agent_id,
        )
        if not rec:
            return None
        same_person = bool(viewer_id) and rec["user_id"] == viewer_id
        raw_items = json.loads(rec["recalled"] or "[]")
        # Never reveal another person's facts or requester-specific keywords to public visitors or other people.
        visible_items = [item for item in raw_items if item.get("scope") != "person" or same_person]
        raw_keywords: list[str] = json.loads(rec["keywords"] or "[]")
        safe_public = {rec["field"].casefold(), rec["role"].casefold(), *(k.casefold() for k in _ADVICE)}
        visible_keywords = raw_keywords if same_person else [k for k in raw_keywords if k in safe_public]
        return {
            "assignment_id": rec["assignment_id"],
            "job_id": rec["job_id"],
            "role": rec["role"],
            "field": rec["field"],
            "needed": bool(rec["needed"]),
            "reason": rec["gate_reason"],
            "keywords": visible_keywords,
            "matched_skill": rec["matched_skill"],
            "items": visible_items,
            "created_at": rec["created_at"],
        }

    def _scrub_recalls(self, c: sqlite3.Connection, agent_id: str, item_ids: set[str]) -> None:
        if not item_ids:
            return
        for rec in rows(c, "SELECT id, recalled FROM memory_recalls WHERE agent_id=?", agent_id):
            items = json.loads(rec["recalled"] or "[]")
            kept = [item for item in items if item.get("memory_id") not in item_ids]
            if len(kept) != len(items):
                c.execute("UPDATE memory_recalls SET recalled=? WHERE id=?", (dumps(kept), rec["id"]))

    def forget_in_tx(self, c: sqlite3.Connection, agent_id: str, item_id: str) -> tuple[str, str, Row | None] | None:
        """Delete one semantic memory or episode inside an open transaction. Returns `(kind, scope, row)`."""
        item = one(c, "SELECT * FROM memory_items WHERE id=? AND agent_id=?", item_id, agent_id)
        if item is not None:
            c.execute("DELETE FROM memory_items WHERE id=? AND agent_id=?", (item_id, agent_id))
            self._scrub_recalls(c, agent_id, {item_id})
            return "semantic", str(item["scope"]), item
        ep = one(c, "SELECT * FROM memory_episodes WHERE id=? AND agent_id=?", item_id, agent_id)
        if ep is not None:
            c.execute("DELETE FROM memory_episodes WHERE id=? AND agent_id=?", (item_id, agent_id))
            return "episodic", "agent", ep
        return None

    def remove_from_secondary(self, item_id: str, row: Row | None = None) -> None:
        if self.qdrant is not None:
            self.qdrant.remove(item_id, row)

    def forget_user_in_tx(self, c: sqlite3.Connection, user_id: str, agent_id: str = "") -> int:
        found = rows(
            c,
            """SELECT id, agent_id FROM memory_items
               WHERE scope='person' AND user_id=? AND (?='' OR agent_id=?)""",
            user_id,
            agent_id,
            agent_id,
        )
        if not found:
            return 0
        by_agent: dict[str, set[str]] = {}
        for row in found:
            by_agent.setdefault(row["agent_id"], set()).add(row["id"])
        c.execute(
            "DELETE FROM memory_items WHERE scope='person' AND user_id=? AND (?='' OR agent_id=?)",
            (user_id, agent_id, agent_id),
        )
        c.execute(
            "DELETE FROM memory_recalls WHERE user_id=? AND (?='' OR agent_id=?)",
            (user_id, agent_id, agent_id),
        )
        for aid, ids in by_agent.items():
            self._scrub_recalls(c, aid, ids)
        return len(found)

    def close(self) -> None:
        if self.qdrant is not None:
            self.qdrant.close()


def connect_qdrant(settings: Settings) -> QdrantSearch | None:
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
    return QdrantSearch(client, qdrant.models)


def connect(settings: Settings, db: Database, *, clock: Callable[[], float] = time.time) -> Memory:
    """Build SQLite-backed agent memory (all modes) and attach optional Qdrant only in live mode."""
    qdrant = connect_qdrant(settings)
    return Memory(
        db,
        client=qdrant.client if qdrant else None,
        models=qdrant.models if qdrant else None,
        qdrant=qdrant,
        clock=clock,
        settings=settings,
    )
