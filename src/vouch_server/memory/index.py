"""Optional Qdrant search over vectors of public lesson categories."""

from __future__ import annotations

import hashlib
from contextlib import suppress
from typing import Any
from uuid import UUID

from vouch_server.core.db import dumps
from vouch_server.platform import logs

from . import privacy
from .categories import ADVICE, FIELDS, ROLES, lesson_text
from .types import Row, SearchHit, SearchQuery

_COLLECTION = "vouch_lessons_v1"
_SIZE = len(FIELDS) + len(ROLES) + len(ADVICE)


def _vector(field: str, role: str, codes: set[str]) -> list[float]:
    # Cosine similarity on public categories. Prefer the same field, then matching issues.
    return (
        [2.0 * (field == f) for f in FIELDS]
        + [float(role == r) for r in ROLES]
        + [float(code in codes) for code in ADVICE]
    )


def _point_uuid(agent_id: str, field: str, role: str, code: str, outcome: str) -> str:
    facts = dict(agent=agent_id, field=field, role=role, code=code, outcome=outcome)
    return str(UUID(bytes=hashlib.sha256(dumps(facts).encode()).digest()[:16]))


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
        if not privacy.is_public_category_item(item):
            return
        field = item["field"]
        role = item["role"]
        code = item["code"]
        outcome = item["outcome"]
        agent_id = item.get("agent_id", "")
        facts = dict(agent=agent_id, field=field, role=role, code=code, outcome=outcome)
        uid = _point_uuid(agent_id, field, role, code, outcome)
        point = self.models.PointStruct(
            id=uid,
            vector=_vector(field, role, {code}),
            payload={**facts, "memory_id": item["id"], "lesson": lesson_text(field, role, code, outcome)},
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
            if item and privacy.is_public_category_item(item):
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
            if query.field not in FIELDS or query.role not in ROLES:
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
                if privacy.is_valid_qdrant_payload(data, query.agent_id, query.role):
                    hits.append(
                        SearchHit(
                            memory_id=str(data.get("memory_id") or point.id),
                            score=float(getattr(point, "score", 0.0) or 0.0),
                            backend=self.name,
                            reason=f"Qdrant category match ({data['field']} / {data['code']})",
                            scope="agent",
                            summary=lesson_text(data["field"], query.role, data["code"], data["outcome"]),
                        )
                    )
            return hits
        except Exception:
            logs.log("memory_unavailable", "warning")
            return []

    def close(self) -> None:
        with suppress(Exception):
            self.client.close()
