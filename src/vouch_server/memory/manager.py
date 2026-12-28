"""Coordinate agent memory operations and keep secondary indexing outside SQLite transactions."""

from __future__ import annotations

import sqlite3
import threading
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from vouch_network.memory import (
    GateDecision,
    RecallItem,
    RecallResult,
    is_unsafe_memory_text,
    sanitize_keywords,
)
from vouch_server.core.db import Database
from vouch_server.core.settings import Settings
from vouch_server.platform import logs

from . import learning, privacy, recall, reflection, store, views
from .categories import job_field
from .index import QdrantSearch
from .search import SqliteFtsSearch
from .skills import SKILL_DIR, ProceduralStore
from .types import CandidateOp, ModelManagerFn, Row, SearchBackend, SearchQuery


class Memory:
    """Record checked work, recall relevant lessons and manage their lifetime."""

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
        skill_dir: Path = SKILL_DIR,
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
        self.client = client
        self.models = models
        self.procedural = ProceduralStore(skill_dir)
        self._gate = gate
        self._model_manager = model_manager
        self._last_reflect = self.clock()
        self._reflect_lock = threading.Lock()
        self._reflecting = False

    def record_episodes(self, job_id: str) -> list[str]:
        """Record one dated episode per finished non-helper seat on a real job. Never reads hidden checks."""
        with self.db.tx() as c:
            return learning.record_episodes(c, job_id, self.clock)

    def _apply_candidate(
        self,
        c: sqlite3.Connection,
        agent_id: str,
        episode_id: str | None,
        job_id: str | None,
        cand: CandidateOp,
        now: float,
    ) -> tuple[str, Row | None, Row | None]:
        """Return the decision, active fact to index and superseded fact to remove."""
        if is_unsafe_memory_text(cand.summary):
            return "ignore", None, None
        existing = store.current_fact(c, agent_id, cand)
        if existing is not None and existing["summary"] == cand.summary and existing["outcome"] == cand.outcome:
            if job_id and existing["source_job_id"] == job_id:
                return "ignore", None, None
            updated = store.merge_fact(c, existing, " ".join(cand.keywords), episode_id, job_id, now)
            return "merge", updated, None
        if existing is None and cand.op == "ignore":
            return "ignore", None, None

        created = store.insert_fact(c, agent_id, episode_id, job_id, cand, now, existing)
        return ("update" if existing is not None else "add"), created, existing

    def consolidate(self, episode_ids: Sequence[str] | None = None, *, agent_id: str | None = None) -> dict[str, int]:
        """Consolidate pending episodes into semantic facts. Failed consolidation never marks episodes consolidated."""
        with self.db.tx() as c:
            pending = store.pending_episodes(c, episode_ids, agent_id)

        stats = {"episodes": 0, "added": 0, "updated": 0, "merged": 0, "ignored": 0}
        to_index: list[Row] = []
        to_remove: list[Row] = []

        for episode in pending:
            now = self.clock()
            with self.db.tx() as c:
                # Another worker may have consolidated this episode since the initial read.
                fresh = store.pending_episode(c, episode["id"])
                if not fresh:
                    continue
                candidates = learning.plan_candidates(c, fresh, self.settings, self._model_manager)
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
                        to_index.append(created)
                    if retired is not None:
                        to_remove.append(retired)
                store.mark_consolidated(c, fresh["id"], now)
            stats["episodes"] += 1

        # Only publish secondary changes once every transaction has succeeded.
        if self.qdrant is not None:
            for item in to_remove:
                self.qdrant.remove(item["id"], item)
            for item in to_index:
                self.qdrant.index(item)
        return stats

    def remember(self, job_id: str) -> None:
        """Record a finished job and consolidate its pending episodes."""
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
        """Apply a direct fact using the same rules as a learned lesson."""
        privacy.validate_scope(scope, user_id)
        privacy.ensure_safe_text(summary)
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
            return store.current_fact_id(c, agent_id, cand)

    def reflect(self, agent_id: str | None = None) -> dict[str, int]:
        """Merge duplicates and retire contradictory memories."""
        now = self.clock()
        with self.db.tx() as c:
            stats, retired_rows = reflection.reflect(c, agent_id, now)
        if self.qdrant is not None:
            for item in retired_rows:
                self.qdrant.remove(item["id"], item)
        self._last_reflect = now
        if stats["scanned"] > 0:
            logs.log(
                "memory_reflected",
                agent_id=agent_id or "",
                scanned=stats["scanned"],
                merged=stats["merged"],
                contradictions=stats["contradictions_retired"],
            )
        return stats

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

    def recall_for_seat(self, agent_id: str, assignment_id: str, *, limit: int = 5) -> RecallResult:
        """Match skills and return ranked facts, letting the job proceed if recall fails."""
        try:
            with self.db.tx() as c:
                job = store.working_seat(c, agent_id, assignment_id)
                if not job:
                    return RecallResult(False, "Skipped: ineligible seat", ())
                field = job_field(job)
                role = job["role"]
                open_codes = recall.open_issues(job)
                matched_pack, _ = self.procedural.match(c, agent_id, field=field, role=role, open_codes=open_codes)
            matched_slug = matched_pack["slug"] if matched_pack else None
            decision = recall.decide(job, agent_id, field, open_codes, self._gate)
            person_id = privacy.person_scope_user_id(job)
            items: tuple[RecallItem, ...] = ()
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
                items = recall.ranked_items(self.db, query, self.sqlite_search, self.qdrant)
            result = RecallResult(
                needed=decision.needed,
                reason=decision.reason,
                keywords=decision.keywords,
                matched_skill=matched_slug,
                items=items,
            )
            if job["requester_verified"]:
                store.save_recall(self.db, self.clock, agent_id, assignment_id, job, person_id, field, result)
            return result
        except Exception:
            logs.log("memory_unavailable", "warning")
            return RecallResult(False, "Recall failed open", ())

    def recall(self, agent_id: str, assignment_id: str) -> list[str]:
        return list(self.recall_for_seat(agent_id, assignment_id).lessons)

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

        can_manage = is_owner or is_admin
        semantic: list[Row] = []
        if kind in ("all", "semantic"):
            semantic = views.semantic(c, agent_id, viewer_id, status, limit, can_manage=can_manage)

        episodic: list[Row] = []
        if kind in ("all", "episodic"):
            episodic = views.episodic(c, agent_id, status, limit, can_manage=can_manage)

        last_recall = views.last_recall(c, agent_id, viewer_id)
        counts = views.counts(c, agent_id, viewer_id, len(self.procedural.list_for_agent(c, agent_id)))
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

    def forget_in_tx(self, c: sqlite3.Connection, agent_id: str, item_id: str) -> tuple[str, str, Row | None] | None:
        """Delete one fact or episode in the caller's transaction."""
        return store.forget_in_tx(c, agent_id, item_id)

    def remove_from_secondary(self, item_id: str, row: Row | None = None) -> None:
        if self.qdrant is not None:
            self.qdrant.remove(item_id, row)

    def forget_user_in_tx(self, c: sqlite3.Connection, user_id: str, agent_id: str = "") -> int:
        return store.forget_user_in_tx(c, user_id, agent_id)

    def close(self) -> None:
        if self.qdrant is not None:
            self.qdrant.close()
