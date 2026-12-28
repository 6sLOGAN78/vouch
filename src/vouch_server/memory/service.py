"""Public entry points for agent memory and its optional Qdrant connection."""

from __future__ import annotations

from collections.abc import Callable
from importlib import import_module
from time import time as _time

from vouch_server.core.db import Database
from vouch_server.core.settings import BadSetup, Settings

from .index import _COLLECTION as _COLLECTION
from .index import QdrantSearch
from .manager import Memory
from .types import SearchQuery

__all__ = ["Memory", "SearchQuery", "connect", "connect_qdrant"]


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


def connect(settings: Settings, db: Database, *, clock: Callable[[], float] = _time) -> Memory:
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
