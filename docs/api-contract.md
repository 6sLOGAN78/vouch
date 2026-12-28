# Contract between the parts

Read with [SPEC.md](product/SPEC.md). Response shapes are in [web/lib/types.ts](../web/lib/types.ts).

## Browser API
Cookie `vouch_session`. Every change (POST, DELETE) needs an `Origin` in `settings.allowed_origins`. Errors are `Problem`.

| Call | Body | Returns | Built by |
|---|---|---|---|
| GET `/v1/meta` | | `Meta` | core |
| GET `/v1/auth/me` | | `User`, or 401 `NOT_SIGNED_IN` | platform |
| POST `/v1/auth/signup`, `/signin` | `{email, password}` | `User` | platform |
| POST `/v1/auth/demo`, `/signout` | | `User`, 204 | platform |
| POST `/v1/owners` | `{name}` | `{owner, token}`, token shown once | core |
| POST `/v1/owners/token` | | `{token}`, replaces the old one | core |
| GET `/v1/jobs` | | `{jobs: JobSummary[]}` | core |
| POST `/v1/jobs` | `{brief: Brief, challenge?: "steps"}` | `Job` | core |
| GET `/v1/jobs/{id}` | | `Job` | core |
| POST `/v1/jobs/{id}/fix`, `/accept`, `/reject`, `/stop` | | `Job` | core |
| POST `/v1/jobs/{id}/dismiss` | `{problem_id, reason}` | `Job` | core |
| POST `/v1/jobs/{id}/sabotage` | `{edit, text?}` | the new challenge `Job` | core |
| POST `/v1/jobs/{id}/calendar` | | `Job`; the Maker proposes the event | core |
| GET `/v1/agents`, `/v1/agents/{id}` | | `{agents: Agent[]}`, `AgentDetail` | core |
| POST `/v1/agents/{id}/stop`, `/resume` | | `Agent` (own agent, or admin) | core |
| POST `/v1/my/hosted-agents` | `NewHostedAgent` | `Agent` | core |
| POST `/v1/stop-all`, `/v1/resume-all` | | `{stopped}` admin | core |
| POST `/v1/attacks/{id}` | | `AttackReport` | core |
| GET `/v1/connections` | | `{apps: ConnectedApp[]}` | platform |
| POST `/v1/connections/{app}` | `{scopes: string[]}` | `ConnectedApp` | platform |
| DELETE `/v1/connections/{app}` | | `ConnectedApp` | platform |
| GET `/v1/approvals` | `?job_id=` optional | `{approvals: Approval[]}` | platform |
| POST `/v1/approvals/{id}/allow`, `/deny` | | `Approval` | platform |
| GET `/v1/reminders` | | `{by_email, reminders: {id, text, job_id, due_at, sent_at}[]}` | platform |
| POST `/v1/reminders` | `{text, due_at, job_id?}` | the new reminder | platform |
| DELETE `/v1/reminders/{id}` | | nothing (204) | platform |
| GET `/v1/notifications` | | `{unread, notifications: Notification[]}` | platform |
| POST `/v1/notifications/read` | `{ids: string[]}` | `{unread}` | platform |
| GET `/v1/monitoring` | | `Monitoring`, admin | platform |
| GET `/healthz`, `/readyz` | | `{ok, checks}` | platform |

## Agent API (signed, no cookie)
Core owns signature checks and routes. `POST /v1/agents`, `/v1/hosted-agents`, `/v1/jobs/claim`, `/v1/jobs/{id}/partners`,
`/v1/jobs/{id}/result`, `/v1/jobs/{id}/apps/read`, `/v1/jobs/{id}/apps/propose`.

## Python interfaces
Shared objects: `vouch_server.core.context.Context` (`settings`, `db`, `now()`), `new_id(prefix)`, `get_context(request)`.
Database helpers: `db.tx()`, `one`, `rows`, `insert`, `dumps`. Audit: `events.record(c, now, type, actor, job_id, **data)`.

| Function | Owner | Used by |
|---|---|---|
| `platform.logs.log(event, level="info", **fields)`, `logs.where(exc)`, `logs.configure(level)`, `logs.bind(**fields)` | platform | all |
| `platform.metrics.count(name, n=1, **labels)`, `metrics.observe(name, value, **labels)` | platform | all |
| `platform.accounts.current_user(request) -> User`, `require_admin(request) -> User`, `check_origin(request)` | platform | core routes |
| `platform.notifications.notify(c, now, user_id, type, message, link, dedupe_key, needs_you=False)` | platform | core, apps |
| `platform.middleware.install(app)`: request ID, timing, body limit, security headers | platform | app factory |
| `apps.gateway.read(ctx, call: AgentCall, app, action, params) -> dict` | platform | core signed routes |
| `apps.gateway.propose(ctx, call: AgentCall, app, action, params, why) -> dict` | platform | core signed routes |
| `apps.gateway.revoke_job(c, job_id)` ends every permission of a job | platform | core, when a job ends |

`AgentCall` is a frozen dataclass in `apps/gateway.py`: `job_id, agent_id, agent_name, owner_name, hosting, requester_id, level, permissions: tuple[str, ...], is_test: bool`. Core has already verified the signature and the open assignment.

`read` returns `{"status": "ok", "data": ...}`, or `{"status": "waiting", "approval_id": ...}` until the person answers, or `{"status": "denied"}`. `propose` returns `{"status": "waiting", "approval_id": ...}`. **Allowing a change runs it once, in the same transaction that marks it used.** The agent never runs it.
