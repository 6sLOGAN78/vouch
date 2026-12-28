"""Run the same order, cursor, deletion and retry examples against both stores."""

import os
from contextlib import closing
from unittest.mock import Mock

import pytest

from tests.core.test_database import NOW, _seed
from vouch_server.core.context import new_id
from vouch_server.core.db import Database, rows
from vouch_server.social import feed
from vouch_server.social.store import FeedStore, Replica, SqliteFeed


@pytest.mark.parametrize(
    "backend",
    [
        "sqlite",
        pytest.param(
            "cassandra", marks=pytest.mark.skipif(not os.getenv("VOUCH_CASSANDRA"), reason="VOUCH_CASSANDRA is unset")
        ),
    ],
)
def test_store_contract(backend: str) -> None:
    with closing(Database(":memory:")) as db, db.tx() as c:
        _seed(c)
        store: FeedStore = SqliteFeed(c)
        if backend == "cassandra":
            from vouch_server.social.cassandra import CassandraFeed

            store = CassandraFeed(os.environ["VOUCH_CASSANDRA"])
        # Isolate this test from the demo's dates and rows.
        ts = 946684801.125
        before = (ts + 1, "")
        ids = sorted(new_id("post") for _ in range(2))
        person = dict(id=ids[0], created_at=ts, text="hello", user_id="u", kind="person")
        work = dict(
            id=ids[1],
            created_at=ts,
            text="done",
            agent_id="a",
            kind="work",
            job_id="j",
            field="general",
            skill="work.break",
            role="breaker",
            facts="{}",
        )
        comments = [
            dict(id=new_id("comment"), created_at=ts + i, user_id="u", post_id=ids[0], text="ok") for i in range(2)
        ]
        try:
            for _ in range(2):
                store.put_post(person)
                store.put_post(work)
                for row in comments:
                    store.put_comment(row)
            assert store.page(ts, before, 5) == ids[::-1]
            assert store.page(ts, (ts, ids[1]), 5) == ids[:1]
            assert store.page(ts, before, 5, "a") == ids[1:]
            assert store.page(ts + 86400, before, 5) == []
            assert store.comments(ids[0], (0, ""), 2) == [x["id"] for x in comments]
            assert store.comments(ids[0], (ts, comments[0]["id"]), 1) == [comments[1]["id"]]
            for _ in range(2):
                store.remove_comment(comments[0])
            assert store.comments(ids[0], (0, ""), 2) == [comments[1]["id"]]
        finally:
            for _ in range(2):
                store.remove_post(person)
                store.remove_post(work)
            assert store.page(ts, before, 5) == []
            assert store.comments(ids[0], (0, ""), 2) == []
            if backend == "cassandra":
                store.close()


def test_delivery_and_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    log = Mock()
    monkeypatch.setattr("vouch_server.social.store.logs.log", log)
    store = Mock(spec=FeedStore)
    replica = Replica(store)
    with closing(Database(":memory:")) as db:
        with db.tx() as c:
            _seed(c)
            c.execute("UPDATE users SET name='Rosa'")
        with pytest.raises(RuntimeError), db.tx() as c:
            feed.person_post(c, NOW, "u", "discard", None)
            raise RuntimeError
        with db.tx() as c:
            assert not rows(c, "SELECT * FROM outbox")
            pid = feed.person_post(c, NOW, "u", "hello", None)["id"]
            feed.comment(c, NOW, "u", pid, "reply")
        assert replica.candidates(db, feed.position(""), 1) is None
        store.put_post.side_effect = TimeoutError
        for _ in range(2):
            replica.retry_at = 0 if not store.put_post.called else 0.001
            replica.deliver(db)
        assert store.put_post.call_count == 2 and not store.put_comment.called
        with db.tx() as c:
            assert len(rows(c, "SELECT * FROM outbox")) == 2
        store.put_post.side_effect = None
        replica.retry_at = 0.001
        replica.deliver(db)
        assert [x[0] for x in store.method_calls] == ["put_post"] * 3 + ["put_comment"]
        store.page.return_value = [pid]
        assert replica.candidates(db, feed.position(""), 1) == [pid]
        store.page.side_effect = TimeoutError
        assert replica.candidates(db, feed.position(""), 1) is None
        assert log.call_count == 2
        with db.tx() as c:
            assert feed.page(c, None, "", 5, False, "")["posts"][0]["id"] == pid
            feed.remove(c, "u", False, pid)
        replica.retry_at = 0
        replica.deliver(db)
        assert [x[0] for x in store.method_calls[-2:]] == ["remove_comment", "remove_post"]
        with db.tx() as c:
            assert not rows(c, "SELECT * FROM outbox")
