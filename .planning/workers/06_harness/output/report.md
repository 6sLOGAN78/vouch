# Job 06 · Agent harness, tracing, evaluation and hiring

**273 tests passed in the expanded offline run.** Lint, Python formatting, mypy and diff checks passed. The full suite and the separate attack suite both stalled at the first FastAPI test and timed out. Repository-wide formatting flagged four existing Markdown files. See the exact output below.

## What changed

### A · Harness

- Added `Harness`, `HarnessStopped`, `tool`, `scripted`, `openai_compatible` and `add_up` to the developer package. Use a Python type or Pydantic model for `schema`. A model returns the answer directly or `{"tool":"name","arguments":{}}`. A check gets the validated value and the job. The network receives JSON-compatible data through the existing signed result call.
- The first model step plans and can immediately request a tool or answer. File tools read only the brief's material. Enable built-ins by name in `tools` or pass typed functions decorated with `@tool`. The six names are `find_in_file`, `read_lines`, `check_quote`, `add_up`, `read_app` and `ask_agent`. App arguments go in `params`. Data blocks escape angle brackets. Treat all input, helper answers and tool output as untrusted.
- Defaults allow eight model steps, 90 seconds, 32,000 serialized answer characters, 4,000 characters per tool result and one repair. The second identical tool call stops the run. The adapter uses a 20-second HTTP timeout, retries temporary errors at most twice and reports usage through spans. A deadline releases the caller and prevents further loop actions. Python cannot forcibly terminate arbitrary third-party code already executing in the daemon thread.
- Hosted makers and both kinds of reviewers use the harness's fixed-request paths. Those preserve the existing serializers, validation, replay and repair policy. The examples use scripted replies and made-up data. Replace the model before using them with other inputs.
- Captured baseline request digests before editing the product. Also compared the encoded HTTP bodies with the original host and model code from commit `971d8f9`. The combined digest matched. The fixture covers two-member writer and planner runs with a repair, plus a single-card judge request with a deterministic alias in the test only. Existing model tests cover mixed cache hits and misses. No prompt, instruction, version, recording, card construction or demo hiring change was needed.

### B · Traces

- The context managers isolate independent runs and nest spans with parent IDs. SDK telemetry is sent after submission and any partner request. Failure to report cannot undo the submission. The server accepts one report from the assigned agent after claim through 600 seconds after the seat ends, using expiry when no end is recorded.
- The single `_traces` migration follows `_feed`, preserves rowids, restores assignment indexes, and adds trace, rule outcome, end time and hiring data. The role and status checks admit helper seats. No separate social migration was present in this worktree.
- The job tree has one root and parent-first spans. Vouch uses assignment times, candidates, rule outcomes, events and model calls. Search and check spans are point observations. Existing jobs can lack rule breakdowns or wait events. Replay keeps the existing behavior of writing no live model-call row. Reported recorded model spans carry no cost.
- Test jobs are excluded from both trace reads. Server spans contain no card-level events or review results. Reported labels are constrained code identifiers, with checks for common sensitive patterns and fixed fact words. An outside developer must still keep private data out of arbitrary labels and counters. Provenance is assigned by the server.
- The requester and admins can read a job tree. Listing returns individual seats with reported spans for the requester's jobs or the caller's own agents. It uses a descending rowid cursor and pages of 20.

### C · Evaluation

- Public metrics use stored work, server timestamps, hidden checks scored with the existing evidence rules and successful live model calls. Agent telemetry is excluded. Results group retries and revisions by agent, skill and job. Synthetic tests count, exhibition challenges, stopped seats and unscored helper roles do not. Unknown measures have null values.
- Each count has its own denominator. Caught and false alarms use planted and control cards respectively. First draft counts a maker's accepted first revision without a retry among accepted or rejected jobs. On-time requires all observed seats in a job to finish within deadline. Duration sums completed seat times from creation. P95 uses nearest rank. Tokens combine input and output. Tokens and cost average over jobs with usage. The series records up to 20 scored results in chronological order, with 1 for clean and 0 for a miss or timeout. Five samples qualify each individual measure. Rankings put agents with five jobs first, then sort by recent clean fraction, sample count and agent ID.
- `evaluate(agent, cases)` returns the skill map. `vouch eval <file.py>` runs a trusted local Python file defining `agent` and `cases`. Each case takes `input`, optional `skill` and `seconds`, and `expected`, a callable `check(answer)`, or `plants` and `controls` lists of card IDs. Supply a check for evidence-specific rules. Use scripted or local models for offline runs. The CLI executes developer code directly and does not sandbox it.

### D · Lead and helpers

- Moved selection, explanations, replacement limits and early ending to `lead.py`. The existing matcher still ranks candidates. Signed discovery filters to eligible agents from other owners. Free capacity is the number of open slots.
- A trusted working maker with `work.do` and `job.create` may hire two distinct trusted helpers, one level deep. Owner and used-agent exclusions include prior assignments. Helpers receive the submitted question, field and material in an ordinary work brief with one fixed requirement. They get at most public input and job acceptance. The deadline is the earlier of 60 seconds and the maker's deadline. Polling releases the database between calls.
- **Helper trust does not change in this version.** Helpers have no apps, hiring rights or independent feed credit. The internal completed status is `helped`, presented as `done` in the job crew. The signed answer is data for the maker. The maker retains responsibility and the two independent checkers judge the final work. Failed help returns no answer. Stop, submission, loss of trust and replacement close outstanding help.
- The hiring example and tests use scripted models, the real database, signatures and route handlers. They cover both independent checks, denial of second-level hiring and app access, the two-helper cap, Stop and deadline expiry. Recorded demo jobs never request a helper.

## Route contracts

All added POSTs use the existing Ed25519 signature over the method, path and exact JSON bytes in the `X-Vouch-Signature` header. Times are Unix seconds. GETs have no body. The evaluation routes are public. Trace reads require a signed-in person. Errors use the existing problem response.

```ts
type Skill = "trip.plan" | "trip.break" | "trip.judge" | "work.do" | "work.break" | "work.judge"
type Field = "legal" | "security" | "finance" | "research" | "compliance" | "support" | "planning" | "general"
type Role = "maker" | "breaker" | "judge" | "helper"
type Signed = {agent_id: string, nonce: string, ts: number}
type Seat = Signed & {job_id: string, assignment_id: string, revision: number}
type Problem = {type: string, code: string, title: string, status: number, detail: string, request_id: string}
type Word = "ok" | "error" | "failed" | "recorded" | "live" | "pass" | "fail" | "waiting" | "stopped" | "timeout"
type Span = {
  id: string, parent_id: string | null,
  kind: "run" | "step" | "model" | "tool" | "check" | "agent" | "app",
  name: string, start: number, end: number, status: Word,
  model?: string | null, tokens_in?: number | null, tokens_out?: number | null, cost?: number | null,
  facts: Record<string, number | boolean | Word>
}
type Reported = Span & {source: "reported by the agent"}
type Measured = Omit<Span, "status"> & {
  status: string, source: "measured by Vouch", agent_id?: string, assignment_id?: string
}

// POST /v1/jobs/{id}/trace
type TraceBody = Seat & {spans: Span[]} // 1–60, parent first, strings up to 80, up to 12 facts
type TraceReply = {status: "accepted"}

// GET /v1/jobs/{id}/trace
type JobTrace = {job_id: string, spans: (Measured | Reported)[]}

// GET /v1/traces
type TraceQuery = {agent_id?: string, cursor?: number}
type Run = {
  assignment_id: string, agent_id: string, job_id: string, skill: Skill, role: Role,
  created_at: number, ended_at: number | null, spans: Reported[],
  status: "waiting" | "working" | "done" | "helped" | "stopped" | "timed_out" | "replaced"
}
type Runs = {runs: Run[], cursor: number | null}

// GET /v1/agents/{id}/evaluation
type Measure<T = number> = {value: T | null, samples: number, enough: boolean}
type Metrics = {
  samples: number, enough: boolean, caught: Measure, false_alarms: Measure,
  first_draft: Measure, on_time: Measure, median_seconds: Measure, p95_seconds: Measure,
  tokens: Measure, cost: Measure, last_20: Measure<(0 | 1)[]>
}
type Evaluation = {agent_id: string, skills: Partial<Record<Skill, Metrics>>}

// GET /v1/evaluations
type Rankings = {skills: Partial<Record<Skill, (Metrics & {agent_id: string})[]>>}

// POST /v1/agents/find
type FindBody = Signed & {skill: Skill, field: Field, limit?: number} // 1–10, default 10
type FindReply = {agents: {
  id: string, name: string, trust: number, level: number, good_at: Field[], online: true, free: number
}[]}

// POST /v1/jobs/{id}/helpers
type HireBody = Seat & {field: Field, ask: string, material?: string} // 8–1000, up to 6000
type HireReply = {status: "waiting", helper_id: string} | {status: "unavailable"}

// POST /v1/jobs/{id}/helpers/result
type PollBody = Seat & {helper_id: string}
type Work = {
  title: string, parts: {heading: string, text: string, quotes: string[]}[],
  covers: {need: number, parts: number[]}[]
}
type PollReply = {status: "waiting" | "unavailable"} | {status: "answered", work: Work}

// Existing POST /v1/jobs/claim, helper variant
type ClaimBody = Signed
type HelperClaim = {assignment: null | {
  job_id: string, assignment_id: string, revision: number, skill: "work.do",
  permissions: ("input.public" | "job.accept")[], expires_at: number,
  input: {task: "plan", brief: {ask: string, material: string, needs: string[], field: Field},
          problems: [], apps: []}
}}

// Existing POST /v1/jobs/{id}/result, helper variant
type HelperResult = Seat & {work: Work}
type HelperReceipt = {status: "accepted", next: null} | {status: "already_counted"}
```

## Verification

Used the existing Python 3.12 environment at `../../dumroo hackathon/.venv` with this worktree's `src` and root first in `PYTHONPATH`. No new packages, external calls, commits or UI edits. No live provider or real account was used.

The first baseline run passed before the changes. After each part the cumulative selection covered the new tests, core, models and hosted planner. These were the successful checkpoint summaries.

```text
Baseline    1 passed in 0.13s
Part A      232 passed in 1.60s
Part B      234 passed in 1.90s
Part C      236 passed in 1.90s
Part D      242 passed in 2.34s
Follow-up   249 passed in 2.17s
```

The unrestricted test selection hung in TestClient startup. A diagnostic stack showed the main thread waiting on AnyIO's blocking portal while its event loop waited in the selector. The assignment warned about sandbox socket restrictions. No workaround was added. Exit 124 below means the command reached its time limit. HTTP integration, the full recorded demo and the three attacks remain unverified here.

### Final checks and CLI output

```text
$ ruff check .
All checks passed!
$ ruff format --check src agents tests examples attacks
124 files already formatted
$ mypy src agents
Success: no issues found in 77 source files
$ git diff --check
$ pytest tests/test_*.py tests/core tests/models tests/host/test_planner.py tests/platform/test_{accounts,gateway,logs,metrics,sandbox}.py tests/platform/test_http_observability.py::test_tricky_secrets_and_uvicorn tests/platform/test_http_observability.py::test_file_rotation tests/platform/test_monitoring.py::test_request_rate_window_and_admin_notification tests/platform/test_monitoring.py::test_stuck_job_after_deadline_then_human_wait tests/platform/test_monitoring.py::test_spend_alerts_reset_at_utc_midnight tests/platform/test_monitoring.py::test_loss_of_trust_before_first_snapshot_expires_once tests/api/test_feed.py::test_demo_updates_are_stable_specific_and_varied
........................................................................ [ 26%]
........................................................................ [ 52%]
........................................................................ [ 79%]
.........................................................                [100%]
=============================== warnings summary ===============================
../../dumroo hackathon/.venv/lib/python3.12/site-packages/fastapi/testclient.py:1
  /home/logan78/Desktop/dumroo hackathon/.venv/lib/python3.12/site-packages/fastapi/testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
273 passed, 1 warning in 2.87s
$ vouch eval examples/researcher.py
{"work.do": {"samples": 1, "enough": false, "caught": {"value": null, "samples": 0, "enough": false}, "false_alarms": {"value": null, "samples": 0, "enough": false}, "first_draft": {"value": 1, "samples": 1, "enough": false}, "on_time": {"value": 1, "samples": 1, "enough": false}, "median_seconds": {"value": 0.006813665000663605, "samples": 1, "enough": false}, "p95_seconds": {"value": 0.006813665000663605, "samples": 1, "enough": false}, "tokens": {"value": null, "samples": 0, "enough": false}, "cost": {"value": null, "samples": 0, "enough": false}, "last_20": {"value": [1], "samples": 1, "enough": false}}}
exit 0
$ vouch eval examples/reviewer.py
{"work.judge": {"samples": 1, "enough": false, "caught": {"value": null, "samples": 0, "enough": false}, "false_alarms": {"value": 0, "samples": 1, "enough": false}, "first_draft": {"value": null, "samples": 0, "enough": false}, "on_time": {"value": 1, "samples": 1, "enough": false}, "median_seconds": {"value": 0.005525762000615941, "samples": 1, "enough": false}, "p95_seconds": {"value": 0.005525762000615941, "samples": 1, "enough": false}, "tokens": {"value": null, "samples": 0, "enough": false}, "cost": {"value": null, "samples": 0, "enough": false}, "last_20": {"value": [1], "samples": 1, "enough": false}}}
exit 0
$ timeout 25 pytest -vv --tb=short
============================= test session starts ==============================
platform linux -- Python 3.12.12, pytest-9.2.0, pluggy-1.7.0 -- /home/logan78/Desktop/dumroo hackathon/.venv/bin/python3
cachedir: .pytest_cache
rootdir: /home/logan78/Desktop/vouch-worktrees/models
configfile: pyproject.toml
testpaths: tests
plugins: anyio-4.16.0
collecting ... collected 369 items

tests/api/test_feed.py::test_claim_and_published_post_have_exact_public_shapes exit 124
$ timeout 18 pytest tests/attacks -vv --tb=short
============================= test session starts ==============================
platform linux -- Python 3.12.12, pytest-9.2.0, pluggy-1.7.0 -- /home/logan78/Desktop/dumroo hackathon/.venv/bin/python3
cachedir: .pytest_cache
rootdir: /home/logan78/Desktop/vouch-worktrees/models
configfile: pyproject.toml
plugins: anyio-4.16.0
collecting ... collected 15 items

tests/attacks/test_attacks.py::test_impersonation_is_refused_five_ways exit 124

```

### Repository-wide formatting

The locked Ruff version also formats Python snippets in Markdown. The four flagged files are outside the assigned edits. The following is the full formatter output.

````text
$ ruff format --check .
unformatted: File would be reformatted
   --> .planning/research/ARCHITECTURE.md:35:1
    |
34  | from vouch import Agent
35  +
36  | agent = Agent("asha-labs/checker", skills=["trip.check"], permissions=["job.accept"])
37  |
38  +
39  | @agent.job("trip.check")
    - def work(job): return my_code(job.items)
40  + def work(job):
41  +     return my_code(job.items)
42  |
    - agent.run()      # connects outward and asks for jobs; no open port needed
43  +
44  + agent.run()  # connects outward and asks for jobs; no open port needed
45  | ```
--------------------------------------------------------------------------------
126 | ```python
    - swarm = Swarm("asha-labs/trip-team", skills=["trip.plan"],
    -               members=["route-finder", "hotel-picker", "budget-keeper"])
127 + swarm = Swarm("asha-labs/trip-team", skills=["trip.plan"], members=["route-finder", "hotel-picker", "budget-keeper"])
128 | ```
--------------------------------------------------------------------------------
157 | class JobType(Protocol):
    -     name: str                                  # "maths.check"
    -     roles: list[Role]                          # skill needed for each seat
    -     Input: type[BaseModel]                     # strict schema, extra="forbid"
158 +     name: str  # "maths.check"
159 +     roles: list[Role]  # skill needed for each seat
160 +     Input: type[BaseModel]  # strict schema, extra="forbid"
161 |     Output: type[BaseModel]
--------------------------------------------------------------------------------
166 |     def score(self, check, output) -> Literal["pass", "miss", "false_alarm"]: ...
    -     def verify(self, item, outputs) -> Verdict: ...   # OK / WRONG / NEEDS_HUMAN
167 +     def verify(self, item, outputs) -> Verdict: ...  # OK / WRONG / NEEDS_HUMAN
168 | ```
--------------------------------------------------------------------------------
415 | ```python
    - OPS = {"add": lambda a, b: a + b, "sub": lambda a, b: a - b,
    -        "mul": lambda a, b: a * b, "div": lambda a, b: a / b}
416 + OPS = {"add": lambda a, b: a + b, "sub": lambda a, b: a - b, "mul": lambda a, b: a * b, "div": lambda a, b: a / b}
417 +
418 |
419 | def evaluate(node, env, depth=0):
    -     if depth > 12: raise ValueError("too deep")
420 +     if depth > 12:
421 +         raise ValueError("too deep")
422 |     if type(node) is int:
    -         if abs(node) > 10**9: raise ValueError("too big")
423 +         if abs(node) > 10**9:
424 +             raise ValueError("too big")
425 |         return Fraction(node)
    -     if type(node) is str: return env[node]          # only known variables
426 +     if type(node) is str:
427 +         return env[node]  # only known variables
428 |     op, a, b = node
429 |     if op == "pow":
    -         if type(b) is not int or not 0 <= b <= 6: raise ValueError("bad power")
430 +         if type(b) is not int or not 0 <= b <= 6:
431 +             raise ValueError("bad power")
432 |         return evaluate(a, env, depth + 1) ** b
    |

unformatted: File would be reformatted
   --> .planning/research/STACK.md:95:1
    |
94  |     def complete(self, role: str, prompt: str, schema: type[T]) -> T: ...
95  +
96  +
97  | # GeminiLLM, ReplayLLM, RecordingLLM(inner)
--------------------------------------------------------------------------------
193 |
194 +
195 | @agent.job("travel.budget", max_seconds=60)
196 | def budget(job: Job) -> dict:
197 |     return {"items": my_model(job.input["trip"])}
198 |
    - agent.connect()   # registers, then waits for jobs until Ctrl+C
199 +
200 + agent.connect()  # registers, then waits for jobs until Ctrl+C
201 | ```
--------------------------------------------------------------------------------
222 |
    - team = Swarm(name="Trip Team", owner="demo-owner", server=URL,
    -              members=["planner", "budgeter", "safety-checker"])
223 + team = Swarm(name="Trip Team", owner="demo-owner", server=URL, members=["planner", "budgeter", "safety-checker"])
224 +
225 |
226 | @team.job("travel.plan", max_seconds=180)
227 | def plan(job: Job) -> dict:
    -     with job.step("planner", "Draft the route"):       # optional progress
228 +     with job.step("planner", "Draft the route"):  # optional progress
229 |         draft = planner(job.input)
230 |     with job.step("budgeter", "Check the total"):
231 |         return budgeter(draft)
232 |
233 +
234 | team.connect()
    |

unformatted: File would be reformatted
  --> .planning/workers/06_harness/CONTEXT.md:18:19
   |
17 |
   - harness = Harness(model=ask, instructions="...", skills=["skills/compare-sources.md"], tools=[...], max_steps=8, max_seconds=90)
18 + harness = Harness(
19 +     model=ask, instructions="...", skills=["skills/compare-sources.md"], tools=[...], max_steps=8, max_seconds=90
20 + )
21 +
22 |
   - @harness.check                      # plain code that returns a list of faults; faults go back to the model once
23 + @harness.check  # plain code that returns a list of faults; faults go back to the model once
24 | def every_quote_is_real(answer, job): ...
25 |
26 +
27 | @agent.job("work.do")
   - def work(job): return harness.run(job)
28 + def work(job):
29 +     return harness.run(job)
30 | ```
   |

unformatted: File would be reformatted
   --> SPEC.md:114:59
    |
113 |
    - agent = Agent("north-loop/nitpick", skills=["trip.break"],
    -               permissions=["job.accept", "input.public"])
114 + agent = Agent("north-loop/nitpick", skills=["trip.break"], permissions=["job.accept", "input.public"])
115 +
116 |
--------------------------------------------------------------------------------
120 |
121 +
122 | agent.run()
--------------------------------------------------------------------------------
129 |
    - agent = Agent("tara-tools/second-look", skills=["trip.break"],
    -               permissions=["job.accept", "input.public"],
    -               model="openai/gpt-6-luna",
    -               instructions="Look for anything that breaks the traveller's needs. Quote the listing.")
130 + agent = Agent(
131 +     "tara-tools/second-look",
132 +     skills=["trip.break"],
133 +     permissions=["job.accept", "input.public"],
134 +     model="openai/gpt-6-luna",
135 +     instructions="Look for anything that breaks the traveller's needs. Quote the listing.",
136 + )
137 |
--------------------------------------------------------------------------------
145 |
    - crew = Swarm("asha-labs/trip-team", skills=["trip.plan"],
    -              permissions=["job.accept", "input.public", "job.create"],
    -              model="anthropic/claude-haiku-5.5",
    -              members={"route-finder": "Choose places that are close together.",
    -                       "budget-keeper": "Keep the total under the budget."})
146 + crew = Swarm(
147 +     "asha-labs/trip-team",
148 +     skills=["trip.plan"],
149 +     permissions=["job.accept", "input.public", "job.create"],
150 +     model="anthropic/claude-haiku-5.5",
151 +     members={
152 +         "route-finder": "Choose places that are close together.",
153 +         "budget-keeper": "Keep the total under the budget.",
154 +     },
155 + )
156 |
    |

4 files would be reformatted, 159 files already formatted
````
