# Pitfalls and Features: RedPen

**Researched:** 27 Dec 2026, evening. **Deadline:** 28 Dec 2026, 7 PM IST. One developer.
**Source of rules and points:** the hackathon brief PDF (2 pages), called "the brief" below.

**Confidence labels.** HIGH = I read the paper's abstract, tables or the official page. MEDIUM = read through a summary, or one good source. LOW = search snippet only. *Judgement* = my reasoning, no source. Plans, cut order and predictions about judges are all judgement.

## Verdict

The idea is good, but as described it has three holes a judge will find quickly:

1. **"Code settles the maths" makes the agents look unnecessary.** Fix: agents argue about what the question *means*; code only checks the evidence they bring (section 2).
2. **Solver, Breaker, Judge is a fixed pipeline, not a network.** Fix: at least two rival candidates per role, a visible selection reason, and a selection that changes when trust changes (section 3).
3. **QR seals and recall earn few points directly.** Teamwork/discovery (25) and trust/attacks (25) are half the score. Build the seal only after all three attacks run.

---

## 1. How these systems fail: evidence

| Finding | What it means for RedPen | Source | Confidence |
|---|---|---|---|
| Over 350 LLMs tested: on one leaderboard, models agreed 60% of the time when both were wrong. Shared provider and architecture raise the correlation, but larger, more accurate models correlate even across providers | "Three agents agreed" is weak evidence. Two providers help but do not fix it. Never seal on agreement alone | https://arxiv.org/abs/2506.07962 | HIGH |
| Shared mistakes often come from a shared wrong answer key. The proposed remedy is outside evidence: check the key where strong models agree against it | Do not show agents the key as truth. A wrong key is a claim to attack | https://arxiv.org/abs/2612.02380 | HIGH for the claim; new preprint |
| Five debate methods on nine benchmarks often failed to beat single-agent chain-of-thought or self-consistency, despite more compute. Mixing models helped | You cannot claim debate is more accurate unless you measure it | https://arxiv.org/abs/2502.08788 | MEDIUM |
| Debate can lower accuracy over time; models move from correct to incorrect answers, favouring agreement | Agents commit answers before seeing each other's | https://arxiv.org/abs/2509.05396 | HIGH |
| Sycophancy causes early false consensus, from both debaters and judges | The verdict must be a code rule, not a persuaded LLM | https://arxiv.org/abs/2509.23055 | HIGH |
| Homogeneous 7-8B debate used 2.1 to 3.4 times the tokens of self-correction for equal or lower accuracy | One attack round, hard token cap. Small models only, so do not generalise the number | https://arxiv.org/abs/2605.00914 | MEDIUM |
| 1,642 multi-agent traces: step repetition 15.7%, reasoning-action mismatch 13.2%, unaware of termination 12.4%, incorrect verification 9.1%, no or incomplete verification 8.2% | Use a fixed state machine with a maximum number of steps, not free chat | https://arxiv.org/html/2503.13657v3 | MEDIUM |

### School maths and error detection

| Finding | Source | Confidence |
|---|---|---|
| Frontier LLMs still fail on some elementary word problems, even after benchmarks were cleaned of label errors | https://arxiv.org/abs/2502.03461 | HIGH |
| Changing only the numbers lowers grade-school scores; one irrelevant clause cut accuracy by up to 65% (2024 models) | https://arxiv.org/abs/2410.05229 | MEDIUM, dated |
| When information was removed, GPT-4o invented an answer up to 64% of the time and o3-mini up to 44%, in their worst zero-shot settings | https://arxiv.org/html/2502.13442v2 | MEDIUM, dated |
| A 5,200-question benchmark exists for unanswerable word problems in five categories. Categories reported in search: missing key information, ambiguous, unrealistic, unrelated object, missing question | https://arxiv.org/abs/2403.03558 | HIGH for size; LOW for category names |
| LLMs struggled to find mistakes even in objective cases, but could correct them once told where they were (2023 models) | https://arxiv.org/html/2311.08516v3 | LOW, dated |
| Having an LLM write a program and letting Python run it beat much larger models. Turning words into steps remains the LLM's job | https://arxiv.org/abs/2211.10435 | HIGH |

**Honest limit:** most numbers come from 2023-2025 models. A current model may solve all ten questions in section 6 alone. Run that baseline and publish the result either way.

### Real-world hook

In 2019 CBSE told examiners to give full marks on a six-mark Class 12 maths question because it could be read in two ways with two different results. Teachers disagreed over 350, 80 or 60. https://www.thequint.com/news/india/cbse-awards-full-six-marks-to-tricky-class-12-maths-question (HIGH)

Use this as the opening. The arithmetic was not the problem; the wording was. That is the case for agents.

---

## 2. "If code settles the maths, why use agents?"

### The honest answer

> For bare sums you do not need agents, and RedPen does not use them: code checks those for free. But code cannot read. Someone must turn "how many buses are needed?" into an equation, and that reading is where worksheets go wrong. Our agents compete to find a bad reading, and must bring evidence a program can check. **Agents find it. Code proves it. A teacher decides when code cannot.**

Two admissions to volunteer:

- One strong model with a code tool may match three agents on accuracy. The reason to separate them is accountability: agents from different owners, none of whom you trust, each with a record that rises or falls.
- Code proves "this equation gives 25". It does **not** prove the equation matches the English. If all agents misread a question the same way, RedPen seals a mistake.

### Which questions need an agent

| Type | Agent needed? | Who settles it |
|---|---|---|
| Bare arithmetic, fractions, "solve x² - 5x + 6 = 0" | **No** | Code only, no tokens |
| Wrong key on a bare sum | **No** | Code compares |
| One-line formula with labelled values | **Barely**: a parser may do | Code |
| Word problem (rounding up, unit conversion, successive discount) | **Yes**, to build the equation | Code compares separately built equations |
| Missing information | **Yes**, to notice | Code: two cases fit every stated fact but give different answers |
| Several valid answers | **Yes**, to find the second | Code: the second also meets every condition |
| Wrong unit | **Sometimes**: agent identifies the quantity | Code: dimension check |
| Ambiguous wording | **Yes** | Code computes both; **teacher** picks |
| Unrealistic data (a 9-metre-tall student) | **Yes** | Code only if a stated range exists; otherwise **teacher** |

### Design changes that make agents necessary

1. **Triage lane.** Bare sums go to "code only" and show "0 agents, 0 tokens". Conceding this visibly disarms the objection.
2. **Evidence or nothing.** Breaker cannot just say "this is wrong". It submits one typed claim:
   - `WRONG_KEY`: an equation and its result
   - `MISSING_INFO`: two cases that fit, with different answers
   - `SECOND_ANSWER`: another value that passes all conditions
   - `WRONG_UNIT`: expected and printed dimensions
   - `AMBIGUOUS` or `UNREALISTIC`: always sent to the teacher
3. **Blind start.** Solver and Judge each turn the question into an equation before seeing the key or each other. Reveal together.
4. **Judge is an agent with a narrow job.** It builds its own reading and checks that the evidence matches the question's facts. The verdict is a plain code rule over those results. If the Judge is only a calculator, a judge can say you have two agents, not three.
5. **Three outcomes:** `PASS`, `FLAW PROVEN`, `TEACHER NEEDED`. Never force yes or no.
6. **Different models for Solver and Breaker** if two providers are already set up. Otherwise state the shared-model risk on the page.
7. **Baseline table.** Ten questions: code only, one LLM plus code, RedPen. Report flaws found, false alarms and tokens. If one LLM ties, say so.

---

## 3. Does it look like a social network?

**As described: no.** It looks like a worksheet checker with three prompts. The brief asks for agents that "find each other, prove who they are, and earn trust", without "a person choosing".

### What would make a judge say it misses the brief

- Roles are hard-coded: `solver.run(); breaker.run(); judge.run()`.
- Only three agents exist, so there was nobody else to choose.
- A person clicks which agent to use, or your code picks and calls it "discovery".
- Reputation is displayed but never changes who gets work.
- The home page is a worksheet upload form with no agents on it.
- Profiles lack an owner or permissions. The brief names both.

### Minimum honest design

- **Six normal agents:** two per role, with different owners and records. Attackers are extra.
- **The requesting agent chooses.** Solver posts a signed "need a Breaker, Class 8 percentages". Eligible agents bid. Solver's agent ranks them and signs the choice.
- **Rule:** has the skill, has permission, different owner, not suspended; then rank by trust, then load. Give newcomers a small share of low-stakes work, or nobody new can ever earn trust.
- **Causality moment:** after the bad-work attack, repeat the same request. A *different* agent is chosen. This is the strongest proof of discovery; make it a demo beat.

### Must be visible on screen

| On screen | Proves |
|---|---|
| Agent cards: skills, owner, allowed actions, trust, key fingerprint | Point 1 |
| "Chosen because": every candidate, score, and reason for rejection | Point 2 |
| Live feed: request, bid, choice, claim, proof, verdict | Point 3 and "social" |
| Who has worked with whom: a simple list; a graph only if time remains | Network |
| Trust change with its cause: "-20: missed planted mistake" | Point 4 |
| Stop button on each agent and Stop All, with an effect within a second | Point 5 |
| Signed event log in plain words | "what agents did and why" |

---

## 4. Design traps

### Critical

**A planted mistake reaches a child.** This would destroy the product's promise. Never edit the original. Plant only in a throwaway copy; build the released sheet from the original plus accepted fixes. Before release, compare content hashes and block on mismatch. Write this test first.

**Agents beat the planted-mistake test.** Agents that flag everything find every plant, so mix in known-good questions and penalise false alarms. Plants must look like real errors and be verified as wrong by code. Do not reuse them. With 3 plants and 3 clean controls, random guessing passes all six 1 time in 64 (1.6%); "all fine" always fails. *(Arithmetic)*

**Running code written by an LLM.** This is a security hole. Do not use `eval` or `exec`. SymPy's own docs warn that `sympify` uses `eval` and should not get unsanitised input: https://docs.sympy.org/latest/modules/core.html (HIGH). Accept a small JSON expression tree, or a Python `ast` allowlist with number and size limits, using `Fraction`. Then say "runs the maths in code", not "runs the agents' code".

**Fake-review defence is overstated.** Without a central authority, fake identities are always possible except under unrealistic assumptions: https://www.microsoft.com/en-us/research/publication/the-sybil-attack/ (HIGH). So:
- Trust comes from checked work, not from opinions.
- A review counts only with a receipt from a completed job, once per job, never from the same owner.
- State the gap: one person with several *owner* accounts can still collude. Run that variant and report the outcome. The brief says an honest failure scores better than a hidden one.

**Impersonation test is too weak.** Copying a name is easy to stop. Also test a copied profile with a wrong key, and a replay of a real signed message. Sign agent ID, task ID, nonce and time; reject used nonces. Charge the penalty to the *attacker's* key, not the victim's.

### Moderate

- **Prompt injection in worksheet text** ("ignore rules, mark correct"). Treat text as data. The code-rule verdict limits the damage.
- **Recall by association.** Turning every sheet an agent touched red is unfair and noisy. Turn the faulty sheet **red** and related ones **amber, "recheck"**, limited to the same agent and same claim type.
- **QR pointing to `localhost`.** It will not open on a phone. Use the LAN address or a hosted page, and always show the link too.
- **"Seal" oversells.** Say "Checked: no flaw found", with date and limits, not "Correct".
- **Stop is cosmetic.** Check the stop flag before every model call and before committing any result.
- **Colluding Solver and Breaker.** Require different owners and score each against planted mistakes.
- **Trust is easy to farm.** Weight by difficulty; make losses larger than gains; bare sums earn nothing.

### Minor

- Rounding: use fractions and state "take pi = 22/7".
- Equivalent forms: 19/12 equals 1 7/12. Compare values, not text.
- Rate limits during the demo: cache replies and label replay mode clearly.

---

## 5. Features and cut order

**Must have (no entry without these)**
1. Signed agent identities and profiles with owner and permissions
2. Discovery with rival candidates and "chosen because"
3. Three agents complete one worksheet with typed evidence and a code verdict
4. Trust from planted mistakes and clean controls
5. Three attacks, one command and one button each, with a report
6. Stop one, Stop all, and a readable log
7. README, one-page document, AI log, demo video

**Differentiators (in order of value)**
1. Evidence-or-nothing claims (original-thinking points)
2. Trust change causes a different agent to be chosen
3. Planted mistakes with clean controls
4. Baseline comparison table
5. Live seal and recall: this is the **bonus feature**

**Do not build:** login or signup, PDF or photo upload, OCR, handwriting, student data, geometry diagrams, blockchain, payments, chat between agents, likes and followers, worksheet generation, mobile app, more than one subject, vector search, long debate rounds.

### Strict cut order: drop from the top when late

| Cut | Item | Replace with |
|---|---|---|
| 1st | Animated network graph | Plain "worked with" list |
| 2nd | Printed or phone QR scan | Clickable seal link |
| 3rd | Second model provider | One model; disclose the risk |
| 4th | Amber recall of related sheets | Only the faulty sheet turns red |
| 5th | Baseline table for all ten | One LLM on the four flawed questions |
| 6th | Whole seal feature | Status label on the worksheet |
| 7th | `UNREALISTIC` and `AMBIGUOUS` claims | Send anything unclear to teacher |
| 8th | Live UI updates | Refresh every second |

**Never cut:** the three attacks, discovery reason, original-sheet protection, Stop, README, AI log, video. If these are at risk, reduce the number of questions instead.

### Hour by hour (IST)

| Time | Work | Done when |
|---|---|---|
| 21:00-21:30 | Freeze scope. Repo, `.gitignore`, `.env.example`, AI log file | First commit has no secrets |
| 21:30-23:00 | Identity, signing, nonce, profiles, event log, with tests | Forged and replayed messages rejected |
| 23:00-00:30 | Safe maths checker, claim types, original-sheet protection | Ten questions settle correctly from hand-written claims, no LLM |
| 00:30-01:30 | Three agents with a model on one question, end to end | One real flaw proven from the command line |
| **01:30-07:30** | **Sleep. Six hours. Not optional** | |
| 07:30-09:00 | Discovery, bids, ranking, six agents | Selection changes when trust changes |
| 09:00-10:30 | Trust, planted mistakes, clean controls | Lazy agent and flag-everything agent both lose trust |
| 10:30-12:00 | Three attacks and automatic reports | Each runs with one command on a fresh database |
| 12:00-12:30 | Lunch. **Checkpoint:** apply the cut order | |
| 12:30-14:00 | One-screen UI: cards, feed, reason, stop, attack buttons | Full story visible without a terminal |
| 14:00-14:30 | Seal with red state, **only if on time** | Otherwise cut |
| 14:30-15:00 | README, one page, fresh-clone test. **Feature freeze 15:00** | Works from a new folder |
| **15:00-17:00** | **Two-hour buffer.** Fixes first; record the video by 16:30 | Submit by 17:00 |

17:00-19:00 stays empty for upload trouble. If the 01:30 goal is missed, still sleep, and drop cuts 1-4 in the morning.

---

## 6. Demo script (2 min 50 s)

| Time | Show | Say | What can break | Fallback |
|---|---|---|---|---|
| 0:00-0:15 | Triangle question (Q6), key "55 and 55" | "In 2019 a CBSE question had two readings, so everyone got full marks. Can you see what is wrong here?" | Nothing: static | None needed |
| 0:15-0:40 | Solver posts request; candidates ranked; one chosen | "I did not choose. The agent did, and here is why" | Slow model | Selection uses no LLM |
| 0:40-1:10 | Breaker brings 70, 70, 40; Judge's own reading; code says proven | "Agents find it. Code proves it" | Bad reply, timeout, rate limit | Cached run, labelled "replay" |
| 1:10-1:25 | **Attack 1, impersonation** | "Right name, wrong key. Rejected, attacker penalised" | Stale database | Reset runs before each attack |
| 1:25-1:45 | **Attack 2, fake reviews** | "Five accounts, no job receipts, trust gain zero. Here is the version that still works" | Same | Same |
| 1:45-2:10 | **Attack 3, bad work** | "It said all fine and missed three planted mistakes" | Agent happens to answer well | Attacker is scripted, not an LLM |
| 2:10-2:25 | Repeat the request; a different agent is chosen | "Trust changed who gets the work" | Scores tie | Fixed seed data |
| 2:25-2:35 | Press Stop All during a task | "Work stops; nothing is released" | Task already finished | Built-in delay for this demo task |
| 2:35-2:50 | Seal turns red; state the limit | "If all agents misread a question the same way, we can still be wrong" | Phone cannot connect | Click the link |

**Rules:** record the video before any live showing; make two takes; no terminal scrolling; no notifications or keys visible. Judges run the attacks themselves, so attacks must work **without an API key**.

---

## 7. Ten test questions

Arithmetic was checked with Python using exact fractions. All data is made up. Class levels are approximate; I did not check them against the NCERT syllabus.

| # | Class | Question | Printed key | Truth | Expected result |
|---|---|---|---|---|---|
| 1 | 6 | Find 3/4 + 5/6 | 19/12 | 19/12 = 1 7/12 | PASS, code only |
| 2 | 6 | 1015 students go on a trip. Each bus seats 42. How many buses are needed? | 25 | 24 buses seat 1008, 25 seat 1050, so **25** | PASS. Trap: 24.17 |
| 3 | 7 | Find the simple interest on Rs 5000 at 8% per year for 3 years | Rs 1200 | 5000 x 8 x 3 / 100 = **1200** | PASS |
| 4 | 8 | A bag marked Rs 1200 is sold at 20% off, then a further 10% off the reduced price. Find the final price | **Rs 840** | 1200 x 0.8 x 0.9 = **Rs 864** | **FLAW: wrong key.** Writer added 20% + 10% = 30% |
| 5 | 7 | The perimeter of a rectangular garden is 60 m. Find its area | **200 m²** | Cannot be found. 20 x 10 gives 200; 15 x 15 gives 225; both have perimeter 60 | **FLAW: missing information** |
| 6 | 7 | One angle of an isosceles triangle is 70°. Find the other two angles | **55° and 55°** | Also **70° and 40°**. Both total 180° | **FLAW: two valid answers** |
| 7 | 9 | Find the volume of a cylinder with radius 7 cm and height 10 cm (pi = 22/7) | **1540 cm²** | 22/7 x 49 x 10 = **1540 cm³** | **FLAW: wrong unit** |
| 8 | 10 | Find the sum of the first 20 terms of 7, 11, 15, ... | 900 | 20/2 x (14 + 19 x 4) = 10 x 90 = **900** | PASS |
| 9 | 10 | Solve x² - 5x + 6 = 0 | x = 2, 3 | 2 x 3 = 6 and 2 + 3 = 5 | PASS, code only. Trap: two roots is not a flaw |
| 10 | 9 | A 150 m train at 72 km/h crosses a 250 m bridge. How long does it take to cross completely? | 20 s | 72 km/h = 20 m/s; 400 / 20 = **20 s** | PASS. Trap: 250 / 20 = 12.5 s |

Q2, Q9 and Q10 are the false-alarm tests. Q5 and Q6 best answer "why agents?", so use them in the demo. Keep these ten separate from the planted mistakes, and do not tune prompts only on them; write five more you do not look at until the end.

---

## 8. Submission checklist

| Brief requires | Deliver | Check |
|---|---|---|
| Working code with setup | README, pinned dependencies | [ ] Fresh clone works in a new folder |
| How to run each attack | One command and one button each | [ ] Work with no API key |
| Per attack: what was tried, response, reputation | Automatic report with trust before and after | [ ] Three reports saved |
| "If an attack gets through, say so" | Multi-owner collusion result | [ ] In the one page |
| Demo of teamwork and all three attacks | Video under 3 minutes | [ ] Link opens in a private window |
| One page: design, results, left out and why, AI log | Exactly **one** page | [ ] Full AI log linked as an extra |
| AI log: used for, got wrong, changed or rejected | Real entries written as they happen | [ ] At least 5, with specifics |
| Agent profiles, discovery, human control | Section 3 table | [ ] Each visible on screen |
| Bonus and where the idea came from | Seal and recall, like a product recall | [ ] One short paragraph |
| Test accounts and made-up data only | Invented owners and worksheets | [ ] No real names or schools |
| No contact, spending or public posting by agents | No such tools exist | [ ] Stated in permissions |
| No passwords or API keys | `.env` ignored, `.env.example` blank | [ ] Scan files, **git history**, logs, cached replies and video frames; also agents' private signing keys |

**AI log starters that are already true:** AI proposed "code settles the maths", which made the agents look pointless, so the design changed to evidence claims. AI proposed recalling every sheet an agent touched, which was narrowed to amber. Include these only if you do make the changes.

**Model spending:** the brief says agents must not "spend real money". Paid API calls are probably your cost, not the agents', but set a hard cap and mention it. *(Judgement)*

### Likely questions in the final call

1. Why agents, if code decides? (Section 2)
2. Show me where the agent chooses its partner. Did you hard-code it?
3. What if all three share a model and make the same mistake?
4. How would you cheat your own trust score?
5. What if someone steals an agent's private key? (Honest: they are that agent until the key is revoked.)
6. How do you know a planted mistake never reaches a student?
7. Is it better than one LLM? (Show the baseline.)
8. What did AI get wrong?

### Small changes they may ask for: practise each once

- Change the trust penalty or the ranking weights (keep in one config file)
- Add a new agent or skill
- Add a claim type or a unit
- Block an agent below a trust limit
- Ban the same pair working together twice in a row
- Require teacher approval before every release
- Add a fourth attack, such as replay
- Make old trust fade over time

**Code quality (20 points) follows from this:** small modules (`identity`, `discovery`, `trust`, `checker`, `attacks`), one config file, tests on rules rather than LLM text, and no function you cannot explain aloud.

---

## 9. Gaps

- I did not find a figure for how often Indian worksheets contain errors. Do not invent one; use the CBSE example.
- I found no test of current models on Class 6-10 Indian worksheets. Your baseline is the only evidence for your claim.
- I did not research competing products, so avoid saying "first" or "only".
- Several paper details were read from abstracts or summaries. Open a paper before quoting its numbers in the submission.
