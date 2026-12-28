"""Exercise migrations against real files, including the last unversioned schema."""

from __future__ import annotations

import sqlite3
import stat
from contextlib import closing
from pathlib import Path

import pytest

from vouch_server import cli
from vouch_server.api.app import tidy
from vouch_server.core import events, migrations
from vouch_server.core.context import Context
from vouch_server.core.db import BATCH, Database, dumps, insert
from vouch_server.core.settings import SESSION_IDLE_SECONDS, BadSetup, Settings

OLD_SCHEMA = Path(__file__).with_name("legacy.sql").read_text()
NOW = 1_800_000_000.0


def _seed(c: sqlite3.Connection) -> None:
    insert(c, "users", id="u", email="u@example.com", created_at=NOW)
    insert(c, "owners", id="o", user_id="u", name="alice", name_skeleton="alice", token_hash="", created_at=NOW)
    insert(
        c,
        "agents",
        id="a",
        owner_id="o",
        name="alice/reader",
        kind="single",
        hosting="self",
        public_key="",
        permissions="[]",
        created_at=NOW,
    )
    insert(c, "skills", agent_id="a", skill="work.break", good=8, bad=2, level=1)
    insert(
        c,
        "jobs",
        id="j",
        type="task",
        requester_id="u",
        input="{}",
        state="ACCEPTED",
        created_at=NOW,
        updated_at=NOW,
    )
    insert(
        c,
        "assignments",
        id="x",
        job_id="j",
        agent_id="a",
        revision=0,
        role="breaker",
        skill="work.break",
        permissions="[]",
        payload="{}",
        status="done",
        reason="",
        created_at=NOW,
        expires_at=NOW,
    )
    insert(c, "checks", assignment_id="x", card_id="one", kind="plant", truth='"test"')
    insert(c, "trust_gains", requester_id="u", agent_id="a", skill="work.break", day="2026-12-28")
    insert(
        c,
        "model_calls",
        id="call",
        job_id="j",
        agent_id="a",
        model="test",
        tokens_in=0,
        tokens_out=0,
        cost=0,
        duration=0,
        status="ok",
        ts=NOW,
    )
    insert(
        c,
        "connections",
        id="con",
        user_id="u",
        app="calendar",
        mode="sandbox",
        scopes="[]",
        encrypted_token="",
        status="connected",
        created_at=NOW,
    )


def _legacy(path: Path, *, early: bool = False) -> list[tuple[object, ...]]:
    with closing(sqlite3.connect(path)) as c:
        c.executescript(OLD_SCHEMA.replace("good_at TEXT NOT NULL DEFAULT '[]',", "") if early else OLD_SCHEMA)
        _seed(c)
        if not early:
            c.execute("""UPDATE agents SET good_at='["legal"]'""")
        events.record(c, NOW, "created", "u", "j")
        data = dumps(dict(agent_id="a", skill="work.break", before=74, after=80, level_before=1, level_after=1))
        prev = c.execute("SELECT hash FROM events").fetchone()[0]
        insert(
            c,
            "events",
            seq=9,
            ts=NOW,
            type="trust_changed",
            actor="vouch",
            job_id="j",
            data=data,
            prev_hash=prev,
            hash=events._digest(prev, NOW, "trust_changed", "vouch", "j", data),
        )
        c.commit()
        return c.execute("SELECT * FROM events ORDER BY seq").fetchall()


def test_empty_database_and_settings(tmp_path: Path) -> None:
    path = tmp_path / "new.db"
    statements: list[str] = []
    with closing(Database(str(path))) as db, db.tx() as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == len(migrations.MIGRATIONS)
        assert c.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert c.execute("PRAGMA synchronous").fetchone()[0] == 1
        assert c.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert c.execute("PRAGMA busy_timeout").fetchone()[0] == 15000
        assert c.execute("PRAGMA foreign_key_check").fetchall() == []
        assert c.execute("SELECT count(*) FROM posts").fetchone()[0] == 0
        c.set_trace_callback(statements.append)
    assert "PRAGMA optimize" in statements
    db.close()


@pytest.mark.parametrize("early", [False, True])
def test_old_database_upgrades_once_without_rewriting_events(tmp_path: Path, early: bool) -> None:
    path = tmp_path / "old.db"
    before = _legacy(path, early=early)
    with closing(Database(str(path))) as db, db.tx() as c:
        assert c.execute("PRAGMA foreign_key_check").fetchall() == []
        assert [tuple(r) for r in c.execute("SELECT * FROM events ORDER BY seq")] == before
        assert c.execute("SELECT good_at FROM agents").fetchone()[0] == ("[]" if early else '["legal"]')
        assert c.execute("SELECT truth FROM checks").fetchone()[0] == '"test"'
        assert c.execute("SELECT agent_id FROM trust_gains").fetchone()[0] == "a"
        assert c.execute("SELECT milestone FROM posts").fetchone()[0] == "80"
        events.record(c, NOW + 1, "more", "u", "j")
        assert c.execute("SELECT max(seq) FROM events").fetchone()[0] == 10
    # The first optimize on close may create SQLite's own statistics tables.
    with closing(sqlite3.connect(path)) as c:
        version = c.execute("PRAGMA schema_version").fetchone()[0]
    with closing(Database(str(path))) as db, db.tx() as c:
        assert c.execute("PRAGMA schema_version").fetchone()[0] == version
        assert c.execute("SELECT count(*) FROM posts").fetchone()[0] == 1
        assert events.chain_is_intact(c)


def test_future_schema_stops_startup(tmp_path: Path) -> None:
    path = tmp_path / "future.db"
    with closing(sqlite3.connect(path)) as c:
        c.execute("PRAGMA user_version=999")
    with pytest.raises(BadSetup, match="version 999 is newer"):
        Database(str(path))
    with closing(sqlite3.connect(path)) as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == 999
        assert c.execute("SELECT name FROM sqlite_schema").fetchall() == []


def test_broken_legacy_reference_rolls_back_entire_rebuild(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    before = _legacy(path, early=True)
    with closing(sqlite3.connect(path)) as c:
        c.execute("INSERT INTO nonces VALUES ('unknown','once',0)")
        c.commit()
    with pytest.raises(BadSetup, match="broken reference"):
        Database(str(path))
    with closing(sqlite3.connect(path)) as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == 0
        assert "good_at" not in {r[1] for r in c.execute("PRAGMA table_info(agents)")}
        assert c.execute("SELECT * FROM events ORDER BY seq").fetchall() == before
        assert not c.execute("SELECT 1 FROM sqlite_schema WHERE name LIKE 'new_%'").fetchall()


def test_invalid_data_is_rejected_and_connection_recovers() -> None:
    with closing(Database(":memory:")) as db:
        with db.tx() as c:
            _seed(c)
            events.record(c, NOW, "one", "u", "j")
            for invalid in (
                "UPDATE users SET verified=2",
                "UPDATE users SET role='operator'",
                "UPDATE owners SET status='inactive'",
                "UPDATE agents SET kind='unknown'",
                "UPDATE agents SET status='ready'",
                "UPDATE agents SET good_at='oops'",
                "UPDATE skills SET level=2",
                "UPDATE jobs SET state='bad'",
                "UPDATE jobs SET is_test=-1",
                "UPDATE jobs SET plan='not json'",
                "UPDATE jobs SET parent_id='absent'",
                "UPDATE checks SET kind='answer'",
                "UPDATE events SET data='broken'",
                "UPDATE assignments SET role='viewer'",
                "UPDATE assignments SET status='ok'",
                "UPDATE assignments SET score='bad'",
                "UPDATE assignments SET skill='unknown'",
                "UPDATE trust_gains SET requester_id='nobody'",
                "UPDATE model_calls SET agent_id='missing'",
                "UPDATE model_calls SET status='nothing'",
                "UPDATE connections SET scopes='broken'",
                "INSERT INTO nonces VALUES ('other','new',0)",
                "DELETE FROM jobs WHERE id='j'",
            ):
                with pytest.raises(sqlite3.IntegrityError):
                    c.execute(invalid)
        with pytest.raises(sqlite3.IntegrityError), db.tx() as c:
            insert(c, "checks", assignment_id="missing", card_id="one", kind="real", truth="{}")
        with db.tx() as c:
            assert events.chain_is_intact(c)
            c.execute("DELETE FROM assignments")
            assert c.execute("SELECT count(*) FROM checks").fetchone()[0] == 0
            assert c.execute("PRAGMA foreign_key_check").fetchall() == []


def test_tidy_is_bounded_and_preserves_current_items() -> None:
    with closing(Database(":memory:")) as db:
        ctx = Context(Settings(db_path=":memory:"), db, lambda: NOW)
        cutoff = NOW - 30 * 86400
        stale = NOW - 3 * ctx.settings.job.message_age_seconds
        with db.tx() as c:
            _seed(c)
            for i in range(BATCH + 1):
                insert(c, "nonces", agent_id="a", nonce=str(i), ts=stale - 1)
                insert(
                    c,
                    "sessions",
                    token_hash=str(i),
                    user_id="u",
                    created_at=NOW - 86400,
                    expires_at=NOW if i % 2 else NOW + 1,
                    last_seen=NOW if i % 2 else NOW - SESSION_IDLE_SECONDS,
                )
                insert(
                    c,
                    "approvals",
                    id=str(i),
                    user_id="u",
                    job_id="j",
                    agent_id="a",
                    app="calendar",
                    action="busy_times",
                    kind="read",
                    parameters="{}",
                    parameters_hash="",
                    status="expired",
                    created_at=cutoff - 601,
                    expires_at=cutoff - 1,
                )
                insert(
                    c,
                    "notifications",
                    id=str(i),
                    user_id="u",
                    type="update",
                    message="Done.",
                    link="/",
                    dedupe_key=str(i),
                    read_at=cutoff - 1,
                    created_at=cutoff - 5,
                )
            insert(c, "nonces", agent_id="a", nonce="recent", ts=stale)
            insert(c, "sessions", token_hash="new", user_id="u", created_at=NOW, expires_at=NOW + 1, last_seen=NOW)
            insert(
                c,
                "approvals",
                id="recent",
                user_id="u",
                job_id="j",
                agent_id="a",
                app="calendar",
                action="busy_times",
                kind="read",
                parameters="{}",
                parameters_hash="",
                status="denied",
                created_at=cutoff - 600,
                expires_at=cutoff,
            )
            for note, seen in (("unread", None), ("recent", cutoff)):
                insert(
                    c,
                    "notifications",
                    id=note,
                    user_id="u",
                    type="update",
                    message="Done.",
                    link="/",
                    dedupe_key=note,
                    created_at=cutoff - 100,
                    read_at=seen,
                )
        for remaining in (1, 0):
            tidy(ctx)
            with db.tx() as c:
                assert c.execute("SELECT count(*) FROM sessions").fetchone()[0] == remaining + 1
                assert c.execute("SELECT count(*) FROM nonces").fetchone()[0] == remaining + 1
                assert c.execute("SELECT count(*) FROM approvals").fetchone()[0] == remaining + 1
                assert c.execute("SELECT count(*) FROM notifications").fetchone()[0] == remaining + 2
        with db.tx() as c:
            assert c.execute("SELECT token_hash FROM sessions").fetchone()[0] == "new"
            assert c.execute("SELECT nonce FROM nonces").fetchone()[0] == "recent"
            assert c.execute("SELECT id FROM approvals").fetchone()[0] == "recent"
            assert {r[0] for r in c.execute("SELECT id FROM notifications")} == {"unread", "recent"}


def test_online_backup_includes_committed_wal_and_refuses_overwrite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source, target = tmp_path / "source.db", tmp_path / "backup.db"
    monkeypatch.setenv("VOUCH_DB", str(source))
    assert cli.main(["backup", str(target)]) == 1
    assert not source.exists() and not target.exists()
    with closing(Database(str(source))) as db:
        with db.tx() as c:
            _seed(c)
            events.record(c, NOW, "first", "u", "j")
        with db.tx() as c:
            events.record(c, NOW, "uncommitted", "u", "j")
            assert cli.main(["backup", str(target)]) == 0
        assert stat.S_IMODE(target.stat().st_mode) == 0o600
        saved = target.read_bytes()
        assert cli.main(["backup", str(target)]) == 1
        assert "already exist" in capsys.readouterr().out
        assert target.read_bytes() == saved
        assert cli.main(["backup", str(source)]) == 1
    with closing(Database(str(target))) as db, db.tx() as c:
        assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert c.execute("PRAGMA foreign_key_check").fetchall() == []
        assert [r[0] for r in c.execute("SELECT type FROM events")] == ["first"]
        assert events.chain_is_intact(c)
