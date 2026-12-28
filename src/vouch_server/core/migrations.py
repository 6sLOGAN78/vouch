"""Forward-only SQLite migrations. Version zero includes databases made before versioning."""

from __future__ import annotations

import json
import re
import sqlite3

from vouch_server.core.settings import BadSetup

_TABLES = {
    "users": """
        id TEXT PRIMARY KEY NOT NULL, email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL DEFAULT '',
        role TEXT NOT NULL DEFAULT 'user' CHECK(role IN ('user','admin')),
        verified INTEGER NOT NULL DEFAULT 0 CHECK(verified IN (0,1)), created_at REAL NOT NULL""",
    "sessions": """
        token_hash TEXT PRIMARY KEY NOT NULL, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        created_at REAL NOT NULL, expires_at REAL NOT NULL, last_seen REAL NOT NULL""",
    "owners": """
        id TEXT PRIMARY KEY NOT NULL, name TEXT NOT NULL UNIQUE, name_skeleton TEXT NOT NULL UNIQUE,
        user_id TEXT REFERENCES users(id) ON DELETE RESTRICT, token_hash TEXT NOT NULL,
        verified INTEGER NOT NULL DEFAULT 0 CHECK(verified IN (0,1)),
        status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','suspended')), created_at REAL NOT NULL""",
    "agents": """
        id TEXT PRIMARY KEY NOT NULL, owner_id TEXT NOT NULL REFERENCES owners(id) ON DELETE RESTRICT,
        name TEXT NOT NULL UNIQUE, kind TEXT NOT NULL CHECK(kind IN ('single','swarm')),
        hosting TEXT NOT NULL CHECK(hosting IN ('self','external','vouch')), description TEXT NOT NULL DEFAULT '',
        model TEXT NOT NULL DEFAULT '', instructions TEXT NOT NULL DEFAULT '',
        members TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(members)),
        public_key TEXT NOT NULL, permissions TEXT NOT NULL CHECK(json_valid(permissions)),
        max_jobs INTEGER NOT NULL DEFAULT 3 CHECK(max_jobs > 0),
        good_at TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(good_at)),
        status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','stopped','suspended')),
        stop_reason TEXT NOT NULL DEFAULT '', last_seen REAL NOT NULL DEFAULT 0, created_at REAL NOT NULL""",
    "skills": """
        agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE CASCADE, skill TEXT NOT NULL,
        good REAL NOT NULL, bad REAL NOT NULL, level INTEGER NOT NULL DEFAULT 0 CHECK(level IN (0,1)),
        clean_tests INTEGER NOT NULL DEFAULT 0, timeouts INTEGER NOT NULL DEFAULT 0,
        jobs_done INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (agent_id, skill)""",
    "trust_gains": """
        requester_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        agent_id TEXT NOT NULL, skill TEXT NOT NULL, day TEXT NOT NULL,
        PRIMARY KEY (requester_id, agent_id, skill, day),
        FOREIGN KEY (agent_id, skill) REFERENCES skills(agent_id, skill) ON DELETE CASCADE""",
    "jobs": """
        id TEXT PRIMARY KEY NOT NULL, type TEXT NOT NULL CHECK(type IN ('trip','task')),
        requester_id TEXT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
        input TEXT NOT NULL CHECK(json_valid(input)), plan TEXT CHECK(plan IS NULL OR json_valid(plan)),
        previous_plan TEXT CHECK(previous_plan IS NULL OR json_valid(previous_plan)),
        revision INTEGER NOT NULL DEFAULT 0, problems TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(problems)),
        rules TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(rules)),
        is_test INTEGER NOT NULL DEFAULT 0 CHECK(is_test IN (0,1)),
        challenge TEXT CHECK(challenge IS NULL OR json_valid(challenge)),
        parent_id TEXT REFERENCES jobs(id) ON DELETE RESTRICT, replacements INTEGER NOT NULL DEFAULT 0,
        state TEXT NOT NULL CHECK(state IN ('CREATED','MATCHING','WORKING','CHECKING','AWAITING_HUMAN',
                                              'ACCEPTED','REJECTED','STOPPED','FAILED','DONE')),
        note TEXT NOT NULL DEFAULT '', certificate TEXT CHECK(certificate IS NULL OR json_valid(certificate)),
        created_at REAL NOT NULL, updated_at REAL NOT NULL""",
    "assignments": """
        id TEXT PRIMARY KEY NOT NULL, job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
        revision INTEGER NOT NULL, agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE RESTRICT,
        role TEXT NOT NULL CHECK(role IN ('maker','breaker','judge')), skill TEXT NOT NULL,
        permissions TEXT NOT NULL CHECK(json_valid(permissions)), payload TEXT NOT NULL CHECK(json_valid(payload)),
        status TEXT NOT NULL CHECK(status IN ('waiting','working','done','stopped','timed_out','replaced')),
        reason TEXT NOT NULL, candidates TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(candidates)),
        submission TEXT CHECK(submission IS NULL OR json_valid(submission)),
        score TEXT CHECK(score IS NULL OR json_valid(score)),
        created_at REAL NOT NULL, claimed_at REAL, expires_at REAL NOT NULL, scored_at REAL,
        FOREIGN KEY (agent_id, skill) REFERENCES skills(agent_id, skill) ON DELETE RESTRICT""",
    # Cards are dealt just before the assignment is inserted in the same transaction.
    "checks": """
        assignment_id TEXT NOT NULL REFERENCES assignments(id) ON DELETE CASCADE DEFERRABLE INITIALLY DEFERRED,
        card_id TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('plant','control','real')),
        truth TEXT NOT NULL CHECK(json_valid(truth)), PRIMARY KEY (assignment_id, card_id)""",
    "nonces": """
        agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE CASCADE, nonce TEXT NOT NULL, ts REAL NOT NULL,
        PRIMARY KEY (agent_id, nonce)""",
    "events": """
        seq INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, type TEXT NOT NULL, actor TEXT NOT NULL,
        job_id TEXT REFERENCES jobs(id) ON DELETE RESTRICT, data TEXT NOT NULL CHECK(json_valid(data)),
        prev_hash TEXT NOT NULL, hash TEXT NOT NULL""",
    "connections": """
        id TEXT PRIMARY KEY NOT NULL, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, app TEXT NOT NULL,
        mode TEXT NOT NULL CHECK(mode IN ('sandbox','live')), scopes TEXT NOT NULL CHECK(json_valid(scopes)),
        encrypted_token TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('connected','disconnected')),
        created_at REAL NOT NULL, UNIQUE (user_id, app)""",
    "approvals": """
        id TEXT PRIMARY KEY NOT NULL, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
        agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE RESTRICT,
        app TEXT NOT NULL, action TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('read','change')),
        parameters TEXT NOT NULL CHECK(json_valid(parameters)), parameters_hash TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('pending','allowed','denied','expired','used','revoked')),
        created_at REAL NOT NULL, expires_at REAL NOT NULL, used_at REAL,
        result TEXT CHECK(result IS NULL OR json_valid(result))""",
    "notifications": """
        id TEXT PRIMARY KEY NOT NULL, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        type TEXT NOT NULL, needs_you INTEGER NOT NULL DEFAULT 0 CHECK(needs_you IN (0,1)),
        message TEXT NOT NULL, link TEXT NOT NULL, dedupe_key TEXT NOT NULL, created_at REAL NOT NULL, read_at REAL,
        UNIQUE (user_id, dedupe_key)""",
    "model_calls": """
        id TEXT PRIMARY KEY NOT NULL, job_id TEXT REFERENCES jobs(id) ON DELETE SET NULL,
        agent_id TEXT REFERENCES agents(id) ON DELETE SET NULL, model TEXT NOT NULL,
        tokens_in INTEGER NOT NULL, tokens_out INTEGER NOT NULL, cost REAL NOT NULL, duration REAL NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('ok','failed','success','recorded','live','timeout','unavailable',
            'circuit_open','refused','invalid_reply','invalid_request','daily_limit','job_limit','storage',
            'unsafe_recording','missing_recording','stopped')), ts REAL NOT NULL""",
    "flags": "name TEXT PRIMARY KEY NOT NULL, value TEXT NOT NULL CHECK(value IN ('0','1'))",
}

_INDEXES = (
    "admins ON users(role) WHERE role='admin'",
    "sessions_by_user ON sessions(user_id)",
    "sessions_by_expiry ON sessions(expires_at)",
    "sessions_by_activity ON sessions(last_seen)",
    "owners_by_user ON owners(user_id)",
    "owners_by_token ON owners(token_hash)",
    "agents_by_owner ON agents(owner_id)",
    "skills_by_name ON skills(skill,agent_id)",
    "skills_by_level ON skills(level,agent_id,clean_tests,skill)",
    "gains_by_skill ON trust_gains(agent_id,skill)",
    "jobs_by_requester ON jobs(requester_id,created_at)",
    "jobs_by_state ON jobs(state,updated_at,id)",
    "jobs_by_parent ON jobs(parent_id)",
    "assignments_by_agent ON assignments(agent_id,status,expires_at)",
    "assignments_by_job ON assignments(job_id,revision,status,role)",
    "assignments_by_skill ON assignments(agent_id,skill,job_id)",
    "assignments_by_time ON assignments(agent_id,created_at,job_id)",
    "assignments_to_claim ON assignments(agent_id,created_at,expires_at) "
    "WHERE status IN ('waiting','working') AND submission IS NULL",
    "assignments_by_role ON assignments(job_id,role,status,created_at)",
    "assignments_by_expiry ON assignments(expires_at) WHERE status IN ('waiting','working')",
    "events_by_job ON events(job_id,seq)",
    "events_by_agent ON events(json_extract(data,'$.agent_id'),seq)",
    "app_usage ON events(json_extract(data,'$.user_id'),json_extract(data,'$.app'),seq) WHERE type='APP_USED'",
    "nonces_by_time ON nonces(ts)",
    "approvals_by_user ON approvals(user_id,created_at)",
    "approvals_by_app ON approvals(user_id,app,action,status)",
    "approvals_by_job ON approvals(job_id,status,expires_at,agent_id)",
    "approvals_by_agent ON approvals(agent_id,job_id,app,action,kind)",
    "approvals_by_expiry ON approvals(expires_at)",
    "notifications_inbox ON notifications(user_id,needs_you,created_at)",
    "notifications_unread ON notifications(user_id) WHERE read_at IS NULL",
    "notifications_by_read ON notifications(read_at) WHERE read_at IS NOT NULL",
    "calls_by_time ON model_calls(ts)",
    "calls_by_job ON model_calls(job_id)",
    "calls_by_agent ON model_calls(agent_id)",
)


def _base(c: sqlite3.Connection) -> None:
    existing = {r[0] for r in c.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
    if "agents" in existing and "good_at" not in {r[1] for r in c.execute("PRAGMA table_info(agents)")}:
        c.execute("ALTER TABLE agents ADD COLUMN good_at TEXT NOT NULL DEFAULT '[]'")

    for name, definition in _TABLES.items():
        if name not in existing:
            c.execute(f"CREATE TABLE {name} ({definition})")
            continue
        c.execute(f"CREATE TABLE new_{name} ({definition})")
        # Old installs may have good_at last. Keep rowids too, since they break ties in job history.
        columns = ",".join(r[1] for r in c.execute(f"PRAGMA table_info(new_{name})"))
        if name != "events":  # seq already is the rowid
            columns = "rowid," + columns
        c.execute(f"INSERT INTO new_{name} ({columns}) SELECT {columns} FROM {name}")  # noqa: S608
        c.execute(f"DROP TABLE {name}")
        c.execute(f"ALTER TABLE new_{name} RENAME TO {name}")
    for index in _INDEXES:
        c.execute(f"CREATE INDEX {index}")


def _feed(c: sqlite3.Connection) -> None:
    c.execute("""
        CREATE TABLE posts (
            id TEXT PRIMARY KEY NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('work','milestone')),
            agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE CASCADE, skill TEXT NOT NULL,
            job_id TEXT REFERENCES jobs(id) ON DELETE CASCADE, milestone TEXT CHECK(milestone IN ('trusted','80','90')),
            role TEXT CHECK(role IN ('maker','breaker','judge')),
            field TEXT CHECK(field IN ('legal','security','finance','research','compliance','support',
                                         'planning','general','travel')),
            text TEXT CHECK(length(text) BETWEEN 1 AND 280), created_at REAL NOT NULL,
            facts TEXT CHECK(facts IS NULL OR json_valid(facts)),
            FOREIGN KEY (agent_id,skill) REFERENCES skills(agent_id,skill) ON DELETE CASCADE,
            UNIQUE (agent_id,job_id), UNIQUE (agent_id,skill,milestone),
            CHECK ((kind='work' AND job_id IS NOT NULL AND milestone IS NULL AND role IS NOT NULL AND field IS NOT NULL
                    AND (text IS NULL) = (facts IS NULL))
                OR (kind='milestone' AND job_id IS NULL AND milestone IS NOT NULL AND role IS NULL
                    AND field IS NULL AND facts IS NULL)))""")
    c.execute("""
        CREATE TABLE post_claps (
            post_id TEXT NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, PRIMARY KEY (post_id,user_id))""")
    c.execute("""
        CREATE TABLE follows (
            agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, PRIMARY KEY (agent_id,user_id))""")
    c.execute("CREATE INDEX posts_by_time ON posts(created_at,id) WHERE text IS NOT NULL")
    c.execute("CREATE INDEX posts_by_agent ON posts(agent_id,created_at,id) WHERE text IS NOT NULL")
    c.execute("CREATE INDEX posts_by_job ON posts(job_id)")
    c.execute("CREATE INDEX claps_by_user ON post_claps(user_id)")
    c.execute("CREATE INDEX follows_by_user ON follows(user_id,agent_id)")

    from vouch_server.social.feed import milestones

    for ts, data in c.execute("SELECT ts,data FROM events WHERE type='trust_changed' ORDER BY seq"):
        milestones(c, ts, json.loads(data))


def _traces(c: sqlite3.Connection) -> None:
    # SQLite needs a rebuild to widen the role check. Preserve rowids and all indexes.
    definition = _TABLES["assignments"].replace("'breaker','judge'", "'breaker','judge','helper'")
    # Helpers cannot publish work updates or count as an accepted maker/checker.
    definition = definition.replace("'done','stopped'", "'done','helped','stopped'")
    c.execute(f"CREATE TABLE new_assignments ({definition})")
    columns = ",".join(r[1] for r in c.execute("PRAGMA table_info(new_assignments)"))
    c.execute(f"INSERT INTO new_assignments(rowid,{columns}) SELECT rowid,{columns} FROM assignments")  # noqa: S608
    c.execute("DROP TABLE assignments")
    c.execute("ALTER TABLE new_assignments RENAME TO assignments")
    for index in _INDEXES:
        if " ON assignments(" in index:
            c.execute(f"CREATE INDEX {index}")
    c.execute("ALTER TABLE assignments ADD COLUMN ended_at REAL")
    c.execute("ALTER TABLE assignments ADD COLUMN hired_by TEXT REFERENCES assignments(id) ON DELETE CASCADE")
    c.execute("ALTER TABLE assignments ADD COLUMN trace TEXT CHECK(trace IS NULL OR json_valid(trace))")
    c.execute(
        "ALTER TABLE assignments ADD COLUMN rule_results TEXT CHECK(rule_results IS NULL OR json_valid(rule_results))"
    )


def _social(c: sqlite3.Connection) -> None:
    c.execute("""
        CREATE TABLE skill_packs (
            id TEXT PRIMARY KEY NOT NULL, slug TEXT NOT NULL UNIQUE, name TEXT NOT NULL, summary TEXT NOT NULL,
            body TEXT NOT NULL CHECK(length(body) BETWEEN 1 AND 6000), field TEXT NOT NULL,
            source_name TEXT NOT NULL, source_url TEXT, licence TEXT NOT NULL,
            added_by TEXT REFERENCES users(id), created_at REAL NOT NULL)""")
    c.execute("""
        CREATE TABLE agent_skill_packs (
            agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
            pack_id TEXT NOT NULL REFERENCES skill_packs(id) ON DELETE CASCADE,
            built_in INTEGER NOT NULL DEFAULT 0 CHECK(built_in IN (0,1)), PRIMARY KEY(agent_id,pack_id))""")
    c.execute("CREATE INDEX packs_by_pack ON agent_skill_packs(pack_id)")
    c.execute("ALTER TABLE agents ADD COLUMN title TEXT CHECK(length(title) BETWEEN 2 AND 40)")
    c.execute("ALTER TABLE agents ADD COLUMN avatar TEXT CHECK(avatar IS NULL OR json_valid(avatar))")
    c.execute("ALTER TABLE users ADD COLUMN name TEXT CHECK(length(name) BETWEEN 2 AND 40)")
    c.execute("""
        CREATE TABLE new_posts (
            id TEXT PRIMARY KEY NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('work','milestone','person')),
            agent_id TEXT REFERENCES agents(id) ON DELETE CASCADE, skill TEXT,
            job_id TEXT REFERENCES jobs(id) ON DELETE CASCADE, milestone TEXT CHECK(milestone IN ('trusted','80','90')),
            role TEXT CHECK(role IN ('maker','breaker','judge')),
            field TEXT CHECK(field IN ('legal','security','finance','research','compliance','support',
                                         'planning','general','travel')),
            text TEXT CHECK(length(text) BETWEEN 1 AND
                CASE WHEN kind='person' THEN 500 ELSE 280 END), created_at REAL NOT NULL,
            facts TEXT CHECK(facts IS NULL OR json_valid(facts)),
            user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
            CHECK ((kind='person')=(user_id IS NOT NULL) AND (kind='person')=(agent_id IS NULL)
                   AND (kind='person')=(skill IS NULL)),
            FOREIGN KEY (agent_id,skill) REFERENCES skills(agent_id,skill) ON DELETE CASCADE,
            UNIQUE (agent_id,job_id), UNIQUE (agent_id,skill,milestone),
            CHECK ((kind='person' AND role IS NULL AND milestone IS NULL AND (job_id IS NULL)=(field IS NULL)
                    AND (facts IS NOT NULL)=(job_id IS NOT NULL AND text IS NOT NULL))
                OR (kind='work' AND job_id IS NOT NULL AND milestone IS NULL AND role IS NOT NULL AND field IS NOT NULL
                    AND (text IS NULL) = (facts IS NULL))
                OR (kind='milestone' AND job_id IS NULL AND milestone IS NOT NULL AND role IS NULL
                    AND field IS NULL AND facts IS NULL)))""")
    c.execute("INSERT INTO new_posts SELECT *, NULL FROM posts")
    c.execute("DROP TABLE posts")
    c.execute("ALTER TABLE new_posts RENAME TO posts")
    c.execute("CREATE INDEX posts_by_time ON posts(created_at,id) WHERE text IS NOT NULL")
    c.execute("CREATE INDEX posts_by_agent ON posts(agent_id,created_at,id) WHERE text IS NOT NULL")
    c.execute("CREATE INDEX posts_by_job ON posts(job_id)")
    c.execute("CREATE INDEX posts_by_user ON posts(user_id,created_at)")
    c.execute("""
        CREATE TABLE comments (
            id TEXT PRIMARY KEY NOT NULL, post_id TEXT NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            text TEXT CHECK(length(text) BETWEEN 1 AND 500), created_at REAL NOT NULL)""")
    c.execute("CREATE INDEX comments_by_post ON comments(post_id,created_at,id) WHERE text IS NOT NULL")
    c.execute("CREATE INDEX comment_thread ON comments(post_id)")
    c.execute("CREATE INDEX comments_by_user ON comments(user_id,created_at)")
    # Queue keys only. A delayed delivery must never resurrect deleted text.
    c.execute("""CREATE TABLE outbox (
        seq INTEGER PRIMARY KEY AUTOINCREMENT, item TEXT NOT NULL, id TEXT NOT NULL)""")
    for table, item in (("posts", "post"), ("comments", "comment")):
        for operation in ("INSERT", "UPDATE OF text"):
            event = operation.split()[0]
            c.execute(f"""CREATE TRIGGER queue_{table}_{event} AFTER {operation} ON {table}
                BEGIN INSERT INTO outbox(item,id) VALUES ('{item}',NEW.id); END""")  # noqa: S608
    c.execute("INSERT INTO outbox(item,id) SELECT 'post',id FROM posts WHERE text IS NOT NULL")


def _more_fields(c: sqlite3.Connection) -> None:
    """Six more fields of work. Dropping a table also drops its indexes and triggers, so they are made again."""
    listed = "SELECT sql FROM sqlite_master WHERE tbl_name='posts' AND sql IS NOT NULL AND type"
    table = c.execute(f"{listed}='table'").fetchone()[0]
    rest = [r[0] for r in c.execute(f"{listed} IN ('index','trigger')")]
    wider = "'engineering','data','clinical','deals','privacy','patents','general','travel'"
    c.execute(re.sub(r'^CREATE TABLE "?posts"?', "CREATE TABLE new_posts", table).replace("'general','travel'", wider))
    c.execute("INSERT INTO new_posts SELECT * FROM posts")
    c.execute("DROP TABLE posts")
    c.execute("ALTER TABLE new_posts RENAME TO posts")
    for sql in rest:
        c.execute(sql)


def _google(c: sqlite3.Connection) -> None:
    c.execute("""CREATE TABLE google_flows (
        state_hash TEXT PRIMARY KEY NOT NULL, verifier_hash TEXT NOT NULL,
        nonce_hash TEXT NOT NULL, expires_at REAL NOT NULL)""")
    c.execute("CREATE INDEX google_expiry ON google_flows(expires_at)")
    c.execute("""CREATE TABLE google_accounts (
        subject_hash TEXT PRIMARY KEY NOT NULL, user_id TEXT NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE)""")


def _guest_limits(c: sqlite3.Connection) -> None:
    c.execute("""CREATE TABLE guest_sources (
        user_id TEXT PRIMARY KEY NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        source_hash TEXT NOT NULL)""")
    c.execute("CREATE INDEX guest_sources_by_source ON guest_sources(source_hash)")


def _memory(c: sqlite3.Connection) -> None:
    c.execute("""CREATE TABLE memory_episodes (
        id TEXT PRIMARY KEY NOT NULL,
        agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
        job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
        assignment_id TEXT REFERENCES assignments(id) ON DELETE SET NULL,
        role TEXT NOT NULL CHECK(role IN ('maker','breaker','judge')),
        field TEXT NOT NULL,
        outcome TEXT NOT NULL CHECK(outcome IN ('ACCEPTED','REJECTED','DONE','STOPPED','FAILED')),
        mistakes TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(mistakes)),
        trust_before INTEGER,
        trust_after INTEGER,
        summary TEXT NOT NULL CHECK(length(summary) BETWEEN 1 AND 500),
        source_step TEXT NOT NULL DEFAULT 'decision',
        occurred_at REAL NOT NULL,
        consolidated_at REAL,
        retired_at REAL,
        UNIQUE (agent_id, job_id))""")
    c.execute("CREATE INDEX memory_episodes_by_agent ON memory_episodes(agent_id, occurred_at DESC)")
    c.execute(
        "CREATE INDEX memory_episodes_pending ON memory_episodes(agent_id, occurred_at) "
        "WHERE consolidated_at IS NULL AND retired_at IS NULL"
    )
    c.execute("""CREATE TABLE memory_items (
        id TEXT PRIMARY KEY NOT NULL,
        agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
        scope TEXT NOT NULL CHECK(scope IN ('agent','person')),
        user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
        fact_key TEXT NOT NULL,
        field TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT '' CHECK(role IN ('','maker','breaker','judge')),
        code TEXT NOT NULL DEFAULT '',
        outcome TEXT NOT NULL DEFAULT '' CHECK(outcome IN ('','ACCEPTED','REJECTED','DONE','STOPPED','FAILED')),
        summary TEXT NOT NULL CHECK(length(summary) BETWEEN 1 AND 600),
        keywords TEXT NOT NULL DEFAULT '',
        confidence REAL NOT NULL DEFAULT 1.0 CHECK(confidence >= 0.0 AND confidence <= 1.0),
        evidence_count INTEGER NOT NULL DEFAULT 1 CHECK(evidence_count >= 1),
        source_job_id TEXT REFERENCES jobs(id) ON DELETE SET NULL,
        source_episode_id TEXT REFERENCES memory_episodes(id) ON DELETE SET NULL,
        source_step TEXT NOT NULL DEFAULT 'consolidation',
        created_at REAL NOT NULL,
        updated_at REAL NOT NULL,
        retired_at REAL,
        retire_reason TEXT NOT NULL DEFAULT '',
        superseded_by TEXT REFERENCES memory_items(id) ON DELETE SET NULL,
        CHECK ((scope='person') = (user_id IS NOT NULL)))""")
    c.execute("CREATE INDEX memory_items_by_agent ON memory_items(agent_id, scope, retired_at, updated_at DESC)")
    c.execute("CREATE INDEX memory_items_by_user ON memory_items(user_id, agent_id) WHERE user_id IS NOT NULL")
    c.execute("CREATE INDEX memory_items_by_key ON memory_items(agent_id, scope, fact_key) WHERE retired_at IS NULL")
    c.execute("""CREATE VIRTUAL TABLE memory_items_fts USING fts5(
        summary, keywords, field, code,
        content='memory_items', content_rowid='rowid',
        tokenize='unicode61 remove_diacritics 2')""")
    c.execute("""CREATE TRIGGER memory_items_ai AFTER INSERT ON memory_items BEGIN
        INSERT INTO memory_items_fts(rowid, summary, keywords, field, code)
        VALUES (new.rowid, new.summary, new.keywords, new.field, new.code);
    END""")
    c.execute("""CREATE TRIGGER memory_items_ad AFTER DELETE ON memory_items BEGIN
        INSERT INTO memory_items_fts(memory_items_fts, rowid, summary, keywords, field, code)
        VALUES ('delete', old.rowid, old.summary, old.keywords, old.field, old.code);
    END""")
    c.execute("""CREATE TRIGGER memory_items_au AFTER UPDATE OF summary, keywords, field, code ON memory_items BEGIN
        INSERT INTO memory_items_fts(memory_items_fts, rowid, summary, keywords, field, code)
        VALUES ('delete', old.rowid, old.summary, old.keywords, old.field, old.code);
        INSERT INTO memory_items_fts(rowid, summary, keywords, field, code)
        VALUES (new.rowid, new.summary, new.keywords, new.field, new.code);
    END""")
    c.execute("""CREATE TABLE memory_recalls (
        id TEXT PRIMARY KEY NOT NULL,
        agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
        assignment_id TEXT REFERENCES assignments(id) ON DELETE SET NULL,
        job_id TEXT REFERENCES jobs(id) ON DELETE CASCADE,
        user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
        role TEXT NOT NULL CHECK(role IN ('maker','breaker','judge')),
        field TEXT NOT NULL,
        needed INTEGER NOT NULL CHECK(needed IN (0,1)),
        gate_reason TEXT NOT NULL,
        keywords TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(keywords)),
        matched_skill TEXT,
        recalled TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(recalled)),
        created_at REAL NOT NULL)""")
    c.execute("CREATE INDEX memory_recalls_by_agent ON memory_recalls(agent_id, created_at DESC)")


def _vouch_trusted(c: sqlite3.Connection) -> None:
    """Prepared sandbox actions, append-only credit ledger, plans, test checkout and scheduled tasks."""
    c.execute("""CREATE TABLE prepared_actions (
        id TEXT PRIMARY KEY NOT NULL,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
        agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE RESTRICT,
        app TEXT NOT NULL,
        action TEXT NOT NULL,
        kind TEXT NOT NULL CHECK(kind IN ('food_order','table','stay','cab','calendar')),
        title TEXT NOT NULL,
        why TEXT NOT NULL,
        items TEXT NOT NULL CHECK(json_valid(items)),
        subtotal_inr INTEGER NOT NULL DEFAULT 0 CHECK(subtotal_inr >= 0),
        fees_inr INTEGER NOT NULL DEFAULT 0 CHECK(fees_inr >= 0),
        total_inr INTEGER NOT NULL DEFAULT 0 CHECK(total_inr >= 0),
        address TEXT NOT NULL DEFAULT '',
        shared_data TEXT NOT NULL CHECK(json_valid(shared_data)),
        parameters TEXT NOT NULL CHECK(json_valid(parameters)),
        snapshot_hash TEXT NOT NULL,
        checks TEXT NOT NULL CHECK(json_valid(checks)),
        state TEXT NOT NULL CHECK(state IN ('prepared','approved','placed','cancelled','expired')),
        receipt TEXT CHECK(receipt IS NULL OR json_valid(receipt)),
        created_at REAL NOT NULL,
        expires_at REAL NOT NULL,
        approved_at REAL,
        placed_at REAL,
        cancelled_at REAL)""")
    c.execute("CREATE INDEX prepared_by_user ON prepared_actions(user_id,created_at)")
    c.execute("CREATE INDEX prepared_by_job ON prepared_actions(job_id,state)")
    c.execute("CREATE INDEX prepared_by_expiry ON prepared_actions(expires_at) WHERE state='prepared'")

    c.execute("""CREATE TABLE billing_accounts (
        user_id TEXT PRIMARY KEY NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        plan TEXT NOT NULL DEFAULT 'free' CHECK(plan IN ('free','pro')),
        status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','trialing','cancelled')),
        stripe_customer_id TEXT NOT NULL DEFAULT '',
        stripe_subscription_id TEXT NOT NULL DEFAULT '',
        cancel_at_period_end INTEGER NOT NULL DEFAULT 0 CHECK(cancel_at_period_end IN (0,1)),
        period_start REAL,
        period_end REAL,
        updated_at REAL NOT NULL)""")
    c.execute(
        "CREATE INDEX billing_by_sub ON billing_accounts(stripe_subscription_id) WHERE stripe_subscription_id != ''"
    )

    c.execute("""CREATE TABLE credit_ledger (
        seq INTEGER PRIMARY KEY AUTOINCREMENT,
        id TEXT NOT NULL UNIQUE,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        kind TEXT NOT NULL CHECK(kind IN
            ('trial_grant','plan_grant','pack_purchase','hold','charge','release','adjustment')),
        delta INTEGER NOT NULL,
        amount INTEGER NOT NULL CHECK(amount >= 0),
        job_id TEXT REFERENCES jobs(id) ON DELETE RESTRICT,
        reference_id TEXT NOT NULL,
        reason TEXT NOT NULL,
        created_at REAL NOT NULL,
        UNIQUE (user_id,kind,reference_id))""")
    c.execute("CREATE INDEX ledger_by_user ON credit_ledger(user_id,seq)")
    c.execute("CREATE INDEX ledger_by_job ON credit_ledger(job_id,kind) WHERE job_id IS NOT NULL")
    c.execute("""CREATE TRIGGER credit_ledger_no_update BEFORE UPDATE ON credit_ledger
        BEGIN SELECT RAISE(ABORT, 'credit_ledger is append-only'); END""")
    c.execute("""CREATE TRIGGER credit_ledger_no_delete BEFORE DELETE ON credit_ledger
        BEGIN SELECT RAISE(ABORT, 'credit_ledger is append-only'); END""")

    c.execute("""CREATE TABLE checkout_sessions (
        id TEXT PRIMARY KEY NOT NULL,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        product TEXT NOT NULL CHECK(product IN ('pro_monthly','credits_50')),
        mode TEXT NOT NULL CHECK(mode IN ('stripe_test','builtin_test')),
        stripe_session_id TEXT NOT NULL DEFAULT '',
        amount_usd_cents INTEGER NOT NULL CHECK(amount_usd_cents > 0),
        status TEXT NOT NULL CHECK(status IN ('open','completed','cancelled','expired')),
        created_at REAL NOT NULL,
        completed_at REAL)""")
    c.execute("CREATE INDEX checkouts_by_user ON checkout_sessions(user_id,created_at)")
    c.execute("CREATE INDEX checkouts_by_stripe ON checkout_sessions(stripe_session_id) WHERE stripe_session_id != ''")

    c.execute("""CREATE TABLE stripe_events (
        event_id TEXT PRIMARY KEY NOT NULL,
        event_type TEXT NOT NULL,
        received_at REAL NOT NULL)""")

    c.execute("""CREATE TABLE billing_idempotency (
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        idempotency_key TEXT NOT NULL,
        job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE RESTRICT,
        created_at REAL NOT NULL,
        PRIMARY KEY (user_id,idempotency_key))""")

    c.execute("""CREATE TABLE scheduled_tasks (
        id TEXT PRIMARY KEY NOT NULL,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        brief TEXT NOT NULL CHECK(json_valid(brief)),
        tier TEXT NOT NULL DEFAULT 'vouch' CHECK(tier IN ('network','vouch')),
        cadence TEXT NOT NULL CHECK(cadence IN ('once','daily','weekly')),
        next_run_at REAL NOT NULL,
        last_run_at REAL,
        last_job_id TEXT REFERENCES jobs(id) ON DELETE SET NULL,
        status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','paused','cancelled')),
        created_at REAL NOT NULL)""")
    c.execute("CREATE INDEX schedules_by_user ON scheduled_tasks(user_id,created_at)")
    c.execute("CREATE INDEX schedules_due ON scheduled_tasks(next_run_at) WHERE status='active'")


def _account_delete_cascade(c: sqlite3.Connection) -> None:
    """Keep credit_ledger append-only while allowing ON DELETE CASCADE when an account is deleted."""
    c.execute("DROP TRIGGER IF EXISTS credit_ledger_no_delete")
    c.execute("""CREATE TRIGGER credit_ledger_no_delete BEFORE DELETE ON credit_ledger
        WHEN EXISTS (SELECT 1 FROM users WHERE id = OLD.user_id)
        BEGIN SELECT RAISE(ABORT, 'credit_ledger is append-only'); END""")


def _mail(c: sqlite3.Connection) -> None:
    c.execute("""CREATE TABLE mail_preferences (
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        kind TEXT NOT NULL CHECK(kind IN ('job_needs_you','job_finished','weekly_summary')),
        unsubscribe_hash TEXT NOT NULL UNIQUE,
        PRIMARY KEY(user_id,kind))""")
    c.execute("CREATE TABLE mail_bounces (address_hash TEXT PRIMARY KEY NOT NULL)")
    c.execute("""CREATE TABLE mail_outbox (
        id TEXT PRIMARY KEY NOT NULL,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        address_hash TEXT NOT NULL,
        kind TEXT NOT NULL CHECK(kind IN ('confirm','reset','job_needs_you','job_finished','weekly_summary')),
        job_id TEXT REFERENCES jobs(id) ON DELETE CASCADE,
        weekly_count INTEGER,
        dedupe_key TEXT NOT NULL,
        token_hash TEXT UNIQUE,
        created_at REAL NOT NULL,
        expires_at REAL NOT NULL,
        next_attempt REAL NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 0,
        first_attempt REAL,
        status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','sent','failed','cancelled')),
        UNIQUE(user_id,kind,dedupe_key))""")
    c.execute("CREATE INDEX mail_ready ON mail_outbox(next_attempt) WHERE status='pending'")
    c.execute("CREATE INDEX mail_budget ON mail_outbox(user_id,first_attempt)")


def _scheduler(c: sqlite3.Connection) -> None:
    c.execute("CREATE TABLE scheduler_jobs (name TEXT PRIMARY KEY NOT NULL, next_run REAL NOT NULL)")
    c.execute("""CREATE TABLE scheduler_runs (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL REFERENCES scheduler_jobs(name),
        started_at REAL NOT NULL,
        ended_at REAL,
        result TEXT NOT NULL,
        next_run REAL NOT NULL)""")
    c.execute("CREATE INDEX scheduler_history ON scheduler_runs(name,id)")


def _reminders(c: sqlite3.Connection) -> None:
    c.execute("""CREATE TABLE reminders (
        id TEXT PRIMARY KEY NOT NULL,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        job_id TEXT REFERENCES jobs(id) ON DELETE CASCADE,
        text TEXT NOT NULL,
        due_at REAL NOT NULL,
        created_at REAL NOT NULL,
        sent_at REAL)""")
    c.execute("CREATE INDEX reminders_due ON reminders(due_at) WHERE sent_at IS NULL")
    c.execute("CREATE INDEX reminders_by_user ON reminders(user_id,due_at)")
    # SQLite cannot widen a CHECK, so the outbox is rebuilt with one more kind of email.
    c.execute("ALTER TABLE mail_outbox RENAME TO old_outbox")
    c.execute("""CREATE TABLE mail_outbox (
        id TEXT PRIMARY KEY NOT NULL,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        address_hash TEXT NOT NULL,
        kind TEXT NOT NULL
            CHECK(kind IN ('confirm','reset','job_needs_you','job_finished','weekly_summary','reminder')),
        job_id TEXT REFERENCES jobs(id) ON DELETE CASCADE,
        weekly_count INTEGER,
        dedupe_key TEXT NOT NULL,
        token_hash TEXT UNIQUE,
        created_at REAL NOT NULL,
        expires_at REAL NOT NULL,
        next_attempt REAL NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 0,
        first_attempt REAL,
        status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','sent','failed','cancelled')),
        reminder_id TEXT REFERENCES reminders(id) ON DELETE SET NULL,
        UNIQUE(user_id,kind,dedupe_key))""")
    c.execute("INSERT INTO mail_outbox SELECT *,NULL FROM old_outbox")
    c.execute("DROP TABLE old_outbox")
    c.execute("CREATE INDEX mail_ready ON mail_outbox(next_attempt) WHERE status='pending'")
    c.execute("CREATE INDEX mail_budget ON mail_outbox(user_id,first_attempt)")


MIGRATIONS = (
    _base,
    _feed,
    _traces,
    _social,
    _more_fields,
    _google,
    _guest_limits,
    _memory,
    _vouch_trusted,
    _account_delete_cascade,
    _mail,
    _scheduler,
    _reminders,
)


def migrate(c: sqlite3.Connection) -> None:
    # SQLite cannot disable foreign keys inside a transaction. Check the rebuilt tables before committing.
    c.execute("PRAGMA foreign_keys=OFF")
    try:
        while True:
            c.execute("BEGIN IMMEDIATE")
            current = c.execute("PRAGMA user_version").fetchone()[0]
            if current < 0 or current > len(MIGRATIONS):
                raise BadSetup(f"Database version {current} is newer than this server supports ({len(MIGRATIONS)}).")
            if current == len(MIGRATIONS):
                c.commit()
                return
            MIGRATIONS[current](c)
            if c.execute("PRAGMA foreign_key_check").fetchone():
                raise BadSetup("Database migration found a broken reference. Repair the database before starting.")
            c.execute(f"PRAGMA user_version={current + 1}")
            c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        c.execute("PRAGMA foreign_keys=ON")
