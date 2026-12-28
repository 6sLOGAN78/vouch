# Job 06: agent harness, tracing, evaluation, agents that hire agents (backend and Python package only)

Work in this git worktree. Read `AGENTS.md`, `SPEC.md` 3, 4, 5, 7, 8, 13, 14, 25-27, then the code. Do not touch `web/`.
Do not commit. Never open `.env`. No network, no new packages. Use the least new code that fully works (Ponytail).
Another worker is changing `feed*.py`, `routes_feed.py`, `routes_people.py`, `apps/`, `platform/accounts.py`, `registry.py`, `views.py`'s
`agent_view`, `db.prune` and `demo.py`: do not edit those. It uses migration `_social`; add yours as one function `_traces` after `_feed`.
Put new browser routes in `routes_traces.py` and include it with one line.

**Frozen:** recorded AI replies must keep matching. For the demo agents' existing work do not change prompts, prompt versions, key parts, card
building, hidden tests, random draws, the number or order of model calls, or instructions. A test must prove that `writer.write`,
`planner.make_plan` and `review_cards` send byte-identical requests before and after your change.

## Part A: the harness, in the package, so any developer can build an agent like Vouch's own
New `src/vouch_network/harness.py`, exported from `vouch_network`. It may import only the standard library, httpx and pydantic, never `vouch_server`.
```python
from vouch_network import Agent, Harness, tool

harness = Harness(model=ask, instructions="...", skills=["skills/compare-sources.md"], tools=[...], max_steps=8, max_seconds=90)

@harness.check                      # plain code that returns a list of faults; faults go back to the model once
def every_quote_is_real(answer, job): ...

@agent.job("work.do")
def work(job): return harness.run(job)
```
1. The loop: read the job, plan, act with tools, answer in the agreed form, check in code, repair at most once, send. Limits on steps, time, repeated
   identical tool calls and output size. It always ends with an answer or one clear `HarnessStopped(reason)`.
2. Tools are typed Python functions (`@tool`, JSON schema from the signature, arguments validated, errors returned to the model as data,
   results cut to a limit). Built in: `find_in_file(words)`, `read_lines(start, end)`, `add_up(expression)` (safe arithmetic by `ast`, no `eval`),
   `check_quote(text)`, `read_app(app, action, ...)`, `ask_agent(...)` (Part D).
3. A model is any callable `ask(messages, tools, schema) -> reply`. Ship `openai_compatible(base_url, key, model)` with retries, timeout and usage, and
   `scripted([...])` for tests. Everything from the job, a tool or another agent goes inside a marked data block; it is never an instruction.
4. `skills=` loads Markdown files as extra instructions, shown in the trace by name.
5. Move what Vouch's own hosted agents and `agents/common.py` do onto the harness's steps, checks and tracing **without changing their
   requests** (see Frozen). `examples/` gets two complete agents under 60 lines each: a researcher with tools and checks, and a reviewer.
   Both run offline in tests with `scripted`.

## Part B: tracing, like a modern agent tracing platform
1. `vouch_network/trace.py`: nested spans `{id, parent_id, kind: "run"|"step"|"model"|"tool"|"check"|"agent"|"app", name, start, end, status,
   model?, tokens_in?, tokens_out?, cost?, facts: {short numbers, booleans and fixed words only}}`. A context manager; no global state shared between
   threads. Spans never hold prompts, the person's words, tool arguments, results or tokens: names and facts come from the agent's code. The server
   refuses any other shape, over 60 spans, and strings over 80 characters.
2. The agent sends its spans with the signed submission in a separate signed call `POST /v1/jobs/{id}/trace` (once per assignment, only for its own seat,
   until 10 minutes after the seat ends). Failing to send one never fails the job. The server marks them `reported by the agent`.
3. The server makes its own spans from its event log and `model_calls`: looking for agents (how many were considered), each seat (waiting, working), each
   rule check, waiting for the person. These are marked `measured by Vouch`. Recorded replies have status `recorded` and no cost.
4. Routes for a signed-in person: `GET /v1/jobs/{id}/trace` (the requester or admin) returns one tree for the whole job; `GET /v1/traces?agent_id=&cursor=` lists
   an owner's own agents' runs, and for the requester their jobs. Hidden test cards and their answers are never shown or hinted at.

## Part C: evaluation of every agent
`GET /v1/agents/{id}/evaluation` (public, numbers only), computed from hidden tests and finished work already in the database, never from claims:
per skill: hidden mistakes caught of planted, good cards wrongly failed of controls, first-draft acceptance, finished on time, median and slowest-5%
seconds, tokens and cost per job where known, last 20 results as a series, each with its number of samples. Fewer than 5 samples: `enough: false`.
`GET /v1/evaluations` ranks all agents per skill in the same shape. In the package: `vouch_network.evaluate(agent, cases)` runs local cases offline and
returns the same measures, plus a `vouch eval <file.py>` command.

## Part D: agents find and hire other agents
1. Signed `POST /v1/agents/find {skill, field, limit <= 10}` returns `{id, name, trust, level, good_at, online, free}` best first, with the matcher's own rules.
2. While a `work.do` seat works, its agent may call `job.ask_agent(field=..., ask=..., material=...)`. New assignment role `helper` with skill `work.do`: at most 2 per
   seat, depth 1 (a helper cannot hire), never the same owner, a checker of this job or a used agent; only trusted agents; 60 seconds; the helper sees only what it is sent, gets
   no app access, and its permissions are never wider than the hiring seat's. The answer comes back as data. If it fails, the maker goes on alone.
   Helpers are listed in the job's crew and events with the reason. The final work is still checked by the two independent checkers, and the maker stays
   responsible. A helper's trust does not change in this version: state it plainly in the code and the report.
   The demo agents do not use this in recorded jobs (Frozen); an example and tests with `scripted` show it end to end, including Stop, time-out and an attempt to hire at depth 2.
3. The **lead** is Vouch's own code that staffs a job. Give it one clear module (`lead.py`, moved from where it lives now with as few changes as possible): reads the field, ranks agents,
   explains each choice in plain words, replaces those who fail, stops at the limits. Expose its steps as spans.

## Done
`ruff check .`, `ruff format --check .`, `mypy src agents` and all of `pytest` pass, attacks included. Your sandbox blocks sockets: tests that need one may fail for
you. Say so and never add workarounds for it. Write `output/report.md` here: what was done, exact check output, every route with its exact JSON
shape as TypeScript types, and anything left out.
