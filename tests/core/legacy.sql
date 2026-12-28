CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL DEFAULT '',
  role TEXT NOT NULL DEFAULT 'user', verified INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
  created_at REAL NOT NULL, expires_at REAL NOT NULL, last_seen REAL NOT NULL);
CREATE TABLE IF NOT EXISTS owners (
  id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, name_skeleton TEXT NOT NULL UNIQUE,
  user_id TEXT REFERENCES users(id), token_hash TEXT NOT NULL, verified INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'active', created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS agents (
  id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES owners(id), name TEXT NOT NULL UNIQUE,
  kind TEXT NOT NULL, hosting TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
  model TEXT NOT NULL DEFAULT '', instructions TEXT NOT NULL DEFAULT '', members TEXT NOT NULL DEFAULT '{}',
  public_key TEXT NOT NULL, permissions TEXT NOT NULL, max_jobs INTEGER NOT NULL DEFAULT 3,
  good_at TEXT NOT NULL DEFAULT '[]',
  status TEXT NOT NULL DEFAULT 'active', stop_reason TEXT NOT NULL DEFAULT '',
  last_seen REAL NOT NULL DEFAULT 0, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS skills (
  agent_id TEXT NOT NULL REFERENCES agents(id), skill TEXT NOT NULL,
  good REAL NOT NULL, bad REAL NOT NULL, level INTEGER NOT NULL DEFAULT 0,
  clean_tests INTEGER NOT NULL DEFAULT 0, timeouts INTEGER NOT NULL DEFAULT 0,
  jobs_done INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (agent_id, skill));
CREATE TABLE IF NOT EXISTS trust_gains (
  requester_id TEXT NOT NULL, agent_id TEXT NOT NULL, skill TEXT NOT NULL, day TEXT NOT NULL,
  PRIMARY KEY (requester_id, agent_id, skill, day));
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY, type TEXT NOT NULL, requester_id TEXT NOT NULL REFERENCES users(id),
  input TEXT NOT NULL, plan TEXT, previous_plan TEXT, revision INTEGER NOT NULL DEFAULT 0,
  problems TEXT NOT NULL DEFAULT '[]', rules TEXT NOT NULL DEFAULT '[]',
  is_test INTEGER NOT NULL DEFAULT 0, challenge TEXT, parent_id TEXT,
  replacements INTEGER NOT NULL DEFAULT 0, state TEXT NOT NULL, note TEXT NOT NULL DEFAULT '',
  certificate TEXT, created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS assignments (
  id TEXT PRIMARY KEY, job_id TEXT NOT NULL REFERENCES jobs(id), revision INTEGER NOT NULL,
  agent_id TEXT NOT NULL REFERENCES agents(id), role TEXT NOT NULL, skill TEXT NOT NULL,
  permissions TEXT NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL, reason TEXT NOT NULL,
  candidates TEXT NOT NULL DEFAULT '[]', submission TEXT, score TEXT,
  created_at REAL NOT NULL, claimed_at REAL, expires_at REAL NOT NULL, scored_at REAL);
CREATE TABLE IF NOT EXISTS checks (
  assignment_id TEXT NOT NULL, card_id TEXT NOT NULL, kind TEXT NOT NULL, truth TEXT NOT NULL,
  PRIMARY KEY (assignment_id, card_id));
CREATE TABLE IF NOT EXISTS nonces (
  agent_id TEXT NOT NULL, nonce TEXT NOT NULL, ts REAL NOT NULL, PRIMARY KEY (agent_id, nonce));
CREATE TABLE IF NOT EXISTS events (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, type TEXT NOT NULL, actor TEXT NOT NULL,
  job_id TEXT, data TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS connections (
  id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), app TEXT NOT NULL,
  mode TEXT NOT NULL, scopes TEXT NOT NULL, encrypted_token TEXT NOT NULL, status TEXT NOT NULL,
  created_at REAL NOT NULL, UNIQUE (user_id, app));
CREATE TABLE IF NOT EXISTS approvals (
  id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), job_id TEXT NOT NULL,
  agent_id TEXT NOT NULL, app TEXT NOT NULL, action TEXT NOT NULL, kind TEXT NOT NULL,
  parameters TEXT NOT NULL, parameters_hash TEXT NOT NULL, status TEXT NOT NULL,
  created_at REAL NOT NULL, expires_at REAL NOT NULL, used_at REAL, result TEXT);
CREATE TABLE IF NOT EXISTS notifications (
  id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), type TEXT NOT NULL,
  needs_you INTEGER NOT NULL DEFAULT 0, message TEXT NOT NULL, link TEXT NOT NULL,
  dedupe_key TEXT NOT NULL, created_at REAL NOT NULL, read_at REAL, UNIQUE (user_id, dedupe_key));
CREATE TABLE IF NOT EXISTS model_calls (
  id TEXT PRIMARY KEY, job_id TEXT, agent_id TEXT, model TEXT NOT NULL, tokens_in INTEGER NOT NULL,
  tokens_out INTEGER NOT NULL, cost REAL NOT NULL, duration REAL NOT NULL, status TEXT NOT NULL,
  ts REAL NOT NULL);
CREATE TABLE IF NOT EXISTS flags (name TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS jobs_by_requester ON jobs(requester_id, created_at);
CREATE INDEX IF NOT EXISTS assignments_by_agent ON assignments(agent_id, status);
CREATE INDEX IF NOT EXISTS assignments_by_job ON assignments(job_id, revision);
CREATE INDEX IF NOT EXISTS events_by_job ON events(job_id, seq);
