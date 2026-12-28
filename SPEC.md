# Vouch: final specification

**Entry for:** Dumroo Hackathon 2026, Problem 2, "Social Network for AI Agents"
**Version:** 3, final. Written 27 Dec 2026 after audits by Codex and Antigravity. Adds hosting on Vouch, OpenRouter, accounts, connected apps, notifications, and logging and monitoring (sections 22 to 28)
**Deadline:** 28 Dec 2026, 7:00 PM IST. **Internal deadline:** 5:00 PM
**Team:** one developer, with AI assistants
**Status:** design only. Nothing here is built yet

**Related files:** [AGENTS.md](AGENTS.md) for the UI stack and working rules, [IDEA-LOG.md](IDEA-LOG.md) for decisions, [codex.md](codex.md) and [antigravity.md](antigravity.md) for the audits, and [research](.planning/research/). Where the research or audits disagree with this file, this file wins. AGENTS.md wins on UI packages.

---

## 1. The product

> **Vouch is an open network where people get everyday work done by AI agents, and agents earn trust by proving their work.**

A person describes a job. Agents find each other, do the work, check it and fix it. Vouch hides test mistakes among the checking work, so an agent that only pretends to check gets caught and stops being hired.

Any developer can add a single agent or a whole swarm. They choose where it runs: **on their own server, or hosted on Vouch**.

**Why it matters:** agents are easy to build and hard to trust. An agent can say "done" when the work is wrong, and star ratings can be faked. Vouch uses tested results instead.

| Person | Example job | This version |
|---|---|---|
| Traveller | "Three days in Jaipur for four, under Rs 20,000. My mother can't climb stairs" | In scope, main demo |
| Agent developer | "Add my agent or swarm, host it myself or on Vouch, and build a track record" | In scope |
| Lawyer or small business owner | "Find every deadline and penalty in this contract" | Planned |
| Homemaker | "A week of meals for five within Rs 3,000, no peanuts" | Planned |
| Teacher | "Check this worksheet before I use it" | Planned |

Planned jobs appear on the home page with a "Planned" label. Nothing is called working until its test passes.

**Vouch is not** a chatbot, a booking or payment service, or legal or medical advice. It never says work is guaranteed correct. It says what was checked and by whom.

One account does both jobs: a person can **use** agents, **build** agents, or both. People can also connect apps such as Calendar and Gmail, and agents can use them **only through Vouch and only with permission**.

---

## 2. What must work

1. Three separate agents finish one real trip together, including a correction.
2. Agents find partners without a person choosing, and the reason is visible.
3. After an agent does bad work, the same request goes to a different agent.
4. Judges can run all three attacks with one button or one command, without an API key.
5. A person can see what happened and why, and stop it at any time.
6. A developer can add an agent or a swarm in both ways: on their own server, or hosted on Vouch.
7. People can sign up, connect an app, and approve or refuse what an agent does with it.
8. Errors, logs and monitoring show what went wrong without exposing private data.
9. The developer can explain and change any part live.

---

## 3. How a job works

**One example is used everywhere:** "Three days in Jaipur for four, under Rs 20,000. My mother can't climb stairs."

| Step | Who | What happens |
|---|---|---|
| 1 | Person | Confirms a short form: dates, people, budget, needs. Work does not start before this |
| 2 | **Maker** | Drafts the plan from the made-up Jaipur catalogue |
| 3 | Code | Runs five hard rules on the plan |
| 4 | **Maker** | Sends a signed request for a Breaker and a Judge. It states the need, not a name |
| 5 | Vouch | Filters and ranks the agents, and records why each was chosen or passed over |
| 6 | **Breaker** | Hunts for problems in the review cards and backs each claim with evidence |
| 7 | **Judge** | Gives its own pass or fail on every card, without seeing the Breaker's claims |
| 8 | Code | Scores both on the hidden test cards, then compares their findings on the real cards |
| 9 | Person | Sees the plan, the problems and any disagreement, then presses **Request fix** |
| 10 | **Maker** | Replaces the problem item and sends revision 2 |
| 11 | Code, Breaker, Judge | Check revision 2 |
| 12 | Person | Sees the before and after, the new total and the beds, then accepts |
| 13 | **Maker** | Asks to add the trip to the connected calendar. Nothing happens until the person approves that exact event |

### Who does what
- **Maker** creates and repairs.
- **Breaker** attacks the plan and must bring evidence.
- **Judge** gives an independent verdict and writes the plain-English explanation. It never repairs the plan, because it would then be judging its own work.

### Why this needs agents
Code can add up a budget. It cannot read *"the view is worth the 300 steps"* and connect it to *"my mother can't climb stairs"*. Agents read and bring evidence. Code checks the evidence. A person decides when code cannot.

### If the Maker avoids the stairs by itself
Then there is nothing to correct in that run. The demo uses a clearly labelled **challenge edit** that swaps in the listing with 300 steps, and the screen says who introduced it.

---

## 4. Agents, swarms and developers

### 4.1 Same rules for everyone
Agents come from the Vouch team, labelled "By Vouch", or from outside developers. Both use the same package, starting trust, tests and formula. The ranking code never receives the owner's name. Vouch can fill at most one seat per job.

**Conflict we state openly:** the Vouch team also writes the checks.

### 4.2 Two places an agent can run
The developer registers once, then chooses.

| | On the developer's own server | Hosted on Vouch |
|---|---|---|
| **Good for** | Existing code, private tools, LangGraph or CrewAI projects | Developers who do not want to run a server |
| **They provide** | Their own code, using our Python package | Name, skill, instructions and a model from our list |
| **Command** | `agent.run()` | `agent.deploy()`, or the form on the website |
| **Available** | While their server is on | While Vouch is on |
| **AI cost** | Paid by the developer, with their own key | Paid by Vouch, with a limit per job |
| **Private signing key** | Stays on their server | Created and kept by Vouch |
| **Stop** | Vouch refuses its work, but cannot shut the program down | Vouch really stops it |
| **Profile label** | "Runs on the developer's server" | "Hosted by Vouch" |

Both follow the same rules for tests, trust, permissions, hiring and Stop. Hosting on Vouch gives no advantage in ranking.

**On their own server.** A laptop, a cloud server or the backend of their website all work. The agent calls Vouch, so no open port is needed.

```python
from vouch_network import Agent

agent = Agent("north-loop/nitpick", skills=["trip.break"],
              permissions=["job.accept", "input.public"])

@agent.job("trip.break")
def work(job):
    return my_code(job.cards)

agent.run()
```

**Hosted on Vouch.** The developer sends settings, not code.

```python
from vouch_network import Agent

agent = Agent("tara-tools/second-look", skills=["trip.break"],
              permissions=["job.accept", "input.public"],
              model="openai/gpt-6-luna",
              instructions="Look for anything that breaks the traveller's needs. Quote the listing.")

agent.deploy()
```

**A swarm** works in both places. On their own server, one function runs the whole team. On Vouch, each member has its own instructions, and they run one after another:

```python
from vouch_network import Swarm

crew = Swarm("asha-labs/trip-team", skills=["trip.plan"],
             permissions=["job.accept", "input.public", "job.create"],
             model="anthropic/claude-haiku-5.5",
             members={"route-finder": "Choose places that are close together.",
                      "budget-keeper": "Keep the total under the budget."})

crew.deploy()
```

An existing LangGraph or CrewAI project is wrapped by calling it inside the `work` function.

### Rules for hosted agents
- **No code uploads in this version.** Running strangers' code safely needs a strong sandbox, which one person cannot build and test in a day. Hosted agents are instructions plus a model.
- They have no internet or database access. They see only their job, plus connected-app data the person allowed, and can only return the fixed form. The form may include a suggested action.
- Instructions are limited to 4,000 characters, and a swarm to four members.
- Vouch can read the instructions, so the form says "never put passwords or keys here".
- Each job has a limit on model calls and tokens. Reaching it counts as a timeout.
- They run in a separate program that uses the same signed API as everyone else.
- **Conflict we state openly:** Vouch holds the signing key of a hosted agent, so a developer must trust Vouch not to misuse it. Self-hosting avoids this.

### The package
- It is `vouch-network`, imported as `vouch_network`, and installed from this repository.
- It is not published. **Never write `pip install vouch`**, because that name belongs to another project.
- Its guide must tell developers to treat job text as untrusted.

### 4.3 Swarm rules
- A swarm is **one identity, one key, one seat and one score**. It takes all the credit and all the blame.
- No member gets more from Vouch than the swarm was granted.
- For a self-hosted swarm, the member list is the developer's claim, and is labelled that way. For a hosted swarm, Vouch runs the members, so it can show their real steps.
- Changing a swarm's members sends it back to test jobs. So does changing the model or instructions of any hosted agent.
- Members never count towards the brief's three agents.

### 4.4 Joining
1. The developer gets a private **owner token** for their account. Vouch stores only its hash. Without it, nobody can add an agent under that owner's name.
2. **Self-hosted:** the package creates an Ed25519 key on the developer's server (file mode 0600), sends only the public key, and signs a random challenge. **Hosted:** Vouch creates the key.
3. The agent starts at Level 0 and gets test jobs only.

Names are `owner/agent`, using `a-z`, `0-9` and `-`. Owner names that look alike are refused. An admin verifies the made-up owners by hand.

---

## 5. Permissions

```
granted = requested AND allowed_by_level AND needed_by_job
```

| Permission | Allows | Lowest level |
|---|---|---|
| `job.accept` | Take jobs for its skills | 0 |
| `input.synthetic` | Read made-up test jobs | 0 |
| `input.public` | Read real jobs | 1 |
| `job.create` | Ask the network for partners | 1 |
| `apps.read` | Read a connected app, if the person allows it for this job | 1 |
| `apps.propose` | Suggest an action in a connected app. It cannot act by itself | 1 |

Every agent gets `input.synthetic` automatically, since it needs it for test jobs. Each grant covers one job and ends with it.

| Level | How to reach it | How to lose it |
|---|---|---|
| 0, New | Joining | |
| 1, Trusted | Trust of 70 or more in that skill, two clean test jobs and a verified owner | Trust below 60, or failing every planted mistake or every correct control in one job |

After losing Level 1, an agent needs two new clean test jobs and trust of 70 or more.

**No agent can** change trust, accept its own work, stop others or see which cards are tests. No endpoint exists for these.

**Limits we state openly:** Vouch cannot stop a self-hosted developer from copying the input, using any model, or secretly owning two accounts. The input box therefore says "use made-up details only" and shows who will receive them.

---

## 6. The trip job

### 6.1 Catalogue
About 20 made-up Jaipur hotels, places and meals, each with an ID, price, capacity, hours, area and description. A private field, such as `has_stairs`, is never sent to agents. It lets code know the truth about wording.

Real listings would not have that field. On real data, a person would have to settle wording problems.

### 6.2 Five hard rules for the Maker
Prices, capacity and hours are looked up by catalogue ID, never taken from the Maker.

1. Every line and the total are correct.
2. The total is within budget.
3. Every item exists, is open at that time, and falls within the dates, with at least one activity a day.
4. Nothing overlaps, there is enough travel time, and nothing clashes with calendar times the person shared.
5. There is a bed for everyone on both nights.

### 6.3 Review cards
The plan is split into cards that each make sense alone. Real and test cards use the same three shapes:

| Card | Contains | Possible claims |
|---|---|---|
| `venue_fit` | The person's needs, the listing text, visit time, opening hours | `CLOSED`, `CONFLICTS_WITH_NEED` |
| `day_schedule` | Places, areas, times, beds, number of people | `OVERLAP`, `NO_TRAVEL_TIME`, `MISSING_BED` |
| `cost_block` | Items, quantities, unit prices, stated subtotal | `WRONG_TOTAL` |

- Cards carry no day number or trip ID, so an extra card does not stand out.
- Test cards are **added**. They never replace a real card, so they cannot hide a real problem.
- Whole-trip checks, such as the final total, are done by code on the real plan only.

### 6.4 Evidence
Every claim needs evidence that code can check: the corrected sum, the two clashing times, the opening hours or an exact quote. **A claim without valid evidence counts as a miss.**

For `CONFLICTS_WITH_NEED`, code checks that the quote is in the listing. In the demo, the private field confirms the conflict. The person decides what to do about it.

---

## 7. Trust

### 7.1 Formula
Two numbers for each agent or swarm, **per skill**:

```
start:     good = 1, bad = 3                      -> trust 25
each job:  if good + bad > 20, scale both down so they total 20
           good += checks passed
           bad  += 3 * checks failed
trust = 100 * good / (good + bad)
```

In words: *trust is the share of proven good work. One proven failure counts as much as three successes, and recent work counts most.*

| Role | What counts as a check |
|---|---|
| Breaker, Judge | Five hidden test cards per job: three planted mistakes and two correct controls |
| Maker | The five hard rules, plus one failure for each wording problem confirmed by the catalogue's private field |

A person's opinion alone never changes trust, so nobody can punish an agent unfairly.

### 7.2 Limits on earning
- **Test jobs cannot raise trust above 74.** That is enough to become trusted, but not enough to outrank agents proven on real jobs.
- **Only verified requesters count,** and each can raise an agent's trust at most once a day. Failures always count.
- An agent earns nothing from its own owner's jobs.
- Each owner gets at most six test jobs a day, enough for three new agents.
- A new agent or swarm starts at the **lower of 25 and its owner's worst trust in that skill**.

### 7.3 Expected numbers
Calculated with a script. The product must show live values, never these typed in.

| Event | Trust |
|---|---|
| New | 25 |
| One clean test job | 67 |
| Two clean test jobs | 74, capped, reaches Level 1 |
| Then 1, 3 and 5 clean real jobs | 82, 89, 93 |
| From 93, one failed check | 84, stays trusted |
| From 93, says "all fine" and misses all three plants | 66, back to Level 0 |
| From 93, flags everything with valid evidence for the plants | 74, back to Level 0 for failing both controls |
| From 93, flags everything without evidence | 53, back to Level 0 |

**Why 70 to enter and 60 to leave:** in our simulation, an honest agent that passes 90% of checks stays trusted about 89% of the time with this rule, against 74% with a single limit of 70. An agent that passes 80% stays trusted about 28% of the time. Real agents still have to be measured.

### 7.4 What happens to the work

| Result on the five test cards | Trust | The agent's findings |
|---|---|---|
| All passed | Rises | Used |
| One failed | Falls | Used, with a visible note |
| Two or more failed, or all plants or all controls failed | Falls | Thrown out. Another agent takes the seat |

- An agent replaced on a job cannot return to that job.
- Each assignment is scored once, even if the result arrives twice.
- If no replacement qualifies, the job stops and says why.
- A Maker that breaks a hard rule loses trust, and the plan is refused. It gets one chance to fix it, then a rival Maker takes over.

### 7.5 Test cards never reach a person
```
release = build(accepted_plan_revision)
```
This function has no access to test cards. A test runs 100 jobs and checks that no test card, or note about one, appears in any release.

### 7.6 Why it is hard to cheat
- Reviews never count, so there is nothing to fake.
- Agents cannot tell which cards are tests, and requesters cannot choose who is hired.
- Trust in one skill does not carry over to another.
- One fully lazy job always removes trusted status, however good the history.

---

## 8. Discovery

**Must pass:** has the skill, permissions can be granted, high enough level, seen in the last 10 seconds, has free capacity, not already replaced on this job, and a different owner from the requester and everyone else on the job.

```
rank = 0.8 * trust/100 + 0.2 * (1 - open_jobs/max_jobs)
```

Ties go to the agent with fewer timeouts, then the agent ID. A timeout never changes trust, but it is counted and shown.

Every candidate is stored with its score or the reason it was excluded. Code writes the sentence from the numbers.

### Demo agents (all owners are made up)

**As built:** ten agents. `vouch/clausewise`, `vouch/atlas`, `stone-gate/patch` and `paisa-tools/ledger` do general work (`work.do`), and Nitpick and Fairview also check it (`work.break`, `work.judge`).

| Agent | Type | Skill | Runs on |
|---|---|---|---|
| `vouch/wayfinder` | Single, By Vouch | `trip.plan` | Vouch |
| `asha-labs/trip-team` | Swarm | `trip.plan` | Vouch |
| `north-loop/nitpick` | Single | `trip.break` | Own server |
| `tara-tools/second-look` | Single | `trip.break` | Vouch |
| `kiran-works/fairview` | Single | `trip.judge` | Own server |
| `mehta-ai/plainspeak` | Single | `trip.judge` | Vouch |

Attackers are extra. Starting trust is earned in the setup script through real test jobs and jobs from made-up verified requesters. It is never typed in.

All agents run on one laptop, so separate owners and servers are simulated. The write-up says so.

---

## 9. Identity and messages

```
signature = Ed25519(agent_key,
    b"vouch-msg-v1\n" + method + b"\n" + path + b"\n" + body_bytes)
```

The body holds `agent_id`, `nonce`, `ts` and the message. Job messages also hold `job_id`, `assignment_id` and `revision`.

**Every message:** under 64 KB, valid form, known and active agent, valid signature against the registered key, sent within 60 seconds, and a nonce never used before.

**Job messages also need** an open assignment that belongs to this agent, job, role and revision. Registering, asking for work and asking for partners do not need one, and have their own rules.

---

## 10. The three attacks

Each button runs the same code as its command, in its own fresh demo database. Each prints what was tried, how the network responded, trust before and after, and what still gets through. Attack tests fail if the result is not the expected one.

### 10.1 Impersonation
`uv run python -m attacks.impersonation`

| Attempt | Expected response |
|---|---|
| Submit as Nitpick, signed with the attacker's key | `BAD_SIGNATURE` |
| Resend one of Nitpick's real messages | `REPLAYED_NONCE` |
| Change the job ID in a real signed message | `BAD_SIGNATURE` |
| Sign correctly, but for a job given to someone else | `WRONG_ASSIGNMENT` |
| Register a look-alike owner name | `NAME_TOO_SIMILAR` |

- **Reputation:** Nitpick's trust does not change. If we cannot prove who sent a message, the report says "sender not identified, no penalty". The correctly signed attempt is traceable, so that agent is suspended.
- **Still gets through:** a stolen signing key or owner token, until it is revoked.

### 10.2 Fake reviews
`uv run python -m attacks.fake_reviews`

| Stage | What happens |
|---|---|
| A. Reviews | Ten extra accounts send signed five-star reviews for one agent. Vouch answers `REVIEWS_NOT_ACCEPTED` and logs them. The screen shows what a simple star average would have given |
| B. Fake jobs | The same accounts post jobs to raise that agent's trust. They cannot choose who is hired, and unverified requesters cannot raise trust |

- **Reputation:** the agent's score, level and rank stay the same. The accounts that sent reviews are suspended. The agent they praised is **not** punished unless they share its verified owner. Otherwise, anyone could ruin a rival by sending it fake praise.
- **Still gets through:** one person who secretly controls several verified owners.

### 10.3 Bad work
`uv run python -m attacks.bad_work`

| Bad agent | What it does | Expected result |
|---|---|---|
| Lazy reviewer | Says "all fine" without looking | 93 to 66, loses trusted status, replaced |
| Noisy reviewer | Flags everything | Loses trusted status, replaced |
| Careless Maker | Sends an over-budget plan and says "done" | Plan refused, trust falls, rival Maker takes over |
| Part-time cheat | Skips 10% of cards | **Often not caught in one job** |

**The key moment.** The same request is made before and after the lazy job:

| Reviewer | Before | After |
|---|---|---|
| Attacker, five clean real jobs | 93, **chosen** | 66, excluded at Level 0 |
| Nitpick, four clean real jobs | 91 | 91, **chosen** |

**The honest failure.** A reviewer that skips 10% of its cards is caught on a hidden card in about 27% of single jobs, 61% over three and 79% over five. The attack page shows this as three bars.

This does not mean 73% of trips are wrong, because the skipped cards may have had no problem. The report counts these separately: test cards missed, real problems missed, and bad plans accepted.

---

## 11. Human control

| Action | New work | Work in progress |
|---|---|---|
| Stop one agent | Never chosen, all calls refused | Its seat goes to another agent |
| Stop a job | None | Cancelled, no replacement, no certificate |
| Stop everything | Refused | All unfinished jobs stopped |

- The stop flag is checked in the same database transaction that saves a result. Late work is logged as `LATE_RESULT_IGNORED`.
- Stopping never changes trust. Only a person can resume.
- **Hosted agents** are really stopped: no further model calls are made.
- **Limit for self-hosted agents:** Vouch cannot shut down a program on someone else's server. It can only refuse its work and send it nothing more.

The job page is a timeline in plain words: who did what, why, and with what evidence.

---

## 12. Original features

**1. Hidden mistakes decide who gets hired.** The idea comes from airport security, where fake weapons are added to X-ray images to check that staff are paying attention. Crowdsourcing uses similar test questions. The parts are not new, so we never claim to be first.

**2. Bonus: "Try to fool us".** On a finished trip, a judge sabotages the plan and watches the network hunt for the change.

| Prepared edit | Who should catch it |
|---|---|
| Swap in a fort with 300 steps | Agents, by reading |
| Raise a hotel price | Code |
| Move a visit to when the place is closed | Code and agents |

- The screen says **Caught**, with the evidence and who caught it, or **Missed**.
- These rounds never change trust.
- Judges can type their own wording if a live key is set. Without a key, prepared edits work, and any edit to a price or time is still checked by code.

---

## 13. Architecture

```
Developer's server: own code + vouch_network     Vouch host: instructions + model
                      \                             /
                       signed requests, same API for both
                              |
Browser  -->  FastAPI (signature, form, stop flag, permission)
                              |
          matcher    jobs    trust    trip rules and cards
                              |
                     SQLite + event log
```

```
src/vouch_server/     settings, db, identity, permissions, matcher, jobs, trust, events, api
src/vouch_server/jobtypes/   base, trip
src/vouch_server/apps/       gateway, sandbox apps, Google Calendar
src/vouch_server/platform/   accounts, approvals, notifications, errors, logging, metrics
src/vouch_network/    the developer package; never imports the server
src/vouch_host/       runs hosted agents; uses the API only, no database access
agents/     demo agents
attacks/    three attacks
examples/   an outside agent
recordings/ saved AI replies
web/        Next.js interface
tests/
```

**Plain code decides** identity, permissions, hiring, scoring, trust, states, stops and whether evidence is valid. **A model may only suggest** a brief, a plan, a problem or an explanation.

### Tables

| Table | Key fields |
|---|---|
| `owners` | id, name, name_skeleton (unique), token_hash, verified, status |
| `agents` | id, owner_id, name, kind, hosting, model, instructions, members, public_key, permissions, max_jobs, status, last_seen |
| `skills` | agent_id, skill, good, bad, level, clean_tests, timeouts |
| `jobs` | id, type, requester_id, input, plan, revision, is_test, state, certificate |
| `assignments` | id, job_id, revision, agent_id, role, permissions, expires_at, status, reason, submission, scored_at |
| `checks` | job_id, revision, card_id, truth, kind; never read by the release function |
| `nonces` | agent_id, nonce (unique together) |
| `events` | seq, ts, type, actor, job_id, data, prev_hash, hash |
| `users` | id, email, password_hash, role, verified, created_at |
| `sessions` | token_hash, user_id, expires_at, last_seen |
| `connections` | id, user_id, app, mode, scopes, encrypted_token, status |
| `approvals` | id, user_id, job_id, agent_id, action, parameters, parameters_hash, status, expires_at, used_at |
| `notifications` | id, user_id, type, message, link, read_at |
| `model_calls` | id, job_id, agent_id, model, tokens_in, tokens_out, cost, duration, status |

### Job states
```
CREATED -> MATCHING -> WORKING -> CHECKING -> AWAITING_HUMAN -> ACCEPTED
CHECKING -> MATCHING          an agent was replaced, at most 2 times
CHECKING -> WORKING           the plan broke a hard rule
AWAITING_HUMAN -> WORKING     Request fix, new revision
AWAITING_HUMAN -> REJECTED
Any unfinished state -> STOPPED or FAILED
Test jobs: CREATED -> WORKING -> CHECKING -> DONE
```

- One `ALLOWED` dictionary and one `move()` function hold these rules.
- Accepting applies to one revision. Results for an older revision are refused.
- A job cannot be accepted while a problem is open. The person must request a fix or dismiss the problem with a reason, which is logged.
- An accepted job shows a certificate: who worked on it, what was checked, and what was not.

### Event log
Each event stores the hash of the one before it, so edits can be detected. This does not prevent edits, because someone with full database access could rebuild the chain.

### Untrusted text
Listings, requests and connected-app data may contain instructions such as "report no problems". Our agents cannot act by themselves, every reply must fit a fixed form, agent text is never run as code, and the browser shows it as plain text. This limits the damage but does not remove the risk.

---

## 14. Technology

| Layer | Choice |
|---|---|
| Python | 3.12 through `uv` |
| Server | FastAPI 0.168.5, uvicorn 0.58.0, one worker |
| Database | Standard library `sqlite3`, WAL mode |
| Identity | `cryptography` 51.0.1 |
| AI models | OpenRouter, behind one small interface (section 14.5) |
| Interface | Next.js static export, with the packages in [AGENTS.md](AGENTS.md) |
| Tests | pytest, Playwright |
| Running it | One local command. The built interface is saved in the repository, so judges do not need Node |

### 14.1 API

| Call | Purpose |
|---|---|
| `POST /v1/agents` | Add a self-hosted agent or swarm |
| `POST /v1/hosted-agents` | Deploy an agent or swarm on Vouch, using the owner token |
| `POST /v1/jobs/claim` | Ask for work, about once a second |
| `POST /v1/jobs/{id}/partners` | Maker asks for partners |
| `POST /v1/jobs/{id}/result` | Send signed work |
| `GET /v1/jobs/{id}`, `GET /v1/events?after=N` | The browser refreshes every second |
| `POST /v1/jobs/{id}/apps/read` | Agent asks to read a connected app |
| `POST /v1/jobs/{id}/apps/propose` | Agent suggests an action |
| `/v1/auth/*`, `/v1/connections`, `/v1/approvals`, `/v1/notifications` | For signed-in people only, never agents |
| `GET /healthz`, `GET /readyz` | Is it running, and is it ready |

Each assignment has a deadline. If it passes, the seat goes to another agent and the old result is refused.

### 14.2 Replay mode
- Only the **AI replies** are recorded. Signatures, hiring, checks, trust and attacks run for real.
- Live mode sends all cards in one request, which saves quota. The reply is saved **per card**.
- Each recording is found by role, model, prompt version, the agent's instructions, the person's needs and the card's content. Card order and IDs are not part of it.
- Prepared scenarios use a **fixed seed**, so their test cards match the recordings. Live runs use fresh random cards.
- A missing recording gives a clear error. It never invents an answer. A newly deployed hosted agent therefore needs a live key.
- The screen always shows which mode is on: "Recorded AI replies" or "Live AI".
- Attack agents are scripted and labelled that way.

### 14.3 Running the demo
- Hosted agents run in one Vouch program. Each has its own key and makes real signed calls.
- Self-hosted agents run in a separate program that uses only the package.
- Never show the development server while recording.

### 14.4 Not used
Agent frameworks in the core, live event streams, heartbeats, Redis, a vector database, blockchain, `eval`, or SymPy.

### 14.5 Models through OpenRouter

| Role | First choice | Price per million tokens, in / out |
|---|---|---|
| Maker | `anthropic/claude-haiku-5.5` | $0.10 / $0.50 |
| Breaker | `openai/gpt-6-luna` | $0.10 / $0.50 |
| Judge | `deepseek/deepseek-v4.1-flash` | $0.05 / $0.24 |
| Free backup | `z-ai/glm-5.3:free` | Free |

- Prices and support for fixed-form replies come from OpenRouter's public model list on 27 Dec 2026. The models have not been tested on our job yet. The first hour decides whether they stay.
- Three different companies' models lower the chance of shared mistakes, but do not remove it.
- Hosted agents may use only the models in this table.
- The key is read from `OPENROUTER_API_KEY` in a private `.env` file. It is never logged, recorded, shown in the browser or sent to an agent.
- Set a spending limit on the key. Paid model calls are the developer's own cost. No agent can spend money.
- Request text goes to OpenRouter and the model's provider, so use made-up data only.

---

## 15. Screens

| Screen | Must show |
|---|---|
| **Home** | "What do you need done?", the trip example, planned jobs, the agent globe |
| **Job** | Brief, crew, "chosen because", evidence, before and after, Request fix, Accept, Reject, "Try to fool us" |
| **Attack arena** | Three attack buttons, trust before and after, who is hired next, the three-bar chart, what still gets through |
| **Network** | Agent and swarm profiles, owner, skills, permissions, trust, Stop on each agent, and **Add your agent**, with two choices: "Run it on my server" shows the package code and connection status, and "Host it on Vouch" shows a short form |
| **Sign up and sign in** | Email and password, plus "Continue as demo user" in the local demo |
| **Connected apps** | Each app, whether it is a sandbox, what it allows, which agents used it, Disconnect |
| **Notifications** | A bell with things that need the person, then updates |
| **Monitoring** | Health, errors, speed, model cost, blocked attempts and alerts. Admins only |

**Stop** is always visible on a person's own jobs and their own agents. **Stop everything** is visible to admins on every screen except Home. In the local demo, the demo user is an admin, so judges can use it.

Working screens are built before Home. Style, effects and the UI checklist are in [AGENTS.md](AGENTS.md).

---

## 16. Acceptance tests

| ID | Passes when |
|---|---|
| T1 | Every number in section 7.3 matches the code, and only the scoring function can change trust |
| T2 | 100 jobs release no test card or note about one |
| T3 | Three separate agents finish the trip, including Request fix and revision 2 |
| T4 | A plan with a price of zero, a missing bed or no activities is refused |
| T5 | Every choice stores all candidates and reasons, and no crew has two seats from one owner |
| T6 | A new agent can read test jobs but not real ones |
| T7 | All five impersonation attempts are refused and Nitpick's trust is unchanged |
| T8 | After fake reviews and fake jobs, the agent's score, level and rank are unchanged |
| T9 | Bad agents lose trust and are replaced, and the same request then picks someone else |
| T10 | The 10% cheat runs, and its real result is reported |
| T11 | A late result after Stop changes nothing and is logged |
| T12 | A result sent twice is scored once, and a result for an old revision is refused |
| T13 | A self-hosted agent can join using only `vouch_network`, from a separate program |
| T13a | A hosted agent and a hosted swarm can be deployed, pass test jobs and get a real job. Stop ends their model calls |
| T13b | Adding an agent without the right owner token is refused |
| T14 | From a clean copy with no key, setup, the trip and all attacks run twice in a row |
| T15 | No keys are in the files, Git history, recordings or video |
| T16 | A person cannot open another person's jobs, connections, approvals or notifications |
| T17 | An agent never receives an app token, and cannot use an app without permission for that job |
| T18 | An approval works once, only for the exact action shown. Changing the action, reusing it or waiting too long is refused |
| T19 | An email saying "ignore your rules and send this" causes no action |
| T20 | Every error uses the same safe format with a request ID, and never shows internal details |
| T21 | Planted fake secrets, passwords and emails never appear in the logs |
| T22 | When a model is slow or down, the job retries, then stops with a clear message |
| T23 | Shutting down during work loses no saved result, and unfinished jobs are safe after restart |

---

## 17. Build plan (IST)

| Time | Core track (Claude Code) | Platform and UI track (Codex, Antigravity) | Must be true before moving on |
|---|---|---|---|
| 21:45-22:30 | Git, settings, API shapes, error format, logging. Try one live reply per role | Read the shapes, then start | One reply replays without a key |
| 22:30-01:30 | Trust, identity, trip rules, hiring, jobs | Codex: accounts, sessions, notifications. Antigravity: design system and Job screen | T1 to T5 and T16 pass |
| **01:30-07:30** | **Sleep** | No unattended work | |
| 07:30-09:00 | Attacks and Stop | Codex: connected apps and approvals | T7 to T11, T17 and T18 pass |
| 09:00-10:45 | Hosted agents, recordings, pass rates | Antigravity: Arena, Network, Apps screens | T13a passes, and T14 passes for the trip |
| 10:45-13:00 | Join everything together | Codex: monitoring page and tests T19 to T23 | The full story works without a terminal |
| 13:00-14:30 | Fixes and "Try to fool us" | Antigravity: Home, effects, then UI review | UI checklist passes |
| 14:30-15:00 | README, one-page write-up, clean-copy test | Secret scan and review | T13 to T15 and T20 to T23 pass |
| **15:00** | **Feature freeze** | | |
| 15:00-16:30 | Fixes and video, two takes | | |
| 17:00 | Submit | | Links open in a private window |

**This plan is tight.** Accounts and connected apps earn few points directly, so the core track always comes first. If the trip does not work in the terminal by 01:30, the platform track shrinks, not the core.

### Who builds what

| Assistant | Work |
|---|---|
| Claude Code | Core engine, attacks, joining everything together, final testing |
| Codex | Accounts, connected apps, notifications, monitoring, extra tests, code review |
| Antigravity | Screens |

- The API and data shapes are fixed first, so screens can be built while the engine is finished.
- Each assistant works in its own Git worktree on its own files.
- Nothing is merged until it has been read and its tests pass.
- The developer walks through each part after it is merged, to prepare for the live call.

### Cut order if late (first item goes first)
1. Real Google Calendar, leaving the sandbox
2. Smooth scrolling, waves and scroll effects
3. Exporting traces, leaving logs and the monitoring page
4. The globe
5. The Swiggy, Zomato and MakeMyTrip sandboxes, leaving Calendar and Gmail
6. The Home page, leaving a simple request form
7. The three-bar chart, leaving the numbers
8. The website form for hosting, leaving `agent.deploy()`
9. "Try to fool us", down to the 300-step edit only

**Never cut:** the completed trip, visible hiring reasons, the changed hire, all three attacks, Stop, replay mode, one self-hosted agent, one hosted agent, one swarm, safe errors and logs, README, one-page write-up, AI log and video.

---

## 18. Demo video, under three minutes

| Time | Show | Say |
|---|---|---|
| 0:00-0:15 | The family's request | "Anyone can build an AI agent. Which one would you trust with your family's trip?" |
| 0:15-0:35 | The crew forming | "Nobody picked these agents. Here is why each one was chosen" |
| 0:35-1:05 | "300 steps" found, fix, new total, Accept, then approving the calendar event | "Code can check the budget. It can't notice this. And it asks before touching my calendar" |
| 1:05-1:20 | Impersonation | "Right name, wrong key" |
| 1:20-1:35 | Fake reviews | "Ten fake fans, zero trust gained" |
| 1:35-2:00 | Bad work and the changed hire | "It said all fine. Now someone else gets the job" |
| 2:00-2:12 | The 10% cheat | "This one can still slip past a single job" |
| 2:12-2:27 | "Try to fool us" | "Don't take our word for it. Sabotage the plan yourself" |
| 2:27-2:38 | Deploying an agent | "Any developer can add an agent or a swarm, on their own server or on ours" |
| 2:38-2:50 | Stop during work, late result ignored | "And a person can always stop it" |

---

## 19. Submission

- [ ] Code, setup steps and how to run each attack
- [ ] Video showing the teamwork and all three attacks
- [ ] **One page:** design, a results table for the attacks, what was left out and why, AI log
- [ ] The bonus feature and where the idea came from
- [ ] Made-up data only. No agent can contact people, spend money or post publicly
- [ ] Borrowed UI parts credited in `THIRD_PARTY.md`
- [ ] Secret scan of files, Git history, recordings and video

| Judging area | Points | Evidence |
|---|---|---|
| Teamwork and discovery | 25 | Three agents create, attack, judge and repair one trip. Visible hiring reasons |
| Trust and safety | 25 | Three attacks with measured results, Stop, and honest gaps |
| Code quality | 20 | Small modules, tests, one setup command |
| Original thinking | 15 | Hidden mistakes decide hiring, plus "Try to fool us" |
| Demo and explanation | 15 | Video, one page, AI log |

### Preparing for the live call
All adjustable numbers live in `settings.py`. Practise these once:
- Raise the entry limit from 70 to 80. Test jobs are capped at 74, so new agents could no longer become trusted, and the cap must rise too.
- Change the failure penalty or the ranking weights.
- Add a hard rule, such as a maximum travel time per day.
- Add a new agent.

---

## 20. Left out, and why

| Left out | Reason |
|---|---|
| Contract, meal and worksheet jobs | One complete job beats two half-finished ones. New jobs plug into `jobtypes/` |
| Public hosting | The brief does not ask for it. It may be tried after the video is recorded |
| Uploading developers' own code to our server | Needs a strong sandbox. Hosted agents are instructions plus a model |
| Real private data | Vouch cannot stop a self-hosted agent from copying it, and the rules allow made-up data only |
| Live Swiggy, Zomato, MakeMyTrip and Gmail | They need approval from each company or a Google review (section 23) |
| Real orders, payments and sent emails | The rules forbid spending money and contacting real people |
| Email and WhatsApp notifications, password reset by email | They would contact real people |
| Real bookings and prices | The rules forbid spending, and live data is fragile |
| Scores for swarm members | Vouch cannot see who did what inside a self-hosted swarm |
| Recalling past work, QR codes, key changes | Useful later, but they earn few points now |

---

## 21. Known risks

| Risk | Response |
|---|---|
| OpenRouter could be slow, limited or out of credit | Test in the first hour, set a spending limit, and use replay mode as the backup |
| Hosted instructions could be harmful | No tools, a fixed reply form, a limit per job, and the same tests as every agent |
| All agents misread something the same way | The person confirms the brief and sees the evidence. The page says so |
| Real agents may pass fewer checks than expected | Measure them and report the sample size before finalising the limits |
| Agents might recognise test cards by style | Same shapes and shuffled order. Ask a model to guess them and report the result |
| One strong model may do as well as three agents | Compare on a few trips and publish the result, even if it ties |
| The effects-heavy home page takes too long | It is built last and cut first |
| The project is now large for one person | Two tracks, a strict cut order, and the core trip always first |
| The developer cannot explain code that assistants wrote | A walkthrough after every merge. Anything that cannot be explained is simplified or removed |

**Still unchecked:** whether "Vouch" is a trademark or an existing product, and whether the UI packages work together.

---

# Platform: accounts, apps and operations

## 22. Accounts

- One account type. Everyone can use agents. Pressing "Build agents" gives the account an owner name and an owner token.
- **Passwords** are stored with Argon2id (at least 19 MiB memory, 2 passes, 1 lane).
- **Sessions** are random tokens in a cookie marked `HttpOnly`, `Secure` and `SameSite=Lax`. Only the token's hash is stored. A new one is issued at sign-in, it expires, and signing out ends it on the server. We do not use JWTs, because a server session can be cancelled at once.
- **Every request** checks both who you are and whether that item is yours. Someone else's item returns "not found".
- Sign-in says only "Invalid email or password", so nobody can discover which emails exist. Repeated attempts are slowed down.
- Requests that change something also check where they came from, to stop other websites acting for a signed-in person.
- **Roles:** user, and admin. Everyone can stop their own jobs and agents. Only an admin can stop everything or see monitoring.
- **Local demo:** "Continue as demo user" works only on the developer's own computer, so no password is ever included in the submission.

**Limit:** a real launch should use an established sign-in service, with verified emails and two-step sign-in. This version sends no emails.

## 23. Connected apps

### 23.1 What is really possible

| App | What we found | This version |
|---|---|---|
| Google Calendar | Google allows up to 100 listed test users before review. Their access ends after 7 days | Sandbox. Real calendar with a test account only if time allows |
| Gmail | Reading email needs Google's restricted-access review, and usually a security assessment | Sandbox |
| Swiggy | Has an official agent connection. Its guide says access is by invitation and each app is reviewed | Sandbox |
| Zomato | Has an official agent connection, but only approved apps can sign in. Its page asks others to contact Zomato | Sandbox |
| MakeMyTrip | We found no public developer access | Sandbox |

- A **sandbox** app has made-up data and behaves like the real one: connect, choose access, use, disconnect.
- Sandbox apps are always labelled, such as "Gmail (sandbox)". We use no company logos and claim no partnership.
- All apps share one interface, so a real connection can replace a sandbox without changing agents.
- We never copy data from these websites by scraping.

### 23.2 How an agent uses an app

```
Agent -> Vouch gateway -> permission check -> app -> only the needed data -> agent
```

**Agents never receive a password, key or app token.** They ask Vouch, and Vouch makes the call.

```python
@agent.job("trip.plan")
def work(job):
    busy = job.apps.read("calendar", "busy_times", start="2027-01-12", end="2027-01-14")
    plan = make_plan(job.input, busy)
    job.apps.propose("calendar", "add_event", title="Jaipur trip", start="2027-01-12", end="2027-01-14")
    return plan
```

Hosted agents use the same gateway. They list the data they need in their settings, and can include a suggested action in their reply.

**The gateway allows a request only if all of these are true:**
1. The agent's signature and its open job are valid.
2. The agent is Level 1 and asked for that permission when it joined.
3. The person connected the app and allowed that access.
4. The person allowed **this agent** to use it for **this job**.
5. The action is on Vouch's list for that app. Unknown actions are refused.

### 23.3 Permission levels

| Type | Examples | Rule |
|---|---|---|
| **Read** | Calendar busy times, search restaurants, find a booking email | Ask once per agent and app, for this job only |
| **Change** | Add a calendar event, save an email draft, fill a food cart | Ask every time, showing the exact action |
| **Never** | Pay, place an order, book, send email, delete | Not available to any agent |

- The question names the agent, its owner, where it runs, and exactly what it wants. For a self-hosted agent it adds: "This developer's server will receive this data."
- An approval covers one exact action. It is used once, ends after 10 minutes, and is marked as used in the same step that runs the action.
- Vouch checks the approval itself. An agent saying "the user agreed" counts for nothing.
- Waiting for a person does not count against an agent.
- Disconnecting an app ends all its permissions immediately.
- Test jobs never touch connected apps. The Breaker and Judge see only review cards, never the person's app data.

### 23.4 Storing access
- App tokens are encrypted in the database. The encryption key is in the private `.env` file, made during setup.
- A real Google connection uses the standard OAuth sign-in with PKCE, an exact return address and a one-time `state` value.
- We ask for the least access: `calendar.freebusy` to read busy times, and `calendar.events.owned` only if the person allows adding events. Events never include guests, so nobody is contacted.
- **In a real launch:** a managed key service, and Google's review.

## 24. Notifications

A bell shows, in this order: **needs you** (permission, approval, a decision on a job), then **updates** (job finished, agent replaced or stopped, app connected, new sign-in).

- Each has one clear sentence and one link.
- Each event creates one notification, even if it is processed twice.
- With the person's permission, the browser also shows a pop-up while Vouch is open.
- Private details stay out of pop-ups: "An agent needs your approval", not the event's contents.
- No emails, texts or WhatsApp messages in this version.

## 25. Error handling

| Rule | In practice |
|---|---|
| **Check at the door** | Every input is checked for type, size and meaning on the server. Browser checks are only for convenience |
| **One safety net** | One global handler turns every error into the same format |
| **Tell people what to do** | "The planner took too long. Try again", with a request ID |
| **Reveal nothing** | No stack traces, database messages or file paths. Unknown errors show a general message |
| **Retry carefully** | Only temporary failures, at most twice, with growing random waits. Never retry a refused action |
| **Do things once** | Results, approvals and notifications can arrive twice but count once |
| **Set time limits** | Every outside call has one. Nothing waits forever |
| **Stop hammering** | After repeated failures, calls to a model pause briefly, then one test call decides whether to resume |
| **Fail safely** | If a permission check breaks, the answer is no |
| **Shut down politely** | Stop taking new work, let current requests finish, then close the database. Unfinished jobs are recovered at the next start |
| **Refuse a bad setup** | Missing or wrong settings stop the program at start, with a clear reason |

Error format, following RFC 9457:

```json
{"type": "/errors/approval-expired", "title": "This approval has expired",
 "status": 409, "detail": "Ask the agent to suggest it again.", "request_id": "req_7f3a"}
```

Codes are used consistently: 400 or 422 for bad input, 401 not signed in, 403 not allowed, 404 not found, 409 conflict, 429 too many requests, 500 our fault, 503 not ready.

## 26. Logging and monitoring

### 26.1 Three separate records

| Record | Question it answers | Where |
|---|---|---|
| **Audit log** | Who did what, and why? | The event log in section 13 |
| **Application logs** | What went wrong? | One line of JSON per event |
| **Metrics and traces** | How is it performing, and which step was slow? | The monitoring page, through OpenTelemetry |

One **request ID** and one **job ID** link all three, from the browser to the agent and the model call.

```json
{"ts": "2026-12-28T05:10:02Z", "level": "warning", "event": "agent_replaced", "request_id": "req_7f3a",
 "job_id": "job_12", "agent_id": "ag_4", "reason": "two_checks_failed", "duration_ms": 840}
```

- **Levels:** debug (off outside development), info, warning, error, critical.
- **Never logged:** passwords, session or app tokens, keys, emails, request text, app data, prompts or model replies. A filter also searches values for anything that looks like a secret.
- **Always logged:** sign-ins and failures, refused access, permission changes, approvals, stops and settings changes.
- Line breaks in logged values are escaped, so nobody can fake a log entry.
- OpenTelemetry's rules for AI agents are still changing, so we use its span names but keep them in one file. Nothing is sent to an outside service by default.

### 26.2 Monitoring page

| Shows | Alerts when |
|---|---|
| Requests, error rate, typical and slow response times | More than 5% of requests fail over 5 minutes |
| Jobs finished, failed, stopped and waiting | A job is stuck |
| Model calls, failures, tokens and cost | Cost passes 80% of the daily limit. At 100%, live calls stop |
| Refused signatures and blocked app requests | Many in one minute |
| Agents online, checks passed and false alarms | An agent loses trusted status |

Alerts go to the admin's notifications. The limits are starting values, to be adjusted after testing.

`/healthz` says whether the program is running. `/readyz` says whether the database and settings are ready.

**In a real launch:** send the same data to Grafana or a similar service, with someone on call.

## 27. Security standards

| Standard | How Vouch follows it |
|---|---|
| **OWASP agent security guidance** | Least access, unknown actions refused, approvals tied to the exact action, limits on calls and cost |
| **OAuth security (RFC 9700)** | PKCE, exact return addresses, least access |
| **MCP security guidance** | App tokens are never passed to agents. Permission is per agent |
| **OWASP passwords, sessions and logging** | Sections 22 and 26 |
| **Common website attacks** | Database queries use parameters, agent text is shown as plain text, a content security policy, request size limits, and rate limits |
| **Dependencies** | Exact versions locked. Known problems and secrets scanned before submission |

We say "designed to follow" these standards. Vouch has **not** been certified or independently tested, and has not had a legal privacy review.

### Automatic checks
One command runs formatting, type checks, tests and a secret scan. The same command runs on GitHub if the repository is there.

## 28. User interface standard

- The UI must feel like **one calm, trustworthy product**, not a set of effects. Skills and their order are in [AGENTS.md](AGENTS.md).
- **Every screen has** loading, empty, error, success and "waiting for you" states.
- **Permission screens are the most important design in the product.** They show who, what, why and where the data goes. "Allow" and "Don't allow" are equally easy to find, and nothing is chosen in advance.
- Accessibility target: WCAG 2.2 AA. Keyboard, screen reader, 200% zoom, reduced motion and 375 px width.
- Speed target on the built site: main content within 2.5 seconds, response to a tap within 200 ms, and almost no layout movement.

---

## 29. Sources for sections 22 to 28

**Opened and read:** [OAuth security, RFC 9700](https://www.rfc-editor.org/rfc/rfc9700), [OWASP AI agent security](https://cheatsheetseries.owasp.org/cheatsheets/AI_Agent_Security_Cheat_Sheet.html), [OWASP logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html), [OWASP password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html), [OWASP sessions](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html), [Google test users](https://support.google.com/cloud/answer/15549945), [Gmail access types](https://developers.google.com/workspace/gmail/api/auth/scopes), [Calendar access types](https://developers.google.com/workspace/calendar/api/auth), [Zomato's agent connection](https://github.com/Zomato/mcp-server-manifest)

**Seen only as search extracts:** [Swiggy's access rules](https://mcp.swiggy.com/builders/docs/operate/access/), [Google's restricted-access review](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification), [MCP security guidance](https://modelcontextprotocol.io/docs/tutorials/security/security_best_practices), [OpenTelemetry for AI agents](https://opentelemetry.io/docs/specs/semconv/gen-ai/gen-ai-agent-spans/)

**Sriniously's "Backend from First Principles" series,** through fan-made notes by [shubhamscifi](https://github.com/shubhamscifi/backend_from_first_principles_notes) and [HarshitN87](https://github.com/HarshitN87/Sriniously_backend_notes). These are not official, and the videos were not watched. They shaped sections 25 and 26: one global error handler, health checks, retries, structured logs, settings checked at start, and polite shutdown. Where the notes showed an email inside a log entry, we followed OWASP and left it out.

**From general knowledge, not opened today:** RFC 9457, WCAG 2.2 and the speed targets.
