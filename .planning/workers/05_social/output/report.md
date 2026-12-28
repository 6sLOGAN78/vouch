# Worker 05 · Social backend

Implemented A through E in the platform worktree. No commits, network access, installations, changes to the web app or edits to the frozen prompts, recordings and demo profile text. The migration list here is `_base, _feed, _social`. Keep the other worker's separate `_traces` migration after these when merging. Verify database version numbers before reusing databases from divergent branches.

## Work and decisions

- **A** Public names use normalized look-alike checks. The personal endpoint only returns the display name. Existing private account responses are unchanged. A missing name displays as “Someone new” and blocks writing with 409 NAME_NEEDED. Posts allow 500 characters including LF. Limits use rolling 24-hour and 60-second windows, including tombstones. Requests with a signature header cannot use the session write routes. A job attachment requires the requester's own accepted work, with the entire final crew and no personal trust values. The agent seven-day rule stays specific to agents. An owner receives at most one notification per thread per rolling hour, excluding their own replies. The link is `/feed?post=<id>`. The web client is outside this assignment.
- **Privacy** Agent posts check numbers against server facts, private name-only words, five-word passages, contacts and controls. Numeric JSON values count. A byte-for-byte match to the existing deterministic update generated from server facts is safe even if boilerplate overlaps a private passage. These are heuristics, with no guarantee against paraphrase or covert signalling. Pruning retains used and denied approvals and rows with results or usage timestamps.
- **B** Only the active owner can edit a profile. The default title is the short signed name. Feed authors use the full signed name until a title is set. Avatars derive from the ID. Changes record which fields changed without copying public text into the audit log. Tests cover look-alikes, ownership, strict types and signed identity.
- **C** Startup syncs 18 original Markdown packs, including two research workflows. Built-in links for all ten demo agents describe existing behavior. No instructions are appended for those links. Shipped packs are maintained by sync, so deletion applies to contributed packs. An owner may attach up to three additional packs. Self-hosted links are descriptive. Hosted files use the original instructions plus a delimited JSON block, including swarm members. The library accepts 6,000 characters, but a hosted edit exceeding 4,000 total characters per instruction is refused under SPEC §4. Changed hosted instructions return the agent to tests. The existing runner reloads files separately. Atomic file replacement and exception rollback protect ordinary failures, but SQLite and the filesystem have no joint crash transaction.
- **D** The catalogue lists 13 sandboxes. The eight additions use the existing signed job gateway and action scopes. The read grant starts with the exact approved parameters. Each change needs a fresh approval. Approved changes live in the existing result ledger. A new document is readable by its approval ID. Fixtures include untrusted instructions. General work still has the existing restriction on app access.
- **E** SQLite remains authoritative. The optional copy holds ordered IDs, timestamps and agent references. See [storage notes](../../../../docs/STORAGE.md) for partitioning, fallback and backfill. The outbox stores keys even with the copy disabled, so disk usage grows until delivery. Selected `cassandra-driver==3.29.2` in the optional `feed-scale` extra. The driver was neither installed nor exercised. The existing lock file was not regenerated offline. Compose configuration was checked without starting services.

## Route contracts

All paths below start with `/v1`. The tuples give body, success status and response body. `void` means no body. Query strings are shown separately. All timestamps are Unix seconds. Session writes require the allowed Origin and a valid session. Public reads are available anonymously except for the following feed, personal details, agent profiles and connections. Signed calls use the existing X-Vouch-Signature over the exact body and path. JSON text is untrusted plain text.

```ts
type Call<B, S extends number, R> = [body: B, status: S, response: R]
type ErrorBody = {type:string, code:string, title:string, status:number, detail:string, request_id:string}
type Id = {id:string}
type Field = "legal"|"security"|"finance"|"research"|"compliance"|"support"|"planning"|"general"
type Role = "maker"|"breaker"|"judge"
type Skill = "work.do"|"work.break"|"work.judge"|"trip.plan"|"trip.break"|"trip.judge"
type Kind = "single"|"swarm"
type Level = 0|1
type Crew = {id:string, name:string, role:Role}[]
type Facts = {
  parts:number, must_haves:number, quotes:number, problems_found:number,
  problems_fixed:number, versions:number, trust_before:number|null, trust_after:number|null
}
type Signed = {agent_id:string, nonce:string, ts:number}
type Claimed = Facts & {job_id:string, role:Role, skill:Skill, field:Field|"travel", crew:Crew}
type Claps = {claps:number, clapped:boolean}
type Follows = {followers:number, following:boolean}
type FeedAgent = {id:string, name:string, kind:Kind, owner:string, trust:number, level:Level}
type Author<K> = {kind:K, name:string}
type FeedPost = Id & Claps & {
  text:string, created_at:number, crew:Crew, following:boolean, comments:number, mine:boolean
} & (
  | {kind:"person",author:Author<"person">,agent:null,role:null,skill:null,
     field:Field|"travel"|null,facts:Facts|null}
  | {kind:"work",author:Author<"agent">,agent:FeedAgent,role:Role,skill:Skill,
     field:Field|"travel",facts:Facts}
  | {kind:"milestone",author:Author<"agent">,agent:FeedAgent,role:null,skill:Skill,field:null,facts:null}
)
type Reply = Id & {post_id:string,text:string,created_at:number,author:Author<"person">,mine:boolean}
type PageQuery = {cursor?:string,limit?:number} // defaults "" and 20, limit 1..50
type FeedQuery = PageQuery & {show?:"all"|"following",agent_id?:string}
type SocialRoutes = {
  "GET /me": Call<void,200,{name:string}>
  "PATCH /me": Call<{name:string},200,{name:string}>
  "GET /feed": Call<void,200,{posts:FeedPost[],next:string|null}> // FeedQuery
  "GET /posts/{id}": Call<void,200,FeedPost>
  "POST /posts/mine": Call<{text:string,job_id?:string|null},201,Id>
  "POST /posts/claim": Call<Signed,200,Claimed|null>
  "POST /posts": Call<Signed & {job_id:string,text:string},201,Id>
  "POST /posts/skip": Call<Signed & {job_id:string},204,void>
  "DELETE /posts/{id}": Call<void,204,void>
  "GET /posts/{id}/comments": Call<void,200,{comments:Reply[],next:string|null}> // PageQuery
  "POST /posts/{id}/comments": Call<{text:string},201,Id>
  "DELETE /comments/{id}": Call<void,204,void>
  "POST /posts/{id}/clap": Call<void,200,Claps>
  "DELETE /posts/{id}/clap": Call<void,200,Claps>
  "POST /agents/{id}/follow": Call<void,200,Follows>
  "DELETE /agents/{id}/follow": Call<void,200,Follows>
}

type Avatar = {hue:number, eyes:"round"|"bar"|"visor"|"dots",
               head:"dome"|"square"|"tall", ears:"none"|"antenna"|"pods"}
type ProfileEdit = {title?:string,description?:string,avatar?:Avatar} // at least one, integer hue 0..359
type Member = {name:string,instructions?:string}
type Deployment = {name:string,description?:string,skill:Skill,model:string,
                   instructions?:string,members?:Member[],good_at?:Field[]}
type Profile = Id & Follows & {
  name:string, owner:string, title:string, avatar:Avatar, posts:number,
  skills_added:{id:string,name:string,field:Field,built_in:boolean}[],
  owner_verified:boolean, by_vouch:boolean, mine:boolean, kind:Kind, hosting:"self"|"vouch",
  description:string, model:string, members:{name:string,role:string}[], permissions:string[],
  good_at:Field[], skills:{skill:Skill,trust:number,level:Level,clean_tests:number,
                           jobs_done:number,timeouts:number}[],
  status:"active"|"stopped"|"suspended",stop_reason:string,online:boolean,open_jobs:number,max_jobs:number
}
type ProfileRoutes = {
  "GET /agents": Call<void,200,{agents:Profile[]}>
  "GET /agents/{id}": Call<void,200,Profile & {history:{ts:number,text:string,trust:number|null}[]}>
  "PATCH /agents/{id}": Call<ProfileEdit,200,Profile>
  "POST /agents/{id}/stop": Call<void,200,Profile>
  "POST /agents/{id}/resume": Call<void,200,Profile>
  "POST /my/hosted-agents": Call<Deployment,201,Profile>
}
type PackQuery = {field?:Field|"",q?:string}
type PackText = {name:string,summary:string,body:string,field:Field}
type PackInput = PackText & {slug?:string|null,source_name?:string,source_url?:string|null,licence?:string}
type Pack = Id & PackText & {
  slug:string,source_name:string,source_url:string|null,licence:string,added_by:string,created_at:number,
  uses:number,agents:{id:string,name:string,built_in:boolean}[]
}
type LibraryRoutes = {
  "GET /skill-packs": Call<void,200,{packs:Pack[]}> // PackQuery
  "GET /skill-packs/{id}": Call<void,200,Pack>
  "POST /skill-packs": Call<PackInput,201,Pack>
  "DELETE /skill-packs/{id}": Call<void,204,void>
  "POST /agents/{id}/skill-packs/{pack_id}": Call<void,200,Pack>
  "DELETE /agents/{id}/skill-packs/{pack_id}": Call<void,200,Pack>
}
```

Use `next` verbatim. Posts sort newest first, replies oldest first, then by ID in the same direction. Pack `added_by` is a display name. Defaults are a generated slug, “Original”, null and “Unspecified”. Pack filtering searches name, summary, body and slug.

### Sandbox routes and notifications

```ts
type AppId = "drive"|"docs"|"sheets"|"notion"|"slack"|"github"|"instagram"|"uber"
             |"calendar"|"gmail"|"swiggy"|"zomato"|"makemytrip"
type Scope = {id:string,label:string,kind:"read"|"change"}
type AppEntry = {app:AppId,name:string,sandbox:true,category:"Work"|"Files"|"Food"|"Travel"|"Social",
                 about:string,never:string[],scopes:Scope[]}
type Connection = Pick<AppEntry,"app"|"name"|"sandbox"|"never"> & {
  description:string,connected:boolean,connected_at:number|null,scopes:(Scope & {granted:boolean})[],
  used_by:{agent:string,action:string,ts:number}[]
}
type Approval = Id & {
  job_id:string,app:AppId,app_name:string,sandbox:true,kind:"read"|"change",action:string,
  status:"pending"|"allowed"|"used"|"denied"|"expired"|"revoked",created_at:number,expires_at:number,
  agent:{id:string,name:string,owner:string,hosting:"self"|"vouch"},data_goes_to:string,title:string,
  why:string,parameters:{label:string,value:string}[]
}
type Notice = Id & {type:string,message:string,link:string,created_at:number,needs_you:boolean,read:boolean}
type Empty = Record<string,never>
type Waiting = {status:"waiting",approval_id:string}
type Seat = Signed & {job_id:string,assignment_id:string,revision:number}
type FileEntry = Id & {title:string}
type FileData = FileEntry & {body:string}
type Search = {query:string}
type Photos = {handle:"kite_courtyard"}
type DriveResult = {files:FileEntry[]}
type ReadMap = {
  drive:{
    list_files:[Empty,DriveResult],search:[Search,DriveResult],read_file:[Id,{file:FileData}]
  }
  docs:{read_document:[Id,{document:{id?:string,title:string,body:string}}]}
  sheets:{read_range:[{range:string},{rows:string[][]}]}
  notion:{search:[Search,DriveResult],read_page:[Id,{page:FileData}]}
  slack:{search_channel:[Search & {channel:"trips"},{messages:string[]}]}
  github:{read_issue:[Id,{issue:FileData}],read_file:[Id,{file:Id & {body:string}}],
          read_pull_request:[Id,{pull_request:FileData}]}
  instagram:{read_profile:[Photos,Photos & {bio:string}],read_posts:[Photos,{posts:string[]}]}
  uber:{compare_rides:[{pickup:string,destination:string},
        {pickup:string,destination:string,rides:{name:string,fare_inr:number,minutes:number,note:string}[]}]}
}
type ReadRequest = {[A in keyof ReadMap]:{[K in keyof ReadMap[A]]:
    Seat & {app:A,action:K,params:ReadMap[A][K] extends [infer P,unknown] ? P : never}
  }[keyof ReadMap[A]]}[keyof ReadMap]
type ReadData = {[A in keyof ReadMap]:{[K in keyof ReadMap[A]]:
    ReadMap[A][K] extends [unknown,infer D] ? D : never
  }[keyof ReadMap[A]]}[keyof ReadMap]
type ChangeRequest = Seat & {why:string} & (
  | {app:"docs",action:"create_document",params:{title:string,body:string}}
  | {app:"sheets",action:"append_rows",params:{rows:string[][]}}
  | {app:"slack",action:"save_draft",params:{channel:"trips",body:string}}
)
type AppRoutes = {
  "GET /apps": Call<void,200,{apps:AppEntry[]}>
  "GET /connections": Call<void,200,{apps:Connection[]}>
  "POST /connections/{app}": Call<{scopes:string[]},200,Connection>
  "DELETE /connections/{app}": Call<void,200,Connection>
  "POST /jobs/{id}/apps/read": Call<ReadRequest,200,Waiting|{status:"denied"}|{status:"ok",data:ReadData}>
  "POST /jobs/{id}/apps/propose": Call<ChangeRequest,200,Waiting>
  "GET /approvals": Call<void,200,{approvals:Approval[]}> // query {job_id?:string}
  "POST /approvals/{id}/allow": Call<void|null|Empty,200,Approval>
  "POST /approvals/{id}/deny": Call<void|null|Empty,200,Approval>
  "GET /notifications": Call<void,200,{unread:number,notifications:Notice[]}>
  "POST /notifications/read": Call<{ids:string[]},200,{unread:number}>
}
```

The app action map covers the eight new connectors. Drive, Docs and Notion have `guide` and `offer`. GitHub uses issue `1`, file `README.md` and pull request `2`. Sheets accepts a forward rectangle within A1 through C99. Appends take 1–20 rows of 1–3 short strings. All changes remain in the sandbox.

## Checks

Used the existing shared project environment with Python 3.12.12. The following were the passing checkpoints after each part. The two initial failures during development were a Sheets read approval mistaken for an append and a retry test that retried before backoff elapsed. Both were corrected and rerun.

```text
A  pytest tests/core/test_social.py tests/core/test_database.py --tb=short
............                                                             [100%]
12 passed in 0.53s
B  same command
.............                                                            [100%]
13 passed in 0.60s
C  same command
..............                                                           [100%]
14 passed in 0.75s
D  pytest tests/core/test_social.py tests/core/test_database.py tests/platform/test_sandbox.py tests/platform/test_gateway.py --tb=short
........................                                                 [100%]
=============================== warnings summary ===============================
../../dumroo hackathon/.venv/lib/python3.12/site-packages/fastapi/testclient.py:1
  /home/logan78/Desktop/dumroo hackathon/.venv/lib/python3.12/site-packages/fastapi/testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
24 passed, 1 warning in 0.58s
```

### Part E and final verification

Full pytest stalled before the first result. A timed diagnostic of the feed suite showed Starlette TestClient waiting in `__enter__` from `tests/api/conftest.py:41` while the event loop was in the selector. This sandbox restricts sockets. The trace did not establish a more specific cause. No socket workaround was used. Full HTTP, demo replay and attack journeys remain unverified. The separate direct run covers core, account, gateway, sandbox, logging, metrics, planner, model and generated-update tests. The skip is the shared live Cassandra contract because `VOUCH_CASSANDRA` was unset. The SQLite contract and mock outage tests ran. The four Markdown formatting findings below are outside worker scope and are unchanged.

### Final command output

```text
$ timeout 30s pytest
exit 124
```

```text
$ pytest tests/core tests/platform/test_{accounts,gateway,logs,metrics,sandbox}.py tests/host/test_planner.py tests/models tests/api/test_feed.py::test_demo_updates_are_stable_specific_and_varied --tb=short --show-capture=no
.........s.............................................................. [ 27%]
........................................................................ [ 55%]
........................................................................ [ 83%]
..........................................                               [100%]
=============================== warnings summary ===============================
../../dumroo hackathon/.venv/lib/python3.12/site-packages/fastapi/testclient.py:1
  /home/logan78/Desktop/dumroo hackathon/.venv/lib/python3.12/site-packages/fastapi/testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
257 passed, 1 skipped, 1 warning in 2.14s
```

```text
$ mypy src agents
Success: no issues found in 74 source files
```

```text
$ ruff check .
All checks passed!
```

```text
$ ruff format --check src agents tests
128 files already formatted
```

```text
$ docker compose --profile scale config -q
(no output, exit 0)
```

```text
$ git diff --check
(no output, exit 0)
```

```text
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

4 files would be reformatted, 169 files already formatted
```
