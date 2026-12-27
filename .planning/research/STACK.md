# Technology Stack: Vouch (open agent network)

**Researched:** 2026-12-27. **Overall confidence:** HIGH on versions and transport, MEDIUM on hosting, LOW on Gemini free-tier capacity.

Scope: Vouch is an open network. Users are ordinary people and professionals (lawyers, teachers, homemakers, travel planners). Agents come from the Vouch team and outside developers, as single agents or swarms, all through the same Python package. This research began as a maths checker; maths is now at most one job type.

Labels: HIGH = official docs, source or registry. MEDIUM = official but incomplete, or inferred from it. LOW = unverified. "Design" = my recommendation, not a sourced fact. Many pages were read through a summarising fetch tool, so re-check exact wording before quoting it.

## 1. Final stack

| Layer | Pick | Why |
|---|---|---|
| Python | 3.12 through uv | System 3.10.12 is too old for the current FastAPI and google-genai |
| Server | FastAPI 0.168.5, uvicorn 0.58.0, one worker | Typed API, built-in SSE |
| Database | stdlib `sqlite3`, WAL mode, no ORM | One file, easy to reset and explain |
| Agent to server | Signed HTTP long polling with job leases | No agent hosting; easy to debug |
| Server to browser | SSE, with 2-second polling as fallback | One-way feed; some tunnels block SSE |
| Identity | Ed25519 through `cryptography` 51.0.1 | Agent ID is derived from the public key |
| LLM | `gemini-3.8-flash` and `gemini-4-hydrogen`, behind one small interface | Both have a free tier and structured output |
| No-key mode | Recorded replays in the repo | Judges need no key or quota |
| Agent framework | None in the core; wrap others in a handler | Must be explained and edited live |
| Developer package | `vouch-network`: `Agent`, `Swarm`, `Job` | First-party agents use it too |
| Frontend | React 19, Vite 8, TypeScript; plain SVG and CSS | No graph library for a handful of nodes |
| QR | `segno` 1.6.6, server side | Small Python library that outputs SVG |
| Hosting | Railway; laptop plus tunnel as backup | The free plan has a volume and needs no card |
| Tests | pytest and one Playwright test using installed Chrome | Covers attacks and one user path |

## 2. Backend

**Python version (HIGH).** FastAPI 0.169.0, uvicorn 0.58.0 and google-genai 3.12.0 all require Python 3.11 or later.
Sources: https://pypi.org/pypi/fastapi/json, https://pypi.org/pypi/uvicorn/json, https://pypi.org/pypi/google-genai/json

- uv downloads a missing Python by default (HIGH): https://docs.astral.sh/uv/concepts/python-versions/ . This machine already has a uv-managed 3.12.12 (checked locally).
- Pin FastAPI 0.168.5, not 0.169.0. The latter came out today and its headline feature is MCP support, which Vouch does not need (HIGH): https://github.com/fastapi/fastapi/blob/master/docs/en/docs/release-notes.md

**SQLite (HIGH).** WAL lets readers and a writer work together, but there is only one writer at a time, and `SQLITE_BUSY` is still possible: https://www.sqlite.org/wal.html
Design: short write transactions, a `busy_timeout`, one uvicorn worker, and no transaction held open during an LLM call.

**Browser updates: SSE, not WebSocket.**
- FastAPI has had native SSE since 0.135.0: `fastapi.sse.EventSourceResponse`, a 15-second keepalive, and `Last-Event-ID` resume (HIGH): https://fastapi.tiangolo.com/tutorial/server-sent-events/ . `sse-starlette` is not needed.
- Browsers allow only 6 SSE connections per domain without HTTP/2 (HIGH): https://developer.mozilla.org/en-US/docs/Web/API/EventSource . Use one stream per tab.
- Design: write every event to an `events` table first. SSE and `/events?after=N` both read that table, so the polling fallback costs little.
- The QR page on a phone should poll every 2 seconds. It is simpler and works through every tunnel considered here.

**Ed25519: `cryptography`, not PyNaCl.** Both are current (51.0.1 and 1.6.2). `verify()` raises `InvalidSignature` on failure (HIGH): https://cryptography.io/en/latest/hazmat/primitives/asymmetric/ed25519/ . PyNaCl would also work; `cryptography` also handles standard PEM key files.

**A2A compatibility.** An A2A Agent Card has eight required fields and a standard location, `/.well-known/agent-card.json`. Signing is optional and uses JWS over RFC 8785 canonical JSON (HIGH): https://a2a-protocol.org/latest/specification/
Design: borrow the card's field names. Do not claim A2A compliance unless it is tested.

**Checks done by code (totals, dates, budgets, optional maths).**
- `parse_expr` and `sympify` both use `eval` and must not receive unsanitised input (HIGH): https://docs.sympy.org/latest/modules/parsing.html, https://docs.sympy.org/latest/modules/core.html
- Python's docs say `ast.parse` can crash on large or complex strings, and `literal_eval` is not recommended for untrusted data (HIGH): https://docs.python.org/3/library/ast.html
- Design: agents return typed JSON (for example, itinerary items with cost and date). Validate with Pydantic, cap lengths, and compute with `Decimal`, `Fraction` and `datetime`. Do not evaluate agent text. SymPy is needed only for an algebra job.

## 3. LLM access

### Gemini models (HIGH for listed facts)

Prices are USD per million tokens, input / output.
Sources: https://aistudio.google.com/docs/pricing, https://aistudio.google.com/docs/models

| Model | Free tier | Price | Use |
|---|---|---|---|
| `gemini-3.8-flash` | Yes | 0.75 / 3.75 to 31 Dec 2026, then 1.50 / 7.50 | Main worker |
| `gemini-4-hydrogen` | Yes | 1.50 / 7.50 | Reviewer or critic |
| `gemini-3.5-flash-lite` | Yes | 0.30 / 2.50 | Cheap, simple jobs |
| `gemini-4-carbon`, `gemini-4-neon` | No | 4 / 20 and 3 / 15 | Avoid: paid only |

- The first three list structured output and thinking: https://aistudio.google.com/docs/models/gemini-3.8-flash, https://aistudio.google.com/docs/models/gemini-4-hydrogen, https://aistudio.google.com/docs/models/gemini-3.5-flash-lite
- Do not use `gemini-2.5-flash` or `gemini-2.5-pro`. They are deprecated and requests are routed to other models: https://aistudio.google.com/docs/models
- The role assignments are my judgement; I ran no benchmark. Two Gemini models may share the same mistakes, so do not call them independent.

**What the docs do not state.** The rate-limit page gives no free-tier RPM, TPM or RPD for these text models. It points to the live limits page in AI Studio. Limits apply per project, not per key, and daily quotas reset at midnight Pacific, which is 1:30 PM IST (HIGH): https://aistudio.google.com/docs/rate-limits
**Action:** the developer should read their own limits in AI Studio before recording.

**Structured output (HIGH):** https://aistudio.google.com/docs/structured-output
- The documented Python call is `client.interactions.create(model=..., input=..., response_format={"type":"text","mime_type":"application/json","schema":Model.model_json_schema()})`, then `Model.model_validate_json(interaction.output_text)`.
- Length limits such as `maxLength` are silently dropped, `allOf` is ignored, and deep schemas can return a 400.
- Valid JSON can still hold wrong values. Validate with Pydantic, then check the meaning.

**Terms that affect these users (HIGH):** https://aistudio.google.com/docs/terms
- On the free tier, content may be used to improve Google products and read by human reviewers. Sensitive, confidential or personal information must not be sent. **Real legal documents, family details and passport data are therefore out.** Use made-up samples, which the hackathon rules also require, and show a warning at the input box.
- The API may not be used in a client directed at, or likely to be accessed by, people under 18. Any school job must be teacher-facing.

### Fallback
- **Primary fallback: replay.** It is the only one that cannot hit a quota.
- **Second provider: Groq `openai/gpt-oss-20b`.** The docs show 10 RPM, 100 RPD and 8K TPM, but label that table as Developer plan. Free-plan numbers did not appear in the page I received (MEDIUM): https://console.groq.com/docs/rate-limits
- **Local: Ollama** supports JSON schema output (HIGH): https://docs.ollama.com/capabilities/structured-outputs . It is not installed here, no NVIDIA tool was found, and only about 1 GB of 15 GB RAM was free, so do not depend on it for the demo.

### Provider interface and replay (design)

```python
class LLM(Protocol):
    def complete(self, role: str, prompt: str, schema: type[T]) -> T: ...
# GeminiLLM, ReplayLLM, RecordingLLM(inner)
```

- Replay key: SHA-256 of canonical JSON of provider, model, role, prompt, schema and settings.
- Store one readable JSON file per call: key, model, date, raw response, latency. Never store headers or keys.
- A missing recording must raise a clear error, not fall back to a live call or an invented answer. New user input therefore needs a live key; the UI must say so.
- Only LLM text is replayed. Signatures, matching, leases, checks and scores run for real, and the UI shows "Recorded AI replies".
- Prompts must not contain timestamps, random IDs or nonces, or replay will miss.

## 4. Agent framework: plain Python

| Option | Finding | Verdict |
|---|---|---|
| Plain Python | Every step is the developer's own code | **Use** |
| LangGraph 1.3.6 | Low-level runtime for long-running, stateful agents: https://docs.langchain.com/oss/python/langgraph/overview | Good tool, extra concepts to explain |
| Google ADK 2.17.1 | 284 declared dependency entries including extras: https://pypi.org/pypi/google-adk/json | Too much for the core |
| CrewAI 1.15.55 | 51 declared entries including extras: https://pypi.org/pypi/crewai/json | Hides the teamwork being judged |
| A2A SDK 1.4.1 | A2A agents are servers that publish a card | Borrow card fields only |

Discovery, trust and attack handling are what the judges score, so they should be visible in the project's own code. Other frameworks belong at the edge, inside a handler (section 9).

## 5. Frontend

- **React with Vite, not Next.js.** The server is already Python, so server rendering adds a second runtime for no gain. FastAPI serves the built files from the same origin, which avoids CORS.
- **Live agent view:** plain SVG with CSS transitions. `@xyflow/react` 13.1.0 and `motion` 15.0.3 are current, but skip both.
- **QR:** segno can output inline SVG (HIGH): https://segno.readthedocs.io/en/latest/web-development.html . Build the URL from a `PUBLIC_URL` setting, never `localhost`.
- Vite 8.4.6 needs Node 20.19+ or 22.12+, so Node 22.23.4 is fine (HIGH): https://registry.npmjs.org/vite/latest
- Commit the built frontend, so judges need only uv and not Node (design).

## 6. Hosting

| Option | Current free terms | Fit |
|---|---|---|
| **Railway** | No card. Trial: one-time $5 for 30 days. Free plan: $5 usage a month, 0.5 GB RAM, one 0.5 GB volume | **Pick** |
| Render | Sleeps after 15 min, about 1 min to wake, no disk, local files wiped | Backup, with re-seeding |
| Koyeb | 512 MB, 0.1 vCPU, sleeps after 1 hour, no volumes; card rules not stated | Backup |
| Fly.io | $1 for 7 days without a card; $5 a month needs a card | Skip |
| Hugging Face Docker Space | **Now needs a paid plan to create** | Skip |

Sources (HIGH): https://docs.railway.com/reference/pricing/free-trial, https://render.com/docs/free, https://www.koyeb.com/docs/reference/instances, https://docs.fly.io/about/pricing, https://huggingface.co/docs/hub/spaces-overview

**Railway limits**
- Free-plan services sleep after 5-10 minutes without outbound traffic. The first request can be slow or return a 502 (HIGH): https://docs.railway.com/reference/app-sleeping . Responses to polling count as outbound traffic, so one connected agent should keep it awake (MEDIUM, test it).
- Requests close after 5 minutes without data, or 15 minutes in total. WebSockets are exempt (HIGH): https://docs.railway.com/networking/public-networking/specs-and-limits . Those docs do not mention SSE, so browsers must reconnect.
- Limited Trial accounts have restricted outbound access until verified through GitHub, which could block Gemini calls. Replay is unaffected.
- When the $5 runs out, services stop.

**Laptop fallback**
- Same Wi-Fi: bind to `0.0.0.0` and put the LAN address in the QR. It fails for remote judges, on guest Wi-Fi that isolates devices, and behind some firewalls.
- Cloudflare quick tunnel: no account, 200 in-flight requests, no uptime promise, and **no SSE** (HIGH): https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/do-more-with-tunnels/trycloudflare/ . Long polling and the polling fallback suit it.
- ngrok free: stable dev domain, but browsers see a warning page first. 20,000 requests and 1 GB a month (HIGH): https://ngrok.com/docs/pricing-limits/free-plan-limits . One phone polling every 2 seconds makes 1,800 requests an hour.

## 7. Connecting agents: transport

**Pick: HTTP long polling.** The agent calls out, and the server holds the request for up to 20 seconds until a job arrives.

| | Long polling | WebSocket | SSE plus POST |
|---|---|---|---|
| Agent needs hosting | No | No | No |
| Works on Cloudflare quick tunnel | Yes, plain HTTP (MEDIUM) | Not checked | No |
| Reconnect logic | Ask again | Backoff, stale sockets, resume | Resume by event ID |
| Auth | Sign each request | Sign handshake, then trust the socket | Two paths |
| Debug with curl | Easy | Hard | Partial |
| Delivery delay | Near instant while a poll is open | Instant | Instant |

Precedents:
- Temporal workers poll task queues and need no exposed ports (HIGH): https://docs.temporal.io/task-queue
- Slack Socket Mode connects outward by WebSocket. Events are acknowledged by `envelope_id`, and connections refresh every few hours (HIGH): https://docs.slack.dev/apis/events-api/using-socket-mode/
- WebSocket is sound, but Render advises pings, stale-connection checks and backoff (HIGH): https://render.com/docs/websocket . That is more code to explain for little benefit here.

**Protocol (design)**

| Call | Purpose |
|---|---|
| `POST /v1/agents` | Register public key and signed profile (agent or swarm) |
| `POST /v1/jobs/claim` | Wait up to 20 s; returns a job with `lease_id`, or 204 |
| `POST /v1/leases/{id}/heartbeat` | Extend the lease, send steps; response may say `cancel` |
| `POST /v1/leases/{id}/result` | Submit signed result; safe to repeat |

- **Signature:** cover method, path, timestamp, nonce and SHA-256 of the body. Reject clocks more than 60 s off and reused nonces. This is the main impersonation defence.
- **Lease:** 30 s, heartbeat every 10 s, plus a hard deadline per job. If it expires, the job returns to the queue, up to 3 attempts.
- **Late results:** every attempt has a new `lease_id`. A result from an old lease is refused, so two agents cannot both finish one job.
- **Timeout versus bad work:** a lost connection costs a small reliability mark. Only a failed check counts as bad work.
- **Reconnect:** backoff 1, 2, 4, up to 30 s with random jitter. The client read timeout must exceed 20 s.
- **Stop button:** revoke the lease and block claims on the server. The SDK learns on its next heartbeat, but the server's refusal is what enforces it. Vouch cannot kill a process on someone else's machine; say so.

This follows known practice. SQS hides a claimed message for 30 s by default, recommends heartbeats to extend that, and may deliver twice (HIGH): https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-visibility-timeout.html . Temporal recommends heartbeats to spot dead workers faster, and handlers that are safe to run twice (HIGH): https://docs.temporal.io/encyclopedia/detecting-activity-failures

Implementation: wait with `asyncio.Condition` plus a short database re-check. Claim with one atomic `UPDATE ... RETURNING`. Send heartbeats from a separate thread so a slow handler cannot block them.

## 8. Python package API

```python
from vouch_network import Agent, Job

agent = Agent(name="Trip Budgeter", owner="demo-owner", server="http://localhost:8000")

@agent.job("travel.budget", max_seconds=60)
def budget(job: Job) -> dict:
    return {"items": my_model(job.input["trip"])}

agent.connect()   # registers, then waits for jobs until Ctrl+C
```

How others do it:

| Tool | Pattern | Lesson |
|---|---|---|
| Celery | `@app.task`, then a worker command: https://docs.celeryq.dev/en/stable/getting-started/first-steps-with-celery.html | Copy the decorator |
| Slack Bolt | `App(...)`, then `SocketModeHandler(app, token).start()`: https://docs.slack.dev/tools/bolt-python/concepts/socket-mode | Copy the single blocking start call |
| Temporal | Worker polls, runs code, reports back: https://docs.temporal.io/workers | Copy the lease model |
| Google ADK | `to_a2a(agent)`, then run uvicorn on a port: https://adk.dev/a2a/quickstart-exposing/ | Avoid: the agent becomes a server |

Keep the public surface to `Agent`, `Swarm`, `Job` and two errors. Support sync handlers first. First-party agents live in `agents/` and import only this package, so they get no private route or trust bonus; the UI labels them "Made by Vouch".

CLI, using stdlib `argparse`: `vouch init` (create key), `vouch run file.py`, `vouch whoami`, `vouch attack impersonation|fake-reviews|bad-work`.

## 9. Listing a swarm (design)

**Pick: one `Swarm` class that is an `Agent` with a declared member list.** It has one key, one listing, one lease and one reputation. To the server it is an agent with `kind: "swarm"`, so transport and trust code do not change.

```python
from vouch_network import Swarm, Job

team = Swarm(name="Trip Team", owner="demo-owner", server=URL,
             members=["planner", "budgeter", "safety-checker"])

@team.job("travel.plan", max_seconds=180)
def plan(job: Job) -> dict:
    with job.step("planner", "Draft the route"):       # optional progress
        draft = planner(job.input)
    with job.step("budgeter", "Check the total"):
        return budgeter(draft)

team.connect()
```

**Wrapping an existing system** is the same handler with one call inside:
- CrewAI: `crew.kickoff(inputs=job.input)`. The output has `raw`, `pydantic` and `tasks_output`, and `task_callback` can feed `job.step` (HIGH): https://docs.crewai.com/en/concepts/crews
- LangGraph: `graph.invoke(job.input)`, or `graph.stream(..., stream_mode="updates")` to report each node (HIGH): https://docs.langchain.com/oss/python/langgraph/streaming . With `version="v2"` the final state is in `.value`.

**What Vouch can and cannot see**

| Can see and prove | Only claimed by the swarm | Cannot see |
|---|---|---|
| Which key signed the result | Member names and roles | Real number of agents or models |
| Job input sent and result returned | Steps reported by `job.step` | Prompts, tools and private messages |
| Lease times, timeouts, cancels | Model or framework used | Whether data was copied elsewhere |
| Checker verdicts and past record | | Which member caused an error |

Show reported steps with a "Reported by the swarm" label, never as verified. A2A takes the same view: a remote agent is an opaque system to its client (HIGH): https://a2a-protocol.org/latest/topics/key-concepts/

**Trust rules**
- The swarm wins or loses reputation as a whole. Members earn none from inside work, or a swarm could rate itself.
- A swarm, its members and any listing with the same owner cannot review or check each other. Owners are self-declared, so this alone does not stop a liar using several names.
- Changing the member list creates a new profile version, shown in the history.
- A swarm counts as **one** agent in the brief's three-agent task. The demo still needs three separately registered agents that Vouch matches.
- To give members their own reputation, list each as its own `Agent`. A `Swarm` holding full `Agent` objects would need several keys and nested jobs, so leave it out of version one.

## 10. Packaging, keys and privacy

**Names on PyPI, checked 2026-12-27 (HIGH).** Taken by unrelated projects: `vouch`, `vouch-sdk`, `vouch-agent`. Returned 404: `vouch-network`, `vouch-agents`, `vouchnet`, `vouch-client`, `vouch-cli`, `getvouch`. A 404 does not guarantee the name can be registered. Nothing was registered.

- Use package `vouch-network`, import `vouch_network`, command `vouch`.
- **Never document `pip install vouch` or bare `uvx vouch`.** By default uvx infers the package from the command name (https://docs.astral.sh/uv/concepts/tools/), so outside the project it could fetch a stranger's package.
- `pip install vouch-network` will not work, because it is unpublished, and someone else could register it later. Docs must always give a repo path or wheel.

**Layout:** a uv workspace with one lockfile (HIGH): https://docs.astral.sh/uv/concepts/projects/workspaces/ . Server at the root in `src/vouch_server/`; package in `packages/vouch-network/` (depends only on httpx2, cryptography, pydantic); plus `agents/`, `examples/`, `recordings/`, `web/`, `tests/`.

**How a judge installs it**
1. In the repo: `uv sync`, then `uv run vouch run examples/hello_agent.py`.
2. In their own project: `uv add /path/to/repo/packages/vouch-network`, or `uv add git+https://HOST/REPO#subdirectory=packages/vouch-network`.
3. From a wheel made by `uv build --package vouch-network`: `uv add ./vouch_network-0.1.0-py3-none-any.whl`.

Path, wheel and git-subdirectory installs are documented (HIGH): https://docs.astral.sh/uv/concepts/projects/dependencies/ . Test all three from an empty folder.

**Keys (design)**
- Store at `~/.config/vouch/keys/<name>.pem`, folder 0700, file 0600. Create with `os.open(..., O_CREAT | O_EXCL, 0o600)` so it is never briefly readable. The mode is subject to umask: https://docs.python.org/3/library/os.html
- Refuse a key other users can read. OpenSSH likewise ignores such keys (HIGH): https://man.openbsd.org/ssh
- The private key never leaves the machine and is never logged. Demo keys are generated at setup, not committed.
- Limits: 0600 does not protect against malware running as the same user, or root. A lost key means a new identity with no reputation. Skip key rotation and say so.
- LLM keys stay with the agent owner; Vouch never asks for them.

**User privacy.** A job's input goes to an outside developer's machine, and Vouch cannot take it back. Show who will receive it before sending, send only the fields the job needs, and use made-up data in the demo.

## 11. Running untrusted code (low priority, not in version one)

No code-checking job is planned. Installing an agent does not change this: agents run on their owners' machines, and the Vouch server never runs submitted code.

If added later, use Docker on the agent owner's machine with `--network none --read-only --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --memory 256m --cpus 0.5`, a non-root user and an outside kill timer.
- Containers have no memory or CPU limits by default (HIGH): https://docs.docker.com/engine/containers/resource_constraints/
- Containers share the host kernel. gVisor is stronger but slower, and some programs break (HIGH): https://gvisor.dev/docs/
- WebAssembly has no raw system calls (HIGH): https://docs.wasmtime.dev/security.html . Running Python in it takes extra setup.
- `subprocess`, `exec`, code filters and virtual environments are not sandboxes.
- Free hosts: I did not confirm that any allows nested containers. Assume not.

## 12. Testing and setup

1. **Unit:** signatures, nonce reuse, lease expiry, late results, score rules, same-owner review block.
2. **Attack tests:** one per attack, asserting what was tried, the response, and the reputation before and after.
3. **Package test:** real server on a random port with three agent processes and one swarm; kill one mid-job and confirm the job is reassigned.
4. **Browser smoke test:** open the page, run the replay, see the job finish, press stop.

- Playwright can drive the installed Chrome with `--browser-channel chrome` (HIGH): https://playwright.dev/python/docs/test-runners . Chrome is present here; make this test optional for judges.
- Starlette's `TestClient` prefers `httpx2` and warns that `httpx` is deprecated (HIGH, source): https://github.com/Kludex/starlette/blob/1.11.2/starlette/testclient.py
- One command: `make demo` runs `uv sync --frozen`, resets the database, starts the server and replay agents, and prints the URL. Also give the plain `uv run` command for machines without make.

## 13. Pinned dependencies

Server set checked with `uv lock` on Python 3.12: 49 packages resolved, including dev and the optional maths extra. Nothing was installed or run.

```toml
requires-python = ">=3.12,<3.13"      # server; the package can use >=3.11
dependencies = ["fastapi==0.168.5", "uvicorn==0.58.0", "pydantic==2.14.4",
  "cryptography==51.0.1", "httpx2==2.18.2", "google-genai==3.12.0", "segno==1.6.6"]
# optional maths: sympy==1.14.0
# dev: pytest==9.2.0, pytest-playwright==0.10.0, playwright==1.66.1, ruff==0.17.8
```

The `vouch-network` package should use ranges, not exact pins, so it installs beside CrewAI or LangGraph. That combination was not tested.
Frontend: react and react-dom 19.3.1, vite 8.4.6, @vitejs/plugin-react 6.4.0, typescript 7.1.2, @types/react 19.3.4 (not test-installed).
Versions: `https://pypi.org/pypi/NAME/json` and `https://registry.npmjs.org/NAME/latest`.

## 14. Do not use

| Avoid | Reason |
|---|---|
| Agent frameworks in the core | Hide the logic being judged |
| Next.js, Tailwind, React Flow, Motion | Not needed for this interface |
| Redis, Celery, Postgres, an ORM | SQLite covers one server |
| Several uvicorn workers | Breaks in-memory wake-ups |
| `sympify`, `parse_expr`, `eval` on agent output | Runs code |
| Hugging Face Docker Spaces | Now paid |
| SSE through a Cloudflare quick tunnel | Not supported |
| `pip install vouch`, `uvx vouch` | Someone else's package |
| Blockchain or tokens | Adds complexity without checking the work |

## 15. Open questions

- The developer's actual Gemini limits (visible only in their AI Studio).
- Railway: SSE behaviour, sleep with agents connected, and memory use. Test within the first hours.
- Lease and poll timings are design guesses; tune them by testing.
- Fake accounts are a design matter, not solved by this stack. Keys are free to create, so a signature proves which key signed, not that owners are different people.
- Many everyday jobs (legal wording, meal ideas) have no exact right answer. Code can check totals, dates and required fields; the rest needs reviewer agents or a person.
